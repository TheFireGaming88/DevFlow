import os
import subprocess
import sys
from pathlib import Path

import pytest

from devflow.core.processes import launch_command, no_window, own_command, process_running


def test_process_running() -> None:
    assert process_running(os.getpid()) is True
    assert process_running(0) is False
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    assert process_running(done.pid) is False
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert process_running(alive.pid) is True
        if sys.platform == "win32" or os.path.exists(f"/proc/{alive.pid}/cmdline"):
            # A reused pid running another program does not count.
            assert process_running(alive.pid, name_hint="no-such-program") is False
    finally:
        alive.kill()
        alive.wait()


def test_an_npm_shim_is_replaced_by_the_program_it_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "node_modules" / "@anthropic-ai" / "claude-code"
    package.mkdir(parents=True)
    shim = tmp_path / "claude.cmd"
    call = '"%_prog%"  "%dp0%\\node_modules\\@anthropic-ai\\claude-code\\cli.js" %*'
    shim.write_text(f"@ECHO off\nendLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & {call}\n")
    assert launch_command(str(shim), platform="win32") == [str(shim)]  # nothing behind it

    (package / "cli.js").write_text("")
    (tmp_path / "node.exe").write_text("")
    expected = [str(tmp_path / "node.exe"), str(package / "cli.js")]
    assert launch_command(str(shim), platform="win32") == expected

    (package / "claude.exe").write_text("")
    shim.write_text('"%dp0%\\node_modules\\@anthropic-ai\\claude-code\\claude.exe"   %*\n')
    assert launch_command(str(shim), platform="win32") == [str(package / "claude.exe")]
    assert launch_command(str(shim), platform="linux") == [str(shim)]
    assert launch_command("C:/x/claude.exe", platform="win32") == ["C:/x/claude.exe"]


def test_own_command_of_the_packaged_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert own_command("mcp-server", "maya")["args"] == [
        "-P",
        "-m",
        "devflow",
        "mcp-server",
        "maya",
    ]
    program = tmp_path / "DevFlow.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(program))
    own = own_command("mcp-server", "maya")
    assert own["args"] == ["mcp-server", "maya"]
    assert Path(own["command"]).parent == tmp_path
    assert Path(own["command"]).stem == "devflow-cli"


def test_children_get_no_window_of_their_own() -> None:
    if sys.platform != "win32":
        assert no_window() == 0  # anything else is refused there
    else:
        assert no_window() in (0, subprocess.CREATE_NO_WINDOW)
    done = subprocess.run([sys.executable, "-c", "pass"], creationflags=no_window(), check=False)
    assert done.returncode == 0


# os.write, not print: the signal may arrive while "ready" is still being printed.
CHILD = """
import os, signal, sys, time
def stop(*_):
    os.write(1, b"stopped cleanly")
    sys.exit(7)
signal.signal(getattr(signal, "SIGBREAK", signal.SIGINT), stop)
os.write(1, b"ready\\n")
for _ in range(300):  # Ctrl+Break does not cut a sleep short
    time.sleep(0.1)
"""

PARENT = """
import subprocess, sys
from devflow.core.processes import interrupt, no_window
child, report = sys.argv[1:]
options = (
    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | no_window()}
    if sys.platform == "win32"
    else {"start_new_session": True}
)
proc = subprocess.Popen(
    [sys.executable, "-c", child], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
    **options,
)
first = proc.stdout.readline().strip()
interrupt(proc)
rest = proc.stdout.read().strip()
with open(report, "w") as out:
    out.write(f"{no_window()} {first}, {rest}, {proc.wait(20)}")
"""


@pytest.mark.parametrize("console", [True, False])
def test_a_child_is_interrupted_with_and_without_a_console(tmp_path: Path, console: bool) -> None:
    """Without a console, as in the desktop program, the child has a hidden one."""
    report = tmp_path / "report.txt"
    flags, expected = 0, 0
    if sys.platform == "win32" and not console:
        flags, expected = subprocess.DETACHED_PROCESS, subprocess.CREATE_NO_WINDOW
    subprocess.run(
        [sys.executable, "-c", PARENT, CHILD, str(report)],
        stdin=subprocess.DEVNULL,
        creationflags=flags,
        timeout=40,
        check=True,
    )
    assert report.read_text() == f"{expected} ready, stopped cleanly, 7"
