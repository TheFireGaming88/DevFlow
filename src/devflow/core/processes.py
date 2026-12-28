"""Starting programs and checking on them, on POSIX and Windows.

``process_running`` only reads: it never signals the process.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

# The last line of an npm command shim: "%dp0%\\node_modules\\pkg\\cli.js" %*
_SHIM_TARGET = re.compile(r'"%(?:~dp0|dp0%)[\\/]?([^"%]+)"\s+%\*')

# The console program of the packaged build, beside the windowed ``DevFlow``. Windows file
# names ignore case, so it cannot be called ``devflow``.
CONSOLE_PROGRAM = "devflow-cli"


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


class Program(NamedTuple):
    pid: int
    parent: int
    name: str  # the file name of the program, in small letters


def programs() -> list[Program]:
    """What runs on this computer right now; empty when that cannot be told."""
    if sys.platform == "win32":
        return _windows_programs()
    try:
        done = subprocess.run(
            ["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in done.stdout.splitlines():
        pid, parent, name = (*line.split(None, 2), "", "", "")[:3]
        if pid.isdigit() and parent.isdigit():
            out.append(Program(int(pid), int(parent), name.strip().rsplit("/", 1)[-1].lower()))
    return out


def _windows_programs() -> list[Program]:
    if sys.platform != "win32":  # pragma: no cover - keeps the type checker on one branch
        return []
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):  # PROCESSENTRY32W
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return []
    out = []
    try:
        entry = Entry(dwSize=ctypes.sizeof(Entry))
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            out.append(
                Program(entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile.lower())
            )
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return out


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

    The packaged program has no Python to pass ``-m`` to, and its windowed ``DevFlow``
    has no standard input or output, so there it is the console program beside it.
    """
    if getattr(sys, "frozen", False):
        name = CONSOLE_PROGRAM + (".exe" if sys.platform == "win32" else "")
        return {"command": str(Path(sys.executable).with_name(name)), "args": list(args)}
    return {"command": sys.executable, "args": ["-P", "-m", "devflow", *args]}


def no_window() -> int:
    """``creationflags`` for every child process, so none opens a black console window.

    Windows gives a console program its own window when the program that starts it has no
    console, as the desktop program has none. With a console (a terminal, or the hidden
    one of a child started this way) the child shares it, and Ctrl+Break still reaches it.
    Always 0 outside Windows, where ``subprocess`` accepts nothing else.
    """
    if sys.platform != "win32" or _has_console():
        return 0
    return subprocess.CREATE_NO_WINDOW


def _has_console() -> bool:
    if sys.platform != "win32":  # pragma: no cover - keeps the type checker on one branch
        return True
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    first = (wintypes.DWORD * 1)()
    return bool(kernel32.GetConsoleProcessList(first, 1))


_console_lock = threading.Lock()


def interrupt(proc: subprocess.Popen[Any]) -> None:
    """Ask a child that leads its own process group to stop (SIGINT; CTRL_BREAK on Windows).

    Does nothing if the child is gone. The caller waits, then kills a child that stays.
    """
    try:
        if sys.platform != "win32":
            os.killpg(proc.pid, signal.SIGINT)
        elif _has_console():
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            _break_in_its_console(proc)
    except OSError:
        pass


def _break_in_its_console(proc: subprocess.Popen[Any]) -> None:
    # A console event only reaches processes on the sender's console. The desktop program
    # has none, so it joins the child's hidden one for a moment.
    if sys.platform != "win32":  # pragma: no cover - keeps the type checker on one branch
        return
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    with _console_lock:
        if not kernel32.AttachConsole(proc.pid):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        finally:
            kernel32.FreeConsole()


def never() -> bool:
    return False


class StoppedError(Exception):
    """The caller did not want the result any more."""


def run(
    command: Sequence[str],
    *,
    timeout: float,
    cwd: str | None = None,
    env: Mapping[str, str] | None = None,
    stopped: Callable[[], bool] = never,
) -> subprocess.CompletedProcess[bytes]:
    """Run a program to its end, for at most ``timeout`` seconds, whatever it leaves behind.

    ``subprocess.run`` reads the output until nobody holds it open any more. On Windows it
    does so also after its timeout, when only the program itself was ended and not what it
    had started: git behind its launcher, a filter, a daemon. That can last for ever. Here
    the output goes to files, only the program is waited for, and at the end of the time,
    or once ``stopped`` says so, everything it started is ended with it."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(
            list(command),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            cwd=cwd,
            env=None if env is None else dict(env),
            creationflags=no_window(),
            start_new_session=sys.platform != "win32",
        )
        deadline = time.monotonic() + timeout
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise subprocess.TimeoutExpired(list(command), timeout)
                if stopped():
                    raise StoppedError(f"{Path(command[0]).name} was stopped")
                with contextlib.suppress(subprocess.TimeoutExpired):
                    code = proc.wait(min(left, 0.2))
                    break
        except BaseException:
            end_tree(proc)
            raise
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(list(command), code, out.read(), err.read())


def end_tree(proc: subprocess.Popen[Any]) -> None:
    """End a program and everything it started, at once. On Linux and macOS it must have
    been started in a session of its own."""
    kill_tree(proc)
    # Not without a limit: something that got away may still hold the pipes.
    with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):
        proc.communicate(timeout=5)


def kill_tree(proc: subprocess.Popen[Any]) -> None:
    """The same for a program whose output someone else is reading."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
                check=False,
                creationflags=no_window(),
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        proc.kill()


def which(command: str, env: Mapping[str, str]) -> str | None:
    """The full path of ``command`` as a program started with ``env`` would find it."""
    if os.path.sep in command or (os.altsep and os.altsep in command):
        return command if Path(command).is_file() else None
    return shutil.which(command, path=env.get("PATH") or env.get("Path"))


def keep_awake() -> None:
    """Windows does not go to sleep by itself while the calling thread lives (the screen may
    still turn off): work, and the wait for the usage limit, would stop with the computer."""
    if sys.platform == "win32":
        import ctypes

        es_continuous, es_system_required = 0x80000000, 0x00000001
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.SetThreadExecutionState.argtypes = [ctypes.c_uint]
        kernel32.SetThreadExecutionState(es_continuous | es_system_required)
