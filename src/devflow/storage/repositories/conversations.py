from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.core.redaction import redact_text
from devflow.domain.enums import MessageRole
from devflow.domain.models import Conversation, Message
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads
from devflow.storage.fts import match_query


def _conv(row: sqlite3.Row) -> Conversation:
    return Conversation(**dict(row))


def _msg(row: sqlite3.Row) -> Message:
    data = dict(row)
    metadata = loads(data.pop("metadata_json")) or {}
    return Message(**data, metadata=metadata)


def create(conn: sqlite3.Connection, *, title: str, project_id: str | None) -> Conversation:
    now = utcnow_iso()
    conv = Conversation(
        id=new_id("conv"), project_id=project_id, title=title, created_at=now, updated_at=now
    )
    conn.execute(
        "INSERT INTO conversations(id, project_id, title, created_at, updated_at)"
        " VALUES (?,?,?,?,?)",
        (conv.id, conv.project_id, conv.title, conv.created_at, conv.updated_at),
    )
    return conv


def get(conn: sqlite3.Connection, conversation_id: str) -> Conversation:
    row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"conversation {conversation_id} not found")
    return _conv(row)


def list_all(
    conn: sqlite3.Connection, *, project_id: str | None = None, limit: int = 100
) -> list[Conversation]:
    if project_id:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE project_id = ? ORDER BY updated_at DESC LIMIT ?",
            (project_id, limit),
        )
    else:
        rows = conn.execute(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?", (limit,)
        )
    return [_conv(r) for r in rows]


def rename(conn: sqlite3.Connection, conversation_id: str, title: str) -> None:
    conn.execute(
        "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
        (title, utcnow_iso(), conversation_id),
    )


def set_permission_mode(conn: sqlite3.Connection, conversation_id: str, mode: str | None) -> None:
    conn.execute(
        "UPDATE conversations SET permission_mode = ? WHERE id = ?", (mode, conversation_id)
    )


def set_limit_windows(conn: sqlite3.Connection, conversation_id: str, windows: int) -> None:
    conn.execute(
        "UPDATE conversations SET limit_windows = ? WHERE id = ?", (windows, conversation_id)
    )


def update_metadata(conn: sqlite3.Connection, message_id: str, changes: dict[str, Any]) -> None:
    row = conn.execute("SELECT metadata_json FROM messages WHERE id = ?", (message_id,)).fetchone()
    if row is not None:
        merged = {**(loads(row["metadata_json"]) or {}), **changes}
        conn.execute(
            "UPDATE messages SET metadata_json = ? WHERE id = ?", (dumps(merged), message_id)
        )


def move_to_task(
    conn: sqlite3.Connection, message_id: str, task_id: str, changes: dict[str, Any]
) -> None:
    """The message, with its attachments, belongs to another task from now on."""
    conn.execute("UPDATE messages SET task_id = ? WHERE id = ?", (task_id, message_id))
    conn.execute("UPDATE attachments SET task_id = ? WHERE message_id = ?", (task_id, message_id))
    update_metadata(conn, message_id, changes)


def add_message(
    conn: sqlite3.Connection,
    *,
    conversation_id: str,
    role: MessageRole,
    content: str,
    task_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Message:
    get(conn, conversation_id)
    message = Message(
        id=new_id("msg"),
        conversation_id=conversation_id,
        role=role,
        content=redact_text(content),
        task_id=task_id,
        metadata=metadata or {},
        created_at=utcnow_iso(),
    )
    conn.execute(
        "INSERT INTO messages(id, conversation_id, role, content, task_id, metadata_json,"
        " created_at) VALUES (?,?,?,?,?,?,?)",
        (
            message.id,
            message.conversation_id,
            message.role.value,
            message.content,
            message.task_id,
            dumps(message.metadata),
            message.created_at,
        ),
    )
    conn.execute(
        "INSERT INTO messages_fts(message_id, content) VALUES (?, ?)",
        (message.id, message.content),
    )
    conn.execute(
        "UPDATE conversations SET updated_at = ? WHERE id = ?",
        (message.created_at, conversation_id),
    )
    return message


def by_request(messages: list[Message]) -> list[Message]:
    """The same messages with each task's together, in the order of the requests: requests
    sent while another one runs are answered later, below newer requests."""
    first: dict[str, int] = {}
    for n, message in enumerate(messages):
        if message.task_id:
            first.setdefault(message.task_id, n)
    place = {m.id: (first.get(m.task_id or "", n), n) for n, m in enumerate(messages)}
    return sorted(messages, key=lambda m: place[m.id])


def list_messages(
    conn: sqlite3.Connection,
    conversation_id: str,
    *,
    limit: int | None = None,
    before_id: str | None = None,
    task_id: str | None = None,
) -> list[Message]:
    """Messages in chronological order; ``limit`` keeps the most recent ones.

    ``task_id`` keeps only the messages of that task: its thread (CHAT-009).
    """
    params: list[Any] = [conversation_id]
    where = "conversation_id = ?"
    if task_id:
        where += " AND task_id = ?"
        params.append(task_id)
    if before_id:
        where += " AND rowid < (SELECT rowid FROM messages WHERE id = ?)"
        params.append(before_id)
    sql = f"SELECT * FROM messages WHERE {where} ORDER BY rowid DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    rows = list(conn.execute(sql, params))
    return [_msg(r) for r in reversed(rows)]


def messages_for_task(conn: sqlite3.Connection, task_id: str) -> list[Message]:
    rows = conn.execute("SELECT * FROM messages WHERE task_id = ? ORDER BY rowid", (task_id,))
    return [_msg(r) for r in rows]


def search_messages(
    conn: sqlite3.Connection,
    text: str,
    *,
    conversation_id: str | None = None,
    project_id: str | None = None,
    limit: int = 20,
) -> list[Message]:
    query = match_query(text)
    if query is None:
        return []
    sql = (
        "SELECT m.* FROM messages_fts f JOIN messages m ON m.id = f.message_id"
        " JOIN conversations c ON c.id = m.conversation_id WHERE messages_fts MATCH ?"
    )
    params: list[Any] = [query]
    if conversation_id:
        sql += " AND m.conversation_id = ?"
        params.append(conversation_id)
    if project_id:
        sql += " AND c.project_id = ?"
        params.append(project_id)
    sql += " ORDER BY bm25(messages_fts) LIMIT ?"
    params.append(limit)
    return [_msg(r) for r in conn.execute(sql, params)]
