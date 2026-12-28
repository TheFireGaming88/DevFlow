"""ChatService: the durable conversation in front of bounded execution sessions.

One user message becomes one task. DevFlow builds the task's context from project
data, validated knowledge, and the compacted conversation (CHAT-005), runs it on the
chosen runtime through the ExecutionRunner, and stores the reply as a message that
outlives the execution session (CONV-001, CONV-006).

``prepare`` does all checks and writes synchronously and returns quickly, so an
interface can answer at once and then call ``execute`` in a worker thread.

A turn can ask to *plan first*: DevFlow interprets the request into a brief before
any work starts (spec 5.2). If the brief has blocking questions the task waits, and
the user's next message in the conversation is taken as the answer (CHAT-008).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devflow.capabilities.service import SCOPE_EVENT
from devflow.chat.attachments import check_count
from devflow.chat.attachments import prompt_section as attachment_section
from devflow.config.settings import (
    PERMISSION_CHOICES,
    AdviceSettings,
    InterpretationSettings,
    PlanningSettings,
)
from devflow.context.builder import ContextBuilder, ContextPack
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import MessageRole, StepState, TaskState
from devflow.domain.lifecycle import is_terminal
from devflow.domain.models import Conversation, Message, Task, TaskBrief, TaskOutcome
from devflow.domain.workflow import StepType
from devflow.errors import BusyError, DevFlowError, InvalidTransitionError, ValidationError
from devflow.experience.extraction import MAX_STATEMENT_CHARS
from devflow.experience.service import ExperienceService
from devflow.orchestrator import advice as advice_mod
from devflow.orchestrator import intake as intake_mod
from devflow.orchestrator.areas import BY_ID as AREAS_BY_ID
from devflow.orchestrator.assistant import Assistant, offer_message
from devflow.orchestrator.intake import Feedback, Intake
from devflow.orchestrator.interpreter import plan_message, questions_message
from devflow.orchestrator.limits import check_windows
from devflow.orchestrator.planner import (
    OPTIONS_EVENT,
    REVIEW_QUESTION,
    PlanOptions,
    ensure_plan,
    escalation_of,
    plan_options,
    plan_steps_message,
    reusable_workflows,
    reuse_note,
    wants_plan,
)
from devflow.orchestrator.review import ReviewStep, after_answer, limit_message, request_review
from devflow.orchestrator.runner import (
    EventCallback,
    ExecutionRunner,
    InterpretSummary,
    RunSummary,
)
from devflow.orchestrator.task_service import (
    ACTIVE_STATES,
    TaskService,
    awaiting_input,
    make_title,
    record_input,
)
from devflow.orchestrator.workflow_runner import STARTED_EVENT as WORKFLOW_STARTED
from devflow.orchestrator.workflow_runner import WorkflowExecutor, WorkflowSummary
from devflow.research.bundle import research_message
from devflow.research.service import ResearchService
from devflow.runtimes.base import CancelToken, EventKind, Inbox, RuntimeEvent
from devflow.storage.db import Database
from devflow.storage.repositories import attachments as attachments_repo
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import outcomes as outcomes_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import queue as queue_repo
from devflow.storage.repositories import tasks as tasks_repo

log = get_logger("chat")

DEFAULT_TITLE = "New conversation"
ASSIST_EVENT = "task.assist"  # the user's own choice of areas and skill suggestions
REPLY_EVENT = "chat.reply"  # a reply is in the conversation
LEARNED_EVENT = "lessons.learned"  # rules DevFlow took from what the user said
LIVE_SENT = "sent"  # given to running work, which has not read it yet; then "read"
# A conversation runs one task at a time: two sessions editing the same workspace at
# once could conflict. A task waiting for approval also holds the conversation.
BUSY_STATES = [TaskState.RECEIVED, *ACTIVE_STATES, TaskState.AWAITING_APPROVAL]


@dataclass
class PreparedTurn:
    conversation: Conversation
    task: Task
    user_message: Message
    context: ContextPack
    runtime: str
    model: str | None
    effort: str | None
    cwd: Path | None
    plan: bool = False  # interpret into a brief before running
    answer: bool = False  # the message answered the task's questions
    # A registered workflow to run instead of one runtime call:
    # {"id": ..., "version": ..., "inputs": {...}}, pinned when the message was sent.
    workflow: dict[str, Any] | None = None


@dataclass
class QueuedTurn:
    """A request waiting behind the conversation's active task; not running yet."""

    conversation: Conversation
    task: Task
    user_message: Message
    position: int
    behind: str


@dataclass
class ChatTurn:
    task: Task
    user_message: Message | None
    assistant_message: Message
    summary: RunSummary | None
    interpretation: InterpretSummary | None = None
    workflow: WorkflowSummary | None = None

    @property
    def awaiting_input(self) -> bool:
        """The task stopped to ask the user questions; their next message answers."""
        return bool(self.assistant_message.metadata.get("awaiting_input"))


@dataclass
class LiveTurn:
    """A message given to the task that is running, which reads it as it works."""

    conversation: Conversation
    task: Task
    user_message: Message


class ChatService:
    def __init__(
        self,
        db: Database,
        tasks: TaskService,
        runner: ExecutionRunner,
        context: ContextBuilder,
        interpretation: InterpretationSettings | None = None,
        workflows: WorkflowExecutor | None = None,
        research: ResearchService | None = None,
        planning: PlanningSettings | None = None,
        assistant: Assistant | None = None,
        advice: AdviceSettings | None = None,
        defaults: tuple[str | None, str | None] = (None, None),
    ) -> None:
        self.db = db
        self.assistant = assistant
        self.advice = advice or AdviceSettings(mode="never")
        # For a message without a choice; without the settings the runtime decides.
        self.default_model = defaults[0] or (advice.model if advice else None)
        self.default_effort = defaults[1] or (advice.effort if advice else None)
        self.planning = planning or PlanningSettings()
        self.tasks = tasks
        self.runner = runner
        self.context = context
        self.interpretation = interpretation or InterpretationSettings()
        self.workflows = workflows
        self.research = research
        self.experience = ExperienceService(db)

    # --- conversations -------------------------------------------------------------

    def create_conversation(
        self, *, title: str | None = None, project: str | None = None
    ) -> Conversation:
        with self.db.transaction() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return conversations_repo.create(
                conn, title=(title or DEFAULT_TITLE).strip()[:200], project_id=project_id
            )

    def list_conversations(self, *, project: str | None = None) -> list[Conversation]:
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return conversations_repo.list_all(conn, project_id=project_id)

    def get_conversation(self, conversation_id: str) -> Conversation:
        with self.db.read() as conn:
            return conversations_repo.get(conn, conversation_id)

    def messages(
        self, conversation_id: str, *, limit: int | None = None, task_id: str | None = None
    ) -> list[Message]:
        """The conversation's messages, or only one task's thread with ``task_id``."""
        with self.db.read() as conn:
            conversations_repo.get(conn, conversation_id)
            if task_id is not None:
                task = tasks_repo.get(conn, task_id)
                if task.conversation_id != conversation_id:
                    raise ValidationError(f"task {task_id} is not in this conversation")
            return conversations_repo.list_messages(
                conn, conversation_id, limit=limit, task_id=task_id
            )

    def search_tasks(
        self, text: str, *, conversation_id: str | None = None, project: str | None = None
    ) -> list[dict[str, str | None]]:
        """Finished tasks whose title, request or summary match (CHAT-009)."""
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return outcomes_repo.search(
                conn, text, conversation_id=conversation_id, project_id=project_id
            )

    def search(
        self, text: str, *, conversation_id: str | None = None, project: str | None = None
    ) -> list[Message]:
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return conversations_repo.search_messages(
                conn, text, conversation_id=conversation_id, project_id=project_id
            )

    def active_task(self, conversation_id: str) -> Task | None:
        """The task holding the conversation (running, waiting, or about to run)."""
        with self.db.read() as conn:
            return _busy_task(conn, conversation_id)

    def queued_tasks(self, conversation_id: str) -> list[Task]:
        with self.db.read() as conn:
            return [tasks_repo.get(conn, t) for t in queue_repo.task_ids(conn, conversation_id)]

    # --- turns ----------------------------------------------------------------------

    def submit(
        self,
        conversation_id: str,
        text: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        queue_if_busy: bool = True,
        plan: bool = False,
        workflow: str | None = None,
        workflow_version: int | None = None,
        inputs: dict[str, str] | None = None,
        stepwise: bool | None = None,
        review: bool | None = None,
        attachments: list[str] | None = None,
        mcp_servers: list[str] | None = None,
        after: list[str] | None = None,
        areas: list[str] | None = None,
        skills: bool | None = None,
        advice: str | None = None,
        answer_to: str | None = None,
        permission_mode: str | None = None,
        limit_windows: int | None = None,
    ) -> PreparedTurn | QueuedTurn:
        """Record a user message and either prepare it to run now or queue it (CHAT-008).

        A message queues when another task holds the conversation or earlier messages
        are already queued, so requests always run in the order they were sent. The
        decision and the task are written in one transaction, so two concurrent sends
        never both run. A queued request gets its context when it starts, so it sees
        the answer to the request before it.

        When the task holding the conversation is waiting for the user's answers, the
        message is that answer: it joins the waiting task, which then runs on the
        options chosen when it was sent, instead of becoming a new task.

        ``workflow`` runs a registered workflow for the request. It is checked before
        anything is written, and the version is pinned, so a queued request runs the
        version that was checked.

        With ``plan``, ``stepwise`` and ``review`` (None: the ``[planning]`` defaults)
        are recorded on the task, so its answer and its resume follow them.

        ``attachments`` are ids of files uploaded to this conversation and not sent yet
        (CHAT-010); they go with this message and its task, and only a runtime that can
        read files on this machine accepts them.

        ``mcp_servers`` gives the new task only these approved MCP servers of the
        project ([] for none; None: the ``[capabilities]`` setting decides) (SKL-006).
        A name that is not approved is refused before anything is written.

        ``after``: tasks the new task starts only after, once they have completed
        (ORC-007); a message that answers a waiting task ignores it.

        ``areas``: the areas of work, when the user names them instead of leaving it to
        DevFlow. ``skills``: whether to look for published skills that fit the task
        (None: the ``[skills]`` setting decides).

        ``answer_to``: the text answers this task and is refused when the task no longer
        waits for an answer (another window gave it), instead of becoming a request.

        ``permission_mode``: how far Claude may go without asking, from now on in this
        conversation (None: as it was). ``limit_windows``: how many five-hour usage windows
        a request may use, in the same way.
        """
        if limit_windows is not None:
            check_windows(limit_windows)
        if permission_mode is not None:
            check_mode(permission_mode)
        unknown = [a for a in areas or [] if a not in AREAS_BY_ID]
        if unknown:
            raise ValidationError(f"unknown area: {', '.join(unknown)}")
        conversation = self.get_conversation(conversation_id)
        if not text.strip():
            raise ValidationError("the message is empty")
        # Reject unsupported runtime/model/effort before anything is written (CHAT-004).
        self.runner.check_options(runtime, model=model, effort=effort, cwd=cwd)
        attachment_ids = list(dict.fromkeys(attachments or []))
        if attachment_ids:
            check_count(attachment_ids)
            if not self.runner.registry.get(runtime).capabilities().local_files:
                raise ValidationError(
                    f"runtime {runtime} cannot read files on this machine, so it cannot take "
                    "attachments; send them with a local runtime such as claude-cli"
                )
        scope = self._check_scope(conversation.project_id, mcp_servers)
        pinned = self._check_workflow(workflow, workflow_version, inputs, runtime)
        options = self._plan_choice(plan, stepwise, review, pinned)
        position, behind = 0, ""
        with self.db.transaction() as conn:
            if permission_mode is not None:
                conversations_repo.set_permission_mode(conn, conversation.id, permission_mode)
            if limit_windows is not None:
                conversations_repo.set_limit_windows(conn, conversation.id, limit_windows)
            busy = _busy_task(conn, conversation.id)
            waits = busy is not None and awaiting_input(conn, busy.id)
            if answer_to is not None and not (waits and busy and busy.id == answer_to):
                raise ValidationError("this question has already been answered")
            if busy is not None and waits:
                task = record_input(conn, busy.id, text)
                user_message = conversations_repo.add_message(
                    conn,
                    conversation_id=conversation.id,
                    role=MessageRole.USER,
                    content=text,
                    task_id=task.id,
                    metadata={"answer": True},
                )
                self._bind(conn, attachment_ids, conversation.id, user_message.id, task.id)
                answered = True
                queued = False
            else:
                answered = False
                ahead = queue_repo.task_ids(conn, conversation.id)
                if (busy or ahead) and not queue_if_busy:
                    holder = busy or tasks_repo.get(conn, ahead[0])
                    raise ValidationError(
                        f"task {holder.id} is still {holder.state.value} in this conversation; "
                        "let it finish, decide its approvals, or cancel it before sending "
                        "another request"
                    )
                queued = bool(busy or ahead)
                task = self.tasks.insert_in(
                    conn,
                    text,
                    project=conversation.project_id,
                    conversation_id=conversation.id,
                    runtime=runtime,
                    model=model,
                    effort=effort,
                    after=after,
                )
                user_message = conversations_repo.add_message(
                    conn,
                    conversation_id=conversation.id,
                    role=MessageRole.USER,
                    content=text,
                    task_id=task.id,
                    metadata={
                        "runtime": runtime,
                        "model": model,
                        "effort": effort,
                        "queued": queued,
                        "plan": plan,
                        **({"mcp_servers": scope} if scope is not None else {}),
                        **({"workflow": pinned} if pinned else {}),
                        **(
                            {"stepwise": options.stepwise, "review": options.review}
                            if options
                            else {}
                        ),
                    },
                )
                self._bind(conn, attachment_ids, conversation.id, user_message.id, task.id)
                if scope is not None:
                    events_repo.append(conn, SCOPE_EVENT, {"servers": scope}, task_id=task.id)
                if areas or skills is not None or advice is not None:
                    events_repo.append(
                        conn,
                        ASSIST_EVENT,
                        {"areas": areas, "skills": skills, "advice": advice},
                        task_id=task.id,
                    )
                if options is not None:
                    events_repo.append(
                        conn,
                        OPTIONS_EVENT,
                        {"stepwise": options.stepwise, "review": options.review},
                        task_id=task.id,
                    )
                if conversation.title == DEFAULT_TITLE:
                    conversations_repo.rename(conn, conversation.id, make_title(text, 60))
                if queued:
                    position = queue_repo.enqueue(
                        conn, conversation.id, task.id, cwd=str(cwd) if cwd else None
                    )
                    # The request directly ahead in line: the last queued one, else the holder.
                    behind = ahead[-1] if ahead else (busy.id if busy else "")
                    events_repo.append(
                        conn,
                        "task.queued",
                        {"position": position, "behind": behind},
                        task_id=task.id,
                    )
        if queued:
            return QueuedTurn(conversation, task, user_message, position, behind)
        return self._prepared(
            conversation,
            task,
            user_message,
            cwd,
            plan=plan,
            answer=answered,
            workflow=None if answered else pinned,
        )

    # --- messages to running work -------------------------------------------------------

    def tell(
        self, task: Task, text: str, inbox: Inbox, *, attachments: list[str] | None = None
    ) -> LiveTurn | QueuedTurn:
        """Give a message to the running task. When that ended just now, the message waits in
        the queue as the next request."""
        if not text.strip():
            raise ValidationError("the message is empty")
        assert task.conversation_id is not None
        attachment_ids = list(dict.fromkeys(attachments or []))
        check_count(attachment_ids)
        with self.db.transaction() as conn:
            message = conversations_repo.add_message(
                conn,
                conversation_id=task.conversation_id,
                role=MessageRole.USER,
                content=text,
                task_id=task.id,
                metadata={"live": LIVE_SENT},
            )
            self._bind(conn, attachment_ids, task.conversation_id, message.id, task.id)
            conversation = conversations_repo.get(conn, task.conversation_id)
        if not inbox.put(message.id, self._live_text(message)):
            made = self.queue_unread(task.id)
            if made:
                with self.db.read() as conn:
                    late = tasks_repo.get(conn, made[-1])
                    place = queue_repo.position(conn, late.id) or 1
                return QueuedTurn(conversation, late, message, place, task.id)
        return LiveTurn(conversation, task, message)

    def _live_text(self, message: Message) -> str:
        with self.db.read() as conn:
            attached = attachments_repo.for_message(conn, message.id)
        section = attachment_section(attached, attachments_repo.root(self.db.path))
        return f"{message.content}\n\n{section}" if section else message.content

    def _unread(self, conn: sqlite3.Connection, task_id: str) -> list[Message]:
        return [
            m
            for m in conversations_repo.messages_for_task(conn, task_id)
            if m.metadata.get("live") == LIVE_SENT
        ]

    def _hand_over(self, task_id: str, cancel: CancelToken) -> None:
        """What was written to the task and never read goes to the run that starts now."""
        if cancel.inbox.closed:  # one token for several requests in a row
            cancel.inbox = Inbox()
        with self.db.read() as conn:
            unread = self._unread(conn, task_id)
        for message in unread:
            cancel.inbox.put(message.id, self._live_text(message))

    def queue_unread(self, task_id: str) -> list[str]:
        """The messages an ended task never read become the conversation's next requests."""
        task = self.tasks.get(task_id)
        if task.conversation_id is None or not is_terminal(task.state):
            return []
        made = []
        with self.db.transaction() as conn:
            for message in self._unread(conn, task_id):
                follow_up = self.tasks.insert_in(
                    conn,
                    message.content,
                    project=task.project_id,
                    conversation_id=task.conversation_id,
                    runtime=task.runtime,
                    model=task.requested_model,
                    effort=task.requested_effort,
                )
                conversations_repo.move_to_task(
                    conn,
                    message.id,
                    follow_up.id,
                    {
                        "live": "late",
                        "queued": True,
                        "runtime": task.runtime,
                        "model": task.requested_model,
                        "effort": task.requested_effort,
                    },
                )
                position = queue_repo.enqueue(
                    conn, task.conversation_id, follow_up.id, sent_at=message.created_at
                )
                events_repo.append(
                    conn,
                    "task.queued",
                    {"position": position, "behind": task_id, "live": True},
                    task_id=follow_up.id,
                )
                made.append(follow_up.id)
        return made

    def set_permission_mode(self, conversation_id: str, mode: str) -> Conversation:
        """For the conversation's next runs; one that works now keeps its own."""
        check_mode(mode)
        with self.db.transaction() as conn:
            conversations_repo.get(conn, conversation_id)
            conversations_repo.set_permission_mode(conn, conversation_id, mode)
            return conversations_repo.get(conn, conversation_id)

    def set_limit_windows(self, conversation_id: str, windows: int) -> Conversation:
        """Counts from the next time the limit is reached, also for work that runs now."""
        check_windows(windows)
        with self.db.transaction() as conn:
            conversations_repo.get(conn, conversation_id)
            conversations_repo.set_limit_windows(conn, conversation_id, windows)
            return conversations_repo.get(conn, conversation_id)

    def limit_windows_of(self, conversation: Conversation) -> int:
        return conversation.limit_windows or self.runner.limits.windows

    def permission_mode_of(self, conversation: Conversation) -> str | None:
        return conversation.permission_mode or self.runner.permission_mode

    def _check_scope(self, project_id: str | None, names: list[str] | None) -> list[str] | None:
        if names is None:
            return None
        if self.runner.capabilities is None:
            raise ValidationError("this DevFlow has no capability registry to choose MCP servers")
        return self.runner.capabilities.check_scope(project_id, names)

    def prepare(
        self,
        conversation_id: str,
        text: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        plan: bool = False,
        workflow: str | None = None,
        workflow_version: int | None = None,
        inputs: dict[str, str] | None = None,
        stepwise: bool | None = None,
        review: bool | None = None,
        attachments: list[str] | None = None,
        mcp_servers: list[str] | None = None,
        after: list[str] | None = None,
        areas: list[str] | None = None,
        skills: bool | None = None,
        advice: str | None = None,
    ) -> PreparedTurn:
        """``submit`` that refuses instead of queueing when the conversation is busy."""
        turn = self.submit(
            conversation_id,
            text,
            runtime=runtime,
            model=model,
            effort=effort,
            cwd=cwd,
            queue_if_busy=False,
            plan=plan,
            workflow=workflow,
            workflow_version=workflow_version,
            inputs=inputs,
            stepwise=stepwise,
            review=review,
            attachments=attachments,
            mcp_servers=mcp_servers,
            after=after,
            areas=areas,
            skills=skills,
            advice=advice,
        )
        assert isinstance(turn, PreparedTurn)
        return turn

    def start_queued(self, conversation_id: str) -> PreparedTurn | None:
        """Take the next queued request if nothing holds the conversation; else None.

        One that cannot be prepared ends here and says why under it."""
        with self.db.transaction() as conn:
            if _busy_task(conn, conversation_id) is not None:
                return None
            ids = queue_repo.task_ids(conn, conversation_id)
            if not ids:
                return None
            task_id = ids[0]
            cwd = queue_repo.cwd(conn, task_id)
            queue_repo.remove(conn, task_id)
            events_repo.append(conn, "task.dequeued", {"remaining": len(ids) - 1}, task_id=task_id)
            conversation = conversations_repo.get(conn, conversation_id)
            task = tasks_repo.get(conn, task_id)
            user_message = next(
                m
                for m in conversations_repo.messages_for_task(conn, task_id)
                if m.role == MessageRole.USER
            )
        try:
            return self._prepared(
                conversation,
                task,
                user_message,
                Path(cwd) if cwd else None,
                plan=bool(user_message.metadata.get("plan")),
                workflow=user_message.metadata.get("workflow"),
            )
        except Exception as exc:  # nobody else knows that it left the queue
            log.exception("queued task %s could not be prepared", task_id)
            self._ended(task_id, exc)
            self.could_not_run(task_id, exc)
            return None

    def run_queued(
        self,
        conversation_id: str,
        *,
        on_start: Callable[[PreparedTurn], None] | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
    ) -> list[ChatTurn]:
        """Run queued requests in order; stop when one does not complete."""
        turns: list[ChatTurn] = []
        while not (cancel and cancel.cancelled):
            prepared = self.start_queued(conversation_id)
            if prepared is None:
                break
            if on_start is not None:
                on_start(prepared)
            turn = self.execute(
                prepared, on_event=on_event, cancel=cancel, timeout_seconds=timeout_seconds
            )
            turns.append(turn)
            if turn.task.state != TaskState.COMPLETED:
                break
        return turns

    @staticmethod
    def _bind(
        conn: sqlite3.Connection,
        attachment_ids: list[str],
        conversation_id: str,
        message_id: str,
        task_id: str,
    ) -> None:
        if not attachment_ids:
            return
        bound = attachments_repo.bind(
            conn,
            attachment_ids,
            conversation_id=conversation_id,
            message_id=message_id,
            task_id=task_id,
        )
        events_repo.append(
            conn,
            "chat.attachments",
            {
                "files": [
                    {"id": a.id, "name": a.filename, "type": a.media_type, "bytes": a.size_bytes}
                    for a in bound
                ]
            },
            task_id=task_id,
        )

    def _prepared(
        self,
        conversation: Conversation,
        task: Task,
        user_message: Message,
        cwd: Path | None,
        *,
        plan: bool = False,
        answer: bool = False,
        workflow: dict[str, Any] | None = None,
    ) -> PreparedTurn:
        if answer and workflow is None:
            # The answer continues the task it answers, on that task's workflow, if any.
            with self.db.read() as conn:
                first = next(
                    (
                        m
                        for m in conversations_repo.messages_for_task(conn, task.id)
                        if m.role == MessageRole.USER and not m.metadata.get("answer")
                    ),
                    None,
                )
            workflow = first.metadata.get("workflow") if first else None
        pack = self.context.build(
            task.request_text,
            project_id=conversation.project_id,
            conversation_id=conversation.id,
            exclude_task_id=task.id,
        )
        with self.db.transaction() as conn:
            tasks_repo.start_step(conn, task.id, "context", "context")
            tasks_repo.finish_step(
                conn, task.id, "context", StepState.COMPLETED, output=pack.stats()
            )
        self.tasks.add_event(task.id, "context.built", pack.stats())
        assert task.runtime is not None
        return PreparedTurn(
            conversation,
            task,
            user_message,
            pack,
            task.runtime,
            task.requested_model,
            task.requested_effort,
            cwd,
            plan=plan,
            answer=answer,
            workflow=workflow,
        )

    def execute(
        self,
        prepared: PreparedTurn,
        *,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
    ) -> ChatTurn:
        cancel = cancel or CancelToken()
        self._hand_over(prepared.task.id, cancel)
        try:
            return self._run_turn(prepared, on_event, cancel, timeout_seconds)
        finally:
            cancel.inbox.close()
            self.queue_unread(prepared.task.id)

    def _run_turn(
        self,
        prepared: PreparedTurn,
        on_event: EventCallback | None,
        cancel: CancelToken,
        timeout_seconds: int | None,
    ) -> ChatTurn:
        interpretation: InterpretSummary | None = None
        if prepared.plan and prepared.task.state == TaskState.RECEIVED:
            stopped, interpretation = self._interpret(prepared, on_event, cancel)
            if stopped is not None:
                return stopped
        elif prepared.answer:
            stopped, _ = self._review_answer(prepared, on_event, cancel)
            if stopped is not None:
                return stopped
        caps = self.runner.registry.get(prepared.runtime).capabilities()
        if prepared.model is None and caps.model_selection == "per_run":
            prepared.model = self.default_model
            prepared.effort = prepared.effort or self.default_effort
        stopped = self._equip(prepared, on_event, cancel)
        if stopped is not None:
            return stopped
        model, effort = prepared.model, prepared.effort
        routing: dict[str, Any] | None = None
        if self.tasks.get(prepared.task.id).brief is not None:
            decision = self.runner.route_task(
                prepared.task.id, runtime=prepared.runtime, model=model, effort=effort
            )
            model, effort = decision.model, decision.effort
            routing = decision.payload() if decision.rule else None
        if (
            prepared.workflow is None
            and self.workflows is not None
            and wants_plan(self.db, self.tasks, prepared.task.id)
        ):
            prepared.workflow = self._generated_plan(prepared)
        if prepared.workflow is not None:
            return self._run_workflow(
                prepared, model, effort, routing, interpretation, on_event, cancel, timeout_seconds
            )
        try:
            summary = self.runner.run_task(
                prepared.task.id,
                runtime=prepared.runtime,
                model=model,
                effort=effort,
                cwd=prepared.cwd,
                context_text=prepared.context.text or None,
                on_event=on_event,
                cancel=cancel,
                timeout_seconds=timeout_seconds,
            )
        except DevFlowError as exc:
            task = self._ended(prepared.task.id, exc)
            message = self._add_reply(
                prepared.conversation.id,
                task.id,
                f"The task could not run: {exc}",
                {"task_state": task.state.value, "error": str(exc)},
                role=MessageRole.SYSTEM,
            )
            return ChatTurn(task, prepared.user_message, message, None, interpretation)
        metadata = reply_metadata(summary)
        if routing is not None:
            metadata["routing"] = routing
        message = self._add_reply(
            prepared.conversation.id, summary.task.id, render_reply(summary), metadata
        )
        return ChatTurn(summary.task, prepared.user_message, message, summary, interpretation)

    def _equip(
        self,
        prepared: PreparedTurn,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> ChatTurn | None:
        """Read the request and offer skills for it before the work starts (SKL-004).

        Returns a turn only when the task was cancelled meanwhile."""
        if self.assistant is None:
            return None
        conversation_id, task_id = prepared.conversation.id, prepared.task.id
        with self.db.read() as conn:
            chosen = events_repo.latest_payload(conn, task_id, ASSIST_EVENT) or {}
        with self.runner.lease(task_id):
            if self.tasks.get(task_id).state == TaskState.RECEIVED:
                # An active state, so that a stop of DevFlow while it waits is noticed.
                self.tasks.transition(task_id, TaskState.PLANNING, reason="reading the request")
            first = self.assistant.recorded(task_id) is None
            _notice(on_event, "reading the request")
            intake = self.assistant.read(
                self.tasks.get(task_id), areas=chosen.get("areas"), cancel=cancel
            )
            if first and intake.feedback:
                self._learn(prepared.task, intake.feedback, earlier=True)
            wanted = chosen.get("skills")
            if wanted is None:
                wanted = self.assistant.settings.suggest
            capable = self.runner.registry.get(prepared.runtime).capabilities().skills
            note = ""
            # Both questions at once: the user answers them in one go.
            with ThreadPoolExecutor(1) as pool:
                advised = pool.submit(
                    self._advise, prepared, intake, chosen.get("advice"), first, on_event, cancel
                )
                if first and wanted and capable and not (cancel and cancel.cancelled):
                    note = self._offer_skills(task_id, intake, on_event, cancel)
                try:
                    prepared.model, prepared.effort = advised.result()
                except Exception:  # advice is an extra: the work runs as the user chose
                    log.warning("no advice on the model for %s", task_id, exc_info=True)
            if cancel is not None:
                cancel.check()
            stopped = cancel is not None and cancel.cancelled
            if stopped and not is_terminal(self.tasks.get(task_id).state):
                self.tasks.transition(task_id, TaskState.CANCELLED, reason="cancelled by user")
        task = self.tasks.get(task_id)
        if note:
            self._add_reply(
                conversation_id,
                task_id,
                note,
                {"task_state": task.state.value, "skills": True},
                role=MessageRole.SYSTEM,
            )
        if task.state == TaskState.CANCELLED:
            message = self._add_reply(
                conversation_id, task_id, "Cancelled.", {"task_state": task.state.value}
            )
            return ChatTurn(task, prepared.user_message, message, None)
        with self.db.read() as conn:
            areas, styles = intake_mod.work_tags(conn, task)
        if intake.english or areas or styles or intake.feedback:
            # The project's notes and files are mostly in English, so search with both; and
            # now it is known which lessons are about this kind of work.
            prepared.context = self.context.build(
                f"{task.request_text}\n\n{intake.english}".strip(),
                project_id=task.project_id,
                conversation_id=conversation_id,
                exclude_task_id=task_id,
                areas=areas,
                styles=styles,
            )
            self.tasks.add_event(task_id, "context.built", prepared.context.stats())
        return None

    def _advise(
        self,
        prepared: PreparedTurn,
        intake: Intake,
        mode: str | None,
        first: bool,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> tuple[str | None, str | None]:
        """The model and effort to run with: the user's, or the ones that fit the request
        better when the user agrees."""
        assert self.assistant is not None
        task, model, effort = prepared.task, prepared.model, prepared.effort
        mine = (model, effort)
        mode = mode or self.advice.mode
        caps = self.runner.registry.get(prepared.runtime).capabilities()
        if mode == "never" or caps.model_selection != "per_run":
            return mine
        with self.db.read() as conn:
            done = events_repo.latest_payload(conn, task.id, advice_mod.EVENT)
            if done is None and intake.source == "before":
                # "Go on" goes on with what the work before it ran with.
                earlier = events_repo.payloads_of_conversation(conn, task, advice_mod.EVENT)
                done = next((p for p in reversed(earlier) if p.get("chosen") == list(mine)), None)
        if done is not None:
            return (done["model"], done["effort"]) if done.get("used") else mine
        advice = advice_mod.advise(intake, model, effort)
        if advice is None or not first:
            return mine
        used = mode == "always"
        answer = "always" if used else "nobody to ask"
        if not used and self.runner.inline_approvals:
            italian = intake.language == "it"
            _notice(on_event, "waiting for your answer about the model")
            said = self.assistant.ask_choice(
                task,
                target=advice_mod.named(advice.model, advice.effort, italian=italian),
                description=advice_mod.question(advice, model, effort, italian=italian),
                hint={"advice": {**advice.payload(), "chosen": list(mine)}},
                wait=self.advice.wait_minutes * 60.0,
                cancel=cancel,
                on_question=self.runner.on_question,
            )
            used = said is True
            answer = {True: "accepted", False: "declined", None: "no answer"}[said]
        self.tasks.add_event(
            task.id,
            advice_mod.EVENT,
            {**advice.payload(), "chosen": list(mine), "used": used, "answer": answer},
        )
        return (advice.model, advice.effort) if used else mine

    # --- learning from the user -----------------------------------------------------------

    def _learn(self, task: Task, feedback: list[Feedback], *, earlier: bool) -> list[str]:
        """Keep what the user said about a result, and show it in the conversation."""
        try:
            learned = self.experience.learn_feedback(task, feedback, earlier=earlier)
        except Exception:  # learning is an extra: the work goes on without it
            log.warning("could not learn from the feedback in %s", task.id, exc_info=True)
            return []
        if learned:
            lessons = [
                {"id": r.id, "statement": r.statement, "quote": r.provenance.get("quote")}
                for r in learned
            ]
            said = "message" if earlier else "rating"
            self.tasks.add_event(task.id, LEARNED_EVENT, {"lessons": lessons, "from": said})
        return [r.id for r in learned]

    def rate(self, task_id: str, rating: int, text: str = "") -> list[str]:
        """The user's thumb for a finished answer, with what was wrong if they say it.
        Returns the lessons learned from their words."""
        task = self.tasks.get(task_id)
        if task.state != TaskState.COMPLETED:
            raise ValidationError("only a finished answer can be rated")
        text = text.strip()
        self.experience.rate(task_id, rating, text)
        if rating >= 0 or not text:
            return []
        return self._learn(task, self._said_about(task, text), earlier=False)

    def _said_about(self, task: Task, text: str) -> list[Feedback]:
        """The rules in the user's words; without a model the words themselves."""
        if self.assistant is not None and self.assistant.intake.enabled:
            with self.db.read() as conn:
                outcome = outcomes_repo.get(conn, task.id)
            prompt = intake_mod.feedback_prompt(
                task.request_text, outcome.summary if outcome else "", text
            )
            try:
                answer, _ = self.assistant.ask_model(
                    prompt, schema=intake_mod.FEEDBACK_SCHEMA, note=intake_mod.NOTE, cancel=None
                )
                return intake_mod.feedback_in(text, answer.get("feedback"))
            except DevFlowError as exc:
                log.warning("could not read the remark on %s with a model: %s", task.id, exc)
        rule = f'The user did not like a result of this kind of work. In their words: "{text}"'
        return [Feedback(statement=rule[:MAX_STATEMENT_CHARS], quote=text, lasting=True)]

    def _offer_skills(
        self,
        task_id: str,
        intake: Intake,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> str:
        """Search, propose, and wait for the user's answer if someone can give one."""
        assert self.assistant is not None
        if not intake.builds or not intake.searches:
            return ""
        italian = intake.language == "it"
        _notice(on_event, "looking for skills: " + ", ".join(s.query for s in intake.searches))
        task = self.tasks.get(task_id)
        try:
            proposals = self.assistant.suggest(task, intake, cancel=cancel)
        except Exception:  # skills are an extra: the work must start without them
            log.warning("no skills for %s", task_id, exc_info=True)
            return ""
        if not proposals:
            return ""
        if not self.runner.inline_approvals:
            names = ", ".join(p.candidate.name for p in proposals)
            if italian:
                return (
                    f"Queste skill potrebbero aiutare in questo tipo di lavoro: {names}. Non è "
                    "stato installato nulla: decidi nella pagina Skill o con "
                    "`devflow skill proposals`."
                )
            return (
                f"These skills could help with this kind of work: {names}. Nothing was "
                "installed; decide with `devflow skill proposals` or on the Skills page."
            )
        _notice(on_event, "waiting for your answer about the proposed skills")
        try:
            offer = self.assistant.offer(
                task, proposals, cancel=cancel, on_question=self.runner.on_question
            )
        except Exception:
            log.warning("the skills for %s could not be offered", task_id, exc_info=True)
            return ""
        return offer_message(offer, italian=italian)

    def _interpret(
        self,
        prepared: PreparedTurn,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> tuple[ChatTurn | None, InterpretSummary | None]:
        """Plan first. Returns a turn when the task stops here (questions, cancel, error)."""
        conversation_id = prepared.conversation.id
        task_id = prepared.task.id
        settings = self.interpretation
        try:
            interpreted = self.runner.interpret_task(
                task_id,
                runtime=settings.runtime,
                model=settings.model,
                effort=settings.effort,
                context_text=prepared.context.text or None,
                on_event=on_event,
                cancel=cancel,
                timeout_seconds=settings.timeout_seconds,
                cwd=prepared.cwd,
            )
        except DevFlowError as exc:
            task = self.tasks.get(task_id)
            if task.state == TaskState.RECEIVED:
                # Nothing ran: say so, then run the request as written.
                self._add_reply(
                    conversation_id,
                    task_id,
                    f"Could not plan first: {exc}. Running the request as written.",
                    {"task_state": task.state.value, "interpretation": "skipped"},
                    role=MessageRole.SYSTEM,
                )
                return None, None
            task = self._ended(task_id, exc)
            message = self._add_reply(
                conversation_id,
                task_id,
                f"The task could not run: {exc}",
                {"task_state": task.state.value, "error": str(exc)},
                role=MessageRole.SYSTEM,
            )
            return ChatTurn(task, prepared.user_message, message, None), None
        task, brief = interpreted.task, interpreted.brief
        if task.state == TaskState.CANCELLED:
            message = self._add_reply(
                conversation_id, task_id, "Cancelled.", {"task_state": task.state.value}
            )
            return ChatTurn(task, prepared.user_message, message, None, interpreted), interpreted
        stopped = self._research(prepared, brief, on_event, cancel)
        if stopped is not None:
            return stopped, interpreted
        task = self.tasks.get(task_id)
        if brief is not None and brief.blocking_questions:
            self.tasks.mark_awaiting_input(task_id, brief.blocking_questions)
            message = self._add_reply(
                conversation_id,
                task_id,
                questions_message(brief),
                {
                    "task_state": task.state.value,
                    "awaiting_input": True,
                    "questions": brief.blocking_questions,
                    "brief_source": brief.source,
                },
            )
            return ChatTurn(task, prepared.user_message, message, None, interpreted), interpreted
        options = plan_options(self.tasks, task_id)
        if brief is not None and options.review:
            # Plan review: wait for "go ahead" (or changes) before anything runs.
            return self._ask_review(prepared, interpreted), interpreted
        if brief is not None:
            text = plan_message(brief)
        else:
            reasons = "; ".join(interpreted.warnings) or "no usable brief"
            text = f"Could not build a brief ({reasons}). Running the request as written."
        self._add_reply(
            conversation_id,
            task_id,
            text,
            {"task_state": task.state.value, "brief": brief is not None},
            role=MessageRole.SYSTEM,
        )
        return None, interpreted

    def _ask_review(
        self,
        prepared: PreparedTurn,
        interpreted: InterpretSummary | None = None,
        *,
        intro: str | None = None,
    ) -> ChatTurn:
        """Show the plan and wait for the user's review."""
        task_id = prepared.task.id
        text = request_review(
            self.db,
            self.tasks,
            task_id,
            fix_cycles=self.planning.fix_cycles,
            escalate=escalation_of(self.planning),
        )
        task = self.tasks.get(task_id)
        assert task.brief is not None
        message = self._add_reply(
            prepared.conversation.id,
            task_id,
            f"{intro}\n\n{text}" if intro else text,
            {
                "task_state": task.state.value,
                "awaiting_input": True,
                "review": True,
                "questions": [REVIEW_QUESTION],
                "brief_source": task.brief.source,
            },
        )
        return ChatTurn(task, prepared.user_message, message, None, interpreted)

    def _review_answer(
        self,
        prepared: PreparedTurn,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> tuple[ChatTurn | None, InterpretSummary | None]:
        """The user answered: run, review the plan, or revise it with their changes."""
        conversation_id, task_id = prepared.conversation.id, prepared.task.id
        answer = prepared.user_message.content
        step = after_answer(self.tasks, task_id, answer, max_revisions=self.planning.max_revisions)
        if step == ReviewStep.RUN:
            return None, None
        if step == ReviewStep.REVIEW:
            return self._ask_review(prepared), None
        if step == ReviewStep.LIMIT:
            self.tasks.mark_awaiting_input(task_id, [REVIEW_QUESTION], review=True)
            task = self.tasks.get(task_id)
            message = self._add_reply(
                conversation_id,
                task_id,
                limit_message(self.planning.max_revisions),
                {
                    "task_state": task.state.value,
                    "awaiting_input": True,
                    "review": True,
                    "questions": [REVIEW_QUESTION],
                },
            )
            return ChatTurn(task, prepared.user_message, message, None), None
        previous = self.tasks.get(task_id).brief
        settings = self.interpretation
        try:
            revised = self.runner.revise_task(
                task_id,
                answer,
                runtime=settings.runtime,
                model=settings.model,
                effort=settings.effort,
                context_text=prepared.context.text or None,
                on_event=on_event,
                cancel=cancel,
                timeout_seconds=settings.timeout_seconds,
                cwd=prepared.cwd,
            )
        except DevFlowError as exc:
            task = self.tasks.get(task_id)
            if task.state == TaskState.PLANNING:
                # Nothing ran: the plan stands and the review is still open.
                return self._ask_review(
                    prepared, intro=f"Could not revise the plan: {exc}. It is unchanged."
                ), None
            task = self._ended(task_id, exc)
            message = self._add_reply(
                conversation_id,
                task_id,
                f"The task could not run: {exc}",
                {"task_state": task.state.value, "error": str(exc)},
                role=MessageRole.SYSTEM,
            )
            return ChatTurn(task, prepared.user_message, message, None), None
        if revised.task.state == TaskState.CANCELLED:
            message = self._add_reply(
                conversation_id, task_id, "Cancelled.", {"task_state": revised.task.state.value}
            )
            return ChatTurn(revised.task, prepared.user_message, message, None, revised), revised
        brief = revised.brief
        if brief is None:
            reasons = "; ".join(revised.warnings) or "no usable brief"
            return self._ask_review(
                prepared, revised, intro=f"Could not revise the plan ({reasons}). It is unchanged."
            ), revised
        asked = previous.research_questions if previous else []
        new_questions = [q for q in brief.research_questions if q not in asked]
        stopped = self._research(prepared, brief, on_event, cancel, questions=new_questions)
        if stopped is not None:
            return stopped, revised
        if brief.blocking_questions:
            self.tasks.mark_awaiting_input(task_id, brief.blocking_questions)
            task = self.tasks.get(task_id)
            message = self._add_reply(
                conversation_id,
                task_id,
                questions_message(brief),
                {
                    "task_state": task.state.value,
                    "awaiting_input": True,
                    "questions": brief.blocking_questions,
                    "brief_source": brief.source,
                },
            )
            return ChatTurn(task, prepared.user_message, message, None, revised), revised
        return self._ask_review(
            prepared, revised, intro="Revised the plan with your changes."
        ), revised

    def _research(
        self,
        prepared: PreparedTurn,
        brief: TaskBrief | None,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
        *,
        questions: list[str] | None = None,
    ) -> ChatTurn | None:
        """Research the brief's research questions before asking or running (INT-004).

        Posts what was found; a failed or unavailable research call is noted and the
        turn goes on. Returns a turn only when the task was cancelled.
        """
        if questions is None:
            questions = brief.research_questions if brief else []
        if (
            brief is None
            or not questions
            or self.research is None
            or not self.research.settings.in_plan
        ):
            return None
        conversation_id, task_id = prepared.conversation.id, prepared.task.id
        try:
            run = self.research.for_brief(
                task_id, cwd=prepared.cwd, on_event=on_event, cancel=cancel, questions=questions
            )
        except DevFlowError as exc:
            self._add_reply(
                conversation_id,
                task_id,
                f"Could not research first: {exc}. Continuing without research.",
                {"task_state": self.tasks.get(task_id).state.value, "research": "skipped"},
                role=MessageRole.SYSTEM,
            )
            return None
        task = self.tasks.get(task_id)
        if task.state == TaskState.CANCELLED:
            message = self._add_reply(
                conversation_id, task_id, "Cancelled.", {"task_state": task.state.value}
            )
            return ChatTurn(task, prepared.user_message, message, None)
        if run is None:
            return None
        if run.bundle is not None:
            text = research_message(run.bundle)
            meta: dict[str, Any] = {"research_bundle": run.bundle.id}
        else:
            text = "Research gave nothing usable (" + "; ".join(run.warnings) + "). Continuing."
            meta = {"research": "failed"}
        self._add_reply(
            conversation_id,
            task_id,
            text,
            {"task_state": task.state.value, **meta, "warnings": run.warnings},
            role=MessageRole.SYSTEM,
        )
        return None

    def send(
        self,
        conversation_id: str,
        text: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        plan: bool = False,
        workflow: str | None = None,
        inputs: dict[str, str] | None = None,
        stepwise: bool | None = None,
        review: bool | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
        attachments: list[str] | None = None,
        mcp_servers: list[str] | None = None,
        after: list[str] | None = None,
        areas: list[str] | None = None,
        skills: bool | None = None,
        advice: str | None = None,
    ) -> ChatTurn:
        prepared = self.prepare(
            conversation_id,
            text,
            runtime=runtime,
            model=model,
            effort=effort,
            cwd=cwd,
            plan=plan,
            workflow=workflow,
            inputs=inputs,
            stepwise=stepwise,
            review=review,
            attachments=attachments,
            mcp_servers=mcp_servers,
            after=after,
            areas=areas,
            skills=skills,
            advice=advice,
        )
        return self.execute(
            prepared, on_event=on_event, cancel=cancel, timeout_seconds=timeout_seconds
        )

    def resume(
        self,
        task_id: str,
        *,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
        force: bool = False,
    ) -> ChatTurn:
        cancel = cancel or CancelToken()
        self._hand_over(task_id, cancel)
        try:
            return self._resume_turn(task_id, on_event, cancel, timeout_seconds, force)
        finally:
            cancel.inbox.close()
            self.queue_unread(task_id)

    def _resume_turn(
        self,
        task_id: str,
        on_event: EventCallback | None,
        cancel: CancelToken,
        timeout_seconds: int | None,
        force: bool,
    ) -> ChatTurn:
        task = self.tasks.get(task_id)
        if self.workflows is not None and self.tasks.has_event(task_id, WORKFLOW_STARTED):
            if task.conversation_id is None:
                raise ValidationError(f"task {task_id} does not belong to a conversation")
            ws = self.workflows.resume(task_id, on_event=on_event, cancel=cancel, force=force)
            message = self._add_reply(
                task.conversation_id, task_id, render_workflow_reply(ws), workflow_metadata(ws)
            )
            return ChatTurn(ws.task, None, message, None, workflow=ws)
        if task.conversation_id is not None and self.runner.stopped_before_work(task_id):
            # Start it as it was sent, with its workflow or its step-by-step plan.
            return self._run_turn(self._again(task), on_event, cancel, timeout_seconds)
        context_text = None
        if task.state != TaskState.AWAITING_APPROVAL and task.conversation_id:
            # Used only if an interrupted run has to start over.
            pack = self.context.build(
                task.request_text,
                project_id=task.project_id,
                conversation_id=task.conversation_id,
                exclude_task_id=task.id,
            )
            context_text = pack.text or None
        summary = self.runner.resume_task(
            task_id,
            context_text=context_text,
            on_event=on_event,
            cancel=cancel,
            timeout_seconds=timeout_seconds,
            force=force,
        )
        conversation_id = summary.task.conversation_id
        if conversation_id is None:
            raise ValidationError(f"task {task_id} does not belong to a conversation")
        message = self._add_reply(
            conversation_id, task_id, render_reply(summary), reply_metadata(summary)
        )
        return ChatTurn(summary.task, None, message, summary)

    def _again(self, task: Task) -> PreparedTurn:
        assert task.conversation_id is not None
        with self.db.read() as conn:
            conversation = conversations_repo.get(conn, task.conversation_id)
            user_message = next(
                m
                for m in conversations_repo.messages_for_task(conn, task.id)
                if m.role == MessageRole.USER
            )
        return self._prepared(
            conversation, task, user_message, None, workflow=user_message.metadata.get("workflow")
        )

    def collect(
        self, task_id: str, *, remote: str = "origin", base_branch: str | None = None
    ) -> ChatTurn | None:
        """Complete a dispatched cloud task from its result branch; None if not pushed yet."""
        task = self.tasks.get(task_id)
        if task.conversation_id is None:
            raise ValidationError(f"task {task_id} does not belong to a conversation")
        summary = self.runner.collect_result(task_id, remote=remote, base_branch=base_branch)
        if summary is None:
            return None
        message = self._add_reply(
            task.conversation_id, task_id, render_reply(summary), reply_metadata(summary)
        )
        return ChatTurn(summary.task, None, message, summary)

    def _plan_choice(
        self,
        plan: bool,
        stepwise: bool | None,
        review: bool | None,
        workflow: dict[str, Any] | None,
    ) -> PlanOptions | None:
        if not plan:
            if stepwise or review:
                raise ValidationError("step by step and plan review need plan first")
            return None
        if stepwise and workflow is not None:
            raise ValidationError(
                "a request runs either a registered workflow or a step-by-step plan, not both"
            )
        return PlanOptions(
            stepwise=(self.planning.stepwise if stepwise is None else stepwise)
            and workflow is None,
            review=self.planning.review if review is None else review,
        )

    def _generated_plan(self, prepared: PreparedTurn) -> dict[str, Any] | None:
        """Register the task's plan and pin it; None (with a note) to run as one call."""
        assert self.workflows is not None
        task_id, conversation_id = prepared.task.id, prepared.conversation.id
        record, warnings = ensure_plan(
            self.db,
            self.tasks,
            task_id,
            stepwise=plan_options(self.tasks, task_id).stepwise,
            fix_cycles=self.planning.fix_cycles,
            escalate=escalation_of(self.planning),
        )
        reasons = warnings
        if record is not None:
            _, wf, reasons = self.workflows.check(
                record.workflow_id, version=record.version, runtime=prepared.runtime
            )
        state = self.tasks.get(task_id).state.value
        if record is None or reasons:
            self._add_reply(
                conversation_id,
                task_id,
                "Not running step by step: " + "; ".join(reasons) + ". Running as one call.",
                {"task_state": state, "stepwise": "skipped"},
                role=MessageRole.SYSTEM,
            )
            return None
        note = f"Not running step by step: {'; '.join(warnings)}.\n\n" if warnings else ""
        brief = prepared.task.brief or self.tasks.get(task_id).brief
        reuse = reuse_note(reusable_workflows(self.db, brief.domain if brief else None))
        if reuse:
            note += f"Note: {reuse}.\n\n"
        self._add_reply(
            conversation_id,
            task_id,
            note + plan_steps_message(wf),
            {"task_state": state, "plan_workflow": record.workflow_id},
            role=MessageRole.SYSTEM,
        )
        return {"id": record.workflow_id, "version": record.version, "inputs": {}}

    def _check_workflow(
        self,
        workflow: str | None,
        version: int | None,
        inputs: dict[str, str] | None,
        runtime: str,
    ) -> dict[str, Any] | None:
        if workflow is None:
            if inputs:
                raise ValidationError("workflow inputs were given without a workflow")
            return None
        if self.workflows is None:
            raise ValidationError("workflows are not available in this chat service")
        record, wf, issues = self.workflows.check(
            workflow, version=version, inputs=inputs or {}, runtime=runtime
        )
        if issues:
            raise ValidationError(
                f"workflow {wf.id} v{wf.version} cannot run: " + "; ".join(issues)
            )
        return {"id": wf.id, "version": record.version, "inputs": dict(inputs or {})}

    def _run_workflow(
        self,
        prepared: PreparedTurn,
        model: str | None,
        effort: str | None,
        routing: dict[str, Any] | None,
        interpretation: InterpretSummary | None,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
        timeout_seconds: int | None,
    ) -> ChatTurn:
        assert self.workflows is not None and prepared.workflow is not None
        spec = prepared.workflow
        try:
            ws = self.workflows.run_task(
                prepared.task.id,
                str(spec["id"]),
                version=int(spec["version"]),
                inputs=dict(spec.get("inputs") or {}),
                runtime=prepared.runtime,
                model=model,
                effort=effort,
                cwd=prepared.cwd,
                timeout_seconds=timeout_seconds,
                context_text=prepared.context.text or None,
                on_event=on_event,
                cancel=cancel,
            )
        except DevFlowError as exc:
            task = self._ended(prepared.task.id, exc)
            message = self._add_reply(
                prepared.conversation.id,
                task.id,
                f"The workflow could not run: {exc}",
                {"task_state": task.state.value, "error": str(exc), "workflow": spec},
                role=MessageRole.SYSTEM,
            )
            return ChatTurn(task, prepared.user_message, message, None, interpretation)
        metadata = workflow_metadata(ws)
        if routing is not None:
            metadata["routing"] = routing
        message = self._add_reply(
            prepared.conversation.id, ws.task.id, render_workflow_reply(ws), metadata
        )
        return ChatTurn(ws.task, prepared.user_message, message, None, interpretation, workflow=ws)

    def cancel(self, task_id: str, reason: str = "cancelled by user") -> Task:
        """Cancel a task nothing runs now, and say so under its request."""
        task = self.tasks.cancel(task_id, reason)
        if task.conversation_id is not None:
            self._add_reply(
                task.conversation_id, task_id, "Cancelled.", {"task_state": task.state.value}
            )
            self.queue_unread(task_id)
        return task

    def give_up(self, task_id: str, where: str = "") -> None:
        """End a task whose run did not react to a stop, so that the conversation is free."""
        if is_terminal(self.tasks.get(task_id).state):
            return
        task = self.tasks.give_up(task_id, "it did not react to the stop")
        if task.conversation_id is None:
            return
        at = f" It hung at: {where}." if where else ""
        self._add_reply(
            task.conversation_id,
            task_id,
            f"Stopped. The work did not react, so DevFlow ended it without waiting for it.{at}",
            {"task_state": task.state.value, "hung_at": where},
            role=MessageRole.SYSTEM,
        )
        self.queue_unread(task_id)

    def _ended(self, task_id: str, exc: Exception) -> Task:
        """The task after an error that kept it from running: failed, so that it does not
        hold the conversation, unless it is waiting or someone else is running it."""
        task = self.tasks.get(task_id)
        if (
            is_terminal(task.state)
            or task.state == TaskState.AWAITING_APPROVAL
            or isinstance(exc, (BusyError, InvalidTransitionError))
            or self.tasks.is_awaiting_input(task_id)
        ):
            return task
        return self.tasks.fail(task_id, str(exc))

    def could_not_run(self, task_id: str, exc: Exception) -> None:
        """Say in the conversation why a background run ended with an error.

        An error DevFlow did not expect also ends the task, which nothing runs any more;
        a refused resume leaves it as it was, to be resumed later."""
        known = isinstance(exc, DevFlowError)
        reason = str(exc) if known else f"DevFlow stopped on an internal error ({exc!r})"
        task = self.tasks.get(task_id) if known else self._ended(task_id, RuntimeError(reason))
        if task.conversation_id is None:
            return
        self._add_reply(
            task.conversation_id,
            task_id,
            f"The task could not run: {reason}",
            {"task_state": task.state.value, "error": reason},
            role=MessageRole.SYSTEM,
        )
        self.queue_unread(task_id)

    def _add_reply(
        self,
        conversation_id: str,
        task_id: str,
        content: str,
        metadata: dict[str, Any],
        *,
        role: MessageRole = MessageRole.ASSISTANT,
    ) -> Message:
        folder = self._own_folder(task_id) if metadata.get("task_state") == "completed" else None
        if folder is not None:
            metadata = {**metadata, "folder": str(folder)}
        with self.db.transaction() as conn:
            message = conversations_repo.add_message(
                conn,
                conversation_id=conversation_id,
                role=role,
                content=content,
                task_id=task_id,
                metadata=metadata,
            )
            # A task ends a moment before its reply is there: open pages wait for this.
            events_repo.append(conn, REPLY_EVENT, {"message_id": message.id}, task_id=task_id)
            return message

    def _own_folder(self, task_id: str) -> Path | None:
        """The folder with the files of work without a project, if there are any: nobody
        chose it, so the reply says where it is."""
        task = self.tasks.get(task_id)
        folder = self.runner.work_folder(task)
        if folder is None or folder.parent != self.runner.own_folders:
            return None
        return folder if any(folder.iterdir()) else None


def check_mode(mode: str) -> None:
    if mode not in PERMISSION_CHOICES:
        raise ValidationError(f"choose one of {', '.join(PERMISSION_CHOICES)}, not {mode!r}")


def _busy_task(conn: sqlite3.Connection, conversation_id: str) -> Task | None:
    row = conn.execute(
        f"SELECT id FROM tasks WHERE conversation_id = ? AND state IN "
        f"({','.join('?' for _ in BUSY_STATES)}) AND id NOT IN "
        "(SELECT task_id FROM conversation_queue) ORDER BY created_at DESC LIMIT 1",
        [conversation_id, *[s.value for s in BUSY_STATES]],
    ).fetchone()
    return tasks_repo.get(conn, row["id"]) if row else None


def _notice(on_event: EventCallback | None, text: str) -> None:
    """Tell a live caller (the CLI) what happens before the run; not a runtime event."""
    if on_event is not None:
        on_event(RuntimeEvent(kind=EventKind.WARNING, data={"code": "waiting", "message": text}))


def render_reply(summary: RunSummary) -> str:
    result = summary.result
    task = summary.task
    structured = result.structured_output or {}
    response = structured.get("response") if isinstance(structured.get("response"), str) else None
    response = (response or result.text or "").strip()
    if result.status == "dispatched":
        where = result.external_url or result.external_session_id
        return (
            f"Sent to a Claude Code cloud session: {where}. DevFlow cannot read that "
            "session's output; review the result there."
        )
    if task.state == TaskState.CANCELLED:
        return "Cancelled." + (f"\n\n{response}" if response else "")
    if task.state == TaskState.FAILED:
        return f"The task failed: {result.error or 'unknown error'}"
    if task.state == TaskState.AWAITING_APPROVAL:
        blocked = "These actions were blocked and need your approval before I continue:\n"
        blocked += "\n".join(f"- {a.description} ({a.id})" for a in summary.approvals)
        return f"{response}\n\n{blocked}" if response else blocked
    return response or "(the run finished without a reply)"


def _checks(outcome: TaskOutcome | None) -> str | None:
    """How the project's own checks went; None when DevFlow ran none of them."""
    if outcome is None:
        return None
    if any(c.startswith("DevFlow check") for c in outcome.validation.checks_failed):
        return "failed"
    passed = any(c.startswith("DevFlow check") for c in outcome.validation.checks_passed)
    return "passed" if passed else None


def reply_metadata(summary: RunSummary) -> dict[str, Any]:
    result = summary.result
    return {
        "task_state": summary.task.state.value,
        "status": result.status,
        "runtime": result.runtime,
        "requested_model": result.requested_model,
        "effective_models": result.effective_models,
        "requested_effort": result.requested_effort,
        "validation": summary.outcome.validation.status.value if summary.outcome else None,
        "checks": _checks(summary.outcome),
        "approvals": [a.id for a in summary.approvals],
        "permission_mode": result.metrics.get("permission_mode"),
        "external_url": result.external_url,
        "warnings": result.warnings,
    }


def _step_lines(ws: WorkflowSummary) -> list[str]:
    lines = [f"Workflow {ws.workflow}:"]
    for step in ws.steps:
        if step.status == "done earlier":
            continue
        detail = f": {step.detail}" if step.detail else ""
        lines.append(f"- {step.id} {step.status}{detail}")
    return lines


def _plan_lines(ws: WorkflowSummary) -> list[str]:
    """A plan DevFlow made itself, in words: its subtasks when it did not get to the end,
    and the checks DevFlow ran."""
    words = {
        "completed": "- done:",
        "failed": "- failed:",
        "skipped": "- skipped:",
        "paused": "- waiting:",
    }
    ended = ws.task.state == TaskState.COMPLETED
    lines = []
    for step in ws.steps:
        check = step.type == StepType.DETERMINISTIC_VALIDATION.value
        usual = step.status in ("completed", "skipped")
        if step.status == "done earlier" or (ended and usual and not check):
            continue
        said = f" ({step.detail})" if step.detail and (check or not usual) else ""
        lines.append(f"{words.get(step.status, '-')} {step.title or step.id}{said}")
    return ["Steps:", *lines] if lines else []


def render_workflow_reply(ws: WorkflowSummary) -> str:
    """The runtime's reply, then what each step did and what DevFlow checked."""
    task = ws.task
    lines = _plan_lines(ws) if ws.workflow.startswith("plan.") else _step_lines(ws)
    if ws.outcome is not None:
        v = ws.outcome.validation
        # DevFlow's checks are the step lines above; add what else failed validation.
        lines += [f"- failed: {c}" for c in v.checks_failed if not c.startswith("DevFlow check")]
    steps = "\n".join(lines)
    response = (ws.response or "").strip()
    if task.state == TaskState.AWAITING_APPROVAL:
        waiting = "The workflow is paused and needs your approval to continue:\n" + "\n".join(
            f"- {a.description} ({a.id})" for a in ws.approvals
        )
        return "\n\n".join(p for p in (response, steps, waiting) if p)
    if task.state == TaskState.CANCELLED:
        return "\n\n".join(p for p in ("Cancelled.", steps) if p)
    if task.state == TaskState.FAILED:
        reason = (task.error or {}).get("message") or "unknown error"
        return "\n\n".join(p for p in (f"The workflow failed: {reason}", steps, response) if p)
    reply = response or "(the workflow finished without a reply)"
    return "\n\n".join(p for p in (reply, steps) if p)


def workflow_metadata(ws: WorkflowSummary) -> dict[str, Any]:
    return {
        "task_state": ws.task.state.value,
        "workflow": ws.workflow,
        "steps": [
            {"id": s.id, "type": s.type, "status": s.status, "detail": s.detail} for s in ws.steps
        ],
        "validation": ws.outcome.validation.status.value if ws.outcome else None,
        "checks": _checks(ws.outcome),
        "approvals": [a.id for a in ws.approvals],
        "runtime": ws.task.runtime,
        "requested_model": ws.task.requested_model,
        "requested_effort": ws.task.requested_effort,
    }
