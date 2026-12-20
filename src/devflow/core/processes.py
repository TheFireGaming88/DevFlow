"""Checks on processes DevFlow started in an earlier run (read only, never signals)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def process_running(pid: int, *, name_hint: str | None = None) -> bool | None:
    """Whether process ``pid`` exists: True, False, or None when it cannot be told.

    On Linux the command line is compared with ``name_hint`` so that a reused pid of
    an unrelated program does not count. Windows is not checked (None): signal 0
    there would end the process instead of probing it.
    """
    if pid <= 0:
        return False
    if sys.platform == "win32":
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass  # exists, owned by another user
    except OSError:
        return None
    cmdline = Path(f"/proc/{pid}/cmdline")
    if name_hint and cmdline.exists():
        try:
            return name_hint in cmdline.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            return True
    return True
