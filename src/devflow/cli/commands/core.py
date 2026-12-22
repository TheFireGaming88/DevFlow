"""``devflow init`` and ``devflow status``."""

from __future__ import annotations

import argparse
from typing import Any

from devflow import __version__
from devflow.app_context import initialize, open_app
from devflow.cli.output import emit_json, kv
from devflow.config.settings import load_settings
from devflow.doctor import run_checks
from devflow.domain.enums import ApprovalState
from devflow.runtimes.usage import last_reading, usage_line
from devflow.storage.db import Database
from devflow.storage.repositories import approvals as approvals_repo


def register(sub: Any) -> None:
    p = sub.add_parser("init", help="create the data directory, config, and database")
    p.set_defaults(handler=cmd_init)

    p = sub.add_parser("doctor", help="check that everything DevFlow needs is here")
    p.add_argument("--connect", action="store_true", help="also contact approved MCP servers")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(handler=cmd_doctor)

    p = sub.add_parser("status", help="report configuration, storage, and runtime status")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(handler=cmd_status)


def cmd_init(args: argparse.Namespace) -> int:
    ctx, applied, wrote = initialize(args.home)
    print(f"DevFlow home: {ctx.settings.home}")
    print(f"config:       {ctx.settings.config_path}{' (created)' if wrote else ''}")
    print(f"database:     {ctx.settings.db_path} (schema v{ctx.db.schema_version()})")
    if applied:
        print(f"applied migrations: {', '.join(str(v) for v in applied)}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = run_checks(args.home, connect=args.connect)
    if args.json:
        emit_json([c.as_dict() for c in checks])
    else:
        for check in checks:
            print(f"[{check.level}] {check.name}: {check.detail}")
            if check.fix:
                print(f"    fix: {check.fix}")
    return 1 if any(c.level == "problem" for c in checks) else 0


def collect_status(home: str | None) -> dict[str, Any]:
    settings = load_settings(home)
    db = Database(settings.db_path)
    info: dict[str, Any] = {
        "version": __version__,
        "home": str(settings.home),
        "config_file": str(settings.config_path),
        "config_file_exists": settings.config_path.exists(),
        "database": str(settings.db_path),
        "database_exists": settings.db_path.exists(),
        "schema_version": None,
        "schema_latest": db.latest_version(),
        "tasks_by_state": {},
        "pending_approvals": 0,
        "routines_configured": [r.name for r in settings.routines],
        "plan_usage": None,
        "execution": None,
    }
    if settings.db_path.exists():
        info["schema_version"] = db.schema_version()
        if info["schema_version"] == info["schema_latest"]:
            ctx = open_app(home)
            with ctx.db.read() as conn:
                rows = conn.execute("SELECT state, COUNT(*) AS n FROM tasks GROUP BY state")
                info["tasks_by_state"] = {r["state"]: r["n"] for r in rows}
                info["pending_approvals"] = len(
                    approvals_repo.list_approvals(conn, state=ApprovalState.PENDING)
                )
                info["plan_usage"] = last_reading(conn)
            info["execution"] = ctx.tasks.run_slots(ctx.settings.execution.max_parallel)
    return info


def slot_lines(execution: dict[str, Any] | None) -> tuple[str | None, list[str]]:
    """Running and waiting tasks: a summary and one line per task (ORC-007)."""
    if execution is None:
        return None, []
    limit = execution["max_parallel"] or "no limit"
    summary = f"{len(execution['running'])} (max_parallel {limit})"
    if execution["waiting"]:
        summary += f", {len(execution['waiting'])} waiting"
    lines = [
        f"  {r['task_id']} runs in {r['workspace'] or 'no folder'} since {r['since']}"
        for r in execution["running"]
    ]
    for w in execution["waiting"]:
        if w.get("reason") == "after":
            lines.append(f"  {w['task_id']} runs after {w['task']} ({w['state']})")
        elif w.get("reason") == "work_tree":
            lines.append(f"  {w['task_id']} waits for {w['holder']} in {w['workspace']}")
        else:
            lines.append(f"  {w['task_id']} waits for a slot ({w.get('running')} running)")
    return summary, lines


def cmd_status(args: argparse.Namespace) -> int:
    info = collect_status(args.home)
    if args.json:
        emit_json(info)
        return 0
    ready = info["database_exists"] and info["schema_version"] == info["schema_latest"]
    running, slot_details = slot_lines(info["execution"])
    kv(
        [
            ("devflow", info["version"]),
            ("home", info["home"]),
            ("config", info["config_file"] + ("" if info["config_file_exists"] else " (missing)")),
            (
                "database",
                f"{info['database']} (schema v{info['schema_version']}/{info['schema_latest']})"
                if info["database_exists"]
                else f"{info['database']} (missing: run 'devflow init')",
            ),
            ("ready", "yes" if ready else "no"),
            (
                "tasks",
                ", ".join(f"{k}={v}" for k, v in sorted(info["tasks_by_state"].items())) or "none",
            ),
            ("pending approvals", info["pending_approvals"]),
            ("routine profiles", ", ".join(info["routines_configured"]) or "none"),
            ("plan usage", usage_line(info["plan_usage"])),
            *([("running", running)] if running else []),
        ]
    )
    for line in slot_details:
        print(line)
    return 0 if ready else 1
