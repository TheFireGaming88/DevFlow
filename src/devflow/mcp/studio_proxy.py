"""Roblox Studio's own MCP server, behind a connection that is made again when it is lost.

Claude Code does not start a server again that ended in the middle of the work, and Studio's
program loses Studio when a place is closed and opened. So a task talks to this server, which
passes every call on unchanged, waits when Studio is gone and says when it is back.

It also keeps what comes back small: an answer stays in the conversation and is paid for again
with every later step.
"""

from __future__ import annotations

import re
import threading
from typing import Any

from devflow.capabilities.apps import ROBLOX
from devflow.mcp.client import Connection, McpError, McpTimeoutError
from devflow.mcp.server import text
from devflow.mcp.studio_link import (
    TIMEOUT,
    StudioError,
    anyone,
    studios,
    wait_for_studio,
)
from devflow.policy.inline import Notify

CALL = 900.0  # a playtest or a generated mesh takes minutes
LIST = "list_roblox_studios"
# What an answer may hold, in letters. The rest is had by asking for a part of it.
MOST = 12_000
MOST_OF = {"script_read": 40_000, "skill": 40_000, "http_get": 20_000}
_LOST = re.compile(
    r"unable to reach roblox studio|studio[^.\n]{0,60}(disconnected|not connected|no longer)|"
    r"no (active |connected |open )?(roblox )?studio",
    re.IGNORECASE,
)
GONE = (
    "Roblox Studio does not answer, and waiting did not help. Call "
    "mcp__devflow_studio__studio_wait: it asks the user and returns when Studio is back. "
    "Do not try other ways."
)
BACK = (
    "The connection to Roblox Studio was lost during this call and is back. The call may or may "
    "not have taken effect: look before you repeat it. Studio's id can be a new one: "
)


class StudioProxy:
    name = "devflow-studio-link"
    instructions = ""
    workers = 4

    def __init__(self, definition: dict[str, Any]) -> None:
        self.definition = definition
        self._lock = threading.RLock()
        self._link: Connection | None = None
        self.tools = self._get().tools()

    def close(self, only: Connection | None = None) -> None:
        with self._lock:
            link = self._link
            if link is None or (only is not None and link is not only):
                return  # another call has made a new one already
            self._link = None
        link.close()

    def _get(self) -> Connection:
        with self._lock:
            if self._link is None:
                self._link = Connection(self.definition)
            return self._link

    def _open(self) -> list[dict[str, str]]:
        try:
            link = self._get()
            said, _ = link.call(LIST, {}, TIMEOUT)
            return studios(said) or ([{"id": "", "name": said[:200]}] if anyone(said) else [])
        except McpError as exc:
            raise StudioError(str(exc), "silent") from exc

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        reads = name in ROBLOX.read_tools
        for last in (False, True):
            link: Connection | None = None
            try:
                link = self._get()
                answer = link.answer(name, args, CALL)
            except McpTimeoutError as exc:
                return text(f"{exc}. Look at what it did before you try again.", error=True)
            except McpError:
                self.close(link)
            else:
                if not _is_lost(name, answer):
                    return shorter(name, answer)
            notify("Waiting for Roblox Studio")
            found = wait_for_studio(self._open, self.close, stopped=stop.is_set)
            if not found:
                break
            if not reads:
                return text(f"{BACK}{found}", error=True)
            if last:
                break
            ids = {s["id"] for s in found}
            if args.get("studio_id") and args["studio_id"] not in ids:
                return text(f"{BACK}{found}", error=True)
        return text(GONE, error=True)


def _is_lost(name: str, answer: dict[str, Any]) -> bool:
    said = "\n".join(
        str(c.get("text") or "") for c in answer.get("content") or [] if isinstance(c, dict)
    )
    if name == LIST:
        return not anyone(said)
    return bool(answer.get("isError")) and _LOST.search(said[:600]) is not None


def shorter(name: str, answer: dict[str, Any]) -> dict[str, Any]:
    """The same answer without repeated lines, cut where it is longer than is of use."""
    most = MOST_OF.get(name, MOST)
    content = []
    for part in answer.get("content") or []:
        if isinstance(part, dict) and part.get("type") == "text":
            said = str(part.get("text") or "")
            if name == "get_console_output":
                said = _once(said)
            if len(said) > most:
                tail = most // 4 if name == "get_console_output" else 0  # the newest is last
                end = said[-tail:] if tail else ""
                said = (
                    f"{said[: most - tail]}\n[DevFlow left out {len(said) - most:,} of "
                    f"{len(said):,} characters: ask for a smaller part]\n{end}"
                )
            part = {**part, "text": said}
        content.append(part)
    # The same data a second time: Claude Code takes the content.
    return {**{k: v for k, v in answer.items() if k != "structuredContent"}, "content": content}


def _once(said: str) -> str:
    """A console says the same thing once a frame: one line with how often."""
    out: list[tuple[str, int]] = []
    for line in said.splitlines():
        if out and out[-1][0] == line:
            out[-1] = (line, out[-1][1] + 1)
        else:
            out.append((line, 1))
    return "\n".join(line if n == 1 else f"{line}  [{n} times]" for line, n in out)
