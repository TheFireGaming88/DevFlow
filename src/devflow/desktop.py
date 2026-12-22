"""The desktop program: the web chat in a window of its own.

The server runs inside this process on 127.0.0.1 and the chat opens in Microsoft Edge
(part of Windows) or Chrome in app mode: a window without tabs or address bar. The
browser gets a profile folder of its own in the data folder, so it is a separate
process that ends with its window. When the window closes DevFlow stops, after the
tasks that are still running.

One DevFlow serves a data folder. Starting it again asks the running one for a window, and
``--close`` asks it to end: the setup program does that before it replaces the program.

On Windows this is ``DevFlow.exe``, which has no console: what the user must know
appears in a message box. Elsewhere, and for whoever prefers a terminal, it is
``devflow app``. On macOS a browser goes on after its last window is closed; quit it, or
stop DevFlow with Ctrl+C.
"""

from __future__ import annotations

import argparse
import contextlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from devflow.app_context import AppContext, initialize
from devflow.config.paths import resolve_home
from devflow.config.settings import load_settings
from devflow.core.logging_setup import get_logger
from devflow.core.processes import no_window
from devflow.desktop_help import load_preferences
from devflow.errors import ConfigError, DevFlowError, MigrationError

if TYPE_CHECKING:
    import uvicorn
    from fastapi import FastAPI

log = get_logger("desktop")

HOST = "127.0.0.1"
# Set to 1: no window and no message box, for automatic tests and remote sessions.
NO_WINDOW_VARIABLE = "DEVFLOW_NO_WINDOW"
CLIENT = {"X-DevFlow-Client": "desktop"}
WINDOW_ROUTE = "/api/desktop/window"
CLOSE_ROUTE = "/api/desktop/close"
# What ``--close`` ends with while a task runs (packaging/devflow.iss knows this number).
BUSY = 20

POLL = 0.5
JOIN_SECONDS = 60.0  # how long a second start waits for the first one to answer
START_SECONDS = 60.0
STATUS_SECONDS = 10.0
BROWSER_START_SECONDS = 15.0
HIDDEN_SECONDS = 3.0
CLOSE_SECONDS = 15.0  # how long a window that was asked to close may take
NEARBY_PORTS = 20
FIRST_SIZE = (1280, 860)
SCREEN_MARGIN = 40  # the browser does not put a new window right in the corner
MAX_LOG_BYTES = 1_000_000

TEXTS = {
    "failed": (
        "DevFlow could not start.\n\n{detail}\n\nDetails are in the folder:\n{logs}",
        "DevFlow non è riuscito ad avviarsi.\n\n{detail}\n\n"
        "I dettagli sono nella cartella:\n{logs}",
    ),
    "unexpected": (
        "Unexpected error: {detail}",
        "Errore imprevisto: {detail}",
    ),
    "finishing": (
        "DevFlow is still working on {count} task(s) and closes by itself when done.\n\n"
        "To follow the work, open DevFlow again.",
        "DevFlow sta ancora lavorando su {count} attività e si chiuderà da solo alla fine.\n\n"
        "Per seguire il lavoro, apri di nuovo DevFlow.",
    ),
    "no_answer": (
        "DevFlow is already running but does not answer. End it (on Windows: DevFlow in the "
        "Task Manager), then start it again.",
        "DevFlow è già aperto ma non risponde. Chiudilo da Gestione attività (cerca DevFlow), "
        "poi aprilo di nuovo.",
    ),
    "migration": (
        "DevFlow could not update your data to this version.\n\n"
        "Nothing is lost: a copy of your chats, projects and skills from before the update is "
        "here:\n{backup}\n\nOpen DevFlow again to try once more. If it happens again, keep "
        "that file and send this message to whoever helps you:\n{reason}",
        "DevFlow non è riuscito ad aggiornare i tuoi dati a questa versione.\n\n"
        "Non hai perso niente: una copia di chat, progetti e skill com'erano prima "
        "dell'aggiornamento è qui:\n{backup}\n\nApri di nuovo DevFlow per riprovare. Se "
        "succede ancora, conserva quel file e manda questo messaggio a chi ti aiuta:\n{reason}",
    ),
    "in_browser": (
        "DevFlow is open in your browser:\n{url}\n\nPress OK here to stop DevFlow.",
        "DevFlow è aperto nel tuo browser:\n{url}\n\nPremi OK qui per fermare DevFlow.",
    ),
}


# --- messages ---------------------------------------------------------------------


def _italian(home: Path) -> bool:
    """The language chosen in DevFlow's settings, or else the one Windows itself uses."""
    chosen = load_preferences(home).language
    if chosen != "system":
        return chosen == "it"
    if sys.platform == "win32":
        import ctypes

        # The low ten bits are the language (0x10 Italian), the others its country.
        return bool(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x10)
    return False


def _text(key: str, home: Path, **values: object) -> str:
    return TEXTS[key][_italian(home)].format(**values)


def message_box(text: str, *, error: bool = False) -> None:
    """Show a message and wait for OK; on standard error where there is no box to show."""
    print(text, file=sys.stderr, flush=True)
    if sys.platform == "win32" and not _env_no_window():
        import ctypes

        icon, foreground = (0x10 if error else 0x40), 0x10000
        ctypes.windll.user32.MessageBoxW(None, text, "DevFlow", icon | foreground)


def _env_no_window(env: Mapping[str, str] = os.environ) -> bool:
    return env.get(NO_WINDOW_VARIABLE, "") not in ("", "0")


# --- browsers and windows -----------------------------------------------------------


def find_browsers(
    env: Mapping[str, str] = os.environ, platform: str = sys.platform
) -> Iterator[Path]:
    """Edge, then Chrome (or Chromium): the browsers that can open a page as a program."""
    if platform == "win32":
        folders = [env.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        for exe, inside in (
            ("msedge.exe", "Microsoft/Edge/Application"),
            ("chrome.exe", "Google/Chrome/Application"),
        ):
            candidates = [_registered(exe), *(Path(f, inside, exe) for f in folders if f)]
            yield from (c for c in candidates if c is not None and c.is_file())
    elif platform == "darwin":
        for name in ("Microsoft Edge", "Google Chrome", "Chromium"):
            for root in (Path("/Applications"), Path(env.get("HOME", "/")) / "Applications"):
                program = root / f"{name}.app" / "Contents" / "MacOS" / name
                if program.is_file():
                    yield program
    else:
        for name in (
            "microsoft-edge",
            "microsoft-edge-stable",
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
        ):
            found = shutil.which(name, path=env.get("PATH"))
            if found:
                yield Path(found)


def _registered(exe: str) -> Path | None:
    """Where Windows itself looks for a program started by name ("App Paths")."""
    if sys.platform != "win32":
        return None
    import winreg

    key = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        with contextlib.suppress(OSError):
            value = winreg.QueryValue(root, key).strip('" ')
            if value:
                return Path(value)
    return None


def window_command(browser: Path, url: str, profile: Path) -> list[str]:
    command = [
        str(browser),
        f"--app={url}",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--hide-crash-restore-bubble",
    ]
    if not profile.exists():  # later the browser remembers the size
        width, height = first_size(_work_area())
        command.append(f"--window-size={width},{height}")
    return command


def first_size(screen: tuple[int, int] | None) -> tuple[int, int]:
    """The first window: comfortable, and never larger than the screen without its taskbar,
    where the box to write in would lie below the edge."""
    if screen is None:
        return FIRST_SIZE
    width, height = screen[0] - SCREEN_MARGIN, screen[1] - SCREEN_MARGIN
    return min(FIRST_SIZE[0], width), min(FIRST_SIZE[1], height)


def _work_area() -> tuple[int, int] | None:
    """The main screen without the taskbar, in the browser's units (scaling taken out)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    area = wintypes.RECT()
    user32 = ctypes.WinDLL("user32")
    spi_getworkarea = 0x30
    if not user32.SystemParametersInfoW(spi_getworkarea, 0, ctypes.byref(area), 0):
        return None
    # Both answers follow this process's own view of scaling, so their ratio is right.
    scale = (user32.GetDpiForSystem() or 96) / 96
    return int((area.right - area.left) / scale), int((area.bottom - area.top) / scale)


class Window(Protocol):
    def open(self) -> None: ...
    def is_open(self) -> bool: ...


class BrowserWindow:
    """The chat in app mode. One profile folder means one browser process for all windows."""

    def __init__(self, browser: Path, url: str, profile: Path) -> None:
        self.browser = browser
        self.url = url
        self.profile = profile
        self.failed = False
        self.processes: list[subprocess.Popen[bytes]] = []
        self.opened = 0.0
        self.seen = False
        self.hidden_since: float | None = None

    def open(self) -> None:
        command = window_command(self.browser, self.url, self.profile)
        self.opened = time.monotonic()
        self.seen = False
        self.hidden_since = None
        # With a window already open the new process hands the page over and ends.
        self.processes.append(
            subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=no_window(),
            )
        )
        log.info("opened %s (process %d)", self.browser, self.processes[-1].pid)

    def is_open(self) -> bool:
        running = [p for p in self.processes if p.poll() is None]
        ended = [p for p in self.processes if p.poll() is not None]
        self.processes = running
        elapsed = time.monotonic() - self.opened
        if sys.platform != "win32":
            if running:
                return True
            self.failed = elapsed < BROWSER_START_SECONDS and any(p.returncode for p in ended)
            return False
        # The browser may start itself again and end the first process, so ask who has the
        # profile. It may also stay in the background after its window closes, so look for
        # the window as soon as one was seen.
        pid = _profile_owner(self.profile) or (running[0].pid if running else None)
        if pid is None:
            if not self.seen and elapsed < BROWSER_START_SECONDS:
                return True
            self.failed = not self.seen
            return False
        if _windows(pid):
            if not self.seen:
                log.info("the window is open in process %d", pid)
            self.seen = True
            self.hidden_since = None
            return True
        if not self.seen:
            return True
        self.hidden_since = self.hidden_since or time.monotonic()
        if time.monotonic() - self.hidden_since < HIDDEN_SECONDS:
            return True
        log.info("the window was closed; ending browser process %d", pid)
        with contextlib.suppress(OSError):
            os.kill(pid, 15)
        return False

    def ask_to_close(self) -> None:
        """Close the window the way the user does, so that the browser saves what it keeps."""
        if sys.platform != "win32":
            self.close()
            return
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")
        user32.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        wm_close = 0x10
        for window in _windows(_profile_owner(self.profile) or 0):
            user32.PostMessageW(window, wm_close, 0, 0)

    def close(self) -> None:
        for process in self.processes:
            if process.poll() is None:
                process.terminate()


def _profile_owner(profile: Path) -> int | None:
    """The browser process that uses ``profile``.

    Chromium browsers find each other through a hidden message window whose class is
    "Chrome_MessageWindow" and whose title is the profile folder.
    """
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.FindWindowExW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    message_only = wintypes.HWND(-3)
    found = user32.FindWindowExW(message_only, None, "Chrome_MessageWindow", str(profile))
    return _window_process(found) if found else None


def _window_process(window: int) -> int:
    if sys.platform != "win32":
        return 0
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return pid.value


def _windows(pid: int) -> list[int]:
    """The windows the process shows, minimized ones included."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    found: list[int] = []

    def visit(window: int, _: int) -> bool:
        if _window_process(window) == pid and user32.IsWindowVisible(wintypes.HWND(window)):
            found.append(window)
        return True

    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(callback(visit), 0)
    return found


class DefaultBrowser:
    """Without Edge and Chrome: a tab in the default browser, which cannot be watched."""

    def __init__(self, url: str, home: Path, *, windowed: bool) -> None:
        self.url = url
        self.home = home
        self.windowed = windowed
        self.stopped = threading.Event()
        self.asking = False

    def open(self) -> None:
        webbrowser.open(self.url)
        if self.windowed and not self.asking:
            self.asking = True
            threading.Thread(target=self._ask, daemon=True).start()
        elif not self.windowed:
            print(f"DevFlow chat on {self.url} (Ctrl+C stops)")

    def _ask(self) -> None:
        message_box(_text("in_browser", self.home, url=self.url))
        self.stopped.set()

    def is_open(self) -> bool:
        return not self.stopped.is_set()


class NoWindow:
    """Only the server, until the process is stopped."""

    def open(self) -> None:
        pass

    def is_open(self) -> bool:
        return True


def make_window(url: str, home: Path, *, windowed: bool) -> Window:
    browser = next(find_browsers(), None)
    if browser is None:
        return DefaultBrowser(url, home, windowed=windowed)
    return BrowserWindow(browser, url, home / "window")


# --- the server ---------------------------------------------------------------------


def port_in_use(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host.strip("[]"), port), timeout=timeout):
            return True
    except OSError:
        return False


def listen(port: int) -> socket.socket:
    """A listening address: ``port``, or a free one if another program has it.

    Neighbouring ports come first because the browser keeps the chat's preferences per
    address, and a random port would lose them at each start.
    """
    for candidate in (*range(port, min(port + NEARBY_PORTS, 65536)), 0):
        if candidate and port_in_use(HOST, candidate, timeout=0.3):
            continue
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # Windows lets two programs share a port unless one asks for it alone.
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, candidate))
        except OSError:
            sock.close()
            continue
        return sock
    raise ConfigError("no free port on this computer")


class Server:
    """The web chat on a background thread of this process."""

    def __init__(self, ctx: AppContext, sock: socket.socket) -> None:
        try:
            import uvicorn

            from devflow.web.app import allowed_hosts_for, create_app
        except ImportError as exc:
            raise ConfigError(
                "the web chat needs the optional web dependencies: pip install 'devflow[web]'"
            ) from exc
        self.sock = sock
        self.port: int = sock.getsockname()[1]
        self.url = f"http://{HOST}:{self.port}/"
        self.app: FastAPI = create_app(ctx, allowed_hosts=allowed_hosts_for(HOST, self.port))
        # An open page keeps its event stream open: do not wait for it at the end.
        config = uvicorn.Config(
            self.app, log_config=None, log_level="warning", timeout_graceful_shutdown=2
        )
        self.server: uvicorn.Server = uvicorn.Server(config)
        self.error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, name="devflow-server", daemon=True)

    def _run(self) -> None:
        try:
            self.server.run(sockets=[self.sock])
        except BaseException as exc:  # uvicorn ends a failed start with SystemExit
            self.error = exc
            log.exception("the server stopped")

    def start(self) -> None:
        self.thread.start()
        deadline = time.monotonic() + START_SECONDS
        while not self.server.started:
            if not self.thread.is_alive() or time.monotonic() > deadline:
                raise ConfigError(f"the local server did not start: {self.error or 'no answer'}")
            time.sleep(0.05)

    def running_tasks(self) -> int:
        # An update of Claude Code is not cut short either.
        runs: list[str] = self.app.state.runs.active()
        return len(runs) + bool(self.app.state.claude_update.working())

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(60)


# --- one DevFlow per data folder ----------------------------------------------------


class Lock:
    """A file lock that the system drops when the process ends, however it ends."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.file: Any = None

    def take(self) -> bool:
        file = self.path.open("a+b")
        try:
            file.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            return False
        self.file = file
        return True

    def release(self) -> None:
        if self.file is None:
            return
        if sys.platform == "win32":
            import msvcrt

            self.file.seek(0)
            with contextlib.suppress(OSError):
                msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        self.file.close()
        self.file = None


def _request(method: str, port: int, path: str, timeout: float) -> dict[str, Any] | None:
    # Not urllib, which would send even this through a configured proxy.
    connection = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        connection.request(method, path, headers=CLIENT)
        response = connection.getresponse()
        body = json.loads(response.read())
        return body if response.status == 200 and isinstance(body, dict) else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def _served_already(port: int, home: Path) -> bool:
    """Whether a ``devflow serve`` for this data folder answers on ``port``."""
    if not port_in_use(HOST, port, timeout=0.3):
        return False
    # The first status after a start asks the claude program, which takes seconds.
    status = _request("GET", port, "/api/status", timeout=STATUS_SECONDS)
    return status is not None and "runtimes" in status and status.get("home") == str(home)


def _saved_port(state: Path) -> int | None:
    try:
        return int(json.loads(state.read_text(encoding="utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Desk:
    """The running program: its server, its window and what a second start asks of it."""

    def __init__(self, server: Server, window: Window, home: Path, *, windowed: bool) -> None:
        self.server = server
        self.home = home
        self.window = window
        self.windowed = windowed
        self.lock = threading.Lock()
        self.closing = False
        self.leave_by: float | None = None  # set once ``--close`` was accepted
        server.app.add_api_route(WINDOW_ROUTE, self.second_start, methods=["POST"])
        server.app.add_api_route(CLOSE_ROUTE, self.close, methods=["POST"])

    def second_start(self) -> dict[str, bool]:
        with self.lock:
            if self.closing or self.leave_by is not None:
                # The other process waits for this one to end and then starts itself.
                raise ConfigError("DevFlow is closing")
            if isinstance(self.window, NoWindow):
                return {"window": False}
            self.window.open()
            return {"window": True}

    def close(self) -> dict[str, Any]:
        """End the program, unless it works on something: that is never cut short."""
        with self.lock:
            tasks = self.server.running_tasks()
            if tasks:
                return {"closing": False, "tasks": tasks}
            if self.leave_by is None:
                self.leave_by = time.monotonic() + CLOSE_SECONDS
            return {"closing": True, "tasks": 0}

    def wait(self) -> None:
        """Return when the window is closed and no task is running."""
        told = False
        while True:
            with self.lock:
                is_open = self._is_open()
                tasks = self.server.running_tasks()
                if not is_open and not tasks:
                    self.closing = True
                    return
            if is_open:
                told = False
            elif not told:
                told = True
                self._tell(_text("finishing", self.home, count=tasks))
            if not self.server.thread.is_alive():
                raise ConfigError(f"the local server stopped: {self.server.error}")
            time.sleep(POLL)

    def _is_open(self) -> bool:
        window = self.window
        if self.leave_by is not None:
            if not isinstance(window, BrowserWindow) or time.monotonic() > self.leave_by:
                return False
            # Each time again: a window that was still starting is closed as well.
            window.ask_to_close()
            return window.is_open()
        is_open = window.is_open()
        if isinstance(window, BrowserWindow) and window.failed:
            log.warning("%s opened no window", window.browser)
            self.window = DefaultBrowser(self.server.url, self.home, windowed=self.windowed)
            self.window.open()
            return True
        return is_open

    def _tell(self, text: str) -> None:
        if self.windowed:
            # On its own thread: the program must be able to end while it is shown.
            threading.Thread(target=message_box, args=(text,), daemon=True).start()
        else:
            print(text)


def run(
    home: str | Path | None = None,
    *,
    port: int | None = None,
    window: bool = True,
    windowed: bool = False,
) -> int:
    """Start DevFlow with its window, or open a window on the one that is running."""
    settings = load_settings(home)
    settings.home.mkdir(parents=True, exist_ok=True)
    port = port or settings.web.port
    state = settings.home / "desktop.json"
    lock = Lock(settings.home / "desktop.lock")
    deadline = time.monotonic() + JOIN_SECONDS
    while not lock.take():
        if _join(state, settings.home, window=window, windowed=windowed):
            return 0
        if time.monotonic() > deadline:
            raise ConfigError(_text("no_answer", settings.home))
        time.sleep(0.3)
    try:
        state.unlink(missing_ok=True)
        if _served_already(port, settings.home):
            url = f"http://{HOST}:{port}/"
            print(f"DevFlow is already running on {url}")
            if window:
                _open_and_leave(url, settings.home)
            return 0
        return _serve(settings.home, port, state, window=window, windowed=windowed)
    finally:
        lock.release()


def close(home: str | Path | None = None) -> int:
    """Ask the DevFlow of this data folder to end, and wait until it has."""
    folder = resolve_home(home)
    lock = Lock(folder / "desktop.lock")
    if not lock.path.exists() or _free(lock):
        print("DevFlow is not running")
        return 0
    port = _saved_port(folder / "desktop.json")
    answer = _request("POST", port, CLOSE_ROUTE, timeout=10) if port else None
    if answer is None:
        print("DevFlow is running but did not answer")
        return 1
    if not answer.get("closing"):
        print(f"DevFlow is working on {answer.get('tasks')} task(s) and stays open")
        return BUSY
    deadline = time.monotonic() + JOIN_SECONDS
    while not _free(lock):
        if time.monotonic() > deadline:
            print("DevFlow is still closing")
            return 1
        time.sleep(0.2)
    print("DevFlow is closed")
    return 0


def _free(lock: Lock) -> bool:
    if not lock.take():
        return False
    lock.release()
    return True


def _join(state: Path, home: Path, *, window: bool, windowed: bool) -> bool:
    port = _saved_port(state)
    if port is None:
        return False
    if sys.platform == "win32":
        import ctypes

        # Windows only lets the program the user just started put a window in front.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    if not window:
        return _request("GET", port, "/api/status", timeout=STATUS_SECONDS) is not None
    answer = _request("POST", port, WINDOW_ROUTE, timeout=10)
    if answer is None:
        return False
    if not answer.get("window"):
        _open_and_leave(f"http://{HOST}:{port}/", home)
    return True


def _open_and_leave(url: str, home: Path) -> None:
    """A window on a server that another process keeps running."""
    window = make_window(url, home, windowed=False)
    window.open()


def _serve(home: Path, port: int, state: Path, *, window: bool, windowed: bool) -> int:
    from devflow.storage.retention import prune

    ctx, _, _ = initialize(home)
    policy = ctx.settings.retention
    if policy.runtime_events_days is not None or policy.attachments_days is not None:
        prune(ctx.db, policy)
    server = Server(ctx, listen(port))
    chat = make_window(server.url, home, windowed=windowed) if window else NoWindow()
    desk = Desk(server, chat, home, windowed=windowed)
    server.start()
    try:
        state.write_text(json.dumps({"port": server.port, "pid": os.getpid()}), encoding="utf-8")
        log.info("DevFlow answers on %s", server.url)
        if window:
            chat.open()
        else:
            print(f"DevFlow chat on {server.url}", flush=True)
        desk.wait()
    except KeyboardInterrupt:
        if isinstance(desk.window, BrowserWindow):
            desk.window.close()
    finally:
        state.unlink(missing_ok=True)
        server.stop()
    return 0


# --- the windowed program -------------------------------------------------------------


def _redirect_output(logs: Path) -> None:
    """A windowed program has no standard output: keep what is written there in a file."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    path = logs / "desktop.log"
    try:
        logs.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            if path.stat().st_size > MAX_LOG_BYTES:
                path.unlink()
        stream = path.open("a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        stream = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - kept open
    sys.stdout = sys.stdout or stream
    sys.stderr = sys.stderr or stream


def guarded(start: Callable[[], int], home: Path) -> int:
    """Run ``start``; whatever stops it is shown to the user, never a silent end."""
    logs = home / "logs"
    try:
        return start()
    except MigrationError as exc:
        log.error("could not start: %s", exc)
        text = _text("migration", home, backup=exc.backup, reason=exc.reason)
        message_box(text, error=True)
        return exc.exit_code
    except DevFlowError as exc:
        log.error("could not start: %s", exc)
        message_box(_text("failed", home, detail=exc, logs=logs), error=True)
        return exc.exit_code
    except Exception as exc:
        log.exception("could not start")
        import traceback

        traceback.print_exc()
        detail = _text("unexpected", home, detail=f"{type(exc).__name__}: {exc}")
        message_box(_text("failed", home, detail=detail, logs=logs), error=True)
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point of ``DevFlow.exe``."""
    parser = argparse.ArgumentParser(prog="DevFlow")
    add_arguments(parser)
    parser.add_argument("--home", help="DevFlow data directory")
    given = list(sys.argv[1:] if argv is None else argv)
    args, unknown = parser.parse_known_args(given)
    home = resolve_home(args.home)
    _redirect_output(home / "logs")
    if unknown:
        print(f"ignored: {unknown}", file=sys.stderr)
    if args.close:
        return close(home)
    window = not (args.no_window or _env_no_window())
    return guarded(lambda: run(home, port=args.port, window=window, windowed=True), home)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--port", type=int, help="port (default from config: 8765)")
    parser.add_argument(
        "--no-window",
        action="store_true",
        help=f"only the server, without opening a window (also {NO_WINDOW_VARIABLE}=1)",
    )
    parser.add_argument(
        "--close",
        action="store_true",
        help=f"end the DevFlow that is running; exit code {BUSY} while it works on a task",
    )


if __name__ == "__main__":
    raise SystemExit(main())
