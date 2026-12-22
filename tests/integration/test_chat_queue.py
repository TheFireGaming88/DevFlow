"""Follow-up messages queued behind a busy conversation (spec CHAT-008)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from devflow.chat.service import PreparedTurn, QueuedTurn
from devflow.domain.enums import TaskState
from devflow.errors import ValidationError
from devflow.web.app import CLIENT_HEADER, create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env, _fixture

H = {CLIENT_HEADER: "test"}


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    return Env(home, fake_claude, _fixture(tmp_path, GOOD))


def _send(env: Env, conversation_id: str, text: str) -> PreparedTurn | QueuedTurn:
    return env.chat.submit(conversation_id, text, runtime="claude-cli")


def test_messages_queue_in_order_and_see_earlier_answers(env: Env) -> None:
    conv = env.chat.create_conversation()
    first = _send(env, conv.id, "build the shop")
    assert isinstance(first, PreparedTurn)
    second = _send(env, conv.id, "now add prices")
    third = _send(env, conv.id, "and a sale banner")
    assert isinstance(second, QueuedTurn) and isinstance(third, QueuedTurn)
    assert (second.position, second.behind) == (1, first.task.id)
    assert (third.position, third.behind) == (2, second.task.id)
    # Queued requests are not shown as running (spec 15.x exit criteria).
    assert second.task.state == TaskState.RECEIVED
    assert env.chat.active_task(conv.id).id == first.task.id  # type: ignore[union-attr]
    assert [t.id for t in env.chat.queued_tasks(conv.id)] == [second.task.id, third.task.id]
    with pytest.raises(ValidationError, match="still received"):
        env.chat.prepare(conv.id, "refused", runtime="claude-cli")

    env.chat.execute(first)
    started: list[str] = []
    turns = env.chat.run_queued(conv.id, on_start=lambda p: started.append(p.task.id))
    assert started == [second.task.id, third.task.id]
    assert [t.task.state for t in turns] == [TaskState.COMPLETED, TaskState.COMPLETED]
    assert env.chat.queued_tasks(conv.id) == []

    # The second request's context was built when it started, after the first answer.
    second_stdin = str(env.fake.calls()[1]["stdin"])
    assert GOOD["response"] in second_stdin and "now add prices" in second_stdin
    roles = [(m.role.value, m.task_id) for m in env.chat.messages(conv.id)]
    assert roles == [
        ("user", first.task.id),
        ("user", second.task.id),
        ("user", third.task.id),
        ("assistant", first.task.id),
        ("assistant", second.task.id),
        ("assistant", third.task.id),
    ]
    kinds = [e.kind for e in env.ctx.tasks.events(second.task.id)]
    assert kinds.index("task.queued") < kinds.index("task.dequeued") < kinds.index("context.built")


def test_queue_waits_behind_earlier_queued_requests(env: Env) -> None:
    conv = env.chat.create_conversation()
    first = _send(env, conv.id, "one")
    second = _send(env, conv.id, "two")
    assert isinstance(first, PreparedTurn) and isinstance(second, QueuedTurn)
    env.ctx.tasks.cancel(first.task.id)
    # Nothing is running, but "two" is still waiting: "three" goes behind it.
    third = _send(env, conv.id, "three")
    assert isinstance(third, QueuedTurn) and third.behind == second.task.id


def test_cancelled_queued_request_is_skipped_and_failures_stop_the_queue(
    env: Env, tmp_path: Path
) -> None:
    conv = env.chat.create_conversation()
    holder = _send(env, conv.id, "holder")
    doomed = _send(env, conv.id, "remove me")
    kept = _send(env, conv.id, "keep me")
    last = _send(env, conv.id, "after a failure")
    assert isinstance(holder, PreparedTurn)
    assert isinstance(doomed, QueuedTurn) and isinstance(kept, QueuedTurn)
    assert isinstance(last, QueuedTurn)
    env.ctx.tasks.cancel(doomed.task.id)
    env.ctx.tasks.cancel(holder.task.id)
    assert [t.id for t in env.chat.queued_tasks(conv.id)] == [kept.task.id, last.task.id]

    env.use("invalid_model.jsonl", exit_code=1, stderr="invalid_model.stderr")
    turns = env.chat.run_queued(conv.id)
    assert [t.task.id for t in turns] == [kept.task.id]
    assert turns[0].task.state == TaskState.FAILED
    assert [t.id for t in env.chat.queued_tasks(conv.id)] == [last.task.id]


def test_concurrent_sends_never_both_run(env: Env) -> None:
    for _ in range(5):
        conv = env.chat.create_conversation()
        barrier = threading.Barrier(2)
        results: list[object] = []

        def send(
            text: str,
            conversation_id: str = conv.id,
            barrier: threading.Barrier = barrier,
            results: list[object] = results,
        ) -> None:
            barrier.wait()
            results.append(_send(env, conversation_id, text))

        threads = [threading.Thread(target=send, args=(t,)) for t in ("a", "b")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert sorted(type(r).__name__ for r in results) == ["PreparedTurn", "QueuedTurn"]


def test_web_runs_queued_requests_after_completion(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    gate = tmp_path / "gate"
    env = Env(home, fake_claude, _fixture(tmp_path, GOOD), FAKE_CLAUDE_GATE=str(gate))
    env.ctx.chat = env.chat
    env.ctx.runner = env.runner
    runs = RunManager()
    with TestClient(create_app(env.ctx, allowed_hosts={"testserver"}, runs=runs)) as client:
        conv = client.post("/api/conversations", json={}, headers=H).json()
        url = f"/api/conversations/{conv['id']}/messages"
        first = client.post(url, json={"text": "first"}, headers=H).json()
        second = client.post(url, json={"text": "second"}, headers=H).json()
        assert first["queued"] is False
        assert second["queued"] is True and second["position"] == 1
        view = client.get(f"/api/conversations/{conv['id']}").json()
        assert view["queued_task_ids"] == [second["task"]["id"]]
        assert view["active_task"]["id"] == first["task"]["id"]
        run_now = client.post(f"/api/conversations/{conv['id']}/queue/run", headers=H)
        assert run_now.status_code == 409

        gate.write_text("go")
        runs.wait(first["task"]["id"], timeout=90)
        deadline = time.time() + 90
        while time.time() < deadline:
            if env.ctx.tasks.get(second["task"]["id"]).state == TaskState.COMPLETED:
                break
            time.sleep(0.05)
        runs.wait(second["task"]["id"], timeout=90)
        view = client.get(f"/api/conversations/{conv['id']}").json()
        assert view["queued_task_ids"] == [] and view["active_task"] is None
        replies = [m for m in view["messages"] if m["role"] == "assistant"]
        assert [m["task_id"] for m in replies] == [first["task"]["id"], second["task"]["id"]]


def test_web_queue_waits_after_cancel_until_asked(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    env = Env(home, fake_claude, _fixture(tmp_path, GOOD), FAKE_CLAUDE_MODE="hang")
    env.ctx.chat = env.chat
    env.ctx.runner = env.runner
    runs = RunManager()
    with TestClient(create_app(env.ctx, allowed_hosts={"testserver"}, runs=runs)) as client:
        conv = client.post("/api/conversations", json={}, headers=H).json()
        url = f"/api/conversations/{conv['id']}/messages"
        first = client.post(url, json={"text": "long"}, headers=H).json()
        second = client.post(url, json={"text": "next"}, headers=H).json()
        first_id, second_id = first["task"]["id"], second["task"]["id"]
        deadline = time.time() + 90
        while env.ctx.tasks.get(first_id).state != TaskState.EXECUTING:
            assert time.time() < deadline
            time.sleep(0.05)
        client.post(f"/api/tasks/{first_id}/cancel", headers=H)
        runs.wait(first_id, timeout=90)
        assert env.ctx.tasks.get(first_id).state == TaskState.CANCELLED
        time.sleep(0.2)
        assert env.ctx.tasks.get(second_id).state == TaskState.RECEIVED  # not auto-started
        started = client.post(f"/api/conversations/{conv['id']}/queue/run", headers=H).json()
        assert started["started"] == second_id
        client.post(f"/api/tasks/{second_id}/cancel", headers=H)
        runs.wait(second_id, timeout=90)
        assert env.ctx.tasks.get(second_id).state == TaskState.CANCELLED


def test_cli_send_queues_and_run_queued(
    home: Path, fake_claude: FakeClaude, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from devflow.cli.main import main

    env = Env(home, fake_claude, _fixture(tmp_path, GOOD))
    conv = env.chat.create_conversation()
    holder = _send(env, conv.id, "holder")
    assert isinstance(holder, PreparedTurn)
    monkey_env = fake_claude.env(_fixture(tmp_path, GOOD))
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DEVFLOW_CLAUDE_EXECUTABLE", str(fake_claude.path))
        for key, value in monkey_env.items():
            mp.setenv(key, value)
        assert main(["chat", "send", conv.id, "queued one"]) == 0
        assert "queued as task" in capsys.readouterr().out
        assert main(["chat", "send", conv.id, "refused", "--no-queue"]) == 6
        assert main(["chat", "run-queued", conv.id]) == 75  # holder still received
        env.chat.execute(holder)
        assert main(["chat", "run-queued", conv.id, "--quiet"]) == 0
        out = capsys.readouterr().out
        assert "=== queued request" in out and GOOD["response"] in out
        assert main(["chat", "run-queued", conv.id]) == 0
        assert "nothing queued" in capsys.readouterr().out
