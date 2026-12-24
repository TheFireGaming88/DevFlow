from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.domain.models import ExecutionEvent, Task
from devflow.storage.db import dumps, loads


def _row(row: sqlite3.Row) -> ExecutionEvent:
    data = dict(row)
    payload = loads(data.pop("payload_json")) or {}
    return ExecutionEvent(**data, payload=payload)


def append(
    conn: sqlite3.Connection,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    task_id: str | None = None,
    session_id: str | None = None,
) -> ExecutionEvent:
    """Append a redacted event and return it with its assigned id."""
    created = utcnow_iso()
    cursor = conn.execute(
        "INSERT INTO events(task_id, session_id, kind, payload_json, created_at)"
        " VALUES (?,?,?,?,?)",
        (task_id, session_id, kind, dumps(payload or {}), created),
    )
    row = conn.execute("SELECT * FROM events WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row(row)


def latest_payload(conn: sqlite3.Connection, task_id: str, kind: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT payload_json FROM events WHERE task_id = ? AND kind = ? ORDER BY id DESC LIMIT 1",
        (task_id, kind),
    ).fetchone()
    return dict(loads(row["payload_json"])) if row else None


def payloads(conn: sqlite3.Connection, task_id: str, kind: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT payload_json FROM events WHERE task_id = ? AND kind = ? ORDER BY id",
        (task_id, kind),
    ).fetchall()
    return [dict(loads(r["payload_json"])) for r in rows]


def payloads_of_conversation(
    conn: sqlite3.Connection, task: Task, kind: str
) -> list[dict[str, Any]]:
    """What the task and the ones before it in its conversation recorded, oldest first."""
    rows = conn.execute(
        "SELECT e.payload_json FROM events e JOIN tasks t ON t.id = e.task_id"
        " WHERE e.kind = ? AND (t.id = ? OR (t.conversation_id = ? AND t.created_at <= ?))"
        " ORDER BY e.id",
        (kind, task.id, task.conversation_id, task.created_at),
    ).fetchall()
    return [dict(loads(r["payload_json"])) for r in rows]


def session_tokens_before(
    conn: sqlite3.Connection, external_session_id: str, event_id: int
) -> dict[str, Any]:
    """What a runtime session had reported before this event, by whichever task used it."""
    row = conn.execute(
        "SELECT e.payload_json FROM execution_sessions s JOIN events e ON e.task_id = s.task_id "
        "WHERE s.external_handle = ? AND e.kind = 'runtime.result' AND e.id < ? "
        "AND json_extract(e.payload_json, '$.external_session_id') = ? "
        "ORDER BY e.id DESC LIMIT 1",
        (external_session_id, event_id, external_session_id),
    ).fetchone()
    tokens = loads(row[0]).get("tokens") if row is not None else None
    return tokens if isinstance(tokens, dict) else {}


def list_for_task(
    conn: sqlite3.Connection, task_id: str, *, after_id: int = 0, limit: int = 1000
) -> list[ExecutionEvent]:
    rows = conn.execute(
        "SELECT * FROM events WHERE task_id = ? AND id > ? ORDER BY id LIMIT ?",
        (task_id, after_id, limit),
    )
    return [_row(r) for r in rows]


def list_after(
    conn: sqlite3.Connection, after_id: int = 0, limit: int = 1000
) -> list[ExecutionEvent]:
    rows = conn.execute("SELECT * FROM events WHERE id > ? ORDER BY id LIMIT ?", (after_id, limit))
    return [_row(r) for r in rows]


def list_for_conversation(
    conn: sqlite3.Connection, conversation_id: str, *, after_id: int = 0, limit: int = 1000
) -> list[ExecutionEvent]:
    rows = conn.execute(
        "SELECT e.* FROM events e JOIN tasks t ON t.id = e.task_id"
        " WHERE t.conversation_id = ? AND e.id > ? ORDER BY e.id LIMIT ?",
        (conversation_id, after_id, limit),
    )
    return [_row(r) for r in rows]


def latest_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM events").fetchone()
    return int(row["m"])
