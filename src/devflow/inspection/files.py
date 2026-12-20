"""Bounded, read-only walks over a project folder."""

from __future__ import annotations

import json
import os
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# Folders that hold installed packages, builds or tool state, not the project's code.
SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "Packages",
        "DevPackages",
        "ServerPackages",
        ".venv",
        "venv",
        "__pycache__",
        "target",
        "build",
        "dist",
    }
)
MAX_FILES = 20_000


def walk(root: Path, suffixes: tuple[str, ...]) -> Iterator[Path]:
    """Files under ``root`` with one of ``suffixes``, skipping SKIP_DIRS; at most MAX_FILES."""
    seen = 0
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(names):
            seen += 1
            if seen > MAX_FILES:
                return
            if name.endswith(suffixes):
                yield Path(current) / name


def head(path: Path, size: int = 200) -> str:
    try:
        with path.open("rb") as fh:
            return fh.read(size).decode("utf-8", "replace")
    except OSError:
        return ""


def read_toml(path: Path, warnings: list[str], rel: str) -> dict[str, Any] | None:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        warnings.append(f"{rel}: not readable as TOML ({exc})")
        return None


def read_json(path: Path, warnings: list[str], rel: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        warnings.append(f"{rel}: not readable as JSON ({exc})")
        return None
