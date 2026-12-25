from __future__ import annotations

import re
import sqlite3
from collections.abc import Collection
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import KnowledgeStatus, Scope
from devflow.domain.models import ExperienceRecord
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads
from devflow.storage.fts import match_query

FEEDBACK = "user feedback"  # provenance source of what the user said about a result
FOR_REQUEST = 12  # lessons that one request is given at most
# Words that make no difference between two lessons, and words that turn one around.
_FILLER = {
    *("a", "an", "the", "of", "in", "on", "at", "to", "for", "from", "with", "and", "or", "is"),
    *("are", "be", "it", "its", "this", "that", "by", "as", "when", "use", "using", "used"),
    *("keep", "make", "always", "should", "must", "prefer"),
}
_AGAINST = {"not", "never", "no", "without", "avoid", "don", "dont", "none", "nothing", "cannot"}


def normalize(statement: str) -> str:
    return re.sub(r"[^\w]+", " ", statement.lower()).strip()


def same_lesson(one: str, other: str) -> bool:
    """Whether two statements say the same in slightly other words: one has every telling
    word of the other and little more. One word swapped, such as thin for thick, is another
    lesson, and so is the opposite."""
    first, second = (set(normalize(text).split()) for text in (one, other))
    if bool(first & _AGAINST) != bool(second & _AGAINST):
        return False
    small, big = sorted(({w.rstrip("s") for w in s - _FILLER} for s in (first, second)), key=len)
    return bool(small) and small <= big and len(small) >= 0.75 * len(big)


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


def of_ids(conn: sqlite3.Connection, ids: list[str]) -> list[ExperienceRecord]:
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(f"SELECT * FROM experience_records WHERE id IN ({marks})", ids)
    return [_row(r) for r in rows]


def find_duplicate(
    conn: sqlite3.Connection, statement: str, project_id: str | None
) -> ExperienceRecord | None:
    row = conn.execute(
        "SELECT * FROM experience_records WHERE normalized = ?"
        " AND (project_id IS ? OR scope = 'global') AND status != 'rejected' LIMIT 1",
        (normalize(statement), project_id),
    ).fetchone()
    return _row(row) if row else None


def find_similar(
    conn: sqlite3.Connection, statement: str, project_id: str | None
) -> ExperienceRecord | None:
    """The same or a near identical lesson of this project or of every project, any status."""
    rows = conn.execute(
        "SELECT * FROM experience_records WHERE (project_id IS ? OR scope = 'global')"
        " AND kind != 'failure_pattern' ORDER BY normalized != ?, status = 'rejected',"
        " updated_at DESC",
        (project_id, normalize(statement)),
    )
    return next((_row(r) for r in rows if same_lesson(r["statement"], statement)), None)


def of_task(
    conn: sqlite3.Connection, task_id: str, status: KnowledgeStatus
) -> list[ExperienceRecord]:
    """The lessons a task proposed."""
    rows = conn.execute(
        "SELECT * FROM experience_records WHERE json_extract(provenance_json, '$.task_id') = ?"
        " AND status = ? AND kind != 'failure_pattern'",
        (task_id, status.value),
    )
    return [_row(r) for r in rows]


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


def for_request(
    conn: sqlite3.Connection,
    text: str,
    *,
    project_id: str | None,
    areas: Collection[str] = (),
    styles: Collection[str] = (),
    limit: int = FOR_REQUEST,
) -> list[ExperienceRecord]:
    """The validated lessons to hold this request's result against, most telling first: what
    the user said before what work showed, then this style, this area, matching words."""
    if limit <= 0:
        return []
    said = [r.id for r in search_validated(conn, text, project_id=project_id, limit=limit)]
    rows = conn.execute(
        "SELECT * FROM experience_records WHERE status = 'validated' AND kind != 'failure_pattern'"
        " AND ((project_id IS ? AND scope IN ('project', 'task')) OR scope IN ('global', 'domain'))"
        " ORDER BY updated_at DESC LIMIT 1000",
        (project_id,),
    )
    ranked = []
    for age, record in enumerate(_row(r) for r in rows):
        tags = record.provenance
        of_style, of_area = set(tags.get("styles") or []), set(tags.get("areas") or [])
        by_user = tags.get("source") == FEEDBACK
        here = bool(of_style & set(styles)), bool(of_area & set(areas))
        everywhere = by_user and not of_style and not of_area
        if not (any(here) or everywhere or record.id in said):
            continue
        place = said.index(record.id) if record.id in said else limit
        another = bool(of_style) and not here[0]
        ranked.append(((not by_user, not here[0], another, not here[1], place, age), record))
    ranked.sort(key=lambda pair: pair[0])
    found = [record for _, record in ranked[:limit]]
    return found or recent_validated(conn, project_id=project_id, limit=min(3, limit))
