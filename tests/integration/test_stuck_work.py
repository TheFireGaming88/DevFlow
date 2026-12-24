"""Work that hangs: a stop always works, nothing waits without a limit, and the page says
what it waits for (the fault of 1.1.0 that left a task "in progress" for ever)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.core import processes
from devflow.domain.enums import SessionState, TaskState
from devflow.errors import GitError
from devflow.orchestrator import changes
from devflow.runtimes.base import CancelToken, EventKind, RunRequest, RuntimeEvent
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import tasks as tasks_repo
from devflow.vcs.folder import FolderSnapshots
from devflow.web import runs as runs_module
from devflow.web.app import CLIENT_HEADER, create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude


def _until(check: Callable[[], object], what: str, seconds: float = 90.0) -> None:
    deadline = time.time() + seconds
    while not check():
        assert time.time() < deadline, f"not in time: {what}"
        time.sleep(0.05)


def _lines(said: str = "done") -> list[dict[str, object]]:
    start: dict[str, object] = {"type": "system", "subtype": "init", "session_id": "s1"}
    start |= {"model": "claude-haiku-5-5", "apiKeySource": "none", "permissionMode": "auto"}
    end: dict[str, object] = {"type": "result", "subtype": "success", "is_error": False}
    end |= {"result": said, "session_id": "s1", "permission_denials": [], "modelUsage": {}}
    return [start, end]


@pytest.fixture
def replay(tmp_path: Path) -> str:
    path = tmp_path / "plain.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in _lines()), encoding="utf-8")
    return str(path)


@pytest.fixture
def ctx(home: Path, fake_claude: FakeClaude, replay: str) -> AppContext:
    context, _, _ = initialize(home)
    context.settings.intake.enabled = context.assistant.intake.enabled = False
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)), base_env=fake_claude.env(replay)
    )
    context.runtimes = RuntimeRegistry([adapter])
    context.runner.registry = context.assistant.registry = context.runtimes
    return context


@pytest.fixture
def web(ctx: AppContext, tmp_path: Path) -> Iterator[tuple[TestClient, RunManager, str]]:
    work = tmp_path / "game"
    work.mkdir()
    (work / "main.luau").write_text("print('hi')\n", encoding="utf-8")
    manager = RunManager()
    app = create_app(ctx, allowed_hosts={"testserver"}, runs=manager)
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as client:
        made = client.post("/api/projects", json={"name": "game", "root_path": str(work)})
        assert made.status_code in (200, 201), made.text
        conv = client.post("/api/conversations", json={"project": "game"}).json()["id"]
        yield client, manager, conv


def _send(client: TestClient, conv: str, text: str = "build it", **more: object) -> str:
    r = client.post(f"/api/conversations/{conv}/messages", json={"text": text, **more})
    assert r.status_code == 202, r.text
    return str(r.json()["task"]["id"])


def _kinds(ctx: AppContext, task_id: str) -> list[str]:
    return [e.kind for e in ctx.tasks.events(task_id)]


class Held:
    """A step that does not come back, whatever it is told, until the test ends."""

    def __init__(self) -> None:
        self.reached = threading.Event()
        self.release = threading.Event()

    def __call__(self, *_: object, **__: object) -> str:
        self.reached.set()
        self.release.wait(120)
        return "folder-" + "0" * 64


@pytest.fixture
def held() -> Iterator[Held]:
    step = Held()
    yield step
    step.release.set()


# --- the copy of the files ---------------------------------------------------------------


def test_the_work_goes_on_when_the_copy_never_ends(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    held: Held,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, conv = web
    monkeypatch.setattr(FolderSnapshots, "snapshot_tree", held)
    monkeypatch.setattr(changes, "COPY_SECONDS", 1.0)
    monkeypatch.setattr(changes, "SLOW_SECONDS", 0.2)
    task_id = _send(client, conv)
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.COMPLETED, "the work")
    events = ctx.tasks.events(task_id)
    kinds = [e.kind for e in events]
    assert kinds.index("workspace.copying") < kinds.index("workspace.snapshot")
    assert kinds.index("workspace.snapshot") < kinds.index("runtime.process")
    copy = next(e.payload for e in events if e.kind == "workspace.snapshot")
    assert copy == {"phase": "before", "skipped": "copying them took longer than 1 seconds"}
    assert len(fake_claude.calls()) == 1
    r = client.get(f"/api/tasks/{task_id}/changes")
    assert r.status_code == 404 and "took longer" in r.text


def test_a_stop_during_the_copy_works_at_once_and_claude_never_starts(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    held: Held,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, manager, conv = web
    monkeypatch.setattr(FolderSnapshots, "snapshot_tree", held)
    task_id = _send(client, conv)
    assert held.reached.wait(60)
    told = client.post(
        f"/api/conversations/{conv}/messages", json={"text": "go on with the work", "live": True}
    ).json()
    assert told["live"] is True
    begun = time.monotonic()
    assert client.post(f"/api/tasks/{task_id}/cancel").json()["cancel"] == "requested"
    _until(lambda: task_id not in manager.active(), "the stop", 10)
    assert time.monotonic() - begun < 10
    assert ctx.tasks.get(task_id).state == TaskState.CANCELLED
    assert "task.stopping" in _kinds(ctx, task_id)
    assert "runtime.process" not in _kinds(ctx, task_id)
    assert fake_claude.calls() == []
    # What was written meanwhile is not lost: it is the next request.
    assert client.get(f"/api/conversations/{conv}").json()["queued_task_ids"]


def test_a_stop_after_the_work_still_records_what_changed(
    ctx: AppContext, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("one", encoding="utf-8")
    task = ctx.tasks.submit("change a")
    changes.snapshot(ctx.tasks, task.id, work, "before")
    (work / "a.txt").write_text("two two", encoding="utf-8")
    real, reached = FolderSnapshots.snapshot_tree, threading.Event()

    def slow(self: FolderSnapshots) -> str:
        reached.set()
        time.sleep(1)
        return real(self)

    monkeypatch.setattr(FolderSnapshots, "snapshot_tree", slow)
    cancel = CancelToken()
    threading.Thread(target=lambda: (reached.wait(30), cancel.cancel("stop"))).start()
    changes.snapshot(ctx.tasks, task.id, work, "after", cancel)
    last = [e.payload for e in ctx.tasks.events(task.id) if e.kind == "workspace.snapshot"][-1]
    assert last["phase"] == "after" and not last.get("skipped")


def test_a_copy_that_was_stopped_goes_on_where_it_was(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    for n in range(6):
        (work / f"{n}.txt").write_text("x" * (n + 1), encoding="utf-8")
        old = time.time() - 60
        os.utime(work / f"{n}.txt", (old, old))
    asked = {"n": 0}

    def stopped() -> bool:
        asked["n"] += 1
        return asked["n"] > 4  # once for the folder, then after three files

    store = tmp_path / "home" / "undo"
    with pytest.raises(GitError, match="stopped"):
        FolderSnapshots(work, store, stopped=stopped).snapshot_tree()
    again = FolderSnapshots(work, store)
    assert sorted(again._latest()) == ["0.txt", "1.txt", "2.txt"]
    assert len(again.entries(again.snapshot_tree())) == 6


# --- a run that does not react -------------------------------------------------------------


def test_a_run_that_ignores_the_stop_is_left_behind(
    web: tuple[TestClient, RunManager, str],
    ctx: AppContext,
    fake_claude: FakeClaude,
    held: Held,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, manager, conv = web
    monkeypatch.setattr(runs_module, "STOP_SECONDS", 0.5)
    real = ctx.runner._run_adapter
    monkeypatch.setattr(ctx.runner, "_run_adapter", held)
    task_id = _send(client, conv)
    assert held.reached.wait(60)
    monkeypatch.setattr(ctx.runner, "_run_adapter", real)
    thread = next(t for t in threading.enumerate() if t.name == f"devflow-run-{task_id}")
    client.post(f"/api/tasks/{task_id}/cancel")
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.CANCELLED, "the end", 10)

    def last() -> dict[str, object]:
        return client.get(f"/api/conversations/{conv}").json()["messages"][-1]  # type: ignore[no-any-return]

    _until(lambda: "did not react" in str(last()["content"]), "the message", 10)
    assert last()["role"] == "system" and "It hung at: " in str(last()["content"])
    assert task_id not in manager.active()
    with ctx.db.read() as conn:
        assert tasks_repo.leased(conn) == []  # its folder is free
        states = [s.state for s in sessions_repo.list_for_task(conn, task_id)]
    assert states == [SessionState.CANCELLED]
    # The conversation goes on, in the same folder.
    after = _send(client, conv, "once more")
    _until(lambda: ctx.tasks.get(after).state == TaskState.COMPLETED, "the next request")
    before = len(ctx.tasks.events(task_id))
    held.release.set()  # it comes back much later: nothing of it counts
    thread.join(30)
    assert not thread.is_alive()
    assert ctx.tasks.get(task_id).state == TaskState.CANCELLED
    late = [(e.kind, e.payload) for e in ctx.tasks.events(task_id)[before:]]
    assert late == []
    assert len(fake_claude.calls()) == 1


def test_the_log_says_where_a_run_hung(monkeypatch: pytest.MonkeyPatch, held: Held) -> None:
    monkeypatch.setattr(runs_module, "STOP_SECONDS", 0.2)
    logged: list[str] = []
    monkeypatch.setattr(runs_module.log, "error", lambda text, *a: logged.append(text % a))
    manager = RunManager()
    stuck: list[str] = []
    manager.on_stuck = lambda task_id, where: stuck.append(task_id)
    manager.start("t1", lambda token: held())
    assert held.reached.wait(30)
    assert manager.cancel("t1")
    _until(lambda: stuck, "the report", 10)
    assert stuck == ["t1"]
    assert "self.release.wait(120)" in logged[0]
    assert manager.cancel("t1") is False


# --- the start of Claude Code ----------------------------------------------------------------


def _run(
    adapter: ClaudeCliAdapter, request: RunRequest, cancel: CancelToken | None = None
) -> tuple[object, list[RuntimeEvent]]:
    seen: list[RuntimeEvent] = []
    return adapter.execute(adapter.validate(request), seen.append, cancel), seen


def _adapter(fake: FakeClaude, env: dict[str, str]) -> ClaudeCliAdapter:
    return ClaudeCliAdapter(ClaudeCliSettings(executable=str(fake.path)), base_env=env)


def test_a_cancelled_task_does_not_start_claude(fake_claude: FakeClaude, replay: str) -> None:
    cancel = CancelToken()
    cancel.cancel("stop")
    result, seen = _run(
        _adapter(fake_claude, fake_claude.env(replay)), RunRequest(prompt="x"), cancel
    )
    assert result.status == "cancelled" and result.error == "stop"  # type: ignore[attr-defined]
    assert seen == [] and fake_claude.calls() == []


def test_a_claude_that_is_never_ready_is_reported_then_ended(
    fake_claude: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("devflow.runtimes.claude_cli.WAITING_SECONDS", 0.5)
    monkeypatch.setattr("devflow.runtimes.claude_cli.START_SECONDS", 3.0)
    monkeypatch.setattr("devflow.runtimes.claude_cli.INTERRUPT_GRACE_SECONDS", 0.5)
    adapter = _adapter(fake_claude, fake_claude.env(mode="mute"))
    begun = time.monotonic()
    result, seen = _run(adapter, RunRequest(prompt="x"))
    assert time.monotonic() - begun < 30
    assert [e.kind for e in seen] == [EventKind.PROCESS, EventKind.WAITING]
    assert result.status == "failed" and result.error_type == "never_started"  # type: ignore[attr-defined]
    assert "was not ready" in str(result.error)  # type: ignore[attr-defined]


def test_a_silent_claude_can_be_stopped(
    fake_claude: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("devflow.runtimes.claude_cli.INTERRUPT_GRACE_SECONDS", 0.5)
    adapter = _adapter(fake_claude, fake_claude.env(mode="mute"))
    cancel = CancelToken()
    threading.Timer(1.0, lambda: cancel.cancel("stop")).start()
    begun = time.monotonic()
    result, _ = _run(adapter, RunRequest(prompt="x"), cancel)
    assert result.status == "cancelled"  # type: ignore[attr-defined]
    assert time.monotonic() - begun < 15


@pytest.mark.parametrize("live", [True, False])
def test_a_long_request_is_heard_while_claude_talks(fake_claude: FakeClaude, live: bool) -> None:
    """Both sides write more than a pipe holds before either reads."""
    env = fake_claude.env(mode="talks_first")
    if not live:
        env["FAKE_CLAUDE_HELP"] = "--print --output-format --verbose --permission-mode"
    adapter = _adapter(fake_claude, env)
    result, _ = _run(adapter, RunRequest(prompt="x" * 400_000, timeout_seconds=60))
    assert result.status == "succeeded", result.error  # type: ignore[attr-defined]
    assert result.text == "heard 400000"  # type: ignore[attr-defined]


# --- child programs --------------------------------------------------------------------------

CHILD = """
import subprocess, sys, time
# What it starts keeps the output open, as a git filter or daemon does.
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
print("said", flush=True)
time.sleep(float(sys.argv[1]))
"""


def test_a_program_is_not_waited_for_through_what_it_started() -> None:
    begun = time.monotonic()
    done = processes.run([sys.executable, "-c", CHILD, "0"], timeout=50)
    assert (done.returncode, done.stdout.strip()) == (0, b"said")
    assert time.monotonic() - begun < 30


def test_a_program_ends_at_its_limit_with_all_it_started() -> None:
    begun = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        processes.run([sys.executable, "-c", CHILD, "60"], timeout=2)
    with pytest.raises(processes.StoppedError):
        processes.run(
            [sys.executable, "-c", CHILD, "60"],
            timeout=50,
            stopped=lambda: time.monotonic() - begun > 4,
        )
    assert time.monotonic() - begun < 30
