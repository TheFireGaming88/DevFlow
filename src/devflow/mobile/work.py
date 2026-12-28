"""One task at work, as the phone shows it: what it is, and its steps while they happen."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from devflow.app_context import AppContext
from devflow.domain.lifecycle import is_terminal
from devflow.mobile import actions
from devflow.orchestrator import intake
from devflow.orchestrator.areas import BY_ID as AREAS
from devflow.storage.repositories import tasks as tasks_repo

FIRST_STEPS = 60  # what a phone gets when it opens the details
MAX_TEXT = 700
MAX_DETAIL = 160
MAX_IMAGES = 12
TOOL_DETAILS = ("description", "command", "file_path", "path", "pattern", "url", "query", "skill")
# What else is worth a line, and the few values its line needs. The phone has the words.
NOTES: dict[str, tuple[str, ...]] = {
    "workspace.copying": ("phase",),
    "runtime.process": (),
    "runtime.waiting": ("servers",),
    "runtime.started": ("model",),
    "runtime.message_read": (),
    "runtime.api_retry": ("attempt",),
    "runtime.permission_denied": ("tool_name",),
    "runtime.error": ("message", "error"),
    "model.advice": ("model", "effort", "used"),
    "skills.used": ("names",),
    "skill.installed": ("name",),
    "programs.checked": ("answer", "without"),
    "plan.created": (),
    "workflow.step": ("step", "status"),
    "research.started": ("question",),
    "media.made": ("file",),
    "library.saved": ("title",),
    "run.finishes_points": ("points",),
    "approval.requested": ("target",),
    "approval.decided": ("decision",),
    "limit.waiting": ("until",),
    "limit.over": (),
    "task.stopping": (),
    "task.resume": (),
    "task.interrupted": (),
}
KINDS = ("runtime.text", "runtime.tool_use", "runtime.tool_result", *NOTES)


def _short(value: Any, most: int) -> str:
    line = str(value).strip()
    return line if len(line) <= most else line[: most - 3].rstrip() + "..."


def _step(kind: str, said: dict[str, Any]) -> dict[str, Any] | None:
    if kind == "runtime.text":
        text = _short(said.get("text") or "", MAX_TEXT)
        return {"k": "say", "text": text} if text else None
    if kind == "runtime.tool_result":
        shots = len(said.get("images") or [])
        return {"k": "shots", "n": shots} if shots else None
    if kind == "runtime.tool_use":
        name, given = str(said.get("name") or ""), said.get("input") or {}
        if name == "StructuredOutput":
            return None
        detail = next((given[key] for key in TOOL_DETAILS if given.get(key)), "")
        step = {"k": "tool", "name": name, "detail": _short(detail, MAX_DETAIL)}
        if name in ("Agent", "Task"):
            step |= {"k": "helper", "name": str(given.get("subagent_type") or "")}
        return step | ({"by": "helper"} if said.get("subagent") else {})
    kept = {}
    for key in NOTES[kind]:
        value = said.get(key)
        if isinstance(value, list):
            value = [_short(v, MAX_DETAIL) for v in value[:8]]
        elif isinstance(value, str):
            value = _short(value, MAX_DETAIL)
        if value not in (None, "", []):
            kept[key] = value
    return {"k": kind, **kept}


def steps(conn: sqlite3.Connection, task_id: str, after: int = 0) -> list[dict[str, Any]]:
    """What happened after the event ``after``, oldest first: at most the last FIRST_STEPS."""
    rows = conn.execute(
        "SELECT id, kind, payload_json, created_at FROM events WHERE task_id = ? AND id > ?"
        f" AND kind IN ({','.join('?' * len(KINDS))}) ORDER BY id DESC LIMIT ?",
        (task_id, after, *KINDS, FIRST_STEPS * 3),
    ).fetchall()
    found = []
    for row in rows:
        if step := _step(row["kind"], json.loads(row["payload_json"])):
            found.append({"id": row["id"], "at": row["created_at"], **step})
        if len(found) == FIRST_STEPS:
            break
    return found[::-1]


def head(ctx: AppContext, conn: sqlite3.Connection, task_id: str) -> dict[str, Any]:
    """The task itself: state, since when, with what, what was asked and what it made."""
    task = tasks_repo.get(conn, task_id)

    def last(kind: str) -> dict[str, Any]:
        row = conn.execute(
            "SELECT payload_json FROM events WHERE task_id = ? AND kind = ? ORDER BY id DESC"
            " LIMIT 1",
            (task_id, kind),
        ).fetchone()
        return json.loads(row["payload_json"]) if row else {}

    def count(kind: str) -> int:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE task_id = ? AND kind = ?", (task_id, kind)
        ).fetchone()
        return int(row["n"])

    asked = last(intake.EVENT)
    session = conn.execute(
        "SELECT model, effort FROM execution_sessions WHERE task_id = ?"
        " ORDER BY rowid DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    ended = (task.completed_at or task.updated_at) if is_terminal(task.state) else None
    areas = [AREAS[a] for a in asked.get("areas") or [] if a in AREAS]
    return {
        "id": task.id,
        "conversation_id": task.conversation_id,
        "title": task.title,
        "state": task.state.value,
        "done": is_terminal(task.state),
        "since": task.created_at,
        "until": ended,
        # Until Claude starts (the files are copied first) what was asked for is what counts.
        "model": session["model"] if session else task.requested_model,
        "effort": session["effort"] if session else task.requested_effort,
        "actions": count("runtime.tool_use"),
        "areas": [{"en": a.title, "it": a.title_it} for a in areas],
        "asked": [_short(point, MAX_DETAIL) for point in (asked.get("asked") or [])[:20]],
        "images": actions.image_ids(ctx, task_id)[-MAX_IMAGES:],
    }


def opened(ctx: AppContext, task_id: str, after: int = 0) -> dict[str, Any]:
    with ctx.db.read() as conn:
        # Read first: a step written meanwhile is after it and comes with the next question. The
        # phone leaves out what it has already.
        last = conn.execute(
            "SELECT COALESCE(MAX(id), 0) AS id FROM events WHERE task_id = ?", (task_id,)
        ).fetchone()
        found = steps(conn, task_id, after)
        return {"task": head(ctx, conn, task_id), "steps": found, "last": int(last["id"])}
