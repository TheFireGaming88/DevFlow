"""Token counts per model, as Claude Code reports them, kept with the outcome (MOD-005)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.domain.enums import TaskState
from devflow.runtimes.claude_stream import token_usage
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_workflow_runner import CHECK, FIX, RUN, Env, flow, structured

# The recorded live result in structured_success.jsonl reports these for one call.
ONE_CALL = {"input": 6, "output": 57, "cache_read": 20078, "cache_creation": 20123}


def test_token_usage_keeps_counts_and_drops_costs() -> None:
    result = {
        "modelUsage": {
            "m1": {"inputTokens": 3, "outputTokens": 4, "costUSD": 0.1, "contextWindow": 9},
            "m2": {"inputTokens": True, "outputTokens": "5"},  # not counts
            "m3": "bad",
        }
    }
    assert token_usage(result) == {"m1": {"input": 3, "output": 4}}
    assert token_usage({}) == {} and token_usage(None) == {}


def test_run_outcome_and_task_show_list_tokens(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
    home: Path,
) -> None:
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    _use(monkeypatch, configured, good)
    code, out, err = run(capsys, "run", "say ok", "--cwd", str(tmp_path))
    assert code == 0, err
    task_id = out.split("task      ")[1].split()[0]
    outcome = initialize(home)[0].tasks.outcome(task_id)
    assert outcome is not None
    assert outcome.metrics["tokens"] == {"claude-haiku-5-5": ONE_CALL}
    code, out, _ = run(capsys, "task", "show", task_id)
    assert "tokens:     claude-haiku-5-5: 6 input, 57 output, 20078 cache read" in out


def test_workflow_calls_in_one_session_count_once(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)
    env.use(FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "ok"}}))  # the fix round makes it
    env.register(flow(RUN, CHECK, {**FIX, "prompt": "Make the check pass."}))
    summary = env.start()
    assert summary.task.state == TaskState.COMPLETED and len(env.fake.calls()) == 2
    assert summary.outcome is not None
    # Both recorded calls name the same session and the same running total.
    assert summary.outcome.metrics["tokens"] == {"claude-haiku-5-5": ONE_CALL}
