"""``devflow task ...``"""

from __future__ import annotations

import argparse
import json
from typing import Any

from devflow.app_context import open_app
from devflow.cli.live import EXIT_NOT_READY, EventPrinter, print_summary
from devflow.cli.output import emit_json, kv, table
from devflow.domain.enums import TaskState
from devflow.orchestrator.collector import result_branch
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
    events = ctx.tasks.events(task.id) if args.events or args.json else []
    if args.json:
        emit_json(
            {
                "task": task.model_dump(mode="json"),
                "outcome": outcome.model_dump(mode="json") if outcome else None,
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
        ]
    )
    print("\nrequest:\n" + task.request_text)
    if outcome:
        print(f"\noutcome ({outcome.validation.status.value}):\n{outcome.summary}")
        if outcome.validation.unverified:
            print("unverified: " + "; ".join(outcome.validation.unverified))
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
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    printer = None if args.quiet else EventPrinter()
    cancel = CancelToken()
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
