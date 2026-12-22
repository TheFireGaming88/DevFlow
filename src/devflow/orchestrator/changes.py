"""What a task changed in the project, and putting it back (spec Phase 5: changes
are reviewable and reversible).

Around every execution call DevFlow records a snapshot of the folder it runs in. In a
git work tree that is a git tree object of all tracked and untracked files (ignored ones
excepted), made through a temporary index so the user's index, HEAD and files stay as
they are; elsewhere it is DevFlow's own copy of the files (``vcs/folder.py``). The
first snapshot before the task's first call and the last one after its last call
bound what the task changed. Reverting writes the "before" version of exactly those
files back, and refuses when any of them changed again since the task ended, so
later work is never overwritten without ``force``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from devflow.core.logging_setup import get_logger
from devflow.errors import (
    DevFlowError,
    GitError,
    NotFoundError,
    PolicyError,
    RuntimeUnavailableError,
)
from devflow.orchestrator.task_service import ACTIVE_STATES, TaskService
from devflow.vcs.folder import FolderSnapshots
from devflow.vcs.git import FileChange, GitRepo

log = get_logger("changes")

SNAPSHOT_EVENT = "workspace.snapshot"
REVERTED_EVENT = "workspace.reverted"
MAX_PATCH_BYTES = 200_000
STORE = "undo"  # under the DevFlow home: the copies of folders without git

WorkTree = GitRepo | FolderSnapshots


@dataclass(frozen=True)
class TaskChanges:
    repo_root: str
    before: str
    after: str
    files: list[FileChange]
    stat: str
    reverted: bool
    repo: WorkTree


def store_dir(tasks: TaskService) -> Path:
    return tasks.db.path.parent / STORE


def work_tree_of(tasks: TaskService, recorded: dict[str, str]) -> WorkTree:
    """Where a recorded snapshot was taken."""
    root = Path(recorded["repo_root"])
    if recorded.get("kind") == "folder":
        return FolderSnapshots(root, store_dir(tasks))
    return GitRepo(root)


def _open(tasks: TaskService, cwd: Path) -> tuple[WorkTree, str]:
    try:
        return GitRepo(cwd), "git"
    except (GitError, RuntimeUnavailableError):  # no git here, or no git at all
        return FolderSnapshots(cwd, store_dir(tasks)), "folder"


def snapshot(tasks: TaskService, task_id: str, cwd: Path | None, phase: str) -> None:
    """Record the work tree before (once per task) or after an execution call."""
    if cwd is None:
        return
    events = [e for e in tasks.events(task_id) if e.kind == SNAPSHOT_EVENT]
    if phase == "before" and any(e.payload.get("phase") == "before" for e in events):
        return
    first = next((e.payload for e in events if e.payload.get("phase") == "before"), None)
    if first is not None and first.get("skipped"):
        return  # nothing to compare with
    try:
        if first is None:
            repo, kind = _open(tasks, cwd)
        else:  # as it was opened then: the task may have run ``git init`` meanwhile
            repo, kind = work_tree_of(tasks, first), first.get("kind", "git")
        tree = repo.snapshot_tree()
        payload = {
            "phase": phase,
            "kind": kind,
            "repo_root": str(repo.toplevel()),
            "tree": tree,
            "head": repo.head(),
        }
    except (GitError, RuntimeUnavailableError, OSError) as exc:
        if phase == "before" and not events:
            tasks.add_event(task_id, SNAPSHOT_EVENT, {"phase": "before", "skipped": str(exc)})
        log.debug("no workspace snapshot for %s: %s", task_id, exc)
        return
    tasks.add_event(task_id, SNAPSHOT_EVENT, payload)


def _bounds(tasks: TaskService, task_id: str) -> tuple[dict[str, str], dict[str, str]]:
    events = [e.payload for e in tasks.events(task_id) if e.kind == SNAPSHOT_EVENT]
    before = next((p for p in events if p.get("phase") == "before"), None)
    if before is None:
        raise NotFoundError(f"task {task_id} has no workspace snapshot (it did not run yet)")
    if before.get("skipped"):
        raise NotFoundError(f"the changes of task {task_id} were not recorded: {before['skipped']}")
    after = next((p for p in reversed(events) if p.get("phase") == "after"), None)
    if after is None:
        raise NotFoundError(f"task {task_id} has not finished a run yet")
    return before, after


def task_changes(tasks: TaskService, task_id: str) -> TaskChanges:
    before, after = _bounds(tasks, task_id)
    repo = work_tree_of(tasks, before)
    return TaskChanges(
        repo_root=before["repo_root"],
        before=before["tree"],
        after=after["tree"],
        files=repo.tree_changes(before["tree"], after["tree"]),
        stat=repo.tree_stat(before["tree"], after["tree"]),
        reverted=tasks.has_event(task_id, REVERTED_EVENT),
        repo=repo,
    )


def task_patch(tasks: TaskService, task_id: str) -> tuple[str, bool]:
    before, after = _bounds(tasks, task_id)
    repo = work_tree_of(tasks, before)
    return repo.tree_patch(before["tree"], after["tree"], max_bytes=MAX_PATCH_BYTES)


def revert_task(tasks: TaskService, task_id: str, *, force: bool = False) -> list[str]:
    """Write back the files the task changed, as they were before it ran."""
    task = tasks.get(task_id)
    if task.state in ACTIVE_STATES:
        raise PolicyError(f"task {task_id} is {task.state.value}; cancel it or let it finish first")
    changes = task_changes(tasks, task_id)
    if changes.reverted and not force:
        raise PolicyError(f"task {task_id} was already reverted")
    if not changes.files:
        return []
    busy = [t for t in tasks.running_in(changes.repo_root) if t != task_id]
    if busy and not force:
        raise PolicyError(f"task {busy[0]} is working in this folder; undo when it is done")
    repo = changes.repo
    now = repo.snapshot_tree()
    paths = [f.path for f in changes.files]
    # A file that is as it was before the task needs nothing: a temporary one that is gone,
    # or one an undo that stopped half way has put back.
    different = {f.path for f in repo.tree_changes(changes.before, now, paths)}
    drift = [f for f in repo.tree_changes(changes.after, now, paths) if f.path in different]
    if drift and not force:
        listed = ", ".join(f.path for f in drift[:10])
        raise PolicyError(
            f"these files changed again after the task: {listed}. Undoing would lose that work"
        )
    try:
        restored = repo.restore(changes.before, [f for f in changes.files if f.path in different])
    except DevFlowError:
        raise
    except OSError as exc:
        raise GitError(
            f"not every file could be put back: {exc}. Close the programs that use them, "
            "then undo again"
        ) from exc
    tasks.add_event(
        task_id,
        REVERTED_EVENT,
        {"files": restored[:200], "forced": bool(drift) and force, "count": len(restored)},
    )
    return restored
