"""Sending, answering and stopping work: one path for the page and the phone."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from devflow.app_context import AppContext
from devflow.chat.service import PreparedTurn, QueuedTurn
from devflow.domain.enums import ApprovalState, TaskState
from devflow.domain.models import Approval
from devflow.errors import InvalidTransitionError
from devflow.orchestrator.workflow_runner import STARTED_EVENT as WORKFLOW_STARTED
from devflow.runtimes.base import CancelToken
from devflow.web.runs import RunManager


class Turns:
    def __init__(self, ctx: AppContext, runs: RunManager) -> None:
        self.ctx = ctx
        self.runs = runs

    def send(self, conversation_id: str, text: str, **options: Any) -> PreparedTurn | QueuedTurn:
        """Record a message and start its task, unless it waits in the queue."""
        turn = self.ctx.chat.submit(conversation_id, text, **options)
        if isinstance(turn, PreparedTurn):
            self.start(turn)
        return turn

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
