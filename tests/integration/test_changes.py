"""What a task changed in a git work tree, and reverting it (Phase 5: reviewable and
reversible changes)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.errors import (
    BusyError,
    ChangedSinceError,
    GitError,
    InvalidTransitionError,
    PolicyError,
)
from devflow.orchestrator import changes
from devflow.orchestrator.changes import (
    SNAPSHOT_EVENT,
    TaskChanges,
    Undone,
    revert_task,
    snapshot,
    store_dir,
    task_changes,
)
from devflow.vcs import files, notes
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
    assert repo.restore(first, repo.tree_changes(first, second), tmp_path / "aside") == [
        "existing.txt"
    ]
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

    replace = os.replace

    def held(part: Path, path: Path) -> None:
        if path.name == "b.lua":
            raise OSError(5, "used by another program")
        replace(part, path)

    with monkeypatch.context() as patch:
        patch.setattr(files.os, "replace", held)
        with pytest.raises(GitError, match="not every file could be put back"):
            revert_task(ctx.tasks, task.id)
    assert (work / "a.lua").read_text() == "old\n" and (work / "b.lua").read_text() == "new\n"
    assert revert_task(ctx.tasks, task.id) == Undone(["b.lua"], [])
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


# --- what an undo must never do ----------------------------------------------------------


class _Work:
    """A folder, and a task that changes it between ``start`` and ``end``."""

    def __init__(self, home: Path, work: Path, *, git: bool) -> None:
        self.tasks = initialize(home)[0].tasks
        self.work = work
        work.mkdir()
        if git:
            _git(work, "init", "-q")

    def write(self, name: str, text: str) -> Path:
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def start(self) -> None:
        time.sleep(0.05)  # what is there now is older than the task
        self.id = self.tasks.submit("work").id
        snapshot(self.tasks, self.id, self.work, "before")
        time.sleep(0.05)

    def end(self) -> list[tuple[str, str]]:
        snapshot(self.tasks, self.id, self.work, "after")
        self.tasks.cancel(self.id)
        return [(f.status, f.path) for f in task_changes(self.tasks, self.id).files]

    def undo(self) -> Undone:
        return revert_task(self.tasks, self.id)


@pytest.fixture
def work(request: pytest.FixtureRequest, home: Path, tmp_path: Path) -> Iterator[_Work]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(files, "CLOCK_SLACK", 0.0)
        yield _Work(home, tmp_path / "work", git=request.param == "git")


GIT = pytest.mark.parametrize("work", ["git"], indirect=True)
PLAIN = pytest.mark.parametrize("work", ["plain"], indirect=True)
BOTH = pytest.mark.parametrize("work", ["git", "plain"], indirect=True)


@GIT
def test_a_file_git_ignored_before_the_task_is_not_deleted(work: _Work) -> None:
    work.write(".gitignore", "*.rbxl\n")
    place = work.write("place.rbxl", "months of work")
    work.start()
    work.write(".gitignore", "")
    work.write("made.lua", "by the task")
    assert ("A", "place.rbxl") in work.end()
    done = work.undo()
    assert done.kept == ["place.rbxl"] and place.read_text() == "months of work"
    assert not (work.work / "made.lua").exists()
    assert (work.work / ".gitignore").read_text() == "*.rbxl\n"
    assert task_changes(work.tasks, work.id).kept == ["place.rbxl"]


@GIT
def test_a_repository_inside_the_project_is_left_alone(work: _Work, tmp_path: Path) -> None:
    work.write("lib/mod.lua", "a library")
    _git(work.work / "lib", "init", "-q")
    _git(work.work / "lib", "add", ".")
    _git(work.work / "lib", "commit", "-q", "-m", "one")
    work.write("lib/wip.lua", "not committed")
    work.write("z.lua", "old")
    work.start()
    (work.work / "lib" / ".git").rename(tmp_path / "gone")
    work.write("z.lua", "new")
    work.end()
    done = work.undo()
    assert done.restored == ["z.lua"] and (work.work / "z.lua").read_text() == "old"
    assert done.kept == ["lib", "lib/mod.lua", "lib/wip.lua"]
    assert (work.work / "lib" / "wip.lua").read_text() == "not committed"


@GIT
def test_later_work_in_a_file_the_task_made_git_ignore_is_not_lost(work: _Work) -> None:
    work.write(".env", "KEY=")
    work.start()
    work.write(".gitignore", ".env\n")
    assert ("D", ".env") in work.end()
    work.write(".env", "KEY=typed later")
    with pytest.raises(PolicyError, match=r"changed again after the task: \.env"):
        work.undo()
    assert (work.work / ".env").read_text() == "KEY=typed later"


@BOTH
@pytest.mark.parametrize("together", [False, True])
def test_a_file_the_task_moved_in_is_not_deleted(
    work: _Work, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, together: bool
) -> None:
    if together:  # files made in one tick of the clock have one creation time on Windows
        for module in (files, notes, changes):
            monkeypatch.setattr(module, "made_at", lambda info: 10**18)
    download = tmp_path / "wood.png"
    download.write_text("the only copy")
    work.write("a.lua", "a")
    work.start()
    download.rename(work.work / "wood.png")
    (work.work / "a.lua").rename(work.work / "b.lua")  # its own rename does go back
    work.end()
    done = work.undo()
    assert done.kept == ["wood.png"] and (work.work / "wood.png").exists()
    assert (work.work / "a.lua").read_text() == "a" and not (work.work / "b.lua").exists()


@BOTH
def test_a_name_that_differs_only_in_case(work: _Work) -> None:
    """On Windows and macOS it is the same file, elsewhere another one."""
    work.write("README.md", "old")
    work.write("door.lua", "door")
    work.start()
    (work.work / "README.md").unlink()
    (work.work / "door.lua").rename(work.work / "Door.lua")
    work.write("Door.lua", "changed too")
    work.end()
    one = (work.work / "DOOR.LUA").exists()
    later = work.write("Readme.md", "written later")
    if one:
        with pytest.raises(PolicyError, match=r"README\.md"):
            work.undo()
        assert later.read_text() == "written later"
        later.unlink()
    work.undo()
    assert (work.work / "README.md").read_text() == "old"
    assert (work.work / "door.lua").read_text() == "door"
    assert one or later.read_text() == "written later"


@BOTH
def test_a_write_that_fails_leaves_the_file_whole(
    work: _Work, monkeypatch: pytest.MonkeyPatch
) -> None:
    scene = work.write("scene.ma", "old " * 1000)
    work.start()
    scene.write_text("new")
    work.end()
    real = Path.open

    def full(self: Path, mode: str = "r", *args: object, **more: object) -> object:
        fh = real(self, mode, *args, **more)  # type: ignore[call-overload]
        if self.name.startswith(".devflow-"):
            fh.write(b"old ")
            fh.close()
            raise OSError(28, "No space left on device")
        return fh

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", full)
        with pytest.raises(GitError, match="No space left"):
            work.undo()
    assert scene.read_text() == "new"
    assert [p.name for p in work.work.iterdir() if p.name != ".git"] == ["scene.ma"]
    assert work.undo().restored == ["scene.ma"] and scene.read_text() == "old " * 1000


@BOTH
def test_nothing_is_written_through_a_link_or_over_a_folder_in_use(
    work: _Work, tmp_path: Path
) -> None:
    work.write("art/wood.png", "old")
    work.write("config", "old")
    work.write("z.lua", "old")
    work.start()
    work.write("z.lua", "new")
    (work.work / "art" / "wood.png").unlink()
    (work.work / "config").unlink()
    work.write("config/new.json", "{}")
    work.end()
    mine = work.write("config/mine.json", "the user's")
    with pytest.raises(GitError, match="Nothing was changed: move that folder away"):
        work.undo()
    assert mine.exists() and (work.work / "z.lua").read_text() == "new"
    mine.unlink()
    outside = tmp_path / "shared"
    outside.mkdir()
    (work.work / "art").rmdir()
    _link(work.work / "art", outside)
    with pytest.raises(GitError, match="art is a link to another folder now"):
        work.undo()
    assert list(outside.iterdir()) == []
    _unlink(work.work / "art")
    work.undo()
    assert (work.work / "art" / "wood.png").read_text() == "old"
    assert (work.work / "config").read_text() == "old"


def _link(link: Path, to: Path) -> None:
    if os.name == "nt":  # needs no rights, unlike a symbolic link
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(to)], check=False)
        assert done.returncode == 0
    else:
        link.symlink_to(to, target_is_directory=True)


def _unlink(link: Path) -> None:
    link.rmdir() if os.name == "nt" else link.unlink()


@PLAIN
def test_a_link_the_task_made_leads_nowhere_for_the_undo(work: _Work, tmp_path: Path) -> None:
    """A junction on Windows, where os.walk would go through it."""
    shared = tmp_path / "SharedTextures"
    shared.mkdir()
    (shared / "wood.png").write_text("the user's")
    work.write("a.lua", "old")
    work.start()
    _link(work.work / "textures", shared)
    work.write("a.lua", "new")
    changed = work.end()
    assert ("A", "textures/wood.png") not in changed
    work.undo()
    assert (shared / "wood.png").read_text() == "the user's"
    assert (work.work / "a.lua").read_text() == "old"


@PLAIN
def test_a_folder_that_could_not_be_read_is_not_taken_for_empty(
    work: _Work, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = work.write("Assets/model.fbx", "the user's")
    scan = os.scandir

    def locked(path: object) -> object:
        if str(path).endswith("Assets"):
            raise PermissionError(13, "Permission denied", str(path))
        return scan(path)  # type: ignore[call-overload]

    with monkeypatch.context() as patch:
        patch.setattr(os, "scandir", locked)
        work.start()
    work.write("made.lua", "x")
    assert work.end() == [("A", "made.lua")]
    work.undo()
    assert model.exists()


@BOTH
def test_no_task_starts_in_the_folder_during_an_undo(
    work: _Work, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.write("a.lua", "old")
    work.start()
    work.write("a.lua", "new")
    work.end()
    seen: list[list[str]] = []
    real = changes._plan

    def plan(what: TaskChanges, current: dict[str, files.Entry], noted: object) -> object:
        root = what.repo_root
        seen.append(work.tasks.running_in(root))
        other = work.tasks.submit("another").id
        owner = work.tasks.acquire_lease(other)
        with pytest.raises(BusyError):
            work.tasks.claim_slot(other, owner, root, max_parallel=3, wait_seconds=0)
        with pytest.raises(InvalidTransitionError):  # the same undo from a second window
            work.undo()
        return real(what, current, noted)

    monkeypatch.setattr(changes, "_plan", plan)
    work.undo()
    assert seen == [[work.id]] and work.tasks.running_in(str(work.work)) == []
    assert (work.work / "a.lua").read_text() == "old"


@GIT
def test_line_endings_stay_as_the_file_had_them(work: _Work) -> None:
    _git(work.work, "config", "core.autocrlf", "true")
    unix, windows = work.write("lf.sh", "one\ntwo\n"), work.write("crlf.txt", "one\r\ntwo\r\n")
    work.start()
    unix.write_bytes(b"one\nthree\n")
    windows.write_bytes(b"one\r\nthree\r\n")
    work.end()
    work.undo()
    assert unix.read_bytes() == b"one\ntwo\n" and windows.read_bytes() == b"one\r\ntwo\r\n"


@pytest.mark.skipif(os.name != "nt", reason="Windows marks files as hidden")
@PLAIN
def test_a_hidden_file_stays_hidden(work: _Work) -> None:
    secret = work.write("settings.ini", "old")
    subprocess.run(["attrib", "+h", str(secret)], check=True)
    work.start()
    with secret.open("r+b") as fh:
        fh.write(b"new")
    work.end()
    work.undo()
    assert secret.read_text() == "old"
    assert getattr(secret.stat(), "st_file_attributes", 0) & files.HIDDEN


@BOTH
def test_a_file_saved_while_the_task_ran_can_be_found_again(work: _Work) -> None:
    work.write("scene.ma", "old")
    work.start()
    work.write("maps/arena.rbxl", "saved by the user meanwhile")
    work.write("scene.ma", "saved by the user too")
    work.end()
    assert task_changes(work.tasks, work.id).taken_away is None
    work.undo()
    assert not (work.work / "maps" / "arena.rbxl").exists()
    taken = task_changes(work.tasks, work.id).taken_away
    assert taken is not None
    assert (taken / "maps" / "arena.rbxl").read_text() == "saved by the user meanwhile"
    assert (taken / "scene.ma").read_text() == "saved by the user too"


@PLAIN
def test_no_empty_folder_is_left_when_nothing_was_taken_away(work: _Work) -> None:
    work.write("a.lua", "old")
    work.start()
    (work.work / "a.lua").unlink()
    work.end()
    work.undo()
    assert (work.work / "a.lua").read_text() == "old"
    assert task_changes(work.tasks, work.id).taken_away is None


@PLAIN
def test_an_undo_works_from_one_drive_to_another(
    work: _Work, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = work.write("a.lua", "old").with_name("b.lua")
    work.start()
    made.write_text("new")
    work.end()
    replace = os.replace

    def other_drive(source: object, target: object) -> None:
        if "taken" in str(target):
            raise OSError(18, "Invalid cross-device link")
        replace(source, target)  # type: ignore[arg-type]

    monkeypatch.setattr(files.os, "replace", other_drive)
    work.undo()
    taken = task_changes(work.tasks, work.id).taken_away
    assert not made.exists() and taken and (taken / "b.lua").read_text() == "new"


# --- the second review: what the first corrections missed --------------------------------


@GIT
def test_files_in_git_lfs_come_back_whole_when_the_task_changed_the_attributes(
    work: _Work,
) -> None:
    """Git LFS keeps a small pointer in git; here a filter of the test's own does the same."""
    kept = work.work.parent / "kept"
    script = work.work.parent / "filter.py"
    script.write_text(
        "import sys, hashlib, pathlib\n"
        f"kept = pathlib.Path({str(kept)!r}); kept.mkdir(exist_ok=True)\n"
        "head = b'version https://git-lfs.github.com/spec/v1\\n'\n"
        "data = sys.stdin.buffer.read()\n"
        "if sys.argv[1] == 'clean':\n"
        "    name = hashlib.sha256(data).hexdigest(); (kept / name).write_bytes(data)\n"
        "    data = head + name.encode()\n"
        "else:\n"
        "    data = (kept / data[len(head):].decode()).read_bytes()\n"
        "sys.stdout.buffer.write(data)\n"
    )
    for name in ("clean", "smudge"):
        command = f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}" {name}'
        _git(work.work, "config", f"filter.big.{name}", command)
    work.write(".gitattributes", "*.fbx filter=big -text\n")
    model = work.write("model.fbx", "THE MODEL" * 50)
    work.start()
    work.write(".gitattributes", "# none\n")
    work.write("model.fbx", "changed by the task")
    work.end()
    if _git_version() < (2, 41):  # it reads only the attributes on disk
        with pytest.raises(GitError, match="Git LFS did not give"):
            work.undo()
        assert model.read_text() == "changed by the task"
        return
    work.undo()
    assert model.read_text() == "THE MODEL" * 50


def _git_version() -> tuple[int, ...]:
    out = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout
    return tuple(int(n) for n in out.split()[2].split(".")[:2])


@GIT
def test_a_file_that_was_there_is_kept_also_when_the_task_changed_it(
    work: _Work, tmp_path: Path
) -> None:
    work.write(".gitignore", "settings.json\ncache/\n")
    settings = work.write("settings.json", "the user's")
    cached = work.write("cache/deep/result.bin", "the user's")
    library = work.write("lib/mod.lua", "a library")
    for args in (("init", "-q"), ("add", "."), ("commit", "-qm", "i")):
        _git(library.parent, *args)
    work.start()
    work.write(".gitignore", "")
    for path in (settings, cached, library):
        path.write_text("one line more")
    (library.parent / ".git").rename(tmp_path / "gone")
    work.write("made.lua", "by the task")
    work.end()
    done = work.undo()
    assert {"settings.json", "cache/deep/result.bin", "lib/mod.lua"} <= set(done.kept)
    assert {p.read_text() for p in (settings, cached, library)} == {"one line more"}
    assert not (work.work / "made.lua").exists()


@GIT
def test_a_new_file_next_to_ignored_ones_is_still_the_tasks(work: _Work) -> None:
    work.write(".gitignore", "*.log\n")
    work.write("logs/a.log", "1")  # git calls the whole folder ignored, too
    work.start()
    made = work.write("logs/readme.md", "by the task")
    work.end()
    assert work.undo().kept == [] and not made.exists()


@BOTH
@pytest.mark.parametrize("through_a_new_file", [False, True])
def test_a_script_that_was_renamed_and_changed_goes_back(
    work: _Work, monkeypatch: pytest.MonkeyPatch, through_a_new_file: bool
) -> None:
    def save(name: str, text: str) -> None:
        if through_a_new_file:  # as Claude Code and many editors do
            work.write(f"{name}.tmp", text).replace(work.work / name)
        else:
            work.write(name, text)

    if through_a_new_file:  # Windows gives that one the creation time of the old one
        for module in (files, notes, changes):
            monkeypatch.setattr(module, "made_at", lambda info: 10**18)
    work.write("Scripts/door.lua", "door\n" * 5)
    work.write("Scripts/main.lua", "require door\n")
    work.start()
    (work.work / "Scripts").rename(work.work / "src")
    (work.work / "src" / "door.lua").rename(work.work / "src" / "gate.lua")
    save("src/gate.lua", "door\n" * 5 + "more\n")
    save("src/main.lua", "require gate\n")
    work.end()
    assert work.undo().kept == []
    left = {
        p.relative_to(work.work).as_posix()
        for p in work.work.rglob("*")
        if p.is_file() and ".git" not in p.parts
    }
    assert left == {"Scripts/door.lua", "Scripts/main.lua"}


@GIT
def test_a_file_the_task_changed_and_then_ignored_goes_back(work: _Work) -> None:
    env = work.write(".env", "KEY=\n")
    work.start()
    work.write(".gitignore", ".env\n")
    env.write_text("KEY=filled in by the task\n")
    time.sleep(0.05)
    work.end()
    assert work.undo().kept == []
    assert env.read_bytes() == b"KEY=\n"


@GIT
@pytest.mark.parametrize("backup", [False, True])
def test_a_file_the_task_ignored_and_the_user_changed_later(work: _Work, backup: bool) -> None:
    if backup and os.name == "nt":
        pytest.skip("Windows gives a file put back within 15 seconds the times of the old one")
    env = work.write(".env", "KEY=\n")
    work.start()
    work.write(".gitignore", ".env\n")
    env.write_text("KEY=filled in by the task\n")
    work.end()
    time.sleep(0.05)
    env.write_text("KEY=the user's own\n")
    if backup:  # copied from elsewhere, with its date
        os.utime(env, (time.time() - 60, time.time() - 60))
    with pytest.raises(ChangedSinceError, match=r"\.env"):
        work.undo()


@BOTH
def test_no_guessing_when_the_notes_are_gone(work: _Work) -> None:
    door = work.write("door.lua", "old")
    work.start()
    door.write_text("new")
    work.end()
    (store_dir(work.tasks) / "notes" / work.id).unlink()
    with pytest.raises(GitError, match="no longer has a copy"):
        work.undo()
    assert door.read_text() == "new"


@GIT
def test_later_work_in_a_file_that_stays_anyway_is_no_obstacle(work: _Work) -> None:
    work.write(".gitignore", "*.rbxl\n")
    place = work.write("place.rbxl", "months")
    work.start()
    work.write(".gitignore", "")
    work.end()
    place.write_text("months, and today")
    assert work.undo().kept == ["place.rbxl"]
    assert place.read_text() == "months, and today"


@BOTH
def test_names_that_begin_with_a_dash(work: _Work) -> None:
    note = work.write("- notes.txt", "old")
    work.start()
    note.write_text("new")
    work.end()
    work.undo()
    assert note.read_text() == "old"


@BOTH
def test_the_user_can_decide_to_undo_over_later_work(work: _Work) -> None:
    door = work.write("door.lua", "old")
    work.start()
    door.write_text("by the task")
    work.end()
    door.write_text("by the user, later")
    with pytest.raises(ChangedSinceError):
        work.undo()
    revert_task(work.tasks, work.id, overwrite=True)
    assert door.read_text() == "old"
    taken = task_changes(work.tasks, work.id).taken_away
    assert taken is not None and (taken / "door.lua").read_text() == "by the user, later"
    with pytest.raises(PolicyError, match="already"):
        revert_task(work.tasks, work.id, overwrite=True)


@GIT
def test_a_link_that_git_wrote_as_a_text_file_stays_one(
    work: _Work, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(work.work, "config", "core.symlinks", "false")
    work.write("AGENTS.md", "rules")
    link = work.write("CLAUDE.md", "AGENTS.md")
    _git(work.work, "add", "AGENTS.md")
    blob = _git(work.work, "hash-object", "-w", "CLAUDE.md").strip()
    _git(work.work, "update-index", "--add", "--cacheinfo", f"120000,{blob},CLAUDE.md")
    work.start()
    link.write_text("new rules")
    work.end()

    def refused(*_: object, **__: object) -> None:
        raise OSError(1314, "A required privilege is not held by the client")

    monkeypatch.setattr(files.os, "symlink", refused)
    work.undo()
    assert not link.is_symlink() and link.read_text() == "AGENTS.md"


@GIT
def test_line_endings_come_back_as_they_were(work: _Work) -> None:
    _git(work.work, "config", "core.autocrlf", "true")
    work.write(".gitattributes", "*.bat text eol=crlf\n")
    batch = work.write("run.bat", "@echo off\r\ngoto end\r\n")
    unix = work.write("run.sh", "#!/bin/sh\necho 1\n")
    windows = work.write("win.txt", "a\r\nb\r\n")
    work.start()
    batch.write_bytes(b"@echo off\n")
    unix.unlink()
    windows.write_bytes(b"a\nc\n")
    work.end()
    work.undo()
    assert batch.read_bytes() == b"@echo off\r\ngoto end\r\n"
    assert unix.read_bytes() == b"#!/bin/sh\necho 1\n"
    assert windows.read_bytes() == b"a\r\nb\r\n"


@GIT
def test_a_change_right_after_git_looked_is_seen(work: _Work) -> None:
    """The same size and time as in git's index: only the content tells."""
    _git(work.work, "config", "core.trustctime", "false")
    door = work.write("door.lua", "a")
    at = (int(time.time()) - 60) * 10**9
    os.utime(door, ns=(at, at))
    _git(work.work, "add", ".")
    os.utime(work.work / ".git" / "index", ns=(at, at))
    work.start()
    door.write_text("b")
    os.utime(door, ns=(at, at))
    assert work.end() == [("M", "door.lua")]
    work.undo()
    assert door.read_text() == "a"
