"""Ask the user while the work waits, instead of stopping it.

The waiting side runs in its own process (an MCP server the runtime started), so the
decision travels through the database: any channel that can decide an approval, the web
chat, a terminal or later a phone, answers here too.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from devflow.domain.enums import ActionCategory, ApprovalState
from devflow.domain.models import Approval
from devflow.errors import InvalidTransitionError
from devflow.policy.approvals import ApprovalService

INLINE = "inline"  # resolution_hint key: a waiting call acts on the decision itself
REMEMBER = "remember"  # resolution_hint key: the user allowed the same for the whole task
APPROVAL_WAIT = 20 * 60.0  # below Claude Code's 30-minute idle limit for a stdio server
PROGRESS_EVERY = 15.0

Notify = Callable[[str], None]


class Closed(Exception):
    """What asked went away while it waited."""


@dataclass(frozen=True)
class Answer:
    allowed: bool
    refused: bool = False  # the user said no; otherwise nobody answered in time
    note: str | None = None


class InlineApprovals:
    def __init__(
        self,
        approvals: ApprovalService,
        *,
        task_id: str | None = None,
        session_id: str | None = None,
        wait: float = APPROVAL_WAIT,
        poll_seconds: float = 0.4,
    ) -> None:
        self.approvals = approvals
        self.task_id = task_id
        self.session_id = session_id
        self.wait = wait
        self.poll_seconds = poll_seconds

    def ask(
        self,
        category: ActionCategory,
        *,
        key: str,
        target: str,
        description: str,
        consequences: str,
        remember_label: str | None,
        stop: threading.Event,
        notify: Notify,
        hint: dict[str, Any] | None = None,
        on_asked: Callable[[Approval], None] | None = None,
        until: Callable[[], bool] | None = None,
    ) -> Answer:
        """Wait for a decision. ``key`` names what "for the rest of this task" covers;
        without a ``remember_label`` the user can only decide on this one call. ``until``
        answers with yes by itself, once what was asked about has settled."""
        if remember_label and self._remembered(key):
            return Answer(True)
        approval = self.approvals.request(
            category,
            target=target,
            description=description,
            consequences=consequences,
            task_id=self.task_id,
            session_id=self.session_id,
            resolution_hint={**(hint or {}), INLINE: key, "remember_label": remember_label},
            pause_task=False,
        )
        if on_asked is not None:
            on_asked(approval)
        started = time.monotonic()
        told = 0.0
        while True:
            current = self.approvals.get(approval.id)
            if current.state == ApprovalState.APPROVED:
                return Answer(True, note=current.decision_note)
            if current.state == ApprovalState.DENIED:
                return Answer(False, refused=True, note=current.decision_note)
            if current.state == ApprovalState.EXPIRED:
                return Answer(False)
            # "For the rest of this task" on one request answers its waiting twins too.
            if remember_label and self._remembered(key):
                self._withdraw(approval.id, "covered by an approval for the rest of the task")
                return Answer(True)
            if until is not None and until():
                self._withdraw(approval.id, "settled by itself")
                return Answer(True)
            waited = time.monotonic() - started
            if stop.is_set() or waited > self.wait:
                if not self._withdraw(approval.id, "the waiting call ended"):
                    continue  # decided in this instant: honour the decision
                if stop.is_set():
                    raise Closed
                return Answer(False)
            if waited - told >= PROGRESS_EVERY:
                told = waited
                notify("waiting for the user's approval in DevFlow")
            stop.wait(self.poll_seconds)

    def _withdraw(self, approval_id: str, reason: str) -> bool:
        try:
            self.approvals.expire(approval_id, reason)
        except InvalidTransitionError:
            return False
        return True

    def _remembered(self, key: str) -> bool:
        if self.task_id is None:
            return False
        return any(
            a.resolution_hint.get(INLINE) == key and a.resolution_hint.get(REMEMBER)
            for a in self.approvals.list_approvals(
                state=ApprovalState.APPROVED, task_id=self.task_id
            )
        )
