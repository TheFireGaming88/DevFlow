from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import KnowledgeStatus
from devflow.domain.models import WorkflowVersionRecord
from devflow.domain.workflow import WorkflowDefinition
from devflow.errors import NotFoundError, ValidationError
from devflow.storage.db import dumps, loads


def _row(row: sqlite3.Row) -> WorkflowVersionRecord:
    data = dict(row)
    return WorkflowVersionRecord(
        id=data["id"],
        workflow_id=data["workflow_id"],
        version=data["version"],
        definition=loads(data["definition_json"]),
        status=KnowledgeStatus(data["status"]),
        provenance=loads(data["provenance_json"]) or {},
        created_at=data["created_at"],
    )


def register_version(
    conn: sqlite3.Connection,
    definition: WorkflowDefinition,
    *,
    status: KnowledgeStatus = KnowledgeStatus.CANDIDATE,
    provenance: dict[str, Any] | None = None,
) -> WorkflowVersionRecord:
    """Store an immutable workflow version. Re-registering a version is rejected."""
    now = utcnow_iso()
    if not conn.execute("SELECT 1 FROM workflows WHERE id = ?", (definition.id,)).fetchone():
        conn.execute(
            "INSERT INTO workflows(id, domain, description, created_at) VALUES (?,?,?,?)",
            (definition.id, definition.domain, definition.description, now),
        )
    existing = conn.execute(
        "SELECT definition_json FROM workflow_versions WHERE workflow_id = ? AND version = ?",
        (definition.id, definition.version),
    ).fetchone()
    payload = definition.model_dump(mode="json")
    if existing:
        if loads(existing["definition_json"]) == payload:
            return get_version(conn, definition.id, definition.version)
        raise ValidationError(
            f"workflow {definition.id} v{definition.version} already exists with different"
            " content; bump the version"
        )
    conn.execute(
        "INSERT INTO workflow_versions(id, workflow_id, version, definition_json, status,"
        " provenance_json, created_at) VALUES (?,?,?,?,?,?,?)",
        (
            new_id("wfv"),
            definition.id,
            definition.version,
            dumps(payload),
            status.value,
            dumps(provenance or {}),
            now,
        ),
    )
    return get_version(conn, definition.id, definition.version)


def get_version(conn: sqlite3.Connection, workflow_id: str, version: int) -> WorkflowVersionRecord:
    row = conn.execute(
        "SELECT * FROM workflow_versions WHERE workflow_id = ? AND version = ?",
        (workflow_id, version),
    ).fetchone()
    if row is None:
        raise NotFoundError(f"workflow {workflow_id} v{version} not found")
    return _row(row)


def list_versions(
    conn: sqlite3.Connection, workflow_id: str | None = None
) -> list[WorkflowVersionRecord]:
    if workflow_id:
        rows = conn.execute(
            "SELECT * FROM workflow_versions WHERE workflow_id = ? ORDER BY version",
            (workflow_id,),
        )
    else:
        rows = conn.execute("SELECT * FROM workflow_versions ORDER BY workflow_id, version")
    return [_row(r) for r in rows]


def default_version(conn: sqlite3.Connection, workflow_id: str) -> WorkflowVersionRecord:
    """The version a run uses when none is named: the newest one not rejected."""
    versions = list_versions(conn, workflow_id)
    if not versions:
        raise NotFoundError(f"workflow {workflow_id} is not registered")
    usable = [v for v in versions if v.status != KnowledgeStatus.REJECTED]
    if not usable:
        raise NotFoundError(f"every version of workflow {workflow_id} was rejected")
    return max(usable, key=lambda v: v.version)


def set_status(
    conn: sqlite3.Connection,
    workflow_id: str,
    version: int,
    status: KnowledgeStatus,
    *,
    reason: str | None = None,
) -> WorkflowVersionRecord:
    """Change a version's status; the definition never changes. The reason is kept
    in the version's provenance under ``reviews``."""
    record = get_version(conn, workflow_id, version)
    provenance = dict(record.provenance)
    reviews = list(provenance.get("reviews") or [])
    reviews.append({"status": status.value, "reason": reason, "at": utcnow_iso()})
    provenance["reviews"] = reviews
    conn.execute(
        "UPDATE workflow_versions SET status = ?, provenance_json = ?"
        " WHERE workflow_id = ? AND version = ?",
        (status.value, dumps(provenance), workflow_id, version),
    )
    return get_version(conn, workflow_id, version)


def roll_back(
    conn: sqlite3.Connection, workflow_id: str, *, to: int | None, reason: str
) -> tuple[WorkflowVersionRecord, list[WorkflowVersionRecord]]:
    """Make ``to`` (default: the newest validated version older than the current
    default) the default by rejecting every version after it that is not rejected.
    Nothing is deleted."""
    current = default_version(conn, workflow_id)
    if to is None:
        validated = [
            v
            for v in list_versions(conn, workflow_id)
            if v.status == KnowledgeStatus.VALIDATED and v.version < current.version
        ]
        if not validated:
            raise ValidationError(
                f"workflow {workflow_id} has no validated version before v{current.version};"
                " name one with --to"
            )
        to = max(v.version for v in validated)
    target = get_version(conn, workflow_id, to)
    if target.status == KnowledgeStatus.REJECTED:
        raise ValidationError(f"workflow {workflow_id} v{to} was rejected; pick another version")
    rejected = [
        set_status(
            conn,
            workflow_id,
            v.version,
            KnowledgeStatus.REJECTED,
            reason=f"rolled back to v{to}: {reason}",
        )
        for v in list_versions(conn, workflow_id)
        if v.version > to and v.status != KnowledgeStatus.REJECTED
    ]
    return get_version(conn, workflow_id, to), rejected
