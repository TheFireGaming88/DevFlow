"""What a snapshot of a folder cannot say, noted before a task runs, for its undo.

A git tree knows neither the files that git ignores, nor when a file was made, nor how it
was written on disk (line endings, Git LFS, a link that Windows holds as a small text
file). Without this an undo would have to guess whose a file is.
"""

from __future__ import annotations

import contextlib
import json
import os
import stat
import tempfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from devflow.vcs.files import made_at

NOTES = "notes"  # in the store of the undo: one file for each task


@dataclass(frozen=True)
class Notes:
    # path: [size, when it was made (0: the system does not say), 1 for a link else 0, number]
    files: dict[str, list[int]] = field(default_factory=dict)
    ignored: frozenset[str] = frozenset()  # by git; a whole folder ends with "/"

    def size(self, path: str) -> int | None:
        return self.files[path][0] if path in self.files else None

    def mark(self, path: str) -> tuple[int, int]:
        """What stays the same when a file is renamed: when it was made, and its number."""
        return (self.files[path][1], self.files[path][3]) if path in self.files else (0, 0)

    def was_plain(self, path: str) -> bool:
        """Whether it was an ordinary file on disk, whatever git calls it."""
        return path in self.files and not self.files[path][2]

    def was_ignored(self, path: str) -> bool:
        parts = path.split("/")
        folders = ("/".join(parts[:n]) + "/" for n in range(1, len(parts)))
        return path in self.ignored or any(f in self.ignored for f in folders)


def take(root: Path, paths: Iterable[str], ignored: Iterable[str]) -> Notes:
    files = {}
    for path in paths:
        with contextlib.suppress(OSError):  # gone meanwhile
            info = (root / path).lstat()
            link = int(stat.S_ISLNK(info.st_mode))
            files[path] = [info.st_size, made_at(info), link, info.st_ino]
    return Notes(files, frozenset(ignored))


def save(store: Path, task_id: str, notes: Notes) -> None:
    folder = store / NOTES
    folder.mkdir(parents=True, exist_ok=True)
    data = json.dumps({"files": notes.files, "ignored": sorted(notes.ignored)}).encode()
    handle, name = tempfile.mkstemp(dir=folder, prefix=".new-")
    try:
        with os.fdopen(handle, "wb") as fh:
            fh.write(zlib.compress(data, 1))
        os.replace(name, folder / task_id)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise


def load(store: Path, task_id: str) -> Notes | None:
    """The notes of a task; None: there are none, or no longer."""
    try:
        data = json.loads(zlib.decompress((store / NOTES / task_id).read_bytes()))
    except (OSError, zlib.error, ValueError):
        return None
    return Notes(data["files"], frozenset(data["ignored"]))
