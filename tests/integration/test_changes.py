"""What a task changed in a git work tree, and reverting it (Phase 5: reviewable and
reversible changes)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.errors import GitError
from devflow.orchestrator.changes import SNAPSHOT_EVENT, revert_task, snapshot, task_changes
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_web import client_factory  # noqa: F401
from tests.integration.test_workflow_runner import structured


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _repo(root: Path) -> Path:
    root.mkdir()
    _git(root, "init", "-q")
    (root / "existing.txt").write_text("old\n")
    (root / ".gitignore").write_text("ignored.log\n")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "init")
    (root / "notes.txt").write_text("mine, untracked\n")  # the user's own, not committed
    (root / "ignored.log").write_text("noise\n")
    return root


def _run_task(capsys: pytest.CaptureFixture[str], work: Path) -> str:
    code, out, err = run(capsys, "run", "edit files", "--cwd", str(work))
    assert code == 0, out + err
    return out.split("task      ")[1].split()[0]


def test_changes_are_listed_and_reverted_without_touching_the_index(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
    home: Path,
) -> None:
    work = _repo(tmp_path / "work")
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    writes = {"1": {"ok.txt": "new file\n", "existing.txt": "changed\n", "ignored.log": "x\n"}}
    _use(monkeypatch, configured, good, FAKE_CLAUDE_WRITES=json.dumps(writes))
    status_before = _git(work, "status", "--porcelain")
    task_id = _run_task(capsys, work)

    assert _git(work, "diff", "--cached", "--name-only") == ""  # index untouched
    assert _git(work, "rev-list", "--count", "HEAD").strip() == "1"  # no commits
    code, out, err = run(capsys, "task", "changes", task_id, "--json")
    assert code == 0, err
    data = json.loads(out)
    assert data["files"] == [
        {"status": "M", "path": "existing.txt"},
        {"status": "A", "path": "ok.txt"},
    ]  # the user's untracked notes and ignored files are not the task's changes
    code, out, _ = run(capsys, "task", "changes", task_id, "--patch")
    assert "2 files changed" in out and "-old" in out and "+changed" in out

    code, out, err = run(capsys, "task", "revert", task_id)
    assert code == 0, err
    assert "restored 2 file(s)" in out
    assert not (work / "ok.txt").exists()
    assert (work / "existing.txt").read_text() == "old\n"
    assert (work / "notes.txt").read_text() == "mine, untracked\n"
    assert _git(work, "status", "--porcelain") == status_before
    code, _, err = run(capsys, "task", "revert", task_id)
    assert code != 0 and "already reverted" in err
    code, out, _ = run(capsys, "task", "changes", task_id)
    assert "(reverted since)" in out

    ctx = initialize(home)[0]
    phases = [e.payload["phase"] for e in ctx.tasks.events(task_id) if e.kind == SNAPSHOT_EVENT]
    assert phases == ["before", "after"]


def test_revert_refuses_to_overwrite_later_edits(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    work = _repo(tmp_path / "work")
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    _use(monkeypatch, configured, good, FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "a\n"}}))
    task_id = _run_task(capsys, work)
    (work / "ok.txt").write_text("edited by me afterwards\n")
    code, _, err = run(capsys, "task", "revert", task_id)
    assert code != 0 and "changed again after the task" in err and "ok.txt" in err
    assert (work / "ok.txt").read_text() == "edited by me afterwards\n"
    code, _, err = run(capsys, "task", "revert", task_id, "--force")
    assert code == 0, err
    assert not (work / "ok.txt").exists()


def test_a_folder_without_git_can_be_put_back_too(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    work = tmp_path / "plain"
    work.mkdir()
    (work / "existing.txt").write_text("old\n")
    (work / "mine.txt").write_text("untouched\n")
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    writes = {"1": {"ok.txt": "new file\n", "existing.txt": "changed\n"}}
    _use(monkeypatch, configured, good, FAKE_CLAUDE_WRITES=json.dumps(writes))
    task_id = _run_task(capsys, work)
    code, out, err = run(capsys, "task", "changes", task_id, "--patch")
    assert code == 0, err
    assert "2 files changed" in out and "-old" in out and "+changed" in out
    assert "mine.txt" not in out

    (work / "ok.txt").write_text("edited by me afterwards\n")
    code, _, err = run(capsys, "task", "revert", task_id)
    assert code != 0 and "changed again after the task: ok.txt" in err
    assert (work / "existing.txt").read_text() == "changed\n"  # nothing half done
    (work / "ok.txt").write_text("new file\n")
    code, out, err = run(capsys, "task", "revert", task_id)
    assert code == 0, err
    assert sorted(p.name for p in work.iterdir()) == ["existing.txt", "mine.txt"]
    assert (work / "existing.txt").read_text() == "old\n"


def test_a_folder_too_big_to_follow_says_so(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("devflow.vcs.folder.MAX_FILES", 2)
    work = tmp_path / "plain"
    work.mkdir()
    for name in "abc":
        (work / name).write_text(name)
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    _use(monkeypatch, configured, good)
    task_id = _run_task(capsys, work)
    code, _, err = run(capsys, "task", "changes", task_id)
    assert code != 0 and "were not recorded: the folder holds more than 2 files" in err


def test_api_changes_and_revert(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    from tests.integration.test_web import H, _wait_task

    work = _repo(tmp_path / "work")
    good = structured(tmp_path, "structured_success.jsonl", "good.jsonl", GOOD)
    client, runs, _ = client_factory(good, FAKE_CLAUDE_WRITES=json.dumps({"1": {"ok.txt": "a\n"}}))
    made = client.post("/api/projects", json={"name": "w", "path": str(work)}, headers=H).json()
    conv = client.post("/api/conversations", json={"project": made["id"]}, headers=H).json()
    r = client.post(f"/api/conversations/{conv['id']}/messages", json={"text": "x"}, headers=H)
    assert r.status_code == 202, r.json()
    task_id = r.json()["task"]["id"]
    _wait_task(client, runs, task_id)
    changes = client.get(f"/api/tasks/{task_id}/changes").json()
    assert changes["files"] == [{"status": "A", "path": "ok.txt"}]
    assert "+a" in changes["patch"] and changes["patch_cut"] is False
    reverted = client.post(f"/api/tasks/{task_id}/revert", json={}, headers=H)
    assert reverted.status_code == 200 and reverted.json()["restored"] == ["ok.txt"]
    again = client.post(f"/api/tasks/{task_id}/revert", json={}, headers=H)
    assert again.status_code == 403 and "already reverted" in again.json()["error"]


def test_workflow_changes_span_every_call_of_the_task(
    home: Path, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    from devflow.domain.enums import TaskState
    from devflow.orchestrator.changes import task_changes
    from tests.integration.test_workflow_runner import CHECK, FIX, RUN, Env, flow

    work = _repo(tmp_path / "work")
    env = Env(home, fake_claude, tmp_path)
    writes = {"1": {"first.txt": "1\n"}, "2": {"ok.txt": "ok"}}  # the fix round adds ok.txt
    env.use(FAKE_CLAUDE_WRITES=json.dumps(writes))
    env.register(flow(RUN, CHECK, {**FIX, "prompt": "Make the check pass."}))
    summary = env.start()

    assert summary.task.state == TaskState.COMPLETED
    assert len(env.fake.calls()) == 2
    phases = [
        e.payload["phase"]
        for e in env.ctx.tasks.events(summary.task.id)
        if e.kind == SNAPSHOT_EVENT
    ]
    assert phases == ["before", "after", "after"]  # one "before" per task
    changes = task_changes(env.ctx.tasks, summary.task.id)
    assert [(f.status, f.path) for f in changes.files] == [("A", "first.txt"), ("A", "ok.txt")]
    assert Path(changes.repo_root) == work.resolve()


def test_a_revert_keeps_windows_line_endings(tmp_path: Path) -> None:
    """With core.autocrlf the work tree has CRLF and the repository LF."""
    from devflow.vcs.git import GitRepo

    work = _repo(tmp_path / "work")
    _git(work, "config", "core.autocrlf", "true")
    (work / "existing.txt").write_bytes(b"one\r\ntwo\r\n")
    _git(work, "commit", "-q", "-a", "-m", "crlf")
    before = _git(work, "status", "--porcelain")
    repo = GitRepo(work)
    first = repo.snapshot_tree()
    (work / "existing.txt").write_bytes(b"changed\r\n")
    second = repo.snapshot_tree()
    assert repo.restore(first, repo.tree_changes(first, second)) == ["existing.txt"]
    assert (work / "existing.txt").read_bytes() == b"one\r\ntwo\r\n"
    assert _git(work, "status", "--porcelain") == before


@pytest.mark.parametrize("git", [False, True])
def test_an_undo_that_stopped_half_way_can_be_finished(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git: bool
) -> None:
    ctx = initialize(home)[0]
    work = _repo(tmp_path / "work") if git else tmp_path / "work"
    work.mkdir(exist_ok=True)
    for name in ("a.lua", "b.lua"):
        (work / name).write_text("old\n")
    task = ctx.tasks.submit("change both")
    snapshot(ctx.tasks, task.id, work, "before")
    for name in ("a.lua", "b.lua", "place.lock"):
        (work / name).write_text("new\n")
    snapshot(ctx.tasks, task.id, work, "after")
    ctx.tasks.cancel(task.id)
    (work / "place.lock").unlink()  # a program's temporary file, gone by itself

    write = Path.write_bytes

    def held(self: Path, data: bytes) -> int:
        if self.name == "b.lua":
            raise OSError(5, "used by another program")
        return write(self, data)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "write_bytes", held)
        with pytest.raises(GitError, match="not every file could be put back"):
            revert_task(ctx.tasks, task.id)
    assert (work / "a.lua").read_text() == "old\n" and (work / "b.lua").read_text() == "new\n"
    assert revert_task(ctx.tasks, task.id) == ["b.lua"]
    assert (work / "b.lua").read_text() == "old\n"


def test_a_task_that_makes_a_repository_can_be_undone(home: Path, tmp_path: Path) -> None:
    ctx = initialize(home)[0]
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.lua").write_text("old\n")
    task = ctx.tasks.submit("put this under git")
    snapshot(ctx.tasks, task.id, work, "before")
    _git(work, "init", "-q")
    (work / "a.lua").write_text("new\n")
    snapshot(ctx.tasks, task.id, work, "after")
    ctx.tasks.cancel(task.id)
    assert [f.path for f in task_changes(ctx.tasks, task.id).files] == ["a.lua"]
    revert_task(ctx.tasks, task.id)
    assert (work / "a.lua").read_text() == "old\n"
