"""Resuming runs that DevFlow itself stopped in the middle of (spec ORC-004, CONV-007).

A crashed runner is reproduced faithfully: the adapter raises a BaseException (as a
killed process would never return), so the task stays active with a running session
and no lease. Recovery then marks it interrupted, and resume continues it with the
real CLI adapter driving the fake `claude` executable.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.domain.enums import SessionState, TaskState
from devflow.errors import InvalidTransitionError
from devflow.orchestrator.runner import (
    INTERRUPTED_RESTART_NOTE,
    INTERRUPTED_RESUME_PROMPT,
    ExecutionRunner,
)
from devflow.runtimes.base import (
    CancelToken,
    EventKind,
    EventSink,
    RunResult,
    RuntimeEvent,
    ValidatedRun,
)
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import sessions as sessions_repo
from devflow.web.app import CLIENT_HEADER, create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude

SESSION_ID = "11111111-2222-4333-8444-555555555555"


class _Crash(BaseException):
    """Stands in for the DevFlow process dying mid-run."""


class CrashingAdapter(ClaudeCliAdapter):
    def __init__(self, *args: object, started: bool, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.started = started

    def execute(
        self, run: ValidatedRun, on_event: EventSink, cancel: CancelToken | None = None
    ) -> RunResult:
        if self.started:
            on_event(
                RuntimeEvent(
                    kind=EventKind.STARTED,
                    data={"external_session_id": SESSION_ID, "model": "claude-haiku-5-5"},
                )
            )
        raise _Crash


def _settings(fake: FakeClaude) -> ClaudeCliSettings:
    return ClaudeCliSettings(executable=str(fake.path))


def _crash(
    home: Path, fake: FakeClaude, *, started: bool, conversation: bool = False
) -> tuple[AppContext, str]:
    ctx, _, _ = initialize(home)
    env = fake.env("structured_success.jsonl")
    crashing = CrashingAdapter(_settings(fake), base_env=env, started=started)
    crash_runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([crashing]))
    if conversation:
        ctx.chat.runner = crash_runner
        conv = ctx.chat.create_conversation()
        prepared = ctx.chat.prepare(conv.id, "write the report", runtime="claude-cli")
        task_id = prepared.task.id
        with pytest.raises(_Crash):
            ctx.chat.execute(prepared)
    else:
        task_id = ctx.tasks.submit("write the report").id
        with pytest.raises(_Crash):
            crash_runner.run_task(task_id, runtime="claude-cli", model="haiku")
    # The real adapter for the next "process".
    ctx.runtimes = RuntimeRegistry([ClaudeCliAdapter(_settings(fake), base_env=env)])
    ctx.runner = ExecutionRunner(
        ctx.db, ctx.tasks, ctx.approvals, ctx.runtimes, learner=ctx.experience.learner
    )
    ctx.chat.runner = ctx.runner
    return ctx, task_id


def test_interrupted_run_continues_the_claude_session(home: Path, fake_claude: FakeClaude) -> None:
    ctx, task_id = _crash(home, fake_claude, started=True)
    assert ctx.tasks.get(task_id).state == TaskState.EXECUTING
    assert not ctx.tasks.is_interrupted(task_id)

    summary = ctx.runner.resume_task(task_id)  # runs recovery itself
    assert summary.task.state == TaskState.COMPLETED
    call = fake_claude.calls()[-1]
    argv = call["argv"]
    assert isinstance(argv, list)
    assert argv[argv.index("--resume") + 1] == SESSION_ID
    assert call["stdin"] == INTERRUPTED_RESUME_PROMPT
    events = ctx.tasks.events(task_id)
    resume = next(e for e in events if e.kind == "task.resume")
    assert resume.payload["mode"] == "continue_session"
    assert [e.kind for e in events].count("task.interrupted") == 1
    with ctx.db.read() as conn:
        first, second = sessions_repo.list_for_task(conn, task_id)
    assert first.state == SessionState.FAILED and "interrupted_at" in first.metadata
    assert second.state == SessionState.COMPLETED
    assert second.metadata["resumed_from"] == SESSION_ID


def test_interrupted_before_the_session_started_restarts(
    home: Path, fake_claude: FakeClaude
) -> None:
    ctx, task_id = _crash(home, fake_claude, started=False)
    summary = ctx.runner.resume_task(task_id)
    assert summary.task.state == TaskState.COMPLETED
    call = fake_claude.calls()[-1]
    assert "--resume" not in call["argv"]  # type: ignore[operator]
    stdin = str(call["stdin"])
    assert stdin.startswith(INTERRUPTED_RESTART_NOTE) and stdin.endswith("write the report")
    resume = next(e for e in ctx.tasks.events(task_id) if e.kind == "task.resume")
    assert resume.payload["mode"] == "restart"


def test_chat_restart_rebuilds_context_without_repeating_the_request(
    home: Path, fake_claude: FakeClaude
) -> None:
    ctx, task_id = _crash(home, fake_claude, started=False, conversation=True)
    turn = ctx.chat.resume(task_id)
    assert turn.task.state == TaskState.COMPLETED
    stdin = str(fake_claude.calls()[-1]["stdin"])
    assert stdin.startswith(INTERRUPTED_RESTART_NOTE)
    assert stdin.count("write the report") == 1
    assert turn.assistant_message.task_id == task_id


def test_only_interrupted_or_approval_tasks_resume(home: Path, fake_claude: FakeClaude) -> None:
    ctx, task_id = _crash(home, fake_claude, started=True)
    owner = ctx.tasks.acquire_lease(task_id)  # another process is running it
    with pytest.raises(InvalidTransitionError, match="interrupted tasks resume"):
        ctx.runner.resume_task(task_id)
    ctx.tasks.release_lease(task_id, owner)
    ctx.runner.resume_task(task_id)
    with pytest.raises(InvalidTransitionError):
        ctx.runner.resume_task(task_id)  # completed now
    fresh = ctx.tasks.submit("never started")
    with pytest.raises(InvalidTransitionError):
        ctx.runner.resume_task(fresh.id)


def test_web_shows_and_resumes_an_interrupted_task(home: Path, fake_claude: FakeClaude) -> None:
    ctx, task_id = _crash(home, fake_claude, started=True, conversation=True)
    runs = RunManager()
    headers = {CLIENT_HEADER: "test"}
    with TestClient(create_app(ctx, allowed_hosts={"testserver"}, runs=runs)) as client:
        conversation_id = ctx.tasks.get(task_id).conversation_id
        data = client.get(f"/api/conversations/{conversation_id}").json()
        assert data["active_task"]["id"] == task_id
        assert data["active_task_interrupted"] is True  # startup recovery marked it
        assert client.post(f"/api/tasks/{task_id}/resume", headers=headers).status_code == 202
        runs.wait(task_id, timeout=90)
        data = client.get(f"/api/conversations/{conversation_id}").json()
        assert data["active_task"] is None
        assert data["messages"][-1]["metadata"]["task_state"] == "completed"
        assert client.post(f"/api/tasks/{task_id}/resume", headers=headers).status_code == 409


def test_resume_refused_while_the_old_process_is_alive(home: Path, fake_claude: FakeClaude) -> None:
    import subprocess

    from devflow.errors import ValidationError

    ctx, task_id = _crash(home, fake_claude, started=True)
    ctx.tasks.recover_interrupted()
    orphan = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "claude"])
    # Windows tells the program's path only, not its arguments.
    known_as = Path(sys.executable).name if sys.platform == "win32" else "claude"
    try:
        with ctx.db.transaction() as conn:
            (session,) = sessions_repo.list_for_task(conn, task_id)
            sessions_repo.update_runtime_info(
                conn, session.id, metadata={"pid": orphan.pid, "command": known_as}
            )
        with pytest.raises(ValidationError, match=f"pid {orphan.pid}"):
            ctx.runner.resume_task(task_id)
        assert ctx.tasks.get(task_id).state == TaskState.EXECUTING
        assert ctx.runner.resume_task(task_id, force=True).task.state == TaskState.COMPLETED
    finally:
        orphan.kill()
        orphan.wait()


def test_runs_record_the_child_pid(home: Path, fake_claude: FakeClaude) -> None:
    ctx, _, _ = initialize(home)
    adapter = ClaudeCliAdapter(
        _settings(fake_claude), base_env=fake_claude.env("structured_success.jsonl")
    )
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([adapter]))
    summary = runner.run_task(ctx.tasks.submit("x").id, runtime="claude-cli")
    assert isinstance(summary.session.metadata["pid"], int)
    assert summary.session.metadata["command"] == fake_claude.path.name
