"""Capability registry service (spec 5.7: SKL-001, SKL-004, SKL-005, SKL-006).

DevFlow finds a project's MCP servers, shows what each one would run, and enables
only the ones the user approved, and only while their definition is unchanged.
Under the Claude CLI's default ``mcp = "approved"`` policy nothing else is loaded.
A task can narrow that further: to the servers it was given (``devflow run
--mcp``), or, with ``mcp_activation = "needed"``, to the ones its brief needs.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from devflow.capabilities.apps import (
    BY_SERVER,
    LOOPBACK,
    MAYA,
    MAYA_SCRIPTS,
    ROBLOX,
    ROBLOX_WINDOWS,
    SELF_COMMAND,
    App,
    get_app,
    nothing_open,
    prepare,
    roblox_for_this_user,
    roblox_missing,
    write_server,
)
from devflow.capabilities.mcp import McpServer, conflicts, read_servers, summarize
from devflow.capabilities.needs import names_match
from devflow.capabilities.skills import Skill, executable_parts, read_skills
from devflow.config.secrets import PLACEHOLDER, SecretStore
from devflow.core.logging_setup import get_logger
from devflow.core.processes import own_command
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability, Project, TaskBrief
from devflow.errors import InvalidTransitionError, NotFoundError, ValidationError
from devflow.mcp.client import DEFAULT_TIMEOUT, ProbeResult, probe
from devflow.mcp.studio_link import PATIENCE, anyone, studio_open
from devflow.storage.db import Database
from devflow.storage.repositories import capabilities as capabilities_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import projects as projects_repo

log = get_logger("capabilities")

MCP = CapabilityKind.MCP_SERVER
SKILL = CapabilityKind.SKILL
NOT_GATED = (
    "Claude Code loads a project's skills itself; DevFlow lists them for review but "
    "does not choose which ones load, so there is nothing to approve, disable or reject"
)
CHANGED = "definition changed since approval; review it and approve again"
SCOPE_EVENT = "mcp.scope"
Activation = Literal["approved", "needed"]
POLICIES = ("ask", "read", "all")


@dataclass
class ScanReport:
    project_id: str
    source: str
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class EnabledServers:
    """MCP servers to pass to a run, and why any approved ones were left out."""

    servers: dict[str, dict[str, Any]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


@dataclass
class LaunchServers:
    """What a run gets: definitions ready to start, tool rules and advice for the model."""

    servers: dict[str, dict[str, Any]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    allowed: list[str] = field(default_factory=list)
    denied: list[str] = field(default_factory=list)
    guidance: list[str] = field(default_factory=list)


@dataclass
class Connection:
    """The outcome of connecting an application to a project."""

    app: App
    capability: Capability
    change: str  # added, updated or unchanged: what happened to .mcp.json
    file: str
    notes: list[str]
    probe: ProbeResult | None


class CapabilityService:
    def __init__(
        self,
        db: Database,
        *,
        activation: Activation = "approved",
        home: Path | None = None,
    ) -> None:
        self.db = db
        self.activation = activation
        self.home = home if home is not None else db.path.parent
        self.secrets = SecretStore(self.home)

    # --- discovery ---------------------------------------------------------------

    def scan(self, project: str) -> ScanReport:
        """Record the project's ``.mcp.json`` servers. Never enables anything."""
        with self.db.read() as conn:
            proj = projects_repo.find(conn, project)
        root = _root(proj)
        servers, warnings = read_servers(root)
        skills, skill_warnings = read_skills(root)
        report = ScanReport(
            proj.id,
            str(root / ".mcp.json"),
            warnings=[*warnings, *conflicts(servers), *skill_warnings, *_skill_notes(skills)],
        )
        names = {(MCP, s.name) for s in servers} | {(SKILL, s.name) for s in skills}
        with self.db.transaction() as conn:
            for server in servers:
                self._record(
                    conn,
                    proj.id,
                    report,
                    kind=MCP,
                    name=server.name,
                    source=report.source,
                    transport=server.transport,
                    summary=summarize(server),
                    fingerprint=server.fingerprint,
                )
            for skill in skills:
                self._record(
                    conn,
                    proj.id,
                    report,
                    kind=SKILL,
                    name=skill.name,
                    source=str(root / skill.source),
                    transport="command" if skill.legacy else "skill",
                    summary=skill.summary,
                    fingerprint=skill.fingerprint,
                )
            for cap in capabilities_repo.list_all(conn, project_id=proj.id):
                if (cap.kind, cap.name) not in names and cap.present:
                    capabilities_repo.set_present(conn, cap.id, False)
                    report.missing.append(_label(cap.kind, cap.name))
                    events_repo.append(conn, "capability.missing", _payload(cap))
        return report

    def _record(
        self,
        conn: Any,
        project_id: str,
        report: ScanReport,
        *,
        kind: CapabilityKind,
        name: str,
        source: str,
        transport: str,
        summary: dict[str, Any],
        fingerprint: str,
    ) -> None:
        existing = capabilities_repo.find(conn, project_id, kind, name)
        label = _label(kind, name)
        if existing is None:
            cap = capabilities_repo.insert(
                conn,
                project_id=project_id,
                kind=kind,
                name=name,
                source=source,
                transport=transport,
                summary=summary,
                fingerprint=fingerprint,
            )
            report.added.append(label)
            events_repo.append(conn, "capability.discovered", _payload(cap))
            return
        capabilities_repo.update_seen(
            conn,
            existing.id,
            source=source,
            transport=transport,
            summary=summary,
            fingerprint=fingerprint,
            present=True,
        )
        if existing.fingerprint == fingerprint:
            report.unchanged.append(label)
            return
        report.changed.append(label)
        if existing.status == CapabilityStatus.APPROVED:
            capabilities_repo.set_status(
                conn, existing.id, CapabilityStatus.DISCOVERED, reason=CHANGED
            )
        events_repo.append(
            conn, "capability.changed", _payload(capabilities_repo.get(conn, existing.id))
        )

    # --- queries -------------------------------------------------------------------

    def list_capabilities(
        self, *, project: str | None = None, status: CapabilityStatus | None = None
    ) -> list[Capability]:
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return capabilities_repo.list_all(conn, project_id=project_id, status=status)

    def get(self, capability_id: str) -> Capability:
        with self.db.read() as conn:
            return capabilities_repo.get(conn, capability_id)

    # --- decisions (SKL-005, SKL-006) ---------------------------------------------

    def approve(self, capability_id: str, *, note: str | None = None) -> Capability:
        """Enable a capability for this project's runs, pinned to its current definition."""
        with self.db.transaction() as conn:
            cap = capabilities_repo.get(conn, capability_id)
            if cap.kind == SKILL:
                raise InvalidTransitionError(NOT_GATED)
            if not cap.present:
                raise InvalidTransitionError(
                    f"{cap.name} is no longer in {cap.source}; scan the project again"
                )
            capabilities_repo.set_status(
                conn,
                cap.id,
                CapabilityStatus.APPROVED,
                reason=note,
                approved_fingerprint=cap.fingerprint,
            )
            cap = capabilities_repo.get(conn, cap.id)
            events_repo.append(conn, "capability.approved", _payload(cap))
            return cap

    def disable(self, capability_id: str, *, reason: str | None = None) -> Capability:
        return self._decide(capability_id, CapabilityStatus.DISABLED, reason)

    def reject(self, capability_id: str, *, reason: str) -> Capability:
        if not reason.strip():
            raise ValidationError("give a reason for rejecting")
        return self._decide(capability_id, CapabilityStatus.REJECTED, reason)

    def _decide(
        self, capability_id: str, status: CapabilityStatus, reason: str | None
    ) -> Capability:
        with self.db.transaction() as conn:
            cap = capabilities_repo.get(conn, capability_id)
            if cap.kind == SKILL:
                raise InvalidTransitionError(NOT_GATED)
            capabilities_repo.set_status(conn, cap.id, status, reason=reason)
            cap = capabilities_repo.get(conn, cap.id)
            events_repo.append(conn, f"capability.{status.value}", _payload(cap))
            return cap

    def set_tool_policy(self, capability_id: str, policy: str) -> Capability:
        """What tasks may do with the server's tools without asking."""
        if policy not in POLICIES:
            raise ValidationError(f"the tool policy is one of: {', '.join(POLICIES)}")
        with self.db.transaction() as conn:
            cap = capabilities_repo.get(conn, capability_id)
            if cap.kind == SKILL:
                raise InvalidTransitionError(NOT_GATED)
            capabilities_repo.set_tool_policy(conn, cap.id, policy)
            cap = capabilities_repo.get(conn, cap.id)
            events_repo.append(conn, "capability.tool_policy", {**_payload(cap), "policy": policy})
            return cap

    # --- applications -------------------------------------------------------------------

    def connect_app(
        self,
        project: str,
        app_id: str,
        *,
        entry: str | None = None,
        port: int | None = None,
        policy: str | None = None,
        replace: bool = False,
        test: bool = True,
    ) -> Connection:
        """Add an application's server to the project, approve it, and try it.

        The user asked for exactly this server, so connecting is the approval; the
        connection stays when the test fails, because the application may just be closed.
        """
        app = get_app(app_id)
        if policy is not None and policy not in POLICIES:
            raise ValidationError(f"the tool policy is one of: {', '.join(POLICIES)}")
        with self.db.read() as conn:
            proj = projects_repo.find(conn, project)
            known = capabilities_repo.find(conn, proj.id, MCP, app.server)
        root = _root(proj)
        current = {s.name: s.definition for s in read_servers(root)[0]}.get(app.server)
        prepared = prepare(app, secrets=self.secrets, entry=entry, port=port)
        change = write_server(
            root, app.server, prepared.definition, replace=replace or _made_by_devflow(app, current)
        )
        self.scan(proj.id)
        with self.db.read() as conn:
            cap = capabilities_repo.find(conn, proj.id, MCP, app.server)
        if cap is None:  # pragma: no cover - it was written and scanned just now
            raise NotFoundError(f"{app.server} did not reach the registry")
        cap = self.approve(cap.id, note=f"connected with devflow connect {app.id}")
        if policy is not None or known is None:
            cap = self.set_tool_policy(cap.id, policy or app.policy)
        result = self.test(cap.id) if test else None
        return Connection(
            app,
            self.get(cap.id),
            change,
            str(root / ".mcp.json"),
            prepared.notes,
            result,
        )

    def in_use(self, server: str) -> tuple[Capability, dict[str, Any]] | None:
        """An approved connection to this application in any project, ready to start."""
        with self.db.read() as conn:
            caps = [c for c in capabilities_repo.list_all(conn) if c.name == server and c.enabled]
            roots = {c.id: projects_repo.get(conn, c.project_id).root_path for c in caps}
        for cap in caps:
            try:
                servers = read_servers(Path(roots[cap.id] or ""))[0]
            except (ValidationError, OSError):
                continue
            found = next((s for s in servers if s.name == server), None)
            if found is not None and found.fingerprint == cap.approved_fingerprint:
                ready, missing = self._launchable(found.definition, cap, task_id=None)
                if not missing:
                    return cap, ready
        return None

    def test(
        self, capability_id: str, *, timeout: float | None = None, record: bool = True
    ) -> ProbeResult:
        """Really connect to an approved server and record what it offers.

        This starts the server's program, so it needs the same approval as a task does.
        """
        cap = self.get(capability_id)
        if cap.kind == SKILL:
            raise InvalidTransitionError("a skill is a set of instructions, not a server")
        with self.db.read() as conn:
            project = projects_repo.get(conn, cap.project_id)
        root = _root(project)
        server = next((s for s in read_servers(root)[0] if s.name == cap.name), None)
        if server is None:
            raise NotFoundError(f"{cap.name} is no longer in {root / '.mcp.json'}")
        if not cap.enabled or server.fingerprint != cap.approved_fingerprint:
            raise InvalidTransitionError(
                f"{cap.name} is not approved as it is defined now; approve it before testing it"
            )
        definition, missing = self._launchable(server.definition, cap, task_id=None)
        if missing:
            return ProbeResult(ok=False, error=_missing_secret(cap.name, missing))
        app = BY_SERVER.get(cap.name)
        absent = roblox_missing(server.definition, os.environ.get("LOCALAPPDATA", ""))
        if app is ROBLOX and absent:
            result = ProbeResult(ok=False, error=absent)
        else:
            result = probe(
                definition,
                timeout=timeout or (app.timeout if app else DEFAULT_TIMEOUT),
                health_tool=app.health_tool if app else None,
                cwd=str(root),
                good=anyone if app is ROBLOX else None,
                patience=PATIENCE if app is ROBLOX and studio_open() else 0,
            )
        if result.timed_out and app and app.silent:
            result.error = app.silent
        closed = nothing_open(app, result.call_text) if result.ready else None
        if closed:
            result.call_text, result.call_failed = closed, True
        if not record:
            return result
        with self.db.transaction() as conn:
            # A server that is off now keeps the tool list it had: the read policy needs it.
            stored = result.as_dict()
            if not result.ok and cap.probe:
                stored["tools"] = cap.probe.get("tools") or []
            capabilities_repo.set_probe(conn, cap.id, stored)
            events_repo.append(
                conn,
                "capability.tested",
                {**_payload(cap), "ok": result.ok, "tools": len(result.tools)},
            )
        return result

    def _launchable(
        self,
        definition: dict[str, Any],
        cap: Capability,
        *,
        task_id: str | None,
        auto: bool = False,
    ) -> tuple[dict[str, Any], list[str]]:
        """The definition with stored secrets filled in and DevFlow's own server resolved."""
        ready, missing = self.secrets.fill(definition)
        if cap.name == ROBLOX.server and ready == ROBLOX_WINDOWS:
            ready = roblox_for_this_user(ready, os.environ.get("LOCALAPPDATA", ""))
        if cap.name == MAYA_SCRIPTS.server and ready.get("command") == SELF_COMMAND:
            env = {
                "DEVFLOW_HOME": str(self.home),
                # In auto mode Claude Code reviews each script before it gets here.
                "DEVFLOW_MAYA_ASK": "0" if auto or cap.tool_policy == "all" else "1",
                **({"DEVFLOW_TASK_ID": task_id} if task_id else {}),
            }
            ready = {
                **ready,
                **own_command(*(str(a) for a in ready.get("args", []))),
                "env": {**(ready.get("env") or {}), **env},
            }
        return ready, missing

    def for_launch(
        self, enabled: EnabledServers, *, project_id: str, task_id: str, auto: bool = False
    ) -> LaunchServers:
        """``auto``: the run is in auto mode, where a tool that is not allowed here is
        reviewed by Claude Code instead of shown to the user."""
        out = LaunchServers(notes=list(enabled.notes))
        with self.db.read() as conn:
            caps = {
                name: capabilities_repo.find(conn, project_id, MCP, name)
                for name in enabled.servers
            }
        for name, definition in enabled.servers.items():
            cap = caps[name]
            if cap is None:  # pragma: no cover - enabled servers come from the registry
                continue
            ready, missing = self._launchable(definition, cap, task_id=task_id, auto=auto)
            if missing:
                out.notes.append(_missing_secret(name, missing))
                continue
            out.servers[name] = ready
            app = BY_SERVER.get(name)
            allowed, denied = tool_rules(cap, app, auto=auto)
            out.allowed += allowed
            out.denied += denied
            if app and app.guidance:
                out.guidance.append(app.guidance)
        return out

    # --- runs ------------------------------------------------------------------------

    def enabled_servers(self, project_id: str) -> EnabledServers:
        """Approved MCP servers whose definition, read now, still matches the approval.

        The file is read at run time, so an edit after approval is caught even
        without a new scan; such a server is left out and needs approval again.
        """
        out = EnabledServers()
        with self.db.read() as conn:
            approved = capabilities_repo.list_all(
                conn, project_id=project_id, status=CapabilityStatus.APPROVED
            )
            project = projects_repo.get(conn, project_id) if approved else None
        if not approved or project is None:
            return out
        try:
            servers, _ = read_servers(_root(project))
        except ValidationError as exc:
            out.notes.append(f"no MCP servers passed: {exc}")
            return out
        current = {s.name: s for s in servers}
        changed: list[Capability] = []
        for cap in approved:
            server = current.get(cap.name)
            if server is None:
                out.notes.append(f"{cap.name}: approved but no longer in .mcp.json")
            elif server.fingerprint != cap.approved_fingerprint:
                out.notes.append(f"{cap.name}: {CHANGED}")
                changed.append(cap)
            else:
                out.servers[cap.name] = server.definition
        clashes = conflicts([McpServer(n, d) for n, d in out.servers.items()])
        out.notes += [f"approved servers conflict: {c}" for c in clashes]
        if changed:
            with self.db.transaction() as conn:
                for cap in changed:
                    capabilities_repo.set_status(
                        conn, cap.id, CapabilityStatus.DISCOVERED, reason=CHANGED
                    )
                    events_repo.append(conn, "capability.changed", _payload(cap))
        return out

    # --- task scope (SKL-006) ---------------------------------------------------------

    def check_scope(self, project: str | None, names: list[str]) -> list[str]:
        """The chosen server names, sorted; refuses one that is not an approved server
        of the project, so a typo does not run the task without the server meant."""
        wanted = sorted(set(names))
        if wanted:
            if project is None:
                raise ValidationError("choosing MCP servers needs a project (--project)")
            with self.db.read() as conn:
                project_id = projects_repo.find(conn, project).id
                approved = {
                    c.name
                    for c in capabilities_repo.list_all(
                        conn, project_id=project_id, status=CapabilityStatus.APPROVED
                    )
                }
            unknown = [n for n in wanted if n not in approved]
            if unknown:
                have = ", ".join(sorted(approved)) or "none"
                raise ValidationError(
                    f"not an approved MCP server of this project: {', '.join(unknown)} "
                    f"(approved: {have})"
                )
        return wanted

    def set_task_scope(self, task_id: str, project: str | None, names: list[str]) -> None:
        """Give a task only these approved servers ([] for none)."""
        wanted = self.check_scope(project, names)
        with self.db.transaction() as conn:
            events_repo.append(conn, SCOPE_EVENT, {"servers": wanted}, task_id=task_id)

    def task_scope(self, task_id: str) -> list[str] | None:
        """The servers chosen for the task, or None when it was given no choice."""
        with self.db.read() as conn:
            found = [e for e in events_repo.list_for_task(conn, task_id) if e.kind == SCOPE_EVENT]
        if not found:
            return None
        servers = found[-1].payload.get("servers")
        return [str(s) for s in servers] if isinstance(servers, list) else []

    def scope(
        self, enabled: EnabledServers, *, task_id: str, brief: TaskBrief | None
    ) -> EnabledServers:
        """Narrow the enabled servers to the task's scope, saying what was left out."""
        chosen = self.task_scope(task_id)
        if chosen is not None:
            keep = {n: d for n, d in enabled.servers.items() if n in chosen}
            notes = [
                *enabled.notes,
                *(
                    f"{n}: chosen for this task but not enabled now"
                    for n in chosen
                    if n not in keep
                ),
            ]
            why = "not chosen for this task"
        elif self.activation == "needed":
            wanted = [
                need.name
                for need in (brief.capability_needs if brief else [])
                if need.kind == "mcp_server"
            ]
            keep = {
                n: d for n, d in enabled.servers.items() if any(names_match(w, n) for w in wanted)
            }
            notes = list(enabled.notes)
            why = "not among the task's needs (mcp_activation = needed)"
        elif {MAYA.server, MAYA_SCRIPTS.server} <= set(enabled.servers):
            # DevFlow's own tools read the scene as well. Autodesk's would ask "Connect MCP
            # server?" in Maya at every start, and its tools take room in every request.
            keep = {n: d for n, d in enabled.servers.items() if n != MAYA.server}
            notes, why = list(enabled.notes), "devflow_maya does the same"
        else:
            return enabled
        left = sorted(n for n in enabled.servers if n not in keep)
        if left:
            notes.append(f"left out: {', '.join(left)} ({why})")
        return EnabledServers(servers=keep, notes=notes)


def tool_rules(
    cap: Capability, app: App | None, *, auto: bool = False
) -> tuple[list[str], list[str]]:
    """Claude Code permission rules (allow, deny) for a server's tool policy.

    https://code.claude.com/docs/en/permissions: ``mcp__<server>__*`` matches every
    tool of a server, and characters such as ``.`` in its name become ``_``.
    """
    prefix = f"mcp__{re.sub(r'[^A-Za-z0-9_-]', '_', cap.name)}__"
    denied = [prefix + t for t in (app.never if app else ())]
    # DevFlow's Maya server asks the user itself, showing each script.
    if cap.tool_policy == "all" or (app is MAYA_SCRIPTS and not auto):
        return [prefix + "*"], denied
    if cap.tool_policy == "ask":
        fixed = app.read_tools if app is MAYA_SCRIPTS else ()
        return sorted(prefix + t for t in fixed), denied
    tools = (cap.probe or {}).get("tools") or []
    hinted = {
        t["name"]: t.get("read_only")
        for t in tools
        if isinstance(t, dict) and isinstance(t.get("name"), str)
    }
    known = app.read_tools if app else ()
    # The server's own hint wins over DevFlow's list.
    readable = {n for n, hint in hinted.items() if hint is True}
    readable |= {n for n in known if hinted.get(n) is not False}
    return sorted(prefix + n for n in readable), denied


def _missing_secret(name: str, missing: list[str]) -> str:
    what = f"devflow connect {BY_SERVER[name].id}" if name in BY_SERVER else "devflow secret set"
    return f"{name}: left out, no stored value for {', '.join(missing)} (run {what})"


def _made_by_devflow(app: App, current: dict[str, Any] | None) -> bool:
    """Whether the project's entry is an earlier connection of this same application."""
    if current is None:
        return False
    if app is MAYA_SCRIPTS:
        return current.get("command") == SELF_COMMAND
    if app is MAYA:
        headers = current.get("headers")
        url = str(current.get("url") or "")
        return any(url.startswith(f"http://{h}:") for h in LOOPBACK) and any(
            PLACEHOLDER.search(str(v))
            for v in (headers if isinstance(headers, dict) else {}).values()
        )
    return False


def _label(kind: CapabilityKind, name: str) -> str:
    return f"skill {name}" if kind == SKILL else name


def _skill_notes(skills: list[Skill]) -> list[str]:
    notes: list[str] = []
    for skill in skills:
        parts = executable_parts(skill.summary)
        if parts:
            notes.append(f"skill {skill.name} ({skill.source}) can run things: {'; '.join(parts)}")
    return notes


def _root(project: Project) -> Path:
    if not project.root_path:
        raise ValidationError(f"project {project.name} has no folder to scan")
    root = Path(project.root_path)
    if not root.is_dir():
        raise ValidationError(f"project folder {root} does not exist")
    return root


def _payload(cap: Capability) -> dict[str, Any]:
    return {
        "capability_id": cap.id,
        "project_id": cap.project_id,
        "kind": cap.kind.value,
        "name": cap.name,
        "status": cap.status.value,
        "fingerprint": cap.fingerprint[:12],
    }
