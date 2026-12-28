"""Keeps Roblox Studio and Maya within reach for as long as DevFlow is open.

Studio does not wait to be called: every few seconds it looks for the program of its MCP
server (one for the whole computer) and connects to that. A program that only lives as long as
one task is found late or not at all. So DevFlow keeps one running while Studio is open, which
is also what other AI programs that stay open do, and starts it afresh when it has lost Studio.

Maya is the other way round: it opens the port itself, from DevFlow's lines in its start file.

Read 2026-12-28: https://devforum.roblox.com/t/4729586 and https://devforum.roblox.com/t/4960526
"""

from __future__ import annotations

import os
import signal
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from devflow.capabilities.apps import MAYA_SCRIPTS, ROBLOX, roblox_missing
from devflow.capabilities.service import CapabilityService
from devflow.core.logging_setup import get_logger
from devflow.core.processes import Program, programs
from devflow.errors import DevFlowError
from devflow.mcp import maya_port, maya_startup
from devflow.mcp.client import Connection
from devflow.mcp.maya_port import DEFAULT_PORT, MCP_PORTS, is_maya
from devflow.mcp.studio_link import anyone, is_studio

log = get_logger("keeper")

OFTEN, SELDOM = 3.0, 15.0  # seconds between two looks: until it is connected, and then
FIRST_RESTART, LONGEST = 25.0, 300.0
MAYA_AGAIN = 60.0  # how old a look at Maya may be
HELPER = "studiomcp"  # Roblox's program
SHELLS = ("cmd.exe", "conhost.exe")

OFF, CLOSED, WAITING, CONNECTED = "off", "closed", "waiting", "connected"


class Keeper:
    def __init__(
        self,
        capabilities: CapabilityService,
        home: Path,
        *,
        look: Callable[[], list[Program]] = programs,
        connect: Callable[[dict[str, Any]], Connection] = Connection,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.capabilities = capabilities
        self.home = home
        self.state = {"studio": OFF, "maya": OFF}
        self._look, self._connect, self._clock = look, connect, clock
        self._link: Connection | None = None
        self._alone_since: float | None = None  # Studio is open and not connected
        self._patience = FIRST_RESTART
        self._startup_done = False
        self._mayas: set[int] = set()
        self._maya_seen = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="devflow-keeper", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(10)
        self._drop()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.step()
            except Exception:
                log.exception("could not look after the connections")
            waiting = WAITING in self.state.values()
            self._stop.wait(OFTEN if waiting else SELDOM)

    def step(self) -> None:
        running = self._look()
        self._studio(running)
        self._maya(running)

    def _studio(self, running: list[Program]) -> None:
        found = self.capabilities.in_use(ROBLOX.server)
        if found is None:
            self._rest(OFF)
            return
        if not any(is_studio(p.name) for p in running):
            self._rest(CLOSED)  # one from before the next place would not notice it
            return
        now = self._clock()
        since = now if self._alone_since is None else self._alone_since
        self._alone_since = since
        if roblox_missing(found[1], os.environ.get("LOCALAPPDATA", "")) is None:
            try:
                if self._link is None:
                    self._link = self._connect(found[1])
                if anyone(self._link.call(ROBLOX.health_tool or "", {}, 20)[0]):
                    self.state["studio"], self._alone_since = CONNECTED, None
                    self._patience = FIRST_RESTART
                    return
            except DevFlowError as exc:
                log.info("Roblox Studio's server: %s", exc)
                self._drop()
        self.state["studio"] = WAITING
        if now - since >= self._patience:
            if self._patience > FIRST_RESTART:
                end_leftovers(running)
            self._drop()
            self._alone_since = now
            self._patience = min(self._patience * 2, LONGEST)

    def _rest(self, state: str) -> None:
        self._drop()
        self.state["studio"], self._alone_since = state, None
        self._patience = FIRST_RESTART

    def _drop(self) -> None:
        link, self._link = self._link, None
        if link is not None:
            link.close()

    def _maya(self, running: list[Program]) -> None:
        found = self.capabilities.in_use(MAYA_SCRIPTS.server)
        if found is None:
            self.state["maya"] = OFF
            return
        port = port_of(found[1])
        if not self._startup_done:
            self._startup_done = True
            changed = maya_startup.keep_on(self.home)
            if changed:
                log.info("Maya %s connects by itself from its next start", ", ".join(changed))
        open_now = {p.pid for p in running if is_maya(p.name)}
        if not open_now:
            self.state["maya"], self._mayas = CLOSED, open_now
            return
        now = self._clock()
        fresh = now - self._maya_seen < MAYA_AGAIN
        if self.state["maya"] == CONNECTED and open_now == self._mayas and fresh:
            return  # a look means a script in Maya: not one every few seconds
        self._mayas, self._maya_seen = open_now, now
        self.state["maya"] = CONNECTED if maya_port.answers(port) else WAITING


def port_of(definition: dict[str, Any]) -> int:
    args = [str(a) for a in definition.get("args") or []]
    if "--port" in args[:-1] and args[args.index("--port") + 1].isdigit():
        port = int(args[args.index("--port") + 1])
        return DEFAULT_PORT if port in MCP_PORTS else port  # typed in by mistake until 1.3.1
    return DEFAULT_PORT


def end_leftovers(running: list[Program]) -> list[int]:
    """End copies of Roblox's program whose starter is gone. They hold its place on the
    computer, and Studio stays connected to nobody. One that a running program started, such
    as Claude Desktop, is left alone."""
    by_pid = {p.pid: p for p in running}
    ended = []
    for one in running:
        if one.name.removesuffix(".exe") != HELPER:
            continue
        starter = by_pid.get(one.parent)
        while starter is not None and starter.name in SHELLS and starter.pid != starter.parent:
            starter = by_pid.get(starter.parent)
        if starter is None:
            try:
                os.kill(one.pid, signal.SIGTERM)
                ended.append(one.pid)
            except OSError:
                continue
    if ended:
        log.info("ended %d left over StudioMCP", len(ended))
    return ended
