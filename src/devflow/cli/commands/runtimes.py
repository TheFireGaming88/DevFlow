"""``devflow runtimes ...`` and ``devflow run``."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.cli.answering import answer_here
from devflow.cli.commands.research import research_brief
from devflow.cli.live import (
    EXIT_AWAITING_INPUT,
    EXIT_CANCELLED,
    EventPrinter,
    print_summary,
    report_interpretation,
)
from devflow.cli.output import emit_json, kv, table
from devflow.cli.plan import add_plan_flags, run_plan
from devflow.domain.enums import TaskState
from devflow.errors import DevFlowError, ValidationError
from devflow.orchestrator.planner import PlanOptions, escalation_of, record_options, wants_plan
from devflow.orchestrator.review import REVIEW_HINT, request_review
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
    r.add_argument(
        "--after",
        action="append",
        default=[],
        metavar="TASK",
        help="start only once this task has completed (repeatable)",
    )
    r.add_argument(
        "--plan",
        action="store_true",
        help="interpret the request into a brief first; stop to ask if anything blocks it",
    )
    add_plan_flags(r)
    scope = r.add_mutually_exclusive_group()
    scope.add_argument(
        "--mcp",
        action="append",
        metavar="NAME",
        help="pass only this approved MCP server of the project (repeatable)",
    )
    scope.add_argument("--no-mcp", action="store_true", help="pass no MCP servers to this task")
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
    answer_here(ctx)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    if not args.plan and (args.stepwise or args.review):
        raise ValidationError("--stepwise and --review need --plan")
    ctx.runner.check_options(args.runtime, model=args.model, effort=args.effort, cwd=cwd)
    chosen = args.mcp or ([] if args.no_mcp else None)
    if chosen is not None:
        ctx.capabilities.check_scope(args.project, chosen)
    task = ctx.tasks.submit(
        args.request,
        project=args.project,
        runtime=args.runtime,
        model=args.model,
        effort=args.effort,
        after=args.after,
    )
    if chosen is not None:
        ctx.capabilities.set_task_scope(task.id, task.project_id, chosen)
    printer = None if args.quiet else EventPrinter()
    planning = ctx.settings.planning
    options = PlanOptions(
        stepwise=planning.stepwise if args.stepwise is None else args.stepwise,
        review=planning.review if args.review is None else args.review,
    )
    if args.plan:
        record_options(ctx.tasks, task.id, options)
        settings = ctx.settings.interpretation
        if not args.quiet:
            print(f"task {task.id} submitted; interpreting on {settings.runtime}")
        try:
            interpreted = ctx.runner.interpret_task(
                task.id,
                runtime=settings.runtime,
                model=settings.model,
                effort=settings.effort,
                cancel=CancelToken(),
                timeout_seconds=settings.timeout_seconds,
                cwd=cwd,
            )
        except DevFlowError as exc:
            if ctx.tasks.get(task.id).state != TaskState.RECEIVED:
                raise
            print(f"could not plan first: {exc}; running the request as written")
        else:
            if not research_brief(ctx, task.id, cwd=cwd, printer=printer, quiet=args.quiet):
                return EXIT_CANCELLED
            brief = interpreted.brief
            if brief is not None and brief.blocking_questions:
                ctx.tasks.mark_awaiting_input(task.id, brief.blocking_questions)
                report_interpretation(interpreted)
                print(f'\nanswer with `devflow task answer {task.id} "..."`')
                return EXIT_AWAITING_INPUT
            if not args.quiet or (brief is not None and options.review):
                report_interpretation(interpreted)
            if interpreted.task.state == TaskState.CANCELLED:
                return EXIT_CANCELLED
            if brief is not None and options.review:
                text = request_review(
                    ctx.db,
                    ctx.tasks,
                    task.id,
                    fix_cycles=planning.fix_cycles,
                    with_brief=False,
                    escalate=escalation_of(planning),
                )
                print(f"\n{text}")
                print(REVIEW_HINT.format(task_id=task.id))
                return EXIT_AWAITING_INPUT
            if brief is not None:
                decision = ctx.runner.route_task(
                    task.id, runtime=args.runtime, model=args.model, effort=args.effort
                )
                args.model, args.effort = decision.model, decision.effort
                if decision.rule and not args.quiet:
                    print(f"routing: {'; '.join(decision.reasons)}")
    if not args.quiet:
        done = "planned" if args.plan else "submitted"
        print(f"task {task.id} {done}; running on {args.runtime} (Ctrl+C cancels)")
    if wants_plan(ctx.db, ctx.tasks, task.id):
        code = run_plan(
            ctx,
            task.id,
            runtime=args.runtime,
            model=args.model,
            effort=args.effort,
            cwd=cwd,
            timeout_seconds=args.timeout,
            printer=printer,
            quiet=args.quiet,
        )
        if code is not None:
            return code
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
