from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso
from devflow.domain.models import TaskOutcome, ValidationRecord
from devflow.storage.db import dumps, loads


def _row(row: sqlite3.Row) -> TaskOutcome:
    return TaskOutcome(
        task_id=row["task_id"],
        summary=row["summary"],
        validation=ValidationRecord(**loads(row["validation_json"])),
        changed_files=loads(row["changed_files_json"]),
        artifacts=loads(row["artifacts_json"]),
        decisions=loads(row["decisions_json"]),
        open_issues=loads(row["open_issues_json"]),
        metrics=loads(row["metrics_json"]),
        created_at=row["created_at"],
    )


def upsert(conn: sqlite3.Connection, outcome: TaskOutcome) -> TaskOutcome:
    conn.execute(
        "INSERT INTO task_outcomes(task_id, summary, validation_json, changed_files_json,"
        " artifacts_json, decisions_json, open_issues_json, metrics_json, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(task_id) DO UPDATE SET summary=excluded.summary,"
        " validation_json=excluded.validation_json,"
        " changed_files_json=excluded.changed_files_json, artifacts_json=excluded.artifacts_json,"
        " decisions_json=excluded.decisions_json, open_issues_json=excluded.open_issues_json,"
        " metrics_json=excluded.metrics_json",
        (
            outcome.task_id,
            outcome.summary,
            dumps(outcome.validation.model_dump(mode="json")),
            dumps(outcome.changed_files),
            dumps(outcome.artifacts),
            dumps(outcome.decisions),
            dumps(outcome.open_issues),
            dumps(outcome.metrics),
            outcome.created_at or utcnow_iso(),
        ),
    )
    result = get(conn, outcome.task_id)
    assert result is not None
    return result


def get(conn: sqlite3.Connection, task_id: str) -> TaskOutcome | None:
    row = conn.execute("SELECT * FROM task_outcomes WHERE task_id = ?", (task_id,)).fetchone()
    return _row(row) if row else None


def list_for_project(
    conn: sqlite3.Connection, project_id: str, limit: int = 10
) -> list[TaskOutcome]:
    rows = conn.execute(
        "SELECT o.* FROM task_outcomes o JOIN tasks t ON t.id = o.task_id"
        " WHERE t.project_id = ? ORDER BY o.created_at DESC LIMIT ?",
        (project_id, limit),
    )
    return [_row(r) for r in rows]
