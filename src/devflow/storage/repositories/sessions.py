from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import CleanupState, LearningState, SessionState
from devflow.domain.lifecycle import check_session_transition
from devflow.domain.models import ExecutionSession
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads


def _row(row: sqlite3.Row) -> ExecutionSession:
    data = dict(row)
    report = loads(data.pop("cleanup_report_json"))
    metadata = loads(data.pop("metadata_json")) or {}
    return ExecutionSession(**data, cleanup_report=report, metadata=metadata)


def create(
    conn: sqlite3.Connection,
    *,
    task_id: str,
    runtime: str,
    model: str | None,
    effort: str | None,
    metadata: dict[str, Any] | None = None,
) -> ExecutionSession:
    session = ExecutionSession(
        id=new_id("ses"),
        task_id=task_id,
        runtime=runtime,
        model=model,
        effort=effort,
        metadata=metadata or {},
        started_at=utcnow_iso(),
    )
    conn.execute(
        "INSERT INTO execution_sessions(id, task_id, runtime, model, effort, state,"
        " learning_state, cleanup_state, metadata_json, started_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            session.id,
            session.task_id,
            session.runtime,
            session.model,
            session.effort,
            session.state.value,
            session.learning_state.value,
            session.cleanup_state.value,
            dumps(session.metadata),
            session.started_at,
        ),
    )
    return session


def get(conn: sqlite3.Connection, session_id: str) -> ExecutionSession:
    row = conn.execute("SELECT * FROM execution_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"execution session {session_id} not found")
    return _row(row)


def list_for_task(conn: sqlite3.Connection, task_id: str) -> list[ExecutionSession]:
    rows = conn.execute(
        "SELECT * FROM execution_sessions WHERE task_id = ? ORDER BY started_at, id", (task_id,)
    )
    return [_row(r) for r in rows]


def last_of_conversation(
    conn: sqlite3.Connection, conversation_id: str, task_id: str
) -> ExecutionSession | None:
    """The session that did the conversation's last work before ``task_id``. None when a
    later request ended without one: the session would not know about it."""
    row = conn.execute(
        "SELECT s.* FROM execution_sessions s JOIN tasks t ON t.id = s.task_id"
        " WHERE t.conversation_id = ? AND s.task_id != ?"
        " AND COALESCE(json_extract(s.metadata_json, '$.purpose'), 'execute') = 'execute'"
        " ORDER BY s.started_at DESC, s.id DESC LIMIT 1",
        (conversation_id, task_id),
    ).fetchone()
    if row is None:
        return None
    missed = conn.execute(
        "SELECT 1 FROM tasks t WHERE t.conversation_id = ? AND t.id != ? AND t.state != 'received'"
        " AND t.created_at > (SELECT created_at FROM tasks WHERE id = ?)"
        " AND NOT EXISTS (SELECT 1 FROM execution_sessions s WHERE s.task_id = t.id)",
        (conversation_id, task_id, row["task_id"]),
    ).fetchone()
    return None if missed else _row(row)


def list_by_state(conn: sqlite3.Connection, states: list[SessionState]) -> list[ExecutionSession]:
    rows = conn.execute(
        f"SELECT * FROM execution_sessions WHERE state IN ({','.join('?' for _ in states)})"
        " ORDER BY started_at",
        [s.value for s in states],
    )
    return [_row(r) for r in rows]


def set_state(conn: sqlite3.Connection, session_id: str, state: SessionState) -> ExecutionSession:
    current = get(conn, session_id)
    if current.state == state:
        return current
    check_session_transition(current.state, state)
    ended = utcnow_iso() if state != SessionState.RUNNING else None
    conn.execute(
        "UPDATE execution_sessions SET state = ?, ended_at = COALESCE(?, ended_at) WHERE id = ?",
        (state.value, ended, session_id),
    )
    return get(conn, session_id)


def update_runtime_info(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    external_handle: str | None = None,
    external_url: str | None = None,
    effective_model: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    current = get(conn, session_id)
    merged = {**current.metadata, **(metadata or {})}
    conn.execute(
        "UPDATE execution_sessions SET external_handle = COALESCE(?, external_handle),"
        " external_url = COALESCE(?, external_url),"
        " effective_model = COALESCE(?, effective_model), metadata_json = ? WHERE id = ?",
        (external_handle, external_url, effective_model, dumps(merged), session_id),
    )


def set_learning_state(conn: sqlite3.Connection, session_id: str, state: LearningState) -> None:
    conn.execute(
        "UPDATE execution_sessions SET learning_state = ? WHERE id = ?", (state.value, session_id)
    )


def set_cleanup(
    conn: sqlite3.Connection, session_id: str, state: CleanupState, report: dict[str, Any]
) -> None:
    conn.execute(
        "UPDATE execution_sessions SET cleanup_state = ?, cleanup_report_json = ? WHERE id = ?",
        (state.value, dumps(report), session_id),
    )
