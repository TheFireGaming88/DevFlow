"""``devflow workflow ...``"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from devflow.app_context import AppContext, open_app
from devflow.cli.answering import answer_here
from devflow.cli.live import (
    EXIT_AWAITING_APPROVAL,
    EXIT_CANCELLED,
    EXIT_COMPLETED,
    EXIT_FAILED,
    EventPrinter,
)
from devflow.cli.output import emit_json, table
from devflow.domain.enums import KnowledgeStatus, TaskState
from devflow.domain.workflow import load_workflow_file, workflow_json_schema
from devflow.errors import NotFoundError, ValidationError
from devflow.orchestrator.planner import is_plan
from devflow.orchestrator.workflow_history import (
    MIN_COMPARE_RUNS,
    Comparison,
    budget_reports,
    compare,
    summarize,
    workflow_runs,
)
from devflow.orchestrator.workflow_proposals import MIN_RUNS, propose, register_proposal
from devflow.orchestrator.workflow_runner import STEP_PREFIX, WorkflowSummary, run_info
from devflow.runtimes import model_catalog
from devflow.runtimes.base import CancelToken
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import tasks as tasks_repo
from devflow.storage.repositories import workflows as workflows_repo


def register(sub: Any) -> None:
    p = sub.add_parser("workflow", help="validate, register, and list workflow definitions")
    wsub = p.add_subparsers(dest="workflow_command", metavar="<action>", required=True)

    v = wsub.add_parser("validate", help="validate a workflow YAML/JSON file")
    v.add_argument("file", type=Path)
    v.set_defaults(handler=cmd_validate)

    s = wsub.add_parser("schema", help="print or write the workflow JSON Schema")
    s.add_argument("--output", type=Path)
    s.set_defaults(handler=cmd_schema)

    r = wsub.add_parser("register", help="store a workflow version (immutable)")
    r.add_argument("file", type=Path)
    r.set_defaults(handler=cmd_register)

    ls = wsub.add_parser("list", help="list stored workflow versions")
    ls.add_argument(
        "--all", action="store_true", help="include plans generated from task briefs (plan.*)"
    )
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    c = wsub.add_parser("check", help="say whether a registered workflow can run today")
    c.add_argument("workflow_id")
    c.add_argument("--version", type=int, help="version (default: the latest)")
    c.add_argument("--input", action="append", default=[], metavar="NAME=VALUE")
    c.add_argument("--runtime", default=CLAUDE_CLI, help=f"runtime name (default {CLAUDE_CLI})")
    c.set_defaults(handler=cmd_check)

    r = wsub.add_parser("run", help="run a registered workflow on a request")
    r.add_argument("workflow_id")
    r.add_argument("request", help="what you want, in plain language")
    r.add_argument("--version", type=int, help="version (default: the latest)")
    r.add_argument("--project", help="project id or name (its path becomes the working dir)")
    r.add_argument("--input", action="append", default=[], metavar="NAME=VALUE")
    r.add_argument("--runtime", default=CLAUDE_CLI, help=f"runtime name (default {CLAUDE_CLI})")
    r.add_argument("--model", help="model alias or id (see `devflow runtimes models`)")
    r.add_argument("--effort", choices=model_catalog.EFFORT_LEVELS)
    r.add_argument("--cwd", help="working directory for runtime calls and checks")
    r.add_argument("--timeout", type=int, help="seconds before one runtime call is stopped")
    r.add_argument("--quiet", action="store_true", help="print only the step results")
    r.add_argument(
        "--after",
        action="append",
        default=[],
        metavar="TASK",
        help="start only once this task has completed (repeatable)",
    )
    r.set_defaults(handler=cmd_run)

    rs = wsub.add_parser("resume", help="continue a paused or interrupted workflow run")
    rs.add_argument("task_id")
    rs.add_argument("--quiet", action="store_true")
    rs.add_argument(
        "--force",
        action="store_true",
        help="resume an interrupted run even if its old runtime process looks alive",
    )
    rs.set_defaults(handler=cmd_resume)

    st = wsub.add_parser("steps", help="show the steps of a workflow run")
    st.add_argument("task_id")
    st.add_argument("--json", action="store_true")
    st.set_defaults(handler=cmd_steps)

    hr = wsub.add_parser(
        "runs", help="the runs of a workflow per version: outcomes, failing checks, fixes"
    )
    hr.add_argument("workflow_id")
    hr.add_argument("--version", type=int, help="only this version")
    hr.add_argument("--project", help="only runs in this project")
    hr.add_argument("--limit", type=int, default=50, help="newest runs to read (max 200)")
    hr.add_argument("--json", action="store_true")
    hr.set_defaults(handler=cmd_runs)

    pr = wsub.add_parser(
        "propose", help="propose the next version of a workflow from its recorded runs"
    )
    pr.add_argument("workflow_id")
    pr.add_argument("--version", type=int, help="the version whose runs to read (default: latest)")
    pr.add_argument("--project", help="only runs in this project")
    pr.add_argument(
        "--min-runs",
        type=int,
        default=MIN_RUNS,
        help=f"runs a check must have failed in before a change is proposed (default {MIN_RUNS})",
    )
    out = pr.add_mutually_exclusive_group()
    out.add_argument("--output", type=Path, help="write the proposed version to this YAML file")
    out.add_argument(
        "--register", action="store_true", help="store the proposed version (candidate)"
    )
    pr.add_argument("--json", action="store_true")
    pr.set_defaults(handler=cmd_propose)

    cp = wsub.add_parser("compare", help="compare the recorded runs of two workflow versions")
    cp.add_argument("workflow_id")
    cp.add_argument("--version", type=int, help="the newer version (default: the one runs use)")
    cp.add_argument(
        "--against",
        type=int,
        help="the older version (default: the newest earlier validated one, else the one before)",
    )
    cp.add_argument("--project", help="only runs in this project")
    cp.add_argument(
        "--min-runs",
        type=int,
        default=MIN_COMPARE_RUNS,
        help=f"finished runs each version needs (default {MIN_COMPARE_RUNS})",
    )
    cp.add_argument("--json", action="store_true")
    cp.set_defaults(handler=cmd_compare)

    pm = wsub.add_parser("promote", help="mark a workflow version validated")
    pm.add_argument("workflow_id")
    pm.add_argument("version", type=int)
    pm.add_argument("--reason", help="why, kept with the version")
    pm.set_defaults(handler=cmd_promote)

    rj = wsub.add_parser(
        "reject", help="reject a workflow version; runs go back to the newest one not rejected"
    )
    rj.add_argument("workflow_id")
    rj.add_argument("version", type=int)
    rj.add_argument("--reason", required=True, help="why, kept with the version")
    rj.set_defaults(handler=cmd_reject)

    rb = wsub.add_parser(
        "rollback",
        help="return runs to the newest validated version by rejecting the versions after it",
    )
    rb.add_argument("workflow_id")
    rb.add_argument("--to", type=int, help="the version to return to (default: newest validated)")
    rb.add_argument("--reason", required=True, help="why, kept with each rejected version")
    rb.set_defaults(handler=cmd_rollback)


def cmd_validate(args: argparse.Namespace) -> int:
    wf = load_workflow_file(args.file)
    print(f"valid: {wf.id} v{wf.version} ({len(wf.steps)} steps)")
    print("order: " + " -> ".join(wf.topological_order()))
    return 0


def cmd_schema(args: argparse.Namespace) -> int:
    text = json.dumps(workflow_json_schema(), indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        print(text, end="")
    return 0


def cmd_register(args: argparse.Namespace) -> int:
    wf = load_workflow_file(args.file)
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        record = workflows_repo.register_version(
            conn, wf, provenance={"source": str(args.file.resolve())}
        )
    print(f"registered {record.workflow_id} v{record.version} ({record.status.value})")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.read() as conn:
        items = workflows_repo.list_versions(conn)
    if not args.all:
        items = [w for w in items if not is_plan(w.workflow_id)]
    defaults: dict[str, int] = {}  # the version a run uses when none is named
    for w in items:
        if w.status != KnowledgeStatus.REJECTED and w.version > defaults.get(w.workflow_id, 0):
            defaults[w.workflow_id] = w.version
    if args.json:
        emit_json(
            [
                {**w.model_dump(mode="json"), "default": defaults.get(w.workflow_id) == w.version}
                for w in items
            ]
        )
    else:
        table(
            ["WORKFLOW", "VERSION", "STATUS", "DEFAULT", "CREATED"],
            [
                (
                    w.workflow_id,
                    w.version,
                    w.status.value,
                    "yes" if defaults.get(w.workflow_id) == w.version else "",
                    w.created_at[:19],
                )
                for w in items
            ],
        )
    return 0


def parse_inputs(values: list[str]) -> dict[str, str]:
    inputs: dict[str, str] = {}
    for item in values:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise ValidationError(f"--input takes NAME=VALUE, got {item!r}")
        inputs[name.strip()] = value
    return inputs


def cmd_check(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    record, wf, issues = ctx.workflows.check(
        args.workflow_id,
        version=args.version,
        inputs=parse_inputs(args.input),
        runtime=args.runtime,
    )
    print(f"{wf.id} v{wf.version} ({record.status.value}), {len(wf.steps)} steps")
    if not issues:
        print(f"can run on {args.runtime}")
        return 0
    print("cannot run yet:")
    for issue in issues:
        print(f"  - {issue}")
    return 1


def cmd_run(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    printer = None if args.quiet else EventPrinter()
    if not args.quiet:
        print(f"running workflow {args.workflow_id} on {args.runtime} (Ctrl+C stops it)")
    summary = ctx.workflows.start(
        args.workflow_id,
        args.request,
        version=args.version,
        project=args.project,
        inputs=parse_inputs(args.input),
        runtime=args.runtime,
        model=args.model,
        effort=args.effort,
        cwd=cwd,
        timeout_seconds=args.timeout,
        on_event=printer,
        cancel=CancelToken(),
        after=args.after,
    )
    return print_workflow_summary(summary)


def cmd_resume(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    printer = None if args.quiet else EventPrinter()
    return resume_workflow(ctx, args.task_id, printer, force=args.force)


def resume_workflow(
    ctx: AppContext, task_id: str, printer: EventPrinter | None, *, force: bool = False
) -> int:
    """Continue a workflow run; a chat task also gets the reply in its conversation."""
    if ctx.tasks.get(task_id).conversation_id:
        turn = ctx.chat.resume(task_id, on_event=printer, cancel=CancelToken(), force=force)
        assert turn.workflow is not None
        return print_workflow_summary(turn.workflow)
    summary = ctx.workflows.resume(task_id, on_event=printer, cancel=CancelToken(), force=force)
    return print_workflow_summary(summary)


def cmd_steps(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    info = run_info(ctx.db, args.task_id)
    if info is None:
        raise ValidationError(f"task {args.task_id} is not a workflow run")
    with ctx.db.read() as conn:
        steps = [
            s
            for s in tasks_repo.get_steps(conn, args.task_id)
            if s.step_key.startswith(STEP_PREFIX)
        ]
    if args.json:
        emit_json({"workflow": info, "steps": [s.model_dump(mode="json") for s in steps]})
        return 0
    task = ctx.tasks.get(args.task_id)
    print(f"task {task.id} ({task.state.value}): {info['workflow_id']} v{info['version']}")
    table(
        ["STEP", "TYPE", "STATE", "ATTEMPT", "FINISHED"],
        [
            (
                s.step_key[len(STEP_PREFIX) :],
                s.step_type,
                s.state.value,
                s.attempt,
                (s.finished_at or "")[:19],
            )
            for s in steps
        ],
    )
    return 0


def cmd_runs(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = None
    if args.project:
        with ctx.db.read() as conn:
            project_id = projects_repo.find(conn, args.project).id
    runs = workflow_runs(
        ctx.db, args.workflow_id, version=args.version, project_id=project_id, limit=args.limit
    )
    versions = summarize(runs)
    budgets = budget_reports(ctx.db, args.workflow_id, runs)
    if args.json:
        emit_json(
            {
                "versions": [v.as_dict() for v in versions],
                "budgets": [b.as_dict() for b in budgets],
                "runs": [r.as_dict() for r in runs],
            }
        )
        return 0
    if not runs:
        print(f"no runs of {args.workflow_id} yet")
        return 0
    for summary in versions:
        print(summary.line())
    for report in budgets:
        print(report.line())
    print()
    table(
        [
            "TASK",
            "V",
            "STATE",
            "FAILED FIRST",
            "FIXED",
            "FIX ROUNDS",
            "CALLS",
            "STEP TIME",
            "CREATED",
        ],
        [
            (
                r.task_id,
                r.version,
                r.state,
                ", ".join(r.failed_first) or "-",
                ", ".join(r.fixed) or "-",
                r.fix_cycles,
                r.runtime_calls,
                f"{r.active_seconds:g}s",
                r.created_at[:19],
            )
            for r in runs
        ],
    )
    return 0


def cmd_propose(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = None
    if args.project:
        with ctx.db.read() as conn:
            project_id = projects_repo.find(conn, args.project).id
    result = propose(
        ctx.db,
        args.workflow_id,
        version=args.version,
        project_id=project_id,
        min_runs=args.min_runs,
    )
    record = register_proposal(ctx.db, result) if args.register and result.definition else None
    if args.output and result.definition:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result.yaml_text(), encoding="utf-8")
    if args.json:
        data = result.as_dict()
        data["registered"] = record.version if record else None
        emit_json(data)
        return 0
    print(f"{result.workflow_id} v{result.base_version}: {result.runs} finished run(s) read")
    for p in result.changes:
        print(f"change  {p.text} (tasks: {', '.join(p.evidence)})")
        print(f"        adds to the prompt of {p.step}: {p.addition}")
    for p in result.notes:
        print(f"note    {p.text}")
    if result.definition is None:
        print(f"nothing to change: {result.reason}")
        return 0
    version = result.definition["version"]
    if record is not None:
        print(
            f"registered {record.workflow_id} v{record.version} ({record.status.value}); "
            f"runs use it by default now, `--version {result.base_version}` runs the old one"
        )
    elif args.output:
        print(f"wrote v{version} to {args.output}; register it with `devflow workflow register`")
    else:
        print(f"write v{version} with --output FILE, or store it with --register")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = None
    if args.project:
        with ctx.db.read() as conn:
            project_id = projects_repo.find(conn, args.project).id
    result = compare(
        ctx.db,
        args.workflow_id,
        version=args.version,
        against=args.against,
        project_id=project_id,
        min_runs=args.min_runs,
    )
    if args.json:
        emit_json(result.as_dict())
        return 0
    print_comparison(result)
    return 0


def print_comparison(result: Comparison) -> None:
    new, old = result.new, result.old
    print(
        f"{result.workflow_id} v{new.version} ({new.status}, {new.finished} finished run(s)) "
        f"against v{old.version} ({old.status}, {old.finished})"
    )
    for item in result.findings:
        print(f"{item['change']:<8} {item['text']}")
    verdict = result.verdict.replace("_", " ")
    print(f"verdict  {verdict} (recorded runs on different requests, not a controlled benchmark)")


def cmd_promote(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    try:
        result: Comparison | None = compare(ctx.db, args.workflow_id, version=args.version)
    except (NotFoundError, ValidationError):
        result = None  # no earlier version to compare with
    with ctx.db.transaction() as conn:
        record = workflows_repo.set_status(
            conn, args.workflow_id, args.version, KnowledgeStatus.VALIDATED, reason=args.reason
        )
    print(f"{record.workflow_id} v{record.version} is {record.status.value}")
    if result is not None and result.verdict != "better":
        print(
            f"note: against v{result.old.version} the recorded runs say "
            f"{result.verdict.replace('_', ' ')}; see `devflow workflow compare "
            f"{args.workflow_id} --version {args.version}`"
        )
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        record = workflows_repo.set_status(
            conn, args.workflow_id, args.version, KnowledgeStatus.REJECTED, reason=args.reason
        )
        try:
            default: int | None = workflows_repo.default_version(conn, args.workflow_id).version
        except NotFoundError:
            default = None
    print(f"{record.workflow_id} v{record.version} is {record.status.value}")
    if default is None:
        print(f"every version of {args.workflow_id} is rejected now; it cannot run")
    else:
        print(f"runs of {args.workflow_id} use v{default} by default")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    with ctx.db.transaction() as conn:
        target, rejected = workflows_repo.roll_back(
            conn, args.workflow_id, to=args.to, reason=args.reason
        )
    for record in rejected:
        print(f"rejected {record.workflow_id} v{record.version}")
    if not rejected:
        print(f"no version after v{target.version} to reject")
    print(f"runs of {target.workflow_id} use v{target.version} ({target.status.value}) by default")
    return 0


def print_workflow_summary(summary: WorkflowSummary) -> int:
    task = summary.task
    print(f"\n--- workflow {summary.workflow} ---")
    for step in summary.steps:
        detail = f"  {step.detail}" if step.detail else ""
        print(f"{step.status:<12} {step.id} ({step.type}){detail}")
    print(f"\ntask      {task.id}  {task.state.value}")
    if summary.outcome:
        v = summary.outcome.validation
        print(f"validation {v.status.value}")
        for item in v.checks_passed:
            print(f"  passed: {item}")
        for item in v.checks_failed:
            print(f"  failed: {item}")
        for item in v.unverified:
            print(f"  unverified: {item}")
    if task.error and task.state == TaskState.FAILED:
        print(f"error     {task.error.get('message')}")
    for approval in summary.approvals:
        print(f"approval  {approval.id}: {approval.description}")
    if summary.paused:
        print(
            "decide with `devflow approvals approve|deny <id>`, then "
            f"`devflow task resume {task.id}`"
        )
        return EXIT_AWAITING_APPROVAL
    if task.state == TaskState.COMPLETED:
        return EXIT_COMPLETED
    if task.state == TaskState.CANCELLED:
        return EXIT_CANCELLED
    return EXIT_FAILED
