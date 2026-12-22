"""``devflow approvals ...``"""

from __future__ import annotations

import argparse
from typing import Any

from devflow.app_context import open_app
from devflow.cli.output import emit_json, table
from devflow.domain.enums import ApprovalState


def register(sub: Any) -> None:
    p = sub.add_parser("approvals", help="review and decide approval requests")
    asub = p.add_subparsers(dest="approvals_command", metavar="<action>", required=True)

    ls = asub.add_parser("list", help="list approval requests (pending by default)")
    ls.add_argument("--all", action="store_true", help="include decided requests")
    ls.add_argument("--task")
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    for name, approve in (("approve", True), ("deny", False)):
        d = asub.add_parser(name, help=f"{name} a pending request")
        d.add_argument("approval_id")
        d.add_argument("--note")
        if approve:
            d.add_argument(
                "--for-task",
                action="store_true",
                help="also allow the same kind of call for the rest of the task",
            )
        d.set_defaults(handler=cmd_decide, approve=approve)


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    state = None if args.all else ApprovalState.PENDING
    items = ctx.approvals.list_approvals(state=state, task_id=args.task)
    if args.json:
        emit_json(items)
        return 0
    table(
        ["ID", "STATE", "CATEGORY", "TASK", "TARGET", "DESCRIPTION"],
        [
            (a.id, a.state.value, a.category.value, a.task_id or "-", a.target, a.description)
            for a in items
        ],
    )
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    approval = ctx.approvals.decide(
        args.approval_id,
        approve=args.approve,
        channel="cli",
        note=args.note,
        for_task=getattr(args, "for_task", False),
    )
    print(f"approval {approval.id} {approval.state.value}")
    if approval.resolution_hint.get("inline"):
        print("the running task was waiting for this and goes on by itself")
    elif approval.state == ApprovalState.APPROVED and approval.task_id:
        print(f"resume the task with: devflow task resume {approval.task_id}")
    return 0
