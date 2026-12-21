"""Plan-first options shared by `devflow run`, `devflow task answer` and `chat send`."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import AppContext
from devflow.cli.commands.research import research_brief
from devflow.cli.live import (
    EXIT_AWAITING_INPUT,
    EXIT_CANCELLED,
    EventPrinter,
    report_interpretation,
)
from devflow.domain.enums import TaskState
from devflow.errors import DevFlowError
from devflow.orchestrator.planner import (
    REVIEW_QUESTION,
    ensure_plan,
    escalation_of,
    plan_options,
    plan_steps_message,
    reusable_workflows,
    reuse_note,
)
from devflow.orchestrator.review import (
    REVIEW_HINT,
    ReviewStep,
    after_answer,
    limit_message,
    request_review,
)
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


def review_answer(
    ctx: AppContext,
    task_id: str,
    answer: str,
    *,
    cwd: Path | None,
    printer: EventPrinter | None,
    quiet: bool,
) -> int | None:
    """After `devflow task answer`: run (None), or show the plan again and stop.

    A plan-review answer that is not a plain approval revises the brief with it and
    shows the revised plan; an answer to blocking questions is reviewed first when
    the task was sent with review on. See devflow.orchestrator.review.
    """
    planning = ctx.settings.planning
    step = after_answer(ctx.tasks, task_id, answer, max_revisions=planning.max_revisions)
    if step == ReviewStep.RUN:
        return None
    hint = REVIEW_HINT.format(task_id=task_id)
    if step == ReviewStep.LIMIT:
        ctx.tasks.mark_awaiting_input(task_id, [REVIEW_QUESTION], review=True)
        print(limit_message(planning.max_revisions))
        print(hint)
        return EXIT_AWAITING_INPUT
    if step == ReviewStep.REVISE:
        previous = ctx.tasks.get(task_id).brief
        settings = ctx.settings.interpretation
        if not quiet:
            print(f"revising the plan on {settings.runtime}")
        try:
            revised = ctx.runner.revise_task(
                task_id,
                answer,
                runtime=settings.runtime,
                model=settings.model,
                effort=settings.effort,
                cancel=CancelToken(),
                timeout_seconds=settings.timeout_seconds,
                cwd=cwd,
            )
        except DevFlowError as exc:
            if ctx.tasks.get(task_id).state != TaskState.PLANNING:
                raise
            print(f"could not revise the plan: {exc}; it is unchanged")
        else:
            if revised.task.state == TaskState.CANCELLED:
                return EXIT_CANCELLED
            brief = revised.brief
            if brief is None:
                reasons = "; ".join(revised.warnings) or "no usable brief"
                print(f"could not revise the plan ({reasons}); it is unchanged")
            else:
                asked = previous.research_questions if previous else []
                new = [q for q in brief.research_questions if q not in asked]
                if new and not research_brief(
                    ctx, task_id, cwd=cwd, printer=printer, quiet=quiet, questions=new
                ):
                    return EXIT_CANCELLED
                if brief.blocking_questions:
                    ctx.tasks.mark_awaiting_input(task_id, brief.blocking_questions)
                    report_interpretation(revised)
                    print(f'\nanswer with `devflow task answer {task_id} "..."`')
                    return EXIT_AWAITING_INPUT
                print("revised the plan with your changes")
                report_interpretation(revised)
                text = request_review(
                    ctx.db,
                    ctx.tasks,
                    task_id,
                    fix_cycles=planning.fix_cycles,
                    with_brief=False,
                    escalate=escalation_of(planning),
                )
                print(f"\n{text}")
                print(hint)
                return EXIT_AWAITING_INPUT
    print(
        request_review(
            ctx.db,
            ctx.tasks,
            task_id,
            fix_cycles=planning.fix_cycles,
            escalate=escalation_of(planning),
        )
    )
    print(hint)
    return EXIT_AWAITING_INPUT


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
        escalate=escalation_of(ctx.settings.planning),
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
        task = ctx.tasks.get(task_id)
        note = reuse_note(reusable_workflows(ctx.db, task.brief.domain if task.brief else None))
        if note:
            print(f"note: {note}")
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
