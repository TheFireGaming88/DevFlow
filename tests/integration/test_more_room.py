"""A run whose context fills up again right after each summary goes on by itself with more
room, for this task only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings, load_settings
from devflow.domain.enums import TaskState
from devflow.orchestrator.runner import MORE_ROOM, MORE_ROOM_EVENT, MORE_ROOM_TRIES, RunSummary
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from tests.conftest import FakeClaude

# As Claude Code 2.1.358 ends such a run (recorded, shortened).
SAID = (
    "Autocompact is thrashing: the context refilled to the limit within 3 turns of the "
    "previous compact, 3 times in a row. A file being read or a tool output is likely too large "
    "for the context window. Try reading in smaller chunks, or use /clear to start fresh."
)


def _run(path: Path, *, full: bool = False, said: str = "all built") -> str:
    start = {"type": "system", "subtype": "init", "session_id": "s1", "permissionMode": "auto"}
    start |= {"model": "claude-haiku-5-5", "apiKeySource": "none"}
    end: dict[str, Any] = {"type": "result", "subtype": "success", "is_error": full}
    end |= {"session_id": "s1", "permission_denials": [], "modelUsage": {}}
    end |= {"result": SAID if full else said}
    end |= {"terminal_reason": "rapid_refill_breaker" if full else "completed"}
    path.write_text("".join(json.dumps(line) + "\n" for line in (start, end)), encoding="utf-8")
    return str(path)


@pytest.fixture
def ctx(home: Path) -> AppContext:
    context, _, _ = initialize(home)
    context.settings.intake.enabled = context.assistant.intake.enabled = False
    return context


def _plays(ctx: AppContext, fake: FakeClaude, *runs: str) -> None:
    env = fake.env(runs[0], FAKE_CLAUDE_SEQUENCE=",".join(runs))
    adapter = ClaudeCliAdapter(ClaudeCliSettings(executable=str(fake.path)), base_env=env)
    ctx.runtimes = RuntimeRegistry([adapter])
    ctx.runner.registry = ctx.assistant.registry = ctx.runtimes


def _work(ctx: AppContext, text: str) -> RunSummary:
    task = ctx.tasks.submit(text, runtime="claude-cli")
    return ctx.runner.run_task(task.id, runtime="claude-cli")


def _rooms(fake: FakeClaude) -> list[str]:
    commands = [[str(a) for a in call["argv"]] for call in fake.calls()]  # type: ignore[attr-defined]
    return [argv[argv.index("--autocompact") + 1] for argv in commands]


def test_the_work_goes_on_with_more_room_and_the_next_task_starts_as_usual(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    full = _run(tmp_path / "full.jsonl", full=True)
    done = _run(tmp_path / "done.jsonl")
    _plays(ctx, fake_claude, full, full, done, done)
    first = _work(ctx, "build the map")
    assert first.task.state == TaskState.COMPLETED, first.result
    assert _rooms(fake_claude) == ["100000", "200000", "300000"]
    argv = [str(a) for a in fake_claude.calls()[1]["argv"]]  # type: ignore[attr-defined]
    assert argv[argv.index("--resume") + 1] == "s1"  # the same work, not from the start
    told = [e.payload for e in ctx.tasks.events(first.task.id) if e.kind == MORE_ROOM_EVENT]
    assert told == [{"more": MORE_ROOM}, {"more": 2 * MORE_ROOM}]

    _work(ctx, "change a colour")
    assert _rooms(fake_claude)[-1] == "100000"


def test_it_ends_with_advice_when_more_room_does_not_help(
    ctx: AppContext, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    full = _run(tmp_path / "full.jsonl", full=True)
    _plays(ctx, fake_claude, *[full] * (MORE_ROOM_TRIES + 3))
    summary = _work(ctx, "build the map")
    assert summary.task.state == TaskState.FAILED
    assert len(fake_claude.calls()) == MORE_ROOM_TRIES + 1
    assert "smaller parts" in str(summary.result.error)


def test_a_size_the_user_chose_is_the_one_that_grows(tmp_path: Path) -> None:
    (tmp_path / "config.toml").write_text("[claude_cli]\ncompact_at_tokens = 250000\n")
    assert load_settings(tmp_path, env={}).claude_cli.compact_at_tokens == 250_000
