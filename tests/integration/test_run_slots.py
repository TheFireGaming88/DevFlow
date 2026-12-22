"""Bounded parallel runs, never two in one work tree (ORC-007)."""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.domain.enums import TaskState
from devflow.errors import BusyError
from devflow.orchestrator.runner import workspace_key
from devflow.runtimes.base import CancelToken
from devflow.storage.repositories import tasks as tasks_repo
from tests.conftest import FakeClaude
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import RUN, Env, flow


@pytest.fixture
def ctx(home: Path) -> AppContext:
    return initialize(home)[0]


def _running(ctx: AppContext, workspace: str | None) -> tuple[str, str]:
    """A task that holds a run slot, as a run in another process would."""
    task = ctx.tasks.submit("other work")
    owner = ctx.tasks.acquire_lease(task.id)
    ctx.tasks.claim_slot(task.id, owner, workspace, max_parallel=0, wait_seconds=0)
    return task.id, owner


def _claim(ctx: AppContext, workspace: str | None, **kw: object) -> str:
    task = ctx.tasks.submit("new work")
    owner = ctx.tasks.acquire_lease(task.id)
    opts: dict[str, object] = {"max_parallel": 2, "wait_seconds": 0, "poll_seconds": 0.02}
    ctx.tasks.claim_slot(task.id, owner, workspace, **{**opts, **kw})  # type: ignore[arg-type]
    return task.id


def _waiting(ctx: AppContext) -> list[dict[str, object]]:
    return [
        e.payload
        for t in ctx.tasks.list_tasks()
        for e in ctx.tasks.events(t.id)
        if e.kind == "task.waiting"
    ]


def once_it_waits(ctx: AppContext, action: Callable[[], object]) -> threading.Thread:
    """Do ``action`` when a task has begun to wait, however slow this machine is."""

    def work() -> None:
        end = time.monotonic() + 60
        while not _waiting(ctx) and time.monotonic() < end:
            time.sleep(0.02)
        action()

    thread = threading.Thread(target=work)
    thread.start()
    return thread


def test_one_task_per_work_tree(ctx: AppContext) -> None:
    holder, owner = _running(ctx, "/w/game")
    with pytest.raises(BusyError, match=f"task {holder} is running in /w/game"):
        _claim(ctx, "/w/game")
    assert _waiting(ctx)[-1] == {"reason": "work_tree", "workspace": "/w/game", "holder": holder}

    _claim(ctx, "/w/other")  # another work tree runs at the same time
    ctx.tasks.release_lease(holder, owner)  # the slot goes with the lease
    _claim(ctx, "/w/game", max_parallel=0)


def test_at_most_max_parallel_tasks(ctx: AppContext) -> None:
    _running(ctx, "/w/a")
    _running(ctx, None)  # a run without a folder still takes a slot
    with pytest.raises(BusyError, match=r"2 tasks are running \(max_parallel = 2\)"):
        _claim(ctx, "/w/c")
    assert _waiting(ctx)[-1] == {"reason": "max_parallel", "running": 2, "limit": 2}
    _claim(ctx, "/w/c", max_parallel=3)
    _claim(ctx, "/w/d", max_parallel=0)  # 0: no limit


def test_a_crashed_run_does_not_hold_its_slot(ctx: AppContext) -> None:
    holder, _ = _running(ctx, "/w/game")
    with ctx.db.transaction() as conn:  # the process died: its lease is no longer renewed
        conn.execute(
            "UPDATE tasks SET lease_expires_at = '2000-01-01T00:00:00.000+00:00' WHERE id = ?",
            (holder,),
        )
    _claim(ctx, "/w/game")


def test_a_waiting_task_starts_when_the_work_tree_is_free(ctx: AppContext) -> None:
    holder, owner = _running(ctx, "/w/game")
    release = once_it_waits(ctx, lambda: ctx.tasks.release_lease(holder, owner))
    task_id = _claim(ctx, "/w/game", wait_seconds=60)
    release.join()
    kinds = [e.kind for e in ctx.tasks.events(task_id) if e.kind.startswith("task.")]
    assert kinds[-2:] == ["task.waiting", "task.slot_taken"]
    with ctx.db.read() as conn:
        assert tasks_repo.get(conn, task_id).slot_workspace == "/w/game"


def test_cancel_while_waiting(ctx: AppContext) -> None:
    _running(ctx, "/w/game")
    token = CancelToken()
    once_it_waits(ctx, token.cancel)
    with pytest.raises(BusyError, match="cancelled while waiting to start"):
        _claim(ctx, "/w/game", wait_seconds=60, cancel=token)


def test_workspace_key_is_the_git_work_tree(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    assert workspace_key(repo / "src") == str(repo.resolve())
    plain = tmp_path / "plain"
    plain.mkdir()
    assert workspace_key(plain) == str(plain.resolve())
    assert workspace_key(None) is None


def test_a_run_waits_for_the_task_in_its_work_tree(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)
    env.runner.wait_seconds = 0
    env.register(flow(RUN))
    holder, owner = _running(env.ctx, workspace_key(env.workdir))

    seen: list[object] = []
    with pytest.raises(BusyError, match=f"task {holder} is running in"):
        env.start(on_event=seen.append)
    assert [getattr(e, "data", {}).get("code") for e in seen] == ["waiting"]
    (failed,) = [t for t in env.ctx.tasks.list_tasks() if t.id != holder]
    assert failed.state == TaskState.FAILED and "waited 0s to start" in str(failed.error)
    assert env.fake.calls() == []  # nothing ran

    env.ctx.tasks.release_lease(holder, owner)
    summary = env.start()
    assert summary.task.state == TaskState.COMPLETED
    with env.ctx.db.read() as conn:  # the slot went with the lease
        assert tasks_repo.get(conn, summary.task.id).slot_at is None


def test_a_run_cancelled_while_it_waits(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, tmp_path)
    env.runner.poll_seconds = 0.02
    env.register(flow(RUN))
    _running(env.ctx, workspace_key(env.workdir))
    token = CancelToken()
    once_it_waits(env.ctx, lambda: token.cancel("stop"))
    with pytest.raises(BusyError, match="cancelled while waiting"):
        env.start(cancel=token)
    states = {t.state for t in env.ctx.tasks.list_tasks()}
    assert TaskState.CANCELLED in states and env.fake.calls() == []


def test_two_processes_take_turns_in_one_work_tree(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    import os
    import sys

    from tests.integration.test_chat_service import GOOD
    from tests.integration.test_workflow_runner import structured

    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    ctx = initialize(home)[0]
    gate = tmp_path / "gate"  # the fake holds every run until this file exists
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    env = {
        **os.environ,
        "DEVFLOW_HOME": str(home),
        "DEVFLOW_CLAUDE_EXECUTABLE": str(fake_claude.path),
        **fake_claude.env(good, FAKE_CLAUDE_GATE=str(gate)),
    }

    def devflow_run(text: str, cwd: Path) -> subprocess.Popen[str]:
        argv = [sys.executable, "-m", "devflow", "run", text, "--cwd", str(cwd)]
        return subprocess.Popen(
            argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )

    def until(check: object, what: str) -> None:
        deadline = time.monotonic() + 30
        while not check():  # type: ignore[operator]
            assert time.monotonic() < deadline, what
            time.sleep(0.05)

    first = devflow_run("first", repo)
    until(lambda: len(fake_claude.calls()) == 1, "the first run did not start")
    second = devflow_run("second", repo / "sub")  # the same work tree
    until(lambda: _waiting(ctx), "the second run did not wait")
    time.sleep(0.3)
    assert len(fake_claude.calls()) == 1  # still waiting while the first one runs
    gate.touch()
    _out1, err1 = first.communicate(timeout=60)
    out2, err2 = second.communicate(timeout=60)

    assert first.returncode == 0 and second.returncode == 0, err1 + err2
    holder = next(t.id for t in ctx.tasks.list_tasks() if t.request_text == "first")
    assert f"waiting to start: task {holder} is running in {repo.resolve()}" in out2
    assert len(fake_claude.calls()) == 2
    assert {t.state for t in ctx.tasks.list_tasks()} == {TaskState.COMPLETED}


def test_status_shows_running_and_waiting_tasks(
    ctx: AppContext,
    capsys: pytest.CaptureFixture[str],
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    import json

    from tests.integration.test_cli_runtimes import run

    holder, _ = _running(ctx, "/w/game")
    task = ctx.tasks.submit("second")
    owner = ctx.tasks.acquire_lease(task.id)  # waits, as a run in another process would
    with pytest.raises(BusyError):
        ctx.tasks.claim_slot(task.id, owner, "/w/game", max_parallel=2, wait_seconds=0)
    other = ctx.tasks.submit("interpreting")
    ctx.tasks.acquire_lease(other.id)  # a lease without a slot and no wait: not listed

    slots = ctx.tasks.run_slots(2)
    assert [r["task_id"] for r in slots["running"]] == [holder]
    assert slots["running"][0]["workspace"] == "/w/game"
    assert slots["waiting"] == [
        {
            "task_id": task.id,
            "title": task.title,
            "reason": "work_tree",
            "workspace": "/w/game",
            "holder": holder,
        }
    ]

    code, out, _ = run(capsys, "status")
    assert code == 0
    assert "running            1 (max_parallel 2), 1 waiting" in out
    assert f"  {holder} runs in /w/game since " in out
    assert f"  {task.id} waits for {holder} in /w/game" in out
    code, out, _ = run(capsys, "status", "--json")
    assert json.loads(out)["execution"]["running"][0]["task_id"] == holder

    client, _, _ = client_factory("")
    execution = client.get("/api/status").json()["execution"]
    assert execution["max_parallel"] == 2 and execution["waiting"][0]["task_id"] == task.id
