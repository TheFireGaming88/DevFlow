"""The project file index (CTX-004): paths, sizes, languages and defined names."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from devflow.storage.db import dumps, loads
from devflow.storage.fts import match_query


@dataclass(frozen=True)
class IndexedFile:
    path: str
    size: int
    mtime_ns: int
    language: str | None = None
    symbols: list[str] = field(default_factory=list)


def stored(conn: sqlite3.Connection, project_id: str) -> dict[str, tuple[int, int, int]]:
    """path -> (row id, size, mtime_ns) for every indexed file of the project."""
    rows = conn.execute(
        "SELECT id, path, size, mtime_ns FROM project_files WHERE project_id = ?", (project_id,)
    )
    return {r["path"]: (r["id"], r["size"], r["mtime_ns"]) for r in rows}


def put(
    conn: sqlite3.Connection, project_id: str, item: IndexedFile, terms: str, indexed_at: str
) -> None:
    """Insert or replace one file and its keyword terms."""
    conn.execute(
        "DELETE FROM project_files WHERE project_id = ? AND path = ?", (project_id, item.path)
    )
    cur = conn.execute(
        "INSERT INTO project_files"
        " (project_id, path, size, mtime_ns, language, symbols_json, indexed_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            item.path,
            item.size,
            item.mtime_ns,
            item.language,
            dumps(item.symbols),
            indexed_at,
        ),
    )
    conn.execute(
        "INSERT INTO project_files_fts(rowid, terms) VALUES (?, ?)", (cur.lastrowid, terms)
    )


def remove(conn: sqlite3.Connection, project_id: str, paths: list[str]) -> None:
    conn.executemany(
        "DELETE FROM project_files WHERE project_id = ? AND path = ?",
        [(project_id, p) for p in paths],
    )


def _row(r: sqlite3.Row) -> IndexedFile:
    return IndexedFile(r["path"], r["size"], r["mtime_ns"], r["language"], loads(r["symbols_json"]))


def search(
    conn: sqlite3.Connection, project_id: str, text: str, *, limit: int = 8
) -> list[IndexedFile]:
    """Files of this project whose path words or defined names match ``text``."""
    query = match_query(text)
    if query is None or limit <= 0:
        return []
    rows = conn.execute(
        "SELECT f.* FROM project_files_fts JOIN project_files f ON f.id = project_files_fts.rowid"
        " WHERE project_files_fts MATCH ? AND f.project_id = ?"
        " ORDER BY bm25(project_files_fts), f.path LIMIT ?",
        (query, project_id, limit),
    )
    return [_row(r) for r in rows]


def listing(
    conn: sqlite3.Connection, project_id: str, *, limit: int = 200
) -> tuple[int, list[IndexedFile]]:
    """How many files are indexed, and the first ``limit`` of them by path."""
    total = conn.execute(
        "SELECT COUNT(*) FROM project_files WHERE project_id = ?", (project_id,)
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT * FROM project_files WHERE project_id = ? ORDER BY path LIMIT ?",
        (project_id, limit),
    )
    return int(total), [_row(r) for r in rows]
