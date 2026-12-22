"""A run that waits for the user's answer and goes on in the same turn."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.cli.answering import TerminalAnswers
from devflow.config.settings import ClaudeCliSettings
from devflow.domain.enums import ApprovalState, TaskState
from devflow.errors import ValidationError
from devflow.mcp.approval_server import PROMPT_TOOL, ApprovalTools
from devflow.orchestrator.runner import ExecutionRunner
from devflow.policy.inline import InlineApprovals
from devflow.runtimes.base import CancelToken, PermissionDenial, RunRequest, RunResult
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from tests.conftest import FakeClaude
from tests.integration.test_app_connections import _Client, _pending


@pytest.fixture
def ctx(home: Path) -> AppContext:
    return initialize(home)[0]


def _tools(ctx: AppContext, task_id: str, **kw: Any) -> ApprovalTools:
    return ApprovalTools(InlineApprovals(ctx.approvals, task_id=task_id, poll_seconds=0.02, **kw))


def _reply(message: dict[str, Any]) -> dict[str, Any]:
    result = message["result"]
    assert not result["isError"] and [c["type"] for c in result["content"]] == ["text"]
    return dict(json.loads(result["content"][0]["text"]))


def _ask(client: _Client, number: int, tool: str, **tool_input: Any) -> None:
    client.call(number, "ask", tool_name=tool, input=tool_input, tool_use_id=f"toolu_{number}")


def test_the_prompt_tool_answers_as_documented(ctx: AppContext) -> None:
    task = ctx.tasks.submit("edit in studio")
    client = _Client(_tools(ctx, task.id))
    edit = "mcp__Roblox_Studio__multi_edit"
    _ask(client, 1, edit, script="Main", code="print(1)\nprint(2)")
    first = _pending(ctx)
    assert first.target == "Roblox_Studio: multi_edit"
    assert first.description == "script: Main\ncode:\nprint(1)\nprint(2)"
    ctx.approvals.decide(first.id, approve=True)
    assert _reply(client.answer(1)) == {"behavior": "allow"}

    _ask(client, 2, "Bash", command="rm -rf build")
    ctx.approvals.decide(_pending(ctx).id, approve=False, note="keep it")
    denied = _reply(client.answer(2))
    assert denied["behavior"] == "deny" and "keep it" in denied["message"]

    # Two at once: the answer "for the rest of this task" to one covers the other.
    _ask(client, 3, edit, script="A")
    _ask(client, 4, edit, script="B")
    deadline = time.monotonic() + 90
    while len(ctx.approvals.list_approvals(state=ApprovalState.PENDING)) < 2:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    ctx.approvals.decide(_pending(ctx).id, approve=True, for_task=True)
    assert _reply(client.answer(3)) == _reply(client.answer(4)) == {"behavior": "allow"}
    _ask(client, 5, edit, script="C")
    assert _reply(client.answer(5)) == {"behavior": "allow"}
    assert ctx.approvals.list_approvals(state=ApprovalState.PENDING) == []
    # A shell command is remembered exactly, not every command.
    _ask(client, 6, "PowerShell", command="Get-ChildItem")
    ctx.approvals.decide(_pending(ctx).id, approve=True, for_task=True)
    client.answer(6)
    _ask(client, 7, "PowerShell", command="Remove-Item x")
    assert _pending(ctx).description == "command: Remove-Item x"
    client.stdin.close()
    client.thread.join(5)
    assert ctx.approvals.list_approvals(state=ApprovalState.PENDING) == []


def test_what_cannot_be_shown_or_answered_is_denied(ctx: AppContext) -> None:
    task = ctx.tasks.submit("t")
    stop = threading.Event()
    huge = {"tool_name": "Write", "input": {"content": "x" * 40_000}}
    said = _tools(ctx, task.id).call("ask", huge, stop, lambda _: None)["content"][0]["text"]
    assert json.loads(said)["behavior"] == "deny" and "too long" in said
    late = _tools(ctx, task.id, wait=0.05)
    call = {"tool_name": "WebFetch", "input": {"url": "https://example.com"}}
    said = late.call("ask", call, stop, lambda _: None)["content"][0]["text"]
    assert json.loads(said)["behavior"] == "deny" and "Nobody answered" in said


def test_only_offered_requests_can_be_allowed_for_the_task(ctx: AppContext) -> None:
    from devflow.domain.enums import ActionCategory

    approval = ctx.approvals.request(
        ActionCategory.WORKFLOW_GATE, target="gate", description="go on?"
    )
    with pytest.raises(ValidationError):
        ctx.approvals.decide(approval.id, approve=True, for_task=True)
    assert ctx.approvals.get(approval.id).state == ApprovalState.PENDING


def test_the_cli_command_with_and_without_someone_to_ask(
    fake_claude: FakeClaude, tmp_path: Path
) -> None:
    adapter = ClaudeCliAdapter(ClaudeCliSettings(), base_env=fake_claude.env("x.jsonl"))
    assert adapter.capabilities().inline_approvals
    server = {"command": "x", "args": []}
    run = adapter.validate(RunRequest(prompt="p", approval_server=server))
    cmd = adapter.build_command(run, "claude", tmp_path / "mcp.json")
    at = cmd.index("--permission-prompts")
    assert cmd[at : at + 4] == [
        "--permission-prompts",
        "host",
        "--permission-prompt-tool",
        PROMPT_TOOL,
    ]
    assert "AskUserQuestion" in cmd[cmd.index("--disallowedTools") :]
    alone = adapter.build_command(adapter.validate(RunRequest(prompt="p")), "claude")
    at = alone.index("--permission-prompts")
    assert alone[at + 1] == "none" and "--permission-prompt-tool" not in alone
    deferred = ClaudeCliAdapter(ClaudeCliSettings(approvals="deferred"), base_env={})
    assert not deferred.capabilities().inline_approvals


class _Asking:
    """Stands in for the adapter: while it "runs", its approval server asks the user."""

    name = "claude-cli"

    def __init__(self, ctx: AppContext, task_id: str) -> None:
        self.ctx, self.task_id = ctx, task_id
        self.answers: list[dict[str, Any]] = []
        self.paused = 0.0

    def execute(self, run: Any, on_event: Any, cancel: CancelToken) -> RunResult:
        args = {"tool_name": "Bash", "input": {"command": "make"}, "tool_use_id": "toolu_1"}
        out = _tools(self.ctx, self.task_id).call("ask", args, threading.Event(), lambda _: None)
        self.answers.append(json.loads(out["content"][0]["text"]))
        self.paused = cancel.paused_seconds
        denials = [PermissionDenial(tool_name="Bash", tool_use_id=t) for t in ("toolu_1", "other")]
        return RunResult(status="succeeded", runtime=self.name, permission_denials=denials)


def test_the_runner_watches_questions_and_drops_refused_ones(
    ctx: AppContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("devflow.orchestrator.runner.WATCH_SECONDS", 0.05)
    task = ctx.tasks.submit("build")
    asked: list[str] = []

    def answer(approval: Any) -> None:
        asked.append(approval.target)
        time.sleep(0.2)
        threading.Timer(0.2, ctx.approvals.decide, [approval.id], {"approve": False}).start()

    ctx.runner.on_question = answer
    adapter = _Asking(ctx, task.id)
    run = ClaudeCliAdapter(ClaudeCliSettings(), base_env={}).validate(RunRequest(prompt="p"))
    session = ctx.runner._open_session(task.id, adapter, run)  # type: ignore[arg-type]
    result = ctx.runner._run_adapter(adapter, run, task.id, session, None, None)  # type: ignore[arg-type]
    assert asked == ["Bash"] and adapter.answers[0]["behavior"] == "deny"
    assert adapter.paused > 0.1  # waiting for the user is not run time
    assert [d.tool_use_id for d in result.permission_denials] == ["other"]
    assert result.warnings == ["you refused: Bash"]


def test_a_run_gets_the_approval_server_only_where_someone_can_answer(
    ctx: AppContext, fake_claude: FakeClaude
) -> None:
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)),
        base_env=fake_claude.env("structured_success.jsonl"),
    )
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([adapter]))
    quiet = runner.run_task(ctx.tasks.submit("a").id, runtime="claude-cli")
    assert quiet.task.state == TaskState.COMPLETED
    assert fake_claude.calls()[-1]["mcp_config"] is None
    runner.inline_approvals = True
    task = ctx.tasks.submit("b")
    asking = runner.run_task(task.id, runtime="claude-cli")
    config = fake_claude.calls()[-1]["mcp_config"]
    assert isinstance(config, dict)
    server = config["content"]["mcpServers"]["devflow_approvals"]
    assert server["command"] == sys.executable and server["args"][-1] == "approvals"
    assert server["env"] == {
        "DEVFLOW_HOME": str(ctx.settings.home),
        "DEVFLOW_TASK_ID": task.id,
        "DEVFLOW_SESSION_ID": asking.session.id,
    }


def test_answers_on_a_terminal(
    ctx: AppContext, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    task = ctx.tasks.submit("t")
    typed = iter(["what?", "a"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(typed))
    asker = InlineApprovals(ctx.approvals, task_id=task.id, poll_seconds=0.02)
    tools = ApprovalTools(asker)
    out: list[Any] = []
    args = {"tool_name": "Bash", "input": {"command": "make"}}
    thread = threading.Thread(
        target=lambda: out.append(tools.call("ask", args, threading.Event(), lambda _: None))
    )
    thread.start()
    TerminalAnswers(ctx.approvals).ask(_pending(ctx))
    thread.join(5)
    assert json.loads(out[0]["content"][0]["text"]) == {"behavior": "allow"}
    [approval] = ctx.approvals.list_approvals(task_id=task.id)
    assert approval.resolution_hint["allow_rule"] == "Bash(make)"
    assert "command: make" in capsys.readouterr().out
