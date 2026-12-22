"""Finding programs on the DevFlow host, the way DevFlow itself would run them."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from devflow.core.processes import no_window

VERSION_TIMEOUT = 5
# Programs whose ``--version`` only prints their version: the Roblox tools inspection
# reports, and common ones seen to do so. DevFlow asks no other program, so a
# project's own scripts are never run an extra time.
VERSIONED_PROGRAMS = frozenset(
    {
        "rojo",
        "stylua",
        "selene",
        "wally",
        "lune",
        "luau-lsp",
        "python",
        "git",
        "node",
        "npm",
        "cargo",
        "ruff",
        "mypy",
        "pytest",
    }
)
_PYTHON = re.compile(r"python(\d+(\.\d+)?)?")


def find_program(program: str, cwd: Path | None) -> str | None:
    """The path of ``program``: a relative path is resolved against ``cwd``, a bare
    name is looked up on PATH. None when it is not there or not executable."""
    if not program:
        return None
    if os.sep in program or (os.altsep and os.altsep in program):
        path = Path(program)
        if not path.is_absolute() and cwd is not None:
            path = cwd / path
        return str(path) if path.is_file() and os.access(path, os.X_OK) else None
    return shutil.which(program)


def program_found(command: list[str], cwd: Path | None) -> bool:
    """Whether a check's program exists, resolved the way the check will run it."""
    return bool(command) and find_program(command[0], cwd) is not None


def tool_version(path: str, cwd: Path) -> str | None:
    """The first line ``<path> --version`` prints, or None if it fails."""
    try:
        done = subprocess.run(
            [path, "--version"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=VERSION_TIMEOUT,
            check=False,
            creationflags=no_window(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = (done.stdout or done.stderr or "").strip().splitlines()
    return lines[0][:80] if done.returncode == 0 and lines else None


def program_version(program: str, cwd: Path | None) -> str | None:
    """The version of a check's program when it is one DevFlow knows to ask (EXP-001),
    as "name version"; None for any other program or when it cannot tell."""
    name = Path(program).name.lower().removesuffix(".exe")
    if _PYTHON.fullmatch(name):
        name = "python"
    if name not in VERSIONED_PROGRAMS:
        return None
    path = find_program(program, cwd)
    if path is None:
        return None
    line = tool_version(path, cwd if cwd is not None and cwd.is_dir() else Path.cwd())
    if line and not line.lower().startswith(name):
        line = f"{name} {line}"
    return line
