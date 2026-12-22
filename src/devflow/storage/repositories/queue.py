"""Queued follow-up requests per conversation."""

from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso


def enqueue(
    conn: sqlite3.Connection,
    conversation_id: str,
    task_id: str,
    *,
    cwd: str | None = None,
    sent_at: str | None = None,
) -> int:
    """Add a task to the queue, in the order the requests were sent; returns its 1-based
    position. ``sent_at``: when it was sent, if that was earlier than now."""
    conn.execute(
        "INSERT INTO conversation_queue(task_id, conversation_id, cwd, enqueued_at)"
        " VALUES (?,?,?,?)",
        (task_id, conversation_id, cwd, sent_at or utcnow_iso()),
    )
    return position(conn, task_id) or 0


def cwd(conn: sqlite3.Connection, task_id: str) -> str | None:
    row = conn.execute(
        "SELECT cwd FROM conversation_queue WHERE task_id = ?", (task_id,)
    ).fetchone()
    return row["cwd"] if row else None


def task_ids(conn: sqlite3.Connection, conversation_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT task_id FROM conversation_queue WHERE conversation_id = ?"
        " ORDER BY enqueued_at, rowid",
        (conversation_id,),
    ).fetchall()
    return [r["task_id"] for r in rows]


def position(conn: sqlite3.Connection, task_id: str) -> int | None:
    row = conn.execute(
        "SELECT conversation_id FROM conversation_queue WHERE task_id = ?", (task_id,)
    ).fetchone()
    if row is None:
        return None
    return task_ids(conn, row["conversation_id"]).index(task_id) + 1


def remove(conn: sqlite3.Connection, task_id: str) -> bool:
    """Take a task off the queue; False if it was not queued (or another process won)."""
    cursor = conn.execute("DELETE FROM conversation_queue WHERE task_id = ?", (task_id,))
    return cursor.rowcount == 1


def is_queued(conn: sqlite3.Connection, task_id: str) -> bool:
    return (
        conn.execute("SELECT 1 FROM conversation_queue WHERE task_id = ?", (task_id,)).fetchone()
        is not None
    )
