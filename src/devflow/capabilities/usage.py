"""Which MCP servers each task had and used, and how those tasks ended (spec SKL-009).

Everything comes from what the runs already record:

- the servers Claude Code reported at start (``runtime.started``: name and status);
- the tools each session called (``session.tools``, written when the session ends,
  so it survives retention; older sessions are read from their ``runtime.tool_use``
  events while those are kept);
- the task's state, its validation status and the brief's domain.

A tool counts for a server when its name starts with ``mcp__<server>__``, the form
the Claude Code permissions and MCP documentation give for MCP tools. The server
name is tried as reported and with characters other than letters, digits, ``_``
and ``-`` replaced by ``_``. An ``mcp__`` tool that matches no reported server is
listed under ``unattributed``. Nothing here says a server caused an outcome: the
counts show where it was present and used.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from devflow.domain.enums import TaskState
from devflow.storage.db import Database
from devflow.storage.repositories import outcomes as outcomes_repo

STARTED_EVENT = "runtime.started"
TOOLS_EVENT = "session.tools"
TOOL_USE_EVENT = "runtime.tool_use"
MCP_PREFIX = "mcp__"
MAX_TASKS = 1000
_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")


@dataclass
class ServerUse:
    name: str
    tasks_connected: int = 0  # tasks in which Claude Code reported it connected
    tasks_not_connected: int = 0  # reported with another status (failed, pending, ...)
    tasks_used: int = 0  # tasks that called at least one of its tools
    completed: int = 0  # of the tasks that used it
    failed: int = 0
    validation: dict[str, int] = field(default_factory=dict)  # passed / partial / failed
    domains: dict[str, int] = field(default_factory=dict)
    tools: dict[str, int] = field(default_factory=dict)  # tool -> calls
    task_ids: list[str] = field(default_factory=list)  # tasks that used it, newest first

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def line(self) -> str:
        text = f"{self.name}: connected in {self.tasks_connected} task(s)"
        if self.tasks_not_connected:
            text += f", not connected in {self.tasks_not_connected}"
        text += f", tools called in {self.tasks_used}"
        if self.tasks_used:
            text += f" ({self.completed} completed, {self.failed} failed"
            if self.validation:
                text += "; validation " + ", ".join(
                    f"{k} {v}" for k, v in sorted(self.validation.items())
                )
            text += ")"
        if self.domains:
            text += "; domains: " + ", ".join(
                f"{k} {v}" for k, v in sorted(self.domains.items(), key=lambda kv: -kv[1])
            )
        return text


@dataclass
class CapabilityMap:
    tasks: int  # tasks with at least one runtime session read
    servers: list[ServerUse]
    unattributed: dict[str, int] = field(default_factory=dict)  # mcp__ tools of no server

    def as_dict(self) -> dict[str, Any]:
        return {
            "tasks": self.tasks,
            "servers": [s.as_dict() for s in self.servers],
            "unattributed": self.unattributed,
        }


def capability_map(
    db: Database, *, project_id: str | None = None, limit: int = MAX_TASKS
) -> CapabilityMap:
    """The MCP servers of the newest ``limit`` tasks that ran (optionally one project's)."""
    sql = (
        "SELECT DISTINCT e.task_id, t.state, t.created_at FROM events e"
        " JOIN tasks t ON t.id = e.task_id WHERE e.kind = ?"
    )
    params: list[Any] = [STARTED_EVENT]
    if project_id is not None:
        sql += " AND t.project_id = ?"
        params.append(project_id)
    sql += " ORDER BY t.created_at DESC LIMIT ?"
    params.append(max(1, min(limit, MAX_TASKS)))
    servers: dict[str, ServerUse] = {}
    unattributed: Counter[str] = Counter()
    with db.read() as conn:
        tasks = conn.execute(sql, params).fetchall()
        for task in tasks:
            _read_task(conn, task["task_id"], task["state"], servers, unattributed)
    ordered = sorted(servers.values(), key=lambda s: (-s.tasks_used, -s.tasks_connected, s.name))
    return CapabilityMap(len(tasks), ordered, dict(unattributed))


def _read_task(
    conn: Any,
    task_id: str,
    state: str,
    servers: dict[str, ServerUse],
    unattributed: Counter[str],
) -> None:
    reported: dict[str, str] = {}  # server -> best status seen in the task's sessions
    for row in conn.execute(
        "SELECT payload_json FROM events WHERE task_id = ? AND kind = ? ORDER BY id",
        (task_id, STARTED_EVENT),
    ):
        for server in json.loads(row["payload_json"]).get("mcp_servers") or []:
            name = server.get("name")
            if isinstance(name, str) and name:
                status = str(server.get("status") or "unknown")
                if reported.get(name) != "connected":
                    reported[name] = status
    tools = _tools(conn, task_id)
    used: dict[str, Counter[str]] = {}
    for tool, calls in tools.items():
        if not tool.startswith(MCP_PREFIX):
            continue
        owner = _owner(tool, reported)
        if owner is None:
            unattributed[tool] += calls
        else:
            used.setdefault(owner, Counter())[tool] += calls
    if not reported and not used:
        return
    outcome = outcomes_repo.get(conn, task_id)
    domain = _domain(conn, task_id)
    for name, status in reported.items():
        entry = servers.setdefault(name, ServerUse(name))
        if status == "connected":
            entry.tasks_connected += 1
        else:
            entry.tasks_not_connected += 1
    for name, counted in used.items():
        entry = servers.setdefault(name, ServerUse(name))
        entry.tasks_used += 1
        entry.task_ids.append(task_id)
        entry.completed += state == TaskState.COMPLETED.value
        entry.failed += state == TaskState.FAILED.value
        if outcome is not None:
            key = outcome.validation.status.value
            entry.validation[key] = entry.validation.get(key, 0) + 1
        if domain:
            entry.domains[domain] = entry.domains.get(domain, 0) + 1
        for tool, n in counted.items():
            entry.tools[tool] = entry.tools.get(tool, 0) + n


def _tools(conn: Any, task_id: str) -> Counter[str]:
    """Tool calls per name: the sessions' summaries, else the raw events still kept."""
    counts: Counter[str] = Counter()
    summarized: set[str] = set()
    for row in conn.execute(
        "SELECT session_id, payload_json FROM events WHERE task_id = ? AND kind = ?",
        (task_id, TOOLS_EVENT),
    ):
        summarized.add(row["session_id"])
        for name, n in (json.loads(row["payload_json"]).get("tools") or {}).items():
            counts[str(name)] += int(n)
    for row in conn.execute(
        "SELECT session_id, json_extract(payload_json, '$.name') AS name FROM events"
        " WHERE task_id = ? AND kind = ?",
        (task_id, TOOL_USE_EVENT),
    ):
        if row["session_id"] not in summarized and row["name"]:
            counts[str(row["name"])] += 1
    return counts


def _owner(tool: str, reported: dict[str, str]) -> str | None:
    """The reported server whose ``mcp__<server>__`` prefix the tool has (longest wins)."""
    best: str | None = None
    for name in reported:
        for form in {name, _UNSAFE.sub("_", name)}:
            if tool.startswith(f"{MCP_PREFIX}{form}__") and (best is None or len(name) > len(best)):
                best = name
    return best


def _domain(conn: Any, task_id: str) -> str | None:
    row = conn.execute(
        "SELECT json_extract(payload_json, '$.domain') AS domain FROM events"
        " WHERE task_id = ? AND kind = 'task.brief' ORDER BY id DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return str(row["domain"]) if row and row["domain"] else None
