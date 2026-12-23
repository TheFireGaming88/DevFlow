"""Snapshots of a folder that is not in a git work tree, so that what a task changed there
can be shown and undone as well.

A snapshot ("tree") is a list of the folder's files with a copy of their contents, kept
under the DevFlow home. A content is stored once however many snapshots hold it, and a
file whose size and time did not change is not read again. Very large files are listed
without a copy: a change to them is seen but cannot be undone. DevFlow's own data is never
part of a snapshot. Nothing is written to the folder itself except by ``restore``.
"""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.core.processes import never
from devflow.errors import GitError, ValidationError
from devflow.vcs.files import Entry, Old, is_link, put_back
from devflow.vcs.git import FileChange
from devflow.vcs.notes import NOTES, Notes

log = get_logger("vcs.folder")

SKIP = frozenset({".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__"})
MAX_FILES = 20_000
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 500 * 1024 * 1024  # of one folder; the smallest files come first
MAX_DIFF_BYTES = 400_000  # a longer text is named, not compared line by line
KEEP_DAYS = 30.0
TAKEN = "taken"  # in the store: what an undo took away, one folder for each
# A file written this shortly before a snapshot may change again with the same time.
RACY_NS = 2_000_000_000
# Windows: a file of OneDrive and the like whose contents are not on this computer yet.
# Reading it would download it. FILE_ATTRIBUTE_OFFLINE, ..._RECALL_ON_OPEN and
# ..._RECALL_ON_DATA_ACCESS.
IN_THE_CLOUD = 0x1000 | 0x40000 | 0x400000
_TREE = re.compile(r"^folder-[0-9a-f]{64}$")


class FolderSnapshots:
    """The same view of a plain folder that ``GitRepo`` gives of a git work tree."""

    def __init__(self, root: Path, store: Path, *, stopped: Callable[[], bool] = never) -> None:
        self.root = root.resolve()
        if not self.root.is_dir():
            raise GitError(f"{root} is not a folder")
        self.store = store
        self.stopped = stopped  # asked before each file: the snapshot is not wanted any more

    def _go_on(self) -> None:
        if self.stopped():
            raise GitError("the copy of the files was stopped")

    def toplevel(self) -> Path:
        return self.root

    def head(self) -> str | None:
        return None

    # --- taking a snapshot -----------------------------------------------------------

    def snapshot_tree(self) -> str:
        """The folder as it is now; raises when it holds too many files to follow."""
        known = self._latest()
        taken = time.time_ns()
        files, unread = self._walk()
        found = sorted(files, key=lambda f: f[1].st_size)
        entries: dict[str, Entry] = {}
        stored = 0
        for path, info in found:
            if self.stopped():  # the next one goes on from here
                self._save({**known, **entries}, taken, [])
                self._go_on()
            relative = path.relative_to(self.root).as_posix()
            before = known.get(relative)
            if stat.S_ISLNK(info.st_mode):
                target = os.readlink(path).encode("utf-8", "surrogateescape")
                entries[relative] = Entry(0, info.st_mtime_ns, self._put(target), "link")
                continue
            kind = "exec" if info.st_mode & stat.S_IXUSR and os.name != "nt" else "file"
            size = info.st_size
            here = not getattr(info, "st_file_attributes", 0) & IN_THE_CLOUD
            fits = here and size <= MAX_FILE_BYTES and stored + size <= MAX_TOTAL_BYTES
            content = None
            if fits:
                stored += size
                unchanged = before is not None and (before.size, before.mtime_ns) == (
                    size,
                    info.st_mtime_ns,
                )
                if unchanged and before and before.content and self._has(before.content):
                    content = before.content
                else:
                    try:
                        info, data = _read_whole(path, info)
                    except OSError as exc:  # held by another program, or gone meanwhile
                        log.debug("no copy of %s: %s", path, exc)
                    else:
                        content = self._put(data) if data is not None else None
            entries[relative] = Entry(info.st_size, info.st_mtime_ns, content, kind)
        return self._save(entries, taken, sorted(unread))

    def _walk(self) -> tuple[list[tuple[Path, os.stat_result]], set[str]]:
        """The files, and what could not be read: that is unknown, not empty."""
        found: list[tuple[Path, os.stat_result]] = []
        unread: set[str] = set()

        def unknown(exc: OSError) -> None:
            path = Path(exc.filename or self.root)
            if path == self.root:
                raise GitError(f"the folder could not be read: {exc}") from exc
            if not isinstance(exc, FileNotFoundError):  # gone meanwhile
                unread.add(path.relative_to(self.root).as_posix())

        own = self.store.parent.resolve()  # the DevFlow home: its data must not go back
        for current, dirs, names in os.walk(self.root, onerror=unknown):
            self._go_on()
            here = Path(current)
            dirs[:] = [d for d in dirs if d not in SKIP and here / d != own]
            links = [d for d in dirs if is_link(here / d)]
            # os.walk stays out of links but not of junctions, which lead to a folder that
            # is not this one. They are no symlinks either, so they are not listed below.
            dirs[:] = [d for d in dirs if d not in links]
            for name in [*names, *links]:
                path = here / name
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                except OSError:
                    unread.add(path.relative_to(self.root).as_posix())
                    continue
                if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    found.append((path, info))
            if len(found) > MAX_FILES:
                raise GitError(f"the folder holds more than {MAX_FILES} files")
        return found, unread

    # --- the store -------------------------------------------------------------------

    def _object(self, content: str) -> Path:
        return self.store / "objects" / content[:2] / content[2:]

    def _put(self, data: bytes) -> str:
        content = hashlib.sha256(data).hexdigest()
        if not self._has(content):
            _write(self._object(content), zlib.compress(data, 1))
        return content

    def _has(self, content: str) -> bool:
        """Whether the content is stored; if so it counts as used now (see clean_up)."""
        path = self._object(content)
        try:
            if path.stat().st_size == 0:  # a power cut can leave this
                return False
            os.utime(path)
        except OSError:
            return False
        return True

    def _get(self, content: str) -> bytes:
        try:
            return zlib.decompress(self._object(content).read_bytes())
        except (OSError, zlib.error) as exc:
            raise GitError("DevFlow no longer has a copy of the files before the task") from exc

    def _save(self, entries: dict[str, Entry], taken: int, unread: list[str]) -> str:
        files = {
            path: [e.size, e.mtime_ns, e.content, e.kind] for path, e in sorted(entries.items())
        }
        # The time counts only for files that have no copy to tell them apart.
        identity = [[p, v[2] or [v[0], v[1]], v[3]] for p, v in files.items()] + unread
        tree = "folder-" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        saved = {"root": str(self.root), "taken": taken, "files": files, "unread": unread}
        data = json.dumps(saved).encode()
        _write(self._tree_file(tree), zlib.compress(data, 1))
        _write(self._latest_file(), tree.encode())
        return tree

    def _tree_file(self, tree: str) -> Path:
        if not _TREE.match(tree):
            raise ValidationError(f"invalid snapshot: {tree!r}")
        return self.store / "trees" / tree

    def _latest_file(self) -> Path:
        name = hashlib.sha256(os.path.normcase(str(self.root)).encode()).hexdigest()
        return self.store / "roots" / name

    def _load(self, tree: str) -> dict[str, Any]:
        try:
            data: dict[str, Any] = json.loads(zlib.decompress(self._tree_file(tree).read_bytes()))
        except (OSError, zlib.error, ValueError) as exc:
            raise GitError("DevFlow no longer has a copy of the files before the task") from exc
        return data

    def _read(self, tree: str) -> tuple[int, dict[str, Entry]]:
        data = self._load(tree)
        return int(data["taken"]), {p: Entry(*v) for p, v in data["files"].items()}

    def entries(self, tree: str) -> dict[str, Entry]:
        """Every file of a snapshot, by its path from the folder."""
        return self._read(tree)[1]

    def _latest(self) -> dict[str, Entry]:
        """The entries of the last snapshot that can be trusted without reading the file."""
        try:
            taken, entries = self._read(self._latest_file().read_text().strip())
        except (OSError, GitError, ValidationError):
            return {}
        return {
            path: e for path, e in entries.items() if e.mtime_ns < taken - RACY_NS and e.content
        }

    def ignored(self) -> list[str]:
        return []

    def unread(self, before: str, after: str) -> list[str]:
        """What one of two snapshots could not read, so that nothing is known about it."""
        return sorted({p for tree in (before, after) for p in self._load(tree).get("unread", [])})

    # --- comparing ---------------------------------------------------------------------

    def tree_changes(
        self, before: str, after: str, paths: list[str] | None = None
    ) -> list[FileChange]:
        """Added, modified and deleted files between two snapshots. Nothing is said about what
        one of them could not read."""
        old, new = self._read(before)[1], self._read(after)[1]
        only = set(paths) if paths else None
        unread = self.unread(before, after)
        changes = []
        for path in sorted(old.keys() | new.keys()):
            if only is not None and path not in only:
                continue
            if unread and (path in unread or any(path.startswith(f"{u}/") for u in unread)):
                continue
            a, b = old.get(path), new.get(path)
            if a is None:
                changes.append(FileChange("A", path))
            elif b is None:
                changes.append(FileChange("D", path))
            elif not a.same_as(b):
                changes.append(FileChange("M", path))
        return changes

    def tree_stat(self, before: str, after: str) -> str:
        count = len(self.tree_changes(before, after))
        return f"{count} file{'' if count == 1 else 's'} changed" if count else ""

    def tree_patch(self, before: str, after: str, *, max_bytes: int) -> tuple[str, bool]:
        """The changes as a unified diff, cut at ``max_bytes``; (text, truncated)."""
        old, new = self._read(before)[1], self._read(after)[1]
        parts: list[str] = []
        size = 0
        for change in self.tree_changes(before, after):
            part = self._file_patch(change.path, old.get(change.path), new.get(change.path))
            parts.append(part)
            size += len(part.encode("utf-8", "replace"))
            if size > max_bytes:
                break
        data = "".join(parts).encode("utf-8", "replace")
        return data[:max_bytes].decode("utf-8", "replace"), len(data) > max_bytes

    def _file_patch(self, path: str, old: Entry | None, new: Entry | None) -> str:
        lines = [f"diff --git a/{path} b/{path}\n"]
        texts = [self._text(e) for e in (old, new)]
        if texts[0] is None or texts[1] is None:
            return lines[0] + f"Binary files a/{path} and b/{path} differ\n"
        diff = difflib.unified_diff(
            texts[0].splitlines(keepends=True),
            texts[1].splitlines(keepends=True),
            f"a/{path}" if old else "/dev/null",
            f"b/{path}" if new else "/dev/null",
        )
        for line in diff:
            lines.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
        return "".join(lines)

    def _text(self, entry: Entry | None) -> str | None:
        if entry is None:
            return ""
        if entry.content is None or entry.size > MAX_DIFF_BYTES:
            return None
        data = self._get(entry.content)
        if b"\0" in data:
            return None
        return data.decode("utf-8", "replace")

    # --- undoing -------------------------------------------------------------------------

    def restore(
        self, tree: str, changes: list[FileChange], aside: Path, notes: Notes | None = None
    ) -> list[str]:
        """Put the listed files back as they are in ``tree``; added files are removed. What
        was there goes to ``aside``. The copies are exact, so ``notes`` are not needed.

        Everything needed is read first, so that nothing is touched when a copy is missing."""
        entries = self.entries(tree)
        missing = [
            c.path
            for c in changes
            if c.status != "A" and (c.path not in entries or entries[c.path].content is None)
        ]
        if missing:
            raise GitError(
                f"no copy was kept of these files, too big for it or not on this computer: "
                f"{_some(missing)}"
            )
        wanted: dict[str, Old | None] = {}
        for change in changes:
            wanted[change.path] = None
            if change.status != "A":
                entry = entries[change.path]
                wanted[change.path] = Old(self._get(entry.content or ""), entry.kind)
        put_back(self.root, wanted, aside)
        return list(wanted)

    def on_disk(self, path: str, entry: Entry | None) -> bool:
        """Whether the file at ``path`` is this version, also where no snapshot looks."""
        target = self.root / path
        if entry is None:
            return False
        if target.is_symlink() or entry.kind == "link":
            if not target.is_symlink() or entry.kind != "link":
                return False
            data = os.readlink(target).encode("utf-8", "surrogateescape")
            return hashlib.sha256(data).hexdigest() == entry.content
        if not target.is_file():
            return False
        info = target.lstat()
        if entry.content is None:
            return (info.st_size, info.st_mtime_ns) == (entry.size, entry.mtime_ns)
        if info.st_size != entry.size:
            return False
        try:
            return hashlib.sha256(target.read_bytes()).hexdigest() == entry.content
        except OSError:  # held by another program: unknown
            return False


def _read_whole(path: Path, info: os.stat_result) -> tuple[os.stat_result, bytes | None]:
    """The file and what is known about it, read again while another program is saving it.
    One that does not come to rest has no copy: half a file must never be put back."""
    for wait in (0.1, 0.3, 0.6, 0.0):
        data = path.read_bytes()
        now = path.lstat()
        same = (now.st_size, now.st_mtime_ns) == (info.st_size, info.st_mtime_ns)
        if same and len(data) == now.st_size:
            return now, data
        info = now
        time.sleep(wait)
    return info, None


def _some(paths: list[str]) -> str:
    more = f" and {len(paths) - 5} more" if len(paths) > 5 else ""
    return ", ".join(paths[:5]) + more


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".new-")
    try:
        with os.fdopen(handle, "wb") as fh:
            fh.write(data)
        os.replace(name, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise


def clean_up(store: Path, *, days: float = KEEP_DAYS) -> int:
    """Remove snapshots older than ``days`` and the contents only they held; how many."""
    limit = time.time() - days * 86400
    for folder in (store / TAKEN).glob("*"):
        if folder.stat().st_mtime < limit:
            shutil.rmtree(folder, ignore_errors=True)
    for path in (store / NOTES).glob("*"):
        with contextlib.suppress(OSError):
            if path.stat().st_mtime < limit:
                path.unlink()
    trees = store / "trees"
    if not trees.is_dir():
        return 0
    used: set[str] = set()
    removed = 0
    for path in trees.iterdir():
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
                removed += 1
                continue
            data = json.loads(zlib.decompress(path.read_bytes()))
            used.update(v[2] for v in data["files"].values() if v[2])
        except (OSError, zlib.error, ValueError, KeyError) as exc:
            log.warning("could not read the snapshot %s: %s", path.name, exc)
            return removed  # what it holds is unknown: keep every content
    # A snapshot being taken now has contents that no list names yet.
    recent = time.time() - 86400
    for path in (store / "objects").glob("*/*"):
        with contextlib.suppress(OSError):
            if path.parent.name + path.name not in used and path.stat().st_mtime < recent:
                path.unlink()
    return removed
