"""Runs a task on a runtime adapter and records everything DevFlow learns.

Responsibilities (spec ORC-003..006, CONV-003..007):

* move the task through its states with checked transitions;
* create a bounded ExecutionSession and keep the task lease alive while it runs;
* persist every normalized runtime event (redacted) as the single event source for
  the CLI, the web UI, and future mobile clients;
* turn runtime permission denials into approval requests, and resume the same
  runtime session once the user decides;
* record a TaskOutcome whose validation separates what DevFlow verified from what
  the runtime merely reported;
* run the adapter's cleanup and store its exact report.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from devflow.capabilities.apps import ROBLOX
from devflow.capabilities.needs import NEEDS_EVENT, NeedContext, assess, event_payload
from devflow.capabilities.needs import prompt_section as needs_section
from devflow.capabilities.service import CapabilityService, LaunchServers
from devflow.capabilities.usage import TOOLS_EVENT
from devflow.chat.attachments import is_media
from devflow.chat.attachments import prompt_section as attachment_section
from devflow.config.settings import RoutingRule
from devflow.context.builder import experience_section
from devflow.core.clock import utcnow, utcnow_iso
from devflow.core.logging_setup import get_logger
from devflow.core.processes import own_command, process_running
from devflow.core.redaction import redact, redact_text
from devflow.domain.enums import (
    ActionCategory,
    ApprovalState,
    CleanupState,
    KnowledgeStatus,
    LearningState,
    SessionState,
    TaskState,
    ValidationStatus,
)
from devflow.domain.lifecycle import is_terminal
from devflow.domain.models import (
    Approval,
    CapabilityNeed,
    ExecutionSession,
    Task,
    TaskBrief,
    TaskOutcome,
    ValidationRecord,
)
from devflow.errors import (
    BusyError,
    DevFlowError,
    GitError,
    InvalidTransitionError,
    RuntimeUnavailableError,
    UnsupportedOptionError,
    ValidationError,
)
from devflow.media import SERVER as MEDIA_SERVER
from devflow.media.files import PICTURES_OF_STYLES
from devflow.media.results import FINISHED_EVENT, MAX_SHOWN
from devflow.orchestrator import luau_guard
from devflow.orchestrator.areas import BY_ID as AREAS_BY_ID
from devflow.orchestrator.areas import Area, is_paper
from devflow.orchestrator.areas import known as known_areas
from devflow.orchestrator.areas import section as area_section
from devflow.orchestrator.changes import REVERTED_EVENT, snapshot, task_changes
from devflow.orchestrator.collector import (
    build_branch_outcome,
    delivery_instructions,
    fetch_branch_result,
    response_text,
)
from devflow.orchestrator.images import ImageService
from devflow.orchestrator.intake import (
    BUILDING,
    Intake,
    recorded_intake,
    request_section,
    styles_of,
)
from devflow.orchestrator.intake import EVENT as INTAKE_EVENT
from devflow.orchestrator.interpreter import (
    BRIEF_SCHEMA,
    INTERPRETER_NOTE,
    READ_ONLY_TOOLS,
    REVISED_EVENT,
    REVISION_NOTE,
    brief_section,
    interpretation_prompt,
    parse_brief,
    revision_prompt,
)
from devflow.orchestrator.limits import LIMIT_PROMPT, LIMIT_REACHED, LimitWaits
from devflow.orchestrator.outcome_schema import (
    MADE_NOTE,
    REPORT_NOTE,
    check_outcome_shape,
    claimed_checks,
    proposed_lessons,
    split_report,
    str_list,
    unfinished,
)
from devflow.orchestrator.programs import APP_OF, Programs
from devflow.orchestrator.programs import EVENT as PROGRAMS_EVENT
from devflow.orchestrator.routing import RouteDecision, route
from devflow.orchestrator.task_service import TaskService
from devflow.orchestrator.team import CRITIC, CRITIC_NOTE, REVIEWER, REVIEWER_NOTE, team
from devflow.orchestrator.team import GUIDANCE as TEAM_GUIDANCE
from devflow.policy.approvals import ApprovalService
from devflow.policy.inline import INLINE
from devflow.policy.rules import SHELLS, allow_rule
from devflow.repertoire import SERVER as LIBRARY_SERVER
from devflow.repertoire.styles import Style, Styles
from devflow.research.bundle import research_section
from devflow.runtimes import model_catalog
from devflow.runtimes.base import (
    AbandonedError,
    CancelToken,
    CleanupReport,
    EventKind,
    PermissionDenial,
    RunRequest,
    RunResult,
    RuntimeAdapter,
    RuntimeEvent,
    ValidatedRun,
)
from devflow.runtimes.registry import RuntimeRegistry
from devflow.skills.service import GUIDES, RunSkills, SkillService
from devflow.storage.db import Database
from devflow.storage.repositories import attachments as attachments_repo
from devflow.storage.repositories import capabilities as capabilities_repo
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import research as research_repo
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import tasks as tasks_repo
from devflow.styles import guidance as style_guidance
from devflow.vcs.git import GitRepo

log = get_logger("orchestrator.runner")

LEASE_RENEW_SECONDS = 20.0
MAX_RESPONSE_EVENT_CHARS = 100_000

# The same for every task of a conversation: a session that goes on keeps its cached prompt.
WORKER_NOTE = (
    "You do the work for DevFlow, which keeps the conversation history and the project's "
    "memory; work only on the request you were given. The user may write while you work: take "
    "such a message into account and answer it in your final answer. {approvals} {shell} "
    "Read only what the work needs: search first, then the part of a file that matters, and "
    "never the same thing twice. Run independent tool calls together. Every step is paid for "
    "with everything before it, so make each one count: collect the changes and look once at "
    "the finished piece, not after every change; test what could be wrong, not what you know; "
    "make nothing extra that was not asked for; cut long output before it reaches you. Check "
    "with the tools this computer and the project have: never download, install or compile one "
    "just to check, unless the user asked for it; say what was not run instead. What "
    "you save goes into the quality of the work itself. Stop servers and "
    "watchers you started before you finish."
)
SHELL_ASKS = (
    "Change files with Write and Edit, not through the shell: the user sees every shell "
    "command and has to agree to it. Use the shell for what only it can do, in few and short "
    "commands."
)
SHELL_FREE = "Change files with Write and Edit; keep the output of shell commands short."
AUTO_NOTE = (
    "Your actions are reviewed automatically. If one is blocked, do not work around it; "
    "continue with the rest and say what was blocked and why it is needed."
)

DEFERRED_NOTE = (
    "Actions that need approval are denied automatically in this session: when that "
    "happens, say what was blocked and why it is needed, then continue with the rest."
)
INLINE_NOTE = (
    "Actions that need approval are shown to the user while you wait, and run once they "
    "agree. If one is refused, do not work around it; continue with the rest and say so."
)
WATCH_SECONDS = 1.0
AUTO = "auto"
# How long after its end a session that broke off is still worth going on with. Claude Code
# keeps its own record of a session for 30 days unless the user changed that.
BROKEN_OFF_DAYS = 7
MAX_CHANGED_FILES = 200
SERVER_TRIES = 3  # starts of a session whose Maya or Studio connection does not come up
# When the context fills up again right after each summary, the task goes on with this much
# more room, each time it happens. The next task starts from the setting again.
MORE_ROOM = 100_000
MORE_ROOM_TRIES = 5
MORE_ROOM_EVENT = "context.more_room"
MORE_ROOM_PROMPT = (
    "Your context filled up again right after each summary, so you were interrupted. You have "
    "more room now. Look at what is already done, then go on with the request from there and "
    "finish it. Do not start over. Read large files in parts and only the lines you need, ask "
    "tools for less at once, and let a helper read what is long and tell you the result."
)
UNDONE_NOTE = (
    "Note from DevFlow: since your last answer the user undid changes you had made. Read a "
    "file again before you rely on what you remember of it."
)
LIBRARY_NOTE = (
    "devflow_library keeps reusable pieces from all of the user's projects. Before you build "
    "something of a general nature (a system, a framework, a builder script, an effect, a clip, "
    "a map kit), search it once, and take and adapt what fits. When you have made and checked "
    "something like that which other projects could use too, make it general (no names of this "
    "project, the settings at the top, a short description in it) and keep it with library_save. "
    "Nothing trivial and nothing that only this project needs. What comes from the library is "
    "tested: use it by its description, do not read or test its source."
)
STUDIO_SERVER = "devflow_studio"
STUDIO_NOTE = (
    "devflow_studio brings files of the project into the open Roblox place as real assets: "
    "studio_import_model takes the OBJ that shapes.save wrote in Maya, studio_upload_images takes "
    "PNG pictures, studio_install_kit puts a library kit there. Use these for every model, picture "
    "and kit. Never write mesh data, picture data or base64 into scripts, and do not rebuild a "
    "model out of parts because the import is not at hand. When Studio stops answering call "
    "studio_wait instead of going on without it. A game or a map is finished when you have played "
    "it: start the play mode, do every action of the game once as the player would, look at "
    "screen_capture after each (also at what an action leaves behind) and run studio_check in "
    "Edit, on the Server and on the Client. Repair what they show, then play once more."
)
LESSONS_EVENT = "task.lessons"  # the lessons the task's session has read, for later messages

READY_PICTURES = (
    "DevFlow has pictures ready that cost nothing and make a game document worth looking at: use "
    'three to six where they fit the game, such as a big one on the cover (<img class="back" '
    'src="devflow/pictures/FILE">, dimmed behind the title), a creature on its card, the world '
    "and the interface beside the art direction. They show a style, not this game: say so once in "
    "a caption. The user's own captures in the project come first. No need to look at them "
    "before: the overview shows them. model-modern-studs.jpg is a T-Rex. FILE is one of: "
)
FINISH_ROUNDS = 2
MAX_HOLES = 8  # security findings handed back at once


def _is_paper(intake: dict[str, Any]) -> bool:
    return is_paper([str(i) for i in intake.get("areas") or []])


FINISH_EVENT = "run.finishes_points"
FINISH_PROMPT = (
    "These points are still open: you reported them, or DevFlow found them in the scripts you "
    "wrote:\n\n{points}\n\n"
    "Finish them now, completely, and look at the result of each. If one cannot be done, find "
    "another way to what the user wants before you give it up. Then write the whole answer for "
    "the user once more, in their language and as if for the first time: it replaces the one "
    "before. Do not mention this message, but tell the user about a key they have to replace."
)
WATCHING_GUIDE = "devflow-watching"
INTERRUPTED_RESUME_PROMPT = (
    "DevFlow stopped while you were working on this task, before your previous turn "
    "finished, so nothing after that point was recorded. Check the current state of the "
    "workspace first, then continue the original task and finish it."
)
INTERRUPTED_RESTART_NOTE = (
    "Note: a previous attempt at this task was interrupted and may have left partial "
    "changes in the workspace. Check the current state before you start."
)

EventCallback = Callable[[RuntimeEvent], None]
# Selective learning hook, run after the outcome is recorded and before cleanup
# (spec 4.3). Returns a JSON-safe report.
Learner = Callable[[Task, TaskOutcome, str], dict[str, Any]]


@dataclass
class TaskSkills:
    folders: list[Path] = field(default_factory=list)
    guidance: list[str] = field(default_factory=list)


@dataclass
class InterpretSummary:
    task: Task
    brief: TaskBrief | None
    session: ExecutionSession
    result: RunResult
    warnings: list[str] = field(default_factory=list)


@dataclass
class RunSummary:
    task: Task
    session: ExecutionSession
    result: RunResult
    outcome: TaskOutcome | None = None
    approvals: list[Approval] = field(default_factory=list)


class ExecutionRunner:
    def __init__(
        self,
        db: Database,
        tasks: TaskService,
        approvals: ApprovalService,
        registry: RuntimeRegistry,
        learner: Learner | None = None,
        routing_rules: list[RoutingRule] | None = None,
        capabilities: CapabilityService | None = None,
        max_parallel: int = 2,
        wait_seconds: float = 1800,
        skills: SkillService | None = None,
        styles: Iterable[str] = (),
        images: ImageService | None = None,
        permission_mode: str | None = None,
        workers: bool = False,
        limits: LimitWaits | None = None,
        continue_minutes: int = 0,
        continue_max_tokens: int = 0,
    ) -> None:
        self.db = db
        self.tasks = tasks
        self.approvals = approvals
        self.registry = registry
        self.learner = learner
        self.routing_rules = routing_rules or []
        self.capabilities = capabilities
        self.programs = Programs(db, approvals, capabilities) if capabilities else None
        self.skills = skills
        self.styles = tuple(styles)  # how every run answers and writes code
        self.catalogue = Styles(db.path.parent)  # how what it makes can look
        self.images = images
        self.permission_mode = permission_mode  # for conversations that chose none
        self.workers = workers
        self.limits = limits or LimitWaits(db, tasks)
        self.continue_minutes = continue_minutes  # 0: every request starts a new session
        self.continue_max_tokens = continue_max_tokens
        self.max_parallel = max_parallel  # ORC-007; 0: no limit
        self.wait_seconds = wait_seconds
        self.poll_seconds = 1.0
        # Set by an entry point where someone can answer while a run waits: the web chat
        # or an interactive terminal. ``on_question`` is told about each open question.
        self.inline_approvals = False
        self.on_question: Callable[[Approval], None] | None = None
        # Where tasks without a project folder work, one folder per conversation. None: in
        # the folder this process runs in, which is what a terminal user expects.
        self.own_folders: Path | None = None

    # --- option checks ---------------------------------------------------------

    def check_options(
        self,
        runtime: str,
        *,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
    ) -> ValidatedRun:
        """Validate runtime options before any task is created."""
        adapter = self.registry.get(runtime)
        return adapter.validate(
            RunRequest(prompt="(option check)", model=model, effort=effort, cwd=cwd)
        )

    # --- routing ---------------------------------------------------------------

    def route_task(
        self, task_id: str, *, runtime: str, model: str | None, effort: str | None
    ) -> RouteDecision:
        """Fill the model and effort the user left open from the brief's rules.

        ``model``/``effort`` are the user's explicit choices and always win. A routed
        option the runtime rejects is dropped (the user's choice stays) and the reason
        is recorded. Emits ``task.routed`` when any rule is configured.
        """
        task = self.tasks.get(task_id)
        decision = route(self.routing_rules, task.brief, model=model, effort=effort)
        if decision.rule is not None and (decision.model, decision.effort) != (model, effort):
            try:
                self.check_options(runtime, model=decision.model, effort=decision.effort)
            except (UnsupportedOptionError, ValidationError) as exc:
                decision = RouteDecision(
                    decision.rule,
                    model,
                    effort,
                    [*decision.reasons, f"not applied: {exc}"],
                )
        if self.routing_rules:
            self.tasks.add_event(task_id, "task.routed", decision.payload())
        return decision

    # --- run -------------------------------------------------------------------

    def run_task(
        self,
        task_id: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        context_text: str | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
    ) -> RunSummary:
        task = self.tasks.get(task_id)
        if task.state not in (TaskState.RECEIVED, TaskState.PLANNING):
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value}; only new tasks can be started"
            )
        adapter = self.registry.get(runtime)
        workdir = cwd or self.work_folder(task)
        prompt = self._prompt(task, context_text, adapter)
        if adapter.capabilities().result_retrieval == "external":
            # The result comes back through the repository: the task id and delivery
            # instructions let the cloud session push a collectable branch
            # (see docs/routine-setup.md and collect_result).
            prompt = f"DevFlow task: {task.id}\n\n{prompt}\n\n{delivery_instructions(task.id)}"
        request = RunRequest(
            prompt=prompt,
            cwd=workdir,
            model=model,
            effort=effort,
            timeout_seconds=timeout_seconds,
            **self.launch_options(task, adapter, model),
        )
        validated = adapter.validate(request)
        status = adapter.describe()
        if not status.available:
            self.tasks.fail(task.id, f"runtime {runtime} unavailable: {status.detail}")
            raise RuntimeUnavailableError(f"{runtime}: {status.detail}")
        with self.db.transaction() as conn:
            tasks_repo.set_runtime(conn, task.id, runtime, validated.model, validated.effort)
        if task.state == TaskState.RECEIVED:
            self.tasks.transition(task.id, TaskState.PLANNING, reason="runtime selected")
        self.tasks.add_event(
            task.id,
            "task.plan",
            {
                "runtime": runtime,
                "model": validated.model,
                "model_status": validated.model_status,
                "effort": validated.effort,
                "effort_status": validated.effort_status,
                "cwd": str(workdir) if workdir else None,
                "warnings": validated.warnings,
            },
        )
        fresh = None
        previous = self._session_to_continue(task, adapter, validated)
        if previous is None:
            self._note_lessons(task.id, self._lessons_in_context(task.id))
        else:
            # The session knows everything up to here: only the new request goes in.
            prompt = self._prompt(task, self._news(task, previous), adapter, going_on=True)
            if self._undone_since(previous):
                prompt = f"{UNDONE_NOTE}\n\n{prompt}"
            going_on = {"prompt": prompt, "resume_session_id": previous.external_handle}
            fresh = validated
            validated = validated.model_copy(
                update={"request": request.model_copy(update=going_on)}
            )
            self.tasks.add_event(
                task.id,
                "task.continues_session",
                {"task_id": previous.task_id, "external_session_id": previous.external_handle},
            )
        return self._execute(task.id, adapter, validated, on_event, cancel, fresh=fresh)

    def _session_to_continue(
        self, task: Task, adapter: RuntimeAdapter, run: ValidatedRun
    ) -> ExecutionSession | None:
        """The conversation's last session, when going on with it is cheaper than a new one
        and nothing about it changed: it has read the project and knows what was said."""
        if not self.continue_minutes or task.conversation_id is None:
            return None
        if not adapter.capabilities().resume:
            return None
        with self.db.read() as conn:
            previous = sessions_repo.last_of_conversation(conn, task.conversation_id, task.id)
        if previous is None or not _resumable_session(previous) or not previous.ended_at:
            return None
        if previous.metadata.get("fingerprint") != self._fingerprint(task, adapter.name, run):
            return None
        size = (previous.metadata.get("metrics") or {}).get("context_tokens")
        if not isinstance(size, int) or size > self.continue_max_tokens:
            return None
        age = utcnow() - datetime.fromisoformat(previous.ended_at)
        # What broke off is worth more than its price: nobody else knows how far it got.
        broken = previous.state != SessionState.COMPLETED
        limit = (
            timedelta(days=BROKEN_OFF_DAYS) if broken else timedelta(minutes=self.continue_minutes)
        )
        return previous if age <= limit else None

    def _fingerprint(self, task: Task, runtime: str, run: ValidatedRun) -> str:
        """What a session was started with. Another model, tool or instruction means that
        everything is read again at full price, or that the old one no longer applies."""
        r = run.request
        instructions = None
        if task.project_id:
            with self.db.read() as conn:
                project = projects_repo.get(conn, task.project_id)
            instructions = [project.description, project.instructions]
        parts = [
            runtime,
            run.model,
            run.effort,
            str(r.cwd),
            r.append_system_prompt,
            sorted(r.mcp_servers),
            sorted(r.mcp_allowed_tools),
            sorted(r.mcp_denied_tools),
            r.workers,
            r.approval_server is not None,
            instructions,
        ]
        text = json.dumps(parts, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()

    def _lessons_in_context(self, task_id: str) -> list[str]:
        with self.db.read() as conn:
            built = events_repo.latest_payload(conn, task_id, "context.built") or {}
        return [
            i
            for part in built.get("sections") or []
            if part.get("name") == "validated_knowledge" and part.get("chars")
            for i in part.get("items") or []
        ]

    def _note_lessons(self, task_id: str, ids: list[str]) -> None:
        if ids:
            self.tasks.add_event(task_id, LESSONS_EVENT, {"ids": ids})

    def _news(self, task: Task, previous: ExecutionSession) -> str | None:
        """What a session that goes on has not read yet: lessons learned since it started or
        that only matter for this request, and which of the ones it read no longer hold."""
        with self.db.read() as conn:
            read = events_repo.latest_payload(conn, previous.task_id, LESSONS_EVENT) or {}
            known = [str(i) for i in read.get("ids") or []]
            intake = recorded_intake(conn, task.id) or Intake()
            fitting = experience_repo.for_request(
                conn,
                f"{task.request_text}\n\n{intake.english}",
                project_id=task.project_id,
                areas=intake.areas,
                styles=[s.id for s in self._styles_now(conn, task)],
            )
            gone = [
                r.statement
                for r in experience_repo.of_ids(conn, known)
                if r.status != KnowledgeStatus.VALIDATED
            ]
        new = [r for r in fitting if r.id not in known]
        self._note_lessons(task.id, [*known, *(r.id for r in new)])
        parts = [experience_section(new)] if new else []
        if gone:
            parts.append("These rules no longer hold:\n" + "\n".join(f"- {s}" for s in gone))
        return "\n\n".join(parts) or None

    def _styles_now(self, conn: sqlite3.Connection, task: Task) -> list[Style]:
        """The styles that hold for the task: its own and those of the conversation so far."""
        asked = events_repo.payloads_of_conversation(conn, task, INTAKE_EVENT)
        return styles_of(asked, self.catalogue.all())

    def _undone_since(self, previous: ExecutionSession) -> bool:
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT 1 FROM events e JOIN tasks t ON t.id = e.task_id"
                " WHERE t.conversation_id = (SELECT conversation_id FROM tasks WHERE id = ?)"
                " AND e.kind = ? AND e.created_at > ?",
                (previous.task_id, REVERTED_EVENT, previous.started_at),
            ).fetchone()
        return row is not None

    def resume_task(
        self,
        task_id: str,
        *,
        context_text: str | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
        force: bool = False,
    ) -> RunSummary:
        """Continue a task paused for approvals, or one whose run was interrupted.

        Approvals: the same runtime session continues with the approved rules.
        Interrupted (DevFlow stopped mid-run): the runtime session continues if it had
        started and the runtime can resume; otherwise the request runs again from the
        start. Either way the runtime is told to check the workspace first, because the
        interrupted run may have left partial changes. ``context_text`` is used only for
        a restart from the start. An interrupted run whose runtime process is still
        alive is refused unless ``force`` is set, so two processes never work on the
        same workspace at once.
        """
        task = self.tasks.get(task_id)
        if self.tasks.has_event(task_id, "workflow.started"):
            raise InvalidTransitionError(
                f"task {task_id} runs a workflow; continue it with `devflow workflow resume`"
            )
        if task.state != TaskState.AWAITING_APPROVAL:
            return self._resume_interrupted(
                task,
                context_text=context_text,
                on_event=on_event,
                cancel=cancel,
                timeout_seconds=timeout_seconds,
                force=force,
            )
        task_approvals = self.approvals.list_approvals(task_id=task_id)
        pending = [a for a in task_approvals if a.state == ApprovalState.PENDING]
        if pending:
            ids = ", ".join(a.id for a in pending)
            raise ValidationError(f"decide the pending approvals first: {ids}")
        with self.db.read() as conn:
            sessions = sessions_repo.list_for_task(conn, task_id)
        previous = next((s for s in reversed(sessions) if _resumable_session(s)), None)
        if previous is None or task.runtime is None:
            raise ValidationError(f"task {task_id} has no runtime session to resume")
        adapter = self.registry.get(task.runtime)
        if not adapter.capabilities().resume:
            raise ValidationError(f"runtime {task.runtime} cannot resume sessions")
        latest = [
            a
            for a in task_approvals
            if a.session_id == previous.id and not a.resolution_hint.get("inline")
        ]
        approved_rules = _unique(
            str(a.resolution_hint["allow_rule"])
            for a in task_approvals
            if a.state == ApprovalState.APPROVED and a.resolution_hint.get("allow_rule")
        )
        prompt = resume_prompt(latest)
        request = RunRequest(
            prompt=prompt,
            cwd=self._session_cwd(previous) or self.work_folder(task),
            model=task.requested_model,
            effort=task.requested_effort,
            resume_session_id=previous.external_handle,
            extra_allowed_tools=approved_rules,
            timeout_seconds=timeout_seconds,
            **self.launch_options(task, adapter, task.requested_model),
        )
        validated = adapter.validate(request)
        self.tasks.add_event(
            task.id,
            "task.resume",
            {"external_session_id": previous.external_handle, "allowed": approved_rules},
        )
        return self._execute(task.id, adapter, validated, on_event, cancel)

    def stopped_before_work(self, task_id: str) -> bool:
        """Whether DevFlow ended while the task was still being prepared: reading the
        request, or waiting for an answer about skills. Then nothing is there to continue."""
        self.tasks.recover_interrupted()
        if self.tasks.get(task_id).state != TaskState.PLANNING:
            return False
        with self.db.read() as conn:
            sessions = sessions_repo.list_for_task(conn, task_id)
        return self.tasks.is_interrupted(task_id) and not any(
            _resumable_session(s) for s in sessions
        )

    def _resume_interrupted(
        self,
        task: Task,
        *,
        context_text: str | None,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
        timeout_seconds: int | None,
        force: bool,
    ) -> RunSummary:
        # Recovery is idempotent; running it here means the user need not run it first.
        self.tasks.recover_interrupted()
        task = self.tasks.get(task.id)
        resumable = (
            TaskState.INTERPRETING,
            TaskState.PLANNING,
            TaskState.EXECUTING,
            TaskState.VALIDATING,
        )
        if task.state not in resumable or not self.tasks.is_interrupted(task.id):
            raise InvalidTransitionError(
                f"task {task.id} is {task.state.value}; only tasks awaiting approval or "
                "interrupted tasks resume"
            )
        runtime = task.runtime
        if runtime is None:
            raise ValidationError(f"task {task.id} never chose a runtime; run it again")
        if task.state == TaskState.INTERPRETING:
            # The interpretation was cut off; carry on without a brief.
            task = self.tasks.transition(
                task.id, TaskState.PLANNING, reason="interpretation interrupted; no brief"
            )
        adapter = self.registry.get(runtime)
        if adapter.capabilities().result_retrieval == "external":
            raise ValidationError(
                f"runtime {task.runtime} runs outside DevFlow; check the cloud session on "
                "claude.ai, then collect or cancel the task"
            )
        with self.db.read() as conn:
            sessions = sessions_repo.list_for_task(conn, task.id)
        if not force:
            refuse_if_orphan_running(sessions)
        previous = next((s for s in reversed(sessions) if _resumable_session(s)), None)
        approved_rules = _unique(
            str(a.resolution_hint["allow_rule"])
            for a in self.approvals.list_approvals(task_id=task.id)
            if a.state == ApprovalState.APPROVED and a.resolution_hint.get("allow_rule")
        )
        continue_session = previous is not None and adapter.capabilities().resume
        if continue_session:
            assert previous is not None
            prompt = INTERRUPTED_RESUME_PROMPT
            cwd = self._session_cwd(previous) or self.work_folder(task)
        else:
            prompt = f"{INTERRUPTED_RESTART_NOTE}\n\n{self._prompt(task, context_text, adapter)}"
            self._note_lessons(task.id, self._lessons_in_context(task.id))
            cwd = self.work_folder(task)
        request = RunRequest(
            prompt=prompt,
            cwd=cwd,
            model=task.requested_model,
            effort=task.requested_effort,
            resume_session_id=previous.external_handle if continue_session and previous else None,
            extra_allowed_tools=approved_rules,
            timeout_seconds=timeout_seconds,
            **self.launch_options(task, adapter, task.requested_model),
        )
        validated = adapter.validate(request)
        status = adapter.describe()
        if not status.available:
            raise RuntimeUnavailableError(f"{task.runtime}: {status.detail}")
        self.tasks.add_event(
            task.id,
            "task.resume",
            {
                "after": "interrupted",
                "mode": "continue_session" if continue_session else "restart",
                "external_session_id": request.resume_session_id,
                "allowed": approved_rules,
            },
        )
        return self._execute(task.id, adapter, validated, on_event, cancel)

    def interpret_task(
        self,
        task_id: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        context_text: str | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
        cwd: Path | None = None,
    ) -> InterpretSummary:
        """Turn a new task's request into a checked TaskBrief (spec 5.2).

        One read-only runtime call with BRIEF_SCHEMA. The task moves received ->
        interpreting -> planning; if no usable brief comes back it still reaches
        planning, without a brief, and the reasons are recorded.
        """
        task = self.tasks.get(task_id)
        if task.state != TaskState.RECEIVED:
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value}; only new tasks are interpreted"
            )
        return self._interpret(
            task,
            runtime=runtime,
            prompt=interpretation_prompt(task, context_text),
            note=INTERPRETER_NOTE,
            previous=None,
            model=model,
            effort=effort,
            on_event=on_event,
            cancel=cancel,
            timeout_seconds=timeout_seconds,
            cwd=cwd,
        )

    def revise_task(
        self,
        task_id: str,
        feedback: str,
        *,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        context_text: str | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        timeout_seconds: int | None = None,
        cwd: Path | None = None,
    ) -> InterpretSummary:
        """Revise a planning task's brief with the changes a plan review asked for.

        Same read-only call as :meth:`interpret_task`, given the brief the user saw
        and their feedback. The task moves planning -> interpreting -> planning. The
        revised brief keeps the user's earlier answers; if no usable brief comes back
        the earlier one stays. Each attempt is recorded as a ``plan.revised`` event.
        """
        task = self.tasks.get(task_id)
        if task.state != TaskState.PLANNING or task.brief is None:
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value}; only a planned task with a brief "
                "can be revised"
            )
        if not feedback.strip():
            raise ValidationError("say what to change in the plan")
        return self._interpret(
            task,
            runtime=runtime,
            prompt=revision_prompt(task, task.brief, redact_text(feedback.strip()), context_text),
            note=REVISION_NOTE,
            previous=task.brief,
            model=model,
            effort=effort,
            on_event=on_event,
            cancel=cancel,
            timeout_seconds=timeout_seconds,
            cwd=cwd,
        )

    def _interpret(
        self,
        task: Task,
        *,
        runtime: str,
        prompt: str,
        note: str,
        previous: TaskBrief | None,
        model: str | None,
        effort: str | None,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
        timeout_seconds: int | None,
        cwd: Path | None,
    ) -> InterpretSummary:
        adapter = self.registry.get(runtime)
        caps = adapter.capabilities()
        if not caps.structured_output or caps.result_retrieval != "inline":
            raise ValidationError(
                f"runtime {runtime} cannot return a structured brief to DevFlow; interpret "
                "with a local runtime such as claude-cli"
            )
        attached = self._attachment_text(task)
        if attached:
            prompt = f"{prompt}\n\n{attached}"
        request = RunRequest(
            prompt=prompt,
            cwd=cwd or self.work_folder(task),  # where the work will run
            model=model,
            effort=effort,
            output_schema=BRIEF_SCHEMA,
            append_system_prompt=note.format(task_id=task.id),
            timeout_seconds=timeout_seconds,
            tools=READ_ONLY_TOOLS,
            add_dirs=self.attachment_dirs(task),
        )
        validated = adapter.validate(request)
        status = adapter.describe()
        if not status.available:
            raise RuntimeUnavailableError(f"{runtime}: {status.detail}")
        self.tasks.transition(
            task.id,
            TaskState.INTERPRETING,
            reason=f"{'revising the plan' if previous else 'interpreting'} on {runtime}",
        )
        with self._lease(task.id):
            session_id = self._open_session(task.id, adapter, validated, purpose="interpret")
            try:
                result = adapter.execute(
                    validated, self._sink(task.id, session_id, on_event), cancel
                )
            except Exception as exc:
                self._finish_session(session_id, SessionState.FAILED, None)
                self.tasks.fail(task.id, f"runtime error during interpretation: {exc}")
                raise
            state = {
                "succeeded": SessionState.COMPLETED,
                "cancelled": SessionState.CANCELLED,
            }.get(result.status, SessionState.FAILED)
            self._finish_session(session_id, state, result)
            with self.db.transaction() as conn:
                sessions_repo.set_learning_state(conn, session_id, LearningState.SKIPPED)
            report = adapter.cleanup(result)
            with self.db.transaction() as conn:
                sessions_repo.set_cleanup(conn, session_id, CleanupState.DONE, report.model_dump())
            self.tasks.add_event(
                task.id, "session.cleanup", report.model_dump(), session_id=session_id
            )
            brief: TaskBrief | None = None
            warnings: list[str] = []
            if result.status == "cancelled":
                self.tasks.transition(
                    task.id, TaskState.CANCELLED, reason=result.error or "cancelled"
                )
            else:
                if result.status == "succeeded":
                    models = ", ".join(result.effective_models) or validated.model or "default"
                    brief, warnings = parse_brief(
                        result.structured_output, source=f"{runtime} ({models})"
                    )
                else:
                    warnings = [result.error or f"interpretation {result.status}"]
                if brief is not None and previous is not None:
                    brief = brief.model_copy(update={"clarifications": previous.clarifications})
                if brief is not None and brief.capability_needs:
                    brief = brief.model_copy(
                        update={"capability_needs": self.check_needs(task, brief, adapter)}
                    )
                    self.tasks.add_event(
                        task.id,
                        NEEDS_EVENT,
                        event_payload(brief.capability_needs),
                        session_id=session_id,
                    )
                if previous is not None:
                    self.tasks.add_event(
                        task.id,
                        REVISED_EVENT,
                        {"revised": brief is not None, "warnings": warnings},
                        session_id=session_id,
                    )
                if brief is not None:
                    with self.db.transaction() as conn:
                        tasks_repo.set_brief(conn, task.id, brief)
                    self.tasks.add_event(
                        task.id,
                        "task.brief",
                        {
                            "summary": brief.summary,
                            "domain": brief.domain,
                            "complexity": brief.complexity,
                            "blocking_questions": brief.blocking_questions,
                            "acceptance_criteria": len(brief.acceptance_criteria),
                            "subtasks": len(brief.subtasks),
                            "warnings": warnings,
                        },
                        session_id=session_id,
                    )
                else:
                    self.tasks.add_event(
                        task.id,
                        "interpretation.failed",
                        {"reasons": warnings},
                        session_id=session_id,
                    )
                if brief is not None:
                    reason = "revised brief recorded" if previous else "brief recorded"
                elif previous is not None:
                    reason = "no usable revision; the earlier brief stays"
                else:
                    reason = "no usable brief; continuing without"
                self.tasks.transition(task.id, TaskState.PLANNING, reason=reason)
        with self.db.read() as conn:
            session = sessions_repo.get(conn, session_id)
        return InterpretSummary(
            task=self.tasks.get(task.id),
            brief=brief,
            session=session,
            result=result,
            warnings=warnings,
        )

    def collect_result(
        self,
        task_id: str,
        *,
        remote: str = "origin",
        base_branch: str | None = None,
        repo: GitRepo | None = None,
    ) -> RunSummary | None:
        """Complete a dispatched cloud task from the branch it pushed.

        Returns None, changing nothing, while the remote does not have the branch yet.
        """
        task = self.tasks.get(task_id)
        with self.db.read() as conn:
            sessions = sessions_repo.list_for_task(conn, task_id)
        session = next(
            (
                s
                for s in reversed(sessions)
                if s.state == SessionState.RUNNING and s.metadata.get("external")
            ),
            None,
        )
        if task.state != TaskState.EXECUTING or session is None:
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value} with no dispatched cloud session; "
                "only dispatched tasks have a result to collect"
            )
        if repo is None:
            root = self._project_root(task)
            if root is None:
                raise ValidationError(
                    "collecting needs the project's git checkout; set the project's folder "
                    "with `devflow project add --path`"
                )
            repo = GitRepo(root)
        with self._lease(task_id):
            found = fetch_branch_result(repo, task_id, remote=remote, base_branch=base_branch)
            if found is None:
                return None
            adapter = self._adapter_or_none(session.runtime)
            profile = getattr(adapter, "profile", None)
            outcome = build_branch_outcome(
                task_id,
                found,
                runtime=session.runtime,
                declared_model=getattr(profile, "declared_model", None),
                declared_effort=getattr(profile, "declared_effort", None),
                session_url=session.external_url,
            )
            self.tasks.add_event(
                task_id,
                "result.collected",
                {
                    "branch": found.branch,
                    "remote": found.remote,
                    "head_sha": found.head_sha,
                    "base_branch": found.base_branch,
                    "commit_count": found.commit_count,
                    "files": len(outcome.changed_files),
                    "outcome_file": found.outcome is not None,
                },
                session_id=session.id,
            )
            text = response_text(found)
            self.tasks.add_event(
                task_id,
                "task.response",
                {"text": text[:MAX_RESPONSE_EVENT_CHARS], "warnings": []},
                session_id=session.id,
            )
            self.tasks.transition(task_id, TaskState.VALIDATING, reason="result branch collected")
            outcome = self.tasks.record_outcome(outcome)
            self.tasks.transition(task_id, TaskState.COMPLETED, reason="outcome recorded")
            with self.db.transaction() as conn:
                sessions_repo.update_runtime_info(
                    conn, session.id, metadata={"collected_at": utcnow_iso()}
                )
                sessions_repo.set_state(conn, session.id, SessionState.COMPLETED)
            self._learn(task_id, session.id, outcome)
            result = RunResult(
                status="succeeded",
                runtime=session.runtime,
                external_session_id=session.external_handle,
                external_url=session.external_url,
                requested_model=task.requested_model,
                requested_effort=task.requested_effort,
                text=text,
                structured_output=found.outcome,
                warnings=[
                    f"collected from {found.remote}/{found.branch}; DevFlow did not read the "
                    "cloud session itself"
                ],
            )
            report = adapter.cleanup(result) if adapter is not None else CleanupReport()
            report.retained.append(
                f"branch {found.branch} on {found.remote} (DevFlow never deletes branches)"
            )
            with self.db.transaction() as conn:
                sessions_repo.set_cleanup(conn, session.id, CleanupState.DONE, report.model_dump())
            self.tasks.add_event(
                task_id, "session.cleanup", report.model_dump(), session_id=session.id
            )
            with self.db.read() as conn:
                stored_session = sessions_repo.get(conn, session.id)
            return RunSummary(
                task=self.tasks.get(task_id),
                session=stored_session,
                result=result,
                outcome=outcome,
            )

    def _adapter_or_none(self, name: str) -> RuntimeAdapter | None:
        try:
            return self.registry.get(name)
        except DevFlowError:
            return None

    # --- shared execution path -----------------------------------------------

    def _execute(
        self,
        task_id: str,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
        *,
        fresh: ValidatedRun | None = None,
    ) -> RunSummary:
        """``fresh``: the same request for a new session, should the one ``run`` goes on
        with be gone."""
        cancel = cancel or CancelToken()
        with self._lease(task_id) as owner:
            self.take_slot(task_id, owner, run.request.cwd, cancel, on_event)
            if self.tasks.get(task_id).state != TaskState.EXECUTING:  # interrupted runs stay
                self.tasks.transition(
                    task_id, TaskState.EXECUTING, reason=f"running on {adapter.name}"
                )
            session_id = self._open_session(task_id, adapter, run)
            snapshot(self.tasks, task_id, run.request.cwd, "before", cancel)
            try:
                cancel.check()
                result = self._run_work(adapter, run, task_id, session_id, on_event, cancel)
                cancel.check()
                if fresh is not None and result.error_type == "session_gone":
                    self._finish_session(session_id, SessionState.FAILED, result)
                    run = fresh
                    self._note_lessons(task_id, self._lessons_in_context(task_id))
                    session_id = self._open_session(task_id, adapter, run)
                    result = self._run_work(adapter, run, task_id, session_id, on_event, cancel)
                session_id, run, result = self._finish_open_points(
                    task_id, adapter, session_id, run, result, on_event, cancel
                )
            except AbandonedError:  # its records are closed already
                raise
            except Exception as exc:
                cancel.check()  # given up long ago: its failure is not recorded either
                snapshot(self.tasks, task_id, run.request.cwd, "after", cancel)
                self._finish_session(session_id, SessionState.FAILED, None)
                self.tasks.fail(task_id, f"runtime error: {exc}")
                raise
            snapshot(self.tasks, task_id, run.request.cwd, "after", cancel)
            cancel.check()
            return self._settle(task_id, session_id, adapter, run, result)

    def _finish_open_points(
        self,
        task_id: str,
        adapter: RuntimeAdapter,
        session_id: str,
        run: ValidatedRun,
        result: RunResult,
        on_event: EventCallback | None,
        cancel: CancelToken,
    ) -> tuple[str, ValidatedRun, RunResult]:
        """Let the session go on with points of the request it reported as unfinished.

        At most FINISH_ROUNDS times, only while their number shrinks, and never for what
        only the user can clear. A round that breaks off does not undo the work before it."""
        before = None
        started = time.time() - self._age_of(session_id)
        for number in range(1, FINISH_ROUNDS + 1):
            points = [p for p in unfinished(result.structured_output) if not p["blocked"]]
            holes = self._holes(run.request.cwd, started)
            points += [{"point": h, "why": "", "blocked": False} for h in holes]
            if (
                result.status != "succeeded"
                or not points
                or (before is not None and len(points) >= before)
                or result.permission_denials
                or not result.external_session_id
                or not adapter.capabilities().resume
            ):
                break
            before = len(points)
            self.tasks.add_event(
                task_id, FINISH_EVENT, {"round": number, "points": [p["point"] for p in points]}
            )
            self._skills_for(self.tasks.get(task_id), adapter)  # the last run took its copy away
            listed = "\n".join(
                f"- {p['point']}" + (f" ({p['why']})" * bool(p["why"])) for p in points
            )
            request = run.request.model_copy(
                update={
                    "prompt": FINISH_PROMPT.format(points=listed),
                    "resume_session_id": result.external_session_id,
                }
            )
            again = run.model_copy(update={"request": request})
            next_id = self._open_session(task_id, adapter, again)
            try:
                more = self._run_work(adapter, again, task_id, next_id, on_event, cancel)
            except AbandonedError:
                raise
            except Exception as exc:
                log.exception("task %s could not go on with its open points", task_id)
                more = result.model_copy(update={"status": "failed", "error": str(exc)})
            if more.status not in ("succeeded", "cancelled"):
                self._finish_session(next_id, SessionState.FAILED, more)
                warning = f"DevFlow could not have the open points finished: {more.error}"
                result = result.model_copy(update={"warnings": [*result.warnings, warning]})
                break
            self._finish_session(session_id, SessionState.COMPLETED, result)
            with self.db.transaction() as conn:
                sessions_repo.set_learning_state(conn, session_id, LearningState.SKIPPED)
            session_id, run, result = next_id, again, _joined(result, more)
        if result.status == "succeeded" and (holes := self._holes(run.request.cwd, started)):
            left = "Security, still open in the code: " + " | ".join(holes)
            result = result.model_copy(update={"warnings": [*result.warnings, left]})
        return session_id, run, result

    @staticmethod
    def _holes(cwd: Path | None, since: float) -> list[str]:
        """What a cheater could use in the Luau scripts written since then."""
        if cwd is None:
            return []
        try:
            return [h.text for h in luau_guard.check_folder(cwd, since=since)[:MAX_HOLES]]
        except Exception:  # a check must not cost the work it looks at
            log.warning("could not check the scripts in %s", cwd, exc_info=True)
            return []

    def _age_of(self, session_id: str) -> float:
        """Seconds since a session was opened."""
        with self.db.read() as conn:
            opened = sessions_repo.get(conn, session_id).started_at
        return max(0.0, (utcnow() - datetime.fromisoformat(opened)).total_seconds()) + 2

    # --- primitives for multi-step runs (workflows) -----------------------------

    def lease(self, task_id: str) -> AbstractContextManager[str]:
        """Hold the task's lease (renewed in the background) for a multi-step run."""
        return self._lease(task_id)

    def take_slot(
        self,
        task_id: str,
        owner: str,
        cwd: Path | None,
        cancel: CancelToken | None,
        on_event: EventCallback | None = None,
    ) -> None:
        """Wait for a run slot and the task's work tree (ORC-007), holding the lease.

        A task that cannot start in time, or is cancelled while it waits, ends failed
        or cancelled, and BusyError says why."""
        try:
            self.tasks.claim_slot(
                task_id,
                owner,
                workspace_key(cwd),
                max_parallel=self.max_parallel,
                wait_seconds=self.wait_seconds,
                poll_seconds=self.poll_seconds,
                cancel=cancel,
                on_wait=_wait_notice(on_event),
            )
        except BusyError as exc:
            if not is_terminal(self.tasks.get(task_id).state):
                if cancel is not None and cancel.cancelled:
                    self.tasks.transition(task_id, TaskState.CANCELLED, reason=str(exc))
                else:
                    self.tasks.fail(task_id, str(exc))
            raise

    def run_session(
        self,
        task_id: str,
        adapter: RuntimeAdapter,
        request: RunRequest,
        *,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        purpose: str = "execute",
    ) -> tuple[ExecutionSession, ValidatedRun, RunResult]:
        """One runtime call as a step of a larger run. The caller holds the lease and
        owns the task's state; this records the session, the reply and the cleanup.
        Only ``execute`` calls produce the task's reply; other purposes (research) are
        never resumed as the task's session."""
        validated = adapter.validate(request)
        session_id = self._open_session(task_id, adapter, validated, purpose=purpose)
        cancel = cancel or CancelToken()
        tracked = request.cwd if purpose == "execute" else None
        snapshot(self.tasks, task_id, tracked, "before", cancel)
        try:
            cancel.check()
            result = self._run_work(adapter, validated, task_id, session_id, on_event, cancel)
            cancel.check()
        except AbandonedError:  # its records are closed already
            raise
        except Exception:
            cancel.check()  # given up long ago: its failure is not recorded either
            snapshot(self.tasks, task_id, tracked, "after", cancel)
            self._finish_session(session_id, SessionState.FAILED, None)
            raise
        snapshot(self.tasks, task_id, tracked, "after", cancel)
        cancel.check()
        state = {
            "succeeded": SessionState.COMPLETED,
            "cancelled": SessionState.CANCELLED,
        }.get(result.status, SessionState.FAILED)
        self._finish_session(session_id, state, result)
        if result.status == "succeeded" and purpose == "execute":
            self._emit_response(task_id, session_id, result)
        if purpose != "execute":
            with self.db.transaction() as conn:
                sessions_repo.set_learning_state(conn, session_id, LearningState.SKIPPED)
        report = adapter.cleanup(result)
        with self.db.transaction() as conn:
            sessions_repo.set_cleanup(conn, session_id, CleanupState.DONE, report.model_dump())
        self.tasks.add_event(task_id, "session.cleanup", report.model_dump(), session_id=session_id)
        with self.db.read() as conn:
            session = sessions_repo.get(conn, session_id)
        return session, validated, result

    def request_approvals(
        self, task_id: str, session_id: str, adapter: RuntimeAdapter, result: RunResult
    ) -> list[Approval]:
        return self._request_approvals(task_id, session_id, adapter, result)

    def learn(self, task_id: str, session_id: str, outcome: TaskOutcome) -> None:
        self._learn(task_id, session_id, outcome)

    def mode_of(self, task: Task) -> str | None:
        """How far the runtime may go without asking: the conversation's choice."""
        if task.conversation_id is None:
            return self.permission_mode
        with self.db.read() as conn:
            chosen = conversations_repo.get(conn, task.conversation_id).permission_mode
        return chosen or self.permission_mode

    def launch_options(
        self, task: Task, adapter: RuntimeAdapter, model: str | None
    ) -> dict[str, Any]:
        """What every run of a task's own work gets: the approved MCP servers with their
        tool rules, how approvals work, the helpers, and what DevFlow knows about the
        applications."""
        # Asked of the installed version, not assumed: it decides on helpers and live messages.
        caps = adapter.describe().capabilities
        mode = self.mode_of(task)
        auto = mode == AUTO
        launch = self._mcp_servers(task, adapter, auto=auto)
        areas = self._areas(task)
        built = self._built(task)
        paper = bool(built) and _is_paper(built[-1])
        if paper:  # nothing is made in Maya or Studio, unless the request speaks of them
            named = {n for p in built for n in p.get("programs") or []}
            for name, app in APP_OF.items():
                if name not in named and app.server in launch.servers:
                    del launch.servers[app.server]
                    launch.allowed = [
                        a for a in launch.allowed if not a.startswith(f"mcp__{app.server}__")
                    ]
        env = {"DEVFLOW_HOME": str(self.db.path.parent), "DEVFLOW_TASK_ID": task.id}
        folder = self.work_folder(task)
        watched = self._sent_media(task)
        if (
            folder is not None
            and caps.mcp == "devflow"
            and (watched or any(a.media for a in areas))
        ):
            launch.servers[MEDIA_SERVER] = {
                **own_command("mcp-server", "media", "--folder", str(folder)),
                "env": {**env, "DEVFLOW_MEDIA_ASK": "0" if auto else "1"},
            }
            launch.allowed.append(f"mcp__{MEDIA_SERVER}__*")
        if folder is not None and caps.mcp == "devflow" and built and not paper:
            launch.servers[LIBRARY_SERVER] = {
                **own_command("mcp-server", "library", "--folder", str(folder)),
                "env": env,
            }
            launch.allowed.append(f"mcp__{LIBRARY_SERVER}__*")
        self._with_studio(launch, task, folder, auto)
        skills = self._skills_for(task, adapter)
        inline = self.inline_approvals and caps.inline_approvals
        note = WORKER_NOTE.format(
            approvals=AUTO_NOTE if auto else INLINE_NOTE if inline else DEFERRED_NOTE,
            shell=SHELL_FREE if auto else SHELL_ASKS,
        )
        seen = any(a.seen for a in areas)
        code = any(a.id == "programming" for a in self._areas(task))
        helpers = team(model, critic=seen, reviewer=code) if self.workers and caps.workers else {}
        if paper:
            helpers = {}  # one voice, and a page of text costs less than explaining it
        guidance = [note, *([TEAM_GUIDANCE] if helpers else [])]
        if paper and "game_design" in {a.id for a in areas} and MEDIA_SERVER in launch.servers:
            guidance.append(self._ready_pictures())
        if CRITIC in helpers:
            guidance.append(CRITIC_NOTE)
        if REVIEWER in helpers:
            guidance.append(REVIEWER_NOTE)
        if LIBRARY_SERVER in launch.servers:
            guidance.append(LIBRARY_NOTE)
        if STUDIO_SERVER in launch.servers:
            guidance.append(STUDIO_NOTE)
        if caps.result_retrieval == "inline":
            guidance.append(REPORT_NOTE)
            if MEDIA_SERVER in launch.servers:
                guidance.append(MADE_NOTE)
        return {
            "mcp_servers": launch.servers,
            "mcp_allowed_tools": launch.allowed,
            "mcp_denied_tools": launch.denied,
            "append_system_prompt": "\n\n".join(
                [*guidance, *launch.guidance, *skills.guidance, *style_guidance(self.styles)]
            ),
            "permission_mode": mode,
            "workers": helpers,
            "live": caps.live_messages,
            "add_dirs": [
                *(self.attachment_dirs(task) if caps.local_files else []),
                *skills.folders,
            ],
            "approval_server": {
                **own_command("mcp-server", "approvals"),
                "env": env,
            }
            if inline
            else None,
        }

    def _ready_pictures(self) -> str:
        """A game document shows how the game is to look, without anything being drawn."""
        shown = [
            s.picture
            for s in self.catalogue.all()
            if s.kind in ("model", "world", "light", "ui", "vfx")
            and (PICTURES_OF_STYLES / s.picture).is_file()
        ]
        return READY_PICTURES + ", ".join(shown)

    def _with_studio(
        self, launch: LaunchServers, task: Task, folder: Path | None, auto: bool
    ) -> None:
        """DevFlow's own tools for Studio, and Studio's behind a connection that heals."""
        studio = launch.servers.get(ROBLOX.server)
        if studio is None:
            return
        env = {
            "DEVFLOW_HOME": str(self.db.path.parent),
            "DEVFLOW_TASK_ID": task.id,
            "DEVFLOW_STUDIO_SERVER": json.dumps(studio),
        }
        if folder is not None:
            launch.servers[STUDIO_SERVER] = {
                **own_command("mcp-server", "studio", "--folder", str(folder)),
                "env": env,
            }
            # It runs fixed code of DevFlow's own that adds to the place and can be undone.
            free = auto or f"mcp__{ROBLOX.server}__*" in launch.allowed
            launch.allowed.append(f"mcp__{STUDIO_SERVER}__{'*' if free else 'studio_wait'}")
        launch.servers[ROBLOX.server] = {**own_command("mcp-server", "studio-link"), "env": env}

    def _built(self, task: Task) -> list[dict[str, Any]]:
        """The requests of the conversation up to now that build something. What a session is
        given follows them, and it must not come and go with every message: that ends the
        session. Only a document stands apart: it needs nothing of what a game needs."""
        with self.db.read() as conn:
            found = events_repo.payloads_of_conversation(conn, task, INTAKE_EVENT)
        built = [p for p in found if p.get("kind") in BUILDING]
        now = _is_paper(built[-1]) if built else False
        return [p for p in built if _is_paper(p) == now]

    def _areas(self, task: Task) -> list[Area]:
        """The areas of the whole conversation up to now."""
        ids = dict.fromkeys(i for p in self._built(task) for i in p.get("areas") or [])
        return [AREAS_BY_ID[i] for i in ids if i in AREAS_BY_ID]

    def _skills_for(self, task: Task, adapter: RuntimeAdapter) -> TaskSkills:
        """The task's own copy of the installed skills (SKL-006) and DevFlow's guides."""
        out = TaskSkills()
        if self.skills is None:
            return out
        if not adapter.capabilities().skills:
            return out
        named = {i for p in self._built(task) for i in p.get("styles") or []}
        guides = sorted(
            {guide for a in self._areas(task) for guide in a.guides}
            | ({WATCHING_GUIDE} if self._sent_media(task) else set())
            | {
                s.guide
                for s in (self.catalogue.all() if named else [])
                if s.id in named and s.guide and (GUIDES / s.guide).is_dir()
            }
        )
        try:
            found = self.skills.for_run(task, guides)
        except OSError as exc:  # a locked or full disk must not stop the work
            log.warning("skills of task %s could not be prepared: %s", task.id, exc)
            found = RunSkills(notes=[f"installed skills left out: {exc}"])
        if found.names or found.notes:
            self.tasks.add_event(
                task.id, "skills.ready", {"names": found.names, "notes": found.notes}
            )
        if found.folder is not None:
            out.folders.append(found.folder)
        if found.folder is not None and guides:
            out.guidance.append(
                f"DevFlow's own guides for this work: {', '.join(guides)}. Load the ones that fit "
                "with the Skill tool before you start; they hold the methods and the exact calls "
                "that work here."
            )
        if found.names:
            out.guidance.append(
                "The user installed these skills for this project: "
                + ", ".join(found.names)
                + ". Load a skill with the Skill tool before you start work it covers, and "
                "follow it where it fits the project. Skills give advice; the user's request "
                "and DevFlow's rules come first."
            )
        return out

    def _run_work(
        self,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        task_id: str,
        session_id: str,
        on_event: EventCallback | None,
        cancel: CancelToken,
    ) -> RunResult:
        """Run one session, and go on with it after the usage limit, as far as the user lets
        it use further five-hour windows."""
        tell = _wait_notice(on_event)
        if not self.limits.finish_wait(task_id, cancel, tell):
            return _stopped(adapter, cancel)
        ready = self._with_programs(adapter, run, task_id, session_id, cancel, tell)
        if ready is None:
            return _stopped(adapter, cancel)
        result = self._with_room(adapter, ready, task_id, session_id, on_event, cancel)
        while (limit := self.limits.ended(result)) is not None:
            why = self.limits.go_on(task_id, limit, cancel, tell)
            if cancel.cancelled:
                return _stopped(adapter, cancel)
            if why is not None:
                if result.status == "succeeded":  # what is done counts; the rest is named
                    said = [*result.warnings, f"{LIMIT_REACHED} {why}"]
                    return result.model_copy(update={"warnings": said})
                return result.model_copy(update={"error": f"{result.error}\n{why}"})
            again = run
            handle = result.external_session_id or run.request.resume_session_id
            if handle and adapter.capabilities().resume:
                request = run.request.model_copy(
                    update={"prompt": LIMIT_PROMPT, "resume_session_id": handle}
                )
                again = run.model_copy(update={"request": request})
            self._skills_for(self.tasks.get(task_id), adapter)  # the last run took its copy away
            # Hours may have passed: Maya can be closed by now.
            ready = self._with_programs(adapter, again, task_id, session_id, cancel, tell)
            if ready is None:
                return _stopped(adapter, cancel)
            result = self._with_room(adapter, ready, task_id, session_id, on_event, cancel)
            if result.error_type == "session_gone" and again is not run:
                self._skills_for(self.tasks.get(task_id), adapter)
                result = self._run_adapter(adapter, run, task_id, session_id, on_event, cancel)
        return result

    def _run_connected(
        self,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        task_id: str,
        session_id: str,
        on_event: EventCallback | None,
        cancel: CancelToken,
    ) -> RunResult:
        """Run one session; again when a server the work needs did not start with it. That
        shows in the first second, before anything is spent."""
        for left in range(SERVER_TRIES, 0, -1):
            result = self._run_adapter(adapter, run, task_id, session_id, on_event, cancel)
            if result.error_type != "server_missing" or left == 1:
                break
            log.warning("%s; starting again", result.error)
            if cancel.wait(2):
                break
            self._skills_for(self.tasks.get(task_id), adapter)
        return result

    def _with_room(
        self,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        task_id: str,
        session_id: str,
        on_event: EventCallback | None,
        cancel: CancelToken,
    ) -> RunResult:
        """Run one session, and go on with it with more room when its context filled up again
        right after each summary."""
        more = self._more_room(task_id)
        while True:
            request = run.request.model_copy(update={"more_context": more})
            wide = run.model_copy(update={"request": request})
            result = self._run_connected(adapter, wide, task_id, session_id, on_event, cancel)
            handle = result.external_session_id or run.request.resume_session_id
            if (
                result.error_type != "context_full"
                or more >= MORE_ROOM * MORE_ROOM_TRIES
                or not handle
                or cancel.cancelled
                or not adapter.capabilities().resume
            ):
                return result
            more += MORE_ROOM
            log.warning("task %s: the context is full; going on with %s more", task_id, more)
            self.tasks.add_event(task_id, MORE_ROOM_EVENT, {"more": more}, session_id=session_id)
            going_on = {"prompt": MORE_ROOM_PROMPT, "resume_session_id": handle}
            run = run.model_copy(update={"request": run.request.model_copy(update=going_on)})
            self._skills_for(self.tasks.get(task_id), adapter)  # the last run took its copy away

    def _more_room(self, task_id: str) -> int:
        """What the task was given so far, also before DevFlow was closed in between."""
        given = [e.payload for e in self.tasks.events(task_id) if e.kind == MORE_ROOM_EVENT]
        return int(given[-1].get("more") or 0) if given else 0

    def _with_programs(
        self,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        task_id: str,
        session_id: str,
        cancel: CancelToken,
        tell: Callable[[str], None] | None,
    ) -> ValidatedRun | None:
        """The run with what DevFlow knows about Maya and Studio right now, after waiting for
        one that is missing. None when the work was stopped meanwhile."""
        if self.programs is None or adapter.capabilities().mcp != "devflow":
            return run
        task = self.tasks.get(task_id)
        with self.db.read() as conn:
            intake = recorded_intake(conn, task.id)
        # A script in a conversation about creatures does not need Maya.
        own = [AREAS_BY_ID[i] for i in intake.areas if i in AREAS_BY_ID] if intake else []
        began = time.monotonic()
        found = self.programs.check(
            task,
            own or self._areas(task),
            cancel,
            session_id=session_id,
            ask=self.inline_approvals,
            tell=tell,
            on_question=self.on_question,
        )
        cancel.paused_seconds += time.monotonic() - began
        if found.stopped:
            if cancel.closing:  # it asks again when DevFlow starts again
                raise AbandonedError
            return None
        if not found.lines:
            return run
        self.tasks.add_event(task_id, PROGRAMS_EVENT, found.as_event(), session_id=session_id)
        update: dict[str, Any] = {
            "prompt": f"{run.request.prompt}\n\n{found.note}",
            "required_servers": found.servers,
        }
        if found.connected:
            auto = self.mode_of(task) == AUTO
            launch = self._mcp_servers(task, adapter, auto=auto)
            self._with_studio(launch, task, self.work_folder(task), auto)
            given = run.request
            update |= {
                "mcp_servers": {**given.mcp_servers, **launch.servers},
                "mcp_allowed_tools": _unique([*given.mcp_allowed_tools, *launch.allowed]),
                "mcp_denied_tools": _unique([*given.mcp_denied_tools, *launch.denied]),
                "append_system_prompt": "\n\n".join(
                    _unique([given.append_system_prompt or "", *launch.guidance])
                ),
            }
        return run.model_copy(update={"request": run.request.model_copy(update=update)})

    def _run_adapter(
        self,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        task_id: str,
        session_id: str,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> RunResult:
        """Run one session of the task's own work, watching for questions to the user."""
        cancel = cancel or CancelToken()
        server = run.request.approval_server
        if server is not None:
            env = {**server["env"], "DEVFLOW_SESSION_ID": session_id}
            request = run.request.model_copy(update={"approval_server": {**server, "env": env}})
            run = run.model_copy(update={"request": request})
        called: set[str] = set()
        reports = REPORT_NOTE in (run.request.append_system_prompt or "")
        keep = self._sink(task_id, session_id, on_event)

        def sink(event: RuntimeEvent) -> None:
            if event.kind == EventKind.TOOL_USE and event.data.get("name") == "Skill":
                given = event.data.get("input")
                if isinstance(given, dict) and isinstance(given.get("skill"), str):
                    called.add(given["skill"])
            if event.kind == EventKind.TEXT and reports:
                event.data["text"] = split_report(str(event.data.get("text") or ""))[0]
                if not event.data["text"]:
                    return
            keep(event)

        stop = threading.Event()
        watch = threading.Thread(
            target=self._watch_questions,
            args=(task_id, cancel, stop),
            name="devflow-questions",
            daemon=True,
        )
        watch.start()
        try:
            result = adapter.execute(run, sink, cancel)
        finally:
            stop.set()
            watch.join(timeout=5)
            if self.skills is not None:
                self._note_skills(task_id, session_id, called)
        if reports and result.structured_output is None and result.text:
            answer, report = split_report(result.text)
            result = result.model_copy(
                update={"text": answer, "structured_output": {**(report or {}), "response": answer}}
            )
        return self._without_refused(task_id, result)

    def _note_skills(self, task_id: str, session_id: str, called: set[str]) -> None:
        assert self.skills is not None
        task = self.tasks.get(task_id)
        self.skills.release(task)
        if not called:
            return
        used = self.skills.note_uses(task, called)
        if used:
            self.tasks.add_event(task_id, "skills.used", {"names": used}, session_id=session_id)

    def _watch_questions(self, task_id: str, cancel: CancelToken, stop: threading.Event) -> None:
        """While a tool call waits for the user: stop the run's clock and tell the entry
        point once per question, so that a terminal can ask it."""
        seen: set[str] = set()
        last = time.monotonic()
        while not stop.wait(WATCH_SECONDS):
            now = time.monotonic()
            try:
                waiting = [
                    a
                    for a in self.approvals.list_approvals(
                        state=ApprovalState.PENDING, task_id=task_id
                    )
                    if a.resolution_hint.get(INLINE)
                ]
            except Exception:  # pragma: no cover - logged, never fatal to the run
                log.exception("could not read the approvals of task %s", task_id)
                waiting = []
            if waiting:
                cancel.paused_seconds += now - last
            last = now
            for approval in waiting:
                if approval.id not in seen:
                    seen.add(approval.id)
                    if self.on_question is not None:
                        self.on_question(approval)

    def _without_refused(self, task_id: str, result: RunResult) -> RunResult:
        """Drop denials the user decided during the run: they need no second question."""
        if not result.permission_denials:
            return result
        refused = {
            a.resolution_hint.get("tool_use_id"): a
            for a in self.approvals.list_approvals(state=ApprovalState.DENIED, task_id=task_id)
            if a.resolution_hint.get(INLINE) and a.resolution_hint.get("tool_use_id")
        }
        mine = [
            refused[d.tool_use_id] for d in result.permission_denials if d.tool_use_id in refused
        ]
        if not mine:
            return result
        return result.model_copy(
            update={
                "permission_denials": [
                    d for d in result.permission_denials if d.tool_use_id not in refused
                ],
                "warnings": [*result.warnings, *(f"you refused: {a.target}" for a in mine)],
            }
        )

    def _open_session(
        self, task_id: str, adapter: RuntimeAdapter, run: ValidatedRun, *, purpose: str = "execute"
    ) -> str:
        task = self.tasks.get(task_id)
        fingerprint = self._fingerprint(task, adapter.name, run) if purpose == "execute" else None
        with self.db.transaction() as conn:
            session = sessions_repo.create(
                conn,
                task_id=task_id,
                runtime=adapter.name,
                model=run.model,
                effort=run.effort,
                metadata={
                    "purpose": purpose,
                    "cwd": str(run.request.cwd) if run.request.cwd else None,
                    "resumed_from": run.request.resume_session_id,
                    "model_status": run.model_status,
                    "effort_status": run.effort_status,
                    "fingerprint": fingerprint,
                },
            )
            sessions_repo.set_state(conn, session.id, SessionState.RUNNING)
        self.tasks.add_event(
            task_id,
            "session.started",
            {"runtime": adapter.name, "purpose": purpose},
            session_id=session.id,
        )
        return session.id

    def _sink(
        self, task_id: str, session_id: str, on_event: EventCallback | None
    ) -> Callable[[RuntimeEvent], None]:
        """Persist each runtime event and keep the session record current."""

        def sink(event: RuntimeEvent) -> None:
            if event.images and self.images is not None:
                saved = [self.images.save(task_id, image) for image in event.images]
                event.data["images"] = [i.id for i in saved if i is not None]
            self.tasks.add_event(task_id, event.kind.value, event.data, session_id=session_id)
            if event.kind == EventKind.MESSAGE_READ:
                with self.db.transaction() as conn:
                    conversations_repo.update_metadata(
                        conn, event.data["message_id"], {"live": "read"}
                    )
            if event.kind == EventKind.PROCESS and isinstance(event.data.get("pid"), int):
                with self.db.transaction() as conn:
                    sessions_repo.update_runtime_info(
                        conn,
                        session_id,
                        metadata={"pid": event.data["pid"], "command": event.data.get("command")},
                    )
            if event.kind == EventKind.STARTED and event.data.get("external_session_id"):
                with self.db.transaction() as conn:
                    sessions_repo.update_runtime_info(
                        conn,
                        session_id,
                        external_handle=str(event.data["external_session_id"]),
                        effective_model=event.data.get("model"),
                    )
            if on_event is not None:
                on_event(event)

        return sink

    @contextmanager
    def _lease(self, task_id: str) -> Iterator[str]:
        """Hold the task's lease, renewed in the background, for the block's duration."""
        owner = self.tasks.acquire_lease(task_id)
        stop = threading.Event()
        renewal = threading.Thread(
            target=self._renew_lease_loop,
            args=(task_id, owner, stop),
            name="devflow-lease",
            daemon=True,
        )
        renewal.start()
        try:
            yield owner
        finally:
            stop.set()
            renewal.join(timeout=5)
            self.tasks.release_lease(task_id, owner)

    def _settle(
        self,
        task_id: str,
        session_id: str,
        adapter: RuntimeAdapter,
        run: ValidatedRun,
        result: RunResult,
    ) -> RunSummary:
        session_state = {
            "succeeded": SessionState.COMPLETED,
            "dispatched": SessionState.RUNNING,
            "cancelled": SessionState.CANCELLED,
        }.get(result.status, SessionState.FAILED)
        self._finish_session(session_id, session_state, result)
        approvals: list[Approval] = []
        outcome: TaskOutcome | None = None

        if result.status == "cancelled":
            self.tasks.transition(task_id, TaskState.CANCELLED, reason=result.error or "cancelled")
        elif result.status in ("failed", "timed_out"):
            self.tasks.fail(
                task_id,
                result.error or f"run {result.status}",
                details={"error_type": result.error_type, "exit_code": result.exit_code},
            )
        elif result.status == "dispatched":
            self.tasks.add_event(
                task_id,
                "task.dispatched",
                {
                    "external_session_id": result.external_session_id,
                    "url": result.external_url,
                    "note": "the cloud session runs outside DevFlow; review its result there",
                },
                session_id=session_id,
            )
        else:
            self._emit_response(task_id, session_id, result)
            if result.permission_denials:
                approvals = self._request_approvals(task_id, session_id, adapter, result)
            else:
                self.tasks.transition(task_id, TaskState.VALIDATING, reason="run finished")
                outcome = self.tasks.record_outcome(self.outcome_of(task_id, run, result))
                self.tasks.transition(task_id, TaskState.COMPLETED, reason="outcome recorded")
                self._learn(task_id, session_id, outcome)

        if result.status != "dispatched":
            report = adapter.cleanup(result)
            with self.db.transaction() as conn:
                sessions_repo.set_cleanup(conn, session_id, CleanupState.DONE, report.model_dump())
            self.tasks.add_event(
                task_id, "session.cleanup", report.model_dump(), session_id=session_id
            )
        with self.db.read() as conn:
            session = sessions_repo.get(conn, session_id)
        return RunSummary(
            task=self.tasks.get(task_id),
            session=session,
            result=result,
            outcome=outcome,
            approvals=approvals,
        )

    def outcome_of(self, task_id: str, run: ValidatedRun, result: RunResult) -> TaskOutcome:
        """The outcome of a finished run, with the files DevFlow saw changing."""
        outcome = build_outcome(task_id, run, result, brief=self.tasks.get(task_id).brief)
        left = [
            p["point"] + (f": {p['why']}" if p["why"] else "")
            for p in unfinished(result.structured_output)
        ]
        if left:
            known = outcome.open_issues
            outcome = outcome.model_copy(
                update={"open_issues": [*known, *(p for p in left if p not in known)]}
            )
        made = str_list((result.structured_output or {}).get("made"))
        if made:
            self.tasks.add_event(task_id, FINISHED_EVENT, {"files": made[:MAX_SHOWN]})
        if not outcome.changed_files:
            try:
                changed = [f.path for f in task_changes(self.tasks, task_id).files]
            except (DevFlowError, OSError):  # no snapshot of this folder
                changed = []
            outcome = outcome.model_copy(update={"changed_files": changed[:MAX_CHANGED_FILES]})
        return outcome

    # --- helpers ---------------------------------------------------------------

    def _learn(self, task_id: str, session_id: str, outcome: TaskOutcome) -> None:
        if self.learner is None:
            with self.db.transaction() as conn:
                sessions_repo.set_learning_state(conn, session_id, LearningState.SKIPPED)
            return
        try:
            report = self.learner(self.tasks.get(task_id), outcome, session_id)
        except Exception as exc:  # learning must never lose the recorded outcome
            log.exception("learning step failed for task %s", task_id)
            with self.db.transaction() as conn:
                sessions_repo.set_learning_state(conn, session_id, LearningState.FAILED)
            self.tasks.add_event(
                task_id,
                "learning.failed",
                {"error": redact_text(str(exc))},
                session_id=session_id,
            )
            return
        with self.db.transaction() as conn:
            sessions_repo.set_learning_state(conn, session_id, LearningState.DONE)
        self.tasks.add_event(task_id, "learning.done", report, session_id=session_id)

    def _finish_session(
        self, session_id: str, state: SessionState, result: RunResult | None
    ) -> None:
        with self.db.read() as conn:
            owner = sessions_repo.get(conn, session_id).task_id
        # A tool call that was still waiting for the user ended with the run.
        self.approvals.expire_inline(owner)
        with self.db.transaction() as conn:
            if result is not None:
                sessions_repo.update_runtime_info(
                    conn,
                    session_id,
                    external_handle=result.external_session_id,
                    external_url=result.external_url,
                    effective_model=result.effective_models[0] if result.effective_models else None,
                    metadata={
                        "status": result.status,
                        "effective_models": result.effective_models,
                        "warnings": result.warnings,
                        "metrics": redact(result.metrics),
                        "error": redact_text(result.error) if result.error else None,
                        "external": result.status == "dispatched",
                    },
                )
            sessions_repo.set_state(conn, session_id, state)
            # Which tools the session called, kept when retention removes the raw
            # tool_use events (SKL-009).
            rows = conn.execute(
                "SELECT task_id, json_extract(payload_json, '$.name') AS name, COUNT(*) AS n"
                " FROM events WHERE session_id = ? AND kind = ? GROUP BY task_id, name",
                (session_id, EventKind.TOOL_USE.value),
            ).fetchall()
            if rows:
                events_repo.append(
                    conn,
                    TOOLS_EVENT,
                    {"tools": {str(r["name"]): r["n"] for r in rows}},
                    task_id=rows[0]["task_id"],
                    session_id=session_id,
                )

    def _emit_response(self, task_id: str, session_id: str, result: RunResult) -> None:
        structured = result.structured_output or {}
        text = structured.get("response") if isinstance(structured.get("response"), str) else None
        text = text or result.text or ""
        if len(text) > MAX_RESPONSE_EVENT_CHARS:
            text = text[:MAX_RESPONSE_EVENT_CHARS] + "\n[truncated]"
        self.tasks.add_event(
            task_id,
            "task.response",
            {"text": text, "warnings": result.warnings},
            session_id=session_id,
        )

    def _request_approvals(
        self, task_id: str, session_id: str, adapter: RuntimeAdapter, result: RunResult
    ) -> list[Approval]:
        created = []
        for denial in result.permission_denials:
            rule = allow_rule_for(denial)
            created.append(
                self.approvals.request(
                    ActionCategory.RUNTIME_TOOL_PERMISSION,
                    target=denial.tool_name,
                    description=describe_denial(denial),
                    task_id=task_id,
                    session_id=session_id,
                    consequences=(f"Approving lets the resumed {adapter.name} session run: {rule}"),
                    resolution_hint={
                        "runtime": adapter.name,
                        "external_session_id": result.external_session_id,
                        "allow_rule": rule,
                        "tool_use_id": denial.tool_use_id,
                        "tool_input": denial.tool_input,
                    },
                )
            )
        return created

    def _renew_lease_loop(self, task_id: str, owner: str, stop: threading.Event) -> None:
        while not stop.wait(LEASE_RENEW_SECONDS):
            try:
                if not self.tasks.renew_lease(task_id, owner):
                    log.warning("lost lease on task %s", task_id)
                    return
            except Exception:  # pragma: no cover - logged, never fatal to the run
                log.exception("lease renewal failed for task %s", task_id)

    def _mcp_servers(
        self, task: Task, adapter: RuntimeAdapter, *, auto: bool = False
    ) -> LaunchServers:
        """Approved MCP servers for the task's project, if the runtime takes them."""
        if self.capabilities is None or task.project_id is None:
            return LaunchServers()
        enabled = self.capabilities.scope(
            self.capabilities.enabled_servers(task.project_id), task_id=task.id, brief=task.brief
        )
        if not enabled.servers and not enabled.notes:
            return LaunchServers()
        passed = adapter.capabilities().mcp == "devflow"
        launch = LaunchServers(notes=list(enabled.notes))
        if passed:
            launch = self.capabilities.for_launch(
                enabled, project_id=task.project_id, task_id=task.id, auto=auto
            )
        elif enabled.servers:
            launch.notes.append(
                f"{adapter.name} uses its own MCP configuration; approved servers not passed"
            )
        self.tasks.add_event(
            task.id,
            "mcp.config",
            {
                "servers": sorted(launch.servers),
                "notes": launch.notes,
                "allowed": launch.allowed,
            },
        )
        return launch

    def _project_root(self, task: Task) -> Path | None:
        if not task.project_id:
            return None
        with self.db.read() as conn:
            project = projects_repo.get(conn, task.project_id)
        return Path(project.root_path) if project.root_path else None

    def work_folder(self, task: Task) -> Path | None:
        """Where a run of the task works: the project's folder, else one of its own."""
        root = self._project_root(task)
        if root is not None or self.own_folders is None:
            return root
        folder = self.own_folders / (task.conversation_id or task.id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    @staticmethod
    def _session_cwd(session: ExecutionSession) -> Path | None:
        cwd = session.metadata.get("cwd")
        return Path(cwd) if isinstance(cwd, str) and cwd else None

    def attachment_dirs(self, task: Task) -> list[Path]:
        """The folder of the conversation's attached files (CHAT-010): earlier ones stay
        readable, and so is one sent while the work runs."""
        if task.conversation_id is None:
            return []
        folder = attachments_repo.root(self.db.path) / task.conversation_id
        folder.mkdir(parents=True, exist_ok=True)
        return [folder]

    def _sent_media(self, task: Task) -> bool:
        """Whether the user sent a video or a sound in this conversation."""
        if task.conversation_id is None:
            return False
        with self.db.read() as conn:
            sent = attachments_repo.for_conversation(conn, task.conversation_id)
        return any(is_media(a.filename) for a in sent if a.message_id and not a.removed_at)

    def _attachment_text(self, task: Task) -> str | None:
        with self.db.read() as conn:
            found = attachments_repo.for_task(conn, task.id)
        return attachment_section(found, attachments_repo.root(self.db.path))

    def check_needs(
        self, task: Task, brief: TaskBrief, adapter: RuntimeAdapter | None
    ) -> list[CapabilityNeed]:
        """The brief's capability needs, checked now (SKL-003).

        Without an adapter the statuses recorded with the brief are kept.
        """
        if adapter is None or not brief.capability_needs:
            return brief.capability_needs
        root = self._project_root(task)
        with self.db.read() as conn:
            mcp = (
                capabilities_repo.list_all(conn, project_id=task.project_id)
                if task.project_id
                else []
            )
        context = NeedContext(adapter.name, adapter.capabilities(), root, mcp)
        return assess(brief.capability_needs, context)

    def _prompt(
        self,
        task: Task,
        context_text: str | None,
        adapter: RuntimeAdapter | None = None,
        *,
        going_on: bool = False,
    ) -> str:
        """``going_on``: the session has read the conversation's earlier requests."""
        with self.db.read() as conn:
            research = research_section(research_repo.list_for_task(conn, task.id))
            intake = recorded_intake(conn, task.id)
            asked = events_repo.payloads_of_conversation(conn, task, INTAKE_EVENT)
        styles = self.catalogue.all() if any(p.get("styles") for p in asked) else []
        read = [s.id for s in styles_of(asked[:-1], styles)] if going_on else []
        now = styles_of(asked, styles) if intake and intake.builds else []
        brief = brief_section(task.brief) if task.brief else None
        needs = needs_section(self.check_needs(task, task.brief, adapter)) if task.brief else None
        attached = self._attachment_text(task)
        how = None
        if intake and intake.builds:
            how = area_section(known_areas(intake.areas), intake.programs)
        parts = [p for p in (context_text, brief, needs, research, how, attached) if p]
        translated = intake is not None and intake.language != "en"
        if not parts and not translated and not now:
            return task.request_text
        request = request_section(
            task.request_text,
            intake,
            recipes=[s for s in now if s.id not in read],
            going_on=[s for s in now if s.id in read],
        )
        return "\n\n".join([*parts, request])


# --- pure functions (unit tested) ---------------------------------------------


def _stopped(adapter: RuntimeAdapter, cancel: CancelToken) -> RunResult:
    return RunResult(
        status="cancelled",
        runtime=adapter.name,
        error=cancel.reason or "cancelled",
        error_type="cancelled",
    )


def _joined(first: RunResult, last: RunResult) -> RunResult:
    """The last round's answer and state, with what earlier rounds recorded."""
    old, new = first.structured_output or {}, last.structured_output or {}
    data = dict(new)
    for key in ("changed_files", "decisions", "lessons", "made"):
        both = [*(old.get(key) or []), *(new.get(key) or [])]
        if both:
            data[key] = [item for i, item in enumerate(both) if item not in both[:i]]
    checks = {
        str(c.get("name")): c
        for c in [*(old.get("checks") or []), *(new.get("checks") or [])]
        if isinstance(c, dict)
    }
    if checks:
        data["checks"] = list(checks.values())
    return last.model_copy(update={"structured_output": data or None})


def allow_rule_for(denial: PermissionDenial) -> str:
    """The narrowest Claude Code permission rule that allows the denied call."""
    return allow_rule(denial.tool_name, denial.tool_input)


def describe_denial(denial: PermissionDenial) -> str:
    tool_input = denial.tool_input
    detail = (
        tool_input.get("command")
        or tool_input.get("file_path")
        or tool_input.get("url")
        or tool_input.get("description")
    )
    text = f"{denial.tool_name}: {str(detail).strip()}" if detail else denial.tool_name
    if denial.tool_name not in SHELLS or not tool_input.get("command"):
        text += f" (approving allows all {denial.tool_name} calls in the resumed session)"
    return redact_text(text)[:500]


def resume_prompt(latest: list[Approval]) -> str:
    approved = [a for a in latest if a.state == ApprovalState.APPROVED]
    denied = [a for a in latest if a.state != ApprovalState.APPROVED]
    lines = ["DevFlow: the user reviewed the actions that were blocked in this session."]
    if approved:
        lines.append("Approved, now allowed; run them again if still needed:")
        lines += [f"- {a.description}" for a in approved]
    if denied:
        lines.append("Not approved; do not attempt them, and continue without them:")
        lines += [
            f"- {a.description}" + (f" (note: {a.decision_note})" if a.decision_note else "")
            for a in denied
        ]
    lines.append("Continue the original task and finish it.")
    return "\n".join(lines)


def _resumable_session(session: ExecutionSession) -> bool:
    """An execution session with a runtime handle (interpretation sessions never are)."""
    return bool(session.external_handle) and session.metadata.get("purpose", "execute") == "execute"


def refuse_if_orphan_running(sessions: list[ExecutionSession]) -> None:
    for session in sessions:
        pid = session.metadata.get("pid")
        if not isinstance(pid, int) or not session.metadata.get("interrupted_at"):
            continue
        hint = session.metadata.get("command")
        if process_running(pid, name_hint=hint if isinstance(hint, str) else None):
            raise ValidationError(
                f"the interrupted runtime process (pid {pid}) is still running and may still "
                "be changing the workspace; wait for it to finish or stop it, then resume "
                "(or resume with force if you are sure it is a different process)"
            )


def _unique(values: Any) -> list[str]:
    seen: list[str] = []
    for v in values:
        if v not in seen:
            seen.append(v)
    return seen


def build_outcome(
    task_id: str, run: ValidatedRun, result: RunResult, *, brief: TaskBrief | None = None
) -> TaskOutcome:
    """Build the TaskOutcome; runtime claims are kept apart from DevFlow's own checks."""
    passed: list[str] = ["runtime finished without error"]
    failed: list[str] = []
    unverified: list[str] = [
        f"acceptance criterion (not checked by DevFlow): {c}"
        for c in (brief.acceptance_criteria if brief else [])
    ]
    structured = result.structured_output
    if run.request.output_schema is not None:
        problems = check_outcome_shape(structured)
        if problems:
            failed.append("structured outcome: " + "; ".join(problems))
        else:
            passed.append("structured outcome matches the DevFlow schema")
    if run.model and result.effective_models:
        verdicts = [model_catalog.model_matches(run.model, m) for m in result.effective_models]
        if any(v is True for v in verdicts):
            passed.append(f"model {run.model} ran as {', '.join(result.effective_models)}")
        elif all(v is False for v in verdicts):
            reported = ", ".join(result.effective_models)
            if model_catalog.fell_back(run.fallback_models, result.effective_models):
                unverified.append(
                    f"model {run.model} was busy or unavailable; ran as fallback {reported}"
                )
            else:
                failed.append(f"requested model {run.model}, runtime reported {reported}")
        else:
            unverified.append(f"model {run.model} (runtime reported {result.effective_models})")
    if run.effort:
        unverified.append(f"effort {run.effort} (the runtime does not report the applied level)")
    data = structured or {}
    claimed_failed, claimed_passed = claimed_checks(data)
    failed += claimed_failed
    unverified += claimed_passed
    if failed:
        vstatus = ValidationStatus.FAILED
    elif unverified:
        vstatus = ValidationStatus.PARTIAL
    else:
        vstatus = ValidationStatus.PASSED
    summary = data.get("summary") if isinstance(data.get("summary"), str) else None
    if not summary:
        summary = (result.text or "").strip()[:500] or "(no summary returned)"
    metrics: dict[str, Any] = {
        "runtime": result.runtime,
        "effective_models": result.effective_models,
        "num_turns": result.metrics.get("num_turns"),
        "duration_ms": result.metrics.get("duration_ms"),
        "lessons": proposed_lessons(data),
    }
    return TaskOutcome(
        task_id=task_id,
        summary=redact_text(summary),
        validation=ValidationRecord(
            status=vstatus, checks_passed=passed, checks_failed=failed, unverified=unverified
        ),
        changed_files=str_list(data.get("changed_files")),
        decisions=str_list(data.get("decisions")),
        open_issues=str_list(data.get("open_issues")),
        metrics=redact(metrics),
        created_at=utcnow_iso(),
    )


def _wait_notice(on_event: EventCallback | None) -> Callable[[str], None] | None:
    """Tell a live caller (the CLI) why its task has not started; not a runtime event."""
    if on_event is None:
        return None

    def notice(text: str) -> None:
        message = f"waiting to start: {text}"
        on_event(RuntimeEvent(kind=EventKind.WARNING, data={"code": "waiting", "message": message}))

    return notice


def workspace_key(cwd: Path | None) -> str | None:
    """The work tree a run in ``cwd`` can change: its git work tree, else the folder."""
    if cwd is None:
        return None
    try:
        return str(GitRepo(cwd).toplevel())
    except (GitError, RuntimeUnavailableError):
        return str(cwd.resolve())
