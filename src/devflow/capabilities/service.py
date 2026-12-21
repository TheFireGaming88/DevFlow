"""Capability registry service (spec 5.7: SKL-001, SKL-004, SKL-005, SKL-006).

DevFlow finds a project's MCP servers, shows what each one would run, and enables
only the ones the user approved, and only while their definition is unchanged.
Under the Claude CLI's default ``mcp = "approved"`` policy nothing else is loaded.
A task can narrow that further: to the servers it was given (``devflow run
--mcp``), or, with ``mcp_activation = "needed"``, to the ones its brief needs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from devflow.capabilities.mcp import McpServer, conflicts, read_servers, summarize
from devflow.capabilities.needs import names_match
from devflow.capabilities.skills import Skill, executable_parts, read_skills
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability, Project, TaskBrief
from devflow.errors import InvalidTransitionError, ValidationError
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


class CapabilityService:
    def __init__(self, db: Database, *, activation: Activation = "approved") -> None:
        self.db = db
        self.activation = activation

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
        else:
            return enabled
        left = sorted(n for n in enabled.servers if n not in keep)
        if left:
            notes.append(f"left out: {', '.join(left)} ({why})")
        return EnabledServers(servers=keep, notes=notes)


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
