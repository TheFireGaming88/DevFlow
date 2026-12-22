"""``devflow task ...``"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.capabilities.needs import need_line
from devflow.cli.answering import answer_here
from devflow.cli.commands.workflows import resume_workflow
from devflow.cli.live import (
    EXIT_AWAITING_INPUT,
    EXIT_NOT_READY,
    EventPrinter,
    print_summary,
    report_interpretation,
)
from devflow.cli.output import emit_json, kv, table
from devflow.cli.plan import review_answer, run_plan
from devflow.domain.enums import TaskState
from devflow.errors import PolicyError, ValidationError
from devflow.orchestrator.changes import revert_task, task_changes, task_patch
from devflow.orchestrator.collector import result_branch
from devflow.orchestrator.planner import wants_plan
from devflow.orchestrator.workflow_runner import STARTED_EVENT as WORKFLOW_STARTED
from devflow.runtimes import model_catalog
from devflow.runtimes.base import CancelToken


def register(sub: Any) -> None:
    p = sub.add_parser("task", help="submit and inspect tasks")
    tsub = p.add_subparsers(dest="task_command", metavar="<action>", required=True)

    s = tsub.add_parser("submit", help="record a natural-language request as a task")
    s.add_argument("request", help="what you want, in plain language")
    s.add_argument("--project", help="project id or name")
    s.add_argument("--title")
    s.add_argument("--json", action="store_true")
    s.set_defaults(handler=cmd_submit)

    ls = tsub.add_parser("list", help="list tasks")
    ls.add_argument("--project")
    ls.add_argument("--state", action="append", choices=[s.value for s in TaskState])
    ls.add_argument("--limit", type=int, default=50)
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    sh = tsub.add_parser("show", help="show a task, its outcome, and its events")
    sh.add_argument("task_id")
    sh.add_argument("--events", action="store_true", help="include the event log")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(handler=cmd_show)

    c = tsub.add_parser("cancel", help="cancel a task")
    c.add_argument("task_id")
    c.add_argument("--reason", default="cancelled by user")
    c.set_defaults(handler=cmd_cancel)

    rs = tsub.add_parser(
        "resume", help="continue a task after deciding its approvals, or after an interruption"
    )
    rs.add_argument("task_id")
    rs.add_argument("--timeout", type=int, help="seconds before the run is interrupted")
    rs.add_argument("--quiet", action="store_true", help="print only the final result")
    rs.add_argument(
        "--force",
        action="store_true",
        help="resume an interrupted task even if its old runtime process looks alive",
    )
    rs.set_defaults(handler=cmd_resume)

    co = tsub.add_parser(
        "collect", help="complete a dispatched cloud task from the branch it pushed"
    )
    co.add_argument("task_id")
    co.add_argument("--remote", default="origin", help="git remote to fetch from")
    co.add_argument("--base", help="branch the work started from (default: the remote's HEAD)")
    co.set_defaults(handler=cmd_collect)

    it = tsub.add_parser(
        "interpret", help="turn a new task's request into a checked brief (read-only run)"
    )
    it.add_argument("task_id")
    it.add_argument("--runtime", help="default: [interpretation] runtime in config.toml")
    it.add_argument("--model")
    it.add_argument("--effort", choices=model_catalog.EFFORT_LEVELS)
    it.add_argument("--timeout", type=int)
    it.add_argument("--json", action="store_true", help="print the brief as JSON")
    it.set_defaults(handler=cmd_interpret)

    an = tsub.add_parser("answer", help="answer a task's questions and run it")
    an.add_argument("task_id")
    an.add_argument("answer", help="your answer; 'go ahead' accepts the stated assumptions")
    an.add_argument("--cwd", help="working directory (default: the project's path)")
    an.add_argument("--timeout", type=int)
    an.add_argument("--quiet", action="store_true")
    an.set_defaults(handler=cmd_answer)

    ch = tsub.add_parser(
        "changes",
        help="list the files a task changed in the project",
    )
    ch.add_argument("task_id")
    ch.add_argument("--patch", action="store_true", help="show the full diff")
    ch.add_argument("--json", action="store_true")
    ch.set_defaults(handler=cmd_changes)

    rv = tsub.add_parser(
        "revert",
        help="put back the files a task changed, as they were before it ran",
        description="Refuses when any of those files changed again after the task "
        "ended, so later work is not lost; --force reverts anyway.",
    )
    rv.add_argument("task_id")
    rv.add_argument("--force", action="store_true")
    rv.set_defaults(handler=cmd_revert)

    nd = tsub.add_parser(
        "needs",
        help="check again what the task needs beyond files (programs, MCP servers, ...)",
        description="Checks the capability needs in the task's brief against this "
        "machine, the project's approved MCP servers and the runtime. Installs, approves "
        "and enables nothing.",
    )
    nd.add_argument("task_id")
    nd.add_argument("--runtime", help="default: the task's runtime, else claude-cli")
    nd.add_argument("--json", action="store_true")
    nd.set_defaults(handler=cmd_needs)

    r = tsub.add_parser("recover", help="mark tasks whose runner died as interrupted")
    r.add_argument("--json", action="store_true")
    r.set_defaults(handler=cmd_recover)


def cmd_submit(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    task = ctx.tasks.submit(args.request, project=args.project, title=args.title)
    if args.json:
        emit_json(task)
    else:
        print(f"task {task.id} {task.state.value}: {task.title}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    states = [TaskState(s) for s in args.state] if args.state else None
    items = ctx.tasks.list_tasks(project=args.project, states=states, limit=args.limit)
    if args.json:
        emit_json(items)
    else:
        table(
            ["ID", "STATE", "CREATED", "TITLE"],
            [(t.id, t.state.value, t.created_at[:19], t.title) for t in items],
        )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    task = ctx.tasks.get(args.task_id)
    outcome = ctx.tasks.outcome(task.id)
    after = ctx.tasks.dependencies(task.id)
    before = ctx.tasks.dependents(task.id)
    events = ctx.tasks.events(task.id) if args.events or args.json else []
    if args.json:
        emit_json(
            {
                "task": task.model_dump(mode="json"),
                "outcome": outcome.model_dump(mode="json") if outcome else None,
                "after": [{"task_id": t, "state": st} for t, st in after],
                "run_after_it": [{"task_id": t, "state": st} for t, st in before],
                "events": [e.model_dump(mode="json") for e in events],
            }
        )
        return 0
    kv(
        [
            ("id", task.id),
            ("title", task.title),
            ("state", task.state.value),
            ("project", task.project_id or "-"),
            ("runtime", task.runtime or "-"),
            ("model / effort", f"{task.requested_model or '-'} / {task.requested_effort or '-'}"),
            ("created", task.created_at),
            ("completed", task.completed_at or "-"),
            ("error", json.dumps(task.error) if task.error else "-"),
            ("runs after", ", ".join(f"{t} ({st})" for t, st in after) or "-"),
            ("run after it", ", ".join(f"{t} ({st})" for t, st in before) or "-"),
        ]
    )
    print("\nrequest:\n" + task.request_text)
    if outcome:
        print(f"\noutcome ({outcome.validation.status.value}):\n{outcome.summary}")
        if outcome.validation.unverified:
            print("unverified: " + "; ".join(outcome.validation.unverified))
        tokens = outcome.metrics.get("tokens")
        if isinstance(tokens, dict) and tokens:
            print("tokens:     " + "; ".join(_token_line(m, c) for m, c in tokens.items()))
    if events:
        print("\nevents:")
        for event in events:
            print(
                f"  #{event.id} {event.created_at[11:19]} {event.kind} {json.dumps(event.payload)}"
            )
    return 0


def cmd_cancel(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    task = ctx.tasks.cancel(args.task_id, reason=args.reason)
    print(f"task {task.id} {task.state.value}")
    stranded = ctx.tasks.waiting_on(task.id)
    if stranded:
        print(
            f"note: {len(stranded)} task(s) run after it and will now fail without running: "
            + ", ".join(stranded)
        )
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    printer = None if args.quiet else EventPrinter()
    cancel = CancelToken()
    if ctx.tasks.has_event(args.task_id, WORKFLOW_STARTED):
        return resume_workflow(ctx, args.task_id, printer, force=args.force)
    if ctx.tasks.get(args.task_id).conversation_id:
        # Chat tasks also get the reply recorded in their conversation.
        turn = ctx.chat.resume(
            args.task_id,
            on_event=printer,
            cancel=cancel,
            timeout_seconds=args.timeout,
            force=args.force,
        )
        assert turn.summary is not None
        return print_summary(turn.summary, printer)
    summary = ctx.runner.resume_task(
        args.task_id,
        on_event=printer,
        cancel=cancel,
        timeout_seconds=args.timeout,
        force=args.force,
    )
    return print_summary(summary, printer)


def cmd_collect(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    task = ctx.tasks.get(args.task_id)
    if task.conversation_id:
        turn = ctx.chat.collect(task.id, remote=args.remote, base_branch=args.base)
        summary = turn.summary if turn else None
    else:
        summary = ctx.runner.collect_result(task.id, remote=args.remote, base_branch=args.base)
    if summary is None:
        print(
            f"no result yet: {args.remote} has no branch {result_branch(task.id)}. The cloud "
            "session may still be running; check it on claude.ai."
        )
        return EXIT_NOT_READY
    return print_summary(summary, None)


def cmd_interpret(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    settings = ctx.settings.interpretation
    interpreted = ctx.runner.interpret_task(
        args.task_id,
        runtime=args.runtime or settings.runtime,
        model=args.model or settings.model,
        effort=args.effort or settings.effort,
        cancel=CancelToken(),
        timeout_seconds=args.timeout or settings.timeout_seconds,
    )
    brief = interpreted.brief
    asked = bool(brief and brief.blocking_questions)
    if asked:
        assert brief is not None
        ctx.tasks.mark_awaiting_input(interpreted.task.id, brief.blocking_questions)
    if args.json:
        emit_json(
            {
                "task": interpreted.task.model_dump(mode="json"),
                "brief": brief.model_dump(mode="json") if brief else None,
                "warnings": interpreted.warnings,
            }
        )
    else:
        report_interpretation(interpreted)
        if asked:
            print(f'\nanswer with `devflow task answer {interpreted.task.id} "..."`')
    return EXIT_AWAITING_INPUT if asked else 0


def cmd_answer(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    task = ctx.tasks.get(args.task_id)
    if task.conversation_id:
        raise ValidationError(
            f"task {task.id} belongs to conversation {task.conversation_id}; answer there "
            f'with `devflow chat send {task.conversation_id} "..."`'
        )
    task = ctx.tasks.record_input(task.id, args.answer)
    if task.runtime is None:
        raise ValidationError(f"task {task.id} has no runtime to run on")
    printer = None if args.quiet else EventPrinter()
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    stopped = review_answer(ctx, task.id, args.answer, cwd=cwd, printer=printer, quiet=args.quiet)
    if stopped is not None:
        return stopped
    decision = ctx.runner.route_task(
        task.id, runtime=task.runtime, model=task.requested_model, effort=task.requested_effort
    )
    if not args.quiet:
        if decision.rule:
            print(f"routing: {'; '.join(decision.reasons)}")
        print(f"answer recorded; running task {task.id} on {task.runtime} (Ctrl+C cancels)")
    if wants_plan(ctx.db, ctx.tasks, task.id):
        code = run_plan(
            ctx,
            task.id,
            runtime=task.runtime,
            model=decision.model,
            effort=decision.effort,
            cwd=cwd,
            timeout_seconds=args.timeout,
            printer=printer,
            quiet=args.quiet,
        )
        if code is not None:
            return code
    summary = ctx.runner.run_task(
        task.id,
        runtime=task.runtime,
        model=decision.model,
        effort=decision.effort,
        cwd=cwd,
        on_event=printer,
        cancel=CancelToken(),
        timeout_seconds=args.timeout,
    )
    return print_summary(summary, printer)


_STATUS = {"A": "added", "M": "modified", "D": "deleted", "T": "type changed"}


def cmd_changes(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    changes = task_changes(ctx.tasks, args.task_id)
    if args.json:
        emit_json(
            {
                "repo_root": changes.repo_root,
                "before": changes.before,
                "after": changes.after,
                "stat": changes.stat,
                "reverted": changes.reverted,
                "files": [{"status": f.status, "path": f.path} for f in changes.files],
            }
        )
        return 0
    if not changes.files:
        print(f"task {args.task_id} changed no files in {changes.repo_root}")
        return 0
    note = " (reverted since)" if changes.reverted else ""
    print(f"task {args.task_id} in {changes.repo_root}: {changes.stat}{note}")
    for f in changes.files:
        print(f"  {_STATUS.get(f.status, f.status):<12} {f.path}")
    if args.patch:
        patch, cut = task_patch(ctx.tasks, args.task_id)
        print()
        print(patch, end="" if patch.endswith("\n") else "\n")
        if cut:
            print("[diff cut; see the files in the project]")
    else:
        print(f"full diff: devflow task changes {args.task_id} --patch")
    return 0


def cmd_revert(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    try:
        undone = revert_task(ctx.tasks, args.task_id, force=args.force)
    except PolicyError as exc:
        raise PolicyError(f"{exc} (--force undoes it anyway)") from exc
    if undone.restored:
        count = len(undone.restored)
        print(f"restored {count} file(s) to how they were before task {args.task_id}:")
        for path in undone.restored:
            print(f"  {path}")
    elif not undone.kept:
        print(f"task {args.task_id} changed no files; nothing to revert")
    if undone.kept:
        print("left as it is: there before the task, not readable or a repository of its own:")
        for path in undone.kept:
            print(f"  {path}")
    return 0


def cmd_needs(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    task = ctx.tasks.get(args.task_id)
    if task.brief is None:
        raise ValidationError(f"task {task.id} has no brief; interpret it first")
    adapter = ctx.runtimes.get(args.runtime or task.runtime or "claude-cli")
    needs = ctx.runner.check_needs(task, task.brief, adapter)
    if args.json:
        emit_json({"runtime": adapter.name, "needs": [n.model_dump(mode="json") for n in needs]})
        return 0
    if not needs:
        print("the brief lists nothing beyond reading and editing files")
        return 0
    for need in needs:
        print(f"- {need_line(need)}")
    return 0


def cmd_recover(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    recovered = ctx.tasks.recover_interrupted()
    if args.json:
        emit_json(recovered)
    elif recovered:
        for task in recovered:
            print(f"interrupted: {task.id} ({task.state.value}) {task.title}")
    else:
        print("no interrupted tasks")
    return 0


def _token_line(model: str, counts: object) -> str:
    if not isinstance(counts, dict):
        return model
    parts = [f"{counts[k]} {k.replace('_', ' ')}" for k in TOKEN_ORDER if k in counts]
    return f"{model}: {', '.join(parts)}"


TOKEN_ORDER = ("input", "output", "cache_read", "cache_creation")
