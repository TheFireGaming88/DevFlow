"""Approval policy and approval records (spec 9.1, ORC-006, MOB-004).

Every category in spec 9.1 requires an explicit human decision; the list is not
configurable in this release. Decisions from any channel (CLI, web, a future phone
client) go through :meth:`ApprovalService.decide`, so no channel can bypass the
policy.
"""

from __future__ import annotations

from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.domain.enums import ActionCategory, ApprovalState, TaskState
from devflow.domain.lifecycle import can_transition
from devflow.domain.models import Approval
from devflow.errors import InvalidTransitionError, PolicyError, ValidationError
from devflow.storage.db import Database
from devflow.storage.repositories import approvals as approvals_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import tasks as tasks_repo

log = get_logger("policy")

REQUIRES_APPROVAL: frozenset[ActionCategory] = frozenset(ActionCategory)

CATEGORY_CONSEQUENCES: dict[ActionCategory, str] = {
    ActionCategory.INSTALL_CAPABILITY: "New executable code will be installed or enabled.",
    ActionCategory.GRANT_PERMISSION: "A tool or service gains new permissions or credentials.",
    ActionCategory.EXECUTE_UNTRUSTED_CODE: "Code from an untrusted source will run.",
    ActionCategory.DESTRUCTIVE_FILE_OPERATION: "Files may be deleted or overwritten.",
    ActionCategory.MODIFY_GLOBAL_SETTINGS: "System-wide settings will change.",
    ActionCategory.PUBLISH_EXTERNAL: "Content becomes visible outside your machine.",
    ActionCategory.SPEND_MONEY: "Paid services or usage beyond the approved budget.",
    ActionCategory.UPLOAD_PRIVATE_DATA: "Private project files are sent to an external service.",
    ActionCategory.MODIFY_OUTSIDE_WORKSPACE: "Data outside the task workspace will change.",
    ActionCategory.RUNTIME_TOOL_PERMISSION: (
        "The execution runtime will be allowed to run this tool call when the task resumes."
    ),
    ActionCategory.WORKFLOW_GATE: "The workflow continues past this checkpoint when resumed.",
    ActionCategory.CHOICE: "It only decides how this request runs.",
}


def requires_approval(category: ActionCategory) -> bool:
    return category in REQUIRES_APPROVAL


class ApprovalService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def request(
        self,
        category: ActionCategory,
        *,
        target: str,
        description: str,
        task_id: str | None = None,
        session_id: str | None = None,
        consequences: str | None = None,
        resolution_hint: dict[str, Any] | None = None,
        pause_task: bool = True,
    ) -> Approval:
        """Record a pending approval and, when possible, move the task to awaiting_approval."""
        with self.db.transaction() as conn:
            approval = approvals_repo.create(
                conn,
                category=category,
                target=target,
                description=description,
                consequences=consequences or CATEGORY_CONSEQUENCES[category],
                task_id=task_id,
                session_id=session_id,
                resolution_hint=resolution_hint,
            )
            events_repo.append(
                conn,
                "approval.requested",
                {
                    "approval_id": approval.id,
                    "category": category.value,
                    "target": approval.target,
                    "description": approval.description,
                },
                task_id=task_id,
                session_id=session_id,
            )
            if task_id and pause_task:
                task = tasks_repo.get(conn, task_id)
                if can_transition(task.state, TaskState.AWAITING_APPROVAL):
                    tasks_repo.set_state(conn, task_id, TaskState.AWAITING_APPROVAL)
                    events_repo.append(
                        conn,
                        "task.state_changed",
                        {
                            "from": task.state.value,
                            "to": TaskState.AWAITING_APPROVAL.value,
                            "reason": f"approval {approval.id} requested",
                        },
                        task_id=task_id,
                    )
        log.info("approval %s requested (%s)", approval.id, category.value)
        return approval

    def decide(
        self,
        approval_id: str,
        *,
        approve: bool,
        decided_by: str = "user",
        channel: str = "cli",
        note: str | None = None,
        for_task: bool = False,
    ) -> Approval:
        """``for_task`` also allows the same kind of call for the rest of the task, where
        the request offers that (``remember_label`` in its hint)."""
        with self.db.transaction() as conn:
            current = approvals_repo.get(conn, approval_id)
            if current.state != ApprovalState.PENDING:
                raise InvalidTransitionError(
                    f"approval {approval_id} is already {current.state.value}"
                )
            hint = current.resolution_hint
            if approve and for_task:
                if not hint.get("remember_label"):
                    raise ValidationError("this request can only be approved on its own")
                remembered = {**hint, "remember": True}
                if hint.get("rule"):
                    remembered["allow_rule"] = hint["rule"]  # also when the task is resumed
                approvals_repo.set_hint(conn, approval_id, remembered)
            state = ApprovalState.APPROVED if approve else ApprovalState.DENIED
            decided = approvals_repo.decide(
                conn, approval_id, state, decided_by=decided_by, channel=channel, note=note
            )
            events_repo.append(
                conn,
                "approval.decided",
                {
                    "approval_id": approval_id,
                    "decision": state.value,
                    "channel": channel,
                    "for_task": approve and for_task,
                },
                task_id=current.task_id,
                session_id=current.session_id,
            )
        return decided

    def expire(self, approval_id: str, reason: str) -> Approval:
        """Withdraw a request nobody decided, when what asked for it is no longer waiting."""
        with self.db.transaction() as conn:
            current = approvals_repo.get(conn, approval_id)
            if current.state != ApprovalState.PENDING:
                raise InvalidTransitionError(
                    f"approval {approval_id} is already {current.state.value}"
                )
            expired = approvals_repo.decide(
                conn,
                approval_id,
                ApprovalState.EXPIRED,
                decided_by="devflow",
                channel="devflow",
                note=reason,
            )
            events_repo.append(
                conn,
                "approval.decided",
                {"approval_id": approval_id, "decision": "expired", "channel": "devflow"},
                task_id=current.task_id,
                session_id=current.session_id,
            )
        return expired

    def expire_inline(self, task_id: str) -> int:
        """Withdraw requests of a run that ended while its tool call was still waiting."""
        waiting = self.list_approvals(state=ApprovalState.PENDING, task_id=task_id)
        count = 0
        for approval in waiting:
            if approval.resolution_hint.get("inline"):
                try:
                    self.expire(approval.id, "the run ended before a decision")
                    count += 1
                except InvalidTransitionError:
                    pass  # decided in the meantime
        return count

    def get(self, approval_id: str) -> Approval:
        with self.db.read() as conn:
            return approvals_repo.get(conn, approval_id)

    def list_approvals(
        self, *, state: ApprovalState | None = None, task_id: str | None = None
    ) -> list[Approval]:
        with self.db.read() as conn:
            return approvals_repo.list_approvals(conn, state=state, task_id=task_id)

    def ensure_approved(self, category: ActionCategory, target: str, task_id: str) -> Approval:
        """Raise PolicyError unless an approved approval covers this action."""
        for approval in self.list_approvals(state=ApprovalState.APPROVED, task_id=task_id):
            if approval.category == category and approval.target == target:
                return approval
        raise PolicyError(f"{category.value} on {target!r} requires approval")
