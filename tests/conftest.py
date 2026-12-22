from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from devflow.core.redaction import clear_registered_secrets
from devflow.runtimes import claude_update
from devflow.storage.db import Database

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    # Never touch the developer's real DevFlow home or leak API keys into tests.
    monkeypatch.setenv("DEVFLOW_HOME", str(tmp_path / "devflow-home"))
    for var in ("DEVFLOW_LOG_LEVEL", "DEVFLOW_CLAUDE_EXECUTABLE", "DEVFLOW_WEB_PORT"):
        monkeypatch.delenv(var, raising=False)
    # No test asks the real servers for the newest Claude Code.
    monkeypatch.setattr(claude_update, "RELEASES", "http://127.0.0.1:9/{channel}")
    monkeypatch.setattr(claude_update, "NPM_TAGS", "http://127.0.0.1:9/npm")
    monkeypatch.setattr(claude_update, "FIRST_SECONDS", 3600.0)
    clear_registered_secrets()
    yield
    clear_registered_secrets()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "devflow-home"


@pytest.fixture
def db(tmp_path: Path) -> Database:
    database = Database(tmp_path / "test.db")
    database.migrate()
    return database


CLAUDE_FIXTURES = FIXTURES / "claude_cli"
FAKE_CLAUDE_SCRIPT = Path(__file__).resolve().parent / "fakes" / "fake_claude.py"


def _windows_launcher(root: Path) -> Path:
    """A real ``claude.exe`` that runs the test double, made with pip's launcher."""
    from pip._vendor.distlib.scripts import ScriptMaker

    source = root / "src"
    source.mkdir()
    (source / "claude.py").write_text(
        "#!python\nimport runpy\n"
        f"runpy.run_path({str(FAKE_CLAUDE_SCRIPT)!r}, run_name='__main__')\n",
        encoding="utf-8",
    )
    maker = ScriptMaker(str(source), str(root), add_launchers=True)
    maker.variants = {""}
    maker.make("claude.py")
    return root / "claude.exe"


class FakeClaude:
    """Builds an executable `claude` test double and the environment that drives it."""

    def __init__(self, root: Path) -> None:
        import json as _json
        import os
        import sys

        self._json = _json
        root.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            self.path = _windows_launcher(root)
        else:
            self.path = root / "claude"
            self.path.write_text(
                f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLAUDE_SCRIPT}" "$@"\n',
                encoding="utf-8",
            )
            self.path.chmod(0o755)
        self.record = root / "calls.jsonl"
        # Windows programs do not start without SYSTEMROOT.
        keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "PATHEXT", "COMSPEC")
        self.base_env = {k: os.environ[k] for k in keep if k in os.environ}
        self.base_env["FAKE_CLAUDE_RECORD"] = str(self.record)

    def env(
        self,
        fixture: str | None = None,
        *,
        mode: str = "replay",
        exit_code: int = 0,
        stderr: str | None = None,
        **extra: str,
    ) -> dict[str, str]:
        env = dict(self.base_env)
        env["FAKE_CLAUDE_MODE"] = mode
        env["FAKE_CLAUDE_EXIT"] = str(exit_code)
        if fixture:
            path = Path(fixture)
            env["FAKE_CLAUDE_FIXTURE"] = str(
                path if path.is_absolute() else CLAUDE_FIXTURES / fixture
            )
        if stderr:
            env["FAKE_CLAUDE_STDERR"] = str(CLAUDE_FIXTURES / stderr)
        env.update(extra)
        return env

    def calls(self) -> list[dict[str, object]]:
        if not self.record.exists():
            return []
        lines = self.record.read_text(encoding="utf-8").splitlines()
        return [self._json.loads(line) for line in lines if line]


@pytest.fixture
def fake_claude(tmp_path: Path) -> FakeClaude:
    return FakeClaude(tmp_path / "fake-claude")
