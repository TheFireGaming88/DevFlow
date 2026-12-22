"""Output of the command line where the console cannot show every character."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("output", ["cp1252:strict", "cp1252:surrogateescape"])
def test_output_to_an_old_code_page_loses_no_command(home: Path, output: str) -> None:
    """Windows writes to files and other programs in cp1252, which lacks most characters."""
    env = {**os.environ, "PYTHONIOENCODING": output, "PYTHONUTF8": "0"}

    def run(*args: str) -> str:
        done = subprocess.run(
            [sys.executable, "-m", "devflow", "--home", str(home), *args],
            capture_output=True,
            env=env,
            timeout=60,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout.decode("cp1252")

    run("init")
    run("task", "submit", "Perché \u2192 \u2713 \u65e5\u672c")
    assert "Perché" in run("task", "list")
    (task,) = json.loads(run("task", "list", "--json"))
    assert task["request_text"] == "Perché \u2192 \u2713 \u65e5\u672c"
