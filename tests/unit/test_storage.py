import json
import sqlite3

import pytest

from devflow.domain.enums import ActionCategory, KnowledgeStatus, SessionState, StepState
from devflow.domain.models import TaskOutcome, ValidationRecord
from devflow.domain.workflow import parse_workflow
from devflow.errors import InvalidTransitionError, NotFoundError, StorageError, ValidationError
from devflow.storage.db import Database, _split_sql
from devflow.storage.repositories import approvals, events, outcomes, projects, sessions, tasks
from devflow.storage.repositories import workflows as workflows_repo


def test_migrate_is_idempotent(db: Database) -> None:
    assert db.schema_version() == db.latest_version() >= 1
    assert db.migrate() == []


def test_check_ready_without_db(tmp_path) -> None:  # type: ignore[no-untyped-def]
    database = Database(tmp_path / "none.db")
    with pytest.raises(StorageError, match="devflow init"):
        database.check_ready()
    assert not (tmp_path / "none.db").exists()


def test_split_sql_handles_triggers() -> None:
    sql = "CREATE TABLE a(x);\nCREATE TRIGGER t AFTER INSERT ON a BEGIN SELECT 1; END;\n"
    assert len(_split_sql(sql)) == 2


def test_projects_unique_and_lookup(db: Database) -> None:
    with db.transaction() as conn:
        project = projects.create(conn, "game", root_path="/tmp/game")
        with pytest.raises(ValidationError):
            projects.create(conn, "game")
    with db.read() as conn:
        assert projects.find(conn, "game").id == project.id
        assert projects.find(conn, project.id).name == "game"
        with pytest.raises(NotFoundError):
            projects.find(conn, "missing")


def test_task_roundtrip_and_steps(db: Database) -> None:
    with db.transaction() as conn:
        task = tasks.insert(conn, title="t", request_text="do it")
        tasks.start_step(conn, task.id, "execute", "runtime_execution")
        tasks.finish_step(conn, task.id, "execute", StepState.FAILED, error={"message": "boom"})
        step = tasks.start_step(conn, task.id, "execute", "runtime_execution")
        assert step.attempt == 2
        tasks.finish_step(conn, task.id, "execute", StepState.COMPLETED, output={"ok": True})
    with db.read() as conn:
        steps = tasks.get_steps(conn, task.id)
        assert len(steps) == 1
        assert steps[0].state == StepState.COMPLETED
        assert steps[0].output == {"ok": True}
        assert steps[0].error is None


def test_events_are_redacted_at_rest(db: Database) -> None:
    with db.transaction() as conn:
        task = tasks.insert(conn, title="t", request_text="x")
        event = events.append(
            conn, "runtime.output", {"text": "key sk-ant-oat01-SECRETSECRET99"}, task_id=task.id
        )
    with db.read() as conn:
        raw = conn.execute("SELECT payload_json FROM events WHERE id = ?", (event.id,)).fetchone()
    assert "SECRETSECRET99" not in raw["payload_json"]
    assert json.loads(raw["payload_json"])["text"].startswith("key [REDACTED]")


def test_event_ids_monotonic(db: Database) -> None:
    with db.transaction() as conn:
        task = tasks.insert(conn, title="t", request_text="x")
        ids = [events.append(conn, "k", {"i": i}, task_id=task.id).id for i in range(5)]
    assert ids == sorted(ids)
    with db.read() as conn:
        assert [e.id for e in events.list_for_task(conn, task.id, after_id=ids[1])] == ids[2:]


def test_foreign_keys_enforced(db: Database) -> None:
    with pytest.raises(StorageError), db.transaction() as conn:
        conn.execute(
            "INSERT INTO task_steps(id, task_id, step_key, step_type, state)"
            " VALUES ('s','missing','k','t','pending')"
        )


def test_sessions_state_machine(db: Database) -> None:
    with db.transaction() as conn:
        task = tasks.insert(conn, title="t", request_text="x")
        ses = sessions.create(
            conn, task_id=task.id, runtime="claude-cli", model="haiku", effort=None
        )
        sessions.set_state(conn, ses.id, SessionState.RUNNING)
        sessions.update_runtime_info(conn, ses.id, external_handle="abc", metadata={"a": 1})
        sessions.update_runtime_info(conn, ses.id, metadata={"b": 2})
        done = sessions.set_state(conn, ses.id, SessionState.COMPLETED)
        assert done.ended_at is not None
        assert done.metadata == {"a": 1, "b": 2}
        assert done.external_handle == "abc"
        with pytest.raises(InvalidTransitionError):
            sessions.set_state(conn, ses.id, SessionState.RUNNING)


def test_outcome_upsert(db: Database) -> None:
    with db.transaction() as conn:
        task = tasks.insert(conn, title="t", request_text="x")
        outcome = TaskOutcome(
            task_id=task.id,
            summary="first",
            validation=ValidationRecord(status="unverified", unverified=["tests"]),
            created_at="2026-01-01T00:00:00+00:00",
        )
        outcomes.upsert(conn, outcome)
        outcomes.upsert(conn, outcome.model_copy(update={"summary": "second"}))
        stored = outcomes.get(conn, task.id)
    assert stored is not None and stored.summary == "second"
    assert stored.validation.unverified == ["tests"]


def test_approval_repo(db: Database) -> None:
    with db.transaction() as conn:
        a = approvals.create(
            conn,
            category=ActionCategory.RUNTIME_TOOL_PERMISSION,
            target="Bash(npm install)",
            description="install deps",
            resolution_hint={"allow_rule": "Bash(npm install)"},
        )
    with db.read() as conn:
        got = approvals.get(conn, a.id)
    assert got.resolution_hint == {"allow_rule": "Bash(npm install)"}


def test_workflow_versions_immutable(db: Database) -> None:
    definition = parse_workflow(
        {"id": "a.b", "version": 1, "domain": "qa", "steps": [{"id": "s", "type": "tool"}]}
    )
    with db.transaction() as conn:
        first = workflows_repo.register_version(conn, definition)
        again = workflows_repo.register_version(conn, definition)
        assert first.id == again.id
        changed = definition.model_copy(update={"description": "different"})
        with pytest.raises(ValidationError, match="bump the version"):
            workflows_repo.register_version(conn, changed)
        promoted = workflows_repo.set_status(conn, "a.b", 1, KnowledgeStatus.VALIDATED)
        assert promoted.status == KnowledgeStatus.VALIDATED


def test_wal_mode(db: Database) -> None:
    conn = sqlite3.connect(db.path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        conn.close()
