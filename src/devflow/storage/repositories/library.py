"""How often the library's items were used, and what the user thought of the answers.

The rows stay when a conversation is deleted: they say what is good, not who said it."""

from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso


def note_use(conn: sqlite3.Connection, item_id: str, task_id: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO library_uses(item_id, task_id, used_at) VALUES (?, ?, ?)",
        (item_id, task_id, utcnow_iso()),
    )


def counts(conn: sqlite3.Connection) -> dict[str, tuple[int, int]]:
    """Per item: how many tasks used it, and the sum of those tasks' ratings."""
    rows = conn.execute(
        "SELECT u.item_id, COUNT(*) AS uses, COALESCE(SUM(r.rating), 0) AS rating"
        " FROM library_uses u LEFT JOIN task_ratings r ON r.task_id = u.task_id GROUP BY u.item_id"
    )
    return {r["item_id"]: (r["uses"], r["rating"]) for r in rows}


def rate_task(conn: sqlite3.Connection, task_id: str, rating: int, note: str = "") -> None:
    """1 good, -1 not good, 0 takes the opinion back."""
    conn.execute("DELETE FROM task_ratings WHERE task_id = ?", (task_id,))
    if rating:
        conn.execute(
            "INSERT INTO task_ratings(task_id, rating, note, rated_at) VALUES (?, ?, ?, ?)",
            (task_id, rating, note, utcnow_iso()),
        )


def ratings(conn: sqlite3.Connection, conversation_id: str) -> dict[str, int]:
    rows = conn.execute(
        "SELECT r.task_id, r.rating FROM task_ratings r JOIN tasks t ON t.id = r.task_id"
        " WHERE t.conversation_id = ?",
        (conversation_id,),
    )
    return {r["task_id"]: r["rating"] for r in rows}
