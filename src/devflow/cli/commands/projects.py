"""``devflow project ...``"""

from __future__ import annotations

import argparse
import shlex
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.cli.output import emit_json, kv, table
from devflow.context.file_index import refresh as refresh_index
from devflow.domain.models import Project, ProjectCheckDef
from devflow.errors import ValidationError
from devflow.inspection.service import profile_lines, refresh_profile
from devflow.orchestrator.workflow_runner import program_found
from devflow.storage.repositories import project_files as project_files_repo
from devflow.storage.repositories import projects as projects_repo


def register(sub: Any) -> None:
    p = sub.add_parser("project", help="manage projects/workspaces")
    psub = p.add_subparsers(dest="project_command", metavar="<action>", required=True)

    a = psub.add_parser("add", help="register a project")
    a.add_argument("name")
    a.add_argument("--path", help="project root directory (workspace for executions)")
    a.add_argument("--description", default="")
    a.add_argument("--instructions", default="", help="explicit project instructions")
    a.add_argument("--json", action="store_true")
    a.set_defaults(handler=cmd_add)

    ls = psub.add_parser("list", help="list projects")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    sh = psub.add_parser("show", help="show a project")
    sh.add_argument("project", help="project id or name")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(handler=cmd_show)

    ck = psub.add_parser(
        "set-check",
        help="add or replace a command DevFlow runs itself to check work in this project",
        description="Example: devflow project set-check mygame -- python -m pytest -q. "
        "The command runs as an argument list (no shell) in the project folder, with "
        "your permissions; exit code 0 passes. Several checks (for example --name "
        "stylua and --name selene) all run after the work, in the order added.",
    )
    ck.add_argument("project", help="project id or name")
    ck.add_argument("--name", default="check", help="check name (default: check)")
    ck.add_argument("--timeout", type=int, default=600, help="seconds (default 600)")
    ck.add_argument("check_command", nargs="*", help="-- program and arguments")
    ck.set_defaults(handler=cmd_set_check)

    cc = psub.add_parser("clear-check", help="remove one of the project's checks, or all")
    cc.add_argument("project", help="project id or name")
    cc.add_argument("--name", help="the check to remove (default: all of them)")
    cc.set_defaults(handler=cmd_clear_check)

    ins = psub.add_parser(
        "inspect",
        help="read the project's files for conventions and tools (Rojo, StyLua, ...)",
        description="Reads project files only; runs `<tool> --version` for the tools the "
        "project uses. The result goes into the context of runs in the project.",
    )
    ins.add_argument("project", help="project id or name")
    ins.add_argument("--json", action="store_true")
    ins.set_defaults(handler=cmd_inspect)

    fl = psub.add_parser(
        "files",
        help="the project's file index: paths, languages and defined names",
        description="Refreshes the index (only changed files are read; git-ignored files "
        "are left out), then lists the files, or those matching --query the way a "
        "run's context does.",
    )
    fl.add_argument("project", help="project id or name")
    fl.add_argument("--query", help="list the files a request with these words would get")
    fl.add_argument("--limit", type=int, default=50)
    fl.add_argument("--json", action="store_true")
    fl.set_defaults(handler=cmd_files)


def cmd_add(args: argparse.Namespace) -> int:
    root: str | None = None
    if args.path:
        path = Path(args.path).expanduser().resolve()
        if not path.is_dir():
            raise ValidationError(f"project path {path} is not a directory")
        root = str(path)
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        project = projects_repo.create(
            conn,
            args.name,
            root_path=root,
            description=args.description,
            instructions=args.instructions,
        )
    if root:
        project = refresh_profile(ctx.db, project.id)
    if args.json:
        emit_json(project)
    else:
        print(f"project {project.name} registered ({project.id})")
        if project.profile and project.profile.kinds:
            print(f"found: {', '.join(project.profile.kinds)} (see `devflow project show`)")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project = refresh_profile(ctx.db, args.project)
    profile = project.profile
    assert profile is not None
    if args.json:
        emit_json(profile)
        return 0
    print(f"project {project.name}: {', '.join(profile.kinds) or 'nothing recognized'}")
    for line in profile_lines(profile):
        print(line)
    for warning in profile.warnings:
        print(f"note: {warning}")
    for check in profile.suggested_checks:
        print(
            f"suggested check ({check.reason}):\n"
            f"  devflow project set-check {shlex.quote(project.name)} --name {check.name} -- "
            f"{shlex.join(check.command)}"
        )
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.read() as conn:
        items = projects_repo.list_all(conn)
    if args.json:
        emit_json(items)
    else:
        table(["ID", "NAME", "PATH"], [(p.id, p.name, p.root_path or "-") for p in items])
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.read() as conn:
        project = projects_repo.find(conn, args.project)
    if args.json:
        emit_json(project)
    else:
        kv(
            [
                ("id", project.id),
                ("name", project.name),
                ("path", project.root_path or "-"),
                ("description", project.description or "-"),
                ("instructions", project.instructions or "-"),
                ("checks", _checks_text(project) or "-"),
                ("created", project.created_at),
            ]
        )
        if project.profile is not None:
            print(f"\ninspected {project.profile.inspected_at[:16]}:")
            for line in profile_lines(project.profile):
                print(line)
    return 0


def _check_text(check: ProjectCheckDef) -> str:
    return f"{check.name}: `{shlex.join(check.command)}` (timeout {check.timeout_seconds}s)"


def _checks_text(project: Project) -> str:
    return "; ".join(_check_text(c) for c in project.checks)


def cmd_set_check(args: argparse.Namespace) -> int:
    command = list(args.check_command or [])  # argparse drops the `--` separator
    if not command:
        raise ValidationError("give the command after `--`, e.g. -- python -m pytest -q")
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        project = projects_repo.find(conn, args.project)
        project = projects_repo.set_check(
            conn, project.id, command, timeout_seconds=args.timeout, name=args.name
        )
    print(
        f"project {project.name}: after work there, DevFlow runs in the project folder: "
        f"{_checks_text(project)}"
    )
    if not program_found(command, Path(project.root_path) if project.root_path else None):
        print(
            f"note: {command[0]} is not found on this machine; until it is, this check is "
            "skipped and reported as not verified"
        )
    return 0


def cmd_clear_check(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        project = projects_repo.find(conn, args.project)
        project = projects_repo.clear_checks(conn, project.id, args.name)
    left = _checks_text(project)
    removed = f"check {args.name}" if args.name else "checks"
    print(f"project {project.name}: {removed} removed" + (f"; still runs {left}" if left else ""))
    return 0


def cmd_files(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.read() as conn:
        project = projects_repo.find(conn, args.project)
    if not project.root_path:
        raise ValidationError(f"project {project.name} has no path to index")
    stats = refresh_index(
        ctx.db, project.id, Path(project.root_path), max_files=ctx.settings.context.max_index_files
    )
    limit = max(1, min(args.limit, 1000))
    with ctx.db.read() as conn:
        if args.query:
            files = project_files_repo.search(conn, project.id, args.query, limit=limit)
            total = stats.total
        else:
            total, files = project_files_repo.listing(conn, project.id, limit=limit)
    if args.json:
        emit_json(
            {
                "total": total,
                "source": stats.source,
                "truncated": stats.truncated,
                "changes": {
                    "added": stats.added,
                    "updated": stats.updated,
                    "removed": stats.removed,
                },
                "files": [
                    {"path": f.path, "language": f.language, "size": f.size, "symbols": f.symbols}
                    for f in files
                ],
            }
        )
        return 0
    cut = " (limit reached; the rest is not indexed)" if stats.truncated else ""
    print(
        f"project {project.name}: {total} file(s) indexed from {stats.source}{cut}; "
        f"{stats.added} added, {stats.updated} updated, {stats.removed} removed"
    )
    if args.query and not files:
        print("no file matches")
    for f in files:
        kind = f" ({f.language})" if f.language else ""
        names = f": {', '.join(f.symbols[:12])}" if f.symbols else ""
        print(f"  {f.path}{kind}{names}")
    return 0
