from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso
from devflow.domain.models import TaskOutcome, ValidationRecord
from devflow.storage.db import dumps, loads
from devflow.storage.fts import match_query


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
    conn.execute("DELETE FROM task_outcomes_fts WHERE task_id = ?", (outcome.task_id,))
    conn.execute(
        "INSERT INTO task_outcomes_fts(task_id, text)"
        " SELECT id, title || char(10) || request_text || char(10) || ? FROM tasks WHERE id = ?",
        (outcome.summary, outcome.task_id),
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


def search(
    conn: sqlite3.Connection,
    text: str,
    *,
    conversation_id: str | None = None,
    project_id: str | None = None,
    limit: int = 20,
) -> list[dict[str, str | None]]:
    """Finished tasks whose title, request or summary match ``text``, best first (CHAT-009)."""
    query = match_query(text)
    if query is None:
        return []
    sql = (
        "SELECT t.id, t.conversation_id, t.project_id, t.title, t.state, t.completed_at,"
        " o.summary FROM task_outcomes_fts f JOIN task_outcomes o ON o.task_id = f.task_id"
        " JOIN tasks t ON t.id = o.task_id WHERE task_outcomes_fts MATCH ?"
    )
    params: list[object] = [query]
    if conversation_id:
        sql += " AND t.conversation_id = ?"
        params.append(conversation_id)
    if project_id:
        sql += " AND t.project_id = ?"
        params.append(project_id)
    sql += " ORDER BY bm25(task_outcomes_fts) LIMIT ?"
    params.append(limit)
    keys = ("task_id", "conversation_id", "project_id", "title", "state", "completed_at", "summary")
    return [dict(zip(keys, row, strict=True)) for row in conn.execute(sql, params)]
