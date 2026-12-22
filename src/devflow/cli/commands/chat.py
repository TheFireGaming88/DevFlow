"""``devflow chat ...`` and ``devflow experience ...``"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import AppContext, open_app
from devflow.chat.attachments import check_count
from devflow.chat.service import PreparedTurn, QueuedTurn
from devflow.cli.answering import answer_here
from devflow.cli.commands.workflows import parse_inputs, print_workflow_summary
from devflow.cli.live import (
    EXIT_AWAITING_INPUT,
    EXIT_COMPLETED,
    EXIT_FAILED,
    EXIT_NOT_READY,
    EventPrinter,
    print_summary,
)
from devflow.cli.output import emit_json, kv, table
from devflow.cli.plan import add_plan_flags
from devflow.domain.enums import KnowledgeStatus, Scope
from devflow.orchestrator.areas import AREAS
from devflow.runtimes import model_catalog
from devflow.runtimes.base import CancelToken
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI


def register(sub: Any) -> None:
    p = sub.add_parser("chat", help="durable conversations that run tasks")
    csub = p.add_subparsers(dest="chat_command", metavar="<action>", required=True)

    n = csub.add_parser("new", help="start a conversation")
    n.add_argument("--project", help="project id or name")
    n.add_argument("--title")
    n.add_argument("--json", action="store_true")
    n.set_defaults(handler=cmd_new)

    ls = csub.add_parser("list", help="list conversations")
    ls.add_argument("--project")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    sh = csub.add_parser("show", help="show a conversation's messages")
    sh.add_argument("conversation_id")
    sh.add_argument(
        "--task", help="only this task's thread: its request, questions, answers, result"
    )
    sh.add_argument("--limit", type=int)
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(handler=cmd_show)

    s = csub.add_parser("send", help="send a message; DevFlow runs it as a task")
    s.add_argument("conversation_id")
    s.add_argument("message")
    s.add_argument("--runtime", default=CLAUDE_CLI)
    s.add_argument("--model")
    s.add_argument("--effort", choices=model_catalog.EFFORT_LEVELS)
    s.add_argument("--cwd", help="working directory (default: the project's path)")
    s.add_argument("--timeout", type=int)
    s.add_argument("--quiet", action="store_true")
    s.add_argument(
        "--no-queue",
        action="store_true",
        help="refuse instead of queueing when the conversation is busy",
    )
    s.add_argument(
        "--plan",
        action="store_true",
        help="interpret the request into a brief first; stop to ask if anything blocks it",
    )
    add_plan_flags(s)
    s.add_argument("--workflow", help="run this registered workflow for the request")
    s.add_argument("--workflow-version", type=int, help="workflow version (default: latest)")
    s.add_argument("--input", action="append", default=[], metavar="NAME=VALUE")
    s.add_argument(
        "--attach",
        action="append",
        default=[],
        metavar="FILE",
        help="attach a file (an image, a log, a PDF); the runtime reads it; repeatable",
    )
    scope = s.add_mutually_exclusive_group()
    scope.add_argument(
        "--mcp",
        action="append",
        metavar="NAME",
        help="give the task only this approved MCP server of the project (repeatable)",
    )
    scope.add_argument("--no-mcp", action="store_true", help="give the task no MCP servers")
    s.add_argument(
        "--area",
        action="append",
        choices=[a.id for a in AREAS],
        help="the area of the work (repeatable; default: DevFlow recognizes it)",
    )
    s.add_argument(
        "--skills",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="look for published skills that fit the task (default: the [skills] setting)",
    )
    s.add_argument(
        "--after",
        action="append",
        default=[],
        metavar="TASK",
        help="start the new task only once this task has completed (repeatable)",
    )
    s.set_defaults(handler=cmd_send)

    rq = csub.add_parser("run-queued", help="run the conversation's queued requests now")
    rq.add_argument("conversation_id")
    rq.add_argument("--timeout", type=int)
    rq.add_argument("--quiet", action="store_true")
    rq.set_defaults(handler=cmd_run_queued)

    f = csub.add_parser("search", help="keyword search over messages and task summaries")
    f.add_argument("text")
    f.add_argument("--conversation")
    f.add_argument("--project")
    f.add_argument("--json", action="store_true")
    f.set_defaults(handler=cmd_search)

    e = sub.add_parser("experience", help="review lessons DevFlow extracted from tasks")
    esub = e.add_subparsers(dest="experience_command", metavar="<action>", required=True)

    el = esub.add_parser("list", help="list experience records")
    el.add_argument(
        "--status",
        choices=[s.value for s in KnowledgeStatus],
        default=KnowledgeStatus.CANDIDATE.value,
    )
    el.add_argument("--project")
    el.add_argument("--json", action="store_true")
    el.set_defaults(handler=cmd_exp_list)

    eu = esub.add_parser(
        "usage",
        help="the tasks each validated lesson reached in their context, and how they ended",
    )
    eu.add_argument("--project")
    eu.add_argument("--json", action="store_true")
    eu.set_defaults(handler=cmd_exp_usage)

    es = esub.add_parser("show", help="show a record with its evidence and provenance")
    es.add_argument("record_id")
    es.add_argument("--json", action="store_true")
    es.set_defaults(handler=cmd_exp_show)

    ep = esub.add_parser("promote", help="validate a candidate so it can reach future context")
    ep.add_argument("record_id")
    ep.add_argument("--scope", choices=[s.value for s in Scope])
    ep.add_argument("--confidence", type=float)
    ep.add_argument("--note")
    ep.set_defaults(handler=cmd_exp_promote)

    er = esub.add_parser("reject", help="reject a candidate")
    er.add_argument("record_id")
    er.add_argument("--reason", required=True)
    er.set_defaults(handler=cmd_exp_reject)

    ei = esub.add_parser("invalidate", help="retire a validated record")
    ei.add_argument("record_id")
    ei.add_argument("--reason", required=True)
    ei.set_defaults(handler=cmd_exp_invalidate)


def cmd_new(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    conv = ctx.chat.create_conversation(title=args.title, project=args.project)
    if args.json:
        emit_json(conv)
    else:
        print(f"conversation {conv.id}: {conv.title}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    items = ctx.chat.list_conversations(project=args.project)
    if args.json:
        emit_json(items)
    else:
        table(
            ["ID", "PROJECT", "UPDATED", "TITLE"],
            [(c.id, c.project_id or "-", c.updated_at[:19], c.title) for c in items],
        )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    conv = ctx.chat.get_conversation(args.conversation_id)
    messages = ctx.chat.messages(conv.id, limit=args.limit, task_id=args.task)
    if args.json:
        emit_json(
            {
                "conversation": conv.model_dump(mode="json"),
                "messages": [m.model_dump(mode="json") for m in messages],
            }
        )
        return 0
    queued = {t.id for t in ctx.chat.queued_tasks(conv.id)}
    print(f"{conv.title} ({conv.id})" + (f", task {args.task}" if args.task else ""))
    for m in messages:
        task = f" [{m.task_id}]" if m.task_id else ""
        mark = " (queued)" if m.task_id in queued else ""
        if m.metadata.get("awaiting_input"):
            mark = " (question)"
        elif m.metadata.get("answer"):
            mark = " (answer)"
        print(f"\n{m.role.value}{task}{mark} {m.created_at[:19]}\n{m.content}")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    check_count(args.attach)
    uploaded = [
        ctx.attachments.add_file(args.conversation_id, Path(f).expanduser()) for f in args.attach
    ]
    try:
        turn = ctx.chat.submit(
            args.conversation_id,
            args.message,
            runtime=args.runtime,
            model=args.model,
            effort=args.effort,
            cwd=cwd,
            queue_if_busy=not args.no_queue,
            plan=args.plan,
            workflow=args.workflow,
            workflow_version=args.workflow_version,
            inputs=parse_inputs(args.input),
            stepwise=args.stepwise,
            review=args.review,
            attachments=[a.id for a in uploaded],
            mcp_servers=args.mcp or ([] if args.no_mcp else None),
            after=args.after,
            areas=args.area,
            skills=args.skills,
        )
    except Exception:
        for a in uploaded:  # not sent: do not keep a copy
            ctx.attachments.discard(a.id)
        raise
    if isinstance(turn, QueuedTurn):
        print(
            f"queued as task {turn.task.id} (position {turn.position}, behind {turn.behind}). "
            "It starts when the conversation is free: after the current task completes, in "
            "the process running it, or with "
            f"`devflow chat run-queued {args.conversation_id}`."
        )
        return 0
    printer = None if args.quiet else EventPrinter()
    code = _run_turn(ctx, turn, printer, args.timeout)
    if code == EXIT_COMPLETED:
        code = _run_queue(ctx, args.conversation_id, printer, args.timeout, code)
    return code


def cmd_run_queued(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    answer_here(ctx)
    active = ctx.chat.active_task(args.conversation_id)
    if active is not None:
        print(f"task {active.id} is still {active.state.value}; the queue runs after it")
        return EXIT_NOT_READY
    if not ctx.chat.queued_tasks(args.conversation_id):
        print("nothing queued")
        return 0
    printer = None if args.quiet else EventPrinter()
    return _run_queue(ctx, args.conversation_id, printer, args.timeout, EXIT_COMPLETED)


def _run_turn(
    ctx: AppContext, prepared: PreparedTurn, printer: EventPrinter | None, timeout: int | None
) -> int:
    if printer:
        stats = prepared.context.stats()
        doing = "answer recorded; running" if prepared.answer else "running"
        if prepared.plan:
            doing = f"planning on {ctx.chat.interpretation.runtime}, then running"
        print(
            f"task {prepared.task.id}: context {stats['chars']} chars"
            f"{' (trimmed to budget)' if stats['truncated'] else ''}; {doing} on "
            f"{prepared.runtime} (Ctrl+C cancels)"
        )
    turn = ctx.chat.execute(
        prepared, on_event=printer, cancel=CancelToken(), timeout_seconds=timeout
    )
    if turn.awaiting_input:
        print(turn.assistant_message.content)
        print(
            f'\nanswer with `devflow chat send {prepared.conversation.id} "..."`, or cancel '
            f"with `devflow task cancel {turn.task.id}`"
        )
        return EXIT_AWAITING_INPUT
    if turn.workflow is not None:
        return print_workflow_summary(turn.workflow)
    if turn.summary is None:
        print(turn.assistant_message.content)
        return EXIT_FAILED
    return print_summary(turn.summary, printer)


def _run_queue(
    ctx: AppContext,
    conversation_id: str,
    printer: EventPrinter | None,
    timeout: int | None,
    code: int,
) -> int:
    """Run queued follow-ups one by one while each completes."""
    while code == EXIT_COMPLETED:
        prepared = ctx.chat.start_queued(conversation_id)
        if prepared is None:
            break
        print(f"\n=== queued request {prepared.task.id}: {prepared.task.title}")
        code = _run_turn(ctx, prepared, printer, timeout)
    remaining = len(ctx.chat.queued_tasks(conversation_id))
    if remaining and code != EXIT_COMPLETED:
        print(
            f"{remaining} queued request(s) left; they wait until you run "
            f"`devflow chat run-queued {conversation_id}` or cancel them"
        )
    return code


def cmd_search(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    hits = ctx.chat.search(args.text, conversation_id=args.conversation, project=args.project)
    tasks = ctx.chat.search_tasks(
        args.text, conversation_id=args.conversation, project=args.project
    )
    if args.json:
        emit_json({"messages": [m.model_dump(mode="json") for m in hits], "tasks": tasks})
        return 0
    if tasks:
        print("tasks (title, request and result summary):")
        table(
            ["TASK", "CONVERSATION", "STATE", "SUMMARY"],
            [
                (
                    t["task_id"],
                    t["conversation_id"] or "-",
                    t["state"],
                    (t["summary"] or "")[:80].replace("\n", " "),
                )
                for t in tasks
            ],
        )
        print("\nmessages:")
    table(
        ["MESSAGE", "CONVERSATION", "ROLE", "TEXT"],
        [(m.id, m.conversation_id, m.role.value, m.content[:80].replace("\n", " ")) for m in hits],
    )
    return 0


def cmd_exp_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = None
    if args.project:
        from devflow.storage.repositories import projects as projects_repo

        with ctx.db.read() as conn:
            project_id = projects_repo.find(conn, args.project).id
    records = ctx.experience.list_records(
        status=KnowledgeStatus(args.status), project_id=project_id
    )
    if args.json:
        emit_json(records)
    else:
        table(
            ["ID", "SCOPE", "KIND", "CONF", "STATEMENT"],
            [
                (r.id, r.scope.value, r.kind, f"{r.confidence:.1f}", r.statement[:90])
                for r in records
            ],
        )
    return 0


def cmd_exp_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    r = ctx.experience.get(args.record_id)
    if args.json:
        emit_json(r)
        return 0
    kv(
        [
            ("id", r.id),
            ("status", r.status.value),
            ("scope", r.scope.value),
            ("kind", r.kind),
            ("confidence", r.confidence),
            ("project", r.project_id or "-"),
            ("created", r.created_at),
            ("updated", r.updated_at),
            ("invalidated", r.invalidated_reason or "-"),
        ]
    )
    print(f"\n{r.statement}\n\nevidence:")
    for item in r.evidence:
        print(f"  - {item}")
    print("provenance:")
    for key, value in r.provenance.items():
        print(f"  {key}: {value}")
    return 0


def cmd_exp_promote(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    r = ctx.experience.promote(
        args.record_id,
        scope=Scope(args.scope) if args.scope else None,
        confidence=args.confidence,
        note=args.note,
    )
    print(f"{r.id} validated ({r.scope.value}, confidence {r.confidence:.1f})")
    return 0


def cmd_exp_reject(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    r = ctx.experience.reject(args.record_id, reason=args.reason)
    print(f"{r.id} {r.status.value}")
    return 0


def cmd_exp_invalidate(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    r = ctx.experience.invalidate(args.record_id, reason=args.reason)
    print(f"{r.id} {r.status.value}: {r.invalidated_reason}")
    return 0


def cmd_exp_usage(args: argparse.Namespace) -> int:
    from devflow.experience.usage import lesson_usage
    from devflow.storage.repositories import projects as projects_repo

    ctx = open_app(args.home)
    project_id = None
    if args.project:
        with ctx.db.read() as conn:
            project_id = projects_repo.find(conn, args.project).id
    uses = lesson_usage(ctx.db, project_id=project_id)
    if args.json:
        emit_json([u.as_dict() for u in uses])
        return 0
    if not uses:
        print("no validated lessons yet")
        return 0
    for use in uses:
        print(use.line())
    print("\n(presence in a context, not proof that it helped)")
    return 0
