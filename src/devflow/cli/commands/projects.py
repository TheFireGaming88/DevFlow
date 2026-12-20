"""``devflow project ...``"""

from __future__ import annotations

import argparse
import shlex
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.cli.output import emit_json, kv, table
from devflow.errors import ValidationError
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
        help="set the command DevFlow runs itself to check work in this project",
        description="Example: devflow project set-check mygame -- python -m pytest -q. "
        "The command runs as an argument list (no shell) in the project folder, with "
        "your permissions; exit code 0 passes.",
    )
    ck.add_argument("project", help="project id or name")
    ck.add_argument("--timeout", type=int, default=600, help="seconds (default 600)")
    ck.add_argument("check_command", nargs="*", help="-- program and arguments")
    ck.set_defaults(handler=cmd_set_check)

    cc = psub.add_parser("clear-check", help="remove the project's check command")
    cc.add_argument("project", help="project id or name")
    cc.set_defaults(handler=cmd_clear_check)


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
    if args.json:
        emit_json(project)
    else:
        print(f"project {project.name} registered ({project.id})")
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
                ("check", _check_text(project.check_command, project.check_timeout_seconds)),
                ("created", project.created_at),
            ]
        )
    return 0


def _check_text(command: list[str] | None, timeout: int) -> str:
    return f"`{shlex.join(command)}` (timeout {timeout}s)" if command else "-"


def cmd_set_check(args: argparse.Namespace) -> int:
    command = list(args.check_command or [])  # argparse drops the `--` separator
    if not command:
        raise ValidationError("give the command after `--`, e.g. -- python -m pytest -q")
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        project = projects_repo.find(conn, args.project)
        project = projects_repo.set_check(conn, project.id, command, timeout_seconds=args.timeout)
    print(
        f"project {project.name}: DevFlow will run "
        f"{_check_text(project.check_command, project.check_timeout_seconds)} "
        "in the project folder after work there"
    )
    return 0


def cmd_clear_check(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        project = projects_repo.find(conn, args.project)
        projects_repo.set_check(conn, project.id, None)
    print(f"project {project.name}: check removed")
    return 0
