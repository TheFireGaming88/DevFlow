"""`devflow run --plan`, `task interpret`, `task answer`, and `chat send --plan`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import FakeClaude
from tests.integration.test_chat_plan import ASKING
from tests.integration.test_chat_service import GOOD
from tests.integration.test_chat_service import _fixture as outcome_fixture
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_interpreter import BRIEF
from tests.integration.test_interpreter import _fixture as brief_fixture


def _sequence(tmp_path: Path, brief: object) -> str:
    return ",".join([brief_fixture(tmp_path, brief), outcome_fixture(tmp_path, GOOD)])


def test_run_plan_asks_then_answer_runs(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    _use(monkeypatch, configured, "", FAKE_CLAUDE_SEQUENCE=_sequence(tmp_path, ASKING))
    code, out, _ = run(capsys, "run", "make a dog", "--plan", "--cwd", str(tmp_path))
    assert code == 75, out
    assert "Which dog breed?" in out and "devflow task answer" in out
    code, out, _ = run(capsys, "task", "list", "--json")
    (task,) = json.loads(out)
    assert task["state"] == "planning"

    code, out, _ = run(capsys, "task", "answer", task["id"], "A corgi", "--quiet")
    assert code == 0, out
    calls = configured.calls()
    assert len(calls) == 2 and "A corgi" in str(calls[1]["stdin"])
    code, _, err = run(capsys, "task", "answer", task["id"], "again")
    assert code != 0 and "not waiting" in err


def test_run_plan_without_questions_prints_the_brief(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    _use(monkeypatch, configured, "", FAKE_CLAUDE_SEQUENCE=_sequence(tmp_path, BRIEF))
    code, out, _ = run(capsys, "run", "make a dog", "--plan", "--cwd", str(tmp_path))
    assert code == 0, out
    assert "Task brief" in out and "planned; running on claude-cli" in out


def test_task_interpret_json(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    _use(monkeypatch, configured, brief_fixture(tmp_path, BRIEF))
    code, out, _ = run(capsys, "task", "submit", "make a dog", "--json")
    task_id = json.loads(out)["id"]
    code, out, _ = run(capsys, "task", "interpret", task_id, "--json")
    assert code == 0, out
    data = json.loads(out)
    assert data["brief"]["domain"] == "3d_art" and data["task"]["state"] == "planning"
    code, _, err = run(capsys, "task", "interpret", task_id)
    assert code != 0 and "only new tasks" in err


def test_chat_send_plan_question_and_answer(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    _use(monkeypatch, configured, "", FAKE_CLAUDE_SEQUENCE=_sequence(tmp_path, ASKING))
    code, out, _ = run(capsys, "chat", "new", "--json")
    conv = json.loads(out)["id"]
    code, out, _ = run(capsys, "chat", "send", conv, "make a dog", "--plan", "--quiet")
    assert code == 75, out
    assert "Which dog breed?" in out and f"devflow chat send {conv}" in out
    code, out, _ = run(capsys, "chat", "send", conv, "A corgi", "--quiet")
    assert code == 0, out
    code, out, _ = run(capsys, "chat", "show", conv)
    assert "(question)" in out and "(answer)" in out
    assert GOOD["response"] in out
