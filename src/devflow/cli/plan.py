"""Plan-first options shared by `devflow run`, `devflow task answer` and `chat send`."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import AppContext
from devflow.cli.live import EventPrinter
from devflow.orchestrator.planner import ensure_plan, plan_options, plan_steps_message
from devflow.runtimes.base import CancelToken


def add_plan_flags(parser: Any) -> None:
    parser.add_argument(
        "--stepwise",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="with --plan: run the brief's subtasks one checkpointed step at a time "
        "(default: [planning] stepwise)",
    )
    parser.add_argument(
        "--review",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="with --plan: show the plan and wait for your go-ahead before running "
        "(default: [planning] review)",
    )


def run_plan(
    ctx: AppContext,
    task_id: str,
    *,
    runtime: str,
    model: str | None,
    effort: str | None,
    cwd: Path | None,
    timeout_seconds: int | None,
    printer: EventPrinter | None,
    quiet: bool,
) -> int | None:
    """Run the task's generated plan (step by step and/or the project check) as a
    workflow; None when it should run as one call."""
    from devflow.cli.commands.workflows import print_workflow_summary

    record, reasons = ensure_plan(
        ctx.db,
        ctx.tasks,
        task_id,
        stepwise=plan_options(ctx.tasks, task_id).stepwise,
        fix_cycles=ctx.settings.planning.fix_cycles,
    )
    warnings = list(reasons)
    if record is not None:
        _, wf, reasons = ctx.workflows.check(
            record.workflow_id, version=record.version, runtime=runtime
        )
    if record is None or reasons:
        print("not running step by step: " + "; ".join(reasons) + "; running as one call")
        return None
    if not quiet:
        if warnings:
            print("not running step by step: " + "; ".join(warnings))
        print(plan_steps_message(wf))
    summary = ctx.workflows.run_task(
        task_id,
        record.workflow_id,
        version=record.version,
        runtime=runtime,
        model=model,
        effort=effort,
        cwd=cwd,
        timeout_seconds=timeout_seconds,
        on_event=printer,
        cancel=CancelToken(),
    )
    return print_workflow_summary(summary)
