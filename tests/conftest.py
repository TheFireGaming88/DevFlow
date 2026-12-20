from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from devflow.core.redaction import clear_registered_secrets
from devflow.storage.db import Database

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    # Never touch the developer's real DevFlow home or leak API keys into tests.
    monkeypatch.setenv("DEVFLOW_HOME", str(tmp_path / "devflow-home"))
    for var in ("DEVFLOW_LOG_LEVEL", "DEVFLOW_CLAUDE_EXECUTABLE", "DEVFLOW_WEB_PORT"):
        monkeypatch.delenv(var, raising=False)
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
