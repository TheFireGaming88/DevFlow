"""Capability registry rows (spec 5.7)."""

from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads


def _capability(row: sqlite3.Row) -> Capability:
    data = dict(row)
    data["summary"] = loads(data.pop("summary_json")) or {}
    data["present"] = bool(data["present"])
    data["probe"] = loads(data.pop("probe_json"))
    return Capability(**data)


def get(conn: sqlite3.Connection, capability_id: str) -> Capability:
    row = conn.execute("SELECT * FROM capabilities WHERE id = ?", (capability_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"capability {capability_id} not found")
    return _capability(row)


def find(
    conn: sqlite3.Connection, project_id: str, kind: CapabilityKind, name: str
) -> Capability | None:
    row = conn.execute(
        "SELECT * FROM capabilities WHERE project_id = ? AND kind = ? AND name = ?",
        (project_id, kind.value, name),
    ).fetchone()
    return _capability(row) if row else None


def list_all(
    conn: sqlite3.Connection,
    *,
    project_id: str | None = None,
    status: CapabilityStatus | None = None,
) -> list[Capability]:
    sql, args = "SELECT * FROM capabilities WHERE 1=1", []
    if project_id is not None:
        sql += " AND project_id = ?"
        args.append(project_id)
    if status is not None:
        sql += " AND status = ?"
        args.append(status.value)
    rows = conn.execute(sql + " ORDER BY project_id, kind, name", args).fetchall()
    return [_capability(r) for r in rows]


def insert(
    conn: sqlite3.Connection,
    *,
    project_id: str,
    kind: CapabilityKind,
    name: str,
    source: str,
    transport: str,
    summary: dict[str, Any],
    fingerprint: str,
) -> Capability:
    now = utcnow_iso()
    capability_id = new_id("cap")
    conn.execute(
        "INSERT INTO capabilities(id, project_id, kind, name, source, transport, summary_json,"
        " fingerprint, status, present, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,1,?,?)",
        (
            capability_id,
            project_id,
            kind.value,
            name,
            source,
            transport,
            dumps(summary),
            fingerprint,
            CapabilityStatus.DISCOVERED.value,
            now,
            now,
        ),
    )
    return get(conn, capability_id)


def update_seen(
    conn: sqlite3.Connection,
    capability_id: str,
    *,
    source: str,
    transport: str,
    summary: dict[str, Any],
    fingerprint: str,
    present: bool,
) -> None:
    conn.execute(
        "UPDATE capabilities SET source = ?, transport = ?, summary_json = ?, fingerprint = ?,"
        " present = ?, updated_at = ? WHERE id = ?",
        (source, transport, dumps(summary), fingerprint, int(present), utcnow_iso(), capability_id),
    )


def set_present(conn: sqlite3.Connection, capability_id: str, present: bool) -> None:
    conn.execute(
        "UPDATE capabilities SET present = ?, updated_at = ? WHERE id = ?",
        (int(present), utcnow_iso(), capability_id),
    )


def set_tool_policy(conn: sqlite3.Connection, capability_id: str, policy: str) -> None:
    conn.execute(
        "UPDATE capabilities SET tool_policy = ?, updated_at = ? WHERE id = ?",
        (policy, utcnow_iso(), capability_id),
    )


def set_probe(conn: sqlite3.Connection, capability_id: str, probe: dict[str, Any]) -> None:
    now = utcnow_iso()
    conn.execute(
        "UPDATE capabilities SET probe_json = ?, probed_at = ?, updated_at = ? WHERE id = ?",
        (dumps(probe), now, now, capability_id),
    )


def set_status(
    conn: sqlite3.Connection,
    capability_id: str,
    status: CapabilityStatus,
    *,
    reason: str | None = None,
    approved_fingerprint: str | None = None,
) -> None:
    now = utcnow_iso()
    conn.execute(
        "UPDATE capabilities SET status = ?, status_reason = ?, approved_fingerprint = ?,"
        " decided_at = ?, updated_at = ? WHERE id = ?",
        (status.value, reason, approved_fingerprint, now, now, capability_id),
    )
