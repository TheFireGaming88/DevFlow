"""``devflow chat ...`` and ``devflow experience ...``"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.cli.live import EventPrinter, print_summary
from devflow.cli.output import emit_json, kv, table
from devflow.domain.enums import KnowledgeStatus, Scope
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
    s.set_defaults(handler=cmd_send)

    f = csub.add_parser("search", help="keyword search over messages")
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
    messages = ctx.chat.messages(conv.id, limit=args.limit)
    if args.json:
        emit_json(
            {
                "conversation": conv.model_dump(mode="json"),
                "messages": [m.model_dump(mode="json") for m in messages],
            }
        )
        return 0
    print(f"{conv.title} ({conv.id})")
    for m in messages:
        task = f" [{m.task_id}]" if m.task_id else ""
        print(f"\n{m.role.value}{task} {m.created_at[:19]}\n{m.content}")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else None
    prepared = ctx.chat.prepare(
        args.conversation_id,
        args.message,
        runtime=args.runtime,
        model=args.model,
        effort=args.effort,
        cwd=cwd,
    )
    printer = None if args.quiet else EventPrinter()
    if printer:
        stats = prepared.context.stats()
        print(
            f"task {prepared.task.id}: context {stats['chars']} chars"
            f"{' (trimmed to budget)' if stats['truncated'] else ''}; running on "
            f"{args.runtime} (Ctrl+C cancels)"
        )
    turn = ctx.chat.execute(
        prepared, on_event=printer, cancel=CancelToken(), timeout_seconds=args.timeout
    )
    if turn.summary is None:
        print(turn.assistant_message.content)
        return 1
    return print_summary(turn.summary, printer)


def cmd_search(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    hits = ctx.chat.search(args.text, conversation_id=args.conversation, project=args.project)
    if args.json:
        emit_json(hits)
    else:
        table(
            ["MESSAGE", "CONVERSATION", "ROLE", "TEXT"],
            [
                (m.id, m.conversation_id, m.role.value, m.content[:80].replace("\n", " "))
                for m in hits
            ],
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
