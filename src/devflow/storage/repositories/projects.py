from __future__ import annotations

import sqlite3

from pydantic import ValidationError as PydanticValidationError

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.models import Project, ProjectCheckDef, ProjectProfile
from devflow.errors import NotFoundError, ValidationError
from devflow.storage.db import dumps, loads

MAX_CHECK_ARGS = 100
MAX_CHECKS = 10
DEFAULT_CHECK = "check"


def _row(row: sqlite3.Row) -> Project:
    data = dict(row)
    data.pop("check_command_json", None)  # moved to checks_json (migration 0009)
    data.pop("check_timeout_seconds", None)
    raw = data.pop("checks_json", None)
    data["checks"] = [ProjectCheckDef.model_validate(c) for c in loads(raw)] if raw else []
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


def update(
    conn: sqlite3.Connection,
    project_id: str,
    *,
    name: str | None = None,
    root_path: str | None = None,
    instructions: str | None = None,
) -> Project:
    """Change what the user wrote about the project; None leaves a value as it is."""
    current = get(conn, project_id)
    try:
        conn.execute(
            "UPDATE projects SET name = ?, root_path = ?, instructions = ?, updated_at = ?"
            " WHERE id = ?",
            (
                current.name if name is None else name,
                current.root_path if root_path is None else root_path,
                current.instructions if instructions is None else instructions,
                utcnow_iso(),
                project_id,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ValidationError(f"a project named {name!r} already exists") from exc
    return get(conn, project_id)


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
    command: list[str],
    *,
    timeout_seconds: int = 600,
    name: str = DEFAULT_CHECK,
) -> Project:
    """Add the named check, or replace it in place if the project has it."""
    project = get(conn, project_id)
    if not command or not command[0].strip():
        raise ValidationError("the check command needs a program name")
    if len(command) > MAX_CHECK_ARGS:
        raise ValidationError(f"the check command has more than {MAX_CHECK_ARGS} arguments")
    if not 1 <= timeout_seconds <= 24 * 3600:
        raise ValidationError("the check timeout must be between 1 second and 24 hours")
    try:
        check = ProjectCheckDef(name=name, command=command, timeout_seconds=timeout_seconds)
    except PydanticValidationError as exc:
        raise ValidationError(
            f"check name {name!r}: use lowercase letters, digits and _ (start with a letter)"
        ) from exc
    checks = list(project.checks)
    names = [c.name for c in checks]
    if name in names:
        checks[names.index(name)] = check
    elif len(checks) >= MAX_CHECKS:
        raise ValidationError(f"a project has at most {MAX_CHECKS} checks")
    else:
        checks.append(check)
    return _store_checks(conn, project_id, checks)


def clear_checks(conn: sqlite3.Connection, project_id: str, name: str | None = None) -> Project:
    """Remove the named check, or all of them."""
    project = get(conn, project_id)
    if name is not None and name not in [c.name for c in project.checks]:
        raise NotFoundError(f"project {project.name} has no check named {name!r}")
    kept = [c for c in project.checks if name is not None and c.name != name]
    return _store_checks(conn, project_id, kept)


def _store_checks(
    conn: sqlite3.Connection, project_id: str, checks: list[ProjectCheckDef]
) -> Project:
    conn.execute(
        "UPDATE projects SET checks_json = ?, updated_at = ? WHERE id = ?",
        (
            dumps([c.model_dump() for c in checks]) if checks else None,
            utcnow_iso(),
            project_id,
        ),
    )
    return get(conn, project_id)
