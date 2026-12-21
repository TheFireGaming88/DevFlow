"""Fallback models for the Claude CLI runtime (MOD-007): `--fallback-model`."""

from __future__ import annotations

import json
from pathlib import Path

from devflow.domain.enums import ValidationStatus
from devflow.orchestrator.runner import build_outcome
from devflow.runtimes.base import RunRequest
from devflow.runtimes.model_catalog import fell_back
from tests.conftest import CLAUDE_FIXTURES, FakeClaude
from tests.fakes.fake_claude import HELP
from tests.integration.test_claude_cli_adapter import _adapter, _run


def _as_model(tmp_path: Path, model: str) -> str:
    """The recorded success run, as if Claude Code had used ``model``."""
    lines = (CLAUDE_FIXTURES / "structured_success.jsonl").read_text().splitlines()
    result = json.loads(lines[-1])
    usage = result["modelUsage"]
    result["modelUsage"] = {model: next(iter(usage.values()))}
    path = tmp_path / "fallback.jsonl"
    path.write_text("\n".join([*lines[:-1], json.dumps(result)]) + "\n")
    return str(path)


def test_fallbacks_are_passed_in_order_without_the_main_model(
    fake_claude: FakeClaude, tmp_path: Path
) -> None:
    adapter = _adapter(
        fake_claude,
        fake_claude.env("structured_success.jsonl"),
        fallback_models=["opus", "sonnet", "opus", "nonsense-model"],
    )
    run = adapter.validate(RunRequest(prompt="x", cwd=tmp_path, model="sonnet"))
    assert run.fallback_models == ["opus", "nonsense-model"]
    assert any("fallback model 'nonsense-model' is not a recognized" in w for w in run.warnings)
    _run(adapter, RunRequest(prompt="x", cwd=tmp_path, model="haiku"))
    argv = fake_claude.calls()[0]["argv"]
    assert isinstance(argv, list)
    i = argv.index("--fallback-model")
    assert argv[i + 1] == "opus,sonnet,nonsense-model"


def test_no_flag_without_fallbacks_or_on_an_older_cli(
    fake_claude: FakeClaude, tmp_path: Path
) -> None:
    _run(
        _adapter(fake_claude, fake_claude.env("structured_success.jsonl")),
        RunRequest(prompt="x", cwd=tmp_path),
    )
    assert "--fallback-model" not in fake_claude.calls()[-1]["argv"]  # type: ignore[operator]

    old_help = HELP.replace("  --fallback-model <model>\n", "")
    env = fake_claude.env("structured_success.jsonl", FAKE_CLAUDE_HELP=old_help)
    adapter = _adapter(fake_claude, env, fallback_models=["sonnet"])
    status = adapter.describe()
    assert status.available and any("has no --fallback-model" in w for w in status.warnings)
    result, _ = _run(adapter, RunRequest(prompt="x", cwd=tmp_path, model="haiku"))
    assert result.status == "succeeded"
    assert "--fallback-model" not in fake_claude.calls()[-1]["argv"]  # type: ignore[operator]


def test_a_fallback_run_is_reported_not_failed(fake_claude: FakeClaude, tmp_path: Path) -> None:
    env = fake_claude.env(_as_model(tmp_path, "claude-sonnet-5-5"))
    adapter = _adapter(fake_claude, env, fallback_models=["sonnet"])
    request = RunRequest(prompt="x", cwd=tmp_path, model="opus")
    run = adapter.validate(request)
    result, _ = _run(adapter, request)
    assert result.status == "succeeded"
    assert any("was busy or unavailable; the CLI used the fallback" in w for w in result.warnings)
    outcome = build_outcome("task_x", run, result)
    assert outcome.validation.status != ValidationStatus.FAILED
    assert any("ran as fallback claude-sonnet-5-5" in u for u in outcome.validation.unverified)

    # Without that fallback configured, the same report is a model mismatch.
    plain = _adapter(fake_claude, env)
    run = plain.validate(request)
    result, _ = _run(plain, request)
    outcome = build_outcome("task_x", run, result)
    assert any("requested model opus" in f for f in outcome.validation.checks_failed)


def test_fell_back_needs_every_reported_model_to_be_a_fallback() -> None:
    assert fell_back(["sonnet"], ["claude-sonnet-5-5"])
    assert not fell_back(["sonnet"], ["claude-sonnet-5-5", "claude-opus-5-5"])
    assert not fell_back([], ["claude-sonnet-5-5"]) and not fell_back(["sonnet"], [])
