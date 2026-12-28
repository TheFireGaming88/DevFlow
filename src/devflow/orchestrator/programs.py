"""Before work starts: do the applications it needs really answer?

An approved connection says nothing about today: Maya may be closed, or connected only for
reading. A run that finds out in the middle builds the creature from blocks instead. So the
applications the request needs are tried before the runtime starts, and when one is missing the
work waits and asks (see ``policy/programs.py``).
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from devflow.capabilities.apps import MAYA_SCRIPTS, PROGRAMS, ROBLOX, installed_programs
from devflow.capabilities.keeper import port_of
from devflow.capabilities.service import MCP, CapabilityService
from devflow.core.logging_setup import get_logger
from devflow.domain.models import Approval, Capability, Task
from devflow.errors import DevFlowError
from devflow.orchestrator.areas import Area
from devflow.orchestrator.intake import recorded_intake
from devflow.policy.approvals import ApprovalService
from devflow.policy.inline import Closed, InlineApprovals
from devflow.policy.programs import MAYA, STUDIO, Missing, ask_for
from devflow.runtimes.base import CancelToken
from devflow.storage.db import Database
from devflow.storage.repositories import capabilities as capabilities_repo

log = get_logger("programs")

EVENT = "programs.checked"
APP_OF = {MAYA: MAYA_SCRIPTS, STUDIO: ROBLOX}
# The areas whose result cannot be had without the application. In others it is only told.
NEEDS = {
    MAYA: frozenset({"modeling_3d", "sculpting"}),
    STUDIO: frozenset({"level_design", "lighting", "vfx", "ui"}),
}
NAMED = {
    MAYA: re.compile(r"\bmaya\b", re.IGNORECASE),
    STUDIO: re.compile(r"\broblox\s+studio\b", re.IGNORECASE),
}


@dataclass
class Ready:
    """What the check found, for the model that does the work."""

    lines: list[str] = field(default_factory=list)
    servers: list[str] = field(default_factory=list)  # of the applications that answer
    without: list[str] = field(default_factory=list)  # the user goes on without these
    connected: bool = False  # the user let DevFlow add one just now
    stopped: bool = False

    def as_event(self) -> dict[str, list[str]]:
        answer = [name for name, app in APP_OF.items() if app.server in self.servers]
        return {"answer": answer, "without": self.without}

    @property
    def note(self) -> str:
        if not self.lines:
            return ""
        return "\n".join(["[Checked by DevFlow just now]", *self.lines])


class Programs:
    def __init__(
        self, db: Database, approvals: ApprovalService, capabilities: CapabilityService
    ) -> None:
        self.db = db
        self.approvals = approvals
        self.capabilities = capabilities
        self.wait = math.inf  # the work is not worth much without the application

    def needed(self, task: Task, areas: list[Area]) -> list[str]:
        """The applications this request cannot do without, of those this user has."""
        with self.db.read() as conn:
            intake = recorded_intake(conn, task.id)
        if intake is not None and not intake.builds:
            return []
        ids = {a.id for a in areas}
        wanted = [
            name
            for name in (MAYA, STUDIO)
            if ids & NEEDS[name] or NAMED[name].search(task.request_text)
        ]
        if not wanted or not task.project_id:
            return []
        on = self._servers(task.project_id)
        # One that is neither connected nor on this computer is told in the chat, not asked for.
        have = {PROGRAMS[n] for n in on if n in PROGRAMS} | installed_programs(os.environ)
        return [name for name in wanted if name in have]

    def check(
        self,
        task: Task,
        areas: list[Area],
        cancel: CancelToken,
        *,
        session_id: str | None = None,
        ask: bool = True,
        tell: Callable[[str], None] | None = None,
        on_question: Callable[[Approval], None] | None = None,
    ) -> Ready:
        """Try them, and wait for the user where one is missing."""
        out = Ready()
        names = self.needed(task, areas)
        if not names:
            return out
        self._as_elsewhere(task, names)
        with ThreadPoolExecutor(len(names)) as pool:
            found = list(pool.map(lambda n: self._look(task, n), names))
        asker = InlineApprovals(
            self.approvals, task_id=task.id, session_id=session_id, wait=self.wait
        )
        for name, missing in zip(names, found, strict=True):
            said = missing
            while isinstance(said, Missing) and ask:
                if tell is not None:
                    tell(f"{name} does not answer")
                answer = self._ask(asker, task, said, cancel, on_question)
                if answer is None:
                    out.stopped = True
                    return out
                if not answer:
                    out.lines.append(_without(name))
                    out.without.append(name)
                    break
                if said.state == "not_connected":
                    self._connect(task, name)
                    out.connected = True
                said = self._look(task, name)
            if isinstance(said, str):
                out.lines.append(_with(name, said))
                out.servers.append(APP_OF[name].server)
            elif not ask:
                out.lines.append(_unasked(name, said))
        return out

    def _ask(
        self,
        asker: InlineApprovals,
        task: Task,
        missing: Missing,
        cancel: CancelToken,
        on_question: Callable[[Approval], None] | None,
    ) -> bool | None:
        """Whether to look again (or connect); None when the work was stopped."""
        stop, done = threading.Event(), threading.Event()

        def follow() -> None:
            while not done.wait(0.3):
                if cancel.cancelled:
                    stop.set()
                    return

        threading.Thread(target=follow, name="devflow-programs", daemon=True).start()

        def back() -> bool:
            return isinstance(self._look(task, missing.program, record=False), str)

        try:
            return ask_for(
                asker,
                missing,
                back=None if missing.state == "not_connected" else back,
                stop=stop,
                notify=lambda _: None,
                on_asked=on_question,
            ).allowed
        except Closed:
            return None
        finally:
            done.set()

    def _as_elsewhere(self, task: Task, names: list[str]) -> None:
        """An application the user connected in one project is connected in the next one too,
        unless this project had it and the user switched it off."""
        assert task.project_id is not None
        with self.db.read() as conn:
            here = {c.name for c in capabilities_repo.list_all(conn, project_id=task.project_id)}
        for name in names:
            app = APP_OF[name]
            found = None if app.server in here else self.capabilities.in_use(app.server)
            if found is None:
                continue
            try:
                self.capabilities.connect_app(
                    task.project_id,
                    app.id,
                    policy=found[0].tool_policy,
                    port=port_of(found[1]) if name == MAYA else None,
                    test=False,
                )
            except DevFlowError as exc:
                log.warning("%s could not be connected as elsewhere: %s", name, exc)

    def _servers(self, project_id: str) -> dict[str, Capability]:
        with self.db.read() as conn:
            caps = capabilities_repo.list_all(conn, project_id=project_id)
        return {c.name: c for c in caps if c.kind == MCP and c.enabled}

    def _connect(self, task: Task, name: str) -> None:
        """The user said yes to exactly this connection."""
        assert task.project_id is not None
        try:
            self.capabilities.connect_app(task.project_id, APP_OF[name].id, test=False)
        except DevFlowError as exc:
            log.warning("%s could not be connected: %s", name, exc)

    def _look(self, task: Task, name: str, *, record: bool = True) -> str | Missing:
        """What the application says, or why it is missing."""
        assert task.project_id is not None
        cap = self._servers(task.project_id).get(APP_OF[name].server)
        if cap is None:
            return Missing(name, "not_connected")
        try:
            result = self.capabilities.test(cap.id, record=record)
        except DevFlowError as exc:
            return Missing(name, "silent", str(exc))
        said = (result.call_text or result.error or "").strip()
        if result.ready:
            return said
        if name == STUDIO and result.ok:
            return Missing(name, "nothing_open", said)
        busy = result.timed_out or "did not finish" in said
        return Missing(name, "busy" if busy and name == MAYA else "silent", said)


def _with(name: str, said: str) -> str:
    server = APP_OF[name].server
    line = f"- {name} is connected and answers"
    try:
        data = json.loads(said)
    except ValueError:
        data = None
    if isinstance(data, dict):
        said = ", ".join(f"{k} {v}" for k, v in data.items() if isinstance(v, str | int | float))
    if said:
        line += f" ({' '.join(said.split())[:300]})"
    return (
        f"{line}. Work in it, with the tools mcp__{server}__...; load them with ToolSearch when "
        "you do not see them yet. Never replace it by something simpler: if it stops answering, "
        "the user is asked."
    )


def _without(name: str) -> str:
    what = (
        "build no 3D models out of parts, scripts or generated geometry in their place"
        if name == MAYA
        else "prepare as files what you can"
    )
    return (
        f"- {name} does not answer, and the user chose to go on without it. Do what can be done "
        f"well without it, {what}, and say plainly at the end what is still to do."
    )


def _unasked(name: str, missing: Missing) -> str:
    return (
        f"- {name} does not answer now ({missing.state.replace('_', ' ')}). Do not replace it by "
        "something simpler: do the parts that do not need it, and say in your answer that the "
        "rest waits for it."
    )
