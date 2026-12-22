"""What a person should hear about, read from the event log (spec MOB-003).

A notice is made from an event when a task finishes (completed, failed, cancelled)
or stops for the person (an approval, a question, a paused workflow). Nothing extra
is stored: the event log is the source, so any client (the web UI, the phone link) can
catch up from the last event id it saw.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

NOTICE_KINDS = (
    "task.state_changed",
    "approval.requested",
    "task.awaiting_input",
    "workflow.paused",
)
FINISHED = {"completed", "failed", "cancelled"}
MAX_NOTICES = 200


def latest_event_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT MAX(id) AS top FROM events").fetchone()
    return int(row["top"] or 0)


def notices_after(
    conn: sqlite3.Connection, after: int, limit: int = MAX_NOTICES
) -> tuple[list[dict[str, Any]], int]:
    """Notices from events after ``after``, and the event id to continue from."""
    top = latest_event_id(conn)
    kinds = ",".join("?" for _ in NOTICE_KINDS)
    rows = conn.execute(
        "SELECT e.id, e.kind, e.payload_json, e.task_id, e.created_at,"
        " t.title, t.conversation_id, t.project_id"
        f" FROM events e JOIN tasks t ON t.id = e.task_id"
        f" WHERE e.id > ? AND e.id <= ? AND e.kind IN ({kinds}) ORDER BY e.id LIMIT ?",
        (after, top, *NOTICE_KINDS, limit),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        notice = _notice(row["kind"], json.loads(row["payload_json"]))
        if notice is None:
            continue
        kind, lead, detail = notice
        text = f"{lead}: {detail}" if detail else lead
        out.append(
            {
                "id": row["id"],
                "kind": kind,
                "text": text[:300],
                "detail": detail[:300],
                "task_id": row["task_id"],
                "title": row["title"],
                "conversation_id": row["conversation_id"],
                "project_id": row["project_id"],
                "at": row["created_at"],
            }
        )
    last = rows[-1]["id"] if len(rows) == limit else top
    return out, max(last, after)


def _notice(kind: str, p: dict[str, Any]) -> tuple[str, str, str] | None:
    """The kind of notice, what happened, and the details if there are any."""
    if kind == "task.state_changed":
        to = p.get("to")
        if to not in FINISHED:
            return None  # waiting states come with their own, clearer event
        if to == "completed":
            return "completed", "finished", ""
        reason = str((p.get("error") or {}).get("message") or p.get("reason") or "")
        return str(to), str(to), reason
    if kind == "approval.requested":
        what = p.get("description") or p.get("target") or p.get("category") or "an action"
        return "approval", "needs your approval", str(what)
    if kind == "task.awaiting_input":
        questions = p.get("questions") or []
        return "question", "waiting for your answer", str(questions[0]) if questions else ""
    if kind == "workflow.paused":
        return "paused", f"paused at {p.get('step')}", str(p.get("detail") or "")
    return None
