"""Installed skills, their versions and the proposals (spec 5.7)."""

from __future__ import annotations

import sqlite3
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.errors import NotFoundError
from devflow.skills.models import InstalledSkill, SkillCandidate, SkillProposal, SkillVersion
from devflow.storage.db import dumps, loads


def _skill(conn: sqlite3.Connection, row: sqlite3.Row) -> InstalledSkill:
    data = dict(row)
    data["enabled"] = bool(data["enabled"])
    versions = conn.execute(
        "SELECT * FROM skill_versions WHERE skill_id = ? ORDER BY version", (row["id"],)
    ).fetchall()
    data["versions"] = [
        SkillVersion(
            version=v["version"],
            commit=v["commit_sha"],
            files=loads(v["files_json"]),
            flags=loads(v["flags_json"]),
            changes=loads(v["changes_json"]),
            fingerprint=v["fingerprint"],
            installed_at=v["installed_at"],
        )
        for v in versions
    ]
    return InstalledSkill(**data)


def get(conn: sqlite3.Connection, skill_id: str) -> InstalledSkill:
    row = conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"skill {skill_id} is not installed")
    return _skill(conn, row)


def find(conn: sqlite3.Connection, project_id: str | None, name: str) -> InstalledSkill | None:
    row = conn.execute(
        "SELECT * FROM skills WHERE project_id IS ? AND name = ?", (project_id, name)
    ).fetchone()
    return _skill(conn, row) if row else None


def list_all(conn: sqlite3.Connection) -> list[InstalledSkill]:
    rows = conn.execute("SELECT * FROM skills ORDER BY name, project_id").fetchall()
    return [_skill(conn, r) for r in rows]


def for_project(conn: sqlite3.Connection, project_id: str | None) -> list[InstalledSkill]:
    """The project's skills and the ones for every project; the project's win by name."""
    rows = conn.execute(
        "SELECT * FROM skills WHERE project_id IS NULL OR project_id = ?"
        " ORDER BY project_id IS NULL, name",
        (project_id,),
    ).fetchall()
    out: dict[str, InstalledSkill] = {}
    for row in rows:
        skill = _skill(conn, row)
        out.setdefault(skill.name, skill)
    return sorted(out.values(), key=lambda s: s.name)


def insert(
    conn: sqlite3.Connection,
    skill_id: str,
    candidate: SkillCandidate,
    *,
    project_id: str | None,
    name: str,
    reason: str | None,
) -> None:
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO skills(id, project_id, name, repo, path, description, license, version,"
        " reason, created_at, updated_at) VALUES (?,?,?,?,?,?,?,1,?,?,?)",
        (
            skill_id,
            project_id,
            name,
            candidate.repo,
            candidate.path,
            candidate.description,
            candidate.license,
            reason,
            now,
            now,
        ),
    )


def add_version(conn: sqlite3.Connection, skill_id: str, version: SkillVersion) -> None:
    data = version.model_dump(mode="json")
    conn.execute(
        "INSERT INTO skill_versions(skill_id, version, commit_sha, files_json, flags_json,"
        " changes_json, fingerprint, installed_at) VALUES (?,?,?,?,?,?,?,?)",
        (
            skill_id,
            version.version,
            version.commit,
            dumps(data["files"]),
            dumps(data["flags"]),
            dumps(data["changes"]),
            version.fingerprint,
            version.installed_at,
        ),
    )


def drop_version(conn: sqlite3.Connection, skill_id: str, version: int) -> None:
    conn.execute(
        "DELETE FROM skill_versions WHERE skill_id = ? AND version = ?", (skill_id, version)
    )


_COLUMNS = ("enabled", "version", "description", "license", "latest_commit", "checked_at", "path")


def update(conn: sqlite3.Connection, skill_id: str, **values: Any) -> None:
    unknown = set(values) - set(_COLUMNS)
    if unknown:  # pragma: no cover - a programming error
        raise ValueError(f"unknown columns: {unknown}")
    sets = ", ".join(f"{k} = ?" for k in values)
    conn.execute(
        f"UPDATE skills SET {sets}, updated_at = ? WHERE id = ?",
        (*values.values(), utcnow_iso(), skill_id),
    )


def note_use(conn: sqlite3.Connection, skill_id: str) -> None:
    conn.execute(
        "UPDATE skills SET uses = uses + 1, last_used_at = ? WHERE id = ?",
        (utcnow_iso(), skill_id),
    )


def delete(conn: sqlite3.Connection, skill_id: str) -> None:
    conn.execute("DELETE FROM skills WHERE id = ?", (skill_id,))


# --- proposals -------------------------------------------------------------------


def _proposal(row: sqlite3.Row) -> SkillProposal:
    data = dict(row)
    data["candidate"] = SkillCandidate(**loads(data.pop("candidate_json")))
    return SkillProposal(**data)


def add_proposal(
    conn: sqlite3.Connection,
    candidate: SkillCandidate,
    *,
    task_id: str | None,
    project_id: str | None,
    reason: str,
    part: str | None,
) -> SkillProposal:
    proposal_id = new_id("skp")
    conn.execute(
        "INSERT INTO skill_proposals(id, task_id, project_id, candidate_json, reason, part,"
        " created_at) VALUES (?,?,?,?,?,?,?)",
        (
            proposal_id,
            task_id,
            project_id,
            dumps(candidate.model_dump(mode="json")),
            reason,
            part,
            utcnow_iso(),
        ),
    )
    return get_proposal(conn, proposal_id)


def get_proposal(conn: sqlite3.Connection, proposal_id: str) -> SkillProposal:
    row = conn.execute("SELECT * FROM skill_proposals WHERE id = ?", (proposal_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"skill proposal {proposal_id} not found")
    return _proposal(row)


def list_proposals(
    conn: sqlite3.Connection, *, state: str | None = None, limit: int = 50
) -> list[SkillProposal]:
    sql, args = "SELECT * FROM skill_proposals", []
    if state is not None:
        sql += " WHERE state = ?"
        args.append(state)
    rows = conn.execute(sql + " ORDER BY created_at DESC LIMIT ?", (*args, limit)).fetchall()
    return [_proposal(r) for r in rows]


def decide_proposal(conn: sqlite3.Connection, proposal_id: str, state: str) -> None:
    conn.execute(
        "UPDATE skill_proposals SET state = ?, decided_at = ? WHERE id = ?",
        (state, utcnow_iso(), proposal_id),
    )


def declined(conn: sqlite3.Connection, project_id: str | None) -> set[tuple[str, str]]:
    """(repo, folder) of what the user already turned down for this project."""
    rows = conn.execute(
        "SELECT candidate_json FROM skill_proposals WHERE state = 'declined' AND project_id IS ?",
        (project_id,),
    ).fetchall()
    found = [loads(r["candidate_json"]) for r in rows]
    return {(str(c["repo"]), str(c["path"])) for c in found}
