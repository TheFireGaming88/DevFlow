"""``devflow research ...``: cited research bundles (spec 5.3, INT-004)."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import AppContext, open_app
from devflow.cli.live import EXIT_CANCELLED, EXIT_COMPLETED, EXIT_FAILED, EventPrinter
from devflow.cli.output import emit_json, table
from devflow.domain.enums import TaskState
from devflow.domain.models import ResearchBundle
from devflow.errors import DevFlowError
from devflow.research.bundle import research_message
from devflow.runtimes.base import CancelToken


def register(sub: Any) -> None:
    p = sub.add_parser("research", help="research a question with cited, fetched sources")
    rsub = p.add_subparsers(dest="research_command", metavar="<action>", required=True)

    a = rsub.add_parser("ask", help="research a question now; the bundle is the task's outcome")
    a.add_argument("question")
    a.add_argument("--project", help="project id or name")
    a.add_argument("--cwd", help="working directory for the research call")
    a.add_argument("--quiet", action="store_true", help="print only the result")
    a.add_argument("--json", action="store_true", help="print the bundle as JSON")
    a.set_defaults(handler=cmd_ask)

    sh = rsub.add_parser("show", help="show a task's research bundles")
    sh.add_argument("task_id")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(handler=cmd_show)

    so = rsub.add_parser("sources", help="list sources that research has cited")
    so.add_argument("--project", help="project id or name")
    so.add_argument("--url", help="only sources whose URL contains this text")
    so.add_argument("--limit", type=int, default=50)
    so.add_argument("--json", action="store_true")
    so.set_defaults(handler=cmd_sources)


def cmd_ask(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    printer = None if args.quiet or args.json else EventPrinter()
    settings = ctx.research.settings
    if printer is not None:
        print(f"researching on {settings.runtime} (Ctrl+C cancels)")
    summary = ctx.research.ask(
        args.question, project=args.project, cwd=cwd, on_event=printer, cancel=CancelToken()
    )
    bundle = summary.run.bundle if summary.run else None
    if args.json:
        emit_json(
            {
                "task": summary.task.model_dump(mode="json"),
                "bundle": bundle.model_dump(mode="json") if bundle else None,
                "outcome": summary.outcome.model_dump(mode="json") if summary.outcome else None,
                "warnings": summary.run.warnings if summary.run else [],
            }
        )
    elif bundle is not None:
        print()
        print_bundle(bundle)
        print(f"\ntask {summary.task.id} {summary.task.state.value}")
    else:
        reasons = "; ".join(summary.run.warnings) if summary.run else "no result"
        print(f"task {summary.task.id} {summary.task.state.value}: {reasons}")
    if summary.task.state == TaskState.CANCELLED:
        return EXIT_CANCELLED
    return EXIT_COMPLETED if summary.task.state == TaskState.COMPLETED else EXIT_FAILED


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    task = ctx.tasks.get(args.task_id)
    bundles = ctx.research.bundles(task.id)
    if args.json:
        emit_json(bundles)
        return 0
    if not bundles:
        print(f"task {task.id} has no research")
        return 0
    for i, bundle in enumerate(bundles):
        if i:
            print("\n" + "-" * 40 + "\n")
        print_bundle(bundle)
    return 0


def cmd_sources(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    sources = ctx.research.sources(project=args.project, url_contains=args.url, limit=args.limit)
    if args.json:
        emit_json(sources)
        return 0
    table(
        ["BUNDLE", "FETCHED", "KIND", "RETRIEVED", "URL"],
        [
            (
                s.bundle_id,
                f"yes ({s.http_status})" if s.fetched else "no",
                s.kind,
                s.retrieved_at[:19] if s.retrieved_at else "-",
                s.url,
            )
            for s in sources
        ],
    )
    return 0


def print_bundle(bundle: ResearchBundle) -> None:
    print(f"research {bundle.id} ({bundle.model or bundle.runtime}, {bundle.created_at[:19]})")
    print(research_message(bundle))
    if bundle.findings:
        print("\nfindings:")
        for f in bundle.findings:
            refs = ", ".join(f"[{n + 1}]" for n in f.sources) or "no source"
            check = "fetched" if f.backed_by_fetch else "not verified by a fetch"
            print(f"- ({f.basis}; {refs}; {check}) {f.statement}")
    for title, items in (
        ("version notes", bundle.version_notes),
        ("open questions", bundle.open_questions),
        ("warnings", bundle.warnings),
    ):
        if items:
            print(f"\n{title}:")
            for item in items:
                print(f"- {item}")


def research_brief(
    ctx: AppContext,
    task_id: str,
    *,
    cwd: Path | None,
    printer: EventPrinter | None,
    quiet: bool,
    questions: list[str] | None = None,
) -> bool:
    """Research the brief's questions before running (``run --plan``).

    ``questions`` narrows that to some of them (after a plan revision, the new ones).
    Returns False when the task was cancelled. A research call that cannot run or
    finds nothing is reported and the run goes on without it.
    """
    if not ctx.research.settings.in_plan:
        return True
    if questions is None:
        task = ctx.tasks.get(task_id)
        questions = task.brief.research_questions if task.brief else []
    if not questions:
        return True
    if not quiet:
        print(f"researching {len(questions)} question(s) on {ctx.research.settings.runtime}")
    try:
        run = ctx.research.for_brief(
            task_id, cwd=cwd, on_event=printer, cancel=CancelToken(), questions=questions
        )
    except DevFlowError as exc:
        print(f"could not research first: {exc}; continuing without research")
        return True
    if ctx.tasks.get(task_id).state == TaskState.CANCELLED:
        return False
    if run is not None and not quiet:
        if run.bundle is not None:
            print(research_message(run.bundle))
        else:
            print("research gave nothing usable: " + "; ".join(run.warnings))
    return True
