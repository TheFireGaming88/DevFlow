from __future__ import annotations

import re
import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import KnowledgeStatus, Scope
from devflow.domain.models import ExperienceRecord
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads
from devflow.storage.fts import match_query


def normalize(statement: str) -> str:
    return re.sub(r"[^\w]+", " ", statement.lower()).strip()


def _row(row: sqlite3.Row) -> ExperienceRecord:
    data = dict(row)
    data.pop("normalized")
    return ExperienceRecord(
        **{k: v for k, v in data.items() if k not in {"evidence_json", "provenance_json"}},
        evidence=loads(data["evidence_json"]) or [],
        provenance=loads(data["provenance_json"]) or {},
    )


def create(
    conn: sqlite3.Connection,
    *,
    project_id: str | None,
    scope: Scope,
    kind: str,
    statement: str,
    evidence: list[str],
    confidence: float,
    provenance: dict[str, Any],
    status: KnowledgeStatus = KnowledgeStatus.CANDIDATE,
) -> ExperienceRecord:
    now = utcnow_iso()
    record = ExperienceRecord(
        id=new_id("exp"),
        project_id=project_id,
        scope=scope,
        status=status,
        kind=kind,
        statement=statement,
        evidence=evidence,
        confidence=confidence,
        provenance=provenance,
        created_at=now,
        updated_at=now,
    )
    conn.execute(
        "INSERT INTO experience_records(id, project_id, scope, status, kind, statement,"
        " normalized, evidence_json, confidence, provenance_json, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            record.id,
            record.project_id,
            record.scope.value,
            record.status.value,
            record.kind,
            record.statement,
            normalize(record.statement),
            dumps(record.evidence),
            record.confidence,
            dumps(record.provenance),
            record.created_at,
            record.updated_at,
        ),
    )
    conn.execute(
        "INSERT INTO experience_fts(record_id, statement) VALUES (?, ?)",
        (record.id, record.statement),
    )
    return record


def get(conn: sqlite3.Connection, record_id: str) -> ExperienceRecord:
    row = conn.execute("SELECT * FROM experience_records WHERE id = ?", (record_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"experience record {record_id} not found")
    return _row(row)


def find_duplicate(
    conn: sqlite3.Connection, statement: str, project_id: str | None
) -> ExperienceRecord | None:
    row = conn.execute(
        "SELECT * FROM experience_records WHERE normalized = ?"
        " AND (project_id IS ? OR scope = 'global') AND status != 'rejected' LIMIT 1",
        (normalize(statement), project_id),
    ).fetchone()
    return _row(row) if row else None


def list_records(
    conn: sqlite3.Connection,
    *,
    status: KnowledgeStatus | None = None,
    project_id: str | None = None,
    limit: int = 200,
) -> list[ExperienceRecord]:
    sql = "SELECT * FROM experience_records WHERE 1=1"
    params: list[Any] = []
    if status:
        sql += " AND status = ?"
        params.append(status.value)
    if project_id:
        sql += " AND project_id = ?"
        params.append(project_id)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    return [_row(r) for r in conn.execute(sql, params)]


def update_status(
    conn: sqlite3.Connection,
    record_id: str,
    status: KnowledgeStatus,
    *,
    scope: Scope | None = None,
    confidence: float | None = None,
    reason: str | None = None,
    provenance_update: dict[str, Any] | None = None,
) -> ExperienceRecord:
    current = get(conn, record_id)
    provenance = {**current.provenance, **(provenance_update or {})}
    conn.execute(
        "UPDATE experience_records SET status = ?, scope = ?, confidence = ?,"
        " invalidated_reason = COALESCE(?, invalidated_reason), provenance_json = ?,"
        " updated_at = ? WHERE id = ?",
        (
            status.value,
            (scope or current.scope).value,
            current.confidence if confidence is None else confidence,
            reason,
            dumps(provenance),
            utcnow_iso(),
            record_id,
        ),
    )
    return get(conn, record_id)


def find_by_pattern(
    conn: sqlite3.Connection, project_id: str, command: str, key: str
) -> ExperienceRecord | None:
    """The failure-pattern record of a project for one check and failure key, any status."""
    row = conn.execute(
        "SELECT * FROM experience_records WHERE kind = 'failure_pattern' AND project_id = ?"
        " AND json_extract(provenance_json, '$.command') = ?"
        " AND json_extract(provenance_json, '$.pattern_key') = ?"
        " ORDER BY created_at DESC LIMIT 1",
        (project_id, command, key),
    ).fetchone()
    return _row(row) if row else None


def validated_patterns(
    conn: sqlite3.Connection, project_id: str, commands: list[str]
) -> list[ExperienceRecord]:
    """Validated failure patterns of a project for the given check commands."""
    if not commands:
        return []
    marks = ",".join("?" for _ in commands)
    rows = conn.execute(
        "SELECT * FROM experience_records WHERE kind = 'failure_pattern'"
        " AND status = 'validated' AND project_id = ?"
        f" AND json_extract(provenance_json, '$.command') IN ({marks})"
        " ORDER BY updated_at DESC",
        (project_id, *commands),
    )
    return [_row(r) for r in rows]


def revise(
    conn: sqlite3.Connection,
    record_id: str,
    *,
    statement: str | None = None,
    evidence: list[str] | None = None,
    confidence: float | None = None,
    provenance_update: dict[str, Any] | None = None,
) -> ExperienceRecord:
    """Change a record's text, evidence or confidence; the status stays as it is."""
    current = get(conn, record_id)
    text = current.statement if statement is None else statement
    conn.execute(
        "UPDATE experience_records SET statement = ?, normalized = ?, evidence_json = ?,"
        " confidence = ?, provenance_json = ?, updated_at = ? WHERE id = ?",
        (
            text,
            normalize(text),
            dumps(current.evidence if evidence is None else evidence),
            current.confidence if confidence is None else confidence,
            dumps({**current.provenance, **(provenance_update or {})}),
            utcnow_iso(),
            record_id,
        ),
    )
    if statement is not None and statement != current.statement:
        conn.execute("DELETE FROM experience_fts WHERE record_id = ?", (record_id,))
        conn.execute(
            "INSERT INTO experience_fts(record_id, statement) VALUES (?, ?)", (record_id, text)
        )
    return get(conn, record_id)


def search_validated(
    conn: sqlite3.Connection, text: str, *, project_id: str | None, limit: int
) -> list[ExperienceRecord]:
    """Validated records relevant to ``text``: this project's, plus global ones.

    Records of other projects never appear (spec 10.3). Failure patterns are left out:
    they are about a check, and the workflow prompt that lists the check shows them.
    """
    query = match_query(text)
    if query is None or limit <= 0:
        return []
    rows = conn.execute(
        "SELECT e.* FROM experience_fts f JOIN experience_records e ON e.id = f.record_id"
        " WHERE experience_fts MATCH ? AND e.status = 'validated' AND e.kind != 'failure_pattern'"
        " AND ((e.project_id IS ? AND e.scope IN ('project', 'task')) OR e.scope IN"
        " ('global', 'domain')) ORDER BY bm25(experience_fts) LIMIT ?",
        (query, project_id, limit),
    )
    return [_row(r) for r in rows]


def recent_validated(
    conn: sqlite3.Connection, *, project_id: str | None, limit: int
) -> list[ExperienceRecord]:
    if limit <= 0:
        return []
    rows = conn.execute(
        "SELECT * FROM experience_records WHERE status = 'validated' AND project_id IS ?"
        " AND kind != 'failure_pattern' ORDER BY updated_at DESC LIMIT ?",
        (project_id, limit),
    )
    return [_row(r) for r in rows]
