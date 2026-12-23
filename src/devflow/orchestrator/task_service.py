"""Task intake, state transitions, cancellation, outcomes, and crash recovery.

The orchestrator owns task state (spec 4.2). Every change goes through
:class:`TaskService`, which enforces the lifecycle table, records an event for each
transition (spec ORC-005), and refuses to mark a task completed without a persisted
outcome that carries a validation record (spec section 20).
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from devflow.core.clock import utcnow, utcnow_iso
from devflow.core.logging_setup import get_logger
from devflow.core.processes import process_running
from devflow.core.redaction import redact_text
from devflow.domain.enums import ApprovalState, SessionState, TaskState
from devflow.domain.lifecycle import check_task_transition, is_terminal
from devflow.domain.models import ExecutionEvent, Task, TaskOutcome
from devflow.errors import BusyError, InvalidTransitionError, PolicyError, ValidationError
from devflow.storage.db import Database
from devflow.storage.repositories import approvals as approvals_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import outcomes as outcomes_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import queue as queue_repo
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import tasks as tasks_repo

if TYPE_CHECKING:
    from devflow.runtimes.base import CancelToken

log = get_logger("orchestrator")

ACTIVE_STATES = [
    TaskState.INTERPRETING,
    TaskState.RESEARCHING,
    TaskState.PLANNING,
    TaskState.EXECUTING,
    TaskState.VALIDATING,
]

MAX_REQUEST_CHARS = 200_000
LEASE_SECONDS = 60
# So many looks in a row (one every ten seconds) must find a lease neither renewed nor
# free before a runner that seems alive is taken for dead: its process id may have gone to
# another program.
SILENT_LOOKS = 12


def default_lease_owner() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def _runner_gone(owner: str) -> bool:
    """Whether the process that held a lease ran on this computer and has ended."""
    host, _, pid = owner.rpartition(":")
    if host != socket.gethostname() or not pid.isdigit() or int(pid) == os.getpid():
        return False
    return process_running(int(pid)) is False


def _runner_alive(owner: str) -> bool:
    """Whether it runs on this computer and has not ended. Its lease can still have run out:
    a computer that slept renews it only some seconds after it wakes up."""
    host, _, pid = owner.rpartition(":")
    return host == socket.gethostname() and pid.isdigit() and not _runner_gone(owner)


def _a_moment_ago() -> str:
    return (utcnow() - timedelta(seconds=1)).isoformat(timespec="milliseconds")


def make_title(request_text: str, limit: int = 80) -> str:
    first = request_text.strip().splitlines()[0] if request_text.strip() else "Untitled task"
    first = " ".join(first.split())
    return first if len(first) <= limit else first[: limit - 1].rstrip() + "\u2026"


COMPLETED_STATE = TaskState.COMPLETED.value
FAILED_STATE = TaskState.FAILED.value
CANCELLED_STATE = TaskState.CANCELLED.value


class TaskService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._silent: dict[str, tuple[str | None, int]] = {}  # see _may_still_run

    # --- intake ----------------------------------------------------------------

    def submit(
        self,
        request_text: str,
        *,
        project: str | None = None,
        title: str | None = None,
        conversation_id: str | None = None,
        parent_task_id: str | None = None,
        runtime: str | None = None,
        model: str | None = None,
        effort: str | None = None,
        after: list[str] | None = None,
    ) -> Task:
        """Persist a natural-language request as a new task (spec ORC-001).

        ``after``: tasks that must complete before this one starts (ORC-007)."""
        with self.db.transaction() as conn:
            task = self.insert_in(
                conn,
                request_text,
                project=project,
                title=title,
                conversation_id=conversation_id,
                parent_task_id=parent_task_id,
                runtime=runtime,
                model=model,
                effort=effort,
                after=after,
            )
        log.info("task %s received", task.id)
        return task

    @staticmethod
    def insert_in(
        conn: Any,
        request_text: str,
        *,
        project: str | None = None,
        title: str | None = None,
        conversation_id: str | None = None,
        parent_task_id: str | None = None,
        runtime: str | None = None,
        model: str | None = None,
        effort: str | None = None,
        after: list[str] | None = None,
    ) -> Task:
        """``submit`` inside a caller's transaction, for decisions that must be atomic."""
        text = request_text.strip()
        if not text:
            raise ValidationError("the request is empty")
        if len(text) > MAX_REQUEST_CHARS:
            raise ValidationError(f"the request exceeds {MAX_REQUEST_CHARS} characters")
        project_id = projects_repo.find(conn, project).id if project else None
        if parent_task_id:
            tasks_repo.get(conn, parent_task_id)
        depends_on = list(dict.fromkeys(after or []))
        for other_id in depends_on:
            other = tasks_repo.get(conn, other_id)
            if other.state in (TaskState.FAILED, TaskState.CANCELLED):
                raise ValidationError(
                    f"task {other.id} ended {other.state.value}; a task after it would never start"
                )
        task = tasks_repo.insert(
            conn,
            title=title or make_title(text),
            request_text=text,
            project_id=project_id,
            conversation_id=conversation_id,
            parent_task_id=parent_task_id,
            runtime=runtime,
            requested_model=model,
            requested_effort=effort,
        )
        received: dict[str, Any] = {
            "title": task.title,
            "project_id": project_id,
            "runtime": runtime,
        }
        if depends_on:
            tasks_repo.add_dependencies(conn, task.id, depends_on)
            received["after"] = depends_on
        events_repo.append(conn, "task.received", received, task_id=task.id)
        return task

    # --- queries ---------------------------------------------------------------

    def get(self, task_id: str) -> Task:
        with self.db.read() as conn:
            return tasks_repo.get(conn, task_id)

    def list_tasks(
        self,
        *,
        project: str | None = None,
        conversation_id: str | None = None,
        states: list[TaskState] | None = None,
        limit: int = 50,
    ) -> list[Task]:
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return tasks_repo.list_tasks(
                conn,
                project_id=project_id,
                conversation_id=conversation_id,
                states=states,
                limit=limit,
            )

    def events(self, task_id: str, after_id: int = 0) -> list[ExecutionEvent]:
        with self.db.read() as conn:
            tasks_repo.get(conn, task_id)
            return events_repo.list_for_task(conn, task_id, after_id=after_id)

    def outcome(self, task_id: str) -> TaskOutcome | None:
        with self.db.read() as conn:
            return outcomes_repo.get(conn, task_id)

    # --- transitions -----------------------------------------------------------

    def transition(
        self,
        task_id: str,
        new_state: TaskState,
        *,
        reason: str | None = None,
        error: dict[str, Any] | None = None,
    ) -> Task:
        with self.db.transaction() as conn:
            task = tasks_repo.get(conn, task_id)
            check_task_transition(task.state, new_state)
            if new_state == TaskState.COMPLETED:
                outcome = outcomes_repo.get(conn, task_id)
                if outcome is None:
                    raise InvalidTransitionError(
                        "a task cannot be completed without a recorded outcome and validation"
                    )
            tasks_repo.set_state(
                conn,
                task_id,
                new_state,
                error=error,
                completed=is_terminal(new_state),
            )
            payload: dict[str, Any] = {"from": task.state.value, "to": new_state.value}
            if reason:
                payload["reason"] = redact_text(reason)
            if error:
                payload["error"] = error
            events_repo.append(conn, "task.state_changed", payload, task_id=task_id)
            if is_terminal(new_state):
                self._expire_pending_approvals(conn, task_id)
            return tasks_repo.get(conn, task_id)

    def fail(self, task_id: str, message: str, *, details: dict[str, Any] | None = None) -> Task:
        error = {"message": redact_text(message), **(details or {})}
        return self.transition(task_id, TaskState.FAILED, reason=message, error=error)

    def cancel(self, task_id: str, reason: str = "cancelled by user") -> Task:
        task = self.get(task_id)
        if is_terminal(task.state):
            raise InvalidTransitionError(f"task {task_id} is already {task.state.value}")
        cancelled = self.transition(task_id, TaskState.CANCELLED, reason=reason)
        with self.db.transaction() as conn:
            queue_repo.remove(conn, task_id)
        self._detach_external_sessions(task_id)
        return cancelled

    def give_up(self, task_id: str, reason: str) -> Task:
        """Cancel a task whose run did not react to a stop and may never come back. Its
        folder and its place among the running tasks are free again."""
        task = self.cancel(task_id, reason)
        with self.db.transaction() as conn:
            for session in sessions_repo.list_for_task(conn, task_id):
                if session.state in (SessionState.CREATED, SessionState.RUNNING):
                    sessions_repo.set_state(conn, session.id, SessionState.CANCELLED)
            tasks_repo.free_lease(conn, task_id)
        return task

    def token_totals(self, task_id: str) -> dict[str, dict[str, int]]:
        """Token counts per model over every runtime call of the task, as the runtime
        reported them (MOD-005); empty when none were reported. A session reports its own
        running total, so each report counts for what it adds to the one before."""
        totals: dict[str, dict[str, int]] = {}
        before: dict[str, dict[str, Any]] = {}
        for event in self.events(task_id):
            if event.kind != "runtime.result":
                continue
            tokens = event.payload.get("tokens")
            if not isinstance(tokens, dict):
                continue
            session = event.payload.get("external_session_id")
            known: dict[str, Any] = {}
            if isinstance(session, str):
                if session not in before:
                    with self.db.read() as conn:
                        before[session] = events_repo.session_tokens_before(conn, session, event.id)
                known, before[session] = before[session], tokens
            for model, counts in tokens.items():
                if not isinstance(counts, dict):
                    continue
                into = totals.setdefault(str(model), {})
                had = known.get(model)
                for key, value in counts.items():
                    if isinstance(value, int) and not isinstance(value, bool):
                        old = had.get(key, 0) if isinstance(had, dict) else 0
                        added = value - old if value >= old else value  # it counts anew
                        into[key] = into.get(key, 0) + added
        return totals

    def record_outcome(self, outcome: TaskOutcome) -> TaskOutcome:
        tokens = self.token_totals(outcome.task_id)
        if tokens:
            outcome = outcome.model_copy(update={"metrics": {**outcome.metrics, "tokens": tokens}})
        with self.db.transaction() as conn:
            tasks_repo.get(conn, outcome.task_id)
            stored = outcomes_repo.upsert(conn, outcome)
            events_repo.append(
                conn,
                "task.outcome_recorded",
                {
                    "validation": stored.validation.status.value,
                    "unverified": stored.validation.unverified,
                    "changed_files": len(stored.changed_files),
                },
                task_id=outcome.task_id,
            )
            return stored

    def add_event(
        self,
        task_id: str | None,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
    ) -> ExecutionEvent:
        with self.db.transaction() as conn:
            return events_repo.append(
                conn, kind, payload or {}, task_id=task_id, session_id=session_id
            )

    # --- leases and recovery (spec ORC-004) ------------------------------------

    def acquire_lease(self, task_id: str, owner: str | None = None) -> str:
        owner = owner or default_lease_owner()
        expires = (utcnow() + timedelta(seconds=LEASE_SECONDS)).isoformat(timespec="milliseconds")
        with self.db.transaction() as conn:
            tasks_repo.get(conn, task_id)
            if not tasks_repo.acquire_lease(conn, task_id, owner, expires):
                raise InvalidTransitionError(f"task {task_id} is being run by another process")
        return owner

    def renew_lease(self, task_id: str, owner: str) -> bool:
        expires = (utcnow() + timedelta(seconds=LEASE_SECONDS)).isoformat(timespec="milliseconds")
        with self.db.transaction() as conn:
            return tasks_repo.renew_lease(conn, task_id, owner, expires)

    def release_lease(self, task_id: str, owner: str) -> None:
        with self.db.transaction() as conn:
            tasks_repo.release_lease(conn, task_id, owner)

    @contextmanager
    def hold_folder(self, task_id: str, workspace: str, *, force: bool = False) -> Iterator[None]:
        """Keep other tasks out of a work tree while a finished task's changes are undone.

        ``force``: go on although a task works there."""
        # Not another run of the same task in this process either.
        owner = self.acquire_lease(task_id, f"{default_lease_owner()}/{secrets.token_hex(4)}")
        stop = threading.Event()

        def renew() -> None:
            while not stop.wait(LEASE_SECONDS / 3):
                try:
                    self.renew_lease(task_id, owner)
                except Exception:
                    log.exception("lease renewal failed for task %s", task_id)

        renewal = threading.Thread(target=renew, name="devflow-undo", daemon=True)
        try:
            with self.db.transaction() as conn:
                now = utcnow_iso()
                slots = tasks_repo.running_slots(conn, now)
                holder = next((t for t, ws in slots if ws == workspace and t != task_id), None)
                if holder is None:
                    tasks_repo.take_slot(conn, task_id, owner, workspace, now)
                elif not force:
                    raise PolicyError(
                        f"task {holder} is working in this folder; undo when it is done"
                    )
            renewal.start()
            yield
        finally:
            stop.set()
            if renewal.is_alive():
                renewal.join(timeout=5)
            self.release_lease(task_id, owner)

    def dependencies(self, task_id: str) -> list[tuple[str, str]]:
        """(task id, state) of the tasks this task runs after."""
        with self.db.read() as conn:
            return tasks_repo.dependencies(conn, task_id)

    def dependents(self, task_id: str) -> list[tuple[str, str]]:
        """(task id, state) of the tasks that run after this task."""
        with self.db.read() as conn:
            return tasks_repo.dependents(conn, task_id)

    def waiting_on(self, task_id: str) -> list[str]:
        """Ids of unfinished tasks that run after this task."""
        return [t for t, st in self.dependents(task_id) if not is_terminal(TaskState(st))]

    def running_in(self, workspace: str) -> list[str]:
        """Ids of the tasks that run in this work tree now."""
        with self.db.read() as conn:
            slots = tasks_repo.running_slots(conn, utcnow_iso())
        return [task_id for task_id, folder in slots if folder == workspace]

    def run_slots(self, max_parallel: int) -> dict[str, Any]:
        """What runs now across processes, and what waits for a slot (ORC-007)."""
        running: list[dict[str, Any]] = []
        waiting: list[dict[str, Any]] = []
        with self.db.read() as conn:
            for row in tasks_repo.slot_rows(conn, utcnow_iso()):
                if row["slot_at"] is not None:
                    running.append(
                        {
                            "task_id": row["id"],
                            "title": row["title"],
                            "workspace": row["slot_workspace"],
                            "since": row["slot_at"],
                        }
                    )
                    continue
                last = conn.execute(
                    "SELECT kind, payload_json FROM events WHERE task_id = ?"
                    " AND kind IN ('task.waiting', 'task.slot_taken') ORDER BY id DESC LIMIT 1",
                    (row["id"],),
                ).fetchone()
                if last is not None and last["kind"] == "task.waiting":
                    why = json.loads(last["payload_json"])
                    waiting.append({"task_id": row["id"], "title": row["title"], **why})
        return {"max_parallel": max_parallel, "running": running, "waiting": waiting}

    def claim_slot(
        self,
        task_id: str,
        owner: str,
        workspace: str | None,
        *,
        max_parallel: int,
        wait_seconds: float,
        poll_seconds: float = 1.0,
        cancel: CancelToken | None = None,
        on_wait: Callable[[str], None] | None = None,
    ) -> None:
        """Take a run slot for a task whose lease ``owner`` holds (ORC-007).

        Waits first for the tasks it runs after to complete (with no time limit, as
        they can take as long as a run; cancellable), then while another running task
        holds the same work tree, or while ``max_parallel`` tasks run (0: no limit),
        up to ``wait_seconds``. The check and the claim are one IMMEDIATE
        transaction, so two processes cannot both take the last slot or one work
        tree. Raises BusyError when the wait ends, is cancelled, or a task it runs
        after failed or was cancelled; the slot is freed with the lease."""
        deadline: float | None = None  # starts when the task waits for a slot
        announced: dict[str, Any] | None = None
        while True:
            with self.db.transaction() as conn:
                now = utcnow_iso()
                before = tasks_repo.dependencies(conn, task_id)
                ended = next(
                    ((t, st) for t, st in before if st in (FAILED_STATE, CANCELLED_STATE)), None
                )
                if ended is not None:
                    raise BusyError(
                        f"task {ended[0]}, which this task runs after, ended {ended[1]}"
                    )
                pending = next(((t, st) for t, st in before if st != COMPLETED_STATE), None)
                others = [r for r in tasks_repo.running_slots(conn, now) if r[0] != task_id]
                holder = next((t for t, ws in others if workspace and ws == workspace), None)
                full = max_parallel > 0 and len(others) >= max_parallel
                if pending is None and holder is None and not full:
                    if not tasks_repo.take_slot(conn, task_id, owner, workspace, now):
                        raise InvalidTransitionError(f"task {task_id} lost its lease")
                    if announced is not None:
                        events_repo.append(
                            conn, "task.slot_taken", {"workspace": workspace}, task_id=task_id
                        )
                    return
            why: dict[str, Any]
            if pending is not None:
                why = {"reason": "after", "task": pending[0], "state": pending[1]}
                text = f"task {pending[0]}, which this task runs after, is {pending[1]}"
            elif holder is not None:
                why = {"reason": "work_tree", "workspace": workspace, "holder": holder}
                text = f"task {holder} is running in {workspace}"
            else:
                why = {"reason": "max_parallel", "running": len(others), "limit": max_parallel}
                text = f"{len(others)} tasks are running (max_parallel = {max_parallel})"
            if why != announced:
                self.add_event(task_id, "task.waiting", why)
                if on_wait is not None:
                    on_wait(text)
                announced = why
            if cancel is not None and cancel.cancelled:
                raise BusyError(f"cancelled while waiting to start: {text}")
            if pending is None:
                if deadline is None:
                    deadline = time.monotonic() + wait_seconds
                if time.monotonic() >= deadline:
                    raise BusyError(f"waited {wait_seconds:g}s to start, but {text}")
            if cancel is not None:
                cancel.wait(poll_seconds)
            else:
                time.sleep(poll_seconds)

    def mark_awaiting_input(
        self, task_id: str, questions: list[str], *, review: bool = False
    ) -> None:
        """The task waits for the user's answers (it is paused, not interrupted).

        ``review``: the question is a plan review, so the answer approves the plan or
        says what to change.
        """
        payload: dict[str, Any] = {"questions": questions}
        if review:
            payload["review"] = True
        self.add_event(task_id, "task.awaiting_input", payload)

    def record_input(self, task_id: str, text: str) -> Task:
        """Store the user's answer to the task's questions; the task can run after."""
        with self.db.transaction() as conn:
            return record_input(conn, task_id, text)

    def is_awaiting_input(self, task_id: str) -> bool:
        with self.db.read() as conn:
            return awaiting_input(conn, task_id)

    def has_event(self, task_id: str, kind: str) -> bool:
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT 1 FROM events WHERE task_id = ? AND kind = ? LIMIT 1", (task_id, kind)
            ).fetchone()
        return row is not None

    def is_interrupted(self, task_id: str) -> bool:
        """Whether the task's last run was marked interrupted and has not restarted since."""
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT kind FROM events WHERE task_id = ? AND kind IN "
                "('task.interrupted', 'session.started') ORDER BY id DESC LIMIT 1",
                (task_id,),
            ).fetchone()
        return row is not None and row["kind"] == "task.interrupted"

    def recover_interrupted(self, *, crashed_only: bool = False) -> list[Task]:
        """Find active tasks whose runner is gone and mark their sessions interrupted.

        Tasks keep their state so they can be resumed from their last checkpoint;
        nothing is retried automatically. ``crashed_only`` is for a look while other
        tasks run: it leaves a task alone that is merely between two calls, and returns
        only the tasks it marked now.
        """
        recovered: list[Task] = []
        with self.db.transaction() as conn:
            owners = dict(tasks_repo.leased(conn))
            for task_id, owner in owners.items():
                if _runner_gone(owner):  # no need to wait for its lease to run out
                    tasks_repo.expire_lease(conn, task_id, owner, _a_moment_ago())
            for task in tasks_repo.list_unleased_active(
                conn, ACTIVE_STATES, crashed_only=crashed_only
            ):
                if crashed_only and self._may_still_run(task, owners.get(task.id, "")):
                    continue
                last = conn.execute(
                    "SELECT kind FROM events WHERE task_id = ? ORDER BY id DESC LIMIT 1",
                    (task.id,),
                ).fetchone()
                if last is not None and last["kind"] == "task.interrupted":
                    if not crashed_only:
                        recovered.append(task)
                    continue
                if awaiting_input(conn, task.id):
                    continue  # paused for the user's answers, nothing was running
                sessions = sessions_repo.list_for_task(conn, task.id)
                live = [
                    s for s in sessions if s.state in (SessionState.CREATED, SessionState.RUNNING)
                ]
                if live and all(s.metadata.get("external") for s in live):
                    # Dispatched to an external runtime (a cloud session); nothing local
                    # was interrupted, the result simply arrives outside DevFlow.
                    continue
                interrupted_sessions = []
                for session in live:
                    if not session.metadata.get("external"):
                        sessions_repo.update_runtime_info(
                            conn, session.id, metadata={"interrupted_at": utcnow_iso()}
                        )
                        sessions_repo.set_state(conn, session.id, SessionState.FAILED)
                        interrupted_sessions.append(session.id)
                events_repo.append(
                    conn,
                    "task.interrupted",
                    {"state": task.state.value, "sessions": interrupted_sessions},
                    task_id=task.id,
                )
                recovered.append(task)
        return recovered

    # --- internals -------------------------------------------------------------

    def _may_still_run(self, task: Task, owner: str) -> bool:
        if not _runner_alive(owner):
            return False
        expires, looks = self._silent.get(task.id, (None, 0))
        looks = looks + 1 if expires == task.lease_expires_at else 1
        self._silent[task.id] = (task.lease_expires_at, looks)
        return looks <= SILENT_LOOKS

    def _detach_external_sessions(self, task_id: str) -> None:
        """Close dispatched cloud sessions in DevFlow's records after a cancel.

        DevFlow cannot stop a cloud session (there is no supported API), so the record
        says so instead of claiming the session was stopped.
        """
        with self.db.transaction() as conn:
            for session in sessions_repo.list_for_task(conn, task_id):
                live = session.state in (SessionState.CREATED, SessionState.RUNNING)
                if not (live and session.metadata.get("external")):
                    continue
                sessions_repo.set_state(conn, session.id, SessionState.CANCELLED)
                where = session.external_url or "claude.ai/code"
                events_repo.append(
                    conn,
                    "session.detached",
                    {
                        "note": "DevFlow stopped tracking this cloud session; it may still "
                        "be running",
                        "user_action_required": [f"Stop or archive it on claude.ai ({where})"],
                    },
                    task_id=task_id,
                    session_id=session.id,
                )

    @staticmethod
    def _expire_pending_approvals(conn: Any, task_id: str) -> None:
        for approval in approvals_repo.list_approvals(
            conn, state=ApprovalState.PENDING, task_id=task_id
        ):
            approvals_repo.decide(
                conn,
                approval.id,
                ApprovalState.EXPIRED,
                decided_by="devflow",
                channel="system",
                note="task reached a terminal state",
            )


def awaiting_input(conn: Any, task_id: str) -> bool:
    """Whether the task's latest input marker is a request for the user's answers."""
    row = conn.execute(
        "SELECT kind FROM events WHERE task_id = ? AND kind IN "
        "('task.awaiting_input', 'task.input_received') ORDER BY id DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return row is not None and row["kind"] == "task.awaiting_input"


MAX_ANSWER_CHARS = 8_000


def record_input(conn: Any, task_id: str, text: str) -> Task:
    """Append an answer to the brief's clarifications and clear the waiting marker.

    Refuses unless the task is waiting for the user's answers, so a stray message can
    never change a task that is already running.
    """
    task = tasks_repo.get(conn, task_id)
    if task.state != TaskState.PLANNING or not awaiting_input(conn, task_id):
        raise InvalidTransitionError(f"task {task_id} is not waiting for your answers")
    answer = redact_text(text.strip())[:MAX_ANSWER_CHARS]
    if not answer:
        raise ValidationError("the answer is empty")
    assert task.brief is not None  # only a task with a brief asks questions
    brief = task.brief.model_copy(update={"clarifications": [*task.brief.clarifications, answer]})
    tasks_repo.set_brief(conn, task_id, brief)
    events_repo.append(
        conn, "task.input_received", {"answers": len(brief.clarifications)}, task_id=task_id
    )
    return tasks_repo.get(conn, task_id)
