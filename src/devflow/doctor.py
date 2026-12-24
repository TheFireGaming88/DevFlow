"""``devflow doctor``: is everything here that DevFlow needs, and what to do if not."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from devflow import __version__
from devflow.app_context import open_app
from devflow.capabilities.apps import BY_SERVER
from devflow.config.settings import load_settings
from devflow.core.processes import no_window
from devflow.domain.enums import CapabilityKind
from devflow.errors import DevFlowError
from devflow.media import tools
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI
from devflow.storage.db import Database

Level = Literal["ok", "warning", "problem"]
WEB_MODULES = ("fastapi", "uvicorn", "cryptography", "segno")
CLAUDE_FIXES = {
    "missing": "install Claude Code (https://code.claude.com/docs/en/setup), then run "
    "`claude auth login`",
    "outdated": "install the current Claude Code (https://code.claude.com/docs/en/setup)",
    "signed_out": "run `claude auth login`",
    "no_answer": "try again; if it stays so, install Claude Code again "
    "(https://code.claude.com/docs/en/setup)",
}


@dataclass(frozen=True)
class Check:
    name: str
    level: Level
    detail: str
    fix: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_checks(home: str | Path | None = None, *, connect: bool = False) -> list[Check]:
    """Every check; ``connect`` also contacts the approved MCP servers now."""
    checks = [
        Check(
            "DevFlow",
            "ok",
            f"{__version__} on Python {platform.python_version()}, {platform.platform()}",
        ),
        _git(),
        _web(),
    ]
    try:
        settings = load_settings(home)
    except DevFlowError as exc:
        return [*checks, Check("config", "problem", str(exc), "correct config.toml")]
    storage = _storage(Database(settings.db_path), settings.home)
    checks.append(storage)
    if storage.level == "problem":
        return checks
    ctx = open_app(home)
    checks.append(_media(settings.db_path.parent))
    status = ctx.runtimes.get(CLAUDE_CLI).describe(refresh=True)
    checks.append(
        Check(
            "Claude Code",
            "ok" if status.available else "problem",
            f"{status.version or 'no version'}: {status.detail}",
            None if status.available else CLAUDE_FIXES[status.problem or "missing"],
        )
    )
    checks += [Check("Claude Code", "warning", w) for w in status.warnings]
    checks.append(Check("secrets", "ok", f"kept in {ctx.capabilities.secrets.where}"))
    for cap in ctx.capabilities.list_capabilities():
        if cap.kind == CapabilityKind.SKILL or not cap.present or not cap.enabled:
            continue
        name = f"MCP server {cap.name}"
        test = f"devflow capability test {cap.id}"
        if connect:
            try:
                ctx.capabilities.test(cap.id)
            except DevFlowError as exc:
                checks.append(Check(name, "problem", str(exc), test))
                continue
            cap = ctx.capabilities.get(cap.id)
        probe = cap.probe or {}
        if not probe:
            checks.append(Check(name, "warning", "approved, never tested", test))
        elif probe.get("ready", probe.get("ok")):
            tools = len(probe.get("tools") or [])
            checks.append(Check(name, "ok", f"connected at {cap.probed_at}, {tools} tool(s)"))
        else:
            reason = str(probe.get("error") or probe.get("call_text") or "not connected")
            app = BY_SERVER.get(cap.name)
            steps = " ".join(app.steps) if app else None
            checks.append(Check(name, "warning", f"{cap.probed_at}: {reason[:400]}", steps or test))
    return checks


def _git() -> Check:
    exe = shutil.which("git")
    if exe is None:
        return Check(
            "git",
            "warning",
            "not found. It is optional: DevFlow keeps its own copies to undo what a task changed",
            "only if you want versions of your project: install Git (https://git-scm.com/downloads)",
        )
    try:
        out = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=no_window(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return Check("git", "warning", f"{exe} does not run: {exc}")
    return Check("git", "ok", out.stdout.strip())


def _web() -> Check:
    missing = [m for m in WEB_MODULES if importlib.util.find_spec(m) is None]
    if missing:
        return Check(
            "web chat",
            "problem",
            f"{' and '.join(missing)} not installed",
            f'{sys.executable} -m pip install "devflow[web]"',
        )
    return Check("web chat", "ok", "installed; DevFlow's icon or `devflow app` opens it")


def _media(home: Path) -> Check:
    try:
        drawn = tools.browsers()[0]
    except DevFlowError as exc:
        return Check("pictures and videos", "warning", str(exc))
    ffmpeg = tools.ffmpeg(home)
    made = f"FFmpeg {ffmpeg}" if ffmpeg else "FFmpeg is fetched the first time, after your yes"
    return Check("pictures and videos", "ok", f"drawn with {drawn}; {made}")


def _storage(db: Database, home: Path) -> Check:
    if not db.path.exists():
        return Check("data", "problem", f"no database in {home}", "devflow init")
    try:
        version, latest = db.schema_version(), db.latest_version()
        if version < latest:
            detail = f"{home} has schema v{version}, this version needs v{latest}"
            return Check("data", "problem", detail, "devflow init")
        db.check_ready()
    except DevFlowError as exc:
        return Check("data", "problem", str(exc))
    return Check("data", "ok", f"{home} (schema v{version})")
