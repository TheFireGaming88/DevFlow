"""Capability registry service (spec 5.7: SKL-001, SKL-004, SKL-005, SKL-006).

DevFlow finds a project's MCP servers, shows what each one would run, and enables
only the ones the user approved, and only while their definition is unchanged.
Under the Claude CLI's default ``mcp = "approved"`` policy nothing else is loaded.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.capabilities.mcp import McpServer, read_servers, summarize
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability, Project
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.storage.db import Database
from devflow.storage.repositories import capabilities as capabilities_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import projects as projects_repo

log = get_logger("capabilities")

MCP = CapabilityKind.MCP_SERVER
CHANGED = "definition changed since approval; review it and approve again"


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
    def __init__(self, db: Database) -> None:
        self.db = db

    # --- discovery ---------------------------------------------------------------

    def scan(self, project: str) -> ScanReport:
        """Record the project's ``.mcp.json`` servers. Never enables anything."""
        with self.db.read() as conn:
            proj = projects_repo.find(conn, project)
        root = _root(proj)
        servers, warnings = read_servers(root)
        report = ScanReport(proj.id, str(root / ".mcp.json"), warnings=warnings)
        names = {s.name for s in servers}
        with self.db.transaction() as conn:
            for server in servers:
                self._record(conn, proj.id, server, report)
            for cap in capabilities_repo.list_all(conn, project_id=proj.id):
                if cap.kind == MCP and cap.name not in names and cap.present:
                    capabilities_repo.set_present(conn, cap.id, False)
                    report.missing.append(cap.name)
                    events_repo.append(conn, "capability.missing", _payload(cap))
        return report

    def _record(self, conn: Any, project_id: str, server: McpServer, report: ScanReport) -> None:
        existing = capabilities_repo.find(conn, project_id, MCP, server.name)
        summary = summarize(server)
        if existing is None:
            cap = capabilities_repo.insert(
                conn,
                project_id=project_id,
                kind=MCP,
                name=server.name,
                source=report.source,
                transport=server.transport,
                summary=summary,
                fingerprint=server.fingerprint,
            )
            report.added.append(server.name)
            events_repo.append(conn, "capability.discovered", _payload(cap))
            return
        capabilities_repo.update_seen(
            conn,
            existing.id,
            source=report.source,
            transport=server.transport,
            summary=summary,
            fingerprint=server.fingerprint,
            present=True,
        )
        if existing.fingerprint == server.fingerprint:
            report.unchanged.append(server.name)
            return
        report.changed.append(server.name)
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
        if changed:
            with self.db.transaction() as conn:
                for cap in changed:
                    capabilities_repo.set_status(
                        conn, cap.id, CapabilityStatus.DISCOVERED, reason=CHANGED
                    )
                    events_repo.append(conn, "capability.changed", _payload(cap))
        return out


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
