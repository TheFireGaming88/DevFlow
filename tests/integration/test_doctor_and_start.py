"""First run and self-check: doctor, serve's own set-up, backups, API for applications."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pytest

from devflow import __version__
from devflow.app_context import initialize
from devflow.capabilities import apps
from devflow.config import secrets as secrets_module
from devflow.storage.db import Database
from devflow.web.app import CLIENT_HEADER
from tests.conftest import FakeClaude
from tests.integration.test_app_connections import copied_entry, fake_studio, maya_http  # noqa: F401
from tests.integration.test_cli_runtimes import configured, run  # noqa: F401
from tests.integration.test_web import client_factory  # noqa: F401

HEADERS = {CLIENT_HEADER: "test"}


@pytest.fixture(autouse=True)
def _no_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(secrets_module, "_keyring", lambda: None)


def _levels(out: str) -> dict[str, str]:
    return {c["name"]: c["level"] for c in json.loads(out)}


def test_doctor_before_and_after_init(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "--home", str(home), "doctor", "--json")
    assert code == 1 and _levels(out)["data"] == "problem"
    assert not home.exists()  # looking changes nothing
    code, out, _ = run(capsys, "--home", str(home), "doctor")
    assert "fix: devflow init" in out


def test_doctor_reports_claude_and_servers(
    configured: FakeClaude,  # noqa: F811
    home: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = initialize(home)[0]
    game = tmp_path / "game"
    game.mkdir()
    run(capsys, "project", "add", "game", "--path", str(game))
    prepared = apps.Prepared(fake_studio())
    monkeypatch.setattr("devflow.capabilities.service.prepare", lambda *a, **k: prepared)
    ctx.capabilities.connect_app("game", "roblox-studio", test=False)
    code, out, _ = run(capsys, "doctor", "--json")
    levels = _levels(out)
    assert code == 0 and levels["Claude Code"] == "ok"
    assert levels["MCP server Roblox_Studio"] == "warning"  # never tested
    code, out, _ = run(capsys, "doctor", "--connect", "--json")
    assert _levels(out)["MCP server Roblox_Studio"] == "ok"


def _older_home(home: Path) -> Database:
    """What an earlier version leaves behind: its schema, with a project in it."""
    home.mkdir()
    db = Database(home / "devflow.db")
    db.migrate(target=15)
    with sqlite3.connect(db.path) as conn:
        conn.execute(
            "INSERT INTO projects(id, name, description, instructions, created_at, updated_at)"
            " VALUES ('prj_1', 'old', '', '', '2026-01-01', '2026-01-01')"
        )
    conn.close()
    return db


def _projects(database: Path) -> list[str]:
    conn = sqlite3.connect(database)
    try:
        return [row[0] for row in conn.execute("SELECT name FROM projects")]
    finally:
        conn.close()


def test_an_update_backs_up_the_database(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = _older_home(home)
    backups = home / "backups"
    copy = backups / f"devflow-before-{__version__}.db"
    ctx, applied, _ = initialize(home)
    assert applied and ctx.db.schema_version() == ctx.db.latest_version()
    assert _projects(copy) == ["old"] and Database(copy).schema_version() == 15
    assert initialize(home)[1] == []  # nothing to change: no other copy
    assert [p.name for p in backups.iterdir()] == [copy.name]

    # Later updates: only the last two copies stay.
    for number, version in enumerate(("7.0.0", "8.0.0")):
        os.utime(copy, (number, number))
        monkeypatch.setattr("devflow.storage.db.__version__", version)
        monkeypatch.setattr(Database, "latest_version", lambda self: 9999)
        assert old.backup_before_migrating(backups)
    names = sorted(p.name for p in backups.iterdir())
    assert names == ["devflow-before-7.0.0.db", "devflow-before-8.0.0.db"]


def test_a_failed_update_says_where_the_copy_is(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from devflow import desktop
    from devflow.storage import db as storage

    _older_home(home)
    copy = home / "backups" / f"devflow-before-{__version__}.db"
    real = storage._migrations()
    broken = [*[m for m in real if m[0] <= 16], (17, "0017_broken.sql", "SELECT nothing;")]
    monkeypatch.setattr(storage, "_migrations", lambda: broken)
    code, _, err = run(capsys, "--home", str(home), "init")
    assert code == 3 and str(copy) in err and "Nothing is lost" in err
    # 0016 went through before the failure. A second attempt keeps the older copy.
    shown: list[str] = []
    monkeypatch.setattr(desktop, "message_box", lambda text, error=False: shown.append(text))
    (home / "preferences.json").write_text('{"language": "it"}')
    assert desktop.main(["--home", str(home), "--no-window"]) == 3
    assert str(copy) in shown[0] and "Non hai perso niente" in shown[0]
    assert Database(copy).schema_version() == 15 and _projects(copy) == ["old"]
    # The corrected program goes on from there.
    monkeypatch.setattr(storage, "_migrations", lambda: real)
    assert initialize(home)[1][0] == 17 and _projects(home / "devflow.db") == ["old"]


def test_serve_sets_up_and_explains_a_busy_port(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with socket.create_server(("127.0.0.1", 0)) as taken:
        port = str(taken.getsockname()[1])
        code, out, err = run(capsys, "--home", str(home), "serve", "--port", port)
    assert code != 0 and "already in use" in err
    assert "DevFlow home" in out and (home / "devflow.db").exists()


def test_applications_over_the_api(
    client_factory: Any,  # noqa: F811
    tmp_path: Path,
    maya_http: str,  # noqa: F811
) -> None:
    client, _, _ = client_factory("structured_success.jsonl")
    listed = {a["id"]: a for a in client.get("/api/apps").json()}
    assert set(listed) == {"roblox-studio", "maya", "maya-scripts"} and listed["maya"]["steps"]
    root = tmp_path / "scene"
    root.mkdir()
    body = {"name": "scene", "path": str(root)}
    project = client.post("/api/projects", json=body, headers=HEADERS).json()["id"]
    url = f"/api/projects/{project}/connect"
    bad = client.post(url, json={"app": "maya", "entry": "x"}, headers=HEADERS)
    assert bad.status_code == 422
    done = client.post(
        url, json={"app": "maya", "entry": copied_entry(maya_http)}, headers=HEADERS
    ).json()
    assert done["test"]["ready"] and done["capability"]["tool_policy"] == "all"
    assert "jX7DI" not in json.dumps(done)
    cap = f"/api/capabilities/{done['capability']['id']}"
    changed = client.post(f"{cap}/policy", json={"policy": "read"}, headers=HEADERS)
    assert changed.json()["tool_policy"] == "read"
    assert client.post(f"{cap}/test", headers=HEADERS).json()["ready"]
    names = [c["name"] for c in client.get("/api/doctor").json()]
    assert "MCP server maya" in names


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe")
def test_studio_starts_for_a_user_name_with_a_space(tmp_path: Path) -> None:
    import os
    import subprocess

    data = tmp_path / "Mario Rossi" / "Local"
    (data / "Roblox").mkdir(parents=True)
    (data / "Roblox" / "mcp.bat").write_text("@echo started\n")
    env = {**os.environ, "LOCALAPPDATA": str(data)}
    entry = apps.roblox_for_this_user(apps.ROBLOX_WINDOWS, str(data))
    out = subprocess.run(
        [entry["command"], *entry["args"]], env=env, capture_output=True, text=True, timeout=20
    )
    assert "started" in out.stdout
