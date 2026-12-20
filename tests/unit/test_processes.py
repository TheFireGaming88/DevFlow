import os
import subprocess
import sys

import pytest

from devflow.core.processes import process_running

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX process checks")


def test_process_running() -> None:
    assert process_running(os.getpid()) is True
    assert process_running(0) is False
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    assert process_running(done.pid) is False
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert process_running(alive.pid) is True
        if os.path.exists(f"/proc/{alive.pid}/cmdline"):
            # A reused pid running another program does not count.
            assert process_running(alive.pid, name_hint="claude") is False
    finally:
        alive.kill()
        alive.wait()
