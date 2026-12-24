"""Web API and SSE stream with the fake Claude CLI."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from devflow.app_context import AppContext, initialize
from devflow.chat.service import ChatService
from devflow.config.settings import ClaudeCliSettings
from devflow.context.builder import ContextBuilder
from devflow.experience.service import ExperienceService
from devflow.orchestrator.runner import ExecutionRunner
from devflow.orchestrator.workflow_runner import WorkflowExecutor
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.web.app import CLIENT_HEADER, create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude

H = {CLIENT_HEADER: "test"}


def _ctx(home: Path, fake: FakeClaude, fixture: str, **kw: str) -> AppContext:
    ctx, _, _ = initialize(home)
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake.path)), base_env=fake.env(fixture, **kw)
    )  # type: ignore[arg-type]
    ctx.runtimes = RuntimeRegistry([adapter])
    ctx.experience = ExperienceService(ctx.db)
    ctx.runner = ExecutionRunner(
        ctx.db,
        ctx.tasks,
        ctx.approvals,
        ctx.runtimes,
        learner=ctx.experience.learner,
        images=ctx.images,
    )
    context = ContextBuilder(ctx.db, ctx.settings.context)
    ctx.workflows = WorkflowExecutor(ctx.db, ctx.tasks, ctx.runner, ctx.approvals, context)
    ctx.chat = ChatService(
        ctx.db, ctx.tasks, ctx.runner, context, ctx.settings.interpretation, ctx.workflows
    )
    return ctx


@pytest.fixture
def client_factory(home: Path, fake_claude: FakeClaude):  # type: ignore[no-untyped-def]
    clients: list[TestClient] = []

    def make(fixture: str, **kw: str) -> tuple[TestClient, RunManager, AppContext]:
        ctx = _ctx(home, fake_claude, fixture, **kw)
        runs = RunManager()
        app = create_app(ctx, allowed_hosts={"testserver"}, runs=runs)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client, runs, ctx

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def _wait_task(client: TestClient, runs: RunManager, task_id: str) -> dict[str, object]:
    runs.wait(task_id, timeout=90)
    deadline = time.time() + 90
    while time.time() < deadline:
        info = client.get(f"/api/tasks/{task_id}").json()
        if not info["running_here"]:
            return info  # type: ignore[no-any-return]
        time.sleep(0.05)
    raise AssertionError("task did not finish")


def test_guard_rejects_foreign_host_and_missing_header(client_factory) -> None:  # type: ignore[no-untyped-def]
    client, _, _ = client_factory("structured_success.jsonl")
    assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 421
    r = client.post("/api/conversations", json={})
    assert r.status_code == 403 and CLIENT_HEADER in r.json()["error"]
    assert client.get("/").status_code == 200
    assert "DevFlow" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200


def test_chat_round_trip_with_stream(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    client, runs, _ = client_factory("outcome_schema_success.jsonl")
    status = client.get("/api/status").json()
    assert status["runtimes"][0]["available"] is True
    assert "haiku" in status["models"]["aliases"]

    r = client.post("/api/projects", json={"name": "obby", "path": str(tmp_path)}, headers=H)
    assert r.status_code == 201
    conv = client.post("/api/conversations", json={"project": "obby"}, headers=H).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "Reply with ok", "model": "haiku", "effort": "low"},
        headers=H,
    )
    assert r.status_code == 202, r.text
    task_id = r.json()["task"]["id"]
    info = _wait_task(client, runs, task_id)
    assert info["task"]["state"] == "completed"  # type: ignore[index]

    data = client.get(f"/api/conversations/{conv['id']}").json()
    assert [m["role"] for m in data["messages"]] == ["user", "assistant"]
    assert data["messages"][1]["content"] == "ok"
    assert data["conversation"]["title"] == "Reply with ok"
    assert data["active_task"] is None

    with client.stream("GET", f"/api/stream?conversation_id={conv['id']}&once=true") as s:
        body = "".join(s.iter_text())
    events = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "task.received" and "runtime.started" in kinds and "task.response" in kinds
    # Replay from an event id returns only later events (reconnect, CONV-007).
    middle = events[len(events) // 2]["id"]
    with client.stream(
        "GET", f"/api/stream?task_id={task_id}&once=true", headers={"Last-Event-ID": str(middle)}
    ) as s:
        later = [
            json.loads(line[6:])
            for line in "".join(s.iter_text()).splitlines()
            if line.startswith("data: ")
        ]
    assert later and all(e["id"] > middle for e in later)
    # A task stream ends by itself once the task is finished.
    with client.stream("GET", f"/api/stream?task_id={task_id}&after={events[-1]['id']}") as s:
        assert "stream.end" in "".join(s.iter_text())

    hits = client.get("/api/search", params={"q": "reply"}).json()
    assert hits
    found = client.get("/api/search/tasks", params={"q": "reply"}).json()
    assert [t["task_id"] for t in found] == [task_id]


def test_bad_options_and_busy_conversation(client_factory) -> None:  # type: ignore[no-untyped-def]
    client, runs, ctx = client_factory("structured_success.jsonl", FAKE_CLAUDE_MODE="hang")
    conv = client.post("/api/conversations", json={}, headers=H).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "x", "model": "claude-opus-4-6", "effort": "xhigh"},
        headers=H,
    )
    assert r.status_code == 422 and "does not support effort" in r.json()["error"]
    check = client.get("/api/models/check", params={"model": "claude-opus-4-6", "effort": "max"})
    assert check.status_code == 200 and check.json()["effort_status"] == "requested"

    r = client.post(
        f"/api/conversations/{conv['id']}/messages", json={"text": "long job"}, headers=H
    )
    task_id = r.json()["task"]["id"]
    busy = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "again", "queue": False},
        headers=H,
    )
    assert busy.status_code == 422 and "still" in busy.json()["error"]
    deadline = time.time() + 90
    while ctx.tasks.get(task_id).state.value != "executing" and time.time() < deadline:
        time.sleep(0.05)
    assert client.post(f"/api/tasks/{task_id}/cancel", headers=H).json()["cancel"] == "requested"
    info = _wait_task(client, runs, task_id)
    assert info["task"]["state"] == "cancelled"  # type: ignore[index]


def test_approvals_and_resume_over_http(client_factory, fake_claude: FakeClaude) -> None:  # type: ignore[no-untyped-def]
    client, runs, ctx = client_factory("permission_denied.jsonl")
    conv = client.post("/api/conversations", json={}, headers=H).json()
    task_id = client.post(
        f"/api/conversations/{conv['id']}/messages", json={"text": "print 41+1"}, headers=H
    ).json()["task"]["id"]
    _wait_task(client, runs, task_id)
    pending = client.get("/api/approvals").json()
    assert len(pending) == 1 and pending[0]["task_id"] == task_id
    r = client.post(
        f"/api/approvals/{pending[0]['id']}/decision", json={"approve": True}, headers=H
    )
    assert r.json()["channel"] == "web"
    # Switch the fake to the recorded resume stream, then resume through the API.
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)),
        base_env=fake_claude.env("resume_approved.jsonl"),
    )
    ctx.runner.registry = RuntimeRegistry([adapter])
    assert client.post(f"/api/tasks/{task_id}/resume", headers=H).status_code == 202
    info = _wait_task(client, runs, task_id)
    assert info["task"]["state"] == "completed"  # type: ignore[index]
    messages = client.get(f"/api/conversations/{conv['id']}").json()["messages"]
    assert messages[-1]["content"] == "The command printed `42`."
    assert (
        client.post(
            f"/api/approvals/{pending[0]['id']}/decision", json={"approve": False}, headers=H
        ).status_code
        == 409
    )


def test_experience_review_over_http(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    client, _, ctx = client_factory("structured_success.jsonl")
    from devflow.core.clock import utcnow_iso
    from devflow.domain.enums import ValidationStatus
    from devflow.domain.models import TaskOutcome, ValidationRecord

    task = ctx.tasks.submit("x")
    ctx.experience.extract_from_outcome(
        task,
        TaskOutcome(
            task_id=task.id,
            summary="s",
            validation=ValidationRecord(status=ValidationStatus.PASSED),
            metrics={
                "lessons": [
                    {
                        "statement": "Use attributes instead of value objects",
                        "evidence": "simpler replication",
                    }
                ]
            },
            created_at=utcnow_iso(),
        ),
    )
    candidates = client.get("/api/experience").json()
    assert len(candidates) == 1
    rid = candidates[0]["id"]
    r = client.post(f"/api/experience/{rid}/promote", json={"scope": "global"}, headers=H)
    assert r.json()["status"] == "validated" and r.json()["provenance"]["validated_via"] == "web"
    r = client.post(f"/api/experience/{rid}/reject", json={"reason": "x"}, headers=H)
    assert r.status_code == 409
    r = client.post(f"/api/experience/{rid}/invalidate", json={"reason": "outdated"}, headers=H)
    assert r.json()["status"] == "superseded"
    assert client.get("/api/experience/nope").status_code in (404, 405)
    assert client.get("/api/tasks/task_missing").status_code == 404


def test_serve_refuses_non_loopback(capsys: pytest.CaptureFixture[str]) -> None:
    from devflow.cli.commands.serve import is_loopback
    from devflow.cli.main import main

    assert is_loopback("127.0.0.1") and is_loopback("::1") and is_loopback("localhost")
    assert not is_loopback("0.0.0.0") and not is_loopback("192.168.1.5")
    assert main(["init"]) == 0
    capsys.readouterr()
    assert main(["serve", "--host", "0.0.0.0"]) == 2
    assert "only listens on loopback" in capsys.readouterr().err


def test_hidden_attribute_wins_over_view_layout() -> None:
    # Regression: `.view { display: flex }` once overrode `hidden`, stacking every view.
    from devflow.web.app import STATIC_DIR

    css = (STATIC_DIR / "style.css").read_text(encoding="utf-8")
    assert "\n[hidden] { display: none !important; }" in css


def test_plan_first_question_then_answer(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from tests.integration.test_chat_plan import ASKING
    from tests.integration.test_chat_service import GOOD
    from tests.integration.test_chat_service import _fixture as outcome_fixture
    from tests.integration.test_interpreter import _fixture as brief_fixture

    sequence = ",".join([brief_fixture(tmp_path, ASKING), outcome_fixture(tmp_path, GOOD)])
    client, runs, _ = client_factory("", FAKE_CLAUDE_SEQUENCE=sequence)
    conv = client.post("/api/conversations", json={}, headers=H).json()
    url = f"/api/conversations/{conv['id']}/messages"
    r = client.post(url, json={"text": "make a dog", "plan": True}, headers=H)
    assert r.status_code == 202 and r.json()["plan"] is True
    task_id = r.json()["task"]["id"]
    _wait_task(client, runs, task_id)

    data = client.get(f"/api/conversations/{conv['id']}").json()
    assert data["active_task"]["id"] == task_id
    assert data["active_task_awaiting_input"] is True
    assert data["active_task_interrupted"] is False
    question = data["messages"][-1]
    assert question["metadata"]["awaiting_input"] is True
    assert "Which dog breed?" in question["content"]

    r = client.post(url, json={"text": "A corgi"}, headers=H)
    assert r.status_code == 202 and r.json()["answer"] is True
    assert r.json()["task"]["id"] == task_id
    info = _wait_task(client, runs, task_id)
    assert info["task"]["state"] == "completed"  # type: ignore[index]
    data = client.get(f"/api/conversations/{conv['id']}").json()
    assert data["active_task"] is None and data["active_task_awaiting_input"] is False
    assert data["messages"][-1]["content"] == GOOD["response"]


def test_capability_review_over_the_api(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from tests.integration.test_capabilities import SECRET, SERVERS, _write

    client, _, _ = client_factory("structured_success.jsonl")
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, SERVERS)
    project = client.post("/api/projects", json={"name": "p", "path": str(root)}, headers=H).json()
    r = client.post(f"/api/projects/{project['id']}/capabilities/scan", headers=H)
    assert r.status_code == 200 and sorted(r.json()["added"]) == ["files", "search"]
    caps = client.get("/api/capabilities", params={"project": "p"}).json()
    assert SECRET not in json.dumps(caps)
    files = next(c for c in caps if c["name"] == "files")
    assert files["enabled"] is False and files["summary"]["env_names"] == ["FILES_TOKEN"]
    assert client.post(f"/api/capabilities/{files['id']}/approve", json={}).status_code == 403
    r = client.post(f"/api/capabilities/{files['id']}/approve", json={}, headers=H)
    assert r.status_code == 200 and r.json()["enabled"] is True
    r = client.post(f"/api/capabilities/{files['id']}/disable", json={}, headers=H)
    assert r.json()["status"] == "disabled" and r.json()["enabled"] is False
    r = client.post(f"/api/capabilities/{files['id']}/reject", json={"reason": "no"}, headers=H)
    assert r.json()["status"] == "rejected"
    r = client.post("/api/projects/nope/capabilities/scan", headers=H)
    assert r.status_code == 404


def test_workflow_turn_over_the_api_with_a_gate(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from devflow.domain.workflow import load_workflow_file, parse_workflow
    from devflow.storage.repositories import workflows as workflows_repo
    from tests.conftest import REPO_ROOT
    from tests.integration.test_workflow_runner import CHECK, RUN, flow, structured

    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl")
    client, runs, ctx = client_factory(good, FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "x"}}))
    gate = {"id": "go", "type": "human_approval", "prompt": "Build now?"}
    example = load_workflow_file(REPO_ROOT / "examples/workflows/roblox.organic_character.yaml")
    with ctx.db.transaction() as conn:
        workflows_repo.register_version(
            conn, parse_workflow(flow(gate, {**RUN, "depends_on": ["go"]}, CHECK)), provenance={}
        )
        workflows_repo.register_version(conn, example, provenance={})
    listed = {w["id"]: w for w in client.get("/api/workflows").json()}
    assert listed["test.flow"]["runnable"] is True
    assert listed["roblox.organic_character"]["runnable"] is False
    # Inputs are filled in the composer, so they are not reported as missing here.
    assert not any("missing inputs" in i for i in listed["roblox.organic_character"]["issues"])

    work = tmp_path / "work"
    work.mkdir()
    project = client.post("/api/projects", json={"name": "w", "path": str(work)}, headers=H).json()
    conv = client.post("/api/conversations", json={"project": project["id"]}, headers=H).json()
    url = f"/api/conversations/{conv['id']}/messages"
    bad = client.post(url, json={"text": "x", "workflow": "roblox.organic_character"}, headers=H)
    assert bad.status_code == 422 and "cannot run" in bad.json()["error"]
    r = client.post(url, json={"text": "build it", "workflow": "test.flow"}, headers=H)
    assert r.status_code == 202, r.json()
    assert r.json()["workflow"] == {"id": "test.flow", "version": 1, "inputs": {}}
    task_id = r.json()["task"]["id"]
    _wait_task(client, runs, task_id)

    data = client.get(f"/api/conversations/{conv['id']}").json()
    assert data["active_task"]["state"] == "awaiting_approval"
    reply = data["messages"][-1]
    assert "Build now?" in reply["content"] and reply["metadata"]["workflow"] == "test.flow v1"
    approval_id = reply["metadata"]["approvals"][0]
    decided = client.post(
        f"/api/approvals/{approval_id}/decision", json={"approve": True}, headers=H
    )
    assert decided.status_code == 200, decided.json()
    assert client.post(f"/api/tasks/{task_id}/resume", headers=H).status_code == 202
    info = _wait_task(client, runs, task_id)
    assert info["task"]["state"] == "completed"  # type: ignore[index]
    last = client.get(f"/api/conversations/{conv['id']}").json()["messages"][-1]
    assert "- has_ok completed: `" in last["content"]
    assert (work / "ok.txt").exists()


def test_attachments_upload_send_show_and_download(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    client, runs, _ = client_factory("outcome_schema_success.jsonl")
    client.post("/api/projects", json={"name": "obby", "path": str(tmp_path)}, headers=H)
    conv = client.post("/api/conversations", json={"project": "obby"}, headers=H).json()
    url = f"/api/conversations/{conv['id']}/attachments"
    png = bytes.fromhex("89504e470d0a1a0a") + b"pixels"

    assert client.post(f"{url}?filename=a.png", content=png).status_code == 403  # no header
    r = client.post(
        f"{url}?filename=a.png", content=png, headers={**H, "content-type": "image/png"}
    )
    assert r.status_code == 201, r.text
    shot = r.json()
    assert shot["filename"] == "a.png" and shot["image"] is True and shot["size_bytes"] == len(png)
    page = client.post(
        f"{url}?filename=page.html", content=b"<script>alert(1)</script>", headers=H
    ).json()
    spare = client.post(f"{url}?filename=spare.txt", content=b"x", headers=H).json()
    assert client.delete(f"/api/attachments/{spare['id']}", headers=H).status_code == 204
    assert client.get(f"/api/attachments/{spare['id']}").status_code == 404

    r = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "Reply with ok", "attachments": [shot["id"], page["id"]]},
        headers=H,
    )
    assert r.status_code == 202, r.text
    _wait_task(client, runs, r.json()["task"]["id"])
    (user, _) = client.get(f"/api/conversations/{conv['id']}").json()["messages"]
    assert [a["filename"] for a in user["attachments"]] == ["a.png", "page.html"]
    assert client.delete(f"/api/attachments/{shot['id']}", headers=H).status_code == 422

    image = client.get(shot["url"])
    assert image.content == png and image.headers["content-type"] == "image/png"
    assert image.headers["content-disposition"].startswith("inline")
    assert image.headers["x-content-type-options"] == "nosniff"
    html = client.get(page["url"])
    assert html.headers["content-type"] == "application/octet-stream"
    assert html.headers["content-disposition"].startswith("attachment")


def test_an_oversized_upload_is_refused(client_factory, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import devflow.chat.attachments as attachments

    client, _, ctx = client_factory("outcome_schema_success.jsonl")
    conv = client.post("/api/conversations", json={}, headers=H).json()
    monkeypatch.setattr(attachments, "MAX_BYTES", 4)
    url = f"/api/conversations/{conv['id']}/attachments?filename="
    chunks = iter([b"123", b"45"])  # without a length said beforehand
    for content in (b"12345", chunks):
        r = client.post(url + "a.bin", content=content, headers=H)
        assert r.status_code == 422 and "too big: at most" in r.json()["error"]
    # A video is watched, not read: it may be larger.
    r = client.post(url + "clip.mp4", content=b"12345", headers=H)
    assert r.status_code == 201 and r.json()["size_bytes"] == 5
    assert not list(ctx.attachments.root.glob(".new-*"))


def test_a_removed_attachment_is_listed_but_not_served(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from datetime import timedelta

    from devflow.config.settings import RetentionSettings
    from devflow.core.clock import utcnow
    from devflow.storage.retention import prune

    client, runs, ctx = client_factory("outcome_schema_success.jsonl")
    conv = client.post("/api/conversations", json={}, headers=H).json()
    shot = client.post(
        f"/api/conversations/{conv['id']}/attachments?filename=a.png",
        content=b"\x89PNG",
        headers=H,
    ).json()
    r = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "Reply with ok", "attachments": [shot["id"]]},
        headers=H,
    )
    _wait_task(client, runs, r.json()["task"]["id"])
    prune(ctx.db, RetentionSettings(attachments_days=1), now=utcnow() + timedelta(days=2))

    (user, _) = client.get(f"/api/conversations/{conv['id']}").json()["messages"]
    (listed,) = user["attachments"]
    assert listed["removed_at"] and listed["image"] is False
    gone = client.get(shot["url"])
    assert gone.status_code == 404 and "removed by the retention policy" in gone.json()["error"]


def test_a_message_can_choose_its_mcp_servers(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from tests.integration.test_capabilities import SERVERS, _write

    client, runs, ctx = client_factory("outcome_schema_success.jsonl")
    ctx.runner.capabilities = ctx.capabilities
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, SERVERS)
    project = client.post("/api/projects", json={"name": "p", "path": str(root)}, headers=H).json()
    client.post(f"/api/projects/{project['id']}/capabilities/scan", headers=H)
    for cap in client.get("/api/capabilities", params={"project": "p"}).json():
        client.post(f"/api/capabilities/{cap['id']}/approve", json={}, headers=H)
    conv = client.post("/api/conversations", json={"project": "p"}, headers=H).json()
    url = f"/api/conversations/{conv['id']}/messages"

    r = client.post(url, json={"text": "hi", "mcp_servers": ["serach"]}, headers=H)
    assert r.status_code == 422 and "not an approved MCP server" in r.text
    assert client.get(f"/api/conversations/{conv['id']}").json()["messages"] == []

    r = client.post(url, json={"text": "hi", "mcp_servers": ["search"]}, headers=H)
    assert r.status_code == 202
    task_id = r.json()["task"]["id"]
    assert r.json()["user_message"]["metadata"]["mcp_servers"] == ["search"]
    _wait_task(client, runs, task_id)
    events = ctx.tasks.events(task_id)
    (config,) = [e.payload for e in events if e.kind == "mcp.config"]
    assert config["servers"] == ["search"]
    assert config["notes"] == ["left out: files (not chosen for this task)"]
