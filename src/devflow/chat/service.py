"""ChatService: the durable conversation in front of bounded execution sessions.

One user message becomes one task. DevFlow builds the task's context from project
data, validated knowledge, and the compacted conversation (CHAT-005), runs it on the
chosen runtime through the ExecutionRunner, and stores the reply as a message that
outlives the execution session (CONV-001, CONV-006).

``prepare`` does all checks and writes synchronously and returns quickly, so an
interface can answer at once and then call ``execute`` in a worker thread.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devflow.context.builder import ContextBuilder, ContextPack
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import MessageRole, StepState, TaskState
from devflow.domain.models import Conversation, Message, Task
from devflow.errors import DevFlowError, ValidationError
from devflow.orchestrator.runner import EventCallback, ExecutionRunner, RunSummary
from devflow.orchestrator.task_service import ACTIVE_STATES, TaskService, make_title
from devflow.runtimes.base import CancelToken
from devflow.storage.db import Database
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import tasks as tasks_repo

log = get_logger("chat")

DEFAULT_TITLE = "New conversation"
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


@dataclass
class ChatTurn:
    task: Task
    user_message: Message | None
    assistant_message: Message
    summary: RunSummary | None


class ChatService:
    def __init__(
        self,
        db: Database,
        tasks: TaskService,
        runner: ExecutionRunner,
        context: ContextBuilder,
    ) -> None:
        self.db = db
        self.tasks = tasks
        self.runner = runner
        self.context = context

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

    def messages(self, conversation_id: str, *, limit: int | None = None) -> list[Message]:
        with self.db.read() as conn:
            conversations_repo.get(conn, conversation_id)
            return conversations_repo.list_messages(conn, conversation_id, limit=limit)

    def search(
        self, text: str, *, conversation_id: str | None = None, project: str | None = None
    ) -> list[Message]:
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return conversations_repo.search_messages(
                conn, text, conversation_id=conversation_id, project_id=project_id
            )

    def active_task(self, conversation_id: str) -> Task | None:
        with self.db.read() as conn:
            row = conn.execute(
                f"SELECT id FROM tasks WHERE conversation_id = ? AND state IN "
                f"({','.join('?' for _ in BUSY_STATES)}) ORDER BY created_at DESC LIMIT 1",
                [conversation_id, *[s.value for s in BUSY_STATES]],
            ).fetchone()
            return tasks_repo.get(conn, row["id"]) if row else None

    # --- turns ----------------------------------------------------------------------

    def prepare(
        self,
        conversation_id: str,
        text: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
    ) -> PreparedTurn:
        conversation = self.get_conversation(conversation_id)
        if not text.strip():
            raise ValidationError("the message is empty")
        # Reject unsupported runtime/model/effort before anything is written (CHAT-004).
        self.runner.check_options(runtime, model=model, effort=effort, cwd=cwd)
        active = self.active_task(conversation_id)
        if active is not None:
            raise ValidationError(
                f"task {active.id} is still {active.state.value} in this conversation; let it "
                "finish, decide its approvals, or cancel it before sending another request"
            )
        pack = self.context.build(
            text, project_id=conversation.project_id, conversation_id=conversation.id
        )
        task = self.tasks.submit(
            text,
            project=conversation.project_id,
            conversation_id=conversation.id,
            runtime=runtime,
            model=model,
            effort=effort,
        )
        with self.db.transaction() as conn:
            user_message = conversations_repo.add_message(
                conn,
                conversation_id=conversation.id,
                role=MessageRole.USER,
                content=text,
                task_id=task.id,
                metadata={"runtime": runtime, "model": model, "effort": effort},
            )
            tasks_repo.start_step(conn, task.id, "context", "context")
            tasks_repo.finish_step(
                conn, task.id, "context", StepState.COMPLETED, output=pack.stats()
            )
            if conversation.title == DEFAULT_TITLE:
                conversations_repo.rename(conn, conversation.id, make_title(text, 60))
        self.tasks.add_event(task.id, "context.built", pack.stats())
        return PreparedTurn(conversation, task, user_message, pack, runtime, model, effort, cwd)

    def execute(
        self,
        prepared: PreparedTurn,
        *,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
    ) -> ChatTurn:
        try:
            summary = self.runner.run_task(
                prepared.task.id,
                runtime=prepared.runtime,
                model=prepared.model,
                effort=prepared.effort,
                cwd=prepared.cwd,
                context_text=prepared.context.text or None,
                on_event=on_event,
                cancel=cancel,
                timeout_seconds=timeout_seconds,
            )
        except DevFlowError as exc:
            task = self.tasks.get(prepared.task.id)
            message = self._add_reply(
                prepared.conversation.id,
                task.id,
                f"The task could not run: {exc}",
                {"task_state": task.state.value, "error": str(exc)},
                role=MessageRole.SYSTEM,
            )
            return ChatTurn(task, prepared.user_message, message, None)
        message = self._add_reply(
            prepared.conversation.id,
            summary.task.id,
            render_reply(summary),
            reply_metadata(summary),
        )
        return ChatTurn(summary.task, prepared.user_message, message, summary)

    def send(
        self,
        conversation_id: str,
        text: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
    ) -> ChatTurn:
        prepared = self.prepare(
            conversation_id, text, runtime=runtime, model=model, effort=effort, cwd=cwd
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
        task = self.tasks.get(task_id)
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

    def _add_reply(
        self,
        conversation_id: str,
        task_id: str,
        content: str,
        metadata: dict[str, Any],
        *,
        role: MessageRole = MessageRole.ASSISTANT,
    ) -> Message:
        with self.db.transaction() as conn:
            return conversations_repo.add_message(
                conn,
                conversation_id=conversation_id,
                role=role,
                content=content,
                task_id=task_id,
                metadata=metadata,
            )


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
        "approvals": [a.id for a in summary.approvals],
        "external_url": result.external_url,
        "warnings": result.warnings,
    }
