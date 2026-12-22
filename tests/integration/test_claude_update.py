"""The button that updates Claude Code: looking for a newer version, and installing it."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from devflow.runtimes import claude_update
from devflow.runtimes.claude_update import ClaudeUpdate, kind_of, newer, rules
from tests.integration.test_web import H, client_factory  # noqa: F401

ROUTE = "/api/claude/update"


class Releases:
    """Stands for the servers that know the newest version."""

    def __init__(self) -> None:
        self.answers = {"/latest": "2.1.355\n", "/stable": "2.1.352\n"}
        self.asked: list[tuple[str, dict[str, str]]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                outer.asked.append((self.path, dict(self.headers)))
                answer = outer.answers.get(self.path)
                self.send_response(200 if answer is not None else 404)
                self.end_headers()
                self.wfile.write((answer or "not here").encode())

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def releases(monkeypatch: pytest.MonkeyPatch) -> Iterator[Releases]:
    fake = Releases()
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setattr(claude_update, "RELEASES", fake.url + "/{channel}")
    monkeypatch.setattr(claude_update, "NPM_TAGS", fake.url + "/npm")
    monkeypatch.setattr(claude_update, "POLL_SECONDS", 0.05)
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def config(tmp_path: Path) -> Path:
    """The folder with the user's own Claude Code settings."""
    folder = tmp_path / "claude-config"
    folder.mkdir()
    return folder


@pytest.fixture
def make(client_factory: Any, releases: Releases, config: Path, tmp_path: Path) -> Any:  # noqa: F811
    def build(**env: str) -> tuple[Any, ClaudeUpdate]:
        env = {
            "CLAUDE_CONFIG_DIR": str(config),
            "FAKE_CLAUDE_INSTALLED": str(tmp_path / "installed"),
            **env,
        }
        client, _, _ = client_factory("structured_success.jsonl", **env)
        return client, client.app.state.claude_update

    return build


def ends(client: Any, state: str) -> dict[str, Any]:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        now: dict[str, Any] = client.get(ROUTE).json()
        if now["state"] == state:
            return now
        time.sleep(0.05)
    raise AssertionError(f"never {state}: {now}")


def test_a_newer_version_is_offered_and_installed(make: Any, releases: Releases) -> None:
    client, update = make(FAKE_CLAUDE_NEWEST="2.1.355")
    assert client.get(ROUTE).json() == {"state": "none"}  # nobody has looked yet
    update.check()
    offered = client.get(ROUTE).json()
    assert (offered["state"], offered["installed"], offered["newest"]) == (
        "available",
        "2.1.353",
        "2.1.355",
    )
    path, headers = releases.asked[0]
    assert path == "/latest" and len(releases.asked) == 1
    assert {k.lower() for k in headers} <= {"host", "user-agent", "accept-encoding", "connection"}
    assert headers["User-Agent"] == "devflow"

    assert client.post(ROUTE).status_code == 403  # the page's header is needed
    assert client.post(ROUTE, headers=H).json()["state"] in ("waiting", "running", "done")
    assert ends(client, "done")["installed"] == "2.1.355"
    runtimes = client.get("/api/status").json()["runtimes"]
    assert runtimes[0]["version"] == "2.1.355"  # read again, and shown everywhere
    update.check()
    assert client.get(ROUTE).json()["state"] == "none"
    refused = client.post(ROUTE, headers=H)
    assert refused.status_code == 409 and "no update" in refused.json()["error"]


@pytest.mark.parametrize("newest", ["2.1.353", "2.1.99", "2.0.400", "", "<html>login</html>"])
def test_nothing_is_offered_without_a_newer_version(
    make: Any, releases: Releases, newest: str
) -> None:
    client, update = make()
    releases.answers["/latest"] = newest
    update.check()
    assert releases.asked and client.get(ROUTE).json() == {"state": "none"}


def test_the_users_channel_and_limits_count(make: Any, releases: Releases, config: Path) -> None:
    client, update = make()
    settings = config / "settings.json"
    settings.write_text('{"autoUpdatesChannel": "stable"}')
    update.check()
    # `claude update` would go back to 2.1.352 here: not something to offer.
    assert releases.asked[-1][0] == "/stable" and client.get(ROUTE).json() == {"state": "none"}
    releases.answers["/stable"] = "2.1.354"
    update.check()
    assert client.get(ROUTE).json()["newest"] == "2.1.354"
    settings.write_text('{"autoUpdatesChannel": "stable", "minimumVersion": "2.1.360"}')
    update.check()
    assert client.get(ROUTE).json() == {"state": "none"}


@pytest.mark.parametrize("where", ["config.toml", "environment", "settings", "no traffic"])
def test_switched_off_means_no_request(
    make: Any, releases: Releases, config: Path, where: str
) -> None:
    env = {
        "environment": {"DISABLE_UPDATES": "1"},
        "no traffic": {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"},
    }.get(where, {})
    client, update = make(**env)
    if where == "config.toml":
        update.adapter.settings.check_updates = False
    if where == "settings":
        (config / "settings.json").write_text('{"env": {"DISABLE_UPDATES": "1"}}')
    update.check()
    assert not releases.asked and client.get(ROUTE).json() == {"state": "none"}


def test_no_network_is_no_news(
    make: Any, releases: Releases, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    client, update = make()
    reachable = claude_update.RELEASES
    monkeypatch.setattr(claude_update, "RELEASES", "http://127.0.0.1:9/{channel}")
    update.check()
    assert client.get(ROUTE).json() == {"state": "none"}
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]
    monkeypatch.setattr(claude_update, "RELEASES", reachable)
    update.check()
    monkeypatch.setattr(claude_update, "RELEASES", "http://127.0.0.1:9/{channel}")
    update.check()  # the network went away again: what was known stays
    assert client.get(ROUTE).json()["state"] == "available"


def test_a_failed_update_says_what_claude_said(make: Any) -> None:
    client, update = make()
    update.check()
    client.post(ROUTE, headers=H)
    failed = ends(client, "failed")
    assert failed["detail"] == "Error: Failed to install native update"
    assert failed["command"] == "claude update" and failed["installed"] == "2.1.353"
    client.post(ROUTE, headers=H)  # and it can be tried again
    assert ends(client, "failed")
    assert not update.adapter.updating.is_set()


def test_a_running_task_is_finished_first(make: Any, tmp_path: Path) -> None:
    gate = tmp_path / "gate"
    client, update = make(FAKE_CLAUDE_NEWEST="2.1.355", FAKE_CLAUDE_GATE=str(gate))
    update.check()
    chat = client.post("/api/conversations", json={}, headers=H).json()["id"]
    sent = client.post(f"/api/conversations/{chat}/messages", json={"text": "work"}, headers=H)
    task = sent.json()["task"]["id"]
    assert client.post(ROUTE, headers=H).json()["state"] == "waiting"
    time.sleep(0.5)
    assert client.get(ROUTE).json()["state"] == "waiting"
    assert not (tmp_path / "installed").exists() and task in client.app.state.runs.active()
    gate.touch()
    assert ends(client, "done")["installed"] == "2.1.355"


def test_a_task_started_meanwhile_waits_for_the_update(make: Any, fake_claude: Any) -> None:
    client, update = make()
    update.adapter.updating.set()
    chat = client.post("/api/conversations", json={}, headers=H).json()["id"]
    sent = client.post(f"/api/conversations/{chat}/messages", json={"text": "work"}, headers=H)
    task = sent.json()["task"]["id"]
    time.sleep(0.7)
    assert not fake_claude.calls() and task in client.app.state.runs.active()
    update.adapter.updating.clear()
    client.app.state.runs.wait(task, timeout=90)
    assert fake_claude.calls()


def test_it_looks_at_the_start_and_then_every_six_hours(
    make: Any, releases: Releases, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert claude_update.CHECK_SECONDS == 6 * 3600
    monkeypatch.setattr(claude_update, "FIRST_SECONDS", 0.05)
    client, update = make()
    assert ends(client, "available")
    time.sleep(0.3)
    assert len(releases.asked) == 1
    update.stop()


def test_versions_are_numbers() -> None:
    assert newer("2.1.100", "2.1.99") and not newer("2.1.99", "2.1.100")
    assert not newer("2.1.99", "2.1.99") and not newer(None, "2.1.99") and not newer("2.1.99", None)


def test_the_organizations_settings_win(tmp_path: Path) -> None:
    (tmp_path / "home" / ".claude").mkdir(parents=True)
    (tmp_path / "ClaudeCode").mkdir()
    own = {"autoUpdatesChannel": "latest", "env": {"DISABLE_AUTOUPDATER": "1"}}
    (tmp_path / "home" / ".claude" / "settings.json").write_text(json.dumps(own))
    env = {"USERPROFILE": str(tmp_path / "home"), "ProgramFiles": str(tmp_path)}
    found = rules(env, "win32")
    # DISABLE_AUTOUPDATER leaves updating by hand, which is what the button does.
    assert found.channel == "latest" and not found.off and found.allow("9.9.9")
    managed = {"autoUpdatesChannel": "stable", "requiredMaximumVersion": "2.1.354"}
    (tmp_path / "ClaudeCode" / "managed-settings.json").write_text(json.dumps(managed))
    found = rules(env, "win32")
    assert found.channel == "stable" and found.allow("2.1.354") and not found.allow("2.1.355")
    (tmp_path / "ClaudeCode" / "managed-settings.json").write_text("not json")
    assert rules(env, "win32").channel == "latest"


@pytest.mark.skipif(sys.platform == "win32", reason="uses symbolic links")
def test_kinds_of_installation(tmp_path: Path) -> None:
    def installed(at: str) -> str:
        program = tmp_path / at
        program.parent.mkdir(parents=True)
        program.touch()
        link = tmp_path / f"claude-{len(list(tmp_path.iterdir()))}"
        os.symlink(program, link)
        return str(link)

    assert kind_of(installed(".local/share/claude/versions/2.1.355")) == "native"
    assert kind_of(installed("lib/node_modules/@anthropic-ai/claude-code/cli.js")) == "npm"
    assert kind_of(installed("Microsoft/WinGet/Packages/Anthropic.ClaudeCode/claude.exe")) == (
        "winget"
    )
    assert kind_of(installed("homebrew/Caskroom/claude-code/2.1.352/claude")) is None


def test_each_kind_has_its_source_and_command(
    make: Any, releases: Releases, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, update = make()
    releases.answers["/npm"] = '{"stable": "2.1.352", "latest": "2.1.354", "next": "2.1.356"}'
    monkeypatch.setattr(claude_update, "kind_of", lambda exe: "npm")
    update.check()
    assert client.get(ROUTE).json()["newest"] == "2.1.354"
    assert update._command("claude")[-1] == "update"
    monkeypatch.setattr(claude_update, "kind_of", lambda exe: "winget")
    assert "Anthropic.ClaudeCode" in update._command("claude")
    assert client.get(ROUTE).json()["command"] == "winget upgrade Anthropic.ClaudeCode"
    monkeypatch.setattr(claude_update, "kind_of", lambda exe: None)
    update.check()  # its package manager has the say
    assert client.get(ROUTE).json() == {"state": "none"}
