"""``devflow capability ...``: review and approve a project's MCP servers."""

from __future__ import annotations

import argparse
from typing import Any

from devflow.app_context import open_app
from devflow.capabilities.skills import executable_parts
from devflow.capabilities.usage import MAX_TASKS, capability_map
from devflow.cli.commands.connect import POLICY_TEXT, print_probe, print_tools
from devflow.cli.output import emit_json, kv, table
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability
from devflow.mcp.client import DEFAULT_TIMEOUT
from devflow.storage.repositories import projects as projects_repo


def register(sub: Any) -> None:
    p = sub.add_parser(
        "capability", help="review a project's MCP servers (and approve them) and its skills"
    )
    csub = p.add_subparsers(dest="capability_command", metavar="<action>", required=True)

    sc = csub.add_parser(
        "scan", help="read the project's .mcp.json and .claude/skills (enables nothing)"
    )
    sc.add_argument("project", help="project id or name")
    sc.add_argument("--json", action="store_true")
    sc.set_defaults(handler=cmd_scan)

    ls = csub.add_parser("list", help="list known capabilities")
    ls.add_argument("--project")
    ls.add_argument("--status", choices=[s.value for s in CapabilityStatus])
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(handler=cmd_list)

    sh = csub.add_parser("show", help="what a capability would run, before you approve it")
    sh.add_argument("capability_id")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(handler=cmd_show)

    ap = csub.add_parser("approve", help="enable it for the project's runs as defined now")
    ap.add_argument("capability_id")
    ap.add_argument("--note")
    ap.set_defaults(handler=cmd_approve)

    di = csub.add_parser("disable", help="stop passing it to runs")
    di.add_argument("capability_id")
    di.add_argument("--reason")
    di.set_defaults(handler=cmd_disable)

    rj = csub.add_parser("reject", help="mark it as not to be used")
    rj.add_argument("capability_id")
    rj.add_argument("--reason", required=True)
    rj.set_defaults(handler=cmd_reject)

    te = csub.add_parser("test", help="connect to an approved server and list its tools")
    te.add_argument("capability_id")
    te.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    te.add_argument("--json", action="store_true")
    te.set_defaults(handler=cmd_test)

    po = csub.add_parser("policy", help="what tasks may do with its tools without asking")
    po.add_argument("capability_id")
    po.add_argument("policy", choices=sorted(POLICY_TEXT))
    po.set_defaults(handler=cmd_policy)

    mp = csub.add_parser(
        "map", help="which MCP servers tasks had and used, and how those tasks ended"
    )
    mp.add_argument("--project", help="only this project's tasks")
    mp.add_argument("--limit", type=int, default=MAX_TASKS, help="newest tasks to read")
    mp.add_argument("--json", action="store_true")
    mp.set_defaults(handler=cmd_map)


def _state(cap: Capability) -> str:
    if cap.kind == CapabilityKind.SKILL:
        return "listed (gone)" if not cap.present else "listed (Claude Code loads it)"
    if not cap.present:
        return f"{cap.status.value} (missing)"
    if cap.enabled:
        return "approved (enabled)"
    return cap.status.value


def cmd_scan(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    report = ctx.capabilities.scan(args.project)
    if args.json:
        emit_json(report.__dict__)
        return 0
    print(f"scanned {report.source}")
    for label, names in (
        ("new", report.added),
        ("changed (needs approval again)", report.changed),
        ("unchanged", report.unchanged),
        ("no longer listed", report.missing),
    ):
        if names:
            print(f"  {label}: {', '.join(names)}")
    for warning in report.warnings:
        print(f"  warning: {warning}")
    if not (report.added or report.changed or report.unchanged):
        print("  no MCP servers or skills found")
    print("MCP servers: nothing is enabled until you run `devflow capability approve <id>`")
    if any(n.startswith("skill ") for n in [*report.added, *report.changed, *report.unchanged]):
        print("skills: Claude Code loads the project's skills itself; they are listed for review")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    caps = ctx.capabilities.list_capabilities(
        project=args.project, status=CapabilityStatus(args.status) if args.status else None
    )
    if args.json:
        emit_json(caps)
    else:
        table(
            ["ID", "PROJECT", "NAME", "TRANSPORT", "STATE"],
            [(c.id, c.project_id, c.name, c.transport, _state(c)) for c in caps],
        )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cap = ctx.capabilities.get(args.capability_id)
    if args.json:
        emit_json(cap)
        return 0
    s = cap.summary
    if cap.kind == CapabilityKind.SKILL:
        parts = executable_parts(s)
        kv(
            [
                ("id", cap.id),
                ("name", cap.name),
                ("kind", f"skill ({cap.transport})"),
                ("state", _state(cap)),
                ("source", cap.source),
                ("description", s.get("description") or "-"),
                ("files", s.get("files", 0)),
                ("can run things", "; ".join(parts) if parts else "no (instructions only)"),
                ("allowed-tools", ", ".join(s.get("allowed_tools") or []) or "-"),
                ("Claude may load it", "yes" if s.get("model_invocation") else "only when asked"),
                ("fingerprint", cap.fingerprint),
            ]
        )
        return 0
    rows: list[tuple[str, Any]] = [
        ("id", cap.id),
        ("name", cap.name),
        ("kind", cap.kind.value),
        ("state", _state(cap)),
        ("reason", cap.status_reason or "-"),
        ("source", cap.source),
        ("transport", cap.transport),
        ("runs a local program", "yes" if s.get("executable") else "no"),
    ]
    if "command" in s:
        rows.append(("command", " ".join([s["command"], *s.get("args", [])])))
        rows.append(("resolves to", s.get("resolved_command") or "(not found on PATH)"))
    if "package" in s:
        pinned = "pinned" if s.get("package_pinned") else "NOT pinned to a version"
        rows.append(("package", f"{s['package']} ({pinned})"))
    if "url" in s:
        rows.append(("url", s["url"]))
    for key, label in (("env_names", "env vars"), ("header_names", "headers")):
        if s.get(key):
            rows.append((label, ", ".join(s[key]) + " (values not shown)"))
    if s.get("other_keys"):
        rows.append(("other settings", ", ".join(s["other_keys"])))
    rows.append(("tool policy", f"{cap.tool_policy} ({POLICY_TEXT[cap.tool_policy]})"))
    if cap.probe:
        outcome = "connected" if cap.probe.get("ok") else f"failed: {cap.probe.get('error')}"
        rows.append(("last test", f"{cap.probed_at}: {outcome}"))
    rows.append(("fingerprint", cap.fingerprint))
    kv(rows)
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cap = ctx.capabilities.approve(args.capability_id, note=args.note)
    print(f"{cap.name} approved for project {cap.project_id} (fingerprint {cap.fingerprint[:12]})")
    if cap.summary.get("executable"):
        print("it runs a local program on this machine when a task in this project starts")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    result = ctx.capabilities.test(args.capability_id, timeout=args.timeout)
    if args.json:
        emit_json(result.as_dict())
    else:
        print_probe(result)
        if result.ok:
            print_tools(ctx.capabilities.get(args.capability_id))
    return 0 if result.ready else 1


def cmd_policy(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cap = ctx.capabilities.set_tool_policy(args.capability_id, args.policy)
    print(f"{cap.name}: {cap.tool_policy} ({POLICY_TEXT[cap.tool_policy]})")
    return 0


def cmd_disable(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cap = ctx.capabilities.disable(args.capability_id, reason=args.reason)
    print(f"{cap.name} {cap.status.value}")
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    cap = ctx.capabilities.reject(args.capability_id, reason=args.reason)
    print(f"{cap.name} {cap.status.value}")
    return 0


def cmd_map(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = None
    if args.project:
        with ctx.db.read() as conn:
            project_id = projects_repo.find(conn, args.project).id
    result = capability_map(ctx.db, project_id=project_id, limit=args.limit)
    if args.json:
        emit_json(result.as_dict())
        return 0
    print(f"{result.tasks} task(s) with a runtime session read")
    if not result.servers and not result.unattributed:
        print("no MCP server was reported or used in them")
        return 0
    for server in result.servers:
        print(server.line())
        if server.tools:
            tools = sorted(server.tools.items(), key=lambda kv: (-kv[1], kv[0]))
            print("  tools: " + ", ".join(f"{name} x{n}" for name, n in tools))
    if result.unattributed:
        print(
            "MCP tools of no reported server: "
            + ", ".join(f"{name} x{n}" for name, n in sorted(result.unattributed.items()))
        )
    return 0
