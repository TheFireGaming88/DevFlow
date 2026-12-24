"""Sending, answering and stopping work: one path for the page and the phone."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from devflow.app_context import AppContext
from devflow.chat.service import LiveTurn, PreparedTurn, QueuedTurn
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import ApprovalState, TaskState
from devflow.domain.models import Approval, Task
from devflow.errors import InvalidTransitionError
from devflow.orchestrator.workflow_runner import STARTED_EVENT as WORKFLOW_STARTED
from devflow.runtimes.base import CancelToken
from devflow.web.runs import RunManager

log = get_logger("web")


class Turns:
    def __init__(self, ctx: AppContext, runs: RunManager) -> None:
        self.ctx = ctx
        self.runs = runs

    def send(
        self, conversation_id: str, text: str, *, live: bool = False, **options: Any
    ) -> PreparedTurn | QueuedTurn | LiveTurn:
        """Record a message and start its task, unless it waits in the queue.

        ``live``: give it to the work that is running, which reads it as soon as it can.
        When nothing runs, or the runtime does not listen, it is sent like any other."""
        told = self._tell(conversation_id, text, options) if live else None
        if told is not None:
            return told
        turn = self.ctx.chat.submit(conversation_id, text, **options)
        if isinstance(turn, PreparedTurn):
            self.start(turn)
        return turn

    def _tell(
        self, conversation_id: str, text: str, options: dict[str, Any]
    ) -> QueuedTurn | LiveTurn | None:
        chat = self.ctx.chat
        task = chat.active_task(conversation_id)
        token = self.runs.token(task.id) if task else None
        if task is None or token is None or task.runtime is None:
            return None
        if self.ctx.tasks.is_awaiting_input(task.id):  # the message is the answer
            return None
        if not self.ctx.runtimes.get(task.runtime).capabilities().live_messages:
            return None
        told = chat.tell(task, text, token.inbox, attachments=options.get("attachments"))
        if isinstance(told, QueuedTurn):  # the work ended in between
            self.start_next(conversation_id)
        if options.get("permission_mode"):
            chat.set_permission_mode(conversation_id, options["permission_mode"])
        if options.get("limit_windows"):
            chat.set_limit_windows(conversation_id, options["limit_windows"])
        return told

    def start(self, prepared: PreparedTurn) -> None:
        conversation_id = prepared.conversation.id

        def job(token: CancelToken) -> None:
            turn = self.ctx.chat.execute(prepared, cancel=token)
            if turn.task.state == TaskState.COMPLETED:
                self.start_next(conversation_id)

        self.runs.start(prepared.task.id, job)

    def start_next(self, conversation_id: str) -> str | None:
        """Start the conversation's next queued request, if it is free (CHAT-008)."""
        prepared = self.ctx.chat.start_queued(conversation_id)
        if prepared is None:
            return None
        self.start(prepared)
        return prepared.task.id

    def go_on_waiting(self, tasks: list[Task]) -> None:
        """Take up the tasks that waited for the usage limit when DevFlow was closed."""
        for task in tasks:
            if self.ctx.runner.limits.waits_now(task.id) is None:
                continue
            try:
                self.start_again(task.id)
            except Exception:
                log.exception("task %s could not go on waiting for the limit", task.id)

    def _start_run(self, task_id: str, job: Callable[[CancelToken], object]) -> None:
        if task_id in self.runs.active():
            raise InvalidTransitionError(f"task {task_id} is running already")
        self.runs.start(task_id, job)

    def start_again(self, task_id: str) -> None:
        """Go on with a task that waited for approvals or was interrupted."""
        ctx = self.ctx
        task = ctx.tasks.get(task_id)
        if task.state != TaskState.AWAITING_APPROVAL:
            ctx.tasks.recover_interrupted()
            if not ctx.tasks.is_interrupted(task_id):
                raise InvalidTransitionError(
                    f"task {task_id} is {task.state.value}; only tasks awaiting approval or "
                    "interrupted tasks resume"
                )
        if task.conversation_id:
            conversation_id = task.conversation_id

            def job(token: CancelToken) -> None:
                turn = ctx.chat.resume(task_id, cancel=token)
                if turn.task.state == TaskState.COMPLETED:
                    self.start_next(conversation_id)

            self._start_run(task_id, job)
        elif ctx.tasks.has_event(task_id, WORKFLOW_STARTED):
            self._start_run(task_id, lambda token: ctx.workflows.resume(task_id, cancel=token))
        else:
            self._start_run(task_id, lambda token: ctx.runner.resume_task(task_id, cancel=token))

    def decide(
        self,
        approval_id: str,
        *,
        approve: bool,
        for_task: bool = False,
        note: str | None = None,
        resume: bool = False,
        decided_by: str = "user",
        channel: str = "web",
    ) -> tuple[Approval, bool]:
        """Answer a question; with ``resume`` go on when it was the task's last open one."""
        ctx = self.ctx
        approval = ctx.approvals.decide(
            approval_id,
            approve=approve,
            decided_by=decided_by,
            channel=channel,
            note=note,
            for_task=for_task,
        )
        if not resume or not approval.task_id or approval.resolution_hint.get("inline"):
            return approval, False
        still_open = ctx.approvals.list_approvals(
            state=ApprovalState.PENDING, task_id=approval.task_id
        )
        if still_open or ctx.tasks.get(approval.task_id).state != TaskState.AWAITING_APPROVAL:
            return approval, False
        self.start_again(approval.task_id)
        return approval, True

    def cancel(self, task_id: str, reason: str = "cancelled from the web UI") -> dict[str, Any]:
        if self.runs.cancel(task_id):
            self.ctx.tasks.add_event(task_id, "task.stopping")
            return {
                "task_id": task_id,
                "cancel": "requested",
                "waiting": self.ctx.tasks.waiting_on(task_id),
            }
        task = self.ctx.chat.cancel(task_id, reason)
        return {
            "task_id": task_id,
            "cancel": "done",
            "state": task.state.value,
            "waiting": self.ctx.tasks.waiting_on(task_id),
        }
