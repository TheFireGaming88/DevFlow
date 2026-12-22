"""Caveman ultra and ponytail full are on in every chat, from the first message."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from devflow import styles
from devflow.app_context import initialize, open_app
from devflow.config.settings import SkillSettings
from devflow.web.app import create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude
from tests.integration.test_web import _wait_task

H = {"X-DevFlow-Client": "test"}
CAVEMAN, PONYTAIL = "# ultracave", "# Ponytail"


def _instructions(call: dict[str, object]) -> str:
    argv = call["argv"]
    assert isinstance(argv, list)
    return str(argv[argv.index("--append-system-prompt") + 1])


@pytest.mark.parametrize("on", [True, False])
def test_every_chat_has_both_styles_unless_they_are_turned_off(
    monkeypatch: pytest.MonkeyPatch,
    fake_claude: FakeClaude,
    home: Path,
    on: bool,
) -> None:
    monkeypatch.setenv("DEVFLOW_CLAUDE_EXECUTABLE", str(fake_claude.path))
    for key, value in fake_claude.env("outcome_schema_success.jsonl").items():
        monkeypatch.setenv(key, value)
    initialize(home)
    if not on:
        (home / "config.toml").write_text("[skills]\nstyles = []\n")
    runs = RunManager()  # the program as it starts, with its own settings
    with TestClient(create_app(open_app(home), allowed_hosts={"testserver"}, runs=runs)) as client:
        for _ in range(2):  # two new chats, two messages in each
            conv = client.post("/api/conversations", json={}, headers=H).json()
            for text in ("ciao, spiegami i menu", "and in English"):
                r = client.post(
                    f"/api/conversations/{conv['id']}/messages", json={"text": text}, headers=H
                )
                _wait_task(client, runs, r.json()["task"]["id"])
    work = [c for c in fake_claude.calls() if "DevFlow" in _instructions(c)]
    assert len(work) >= 4
    for call in work[-4:]:
        assert (CAVEMAN in _instructions(call)) is on
        assert (PONYTAIL in _instructions(call)) is on


def test_the_texts_come_whole_and_with_their_licences() -> None:
    note, caveman, ponytail = styles.guidance(SkillSettings().styles)
    assert "caveman (level ultra), ponytail (level full)" in note
    assert caveman.startswith(CAVEMAN) and "Payload verbatim?" in caveman
    assert ponytail.startswith(PONYTAIL) and "Never cut: validation" in ponytail
    assert styles.guidance([]) == []
    folder = resources.files(styles)
    for name, words in {
        "LICENSE-caveman.txt": "Apache License",
        "NOTICE-caveman.txt": "Julius Brussee",
        "LICENSE-ponytail.txt": "MIT License",
    }.items():
        assert words in folder.joinpath(name).read_text(encoding="utf-8")


def test_the_instructions_fit_a_windows_command_line() -> None:
    """32,767 characters for everything; the other instructions take a few thousand."""
    assert len("\n\n".join(styles.guidance(SkillSettings().styles))) < 8000
