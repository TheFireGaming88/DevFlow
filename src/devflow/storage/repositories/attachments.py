"""Chat attachments (CHAT-010): rows here, bytes under the DevFlow home."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from devflow.core.clock import utcnow_iso
from devflow.domain.models import Attachment
from devflow.errors import NotFoundError, ValidationError

FOLDER = "attachments"


def root(db_path: Path) -> Path:
    """The attachments folder: next to the database, inside the DevFlow home."""
    return db_path.parent / FOLDER


def _row(row: sqlite3.Row) -> Attachment:
    return Attachment(**dict(row))


def create(conn: sqlite3.Connection, attachment: Attachment) -> Attachment:
    conn.execute(
        "INSERT INTO attachments(id, conversation_id, message_id, task_id, filename,"
        " media_type, size_bytes, sha256, stored_path, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            attachment.id,
            attachment.conversation_id,
            attachment.message_id,
            attachment.task_id,
            attachment.filename,
            attachment.media_type,
            attachment.size_bytes,
            attachment.sha256,
            attachment.stored_path,
            attachment.created_at or utcnow_iso(),
        ),
    )
    return attachment


def get(conn: sqlite3.Connection, attachment_id: str) -> Attachment:
    row = conn.execute("SELECT * FROM attachments WHERE id = ?", (attachment_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"attachment {attachment_id} not found")
    return _row(row)


def bind(
    conn: sqlite3.Connection,
    attachment_ids: list[str],
    *,
    conversation_id: str,
    message_id: str,
    task_id: str,
) -> list[Attachment]:
    """Attach uploaded files to the message they were sent with; each only once."""
    bound: list[Attachment] = []
    for attachment_id in dict.fromkeys(attachment_ids):
        current = get(conn, attachment_id)
        if current.conversation_id != conversation_id:
            raise ValidationError(f"attachment {attachment_id} belongs to another conversation")
        if current.message_id is not None:
            raise ValidationError(f"attachment {attachment_id} was already sent with a message")
        conn.execute(
            "UPDATE attachments SET message_id = ?, task_id = ? WHERE id = ?",
            (message_id, task_id, attachment_id),
        )
        bound.append(current.model_copy(update={"message_id": message_id, "task_id": task_id}))
    return bound


def for_task(conn: sqlite3.Connection, task_id: str) -> list[Attachment]:
    rows = conn.execute(
        "SELECT * FROM attachments WHERE task_id = ? ORDER BY created_at, id", (task_id,)
    )
    return [_row(r) for r in rows]


def for_message(conn: sqlite3.Connection, message_id: str) -> list[Attachment]:
    rows = conn.execute(
        "SELECT * FROM attachments WHERE message_id = ? ORDER BY created_at, id", (message_id,)
    )
    return [_row(r) for r in rows]


def for_conversation(conn: sqlite3.Connection, conversation_id: str) -> list[Attachment]:
    rows = conn.execute(
        "SELECT * FROM attachments WHERE conversation_id = ? ORDER BY created_at, id",
        (conversation_id,),
    )
    return [_row(r) for r in rows]
