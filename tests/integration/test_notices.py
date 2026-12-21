"""Notices for finished, failed, paused and approval-waiting tasks (MOB-003)."""

from __future__ import annotations

import json
from pathlib import Path

from devflow.app_context import initialize
from devflow.domain.enums import TaskState
from devflow.orchestrator.notices import latest_event_id, notices_after
from tests.integration.test_web import client_factory  # noqa: F401


def _setup(home: Path) -> tuple[object, dict[str, str]]:
    ctx = initialize(home)[0]
    failed = ctx.tasks.submit("Build the lobby")
    ctx.tasks.fail(failed.id, "rojo build failed: missing Packages")
    cancelled = ctx.tasks.submit("Paint the doors")
    ctx.tasks.transition(cancelled.id, TaskState.CANCELLED, reason="cancelled by user")
    asks = ctx.tasks.submit("Add a shop")
    ctx.tasks.transition(asks.id, TaskState.INTERPRETING, reason="interpreting")  # not a notice
    ctx.tasks.add_event(asks.id, "task.waiting", {"reason": "max_parallel"})  # not a notice
    ctx.tasks.add_event(
        asks.id,
        "approval.requested",
        {"approval_id": "apr_1", "category": "shell", "target": "Bash", "description": "run rojo"},
    )
    ctx.tasks.add_event(asks.id, "task.awaiting_input", {"questions": ["Which currency?"]})
    ctx.tasks.add_event(
        asks.id, "workflow.paused", {"step": "go", "detail": "waiting for approval"}
    )
    ctx.tasks.add_event(asks.id, "task.state_changed", {"from": "validating", "to": "completed"})
    return ctx, {"failed": failed.id, "cancelled": cancelled.id, "asks": asks.id}


def test_notices_from_the_event_log(home: Path) -> None:
    ctx, ids = _setup(home)
    with ctx.db.read() as conn:  # type: ignore[attr-defined]
        notices, last = notices_after(conn, 0)
        assert last == latest_event_id(conn)
        assert notices_after(conn, last) == ([], last)
        first_two, cut = notices_after(conn, 0, limit=2)
    assert [(n["kind"], n["task_id"]) for n in notices] == [
        ("failed", ids["failed"]),
        ("cancelled", ids["cancelled"]),
        ("approval", ids["asks"]),
        ("question", ids["asks"]),
        ("paused", ids["asks"]),
        ("completed", ids["asks"]),
    ]
    texts = [n["text"] for n in notices]
    assert texts[0] == "failed: rojo build failed: missing Packages"
    assert texts[2] == "needs your approval: run rojo"
    assert texts[3] == "waiting for your answer: Which currency?"
    assert texts[4] == "paused at go: waiting for approval"
    assert notices[0]["title"] == "Build the lobby"
    assert len(first_two) == 2 and cut == first_two[-1]["id"]  # continue after the cut


def test_notices_api_and_stream(
    home: Path,
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    client, _, _ = client_factory("")
    _setup(home)
    now = client.get("/api/notices").json()
    assert now["notices"] == [] and now["last_id"] > 0  # from now on
    all_of_them = client.get("/api/notices?after=0").json()
    assert len(all_of_them["notices"]) == 6 and all_of_them["last_id"] == now["last_id"]
    body = client.get("/api/notices/stream?after=0&once=true").text
    data = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    assert [n["kind"] for n in data][:2] == ["failed", "cancelled"]
    assert f"id: {data[0]['id']}" in body
    assert client.get("/api/notices/stream?once=true").text.strip() == "retry: 2000"
