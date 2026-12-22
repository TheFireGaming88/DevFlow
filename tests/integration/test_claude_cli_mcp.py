"""MCP policy of the Claude CLI adapter, replayed from recorded live streams.

Recorded with Claude Code 2.1.353: in `claude -p` a project's .mcp.json server is
started without approval (`mcp_project_loaded.jsonl`); with --strict-mcp-config and
--mcp-config only the passed server loads, reported as source "dynamic"
(`mcp_strict_dynamic.jsonl`).
"""

from __future__ import annotations

import os

from devflow.runtimes.base import EventKind, RunRequest
from tests.conftest import CLAUDE_FIXTURES, FakeClaude
from tests.integration.test_claude_cli_adapter import _adapter, _run

APPROVED = {"approved": {"command": "/bin/true", "args": []}}


def test_project_server_loaded_anyway_stops_the_run(fake_claude: FakeClaude) -> None:
    adapter = _adapter(
        fake_claude, fake_claude.env(str(CLAUDE_FIXTURES / "mcp_project_loaded.jsonl"))
    )
    result, events = _run(adapter, RunRequest(prompt="Reply with ok"))
    assert result.status == "failed" and result.error_type == "mcp_guard"
    assert result.error is not None and "probe" in result.error
    started = next(e for e in events if e.kind == EventKind.STARTED)
    assert started.data["mcp_servers"] == [
        {"name": "probe", "status": "failed", "source": "project"}
    ]
    argv = fake_claude.calls()[0]["argv"]
    assert isinstance(argv, list) and "--strict-mcp-config" in argv


def test_claude_config_policy_leaves_mcp_to_claude_code(fake_claude: FakeClaude) -> None:
    adapter = _adapter(
        fake_claude,
        fake_claude.env(str(CLAUDE_FIXTURES / "mcp_project_loaded.jsonl")),
        mcp="claude_config",
    )
    run = adapter.validate(RunRequest(prompt="Reply with ok", mcp_servers=APPROVED))
    assert any("claude_config" in w for w in run.warnings)
    result, _ = _run(adapter, RunRequest(prompt="Reply with ok"))
    assert result.status == "succeeded"
    argv = fake_claude.calls()[-1]["argv"]
    assert isinstance(argv, list)
    assert "--strict-mcp-config" not in argv and "--mcp-config" not in argv


def test_approved_servers_go_through_a_private_file(fake_claude: FakeClaude) -> None:
    adapter = _adapter(
        fake_claude, fake_claude.env(str(CLAUDE_FIXTURES / "mcp_strict_dynamic.jsonl"))
    )
    result, events = _run(adapter, RunRequest(prompt="Reply with ok", mcp_servers=APPROVED))
    assert result.status == "succeeded", result.error
    started = next(e for e in events if e.kind == EventKind.STARTED)
    assert started.data["mcp_servers"][0]["source"] == "dynamic"
    call = fake_claude.calls()[0]
    argv = call["argv"]
    assert isinstance(argv, list)
    assert argv.index("--strict-mcp-config") < argv.index("--mcp-config")
    seen = call["mcp_config"]
    assert isinstance(seen, dict)
    assert seen["content"] == {"mcpServers": APPROVED}
    if os.name != "nt":  # Windows keeps a user's temporary folder private by its ACL
        assert seen["mode"] == "0o600"
    assert not os.path.exists(seen["path"])  # removed after the run
    assert str(APPROVED["approved"]["command"]) not in " ".join(argv)


def test_probe_requires_mcp_flags_only_for_the_approved_policy(fake_claude: FakeClaude) -> None:
    old_help = (
        "--print --output-format --verbose --model --effort --permission-mode "
        "--permission-prompts --allowedTools --disallowedTools --resume --json-schema "
        "--append-system-prompt"
    )
    strict = _adapter(fake_claude, fake_claude.env(FAKE_CLAUDE_HELP=old_help)).describe()
    assert not strict.available and "--strict-mcp-config" in strict.detail
    relaxed = _adapter(
        fake_claude, fake_claude.env(FAKE_CLAUDE_HELP=old_help), mcp="claude_config"
    ).describe()
    assert relaxed.available, relaxed.detail
