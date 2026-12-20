"""Resolve DevFlow's data directory without third-party dependencies.

Precedence: explicit argument, ``DEVFLOW_HOME``, then the platform default:

* Windows: ``%LOCALAPPDATA%\\DevFlow``
* macOS: ``~/Library/Application Support/DevFlow``
* other: ``$XDG_DATA_HOME/devflow`` or ``~/.local/share/devflow``
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path


def default_home(env: Mapping[str, str] | None = None, platform: str | None = None) -> Path:
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if platform.startswith("win"):
        base = env.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "DevFlow"
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "DevFlow"
    xdg = env.get("XDG_DATA_HOME")
    base_path = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base_path / "devflow"


def resolve_home(explicit: str | Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if explicit:
        return Path(explicit).expanduser().resolve()
    if env.get("DEVFLOW_HOME"):
        return Path(env["DEVFLOW_HOME"]).expanduser().resolve()
    return default_home(env)
