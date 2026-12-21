"""``devflow retention prune``: remove raw execution artifacts per policy (CONV-008)."""

from __future__ import annotations

import argparse
from typing import Any

from devflow.app_context import open_app
from devflow.cli.output import emit_json
from devflow.storage.retention import describe, prune


def register(sub: Any) -> None:
    p = sub.add_parser("retention", help="apply the [retention] policy to stored artifacts")
    rsub = p.add_subparsers(dest="retention_command", metavar="<action>", required=True)
    pr = rsub.add_parser(
        "prune",
        help="remove raw runtime output and attachment files older than the policy allows",
    )
    pr.add_argument("--dry-run", action="store_true", help="count what would be removed")
    pr.add_argument("--json", action="store_true")
    pr.set_defaults(handler=cmd_prune)


def cmd_prune(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    report = prune(ctx.db, ctx.settings.retention, dry_run=args.dry_run)
    if args.json:
        emit_json(report.as_dict())
    else:
        print(describe(report))
    return 0
