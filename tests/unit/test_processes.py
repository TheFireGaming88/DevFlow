import os
import subprocess
import sys
from pathlib import Path

import pytest

from devflow.core.processes import launch_command, process_running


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
