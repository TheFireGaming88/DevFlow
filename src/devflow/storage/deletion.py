"""What the user deletes on purpose: a conversation, or a project's entry in DevFlow.

Only DevFlow's own records and the copies of attached files go. Files in the project's
folder, files that work without a project made, and lessons already learned stay.
"""

from __future__ import annotations

import shutil
import sqlite3

from devflow.domain.lifecycle import TERMINAL_TASK_STATES
from devflow.errors import ValidationError
from devflow.storage.db import Database
from devflow.storage.repositories import attachments as attachments_repo
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import projects as projects_repo


def _refuse_if_working(conn: sqlite3.Connection, column: str, value: str) -> None:
    done = sorted(s.value for s in TERMINAL_TASK_STATES)
    row = conn.execute(
        f"SELECT 1 FROM tasks WHERE {column} = ? AND state NOT IN"
        f" ({','.join('?' for _ in done)}) LIMIT 1",
        (value, *done),
    ).fetchone()
    if row is not None:
        raise ValidationError("a task here is not finished: stop it first")


def delete_conversation(db: Database, conversation_id: str) -> None:
    """Remove the conversation with its messages, tasks and attached files."""
    with db.transaction() as conn:
        conversations_repo.get(conn, conversation_id)
        _refuse_if_working(conn, "conversation_id", conversation_id)
        root = attachments_repo.root(db.path)
        folders = [
            (root / row["stored_path"]).parent
            for row in conn.execute(
                "SELECT stored_path FROM attachments WHERE conversation_id = ?", (conversation_id,)
            )
        ]
        tasks = "SELECT id FROM tasks WHERE conversation_id = ?"
        folders += [
            db.path.parent / "images" / row["id"] for row in conn.execute(tasks, (conversation_id,))
        ]
        for table, key, ids in (
            ("messages_fts", "message_id", "SELECT id FROM messages WHERE conversation_id = ?"),
            ("task_outcomes_fts", "task_id", tasks),
            (
                "research_fts",
                "bundle_id",
                f"SELECT id FROM research_bundles WHERE task_id IN ({tasks})",
            ),
        ):
            conn.execute(f"DELETE FROM {table} WHERE {key} IN ({ids})", (conversation_id,))
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        conn.execute("DELETE FROM tasks WHERE conversation_id = ?", (conversation_id,))
    for folder in folders:  # after the commit: a failed commit keeps the files
        shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(root / conversation_id, ignore_errors=True)


def remove_project(db: Database, project_id: str) -> None:
    """Forget the project: its connections, checks, skills and lessons. Its conversations
    stay, without a project."""
    with db.transaction() as conn:
        projects_repo.get(conn, project_id)
        _refuse_if_working(conn, "project_id", project_id)
        conn.execute(
            "DELETE FROM experience_fts WHERE record_id IN"
            " (SELECT id FROM experience_records WHERE project_id = ?)",
            (project_id,),
        )
        conn.execute("DELETE FROM research_fts WHERE project_id = ?", (project_id,))
        rows = conn.execute("SELECT id FROM skills WHERE project_id = ?", (project_id,))
        skills = [db.path.parent / "skills" / row["id"] for row in rows]
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    for folder in skills:
        shutil.rmtree(folder, ignore_errors=True)
