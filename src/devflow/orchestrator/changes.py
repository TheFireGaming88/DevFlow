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

A snapshot does not see everything: git leaves ignored files out, and a folder may not
have been readable. So the first one comes with notes (``vcs/notes.py``), a file that is
new in the second snapshot is removed only when it was not there before the task, and one
that is missing from a snapshot is looked for on disk before anything is written there.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.core.processes import never
from devflow.errors import (
    ChangedSinceError,
    DevFlowError,
    GitError,
    NotFoundError,
    PolicyError,
    RuntimeUnavailableError,
)
from devflow.orchestrator.task_service import ACTIVE_STATES, TaskService
from devflow.runtimes.base import CancelToken
from devflow.vcs import notes as notes_of
from devflow.vcs.files import Entry, is_link, link_above, made_at, older_than
from devflow.vcs.folder import TAKEN, FolderSnapshots
from devflow.vcs.git import FileChange, GitRepo
from devflow.vcs.notes import Notes

log = get_logger("changes")

SNAPSHOT_EVENT = "workspace.snapshot"
COPYING_EVENT = "workspace.copying"  # the snapshot takes long enough to say so
REVERTED_EVENT = "workspace.reverted"
# The undo is a help; the work must not wait for it. A folder that takes longer has none.
COPY_SECONDS = 60.0
STOPPED_COPY_SECONDS = 10.0  # after a stop, which the user is waiting for
SLOW_SECONDS = 2.0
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
    taken: float = 0.0  # when the first snapshot was begun
    ended: float = 0.0  # when the last one was begun
    noted: bool = False  # there were notes with the first one
    kept: list[str] = field(default_factory=list)  # what the undo left in place
    taken_away: Path | None = None  # the folder with what the undo removed and replaced


@dataclass(frozen=True)
class Undone:
    restored: list[str]
    kept: list[str]  # left in place: there before the task, not readable, or a repository


def store_dir(tasks: TaskService) -> Path:
    return tasks.db.path.parent / STORE


def work_tree_of(
    tasks: TaskService, recorded: dict[str, str], stopped: Callable[[], bool] = never
) -> WorkTree:
    """Where a recorded snapshot was taken."""
    root = Path(recorded["repo_root"])
    if recorded.get("kind") == "folder":
        return FolderSnapshots(root, store_dir(tasks), stopped=stopped)
    return GitRepo(root, stopped=stopped)


def _open(tasks: TaskService, cwd: Path, stopped: Callable[[], bool]) -> tuple[WorkTree, str]:
    try:
        return GitRepo(cwd, stopped=stopped), "git"
    except (GitError, RuntimeUnavailableError):  # no git here, or no git at all
        return FolderSnapshots(cwd, store_dir(tasks), stopped=stopped), "folder"


def snapshot(
    tasks: TaskService,
    task_id: str,
    cwd: Path | None,
    phase: str,
    cancel: CancelToken | None = None,
) -> None:
    """Record the work tree before (once per task) or after an execution call.

    The copy is made on a thread of its own, because nothing else is sure to come back: a
    file can be on a drive that does not answer, git can wait for a program of its own. The
    task goes on without it when it takes too long or the user stops the task."""
    if cwd is None:
        return
    events = [e for e in tasks.events(task_id) if e.kind == SNAPSHOT_EVENT]
    if phase == "before" and any(e.payload.get("phase") == "before" for e in events):
        return
    first = next((e.payload for e in events if e.payload.get("phase") == "before"), None)
    if first is not None and first.get("skipped"):
        return  # nothing to compare with
    given_up = threading.Event()
    made: list[dict[str, Any]] = []
    failed: list[str] = []

    def take() -> None:
        taken = time.time()
        try:
            if first is None:
                repo, kind = _open(tasks, cwd, given_up.is_set)
            else:  # as it was opened then: the task may have run ``git init`` meanwhile
                repo = work_tree_of(tasks, first, given_up.is_set)
                kind = first.get("kind", "git")
            tree = repo.snapshot_tree()
            if first is None:
                noted = notes_of.take(repo.toplevel(), repo.entries(tree), repo.ignored())
                notes_of.save(store_dir(tasks), task_id, noted)
            made.append(
                {
                    "phase": phase,
                    "kind": kind,
                    "repo_root": str(repo.toplevel()),
                    "tree": tree,
                    "head": repo.head(),
                    "taken": taken,
                    "noted": first is None,
                }
            )
        except (GitError, RuntimeUnavailableError, OSError) as exc:
            failed.append(str(exc))
        except Exception as exc:  # also then the work goes on, without an undo
            log.exception("the files of %s could not be copied", task_id)
            failed.append(repr(exc))

    begun = time.monotonic()
    stopped = cancel is not None and cancel.cancelled  # what it changed is still recorded
    limit = STOPPED_COPY_SECONDS if stopped else COPY_SECONDS
    worker = threading.Thread(target=take, name="devflow-copy", daemon=True)
    worker.start()
    told = False
    while worker.is_alive():
        worker.join(0.1)
        waited = time.monotonic() - begun
        if waited > limit and worker.is_alive():
            failed.append(f"copying them took longer than {waited:.0f} seconds")
            break
        if cancel is not None and cancel.cancelled and not stopped:
            if phase == "before":
                failed.append("the task was stopped before they were copied")
                break
            stopped, limit = True, min(limit, waited + STOPPED_COPY_SECONDS)
        if waited > SLOW_SECONDS and not told:
            told = True
            tasks.add_event(task_id, COPYING_EVENT, {"phase": phase, "limit": round(limit)})
    given_up.set()
    log.info(
        "task %s: files copied %s in %.1f s%s",
        *(task_id, phase, time.monotonic() - begun),
        f" (no copy: {failed[0]})" if failed else "",
    )
    if not failed:
        tasks.add_event(task_id, SNAPSHOT_EVENT, made[0])
    elif phase == "before" and events:
        log.debug("the first copy of %s stays", task_id)
    else:
        tasks.add_event(task_id, SNAPSHOT_EVENT, {"phase": phase, "skipped": failed[0]})


def _bounds(tasks: TaskService, task_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    events = [
        {"taken": datetime.fromisoformat(e.created_at).timestamp(), **e.payload}
        for e in tasks.events(task_id)
        if e.kind == SNAPSHOT_EVENT
    ]
    before = next((p for p in events if p.get("phase") == "before"), None)
    if before is None:
        raise NotFoundError(f"task {task_id} has no workspace snapshot (it did not run yet)")
    if before.get("skipped"):
        raise NotFoundError(f"the changes of task {task_id} were not recorded: {before['skipped']}")
    after = next((p for p in reversed(events) if p.get("phase") == "after"), None)
    if after is None:
        raise NotFoundError(f"task {task_id} has not finished a run yet")
    if after.get("skipped"):
        raise NotFoundError(f"the changes of task {task_id} were not recorded: {after['skipped']}")
    return before, after


def task_changes(tasks: TaskService, task_id: str) -> TaskChanges:
    before, after = _bounds(tasks, task_id)
    repo = work_tree_of(tasks, before)
    undone = [e.payload for e in tasks.events(task_id) if e.kind == REVERTED_EVENT]
    return TaskChanges(
        repo_root=before["repo_root"],
        before=before["tree"],
        after=after["tree"],
        files=repo.tree_changes(before["tree"], after["tree"]),
        stat=repo.tree_stat(before["tree"], after["tree"]),
        reverted=bool(undone),
        repo=repo,
        taken=float(before["taken"]),
        ended=float(after["taken"]),
        noted=bool(before.get("noted")),
        kept=list(undone[-1].get("kept", [])) if undone else [],
        taken_away=_taken_away(tasks, undone),
    )


def _taken_away(tasks: TaskService, undone: list[dict[str, Any]]) -> Path | None:
    for payload in reversed(undone):
        name = str(payload.get("taken_away") or "")
        folder = store_dir(tasks) / TAKEN / name
        if name and folder.is_dir():
            return folder
    return None


def task_patch(tasks: TaskService, task_id: str) -> tuple[str, bool]:
    before, after = _bounds(tasks, task_id)
    repo = work_tree_of(tasks, before)
    return repo.tree_patch(before["tree"], after["tree"], max_bytes=MAX_PATCH_BYTES)


def revert_task(
    tasks: TaskService, task_id: str, *, force: bool = False, overwrite: bool = False
) -> Undone:
    """Write back the files the task changed, as they were before it ran.

    ``overwrite``: also those that changed again after it. ``force``: that, and also while
    another task works there or when it was undone before."""
    task = tasks.get(task_id)
    if task.state in ACTIVE_STATES:
        raise PolicyError(f"task {task_id} is {task.state.value}; cancel it or let it finish first")
    changes = task_changes(tasks, task_id)
    if changes.reverted and not force:
        raise PolicyError(f"task {task_id} was already reverted")
    if not changes.files:
        return Undone([], [])
    with tasks.hold_folder(task_id, changes.repo_root, force=force):
        return _undo(tasks, task_id, changes, overwrite=force or overwrite)


def _undo(tasks: TaskService, task_id: str, changes: TaskChanges, *, overwrite: bool) -> Undone:
    repo = changes.repo
    notes = notes_of.load(store_dir(tasks), task_id)
    if notes is None:
        if changes.noted:  # without them it would be a guess whose a file is
            raise GitError("DevFlow no longer has a copy of the files before the task")
        notes = Notes()
    plan = _plan(changes, repo.entries(repo.snapshot_tree()), notes)
    if plan.drift and not overwrite:
        raise ChangedSinceError(
            f"these files changed again after the task: {', '.join(plan.drift[:10])}. "
            "Undoing would lose that work"
        )
    aside = _new_folder(store_dir(tasks) / TAKEN, task_id)
    try:
        restored = repo.restore(changes.before, plan.undo, aside, notes)
    except DevFlowError:
        raise
    except OSError as exc:
        raise GitError(
            f"not every file could be put back: {exc}. Close the programs that use them, "
            "then undo again"
        ) from exc
    finally:
        with contextlib.suppress(OSError):  # it held nothing
            aside.rmdir()
    tasks.add_event(
        task_id,
        REVERTED_EVENT,
        {
            "files": restored[:200],
            "forced": bool(plan.drift),
            "count": len(restored),
            "kept": plan.kept[:200],
            "taken_away": aside.name,
        },
    )
    return Undone(restored, plan.kept)


def _new_folder(where: Path, name: str) -> Path:
    where.mkdir(parents=True, exist_ok=True)
    for n in range(1, 1000):
        folder = where / (name if n == 1 else f"{name}-{n}")
        try:
            folder.mkdir()
        except FileExistsError:
            if not any(folder.iterdir()):
                return folder
            continue
        return folder
    raise GitError(f"there are too many folders in {where}")


@dataclass
class _Plan:
    undo: list[FileChange] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    drift: list[str] = field(default_factory=list)


def _plan(changes: TaskChanges, current: dict[str, Entry], notes: Notes) -> _Plan:
    """What to do with each changed file, from the snapshots and from what is on disk."""
    repo = changes.repo
    top = repo.toplevel()
    old, new = repo.entries(changes.before), repo.entries(changes.after)
    added = {f.path for f in changes.files if f.path not in old}
    deleted = [f.path for f in changes.files if f.path not in new and f.path in old]
    moved = {old[p].identity for p in deleted}
    renamed = _renamed(top, added, [notes.mark(p) for p in deleted])
    repositories = tuple(f"{p}/" for p, e in old.items() if e.kind == "repo")
    other_case = {p.casefold(): p for p in deleted}
    listed = {p.casefold(): p for p in current}
    plan = _Plan(kept=[f"{p}/" for p in repo.unread(changes.before, changes.after)])

    def there_before(path: str, made: Entry | None) -> bool:
        if notes.was_ignored(path) or path.startswith(repositories):
            return True
        if not older_than(top / path, changes.taken):
            return False
        # Made earlier, but not here: it came from another folder and may be the only copy,
        # unless the task moved or renamed one that comes back.
        return not (
            (made is not None and made.identity in moved)
            or path in renamed
            or _one_file(top, path, other_case.get(path.casefold()))
        )

    for change in changes.files:
        path = change.path
        was, made, now = old.get(path), new.get(path), current.get(path)
        if any(e is not None and e.kind == "repo" for e in (was, made)):
            plan.kept.append(path)  # a git repository of its own: only its owner can say
            continue
        unlisted = now is None and _is_file_or_link(top / path)
        if unlisted:  # git ignores it now, or it is reached by another name
            link = link_above(top, path)
            twin = listed.get(path.casefold())
            if link in added or (twin in added and _one_file(top, path, twin)):
                unlisted = False  # what the task made in its place, which goes first
        if repo.on_disk(path, was) if unlisted else _same(now, was):
            continue  # one that is gone again, or that an undo that stopped has put back
        if was is None and there_before(path, made):
            plan.kept.append(path)
            continue
        if unlisted and made is None:  # the last snapshot could not see it either
            if _changed(top / path) > changes.ended:
                plan.drift.append(path)
        elif not (repo.on_disk(path, made) if unlisted else _same(now, made)):
            plan.drift.append(path)
        plan.undo.append(change)
    return plan


def _is_file_or_link(path: Path) -> bool:
    return os.path.lexists(path) and (is_link(path) or not path.is_dir())


def _renamed(top: Path, added: set[str], deleted: list[tuple[int, int]]) -> set[str]:
    """The added files that are deleted ones under a new name, maybe changed since.

    A program that saves through a new file gives it another number, but Windows then keeps
    the time the old one was made. Files made together share that time, so the ones with the
    right number go first, and each deleted file is found once."""
    marks = {}
    for path in sorted(added):
        with contextlib.suppress(OSError):
            info = (top / path).lstat()
            marks[path] = (made_at(info), info.st_ino)
    exact = Counter(m for m in deleted if m[0])
    times = Counter(m[0] for m in deleted if m[0])
    found = set()
    for path, mark in marks.items():
        if exact[mark] > 0:
            exact[mark] -= 1
            times[mark[0]] -= 1
            found.add(path)
    for path, (made, _) in marks.items():
        if path not in found and times[made] > 0:
            times[made] -= 1
            found.add(path)
    return found


def _changed(path: Path) -> float:
    """When a file last changed. One copied here from a backup keeps its old date, so the
    other time counts, too: of its last change of any kind, on Windows of its making."""
    try:
        info = path.lstat()
    except OSError:
        return 0.0
    return max(info.st_mtime, info.st_ctime)


def _same(a: Entry | None, b: Entry | None) -> bool:
    return a is b if a is None or b is None else a.same_as(b)


def _one_file(top: Path, path: str, other: str | None) -> bool:
    """Whether two names that differ in case are one file, as on Windows."""
    if other is None:
        return False
    try:
        return os.path.samestat((top / path).lstat(), (top / other).lstat())
    except OSError:
        return False
