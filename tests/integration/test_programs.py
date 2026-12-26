"""Work that needs Maya or Roblox Studio does not start without it: it waits and asks."""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.capabilities import service as capability_service
from devflow.domain.enums import ApprovalState, TaskState
from devflow.domain.models import Approval
from devflow.mcp.maya_port import MayaError
from devflow.mcp.maya_server import MayaTools
from devflow.orchestrator import programs
from devflow.orchestrator.intake import EVENT as INTAKE
from devflow.policy import programs as asking
from devflow.policy.inline import InlineApprovals
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude
from tests.fakes.fake_maya import FakeMaya
from tests.integration.test_app_connections import fake_studio
from tests.integration.test_usage_limit import _plays, _run

IN_MAYA = "Model a dragon in Maya"


def _until(check: Callable[[], object], what: str, seconds: float = 60.0) -> None:
    deadline = time.time() + seconds
    while not check():
        assert time.time() < deadline, f"not in time: {what}"
        time.sleep(0.05)


@pytest.fixture
def ctx(home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppContext:
    context, _, _ = initialize(home)
    context.settings.intake.enabled = context.assistant.intake.enabled = False
    root = tmp_path / "game"
    root.mkdir()
    with context.db.transaction() as conn:
        projects_repo.create(conn, "game", root_path=str(root))
    monkeypatch.setattr(asking, "LOOK_AGAIN", 0.1)
    monkeypatch.setattr(programs, "installed_programs", lambda env: set())
    return context


@pytest.fixture
def client(ctx: AppContext) -> Iterator[TestClient]:
    from devflow.web.app import CLIENT_HEADER, create_app
    from devflow.web.runs import RunManager

    app = create_app(ctx, allowed_hosts={"testserver"}, runs=RunManager())
    with TestClient(app, headers={CLIENT_HEADER: "test"}) as opened:
        yield opened


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _send(client: TestClient, text: str = IN_MAYA) -> str:
    conv = client.post("/api/conversations", json={"project": "game"}).json()["id"]
    r = client.post(f"/api/conversations/{conv}/messages", json={"text": text})
    assert r.status_code == 202, r.text
    return str(r.json()["task"]["id"])


def _asked(ctx: AppContext, task_id: str) -> Approval:
    def pending() -> list[Approval]:
        return ctx.approvals.list_approvals(state=ApprovalState.PENDING, task_id=task_id)

    _until(pending, "the question")
    return pending()[0]


def _done(ctx: AppContext, task_id: str) -> None:
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.COMPLETED, "the end")


def _prompt(fake: FakeClaude, n: int = 0) -> str:
    return json.dumps(fake.calls()[n])


def test_work_for_a_closed_maya_waits_and_goes_on_when_it_opens(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    port = _free_port()
    ctx.capabilities.connect_app("game", "maya-scripts", port=port, test=False)
    _plays(ctx, fake_claude, _run(tmp_path / "done.jsonl"))
    task_id = _send(client)
    question = _asked(ctx, task_id)
    assert question.resolution_hint["program"]["name"] == "Maya"
    assert question.resolution_hint["program"]["state"] == "silent"
    assert "Open Maya" in question.description
    assert fake_claude.calls() == []  # nothing is spent before the answer
    maya = FakeMaya(port=port)
    try:
        _done(ctx, task_id)
    finally:
        maya.close()
    assert "Maya is connected and answers" in _prompt(fake_claude)
    assert ctx.approvals.get(question.id).state == ApprovalState.EXPIRED


def test_the_user_can_go_on_without_and_claude_is_told(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    ctx.capabilities.connect_app("game", "maya-scripts", port=_free_port(), test=False)
    _plays(ctx, fake_claude, _run(tmp_path / "done.jsonl"))
    task_id = _send(client)
    ctx.approvals.decide(_asked(ctx, task_id).id, approve=False)
    _done(ctx, task_id)
    said = _prompt(fake_claude)
    assert "chose to go on without it" in said and "no 3D models out of parts" in said
    event = next(e for e in ctx.tasks.events(task_id) if e.kind == programs.EVENT)
    assert event.payload == {"answer": [], "without": ["Maya"]}


def test_looking_again_asks_again_while_it_is_still_closed(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    ctx.capabilities.connect_app("game", "maya-scripts", port=_free_port(), test=False)
    _plays(ctx, fake_claude, _run(tmp_path / "done.jsonl"))
    task_id = _send(client)
    first = _asked(ctx, task_id)
    ctx.approvals.decide(first.id, approve=True)
    _until(
        lambda: [a for a in ctx.approvals.list_approvals(task_id=task_id) if a.id != first.id],
        "the second question",
    )
    assert fake_claude.calls() == []
    client.post(f"/api/tasks/{task_id}/cancel")
    _until(lambda: ctx.tasks.get(task_id).state == TaskState.CANCELLED, "the stop")


def test_a_connection_only_for_looking_is_not_taken_for_one_that_builds(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path, monkeypatch: Any
) -> None:
    """What 1.2.0 did: Autodesk's own server was on, and Claude built the models from parts."""
    entry = {"url": "http://localhost:27210/mcp", "headers": {"Authorization": "Bearer abc"}}
    monkeypatch.setattr("devflow.config.secrets._keyring", lambda: None)
    ctx.capabilities.connect_app("game", "maya", entry=json.dumps({"maya": entry}), test=False)
    maya = FakeMaya(port=0)
    monkeypatch.setattr(
        capability_service,
        "prepare",
        lambda app, **kw: capability_service_prepare(app, **{**kw, "port": maya.port}),
    )
    _plays(ctx, fake_claude, _run(tmp_path / "done.jsonl"))
    try:
        task_id = _send(client)
        question = _asked(ctx, task_id)
        assert question.resolution_hint["program"]["state"] == "not_connected"
        ctx.approvals.decide(question.id, approve=True)
        _done(ctx, task_id)
    finally:
        maya.close()
    said = _prompt(fake_claude)
    assert "Maya is connected and answers" in said
    assert "devflow_maya" in said
    config = [e for e in ctx.tasks.events(task_id) if e.kind == "mcp.config"][-1]
    assert "devflow_maya" in config.payload["servers"]


capability_service_prepare = capability_service.prepare


def test_studio_without_a_place_is_asked_for(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path, monkeypatch: Any
) -> None:
    from devflow.capabilities.apps import Prepared

    monkeypatch.setattr(
        capability_service, "prepare", lambda app, **kw: Prepared(fake_studio("nothing-open"))
    )
    ctx.capabilities.connect_app("game", "roblox-studio", test=False)
    _plays(ctx, fake_claude, _run(tmp_path / "done.jsonl"))
    task_id = _send(client, "Build the map in Roblox Studio")
    question = _asked(ctx, task_id)
    assert question.resolution_hint["program"]["state"] == "nothing_open"
    assert "no place is open" in question.description
    ctx.approvals.decide(question.id, approve=False)
    _done(ctx, task_id)


def test_a_script_in_a_conversation_about_models_does_not_ask_for_maya(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    ctx.settings.intake.enabled = ctx.assistant.intake.enabled = True
    ctx.capabilities.connect_app("game", "maya-scripts", port=_free_port(), test=False)
    _plays(ctx, fake_claude, *[_run(tmp_path / "done.jsonl")] * 4)
    conv = client.post("/api/conversations", json={"project": "game"}).json()["id"]

    def send(text: str) -> str:
        r = client.post(f"/api/conversations/{conv}/messages", json={"text": text})
        return str(r.json()["task"]["id"])

    first = send("migliora tutte le creature")
    ctx.approvals.decide(_asked(ctx, first).id, approve=False)
    _done(ctx, first)
    _done(ctx, send("correggi lo script del server"))
    assert ctx.approvals.list_approvals(state=ApprovalState.PENDING) == []


def test_only_work_that_needs_it_waits(ctx: AppContext) -> None:
    ctx.capabilities.connect_app("game", "maya-scripts", port=_free_port(), test=False)
    look = ctx.runner.programs
    assert look is not None
    plain = ctx.tasks.submit("Fix the shop script", project="game")
    assert look.needed(plain, []) == []
    talk = ctx.tasks.submit("What can you do in Maya?", project="game")
    ctx.tasks.add_event(talk.id, INTAKE, {"kind": "question", "areas": ["modeling_3d"]})
    assert look.needed(talk, []) == []
    from devflow.orchestrator.areas import known

    make = ctx.tasks.submit("Make a dragon", project="game")
    assert look.needed(make, known(["modeling_3d"])) == ["Maya"]
    assert look.needed(make, known(["level_design"])) == []  # no Studio here, only a hint


def test_a_session_that_starts_without_the_needed_server_starts_again(
    ctx: AppContext, client: TestClient, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    maya = FakeMaya()
    ctx.capabilities.connect_app("game", "maya-scripts", port=maya.port, test=False)
    good = _run(tmp_path / "done.jsonl")
    lines = Path(good).read_text(encoding="utf-8").splitlines()
    start = json.loads(lines[0])
    start["mcp_servers"] = [{"name": "devflow_maya", "status": "failed", "source": "dynamic"}]
    bad = tmp_path / "bad.jsonl"
    bad.write_text("\n".join([json.dumps(start), *lines[1:]]) + "\n", encoding="utf-8")
    _plays(ctx, fake_claude, str(bad), good)
    try:
        task_id = _send(client)
        _done(ctx, task_id)
    finally:
        maya.close()
    assert len(fake_claude.calls()) == 2


def test_maya_closed_in_the_middle_is_asked_for_and_the_call_goes_on(ctx: AppContext) -> None:
    port = _free_port()
    task = ctx.tasks.submit(IN_MAYA, project="game")
    asker = InlineApprovals(ctx.approvals, task_id=task.id, poll_seconds=0.02)
    tools = MayaTools(asker, port=port, ask=False)
    answers: list[dict[str, Any]] = []

    def call() -> None:
        code = "result = 1 + 1"
        given = {"purpose": "add", "code": code}
        answers.append(tools.call("maya_run_script", given, threading.Event(), lambda _: None))

    work = threading.Thread(target=call, daemon=True)
    work.start()
    question = _asked(ctx, task.id)
    assert question.resolution_hint["program"]["name"] == "Maya"
    maya = FakeMaya(port=port)
    try:
        work.join(30)
    finally:
        maya.close()
    assert answers and not answers[0]["isError"] and "result: 2" in answers[0]["content"][0]["text"]

    # Refused: the model is told not to improvise.
    answers.clear()
    work = threading.Thread(target=call, daemon=True)
    work.start()
    ctx.approvals.decide(_asked(ctx, task.id).id, approve=False, note="use the old one")
    work.join(30)
    said = answers[0]["content"][0]["text"]
    assert answers[0]["isError"] and "go on without it" in said and "use the old one" in said

    # The connection test has nobody to ask and gets the reason at once.
    with pytest.raises(MayaError, match="nothing listens"):
        MayaTools(InlineApprovals(ctx.approvals), port=port).call(
            "maya_status", {}, threading.Event(), lambda _: None
        )
