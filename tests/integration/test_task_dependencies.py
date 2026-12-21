"""A task starts only after the tasks it depends on have completed (ORC-007)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.domain.enums import TaskState
from devflow.errors import BusyError, NotFoundError, ValidationError
from devflow.runtimes.base import CancelToken
from tests.conftest import FakeClaude
from tests.integration.test_cli_runtimes import run
from tests.integration.test_web import H, client_factory  # noqa: F401
from tests.integration.test_workflow_runner import RUN, Env, flow


@pytest.fixture
def ctx(home: Path) -> AppContext:
    return initialize(home)[0]


def _set_state(ctx: AppContext, task_id: str, state: TaskState) -> None:
    """End a task as a run in another process would have."""
    with ctx.db.transaction() as conn:
        conn.execute("UPDATE tasks SET state = ? WHERE id = ?", (state.value, task_id))


def _claim(ctx: AppContext, task_id: str, **kw: object) -> None:
    owner = ctx.tasks.acquire_lease(task_id)
    opts: dict[str, object] = {"max_parallel": 2, "wait_seconds": 0, "poll_seconds": 0.02}
    ctx.tasks.claim_slot(task_id, owner, "/w/game", **{**opts, **kw})  # type: ignore[arg-type]


def test_a_task_waits_for_the_task_it_runs_after(ctx: AppContext) -> None:
    first = ctx.tasks.submit("first")
    second = ctx.tasks.submit("second", after=[first.id, first.id])
    assert ctx.tasks.dependencies(second.id) == [(first.id, "received")]
    received = [e for e in ctx.tasks.events(second.id) if e.kind == "task.received"]
    assert received[0].payload["after"] == [first.id]

    threading.Timer(0.2, _set_state, args=(ctx, first.id, TaskState.COMPLETED)).start()
    started = time.monotonic()
    _claim(ctx, second.id)  # wait_seconds=0 bounds slot waits, not dependency waits
    assert time.monotonic() - started > 0.15
    waits = [e.payload for e in ctx.tasks.events(second.id) if e.kind == "task.waiting"]
    assert waits == [{"reason": "after", "task": first.id, "state": "received"}]
    assert ctx.tasks.events(second.id)[-1].kind == "task.slot_taken"


def test_a_task_after_a_failed_or_cancelled_one_does_not_start(ctx: AppContext) -> None:
    first = ctx.tasks.submit("first")
    second = ctx.tasks.submit("second", after=[first.id])
    _set_state(ctx, first.id, TaskState.FAILED)
    with pytest.raises(BusyError, match=f"task {first.id}, which this task runs after, ended"):
        _claim(ctx, second.id)
    with pytest.raises(ValidationError, match="a task after it would never start"):
        ctx.tasks.submit("third", after=[first.id])
    with pytest.raises(NotFoundError):
        ctx.tasks.submit("fourth", after=["task_nope"])

    other = ctx.tasks.submit("other")
    waiting = ctx.tasks.submit("waits", after=[other.id])
    token = CancelToken()
    token.cancel("stop")
    with pytest.raises(BusyError, match=r"cancelled while waiting to start: task .* is received"):
        _claim(ctx, waiting.id, cancel=token)


def test_runs_after_another_and_status(
    home: Path, fake_claude: FakeClaude, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = Env(home, fake_claude, tmp_path)
    env.register(flow(RUN))
    first = env.start()
    assert first.task.state == TaskState.COMPLETED
    second = env.start(after=[first.task.id])
    assert second.task.state == TaskState.COMPLETED
    code, out, _ = run(capsys, "task", "show", second.task.id)
    assert code == 0 and f"{first.task.id} (completed)" in out

    calls = len(env.fake.calls())
    blocked = env.ctx.tasks.submit("blocked")
    _set_state(env.ctx, blocked.id, TaskState.FAILED)
    with pytest.raises(ValidationError):
        env.start(after=[blocked.id])
    assert len(env.fake.calls()) == calls  # nothing ran

    # A task waiting for another one shows in `devflow status`.
    pending = env.ctx.tasks.submit("pending")
    later = env.ctx.tasks.submit("later", after=[pending.id])
    token = CancelToken()
    token.cancel("stop")
    with pytest.raises(BusyError):
        _claim(env.ctx, later.id, cancel=token)  # holds the lease, as a waiting run does
    code, out, _ = run(capsys, "status")
    assert f"  {later.id} runs after {pending.id} (received)" in out

    code, _, err = run(capsys, "run", "x", "--after", "task_nope")
    assert code != 0 and "task_nope" in err


def test_a_chat_message_after_another_task(
    home: Path,
    fake_claude: FakeClaude,
    tmp_path: Path,
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    from devflow.chat.service import PreparedTurn
    from tests.integration.test_chat_service import Env as ChatEnv
    from tests.integration.test_workflow_runner import structured

    env = ChatEnv(home, fake_claude, structured(tmp_path, "structured_success.jsonl", "g.jsonl"))
    first = env.ctx.tasks.submit("first")
    conv = env.chat.create_conversation()
    prepared = env.chat.submit(conv.id, "second", runtime="claude-cli", after=[first.id])
    assert isinstance(prepared, PreparedTurn)
    assert env.ctx.tasks.dependencies(prepared.task.id) == [(first.id, "received")]
    _set_state(env.ctx, first.id, TaskState.FAILED)
    env.chat.execute(prepared)  # the turn ends with the task failed, not an exception
    task = env.ctx.tasks.get(prepared.task.id)
    assert task.state == TaskState.FAILED
    assert "which this task runs after, ended failed" in str(task.error)
    assert fake_claude.calls() == []

    client, _, _ = client_factory("")
    other = client.post("/api/conversations", json={}, headers=H).json()["id"]
    body = {"text": "third", "after": ["task_nope"]}
    response = client.post(f"/api/conversations/{other}/messages", json=body, headers=H)
    assert response.status_code == 404 and "task_nope" in response.text


def test_cancelling_a_task_names_the_tasks_that_wait_for_it(
    home: Path, ctx: AppContext, capsys: pytest.CaptureFixture[str]
) -> None:
    first = ctx.tasks.submit("first")
    second = ctx.tasks.submit("second", after=[first.id])
    done = ctx.tasks.submit("done", after=[first.id])
    _set_state(ctx, done.id, TaskState.COMPLETED)
    assert ctx.tasks.dependents(first.id) == [(second.id, "received"), (done.id, "completed")]

    code, out, _ = run(capsys, "--home", str(home), "task", "show", first.id)
    assert code == 0
    assert f"{second.id} (received), {done.id} (completed)" in out

    code, out, _ = run(capsys, "--home", str(home), "task", "cancel", first.id)
    assert code == 0
    assert f"note: 1 task(s) run after it and will now fail without running: {second.id}" in out
    with pytest.raises(BusyError, match=f"task {first.id}, which this task runs after, ended"):
        _claim(ctx, second.id)


def test_the_cancel_api_lists_the_tasks_that_wait_for_it(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    client, _, ctx = client_factory("")
    first = ctx.tasks.submit("first")
    second = ctx.tasks.submit("second", after=[first.id])
    response = client.post(f"/api/tasks/{first.id}/cancel", headers=H).json()
    assert response == {
        "task_id": first.id,
        "cancel": "done",
        "state": "cancelled",
        "waiting": [second.id],
    }
