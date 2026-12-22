"""Starting programs and checking on them, on POSIX and Windows.

``process_running`` only reads: it never signals the process.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

# The last line of an npm command shim: "%dp0%\\node_modules\\pkg\\cli.js" %*
_SHIM_TARGET = re.compile(r'"%(?:~dp0|dp0%)[\\/]?([^"%]+)"\s+%\*')


def launch_command(exe: str, *, platform: str = sys.platform) -> list[str]:
    """The argument list that starts ``exe``.

    On Windows a ``.cmd`` or ``.bat`` runs through cmd.exe, which parses the
    arguments a second time and mangles JSON or text with ``& | < > ^ %``. npm
    installs ``claude`` as such a shim, so its real target is started instead.
    """
    if platform != "win32" or Path(exe).suffix.lower() not in (".cmd", ".bat"):
        return [exe]
    try:
        text = Path(exe).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [exe]
    targets = _SHIM_TARGET.findall(text)
    if not targets:
        return [exe]
    folder = Path(exe).parent
    target = folder / targets[-1].replace("\\", "/")
    if not target.is_file():
        return [exe]
    if target.suffix.lower() == ".exe":
        return [str(target)]
    if target.suffix.lower() in (".js", ".cjs", ".mjs"):
        beside = folder / "node.exe"
        node = str(beside) if beside.is_file() else shutil.which("node")
        if node:
            return [node, str(target)]
    return [exe]


def process_running(pid: int, *, name_hint: str | None = None) -> bool | None:
    """Whether process ``pid`` exists: True, False, or None when it cannot be told.

    On Linux the command line, and on Windows the program's path, is compared with
    ``name_hint`` so that a reused pid of an unrelated program does not count.
    """
    if pid <= 0:
        return False
    if sys.platform == "win32":
        return _windows_process_running(pid, name_hint)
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


def _windows_process_running(pid: int, name_hint: str | None) -> bool | None:
    # Signal 0 would end the process on Windows, so the process is opened for a query.
    if sys.platform != "win32":  # pragma: no cover - keeps the type checker on one branch
        return None
    import ctypes
    from ctypes import wintypes

    query_limited, access_denied, invalid_parameter, still_active = 0x1000, 5, 87, 259
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(query_limited, False, pid)
    if not handle:
        error = ctypes.get_last_error()
        if error == invalid_parameter:
            return False
        return True if error == access_denied else None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        if code.value != still_active:
            return False
        size = wintypes.DWORD(32768)
        name = ctypes.create_unicode_buffer(size.value)
        if name_hint and kernel32.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
            # npm's claude runs inside node.exe.
            program = Path(name.value).stem.lower()
            return program in (Path(name_hint).stem.lower(), "node")
        return True
    finally:
        kernel32.CloseHandle(handle)


def own_command(*args: str) -> dict[str, Any]:
    """An MCP server entry that starts this same DevFlow installation.

    ``-P`` keeps Python from importing modules out of the folder it starts in, which is
    the user's project and may hold a ``json.py`` or a ``devflow`` folder of its own.
    """
    return {"command": sys.executable, "args": ["-P", "-m", "devflow", *args]}


def which(command: str, env: Mapping[str, str]) -> str | None:
    """The full path of ``command`` as a program started with ``env`` would find it."""
    if os.path.sep in command or (os.altsep and os.altsep in command):
        return command if Path(command).is_file() else None
    return shutil.which(command, path=env.get("PATH") or env.get("Path"))
