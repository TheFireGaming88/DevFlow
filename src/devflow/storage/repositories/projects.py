from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.models import Project
from devflow.errors import NotFoundError, ValidationError


def _row(row: sqlite3.Row) -> Project:
    return Project(**dict(row))


def create(
    conn: sqlite3.Connection,
    name: str,
    root_path: str | None = None,
    description: str = "",
    instructions: str = "",
) -> Project:
    if conn.execute("SELECT 1 FROM projects WHERE name = ?", (name,)).fetchone():
        raise ValidationError(f"a project named {name!r} already exists")
    now = utcnow_iso()
    project = Project(
        id=new_id("prj"),
        name=name,
        root_path=root_path,
        description=description,
        instructions=instructions,
        created_at=now,
        updated_at=now,
    )
    conn.execute(
        "INSERT INTO projects(id, name, root_path, description, instructions, created_at,"
        " updated_at) VALUES (?,?,?,?,?,?,?)",
        (
            project.id,
            project.name,
            project.root_path,
            project.description,
            project.instructions,
            project.created_at,
            project.updated_at,
        ),
    )
    return project


def get(conn: sqlite3.Connection, project_id: str) -> Project:
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"project {project_id} not found")
    return _row(row)


def find(conn: sqlite3.Connection, ref: str) -> Project:
    """Look up a project by id or exact name."""
    row = conn.execute("SELECT * FROM projects WHERE id = ? OR name = ?", (ref, ref)).fetchone()
    if row is None:
        raise NotFoundError(f"project {ref!r} not found")
    return _row(row)


def list_all(conn: sqlite3.Connection) -> list[Project]:
    return [_row(r) for r in conn.execute("SELECT * FROM projects ORDER BY name")]


def update_instructions(conn: sqlite3.Connection, project_id: str, instructions: str) -> Project:
    get(conn, project_id)
    conn.execute(
        "UPDATE projects SET instructions = ?, updated_at = ? WHERE id = ?",
        (instructions, utcnow_iso(), project_id),
    )
    return get(conn, project_id)
