"""`devflow research ask|show|sources` and plan-first research in `devflow run --plan`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_research import FINDINGS, RESEARCHING_BRIEF, SECTION
from tests.integration.test_workflow_runner import structured


def test_ask_then_show_and_sources(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    fixture = structured(tmp_path, "research_web.jsonl", "research.jsonl", FINDINGS)
    _use(monkeypatch, configured, fixture)
    code, out, err = run(capsys, "research", "ask", "Which Python release is current?")
    assert code == 0, out + err
    assert "> WebSearch: official Python downloads page python.org" in out
    assert "> WebFetch: https://www.python.org/downloads/" in out
    assert "2 source(s) cited, 1 fetched in this run." in out
    assert "(documented; [1]; fetched) 3.15.3 is the latest stable release" in out
    assert "(third_party_claim; [2]; not verified by a fetch) 3.16 is near" in out
    task_id = out.strip().splitlines()[-1].split()[1]
    assert out.strip().endswith("completed")

    code, out, _ = run(capsys, "research", "show", task_id)
    assert code == 0 and "Researched: Which Python release is current?" in out
    code, out, _ = run(capsys, "research", "show", task_id, "--json")
    (bundle,) = json.loads(out)
    assert bundle["sources"][0]["fetched"] is True
    code, out, _ = run(capsys, "research", "sources", "--url", "python.org")
    assert code == 0 and "yes (200)" in out and "official_docs" in out
    code, out, _ = run(capsys, "research", "sources", "--json")
    assert [s["fetched"] for s in json.loads(out)] == [True, False]


def test_ask_json_and_failure_exit_code(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
) -> None:
    _use(monkeypatch, configured, "research_web.jsonl")  # no structured result
    code, out, _ = run(capsys, "research", "ask", "Which Python release is current?", "--json")
    assert code == 1
    data = json.loads(out)
    assert data["task"]["state"] == "failed" and data["bundle"] is None
    assert data["warnings"] == ["the runtime returned no structured research result"]


def test_run_plan_researches_the_brief_questions_first(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    sequence = [
        structured(tmp_path, "structured_success.jsonl", "brief.jsonl", RESEARCHING_BRIEF),
        structured(tmp_path, "research_web.jsonl", "research.jsonl", FINDINGS),
        structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD),
    ]
    _use(monkeypatch, configured, sequence[0], FAKE_CLAUDE_SEQUENCE=",".join(sequence))
    work = tmp_path / "work"
    work.mkdir()
    code, out, err = run(capsys, "run", "make it current", "--plan", "--cwd", str(work))
    assert code == 0, out + err
    assert "researching 1 question(s) on claude-cli" in out
    assert "Researched: - Which Python release is current?" in out
    calls = configured.calls()
    assert len(calls) == 3 and SECTION in str(calls[2]["stdin"])
