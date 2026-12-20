import pytest

from devflow.core.clock import utcnow_iso
from devflow.domain.enums import ActionCategory, ApprovalState, SessionState, TaskState
from devflow.domain.models import TaskOutcome, ValidationRecord
from devflow.errors import InvalidTransitionError, NotFoundError, PolicyError, ValidationError
from devflow.orchestrator.task_service import TaskService, make_title
from devflow.policy.approvals import ApprovalService
from devflow.storage.db import Database
from devflow.storage.repositories import projects, sessions


def _drive_to_validating(service: TaskService, task_id: str) -> None:
    for state in (TaskState.PLANNING, TaskState.EXECUTING, TaskState.VALIDATING):
        service.transition(task_id, state)


def test_submit_creates_received_task_with_event(db: Database) -> None:
    service = TaskService(db)
    task = service.submit("  Build an inventory system\nwith stacking  ")
    assert task.state == TaskState.RECEIVED
    assert task.title == "Build an inventory system"
    assert [e.kind for e in service.events(task.id)] == ["task.received"]


def test_submit_validation(db: Database) -> None:
    service = TaskService(db)
    with pytest.raises(ValidationError):
        service.submit("   ")
    with pytest.raises(NotFoundError):
        service.submit("x", project="nope")
    with db.transaction() as conn:
        projects.create(conn, "game")
    assert service.submit("x", project="game").project_id is not None


def test_make_title_truncates() -> None:
    assert make_title("a" * 200).endswith("\u2026")
    assert len(make_title("a" * 200)) == 80


def test_transitions_are_enforced_and_logged(db: Database) -> None:
    service = TaskService(db)
    task = service.submit("x")
    with pytest.raises(InvalidTransitionError):
        service.transition(task.id, TaskState.COMPLETED)
    _drive_to_validating(service, task.id)
    kinds = [e.kind for e in service.events(task.id)]
    assert kinds.count("task.state_changed") == 3


def test_completion_requires_outcome(db: Database) -> None:
    service = TaskService(db)
    task = service.submit("x")
    _drive_to_validating(service, task.id)
    with pytest.raises(InvalidTransitionError, match="outcome"):
        service.transition(task.id, TaskState.COMPLETED)
    service.record_outcome(
        TaskOutcome(
            task_id=task.id,
            summary="done",
            validation=ValidationRecord(status="unverified", unverified=["no tests available"]),
            created_at=utcnow_iso(),
        )
    )
    done = service.transition(task.id, TaskState.COMPLETED)
    assert done.state == TaskState.COMPLETED
    assert done.completed_at is not None


def test_cancel_and_terminal_guard(db: Database) -> None:
    service = TaskService(db)
    approvals = ApprovalService(db)
    task = service.submit("x")
    pending = approvals.request(
        ActionCategory.PUBLISH_EXTERNAL, target="place 123", description="publish", task_id=task.id
    )
    cancelled = service.cancel(task.id)
    assert cancelled.state == TaskState.CANCELLED
    assert approvals.get(pending.id).state == ApprovalState.EXPIRED
    with pytest.raises(InvalidTransitionError):
        service.cancel(task.id)


def test_fail_records_redacted_error(db: Database) -> None:
    service = TaskService(db)
    task = service.submit("x")
    failed = service.fail(task.id, "runtime said sk-ant-oat01-LEAKEDTOKEN123")
    assert failed.error is not None
    assert "LEAKEDTOKEN123" not in str(failed.error)


def test_lease_and_recovery(db: Database) -> None:
    service = TaskService(db)
    task = service.submit("x")
    service.transition(task.id, TaskState.PLANNING)
    service.transition(task.id, TaskState.EXECUTING)
    with db.transaction() as conn:
        ses = sessions.create(conn, task_id=task.id, runtime="claude-cli", model=None, effort=None)
        sessions.set_state(conn, ses.id, SessionState.RUNNING)

    owner = service.acquire_lease(task.id, "host:1")
    with pytest.raises(InvalidTransitionError):
        service.acquire_lease(task.id, "host:2")
    assert service.recover_interrupted() == []  # lease is live

    service.release_lease(task.id, owner)  # simulates a crashed runner whose lease lapsed
    recovered = service.recover_interrupted()
    assert [t.id for t in recovered] == [task.id]
    assert service.get(task.id).state == TaskState.EXECUTING  # resumable, not failed
    with db.read() as conn:
        assert sessions.get(conn, ses.id).state == SessionState.FAILED
    # A second recovery pass does not duplicate the interruption event.
    service.recover_interrupted()
    kinds = [e.kind for e in service.events(task.id)]
    assert kinds.count("task.interrupted") == 1


def test_approval_pauses_task_and_decision_is_final(db: Database) -> None:
    service = TaskService(db)
    approvals = ApprovalService(db)
    task = service.submit("x")
    service.transition(task.id, TaskState.PLANNING)
    service.transition(task.id, TaskState.EXECUTING)
    approval = approvals.request(
        ActionCategory.RUNTIME_TOOL_PERMISSION,
        target="Bash(rm -rf build)",
        description="Claude Code wants to run rm -rf build",
        task_id=task.id,
    )
    assert service.get(task.id).state == TaskState.AWAITING_APPROVAL
    with pytest.raises(PolicyError):
        approvals.ensure_approved(
            ActionCategory.RUNTIME_TOOL_PERMISSION, "Bash(rm -rf build)", task.id
        )
    decided = approvals.decide(approval.id, approve=True, channel="web")
    assert decided.state == ApprovalState.APPROVED and decided.channel == "web"
    approvals.ensure_approved(ActionCategory.RUNTIME_TOOL_PERMISSION, "Bash(rm -rf build)", task.id)
    with pytest.raises(InvalidTransitionError):
        approvals.decide(approval.id, approve=False)
