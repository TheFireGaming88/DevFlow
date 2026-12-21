"""Which MCP servers tasks had and used, and how those tasks ended (SKL-009)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from devflow.capabilities.usage import capability_map
from devflow.config.settings import RetentionSettings
from devflow.core.clock import utcnow
from devflow.domain.enums import TaskState
from devflow.storage import retention
from devflow.storage.repositories import events as events_repo
from tests.conftest import FakeClaude
from tests.integration.test_cli_runtimes import run
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import RUN, Env, flow

TOOL = "mcp__studio-probe__echo_word"  # as the live recording shows it


@pytest.fixture
def used(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> tuple[Env, str]:
    """One task whose session connected `studio-probe` and called its tool (recorded).

    The recording was made without --json-schema, so the run returns no structured
    outcome and the task ends failed."""
    env = Env(home, fake_claude, tmp_path, fixture="mcp_tool_call.jsonl")
    env.register(flow(RUN))
    summary = env.start()
    assert summary.task.state == TaskState.FAILED
    return env, summary.task.id


def test_a_recorded_mcp_tool_call_is_mapped_to_its_server(used: tuple[Env, str]) -> None:
    env, task_id = used
    tools = [e.payload for e in env.ctx.tasks.events(task_id) if e.kind == "session.tools"]
    assert tools == [{"tools": {"ToolSearch": 1, TOOL: 1}}]

    result = capability_map(env.ctx.db)
    assert result.tasks == 1 and result.unattributed == {}
    (server,) = result.servers
    assert server.name == "studio-probe"
    assert (server.tasks_connected, server.tasks_used, server.failed) == (1, 1, 1)
    assert server.tools == {TOOL: 1} and server.task_ids == [task_id]
    assert server.line().startswith(
        "studio-probe: connected in 1 task(s), tools called in 1 (0 completed, 1 failed"
    )


def test_the_map_survives_retention(used: tuple[Env, str]) -> None:
    env, task_id = used
    later = utcnow() + timedelta(days=30)  # failed tasks keep raw events 14 days
    report = retention.prune(env.ctx.db, RetentionSettings(runtime_events_days=1), now=later)
    assert report.events > 0
    assert not [e for e in env.ctx.tasks.events(task_id) if e.kind == "runtime.tool_use"]
    assert capability_map(env.ctx.db).servers[0].tools == {TOOL: 1}


def test_sessions_without_a_summary_and_attribution(used: tuple[Env, str]) -> None:
    env, _ = used
    with env.ctx.db.transaction() as conn:  # a session recorded before session.tools
        conn.execute("DELETE FROM events WHERE kind = 'session.tools'")
    assert capability_map(env.ctx.db).servers[0].tools == {TOOL: 1}

    other = env.ctx.tasks.submit("other")
    servers = [
        {"name": "a", "status": "connected"},
        {"name": "a__b", "status": "connected"},
        {"name": "my.server", "status": "connected"},
        {"name": "down", "status": "failed"},
    ]
    calls = {"mcp__a__b__x": 2, "mcp__a__y": 1, "mcp__my_server__t": 1, "mcp__zzz__t": 3}
    with env.ctx.db.transaction() as conn:
        events_repo.append(conn, "runtime.started", {"mcp_servers": servers}, task_id=other.id)
        events_repo.append(conn, "session.tools", {"tools": calls}, task_id=other.id)
    by_name = {s.name: s for s in capability_map(env.ctx.db).servers}
    assert by_name["a__b"].tools == {"mcp__a__b__x": 2}  # the longest server name wins
    assert by_name["a"].tools == {"mcp__a__y": 1}
    assert by_name["my.server"].tools == {"mcp__my_server__t": 1}
    assert by_name["down"].tasks_not_connected == 1 and by_name["down"].tasks_used == 0
    assert capability_map(env.ctx.db).unattributed == {"mcp__zzz__t": 3}


def test_cli_and_api(
    used: tuple[Env, str],
    capsys: pytest.CaptureFixture[str],
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    code, out, _ = run(capsys, "capability", "map")
    assert code == 0 and "1 task(s) with a runtime session read" in out
    assert "studio-probe: connected in 1 task(s)" in out and f"tools: {TOOL} x1" in out
    code, out, _ = run(capsys, "capability", "map", "--json")
    assert json.loads(out)["servers"][0]["name"] == "studio-probe"
    client, _, _ = client_factory("")
    body = client.get("/api/capabilities/map").json()
    assert body["servers"][0]["tools"] == {TOOL: 1}
