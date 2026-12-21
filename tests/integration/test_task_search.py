"""Searchable task summaries and per-task threads (spec CHAT-009)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.errors import ValidationError
from devflow.orchestrator.task_service import TaskService
from devflow.storage.db import Database
from devflow.storage.repositories import outcomes as outcomes_repo
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import Env, env  # noqa: F401
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401


def test_migration_indexes_existing_outcomes(tmp_path: Path) -> None:
    db = Database(tmp_path / "old.db")
    db.migrate(target=12)
    task = TaskService(db).submit("Add a coin pickup", title="Coin pickup")
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO task_outcomes(task_id, summary, validation_json, created_at)"
            " VALUES (?, ?, ?, ?)",
            (task.id, "Created CoinPickup.server.luau", json.dumps({"status": "passed"}), "now"),
        )
    db.migrate()
    with db.read() as conn:
        (hit,) = outcomes_repo.search(conn, "coinpickup server")
        assert hit["task_id"] == task.id and hit["title"] == "Coin pickup"
        assert outcomes_repo.search(conn, "coin")[0]["task_id"] == task.id
        assert outcomes_repo.search(conn, "the and") == []


def test_search_finds_finished_tasks_and_threads_keep_to_one_task(env: Env) -> None:  # noqa: F811
    conv = env.chat.create_conversation(project="obby")
    other = env.chat.create_conversation(project="obby")
    first = env.chat.send(conv.id, "Add a coin pickup", runtime="claude-cli")
    second = env.chat.send(conv.id, "Make the lava kill bricks", runtime="claude-cli")
    elsewhere = env.chat.send(other.id, "Make a shop", runtime="claude-cli")

    hits = env.chat.search_tasks("lava bricks")
    assert hits[0]["task_id"] == second.task.id
    assert hits[0]["summary"] == "Created CoinPickup.server.luau."  # the fixture's summary
    found = {h["task_id"] for h in env.chat.search_tasks("coinpickup", conversation_id=conv.id)}
    assert found == {first.task.id, second.task.id}
    assert elsewhere.task.id in {h["task_id"] for h in env.chat.search_tasks("shop")}
    assert env.chat.search_tasks("shop", project="obby")[0]["task_id"] == elsewhere.task.id

    # The outcome is written again on a re-run of learning; the index keeps one row.
    with env.ctx.db.transaction() as conn:
        outcome = outcomes_repo.get(conn, first.task.id)
        assert outcome is not None
        outcomes_repo.upsert(conn, outcome.model_copy(update={"summary": "Coins now spin"}))
    assert [h["task_id"] for h in env.chat.search_tasks("spin")] == [first.task.id]
    assert first.task.id not in {h["task_id"] for h in env.chat.search_tasks("coinpickup")}

    thread = env.chat.messages(conv.id, task_id=second.task.id)
    assert thread and {m.task_id for m in thread} == {second.task.id}
    assert len(env.chat.messages(conv.id)) > len(thread)
    with pytest.raises(ValidationError, match="not in this conversation"):
        env.chat.messages(conv.id, task_id=elsewhere.task.id)


def test_chat_search_and_thread_from_the_cli(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use(monkeypatch, configured, "outcome_schema_success.jsonl")
    code, out, _ = run(capsys, "chat", "new", "--json")
    conv = json.loads(out)["id"]
    assert run(capsys, "chat", "send", conv, "Add a coin pickup", "--quiet")[0] == 0
    assert run(capsys, "chat", "send", conv, "Paint the lobby", "--quiet")[0] == 0
    code, out, _ = run(capsys, "chat", "search", "lobby", "--json")
    data = json.loads(out)
    (task,) = data["tasks"]
    assert task["title"].startswith("Paint the lobby") and data["messages"]
    code, out, _ = run(capsys, "chat", "search", "lobby")
    assert code == 0 and "tasks (title, request and result summary):" in out
    code, out, _ = run(capsys, "chat", "show", conv, "--task", task["task_id"])
    body = out.split("\n", 1)[1]  # the first line is the conversation's title
    assert code == 0 and "Paint the lobby" in body and "coin pickup" not in body
