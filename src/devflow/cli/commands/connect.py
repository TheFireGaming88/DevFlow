"""``devflow connect``, ``devflow secret`` and ``devflow mcp-server``."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from typing import Any

from devflow.app_context import open_app
from devflow.capabilities.apps import APPS, get_app
from devflow.cli.output import emit_json, table
from devflow.config.secrets import SecretStore
from devflow.domain.models import Capability
from devflow.errors import ValidationError
from devflow.mcp import maya_startup
from devflow.mcp.client import ProbeResult
from devflow.mcp.maya_port import DEFAULT_PORT

POLICY_TEXT = {
    "ask": "every tool needs your approval",
    "read": "tools that only read run by themselves, the others need your approval",
    "all": "every tool runs without asking",
}


def register(sub: Any) -> None:
    p = sub.add_parser("connect", help="connect Roblox Studio or Maya to a project")
    p.add_argument("app", nargs="?", choices=sorted(APPS), help="without it: list them")
    p.add_argument("--project", help="project id or name")
    p.add_argument(
        "--entry-file",
        help="file with the mcp.json entry copied in Maya ('-' reads standard input)",
    )
    p.add_argument("--port", type=int, help="maya-scripts: the command port opened in Maya")
    p.add_argument(
        "--allow",
        choices=sorted(POLICY_TEXT),
        help="what tasks may do without asking (default depends on the application)",
    )
    p.add_argument(
        "--at-startup",
        action="store_true",
        help="maya-scripts: open the connection each time Maya starts (edits userSetup.py)",
    )
    p.add_argument("--replace", action="store_true", help="overwrite an entry you wrote yourself")
    p.add_argument("--no-test", action="store_true", help="do not try the connection now")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_connect)

    s = sub.add_parser("secret", help="store a value for ${DEVFLOW_SECRET_NAME} in .mcp.json")
    s.add_argument("name", help="A-Z, 0-9 and _")
    s.set_defaults(handler=cmd_secret)

    m = sub.add_parser("mcp-server", help="run a DevFlow MCP server on stdio (started by tasks)")
    m.add_argument(
        "server", choices=["approvals", "library", "maya", "media", "studio", "studio-link"]
    )
    m.add_argument("--port", type=int, default=DEFAULT_PORT)
    m.add_argument(
        "--folder", help="media, library, studio: the project folder (default: this one)"
    )
    m.set_defaults(handler=cmd_mcp_server)


def cmd_connect(args: argparse.Namespace) -> int:
    if args.app is None:
        for app in APPS.values():
            print(f"{app.id}: {app.title}\n  {app.summary}")
            for number, step in enumerate(app.steps, 1):
                print(f"  {number}. {step}")
            print(f"  then: devflow connect {app.id} --project NAME\n  docs: {app.docs}\n")
        return 0
    if not args.project:
        raise ValidationError("name the project: --project NAME (see `devflow project list`)")
    ctx = open_app(args.home)
    app = get_app(args.app)
    if args.at_startup:
        if app.id != "maya-scripts":
            raise ValidationError("--at-startup is for maya-scripts")
        known = maya_startup.versions()
        if not known:
            raise ValidationError("no Maya was started on this computer yet; open it once")
        port = args.port or DEFAULT_PORT
        for version in known:
            maya_startup.set_startup(version.version, True, port=port)
            print(f"Maya {version.version} opens the connection from its next start on")
    done = ctx.capabilities.connect_app(
        args.project,
        app.id,
        entry=_entry(args.entry_file, app.steps) if app.needs_entry else None,
        port=args.port,
        policy=args.allow,
        replace=args.replace,
        test=not args.no_test,
    )
    if args.json:
        emit_json(
            {
                "capability": done.capability.model_dump(mode="json"),
                "change": done.change,
                "file": done.file,
                "notes": done.notes,
                "test": done.probe.as_dict() if done.probe else None,
            }
        )
        return 0 if done.probe is None or done.probe.ready else 1
    print(f"{app.title}: {done.capability.name} {done.change} in {done.file} and approved")
    policy = done.capability.tool_policy
    if app.id == "maya-scripts":
        asks = "without asking" if policy == "all" else "only after you approve each one"
        print(f"tool policy: scripts run {asks}")
    else:
        print(f"tool policy: {policy} ({POLICY_TEXT[policy]})")
    for note in done.notes:
        print(f"note: {note}")
    if done.probe is None:
        return 0
    print_probe(done.probe)
    if not done.probe.ready:
        print("in the application:")
        for number, step in enumerate(app.steps, 1):
            print(f"  {number}. {step}")
        print(f"then try again: devflow capability test {done.capability.id}")
        return 1
    return 0


def _entry(source: str | None, steps: tuple[str, ...]) -> str:
    if source and source != "-":
        return Path(source).read_text(encoding="utf-8-sig")
    if sys.stdin.isatty():
        for number, step in enumerate(steps, 1):
            print(f"  {number}. {step}")
        print("Paste the entry, then an empty line:")
        lines: list[str] = []
        while True:
            try:
                line = input()
            except EOFError:
                break
            if not line.strip() and lines:
                break
            lines.append(line)
        return "\n".join(lines)
    return sys.stdin.read()


def print_probe(result: ProbeResult) -> None:
    if not result.ok:
        print(f"test: not connected: {result.error}")
        return
    server = " ".join(v for v in (result.server_name, result.server_version) if v)
    print(f"test: connected to {server or 'the server'}, {len(result.tools)} tool(s)")
    if result.call_text:
        label = "the application is not ready" if result.call_failed else "it says"
        print(f"  {label}: {result.call_text.strip()[:600]}")


def print_tools(cap: Capability) -> None:
    tools = (cap.probe or {}).get("tools") or []
    if tools:
        table(
            ["TOOL", "ONLY READS", "DESCRIPTION"],
            [
                (
                    t["name"],
                    {True: "yes", False: "no", None: "not said"}[t.get("read_only")],
                    " ".join(str(t.get("description") or "").split())[:80],
                )
                for t in tools
            ],
        )


def cmd_secret(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    value = getpass.getpass(f"value for {args.name}: ") if sys.stdin.isatty() else sys.stdin.read()
    where = ctx.capabilities.secrets.set(args.name, value)
    print(f"stored in {where}; use {SecretStore.placeholder(args.name)} in .mcp.json")
    return 0


def cmd_mcp_server(args: argparse.Namespace) -> int:
    from devflow import desktop_help
    from devflow.mcp.approval_server import ApprovalTools
    from devflow.mcp.library_server import LibraryTools
    from devflow.mcp.maya_server import MayaTools
    from devflow.mcp.media_server import MediaTools
    from devflow.mcp.server import serve
    from devflow.mcp.studio_link import Studio
    from devflow.mcp.studio_proxy import StudioProxy
    from devflow.mcp.studio_server import StudioTools
    from devflow.media.results import EVENT as MADE_EVENT
    from devflow.orchestrator.images import root as images_root
    from devflow.policy.inline import InlineApprovals
    from devflow.repertoire.library import Library
    from devflow.storage.repositories import attachments as attachments_repo

    if args.server == "studio-link":
        proxy = StudioProxy(json.loads(os.environ["DEVFLOW_STUDIO_SERVER"]))
        try:
            serve(proxy)
        finally:
            proxy.close()
        return 0
    ctx = open_app(args.home)
    asker = InlineApprovals(
        ctx.approvals,
        task_id=os.environ.get("DEVFLOW_TASK_ID") or None,
        session_id=os.environ.get("DEVFLOW_SESSION_ID") or None,
    )
    if args.server == "approvals":
        serve(ApprovalTools(asker))
    elif args.server == "media":
        task = ctx.tasks.get(asker.task_id) if asker.task_id else None
        attached = task and task.conversation_id

        def made(file: str, used: list[str]) -> None:
            if task is not None:
                ctx.tasks.add_event(task.id, MADE_EVENT, {"file": file, "used": used})

        serve(
            MediaTools(
                asker,
                home=ctx.settings.db_path.parent,
                root=Path(args.folder or Path.cwd()),
                captures=images_root(ctx.settings.db_path) / task.id if task else None,
                attached=attachments_repo.root(ctx.settings.db_path) / attached
                if attached
                else None,
                ask=os.environ.get("DEVFLOW_MEDIA_ASK") != "0",
                made=made,
                icon_folders=lambda: desktop_help.icon_folders(ctx.settings.home),
            )
        )
    elif args.server == "library":
        task = ctx.tasks.get(asker.task_id) if asker.task_id else None

        def tell(kind: str, payload: dict[str, Any]) -> None:
            if task is not None:
                ctx.tasks.add_event(task.id, kind, payload)

        serve(LibraryTools(ctx.db, root=Path(args.folder or Path.cwd()), task=task, tell=tell))
    elif args.server == "studio":
        # The connection to Studio as the task's project has it, filled in by the run.
        definition = json.loads(os.environ.get("DEVFLOW_STUDIO_SERVER") or "{}")
        studio = Studio(definition)
        try:
            serve(
                StudioTools(
                    asker,
                    studio,
                    project=Path(args.folder or Path.cwd()),
                    library=Library(ctx.db),
                )
            )
        finally:
            studio.close()
    else:
        ask = os.environ.get("DEVFLOW_MAYA_ASK") != "0"
        serve(MayaTools(asker, port=args.port, ask=ask))
    return 0
