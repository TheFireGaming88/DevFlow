"""Claude Code's own updates: is there a newer version, and installing it when asked.

The newest version is read from the public address the same kind of installation updates
from: a plain GET, the same for everyone. Installing is Claude Code's own command. Facts
from https://code.claude.com/docs/en/setup, .../settings-reference and .../env-vars, tried
with 2.1.355 (read 2026-12-22):

* Native installation (the usual one): ``claude update`` moves the running ``claude.exe``
  aside under another name and puts the new one in its place; what runs goes on, but for a
  moment there is no ``claude.exe`` to start.
* npm: ``claude update`` replaces the files in place, also under a running Claude Code.
* WinGet: Windows locks a running ``claude.exe``, so the upgrade fails while one runs.

So for every kind DevFlow waits until none of its tasks runs Claude Code, and tasks that
start meanwhile wait for the update, which takes about a minute.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from devflow.core.logging_setup import get_logger
from devflow.core.processes import end_tree, launch_command, no_window
from devflow.core.redaction import redact_text
from devflow.errors import InvalidTransitionError
from devflow.runtimes.claude_cli import ClaudeCliAdapter

log = get_logger("runtimes.claude_update")

RELEASES = "https://downloads.claude.ai/claude-code-releases/{channel}"
NPM_TAGS = "https://registry.npmjs.org/-/package/@anthropic-ai/claude-code/dist-tags"
WINGET_PACKAGE = "Anthropic.ClaudeCode"

FIRST_SECONDS = 3.0  # after the start, which asks claude for its version as well
CHECK_SECONDS = 6 * 3600.0
FETCH_SECONDS = 10.0
UPDATE_SECONDS = 1200.0
POLL_SECONDS = 1.0

_VERSION = re.compile(r"\d+\.\d+\.\d+")
_TERMINAL_CODES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

Kind = Literal["native", "npm", "winget"]
Phase = Literal["none", "available", "waiting", "running", "done", "failed"]


def newer(version: str | None, than: str | None) -> bool:
    return bool(version and than) and _numbers(version) > _numbers(than)


def _numbers(version: str | None) -> tuple[int, ...]:
    return tuple(int(n) for n in (version or "").split("."))


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "devflow"})
    with urllib.request.urlopen(request, timeout=FETCH_SECONDS) as response:
        return bytes(response.read(10_000)).decode("utf-8")


def kind_of(exe: str) -> Kind | None:
    """How this copy was installed; None when only its package manager may replace it."""
    path = "/".join([*launch_command(exe), os.path.realpath(exe)]).replace("\\", "/").lower()
    if "/node_modules/" in path:
        return "npm"
    if "/winget/" in path:
        return "winget"
    if "/caskroom/" in path or os.path.realpath(exe).startswith("/usr/"):
        return None  # Homebrew, apt, dnf, apk: they have channels of their own
    return "native"


@dataclass
class Rules:
    """What the user or their organization decided about Claude Code's updates."""

    channel: str = "latest"
    lowest: str | None = None
    highest: str | None = None
    off: bool = False

    def allow(self, version: str) -> bool:
        return not newer(self.lowest, version) and not newer(version, self.highest)


def rules(env: Mapping[str, str], platform: str = sys.platform) -> Rules:
    found = Rules()
    # The organization's file comes last: it wins.
    for path in (_user_settings(env, platform), _managed_settings(env, platform)):
        settings = _read(path)
        if settings.get("autoUpdatesChannel") in ("latest", "stable"):
            found.channel = settings["autoUpdatesChannel"]
        found.lowest = _version(settings.get("minimumVersion")) or found.lowest
        found.highest = _version(settings.get("requiredMaximumVersion")) or found.highest
        given = settings.get("env")
        found.off = found.off or _off(given if isinstance(given, dict) else {})
    found.off = found.off or _off(env)
    return found


def _off(env: Mapping[str, Any]) -> bool:
    # DISABLE_AUTOUPDATER is not here: it stops updates nobody asked for, and leaves
    # `claude update` to the user. DevFlow's button is that same choice.
    return str(env.get("DISABLE_UPDATES") or "0").lower() not in ("0", "false") or bool(
        env.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
    )


def _user_settings(env: Mapping[str, str], platform: str) -> Path | None:
    if env.get("CLAUDE_CONFIG_DIR"):
        return Path(env["CLAUDE_CONFIG_DIR"], "settings.json")
    home = env.get("USERPROFILE" if platform == "win32" else "HOME")
    return Path(home, ".claude", "settings.json") if home else None


def _managed_settings(env: Mapping[str, str], platform: str) -> Path:
    folder = {
        "win32": Path(env.get("ProgramFiles") or r"C:\Program Files", "ClaudeCode"),
        "darwin": Path("/Library/Application Support/ClaudeCode"),
    }.get(platform, Path("/etc/claude-code"))
    return folder / "managed-settings.json"


def _read(path: Path | None) -> dict[str, Any]:
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def _version(value: object) -> str | None:
    text = str(value or "").strip()
    return text if _VERSION.fullmatch(text) else None


class ClaudeUpdate:
    def __init__(self, adapter: ClaudeCliAdapter, busy: Callable[[], bool]) -> None:
        self.adapter = adapter
        self.busy = busy  # whether a task runs
        self.newest: str | None = None  # the newest version this installation may get
        self.phase: Phase = "none"  # of an update the user asked for
        self.detail = ""
        self._lock = threading.Lock()
        self._stopped = threading.Event()

    # --- looking for one ---------------------------------------------------------------

    def watch(self) -> None:
        """Look now and then, until ``stop``. For a thread of its own."""
        wait, again = FIRST_SECONDS, False
        while not self._stopped.wait(wait):
            # Claude Code also updates itself: later the version is read again.
            self.check(refresh=again)
            wait, again = CHECK_SECONDS, True

    def stop(self) -> None:
        self._stopped.set()

    def check(self, *, refresh: bool = False) -> None:
        """Note the newest version. Without a network or an answer everything stays."""
        if not self.adapter.settings.check_updates or self.working():
            return
        installed = self.adapter.describe(refresh=refresh).version
        exe = self.adapter.resolve_executable()
        if installed is None or exe is None:
            return
        known = rules(self.adapter.child_env(effort_requested=False))
        kind = kind_of(exe)
        if known.off or kind is None:
            self.newest = None
            return
        try:
            if kind == "npm":
                newest = _version(json.loads(fetch(NPM_TAGS)).get(known.channel))
            else:
                newest = _version(fetch(RELEASES.format(channel=known.channel)))
        except (OSError, ValueError, AttributeError, http.client.HTTPException) as exc:
            log.debug("no answer about the newest Claude Code: %s", exc)
            return
        log.debug("Claude Code %s is installed (%s), newest: %s", installed, kind, newest)
        with self._lock:
            if self.phase not in ("waiting", "running"):
                self.newest = newest if newest and known.allow(newest) else None
                self.phase = "none"

    # --- installing it -----------------------------------------------------------------

    def working(self) -> bool:
        return self.phase in ("waiting", "running")

    def state(self) -> dict[str, Any]:
        phase = self.phase
        if phase == "none" and self.newest is None:
            return {"state": "none"}
        installed = self.adapter.describe().version
        if phase in ("none", "failed"):
            # Someone may have updated it in the meantime, without this button.
            if not newer(self.newest, installed):
                return {"state": "none"}
            phase = "available" if phase == "none" else phase
        return {
            "state": phase,
            "installed": installed,
            "newest": self.newest,
            "detail": self.detail,
            "command": self._command_by_hand(),
        }

    def start(self) -> None:
        with self._lock:
            if self.working():
                return
            if self.state()["state"] not in ("available", "failed"):
                raise InvalidTransitionError("there is no update of Claude Code to install")
            self.phase, self.detail = "waiting", ""
        threading.Thread(target=self._update, name="devflow-claude-update", daemon=True).start()

    def _update(self) -> None:
        ended: Phase = "failed"
        try:
            while True:
                self.adapter.updating.set()  # from here on no run starts
                if not self.busy():
                    break
                self.adapter.updating.clear()
                if self._stopped.wait(POLL_SECONDS):
                    ended = "none"
                    return
            self.phase = "running"
            before = self.adapter.describe().version
            self.detail = self._run()
            now = self.adapter.describe(refresh=True).version
            # The version tells, not the exit code: "up to date" ends with 0 as well.
            ended = "done" if newer(now, before) else "failed"
            log.info("update of Claude Code %s: %s, now %s", before, ended, now)
        except Exception as exc:
            log.exception("could not update Claude Code")
            self.detail = redact_text(str(exc))
        finally:
            self.adapter.updating.clear()
            self.phase = ended  # last: who sees the end may start a task at once

    def _command_by_hand(self) -> str:
        exe = self.adapter.resolve_executable()
        winget = exe is not None and kind_of(exe) == "winget"
        return f"winget upgrade {WINGET_PACKAGE}" if winget else "claude update"

    def _command(self, exe: str) -> list[str]:
        if kind_of(exe) != "winget":
            return [*launch_command(exe), "update"]
        # `claude update` leaves this one to WinGet. Nobody can answer its questions here.
        return [
            shutil.which("winget") or "winget",
            *("upgrade", "--id", WINGET_PACKAGE, "--exact", "--silent"),
            *("--accept-source-agreements", "--accept-package-agreements"),
            "--disable-interactivity",
        ]

    def _run(self) -> str:
        """Run the update; the last line it printed."""
        exe = self.adapter.resolve_executable()
        if exe is None:
            raise OSError("claude is not there any more")
        # A file, not a pipe: the updater must be able to finish even if DevFlow ends.
        with tempfile.TemporaryFile() as output:
            process = subprocess.Popen(
                self._command(exe),
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                env=self.adapter.child_env(effort_requested=False),
                cwd=Path.home(),  # a project's own Claude Code settings do not count
                creationflags=no_window(),
                start_new_session=sys.platform != "win32",
            )
            try:
                process.wait(UPDATE_SECONDS)
            except subprocess.TimeoutExpired:
                end_tree(process)
                return f"no end after {UPDATE_SECONDS / 60:.0f} minutes"
            output.seek(0)
            text = _TERMINAL_CODES.sub("", output.read().decode("utf-8", errors="replace"))
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        log.info("the update of Claude Code ended with %s: %s", process.returncode, lines[-5:])
        return redact_text(lines[-1])[:300] if lines else f"exit code {process.returncode}"
