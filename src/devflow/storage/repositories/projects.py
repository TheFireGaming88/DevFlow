from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.models import Project, ProjectProfile
from devflow.errors import NotFoundError, ValidationError
from devflow.storage.db import dumps, loads

MAX_CHECK_ARGS = 100


def _row(row: sqlite3.Row) -> Project:
    data = dict(row)
    raw = data.pop("check_command_json", None)
    data["check_command"] = loads(raw) if raw else None
    profile = data.pop("profile_json", None)
    data["profile"] = ProjectProfile.model_validate(loads(profile)) if profile else None
    return Project(**data)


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


def set_profile(
    conn: sqlite3.Connection, project_id: str, profile: ProjectProfile | None
) -> Project:
    """Store (or clear) what inspection found in the project's files."""
    get(conn, project_id)
    conn.execute(
        "UPDATE projects SET profile_json = ?, updated_at = ? WHERE id = ?",
        (profile.model_dump_json() if profile else None, utcnow_iso(), project_id),
    )
    return get(conn, project_id)


def set_check(
    conn: sqlite3.Connection,
    project_id: str,
    command: list[str] | None,
    *,
    timeout_seconds: int = 600,
) -> Project:
    """Set (or clear, with None) the project's check command."""
    get(conn, project_id)
    if command is not None:
        if not command or not command[0].strip():
            raise ValidationError("the check command needs a program name")
        if len(command) > MAX_CHECK_ARGS:
            raise ValidationError(f"the check command has more than {MAX_CHECK_ARGS} arguments")
    if not 1 <= timeout_seconds <= 24 * 3600:
        raise ValidationError("the check timeout must be between 1 second and 24 hours")
    conn.execute(
        "UPDATE projects SET check_command_json = ?, check_timeout_seconds = ?, updated_at = ?"
        " WHERE id = ?",
        (dumps(command) if command else None, timeout_seconds, utcnow_iso(), project_id),
    )
    return get(conn, project_id)
