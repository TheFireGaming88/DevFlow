"""Things the interface does on this computer for the user: Claude Code's installer and
sign-in in a window of their own, a folder dialog, and the interface preferences.

Installing and signing in stay Anthropic's own programs and pages; DevFlow only opens
them and never sees a password or a token.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from devflow.core.processes import launch_command, no_window, own_command
from devflow.errors import RuntimeUnavailableError
from devflow.mcp.maya_startup import documents_folder
from devflow.media.icons import collections

# https://code.claude.com/docs/en/setup (read 2026-12-22)
INSTALL_WINDOWS = "irm https://claude.ai/install.ps1 | iex"
INSTALL_OTHER = "curl -fsSL https://claude.ai/install.sh | bash"
SIGN_IN = "claude auth login"  # https://code.claude.com/docs/en/cli-reference
DIALOG_SECONDS = 600
PAUSE = "Write-Host ''; Read-Host 'Finished. Press Enter to close this window'"

Action = Literal["install", "login"]
Start = Callable[..., Any]


def _quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def open_folder(
    folder: Path, *, platform: str = sys.platform, start: Start = subprocess.Popen
) -> None:
    """Show a folder in the computer's own file window."""
    if not folder.is_dir():
        raise RuntimeUnavailableError(f"this folder does not exist: {folder}")
    program = {"win32": "explorer.exe", "darwin": "open"}.get(platform, "xdg-open")
    try:
        start([program, str(folder)], stdin=subprocess.DEVNULL)
    except OSError as exc:
        raise RuntimeUnavailableError(f"could not open the folder {folder}: {exc}") from exc


def claude_setup(
    action: Action,
    *,
    executable: str | None,
    platform: str = sys.platform,
    start: Start = subprocess.Popen,
) -> dict[str, Any]:
    """Open Claude Code's installer or sign-in in a new terminal window (Windows).

    Elsewhere there is no window to rely on, so the answer holds the command to run.
    """
    if action == "install":
        command = INSTALL_WINDOWS if platform == "win32" else INSTALL_OTHER
        # In a PowerShell of its own: the installer ends its session when it fails, and
        # the window must stay open for the reason to be read.
        script = f"powershell.exe -NoProfile -NoLogo -Command {_quoted(command)}"
    else:
        command = SIGN_IN
        if executable is None:
            raise RuntimeUnavailableError("install Claude Code first, then sign in")
        script = "& " + " ".join(
            _quoted(part)
            for part in [*launch_command(executable, platform=platform), "auth", "login"]
        )
    if platform != "win32":
        return {
            "started": False,
            "command": command,
            "detail": "Run this command in a terminal, then check again.",
        }
    start(
        ["powershell.exe", "-NoProfile", "-NoLogo", "-Command", f"{script}; {PAUSE}"],
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        cwd=str(Path.home()),
    )
    return {
        "started": True,
        "command": command,
        "detail": "A window opened. Follow it to the end, then check again.",
    }


# --- choosing a folder ----------------------------------------------------------------


def ask_folder(start_in: str | None = None) -> dict[str, Any]:
    """Show the system's folder dialog. Runs in a process of its own (``pick-folder``),
    because the dialog needs that process's main thread."""
    try:
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
    except Exception:  # no Tk, or no screen
        return {"path": None, "available": False}
    try:
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()
        chosen = filedialog.askdirectory(
            parent=root, mustexist=True, title="DevFlow", initialdir=start_in or str(Path.home())
        )
    finally:
        root.destroy()
    return {"path": str(Path(chosen)) if chosen else None, "available": True}


def pick_folder(run: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    own = own_command("pick-folder")
    try:
        done = run(
            [own["command"], *own["args"]],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DIALOG_SECONDS,
            stdin=subprocess.DEVNULL,
            check=False,
            creationflags=no_window(),
        )
        answer = json.loads(done.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {"path": None, "available": False}
    if not isinstance(answer, dict):
        return {"path": None, "available": False}
    path = answer.get("path")
    return {
        "path": path if isinstance(path, str) else None,
        "available": answer.get("available") is True,
    }


# --- preferences ------------------------------------------------------------------------


class Preferences(BaseModel):
    """How the interface looks. The language never affects how requests are handled."""

    model_config = ConfigDict(extra="forbid")

    theme: Literal["system", "light", "dark"] = "system"
    language: Literal["system", "it", "en"] = "system"
    icons: str = ""  # the user's folder of icons; empty: DevFlow looks for one


def icon_folders(home: Path) -> list[Path]:
    """Where the user's own icons are: the folder they chose, or one that says so by its name
    in their documents, pictures or downloads."""
    documents = documents_folder()
    places = [documents, Path.home() / "Pictures", Path.home() / "Downloads"]
    return collections(load_preferences(home).icons, places)


def load_preferences(home: Path) -> Preferences:
    try:
        return Preferences.model_validate_json((home / "preferences.json").read_text("utf-8"))
    except (OSError, ValidationError):
        return Preferences()


def save_preferences(home: Path, changes: dict[str, Any]) -> Preferences:
    current = load_preferences(home).model_dump()
    updated = Preferences.model_validate({**current, **changes})
    path = home / "preferences.json"
    part = path.with_suffix(".part")
    part.write_text(updated.model_dump_json(indent=1), "utf-8")
    os.replace(part, path)
    return updated
