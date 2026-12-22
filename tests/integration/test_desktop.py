"""The desktop program: its window, a second start, ports, and what the user is told."""

from __future__ import annotations

import http.client
import json
import socket
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from devflow import desktop
from devflow.cli.main import main as cli
from devflow.runtimes.base import CancelToken


class FakeWindow:
    """Stands for the browser: open until the test closes it."""

    def __init__(self) -> None:
        self.opened = 0
        self.closed = threading.Event()

    def open(self) -> None:
        self.opened += 1
        self.closed.clear()

    def is_open(self) -> bool:
        return not self.closed.is_set()


class Running:
    """``desktop.run`` on a thread, with a fake window."""

    def __init__(self, home: Path, window: FakeWindow, port: int) -> None:
        self.home = home
        self.window = window
        self.exit: int | None = None
        self.thread = threading.Thread(target=self._run, args=(port,), daemon=True)
        self.thread.start()
        deadline = time.monotonic() + 30
        while not window.opened and time.monotonic() < deadline:
            time.sleep(0.05)
        assert window.opened, "the program did not start"
        self.port = json.loads((home / "desktop.json").read_text())["port"]

    def _run(self, port: int) -> None:
        self.exit = desktop.run(self.home, port=port)

    def get(self, path: str) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read()

    def ended(self, timeout: float = 20) -> bool:
        self.thread.join(timeout)
        return not self.thread.is_alive()


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as sock:
        return int(sock.getsockname()[1])


@pytest.fixture
def window(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeWindow]:
    fake = FakeWindow()
    monkeypatch.setattr(desktop, "make_window", lambda *a, **k: fake)
    monkeypatch.setattr(desktop, "POLL", 0.05)
    monkeypatch.setenv("DEVFLOW_CLAUDE_EXECUTABLE", "no-such-claude")
    yield fake
    fake.closed.set()


def test_it_serves_the_chat_until_the_window_closes(home: Path, window: FakeWindow) -> None:
    running = Running(home, window, free_port())
    status, page = running.get("/")
    assert status == 200 and b"DevFlow" in page
    assert running.get("/static/manifest.webmanifest")[0] == 200
    assert (home / "devflow.db").exists()  # the first start sets everything up
    assert json.loads(running.get("/api/status")[1])["home"] == str(home)

    # A second start asks the running one for a window, and changes nothing else.
    assert desktop.run(home) == 0
    assert window.opened == 2 and running.exit is None

    window.closed.set()
    assert running.ended() and running.exit == 0
    assert not (home / "desktop.json").exists()
    assert not desktop.port_in_use("127.0.0.1", running.port)


def test_running_tasks_are_finished_first(
    home: Path, window: FakeWindow, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    from devflow.web.runs import RunManager

    managers: list[RunManager] = []
    original = RunManager.__init__

    def remember(self: RunManager) -> None:
        original(self)
        managers.append(self)

    monkeypatch.setattr(RunManager, "__init__", remember)
    running = Running(home, window, free_port())
    release = threading.Event()

    def work(token: CancelToken) -> None:
        release.wait(20)

    managers[0].start("task_1", work)
    window.closed.set()
    assert not running.ended(1)
    assert "1 task(s)" in capsys.readouterr().out or sys.platform == "win32"
    # Opened again while it works: it stays with the new window.
    assert desktop.run(home) == 0
    release.set()
    assert not running.ended(1)
    window.closed.set()
    assert running.ended() and running.exit == 0


def test_the_setup_program_can_ask_it_to_end(
    home: Path, window: FakeWindow, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    close = ["--home", str(home), "app", "--close"]
    assert cli(close) == 0 and not home.exists()  # nothing runs, and nothing is made
    running = Running(home, window, free_port())
    # Like every request that changes something, it needs the client header and our host.
    connection = http.client.HTTPConnection("127.0.0.1", running.port, timeout=10)
    connection.request("POST", desktop.CLOSE_ROUTE)
    assert connection.getresponse().status == 403
    connection.close()
    connection.request("POST", desktop.CLOSE_ROUTE, headers={**desktop.CLIENT, "Host": "evil.com"})
    assert connection.getresponse().status == 421

    working = [1]
    monkeypatch.setattr(desktop.Server, "running_tasks", lambda self: working[0])
    assert cli(close) == desktop.BUSY
    assert "1 task(s)" in capsys.readouterr().out
    assert not running.ended(0.5)
    working[0] = 0
    assert desktop.main(["--home", str(home), "--close"]) == 0  # DevFlow.exe knows it as well
    assert running.ended() and running.exit == 0
    assert not (home / "desktop.json").exists()
    assert cli(close) == 0


@pytest.mark.skipif(sys.platform == "win32", reason="uses a shell script as the browser")
def test_asked_to_end_it_closes_its_window(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "browser"
    script.write_text("#!/bin/sh\nexec sleep 60\n")
    script.chmod(0o755)
    made: list[desktop.BrowserWindow] = []

    def make(url: str, folder: Path, *, windowed: bool) -> desktop.BrowserWindow:
        made.append(desktop.BrowserWindow(script, url, folder / "window"))
        return made[-1]

    monkeypatch.setattr(desktop, "make_window", make)
    monkeypatch.setattr(desktop, "POLL", 0.05)
    monkeypatch.setenv("DEVFLOW_CLAUDE_EXECUTABLE", "no-such-claude")
    program = threading.Thread(target=desktop.run, args=(home,), kwargs={"port": free_port()})
    program.start()
    deadline = time.monotonic() + 30
    while not (made and made[0].processes) and time.monotonic() < deadline:
        time.sleep(0.05)
    browser = made[0].processes[0]
    assert desktop.close(home) == 0
    program.join(20)
    assert not program.is_alive() and browser.wait(10) is not None
    assert len(made) == 1  # no other browser was tried instead


def test_a_taken_port_is_replaced_by_the_next_one(
    home: Path, window: FakeWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(desktop, "STATUS_SECONDS", 0.3)  # the other program never answers
    with socket.create_server(("127.0.0.1", 0)) as other:
        taken = other.getsockname()[1]
        running = Running(home, window, taken)
        assert taken < running.port <= taken + desktop.NEARBY_PORTS or taken > 65500
        assert running.get("/")[0] == 200
        window.closed.set()
        assert running.ended()


def test_a_server_started_in_a_terminal_gets_a_window(
    home: Path, window: FakeWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, int, str]] = []
    status = {"runtimes": [], "home": str(home)}

    def answer(method: str, port: int, path: str, timeout: float) -> dict[str, object]:
        asked.append((method, port, path))
        return status

    monkeypatch.setattr(desktop, "_request", answer)
    with socket.create_server(("127.0.0.1", 0)) as serve:
        port = serve.getsockname()[1]
        assert desktop.run(home, port=port) == 0
        assert window.opened == 1 and asked == [("GET", port, "/api/status")]
        # The same port, but another data folder: that DevFlow is not ours.
        status["home"] = "elsewhere"
        assert not desktop._served_already(port, home)


def test_only_one_program_holds_the_lock(tmp_path: Path) -> None:
    first, second = desktop.Lock(tmp_path / "lock"), desktop.Lock(tmp_path / "lock")
    assert first.take() and not second.take()
    first.release()
    assert second.take()
    second.release()


def test_window_command(tmp_path: Path) -> None:
    profile = tmp_path / "window"
    command = desktop.window_command(Path("msedge.exe"), "http://127.0.0.1:8765/", profile)
    assert command[0] == "msedge.exe"
    assert "--app=http://127.0.0.1:8765/" in command and f"--user-data-dir={profile}" in command
    assert any(a.startswith("--window-size=") for a in command)
    profile.mkdir()  # later the browser remembers how the user left it
    command = desktop.window_command(Path("msedge.exe"), "http://127.0.0.1:8765/", profile)
    assert not any(a.startswith("--window-size=") for a in command)


def test_the_first_window_fits_the_screen() -> None:
    assert desktop.first_size(None) == desktop.FIRST_SIZE
    assert desktop.first_size((2560, 1392)) == desktop.FIRST_SIZE
    assert desktop.first_size((1024, 720)) == (984, 680)
    if sys.platform == "win32":
        area = desktop._work_area()
        assert area is not None and 600 < area[0] < 20000 and 400 < area[1] < 20000


def test_edge_comes_before_chrome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(desktop, "_registered", lambda exe: None)
    env = {"ProgramFiles(x86)": str(tmp_path / "x86"), "ProgramFiles": str(tmp_path / "64")}
    assert list(desktop.find_browsers(env, "win32")) == []
    chrome = tmp_path / "64" / "Google" / "Chrome" / "Application" / "chrome.exe"
    edge = tmp_path / "x86" / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    for program in (chrome, edge):
        program.parent.mkdir(parents=True)
        program.touch()
    assert list(desktop.find_browsers(env, "win32")) == [edge, chrome]


@pytest.mark.skipif(sys.platform == "win32", reason="uses shell scripts as browsers")
def test_the_window_is_open_as_long_as_its_browser(tmp_path: Path) -> None:
    def browser(body: str) -> desktop.BrowserWindow:
        script = tmp_path / "browser"
        script.write_text(f"#!/bin/sh\n{body}\n")
        script.chmod(0o755)
        window = desktop.BrowserWindow(script, "http://127.0.0.1:1/", tmp_path / "window")
        window.open()
        return window

    window = browser("exec sleep 30")
    assert window.is_open()
    window.close()
    window.processes[0].wait()
    broken = browser("exit 3")
    broken.processes[0].wait()
    assert not broken.is_open() and broken.failed
    closed_at_once = browser("exit 0")
    closed_at_once.processes[0].wait()
    assert not closed_at_once.is_open() and not closed_at_once.failed


# A stand-in for Edge on Windows: the message window browsers find each other by, and a
# visible window that closes after a while, with the process going on in the background.
FAKE_EDGE = """
import ctypes, sys, time
from ctypes import wintypes
user32 = ctypes.WinDLL("user32")
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
PROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("proc", PROC), ("a", ctypes.c_int),
        ("b", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("icon", wintypes.HANDLE),
        ("cursor", wintypes.HANDLE), ("brush", wintypes.HANDLE), ("menu", wintypes.LPCWSTR),
        ("name", wintypes.LPCWSTR)]
proc = PROC(lambda *a: user32.DefWindowProcW(*a))
made = WNDCLASS(proc=proc, name="Chrome_MessageWindow")
user32.RegisterClassW(ctypes.byref(made))
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
    wintypes.DWORD] + [ctypes.c_int] * 4 + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
    wintypes.LPVOID]
profile, seconds = sys.argv[1], float(sys.argv[2])
user32.CreateWindowExW(0, "Chrome_MessageWindow", profile, 0, 0, 0, 0, 0, -3, None, None, None)
shown = user32.CreateWindowExW(
    0, "STATIC", "DevFlow", 0x10CF0000, 10, 10, 200, 100, None, None, None, None)
message, until = wintypes.MSG(), time.time() + seconds
while time.time() < until and user32.IsWindow(wintypes.HWND(shown)):
    while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
        user32.DispatchMessageW(ctypes.byref(message))
    time.sleep(0.05)
user32.DestroyWindow(wintypes.HWND(shown))
time.sleep(60)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows windows")
@pytest.mark.parametrize("asked", [False, True])
def test_a_browser_left_in_the_background_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, asked: bool
) -> None:
    monkeypatch.setattr(desktop, "HIDDEN_SECONDS", 0.5)
    profile = tmp_path / "window"
    # Asked to close it does so at once, long before the minute is over.
    command = [sys.executable, "-c", FAKE_EDGE, str(profile), "60" if asked else "3"]
    monkeypatch.setattr(desktop, "window_command", lambda *a: command)
    window = desktop.BrowserWindow(Path("msedge.exe"), "http://127.0.0.1:1/", profile)
    window.open()
    browser = window.processes[0]
    deadline = time.monotonic() + 20
    while not window.seen and time.monotonic() < deadline:
        assert window.is_open()
        time.sleep(0.05)
    assert window.seen and desktop._profile_owner(profile) == browser.pid
    # Found by its profile, even when the process started first is not the one that stays.
    window.processes = []
    assert window.is_open()
    if asked:
        window.ask_to_close()
    while window.is_open() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert time.monotonic() < deadline and not window.failed
    browser.wait(10)  # nothing was left behind


def test_a_failed_start_is_shown(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(desktop, "message_box", lambda text, error=False: shown.append(text))
    home.mkdir()
    (home / "config.toml").write_text("this is not toml")
    assert desktop.main(["--home", str(home)]) == 2
    assert "config.toml" in shown[0] and str(home / "logs") in shown[0]
    monkeypatch.setattr(desktop, "run", lambda *a, **k: 1 / 0)
    assert desktop.main(["--home", str(home)]) == 1
    assert "ZeroDivisionError" in shown[1]
    # In the language chosen in the settings, whatever the system's.
    (home / "preferences.json").write_text('{"language": "it"}')
    assert desktop.main(["--home", str(home)]) == 1
    assert "non è riuscito ad avviarsi" in shown[2]


def test_output_without_a_console_goes_to_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    desktop._redirect_output(tmp_path / "logs")
    print("hello")
    stream = sys.stdout
    monkeypatch.undo()
    stream.close()
    assert (tmp_path / "logs" / "desktop.log").read_text() == "hello\n"


def test_the_command_line_opens_it_too(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []

    def run(given: str | None, *, port: int | None, window: bool) -> int:
        seen.append((given, port, window))
        return 0

    monkeypatch.setattr(desktop, "run", run)
    assert cli(["--home", str(home), "app", "--port", "8800", "--no-window"]) == 0
    assert seen == [(str(home), 8800, False)]
