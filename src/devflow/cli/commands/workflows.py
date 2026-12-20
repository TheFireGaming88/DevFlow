"""``devflow workflow ...``"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.cli.output import emit_json, table
from devflow.domain.workflow import load_workflow_file, workflow_json_schema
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
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)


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
    if args.json:
        emit_json(items)
    else:
        table(
            ["WORKFLOW", "VERSION", "STATUS", "CREATED"],
            [(w.workflow_id, w.version, w.status.value, w.created_at[:19]) for w in items],
        )
    return 0
