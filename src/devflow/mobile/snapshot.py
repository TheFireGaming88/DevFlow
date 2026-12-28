"""What the phone sees of DevFlow, read from the database (docs/mobile-protocol.md)."""

from __future__ import annotations

import json
import socket
import sqlite3
from collections.abc import Collection
from typing import Any

from devflow import __version__
from devflow.app_context import AppContext
from devflow.capabilities.keeper import OFF
from devflow.chat.service import BUSY_STATES
from devflow.core.clock import utcnow_iso
from devflow.domain.enums import ApprovalState, MessageRole, TaskState
from devflow.domain.lifecycle import is_terminal
from devflow.domain.models import Approval, Conversation, Message
from devflow.mobile import actions
from devflow.mobile.devices import Device
from devflow.runtimes import model_catalog
from devflow.runtimes.usage import last_reading
from devflow.storage.repositories import approvals as approvals_repo
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import tasks as tasks_repo

ASKS = ("advice", "program")
MAX_DESCRIPTION = 4_000
MAX_MESSAGE = 8_000
MAX_LINE = 160
MAX_CONVERSATIONS = 30
MAX_MESSAGES = 20
# The words that say most about a tool call, as in the activity line of the page.
TOOL_DETAILS = ("command", "file_path", "pattern", "url", "query", "skill", "description")


def host() -> str:
    return socket.gethostname()


def running_tasks(conn: sqlite3.Connection, here: Collection[str]) -> list[str]:
    """The tasks at work: ``here`` in this process, or anywhere with a live lease."""
    leased = [row["id"] for row in tasks_repo.slot_rows(conn, utcnow_iso())]
    return list(dict.fromkeys([*leased, *here]))


def snapshot(
    ctx: AppContext, device: Device, here: Collection[str], programs: dict[str, str]
) -> dict[str, Any]:
    with ctx.db.read() as conn:
        projects = {p.id: p.name for p in projects_repo.list_all(conn)}
        pending = approvals_repo.list_approvals(conn, state=ApprovalState.PENDING)
        usage = last_reading(conn) or {"windows": {}}
        return {
            "host": host(),
            "version": __version__,
            "permissions": device.permissions,
            "running": _running(conn, here),
            "approvals": [_approval(conn, a) for a in pending],
            "questions": _questions(conn),
            "conversations": _conversations(conn, projects),
            "projects": [{"id": key, "name": name} for key, name in projects.items()],
            "models": list(model_catalog.ALIASES),
            "efforts": list(model_catalog.EFFORT_LEVELS),
            "chosen": {
                "model": ctx.settings.claude_cli.default_model or ctx.settings.advice.model,
                "effort": ctx.settings.claude_cli.default_effort or ctx.settings.advice.effort,
                "windows": ctx.settings.claude_cli.limit_windows,
            },
            "programs": {name: state for name, state in programs.items() if state != OFF},
            "limit": {
                name: window["utilization"]
                for name, window in usage["windows"].items()
                if window["utilization"] is not None
            },
        }


def _running(conn: sqlite3.Connection, here: Collection[str]) -> list[dict[str, Any]]:
    tasks = [tasks_repo.get(conn, task_id) for task_id in running_tasks(conn, here)]
    return [
        {
            "task_id": task.id,
            "conversation_id": task.conversation_id,
            "title": task.title,
            "state": task.state.value,
            "since": task.created_at,
            "activity": _activity(conn, task.id),
        }
        for task in tasks
        if not is_terminal(task.state)
    ]


def _activity(conn: sqlite3.Connection, task_id: str) -> str:
    row = conn.execute(
        "SELECT payload_json FROM events WHERE task_id = ?"
        " AND kind IN ('runtime.tool_use', 'runtime.text') ORDER BY id DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    said = json.loads(row["payload_json"]) if row else {}
    given = said.get("input")
    details = [given[key] for key in TOOL_DETAILS if given.get(key)] if given else []
    parts = [said.get("name") or said.get("text"), *details[:1]]
    line = " ".join(": ".join(str(p) for p in parts if p).split())
    return line if len(line) <= MAX_LINE else line[: MAX_LINE - 3] + "..."


def is_cut(approval: Approval) -> bool:
    """The phone cannot show all of it, so it must not allow it."""
    return len(approval.description) > MAX_DESCRIPTION


def _approval(conn: sqlite3.Connection, approval: Approval) -> dict[str, Any]:
    task = tasks_repo.get(conn, approval.task_id) if approval.task_id else None
    return {
        "id": approval.id,
        "task_id": approval.task_id,
        "conversation_id": task.conversation_id if task else None,
        "title": task.title if task else approval.target,
        "category": approval.category.value,
        "target": approval.target,
        "description": approval.description[:MAX_DESCRIPTION],
        "consequences": approval.consequences,
        "remember": approval.resolution_hint.get("remember_label"),
        "at": approval.requested_at,
        # Questions that are no permission have buttons of their own.
        **{key: approval.resolution_hint[key] for key in ASKS if key in approval.resolution_hint},
        **({"cut": True} if is_cut(approval) else {}),
    }


def approval_notice(conn: sqlite3.Connection, approval: Approval) -> dict[str, Any]:
    """What the notification says. Its buttons decide, so it holds all there is to know."""
    card = _approval(conn, approval)
    return {
        "kind": "approval",
        "title": card["title"],
        "text": f"{card['target']}\n{card['description']}",
        "task_id": card["task_id"],
        "conversation_id": card["conversation_id"],
        "approval_id": card["id"],
        **({"cut": True} if is_cut(approval) else {}),
    }


def _questions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT t.id, t.title, t.conversation_id, e.payload_json FROM tasks t"
        " JOIN events e ON e.id = (SELECT MAX(id) FROM events WHERE task_id = t.id"
        "  AND kind IN ('task.awaiting_input', 'task.input_received'))"
        " WHERE t.state = ? AND e.kind = 'task.awaiting_input' ORDER BY e.id",
        (TaskState.PLANNING.value,),
    )
    return [
        {
            "task_id": row["id"],
            "conversation_id": row["conversation_id"],
            "title": row["title"],
            "text": "\n".join(json.loads(row["payload_json"]).get("questions") or []),
        }
        for row in rows
    ]


def _conversations(conn: sqlite3.Connection, projects: dict[str, str]) -> list[dict[str, Any]]:
    states = ",".join("?" for _ in BUSY_STATES)
    rows = conn.execute(
        f"SELECT DISTINCT conversation_id FROM tasks WHERE state IN ({states})"
        " AND id NOT IN (SELECT task_id FROM conversation_queue)",
        [state.value for state in BUSY_STATES],
    )
    busy = {row["conversation_id"] for row in rows}
    return [
        _conversation(c, projects, c.id in busy)
        for c in conversations_repo.list_all(conn, limit=MAX_CONVERSATIONS)
    ]


def _conversation(c: Conversation, projects: dict[str, str], busy: bool) -> dict[str, Any]:
    return {
        "id": c.id,
        "title": c.title,
        "project_id": c.project_id,
        "project": projects.get(c.project_id or ""),
        "at": c.updated_at,
        "busy": busy,
    }


def opened(ctx: AppContext, conversation_id: str) -> dict[str, Any]:
    """The answer to ``open``."""
    conversation = ctx.chat.get_conversation(conversation_id)
    busy = ctx.chat.active_task(conversation_id) is not None
    queued = len(ctx.chat.queued_tasks(conversation_id))
    with ctx.db.read() as conn:
        projects = {p.id: p.name for p in projects_repo.list_all(conn)}
    return {
        "conversation": _conversation(conversation, projects, busy),
        "messages": messages(ctx, conversation_id),
        "queued": queued,
    }


def messages(
    ctx: AppContext, conversation_id: str, *, after: str | None = None
) -> list[dict[str, Any]]:
    """The last messages, oldest first; with ``after`` only those that came after that one."""
    with ctx.db.read() as conn:
        latest = conversations_repo.list_messages(conn, conversation_id, limit=MAX_MESSAGES)
        states = {
            m.task_id: tasks_repo.get(conn, m.task_id).state.value for m in latest if m.task_id
        }
    # A task can answer in several messages; its images belong to the last one.
    last = {m.task_id: m.id for m in latest if m.role == MessageRole.ASSISTANT}
    ids = [m.id for m in latest]
    new = latest[ids.index(after) + 1 :] if after in ids else latest
    out = []
    for m in new:
        images = (
            actions.image_ids(ctx, m.task_id) if m.task_id and last.get(m.task_id) == m.id else []
        )
        out.append(_message(m, states.get(m.task_id or ""), images))
    return out


def _message(m: Message, state: str | None, images: list[str]) -> dict[str, Any]:
    return {
        "id": m.id,
        "role": m.role.value,
        "text": m.content[:MAX_MESSAGE],
        "at": m.created_at,
        "task_id": m.task_id,
        "state": state,
        "images": images,
        **({"cut": True} if len(m.content) > MAX_MESSAGE else {}),
    }
