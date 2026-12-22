"""What happens around the work itself in everyday use of the chat page: no project,
folders that went away, crashes, several requests in line, several windows, undo."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import devflow.web.app as web
from devflow.app_context import initialize
from devflow.domain.enums import TaskState
from devflow.errors import PolicyError
from devflow.orchestrator.changes import revert_task
from devflow.orchestrator.task_service import SILENT_LOOKS, default_lease_owner
from devflow.runtimes.claude_cli import _lines_while_running
from devflow.storage.repositories import tasks as tasks_repo
from devflow.web.app import create_app
from devflow.web.runs import RunManager
from tests.conftest import FakeClaude
from tests.integration.test_changes import _repo
from tests.integration.test_chat_service import GOOD
from tests.integration.test_interpreter import BRIEF
from tests.integration.test_interrupted_resume import _crash
from tests.integration.test_web import H, _wait_task, client_factory  # noqa: F401
from tests.integration.test_workflow_runner import structured

DONE = "outcome_schema_success.jsonl"


def _send(client: TestClient, conv_id: str, text: str, **body: object) -> dict[str, object]:
    r = client.post(
        f"/api/conversations/{conv_id}/messages", json={"text": text, **body}, headers=H
    )
    assert r.status_code == 202, r.json()
    return dict(r.json())


def _task_id(sent: dict[str, object]) -> str:
    return str(sent["task"]["id"])  # type: ignore[index]


def _open(client: TestClient, conv_id: str) -> dict[str, object]:
    return dict(client.get(f"/api/conversations/{conv_id}").json())


# --- where the work happens ------------------------------------------------------------


def test_work_without_a_project_gets_a_folder_of_its_own(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    fake_claude: FakeClaude,
    home: Path,
) -> None:
    writes = json.dumps({"1": {"menu.txt": "x"}})
    client, runs, _ = client_factory(DONE, FAKE_CLAUDE_WRITES=writes)
    conv = client.post("/api/conversations", json={}, headers=H).json()
    _wait_task(client, runs, _task_id(_send(client, conv["id"], "write a menu")))
    own = home / "work" / conv["id"]
    assert Path(str(fake_claude.calls()[0]["cwd"])).resolve() == own.resolve()
    assert (own / "menu.txt").exists()
    # Nobody chose that folder, so the reply names it.
    reply = _open(client, conv["id"])["messages"][-1]  # type: ignore[index]
    assert reply["metadata"]["folder"] == str(own)
    _wait_task(client, runs, _task_id(_send(client, conv["id"], "and a dessert")))
    assert fake_claude.calls()[1]["cwd"] == fake_claude.calls()[0]["cwd"]


def test_a_project_folder_that_went_away_does_not_block_the_conversation(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    folder = tmp_path / "game"
    folder.mkdir()
    client, runs, _ = client_factory(DONE)
    project = client.post(
        "/api/projects", json={"name": "game", "path": str(folder)}, headers=H
    ).json()
    conv = client.post("/api/conversations", json={"project": project["id"]}, headers=H).json()
    folder.rename(tmp_path / "moved")
    _wait_task(client, runs, _task_id(_send(client, conv["id"], "add a door")))
    data = _open(client, conv["id"])
    last = data["messages"][-1]  # type: ignore[index]
    assert last["content"].startswith("The task could not run: ")
    assert last["metadata"]["task_state"] == "failed"
    assert data["active_task"] is None
    # The user says where the folder is now, and work goes on in the same conversation.
    changed = client.patch(
        f"/api/projects/{project['id']}", json={"path": str(tmp_path / "moved")}, headers=H
    )
    assert changed.status_code == 200, changed.json()
    assert (
        client.patch(f"/api/projects/{project['id']}", json={"path": str(folder)}, headers=H)
        .json()["error"]
        .startswith("this folder does not exist: ")
    )
    again = _wait_task(client, runs, _task_id(_send(client, conv["id"], "add a door")))
    assert again["task"]["state"] == "completed"  # type: ignore[index]


def test_an_unexpected_error_ends_the_task_and_is_told(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, runs, ctx = client_factory(DONE)

    def broken(*_: object, **__: object) -> None:
        raise KeyError("oops")

    monkeypatch.setattr(ctx.runner, "run_task", broken)
    conv = client.post("/api/conversations", json={}, headers=H).json()
    info = _wait_task(client, runs, _task_id(_send(client, conv["id"], "x")))
    assert info["task"]["state"] == "failed"  # type: ignore[index]
    data = _open(client, conv["id"])
    assert "DevFlow stopped on an internal error" in data["messages"][-1]["content"]  # type: ignore[index]
    assert data["active_task"] is None


# --- crashes -----------------------------------------------------------------------------


def _hold_lease(ctx, task_id: str, owner: str, expires: str) -> None:  # type: ignore[no-untyped-def]
    with ctx.db.transaction() as conn:
        assert tasks_repo.acquire_lease(conn, task_id, owner, expires)


def test_a_crash_is_noticed_while_the_page_is_open(
    home: Path, fake_claude: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "RECOVERY_SECONDS", 0.05)
    ctx, task_id = _crash(home, fake_claude, started=True, conversation=True)
    # Someone else's lease that has not run out when DevFlow starts.
    _hold_lease(ctx, task_id, "another-computer:1", "2999-01-01T00:00:00.000+00:00")
    with TestClient(create_app(ctx, allowed_hosts={"testserver"}, runs=RunManager())) as client:
        conv_id = str(ctx.tasks.get(task_id).conversation_id)
        assert _open(client, conv_id)["active_task_interrupted"] is False
        with ctx.db.transaction() as conn:
            conn.execute(
                "UPDATE tasks SET lease_expires_at = '2000-01-01T00:00:00.000+00:00' WHERE id = ?",
                (task_id,),
            )
        deadline = time.time() + 10
        while not _open(client, conv_id)["active_task_interrupted"]:
            assert time.time() < deadline, "the crash was not noticed"
            time.sleep(0.05)


def test_a_dead_process_does_not_keep_its_lease(home: Path, fake_claude: FakeClaude) -> None:
    ctx, task_id = _crash(home, fake_claude, started=True)
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    host = default_lease_owner().rpartition(":")[0]
    _hold_lease(ctx, task_id, f"{host}:{gone.pid}", "2999-01-01T00:00:00.000+00:00")
    assert [t.id for t in ctx.tasks.recover_interrupted(crashed_only=True)] == [task_id]
    assert ctx.tasks.recover_interrupted(crashed_only=True) == []  # said once


def test_a_task_between_two_calls_is_not_taken_for_a_crash(
    home: Path, fake_claude: FakeClaude
) -> None:
    ctx, task_id = _crash(home, fake_claude, started=True)
    assert ctx.tasks.recover_interrupted(crashed_only=True) == []
    assert [t.id for t in ctx.tasks.recover_interrupted()] == [task_id]


def test_output_held_open_by_a_leftover_program_does_not_keep_the_run_going(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("devflow.runtimes.claude_cli.LEFTOVER_SECONDS", 0.2)
    leftover = "import time; time.sleep(20)"
    code = (
        "import subprocess, sys\n"
        f"p = subprocess.Popen([sys.executable, '-c', {leftover!r}])\n"
        "print('first'); print(p.pid)\n"
    )
    proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    started = time.monotonic()
    first, pid = [line.strip() for line in _lines_while_running(proc)]
    assert first == "first" and time.monotonic() - started < 15
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, check=False)
    else:
        import os

        os.kill(int(pid), 9)


# --- several requests, several windows -------------------------------------------------------


def test_requests_in_line_stay_out_of_each_others_context(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    fake_claude: FakeClaude,
    tmp_path: Path,
) -> None:
    gate = tmp_path / "gate"
    client, _runs, _ = client_factory(DONE, FAKE_CLAUDE_GATE=str(gate))
    conv = client.post("/api/conversations", json={}, headers=H).json()
    first = _task_id(_send(client, conv["id"], "make the ALPHA door"))
    second = _task_id(_send(client, conv["id"], "make the BETA door"))
    removed = _task_id(_send(client, conv["id"], "make the GAMMA door"))
    third = _task_id(_send(client, conv["id"], "make the DELTA door"))
    client.post(f"/api/tasks/{removed}/cancel", headers=H)
    gate.write_text("go")
    for task_id in (first, second, third):
        deadline = time.time() + 20
        while client.get(f"/api/tasks/{task_id}").json()["task"]["state"] != "completed":
            assert time.time() < deadline
            time.sleep(0.05)
    # The task ends just before its reply is saved; this event tells the page about it.
    deadline = time.time() + 20
    while not any(
        e["kind"] == "chat.reply"
        for e in client.get("/api/events", params={"task_id": third}).json()
    ):
        assert time.time() < deadline
        time.sleep(0.05)
    one, two, three = [str(c["stdin"]) for c in fake_claude.calls()]
    assert "ALPHA" in one and not any(w in one for w in ("BETA", "GAMMA", "DELTA"))
    assert "ALPHA" in two and "BETA" in two and not any(w in two for w in ("GAMMA", "DELTA"))
    assert "BETA" in three and "DELTA" in three and "GAMMA" not in three
    # Each reply is under its request, and the removed one says what happened to it.
    messages = _open(client, conv["id"])["messages"]
    assert [m["task_id"] for m in messages] == [  # type: ignore[attr-defined]
        first, first, second, second, removed, removed, third, third,
    ]  # fmt: skip
    assert messages[5]["content"] == "Cancelled."  # type: ignore[index]


def test_go_ahead_in_a_second_window_starts_nothing(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    files = [
        structured(tmp_path, "structured_success.jsonl", f"w{i}.jsonl", data)
        for i, data in enumerate([BRIEF, GOOD])
    ]
    client, runs, _ = client_factory("", FAKE_CLAUDE_SEQUENCE=",".join(files))
    conv = client.post("/api/conversations", json={}, headers=H).json()
    task_id = _task_id(_send(client, conv["id"], "make a dog", plan=True, review=True))
    _wait_task(client, runs, task_id)
    _wait_task(client, runs, _task_id(_send(client, conv["id"], "ok", answer_to=task_id)))
    late = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "ok", "answer_to": task_id},
        headers=H,
    )
    assert late.status_code == 422
    assert late.json()["error"] == "this question has already been answered"
    tasks = {m["task_id"] for m in _open(client, conv["id"])["messages"]}  # type: ignore[attr-defined]
    assert tasks == {task_id}


def test_the_last_decision_goes_on_with_the_task(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    client, runs, _ = client_factory(
        "", FAKE_CLAUDE_SEQUENCE=",".join(_fixtures("permission_denied", "resume_approved"))
    )
    conv = client.post("/api/conversations", json={}, headers=H).json()
    task_id = _task_id(_send(client, conv["id"], "print 41+1"))
    _wait_task(client, runs, task_id)
    (pending,) = client.get("/api/approvals").json()
    r = client.post(
        f"/api/approvals/{pending['id']}/decision",
        json={"approve": True, "resume": True},
        headers=H,
    )
    assert r.json()["resumed"] is True
    assert _wait_task(client, runs, task_id)["task"]["state"] == "completed"  # type: ignore[index]


def _fixtures(*names: str) -> list[str]:
    from tests.conftest import CLAUDE_FIXTURES

    return [str(CLAUDE_FIXTURES / f"{name}.jsonl") for name in names]


def test_checks_are_named_only_when_there_were_any(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    client, runs, _ = client_factory(DONE)
    conv = client.post("/api/conversations", json={}, headers=H).json()
    _wait_task(client, runs, _task_id(_send(client, conv["id"], "hello")))
    assert _open(client, conv["id"])["messages"][-1]["metadata"]["checks"] is None  # type: ignore[index]


def test_no_undo_under_a_running_task(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> None:
    from tests.integration.test_web import _ctx

    work = _repo(tmp_path / "work")
    ctx = _ctx(home, fake_claude, DONE, FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "a\n"}}))
    done = ctx.tasks.submit("write ok.txt")
    ctx.runner.run_task(done.id, runtime="claude-cli", cwd=work)
    other = ctx.tasks.submit("something else")
    owner = ctx.tasks.acquire_lease(other.id)
    root = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=work, capture_output=True, text=True
    ).stdout.strip()
    ctx.tasks.claim_slot(other.id, owner, str(Path(root)), max_parallel=2, wait_seconds=1)
    with pytest.raises(PolicyError, match=f"task {other.id} is working in this folder"):
        revert_task(ctx.tasks, done.id)
    ctx.tasks.release_lease(other.id, owner)
    assert revert_task(ctx.tasks, done.id).restored == ["ok.txt"]


# --- tidying up --------------------------------------------------------------------------------


def test_a_conversation_is_renamed_and_deleted_with_what_belongs_to_it(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    home: Path,
) -> None:
    client, runs, ctx = client_factory(DONE)
    keep = client.post("/api/conversations", json={}, headers=H).json()
    conv = client.post("/api/conversations", json={}, headers=H).json()
    url = f"/api/conversations/{conv['id']}"
    r = client.patch(url, json={"title": "  Doors   and windows "}, headers=H)
    assert r.json()["title"] == "Doors and windows"
    assert client.patch(url, json={"title": "   "}, headers=H).status_code == 422
    uploaded = client.post(f"{url}/attachments?filename=a.txt", content=b"abc", headers=H).json()
    task_id = _task_id(_send(client, conv["id"], "zebra door", attachments=[uploaded["id"]]))
    _wait_task(client, runs, task_id)
    assert len([p for p in (home / "attachments").rglob("*") if p.is_file()]) == 1
    assert client.get("/api/search?q=zebra").json()

    assert client.delete(url, headers=H).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(f"/api/tasks/{task_id}").status_code == 404
    assert client.get("/api/search?q=zebra").json() == []
    assert not [p for p in (home / "attachments").rglob("*") if p.is_file()]
    assert [c["id"] for c in client.get("/api/conversations").json()] == [keep["id"]]
    with ctx.db.read() as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT COUNT(*) FROM messages_fts").fetchone()[0] == 0


def test_nothing_is_deleted_under_a_working_task(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    client, _, ctx = client_factory(DONE)
    project = client.post(
        "/api/projects", json={"name": "game", "path": str(tmp_path)}, headers=H
    ).json()
    conv = client.post("/api/conversations", json={"project": "game"}, headers=H).json()
    task = ctx.tasks.submit("x", project="game", conversation_id=conv["id"])
    for url in (f"/api/conversations/{conv['id']}", f"/api/projects/{project['id']}"):
        r = client.delete(url, headers=H)
        assert r.status_code == 422 and "not finished" in r.json()["error"]
    ctx.tasks.transition(task.id, TaskState.CANCELLED)
    assert client.delete(f"/api/projects/{project['id']}", headers=H).status_code == 204
    assert client.get("/api/projects").json() == []
    assert tmp_path.is_dir()
    assert (
        client.get(f"/api/conversations/{conv['id']}").json()["conversation"]["project_id"] is None
    )


def test_only_known_folders_are_opened(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    opened: list[Path] = []
    monkeypatch.setattr(web, "open_folder", opened.append)
    client, _, _ = client_factory(DONE)
    project = client.post(
        "/api/projects", json={"name": "game", "path": str(tmp_path)}, headers=H
    ).json()
    r = client.post("/api/folders/open", json={"project_id": project["id"]}, headers=H)
    assert r.json() == {"opened": str(tmp_path.resolve())} and opened == [tmp_path.resolve()]
    assert client.post("/api/folders/open", json={}, headers=H).status_code == 422
    r = client.post("/api/folders/open", json={"project_id": "prj_nope"}, headers=H)
    assert r.status_code == 404


def test_the_page_opens_what_an_undo_took_away(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[Path] = []
    monkeypatch.setattr(web, "open_folder", opened.append)
    client, runs, _ = client_factory(DONE, FAKE_CLAUDE_WRITES=json.dumps({"1": {"menu.txt": "x"}}))
    conv = client.post("/api/conversations", json={}, headers=H).json()
    task_id = _task_id(_send(client, conv["id"], "write a menu"))
    _wait_task(client, runs, task_id)
    before = client.post("/api/folders/open", json={"undone_task_id": task_id}, headers=H)
    assert before.status_code == 404
    assert client.get(f"/api/tasks/{task_id}/changes").json()["taken_away"] is False
    r = client.post(f"/api/tasks/{task_id}/revert", headers=H).json()
    assert r["restored"] == ["menu.txt"] and r["kept"] == []
    assert client.get(f"/api/tasks/{task_id}/changes").json()["taken_away"] is True
    client.post("/api/folders/open", json={"undone_task_id": task_id}, headers=H)
    assert (opened[0] / "menu.txt").read_text() == "x"


def test_the_page_can_undo_over_later_work_after_asking(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    work = tmp_path / "game"
    work.mkdir()
    client, runs, _ = client_factory(DONE, FAKE_CLAUDE_WRITES=json.dumps({"1": {"menu.txt": "x"}}))
    project = client.post(
        "/api/projects", json={"name": "game", "path": str(work)}, headers=H
    ).json()
    conv = client.post("/api/conversations", json={"project": project["id"]}, headers=H).json()
    task_id = _task_id(_send(client, conv["id"], "write a menu"))
    _wait_task(client, runs, task_id)
    (work / "menu.txt").write_text("the user's own")
    refused = client.post(f"/api/tasks/{task_id}/revert", headers=H)
    assert refused.status_code == 403 and refused.json()["type"] == "ChangedSinceError"
    assert (work / "menu.txt").read_text() == "the user's own"
    r = client.post(f"/api/tasks/{task_id}/revert", json={"overwrite": True}, headers=H)
    assert r.json()["restored"] == ["menu.txt"] and not (work / "menu.txt").exists()


def test_a_computer_that_slept_does_not_lose_the_running_task(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    tmp_path: Path,
) -> None:
    gate = tmp_path / "gate"
    client, runs, ctx = client_factory(DONE, FAKE_CLAUDE_GATE=str(gate))
    conv = client.post("/api/conversations", json={}, headers=H).json()
    task_id = _task_id(_send(client, conv["id"], "write a menu"))
    deadline = time.time() + 20
    while not ctx.tasks.has_event(task_id, "session.started"):
        assert time.time() < deadline
        time.sleep(0.05)
    # Awake again: the lease ran out during the sleep and is not renewed yet.
    with ctx.db.transaction() as conn:
        conn.execute(
            "UPDATE tasks SET lease_expires_at = '2020-01-01T00:00:00.000+00:00' WHERE id = ?",
            (task_id,),
        )
    assert ctx.tasks.recover_interrupted(crashed_only=True) == []
    gate.write_text("go")
    assert _wait_task(client, runs, task_id)["task"]["state"] == "completed"


def test_a_queued_request_that_cannot_start_says_so_under_itself(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    gate = tmp_path / "gate"
    client, runs, ctx = client_factory(DONE, FAKE_CLAUDE_GATE=str(gate))
    conv = client.post("/api/conversations", json={}, headers=H).json()
    first = _task_id(_send(client, conv["id"], "first"))
    second = _task_id(_send(client, conv["id"], "second"))
    build = ctx.chat.context.build

    def broken(text: str, **options: object) -> object:
        if text == "second":
            raise PermissionError(13, "Permission denied")
        return build(text, **options)

    monkeypatch.setattr(ctx.chat.context, "build", broken)
    gate.write_text("go")
    _wait_task(client, runs, first)
    deadline = time.time() + 20
    while ctx.tasks.get(second).state != TaskState.FAILED:
        assert time.time() < deadline
        time.sleep(0.05)
    runs.wait(first, 20)
    messages = _open(client, conv["id"])["messages"]
    said = [(m["task_id"], m["content"]) for m in messages if "could not run" in m["content"]]  # type: ignore[attr-defined]
    assert [t for t, _ in said] == [second] and "Permission denied" in said[0][1]


def test_a_process_id_that_went_to_another_program_does_not_hide_a_crash(home: Path) -> None:
    ctx = initialize(home)[0]
    task = ctx.tasks.submit("x")
    ctx.tasks.transition(task.id, TaskState.PLANNING)
    ctx.tasks.transition(task.id, TaskState.EXECUTING)
    with ctx.db.transaction() as conn:
        tasks_repo.acquire_lease(
            conn, task.id, default_lease_owner(), "2020-01-01T00:00:00.000+00:00"
        )
    for _ in range(SILENT_LOOKS):  # it may only have slept
        assert ctx.tasks.recover_interrupted(crashed_only=True) == []
    assert [t.id for t in ctx.tasks.recover_interrupted(crashed_only=True)] == [task.id]
