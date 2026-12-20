"""``devflow runtimes ...`` and ``devflow run``."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.cli.live import EventPrinter, print_summary
from devflow.cli.output import emit_json, kv, table
from devflow.runtimes import model_catalog
from devflow.runtimes.base import CancelToken
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI


def register(sub: Any) -> None:
    p = sub.add_parser("runtimes", help="list execution runtimes and model options")
    rsub = p.add_subparsers(dest="runtimes_command", metavar="<action>", required=True)

    ls = rsub.add_parser("list", help="probe configured runtimes")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    sh = rsub.add_parser("show", help="show one runtime's status and capabilities")
    sh.add_argument("name")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(handler=cmd_show)

    m = rsub.add_parser("models", help="Claude Code model aliases and effort levels")
    m.add_argument("--json", action="store_true")
    m.set_defaults(handler=cmd_models)

    r = sub.add_parser("run", help="submit a request and run it on a runtime now")
    r.add_argument("request", help="what you want, in plain language")
    r.add_argument("--project", help="project id or name (its path becomes the working dir)")
    r.add_argument("--runtime", default=CLAUDE_CLI, help=f"runtime name (default {CLAUDE_CLI})")
    r.add_argument("--model", help="model alias or id (see `devflow runtimes models`)")
    r.add_argument("--effort", choices=model_catalog.EFFORT_LEVELS)
    r.add_argument("--cwd", help="working directory for the runtime")
    r.add_argument("--timeout", type=int, help="seconds before the run is interrupted")
    r.add_argument("--quiet", action="store_true", help="print only the final result")
    r.set_defaults(handler=cmd_run)


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    statuses = ctx.runtimes.statuses()
    if args.json:
        emit_json(statuses)
        return 0
    table(
        ["NAME", "AVAILABLE", "VERSION", "STREAMING", "DETAIL"],
        [
            (
                s.name,
                "yes" if s.available else "no",
                s.version or "-",
                "yes" if s.capabilities.streaming else "no",
                s.detail,
            )
            for s in statuses
        ],
    )
    for s in statuses:
        for warning in s.warnings:
            print(f"warning ({s.name}): {warning}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    status = ctx.runtimes.get(args.name).describe()
    if args.json:
        emit_json(status)
        return 0
    caps = status.capabilities
    kv(
        [
            ("name", status.name),
            ("kind", status.kind),
            ("available", "yes" if status.available else "no"),
            ("detail", status.detail),
            ("version", status.version or "-"),
            ("auth", ", ".join(f"{k}={v}" for k, v in status.auth.items()) or "-"),
            ("streaming", caps.streaming),
            ("model selection", caps.model_selection),
            ("effort selection", caps.effort_selection),
            ("structured output", caps.structured_output),
            ("approvals", caps.approvals),
            ("resume", caps.resume),
            ("cancel", caps.cancel),
            ("results", caps.result_retrieval),
            ("billing", caps.billing),
        ]
    )
    for note in caps.notes:
        print(f"note: {note}")
    for warning in status.warnings:
        print(f"warning: {warning}")
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    rows = [
        (alias, ", ".join(model_catalog.lookup(alias).effort_levels or ()), desc)
        for alias, desc in model_catalog.ALIASES.items()
    ]
    if args.json:
        emit_json(
            {
                "source": model_catalog.CATALOG_SOURCE,
                "date": model_catalog.CATALOG_DATE,
                "aliases": [
                    {"alias": a, "effort": e.split(", "), "meaning": d} for a, e, d in rows
                ],
            }
        )
        return 0
    table(["ALIAS", "EFFORT LEVELS", "MEANING"], rows)
    print(
        f"\nsource: {model_catalog.CATALOG_SOURCE} (as of {model_catalog.CATALOG_DATE}). Full "
        "model ids are accepted too; DevFlow checks the reported model after each run."
    )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    ctx.runner.check_options(args.runtime, model=args.model, effort=args.effort, cwd=cwd)
    task = ctx.tasks.submit(
        args.request,
        project=args.project,
        runtime=args.runtime,
        model=args.model,
        effort=args.effort,
    )
    printer = None if args.quiet else EventPrinter()
    if not args.quiet:
        print(f"task {task.id} submitted; running on {args.runtime} (Ctrl+C cancels)")
    summary = ctx.runner.run_task(
        task.id,
        runtime=args.runtime,
        model=args.model,
        effort=args.effort,
        cwd=cwd,
        on_event=printer,
        cancel=CancelToken(),
        timeout_seconds=args.timeout,
    )
    return print_summary(summary, printer)
