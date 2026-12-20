"""Research bundles and sources (spec 5.3)."""

from __future__ import annotations

import sqlite3

from devflow.domain.models import ResearchBundle, ResearchFinding, ResearchSource
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads
from devflow.storage.fts import match_query


def insert(conn: sqlite3.Connection, bundle: ResearchBundle) -> ResearchBundle:
    conn.execute(
        "INSERT INTO research_bundles(id, task_id, project_id, session_id, question, summary,"
        " findings_json, version_notes_json, open_questions_json, warnings_json, runtime,"
        " model, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            bundle.id,
            bundle.task_id,
            bundle.project_id,
            bundle.session_id,
            bundle.question,
            bundle.summary,
            dumps([f.model_dump(mode="json") for f in bundle.findings]),
            dumps(bundle.version_notes),
            dumps(bundle.open_questions),
            dumps(bundle.warnings),
            bundle.runtime,
            bundle.model,
            bundle.created_at,
        ),
    )
    conn.execute(
        "INSERT INTO research_fts(bundle_id, project_id, text) VALUES (?,?,?)",
        (
            bundle.id,
            bundle.project_id,
            " ".join([bundle.question, bundle.summary, *[f.statement for f in bundle.findings]]),
        ),
    )
    for source in bundle.sources:
        conn.execute(
            "INSERT INTO research_sources(id, bundle_id, project_id, position, url, title,"
            " kind, excerpt, fetched, http_status, in_search_results, retrieved_at,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                source.id,
                bundle.id,
                source.project_id,
                source.position,
                source.url,
                source.title,
                source.kind,
                source.excerpt,
                int(source.fetched),
                source.http_status,
                int(source.in_search_results),
                source.retrieved_at,
                source.created_at,
            ),
        )
    return get(conn, bundle.id)


def _source(row: sqlite3.Row) -> ResearchSource:
    data = dict(row)
    data["fetched"] = bool(data["fetched"])
    data["in_search_results"] = bool(data["in_search_results"])
    return ResearchSource(**data)


def _bundle(conn: sqlite3.Connection, row: sqlite3.Row) -> ResearchBundle:
    data = dict(row)
    sources = conn.execute(
        "SELECT * FROM research_sources WHERE bundle_id = ? ORDER BY position", (data["id"],)
    )
    return ResearchBundle(
        id=data["id"],
        task_id=data["task_id"],
        project_id=data["project_id"],
        session_id=data["session_id"],
        question=data["question"],
        summary=data["summary"],
        findings=[ResearchFinding(**f) for f in loads(data["findings_json"]) or []],
        sources=[_source(r) for r in sources],
        version_notes=loads(data["version_notes_json"]) or [],
        open_questions=loads(data["open_questions_json"]) or [],
        warnings=loads(data["warnings_json"]) or [],
        runtime=data["runtime"],
        model=data["model"],
        created_at=data["created_at"],
    )


def get(conn: sqlite3.Connection, bundle_id: str) -> ResearchBundle:
    row = conn.execute("SELECT * FROM research_bundles WHERE id = ?", (bundle_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"research bundle {bundle_id} not found")
    return _bundle(conn, row)


def list_for_task(conn: sqlite3.Connection, task_id: str) -> list[ResearchBundle]:
    rows = conn.execute(
        "SELECT * FROM research_bundles WHERE task_id = ? ORDER BY created_at, rowid", (task_id,)
    ).fetchall()
    return [_bundle(conn, r) for r in rows]


def list_sources(
    conn: sqlite3.Connection,
    *,
    project_id: str | None = None,
    url_contains: str | None = None,
    limit: int = 100,
) -> list[ResearchSource]:
    sql = "SELECT * FROM research_sources WHERE 1=1"
    params: list[object] = []
    if project_id:
        sql += " AND project_id = ?"
        params.append(project_id)
    if url_contains:
        sql += " AND instr(lower(url), lower(?)) > 0"
        params.append(url_contains)
    sql += " ORDER BY created_at DESC, position LIMIT ?"
    params.append(limit)
    return [_source(r) for r in conn.execute(sql, params)]


def search(
    conn: sqlite3.Connection,
    text: str,
    *,
    project_id: str,
    exclude_task_id: str | None = None,
    limit: int = 2,
) -> list[ResearchBundle]:
    """Earlier bundles of this project relevant to ``text`` (never other projects')."""
    query = match_query(text)
    if query is None or limit <= 0:
        return []
    rows = conn.execute(
        "SELECT f.bundle_id FROM research_fts f JOIN research_bundles b ON b.id = f.bundle_id"
        " WHERE research_fts MATCH ? AND f.project_id = ? AND b.task_id IS NOT ?"
        " ORDER BY bm25(research_fts) LIMIT ?",
        (query, project_id, exclude_task_id, limit),
    )
    return [get(conn, r["bundle_id"]) for r in rows]
