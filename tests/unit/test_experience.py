from __future__ import annotations

import pytest

from devflow.core.clock import utcnow_iso
from devflow.domain.enums import KnowledgeStatus, Scope, TaskState, ValidationStatus
from devflow.domain.models import Task, TaskOutcome, ValidationRecord
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.experience.extraction import assess
from devflow.experience.service import ExperienceService
from devflow.orchestrator.task_service import TaskService
from devflow.storage.db import Database
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import projects as projects_repo


@pytest.mark.parametrize(
    ("statement", "evidence", "accepted", "kind"),
    [
        (
            "Run the Roblox tests with run-in-roblox before publishing",
            "tests passed",
            True,
            "lesson",
        ),
        ("short", "x", False, None),
        ("The API key is sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA for staging", "e", False, None),
        ("Build output lives in /tmp/build-1234/out for this run", "seen", False, None),
        ("user: please fix it\nassistant: done, fixed everything", "log", False, None),
        ("Use the shared Luau module loader for all server scripts", "", False, None),
        ("The physics step probably needs a smaller timestep", "one run", True, "hypothesis"),
        ("x" * 700, "e", False, None),
    ],
)
def test_assess_filters(statement: str, evidence: str, accepted: bool, kind: str | None) -> None:
    verdict = assess(statement, evidence, validation_status="passed")
    assert verdict.accepted is accepted, verdict.reason
    if kind:
        assert verdict.kind == kind


def test_assess_confidence_by_validation() -> None:
    s, e = "Prefer StreamingEnabled for large maps in this game", "load time dropped"
    assert assess(s, e, validation_status="passed").confidence == 0.6
    assert assess(s, e, validation_status="partial").confidence == 0.5
    failed = assess(s, e, validation_status="failed")
    assert failed.kind == "hypothesis" and failed.confidence == 0.3


def _task_and_outcome(db: Database, lessons: list[dict[str, str]]) -> tuple[Task, TaskOutcome]:
    with db.transaction() as conn:
        project = projects_repo.create(conn, name="game", root_path=None)
    task = TaskService(db).submit("do it", project="game")
    outcome = TaskOutcome(
        task_id=task.id,
        summary="done",
        validation=ValidationRecord(status=ValidationStatus.PARTIAL),
        metrics={"lessons": lessons, "effective_models": ["claude-haiku-5-5"]},
        created_at=utcnow_iso(),
    )
    assert task.project_id == project.id
    return task, outcome


def test_extraction_creates_scoped_candidates_and_skips_duplicates(db: Database) -> None:
    lessons = [
        {
            "statement": "Use the shared Luau module loader for server scripts",
            "evidence": "all scripts loaded",
            "scope": "global",
        },
        {"statement": "tiny", "evidence": "x"},
        {"statement": "Use the shared Luau module loader, for server scripts!", "evidence": "dup"},
    ]
    task, outcome = _task_and_outcome(db, lessons)
    service = ExperienceService(db)
    report = service.extract_from_outcome(task, outcome, session_id="ses_1")
    assert len(report.created) == 1
    record = report.created[0]
    assert record.status == KnowledgeStatus.CANDIDATE
    # Proposed global scope is recorded but not applied (spec 10.3).
    assert record.scope == Scope.PROJECT
    assert record.provenance["proposed_scope"] == "global"
    assert record.provenance["task_id"] == task.id
    assert record.confidence == 0.5
    assert report.rejected[0]["reason"] == "too short to be reusable"
    assert report.duplicates == [record.id]


def test_review_lifecycle(db: Database) -> None:
    task, outcome = _task_and_outcome(
        db, [{"statement": "Keep RemoteEvents in ReplicatedStorage/Remotes", "evidence": "ok"}]
    )
    service = ExperienceService(db)
    record = service.extract_from_outcome(task, outcome).created[0]
    with db.read() as conn:
        assert (
            experience_repo.search_validated(
                conn, "RemoteEvents", project_id=task.project_id, limit=5
            )
            == []
        )
    promoted = service.promote(record.id, confidence=0.8, note="checked")
    assert promoted.status == KnowledgeStatus.VALIDATED and promoted.confidence == 0.8
    assert promoted.provenance["validated_by"] == "user"
    with db.read() as conn:
        found = experience_repo.search_validated(
            conn, "where do RemoteEvents go?", project_id=task.project_id, limit=5
        )
        assert [r.id for r in found] == [record.id]
        # Another project never sees project-scoped knowledge.
        assert (
            experience_repo.search_validated(conn, "RemoteEvents", project_id="prj_x", limit=5)
            == []
        )
    with pytest.raises(InvalidTransitionError):
        service.reject(record.id, reason="no")
    retired = service.invalidate(record.id, reason="moved to a new folder")
    assert retired.status == KnowledgeStatus.SUPERSEDED
    assert retired.invalidated_reason == "moved to a new folder"
    with db.read() as conn:
        assert (
            experience_repo.search_validated(
                conn, "RemoteEvents", project_id=task.project_id, limit=5
            )
            == []
        )


def test_promote_validation(db: Database) -> None:
    task, outcome = _task_and_outcome(
        db, [{"statement": "Keep RemoteEvents in ReplicatedStorage/Remotes", "evidence": "ok"}]
    )
    service = ExperienceService(db)
    record = service.extract_from_outcome(task, outcome).created[0]
    with pytest.raises(ValidationError):
        service.promote(record.id, confidence=2.0)
    globalized = service.promote(record.id, scope=Scope.GLOBAL)
    assert globalized.scope == Scope.GLOBAL
    with db.read() as conn:
        assert experience_repo.search_validated(conn, "RemoteEvents", project_id=None, limit=5)
    assert task.state == TaskState.RECEIVED
