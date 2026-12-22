"""Claude CLI adapter against a fake `claude` that replays recorded stream-json."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from devflow.config.settings import ClaudeCliSettings
from devflow.errors import RuntimeUnavailableError, UnsupportedOptionError
from devflow.runtimes.base import CancelToken, EventKind, RunRequest, RuntimeEvent
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from tests.conftest import CLAUDE_FIXTURES, FakeClaude


def _adapter(fake: FakeClaude, env: dict[str, str], **settings: object) -> ClaudeCliAdapter:
    return ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake.path), **settings),  # type: ignore[arg-type]
        base_env=env,
    )


def _run(adapter: ClaudeCliAdapter, request: RunRequest, cancel: CancelToken | None = None):
    events: list[RuntimeEvent] = []
    result = adapter.execute(adapter.validate(request), events.append, cancel)
    return result, events


def test_describe_probes_version_flags_and_auth(fake_claude: FakeClaude) -> None:
    status = _adapter(fake_claude, fake_claude.env()).describe()
    assert status.available, status.detail
    assert status.version == "2.1.353"
    assert status.auth == {
        "loggedIn": True,
        "authMethod": "oauth_token",
        "apiProvider": "firstParty",
    }
    assert "configDirectory" not in status.auth


def test_describe_reports_missing_cli_flags_and_login(fake_claude: FakeClaude) -> None:
    old = _adapter(fake_claude, fake_claude.env(FAKE_CLAUDE_HELP="--print only")).describe()
    assert not old.available and old.problem == "outdated" and "too old" in old.detail
    logged_out = _adapter(fake_claude, fake_claude.env(FAKE_CLAUDE_LOGGED_IN="0")).describe()
    assert not logged_out.available and "not signed in" in logged_out.detail
    assert logged_out.problem == "signed_out"


@pytest.mark.skipif(os.name == "nt", reason="the test double is an .exe there")
def test_an_old_copy_on_path_does_not_hide_the_current_one(
    fake_claude: FakeClaude, tmp_path: Path
) -> None:
    old, new = tmp_path / "npm" / "claude", tmp_path / "user" / ".local" / "bin" / "claude"
    for path in (old, new):
        path.parent.mkdir(parents=True)
    old.write_text("#!/bin/sh\necho '2.0.40 (Claude Code) --print'\n", encoding="utf-8")
    old.chmod(0o755)
    env = {**fake_claude.env(), "HOME": str(tmp_path / "user"), "PATH": f"{old.parent}:/usr/bin"}
    alone = ClaudeCliAdapter(ClaudeCliSettings(), base_env=env).describe()
    assert (alone.problem, alone.version) == ("outdated", "2.0.40")
    new.symlink_to(fake_claude.path)
    adapter = ClaudeCliAdapter(ClaudeCliSettings(), base_env=env)
    assert adapter.describe().available
    assert adapter.resolve_executable() == str(new)


def test_a_claude_that_does_not_answer_is_not_called_missing(fake_claude: FakeClaude) -> None:
    def slow(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("claude", 20)

    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)),
        base_env=fake_claude.env(),
        run_probe=slow,
    )
    assert adapter.describe().problem == "no_answer"


@pytest.mark.parametrize(
    ("said", "error_type", "told"),
    [
        ("Not logged in · Please run /login", "signed_out", "Sign in again"),
        ("OAuth token revoked · Please run /login", "signed_out", "Sign in again"),
        ("You've hit your session limit · resets 3:45pm", "usage_limit", "limit of your Claude"),
        ("API Error: 500 Internal server error", "completed", "API Error: 500"),
    ],
)
def test_sign_in_and_limit_errors_say_what_to_do(
    fake_claude: FakeClaude, tmp_path: Path, said: str, error_type: str, told: str
) -> None:
    lines = (CLAUDE_FIXTURES / "structured_success.jsonl").read_text(encoding="utf-8").splitlines()
    last = json.loads(lines[-1])
    last |= {"is_error": True, "result": said, "terminal_reason": "completed"}
    replay = tmp_path / "error.jsonl"
    replay.write_text("\n".join([*lines[:-1], json.dumps(last)]) + "\n", encoding="utf-8")
    result, _ = _run(_adapter(fake_claude, fake_claude.env(str(replay))), RunRequest(prompt="x"))
    assert (result.status, result.error_type) == ("failed", error_type)
    assert told in str(result.error) and said in str(result.error)


def test_describe_when_executable_missing(tmp_path: Path) -> None:
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable="definitely-not-claude-xyz"), base_env={"PATH": str(tmp_path)}
    )
    status = adapter.describe()
    assert not status.available and "not found" in status.detail
    with pytest.raises(RuntimeUnavailableError):
        adapter.execute(adapter.validate(RunRequest(prompt="hi")), lambda e: None)


def test_describe_warns_about_api_keys(fake_claude: FakeClaude) -> None:
    env = fake_claude.env(ANTHROPIC_API_KEY="sk-ant-api03-" + "A" * 30)
    status = _adapter(fake_claude, env).describe()
    assert any("ANTHROPIC_API_KEY" in w for w in status.warnings)


def test_successful_structured_run(fake_claude: FakeClaude, tmp_path: Path) -> None:
    schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
    adapter = _adapter(fake_claude, fake_claude.env("structured_success.jsonl"))
    result, events = _run(
        adapter,
        RunRequest(
            prompt="Reply ok",
            cwd=tmp_path,
            model="haiku",
            effort="low",
            output_schema=schema,
            append_system_prompt="worker note",
        ),
    )
    assert result.status == "succeeded", result.error
    assert result.structured_output == {"summary": "ok"}
    assert result.effective_models == ["claude-haiku-5-5"]
    assert result.external_session_id == "00000000-0000-4000-8000-000000000001"
    assert result.metrics["claude_code_version"] == "2.1.353"
    assert result.warnings == []
    assert events[0].kind == EventKind.PROCESS and isinstance(events[0].data["pid"], int)
    assert events[0].data["command"] == fake_claude.path.name
    assert events[1].kind == EventKind.STARTED and events[-1].kind == EventKind.RESULT

    call = fake_claude.calls()[0]
    argv = call["argv"]
    assert isinstance(argv, list)
    assert argv[:4] == ["--print", "--output-format", "stream-json", "--verbose"]
    assert "--strict-mcp-config" in argv
    assert "--input-format" not in argv  # nobody writes to this run while it works
    assert "--mcp-config" not in argv  # nothing approved: no MCP servers at all
    assert argv[argv.index("--model") + 1] == "haiku"
    assert argv[argv.index("--effort") + 1] == "low"
    assert argv[argv.index("--permission-mode") + 1] == "auto"
    assert argv[argv.index("--permission-prompts") + 1] == "none"
    assert json.loads(argv[argv.index("--json-schema") + 1]) == schema
    assert argv[argv.index("--append-system-prompt") + 1] == "worker note"
    assert "--bare" not in argv
    assert call["stdin"] == "Reply ok"  # prompt goes through stdin, not argv
    assert call["cwd"] == str(tmp_path)


def test_subscription_mode_strips_api_billing_env(fake_claude: FakeClaude) -> None:
    env = fake_claude.env(
        "structured_success.jsonl",
        ANTHROPIC_API_KEY="sk-ant-api03-" + "B" * 30,
        ANTHROPIC_AUTH_TOKEN="tok",
        CLAUDE_CODE_USE_BEDROCK="1",
        CLAUDE_CODE_EFFORT_LEVEL="max",
        KEEP_ME="yes",
    )
    result, _ = _run(
        _adapter(fake_claude, env), RunRequest(prompt="x", model="haiku", effort="low")
    )
    assert result.status == "succeeded"
    seen = fake_claude.calls()[0]["env"]
    assert seen == {
        "ANTHROPIC_API_KEY": None,
        "ANTHROPIC_AUTH_TOKEN": None,
        "CLAUDE_CODE_EFFORT_LEVEL": None,
        "CLAUDE_CODE_USE_BEDROCK": None,
        "KEEP_ME": "yes",
    }


def test_api_key_billing_mode_passes_env_through(fake_claude: FakeClaude) -> None:
    env = fake_claude.env("structured_success.jsonl", ANTHROPIC_API_KEY="k" * 20)
    adapter = _adapter(fake_claude, env, billing_mode="api_key")
    _run(adapter, RunRequest(prompt="x"))
    assert fake_claude.calls()[0]["env"]["ANTHROPIC_API_KEY"] == "k" * 20  # type: ignore[index]


def test_billing_guard_stops_api_key_runs(fake_claude: FakeClaude, tmp_path: Path) -> None:
    lines = (CLAUDE_FIXTURES / "structured_success.jsonl").read_text().splitlines()
    init = json.loads(lines[0])
    init["apiKeySource"] = "ANTHROPIC_API_KEY"
    fixture = tmp_path / "api_key_run.jsonl"
    fixture.write_text("\n".join([json.dumps(init), *lines[1:]]) + "\n")
    result, _ = _run(_adapter(fake_claude, fake_claude.env(str(fixture))), RunRequest(prompt="x"))
    assert result.status == "failed"
    assert result.error_type == "billing_guard"


def test_permission_denials_are_reported(fake_claude: FakeClaude) -> None:
    result, events = _run(
        _adapter(fake_claude, fake_claude.env("permission_denied.jsonl")), RunRequest(prompt="x")
    )
    assert result.status == "succeeded"
    assert len(result.permission_denials) == 1
    denial = result.permission_denials[0]
    assert denial.tool_name == "Bash"
    assert denial.tool_input["command"] == 'python3 -c "print(41+1)"'
    assert any(e.kind == EventKind.PERMISSION_DENIED for e in events)


def test_resume_passes_session_and_allow_rules(fake_claude: FakeClaude) -> None:
    adapter = _adapter(
        fake_claude,
        fake_claude.env("resume_approved.jsonl"),
        allowed_tools=["Read"],
        disallowed_tools=["WebFetch"],
    )
    result, _ = _run(
        adapter,
        RunRequest(
            prompt="continue",
            resume_session_id="sess-1",
            extra_allowed_tools=['Bash(python3 -c "print(41+1)")'],
        ),
    )
    assert result.status == "succeeded"
    argv = fake_claude.calls()[0]["argv"]
    assert isinstance(argv, list)
    assert argv[argv.index("--resume") + 1] == "sess-1"
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch"
    assert argv[argv.index("--allowedTools") :] == [
        "--allowedTools",
        "Read",
        'Bash(python3 -c "print(41+1)")',
    ]


def test_invalid_model_fails_with_api_error(fake_claude: FakeClaude) -> None:
    env = fake_claude.env("invalid_model.jsonl", exit_code=1, stderr="invalid_model.stderr")
    result, events = _run(
        _adapter(fake_claude, env), RunRequest(prompt="x", model="not-a-real-model-xyz")
    )
    assert result.status == "failed"
    assert result.error_type == "api_error_404"
    assert "issue with the selected model" in (result.error or "")
    assert result.exit_code == 1
    assert any(e.kind == EventKind.WARNING for e in events)  # unrecognized model warning


def test_garbage_output_without_result(fake_claude: FakeClaude) -> None:
    result, events = _run(
        _adapter(fake_claude, fake_claude.env(mode="garbage")), RunRequest(prompt="x")
    )
    assert result.status == "failed"
    assert result.error_type == "no_result"
    assert result.exit_code == 3
    assert "sk-ant-oat01" not in (result.error or "")  # stderr is redacted
    assert [e.kind for e in events[:2]] == [EventKind.PROCESS, EventKind.WARNING]


def test_cancel_sends_interrupt_and_reports_cancelled(fake_claude: FakeClaude) -> None:
    adapter = _adapter(fake_claude, fake_claude.env(mode="hang"))
    cancel = CancelToken()
    seen: list[RuntimeEvent] = []

    def on_event(event: RuntimeEvent) -> None:
        seen.append(event)
        if event.kind == EventKind.STARTED:
            threading.Timer(0.2, cancel.cancel, args=("user pressed stop",)).start()

    started = time.monotonic()
    result = adapter.execute(adapter.validate(RunRequest(prompt="x")), on_event, cancel)
    assert result.status == "cancelled"
    assert result.error == "user pressed stop"
    assert time.monotonic() - started < 10
    assert seen[-1].kind == EventKind.RESULT  # the CLI ended its turn cleanly


def test_timeout_interrupts_run(fake_claude: FakeClaude) -> None:
    adapter = _adapter(fake_claude, fake_claude.env(mode="hang"))
    result, _ = _run(adapter, RunRequest(prompt="x", timeout_seconds=1))
    assert result.status == "timed_out"


def test_kill_after_grace_when_interrupt_ignored(
    fake_claude: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("devflow.runtimes.claude_cli.INTERRUPT_GRACE_SECONDS", 0.5)
    adapter = _adapter(fake_claude, fake_claude.env(mode="ignore_int"))
    started = time.monotonic()
    result, _ = _run(adapter, RunRequest(prompt="x", timeout_seconds=1))
    assert result.status == "timed_out"
    assert time.monotonic() - started < 10


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"model": "claude-opus-4-6", "effort": "xhigh"}, "does not support effort"),
        ({"effort": "extreme"}, "not a Claude Code effort level"),
        ({"output_schema": {"type": "array"}}, "type 'object'"),
    ],
)
def test_validation_rejects_unsupported_options(
    fake_claude: FakeClaude, kwargs: dict[str, object], message: str
) -> None:
    adapter = _adapter(fake_claude, fake_claude.env())
    with pytest.raises(UnsupportedOptionError, match=message):
        adapter.validate(RunRequest(prompt="x", **kwargs))  # type: ignore[arg-type]


def test_validation_warnings_and_statuses(fake_claude: FakeClaude, tmp_path: Path) -> None:
    adapter = _adapter(fake_claude, fake_claude.env())
    run = adapter.validate(RunRequest(prompt="x", model="claude-haiku-4-5", effort="low"))
    assert run.effort_status == "unknown_support" and run.warnings
    run = adapter.validate(RunRequest(prompt="x", effort="high"))
    assert run.model_status == "runtime_default" and run.effort_status == "unknown_support"
    run = adapter.validate(RunRequest(prompt="x", model="sonnet", effort="max"))
    assert run.effort_status == "requested" and run.warnings == []
    with pytest.raises(UnsupportedOptionError, match="does not exist"):
        adapter.validate(RunRequest(prompt="x", cwd=tmp_path / "missing"))


def test_bypass_permissions_requires_explicit_opt_in(fake_claude: FakeClaude) -> None:
    adapter = _adapter(fake_claude, fake_claude.env(), permission_mode="bypassPermissions")
    with pytest.raises(UnsupportedOptionError, match="allow_bypass_permissions"):
        adapter.validate(RunRequest(prompt="x"))
    allowed = _adapter(
        fake_claude,
        fake_claude.env(),
        permission_mode="bypassPermissions",
        allow_bypass_permissions=True,
    )
    assert allowed.validate(RunRequest(prompt="x"))


def test_model_mismatch_is_reported(fake_claude: FakeClaude) -> None:
    result, _ = _run(
        _adapter(fake_claude, fake_claude.env("structured_success.jsonl")),
        RunRequest(prompt="x", model="sonnet"),
    )
    assert any("requested model 'sonnet'" in w for w in result.warnings)


def test_cleanup_report_is_honest(fake_claude: FakeClaude) -> None:
    adapter = _adapter(fake_claude, fake_claude.env("structured_success.jsonl"))
    result, _ = _run(adapter, RunRequest(prompt="x"))
    report = adapter.cleanup(result)
    assert report.removed == ["CLI process (exited)"]
    assert "retain" in report.retained[0]


@pytest.mark.skipif(os.name == "nt", reason="the test double is an .exe there")
def test_claude_is_found_where_its_installer_puts_it(
    fake_claude: FakeClaude, tmp_path: Path
) -> None:
    """Right after installing Claude Code, its folder may not be on PATH yet."""
    bin_dir = tmp_path / "user" / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "claude").symlink_to(fake_claude.path)
    env = {"HOME": str(tmp_path / "user"), "PATH": str(tmp_path)}
    adapter = ClaudeCliAdapter(ClaudeCliSettings(), base_env=env)
    assert adapter.resolve_executable() == str(bin_dir / "claude")
    other = ClaudeCliAdapter(ClaudeCliSettings(executable="other"), base_env=env)
    assert other.resolve_executable() is None
