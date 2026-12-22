"""Putting files back on disk: what undoing a task needs, in a git work tree or not.

An undo must not make things worse. So everything that can be known before the first file
is touched is checked then; a file is replaced in one step, never written in part; nothing
is written or removed through a link to another folder; a folder that still holds
something is never removed; and what is taken away or replaced goes to a folder of
DevFlow's own, since the user may have saved some of it.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import shutil
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from devflow.errors import GitError, ValidationError

JUNCTION = 0xA0000003  # Windows: IO_REPARSE_TAG_MOUNT_POINT, what ``mklink /J`` makes
HIDDEN = 0x2  # FILE_ATTRIBUTE_HIDDEN
# A file counts as older than a moment only by more than clocks and file systems differ.
CLOCK_SLACK = 2.0


@dataclass(frozen=True)
class Entry:
    """One file of a snapshot."""

    size: int
    mtime_ns: int
    content: str | None  # a hash of the content; None: listed without a copy
    kind: str = "file"  # file | exec | link | repo (a git repository inside another one)

    def same_as(self, other: Entry) -> bool:
        if self.content is not None and other.content is not None:
            return (self.content, self.kind) == (other.content, other.kind)
        return (self.size, self.mtime_ns, self.kind) == (other.size, other.mtime_ns, other.kind)

    @property
    def identity(self) -> str | tuple[int, int]:
        return self.content or (self.size, self.mtime_ns)


@dataclass(frozen=True)
class Old:
    """A file as it is to be again."""

    data: bytes  # of a link: its target
    kind: str = "file"


def is_link(path: Path) -> bool:
    """Whether a path is a link to another place, a Windows junction included."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == JUNCTION


def link_above(root: Path, path: str) -> str | None:
    """The first folder on the way to ``path`` that is a link, relative to ``root``."""
    here = root
    parts = path.split("/")
    for n, part in enumerate(parts[:-1], 1):
        here = here / part
        if is_link(here):
            return "/".join(parts[:n])
    return None


def made_at(info: os.stat_result) -> int:
    """When a file was made, in nanoseconds; 0 where the system does not say (Linux)."""
    exact = getattr(info, "st_birthtime_ns", None)
    if exact is not None:
        return int(exact)
    if os.name == "nt":  # before Python 3.12
        return info.st_ctime_ns
    return int(getattr(info, "st_birthtime", 0) * 1e9)


def older_than(path: Path, moment: float) -> bool:
    """Whether a file was made before ``moment``. Where the system does not say when a file
    was made (Linux), the last change counts."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return (made_at(info) or info.st_mtime_ns) / 1e9 < moment - CLOCK_SLACK


def put_back(root: Path, wanted: dict[str, Old | None], aside: Path) -> None:
    """Make the files under ``root`` as wanted; None: there is to be no such file. What was
    there goes to ``aside``, under the same names.

    Removals come first: where names differ only in case they are one file (on Windows), so
    removing the new name after writing the old one would delete it."""
    gone = {path for path, old in wanted.items() if old is None}
    for path, old in wanted.items():
        target = root / path
        if path.startswith("/") or ".." in path.split("/") or root not in target.parents:
            raise ValidationError(f"invalid path in the snapshot: {path!r}")
        link = link_above(root, path)
        if link is not None and link not in gone:
            raise GitError(
                f"{link} is a link to another folder now. Nothing was changed: remove the link, "
                "then undo again"
            )
        if old is not None and target.is_dir() and not is_link(target):
            _check_emptied(root, target, gone)
    for path, old in wanted.items():  # first of all, as this may fail for want of space
        if old is not None:
            _set_aside(root / path, aside / path, move=False)
    for path in gone:
        _set_aside(root / path, aside / path, move=True)
        remove_file(root / path)
    links = [p for p, old in wanted.items() if old is not None and old.kind == "link"]
    for path, old in wanted.items():
        if old is not None and old.kind != "link":
            write_file(root / path, old.data, executable=old.kind == "exec")
    for path in links:  # last: Windows may not allow them, which must not stop the others
        old = wanted[path]
        assert old is not None
        _write_link(root / path, old.data.decode("utf-8", "surrogateescape"))


def _set_aside(path: Path, to: Path, *, move: bool) -> None:
    """Keep a file that is about to be removed or replaced. A link holds nothing."""
    if is_link(path) or not path.is_file():
        return
    place = _long(to)
    os.makedirs(os.path.dirname(place), exist_ok=True)
    if move:
        try:
            os.replace(path, place)
        except OSError:  # another drive, or a read-only file: a copy, then it is removed
            shutil.copy2(path, place)
    else:
        shutil.copy2(path, place)


def _long(path: Path) -> str:
    """A name that may be longer than the 260 characters Windows allows otherwise."""
    name = str(path.resolve())
    return name if os.name != "nt" or name.startswith("\\\\") else f"\\\\?\\{name}"


def _check_emptied(root: Path, folder: Path, gone: set[str]) -> None:
    for current, dirs, names in os.walk(folder):
        here = Path(current)
        for name in [*names, *(d for d in dirs if is_link(here / d))]:
            if (here / name).relative_to(root).as_posix() not in gone:
                raise GitError(
                    f"{folder.relative_to(root).as_posix()} was a file and is a folder with other "
                    "files now. Nothing was changed: move that folder away, then undo again"
                )
        dirs[:] = [d for d in dirs if not is_link(here / d)]


def _clear(path: Path) -> None:
    """Remove a folder that holds only empty folders."""
    if path.is_dir() and not is_link(path):
        for folder, _, _ in os.walk(path, topdown=False):
            os.rmdir(folder)  # fails, as it should, on one that still holds something


def remove_file(path: Path) -> None:
    """Remove a file or link, also one marked read-only."""
    if not (path.is_file() or is_link(path)):
        return
    try:
        path.unlink()
    except PermissionError:
        if is_link(path):
            raise
        path.chmod(path.stat().st_mode | stat.S_IWRITE)
        path.unlink()


def write_file(path: Path, data: bytes, *, executable: bool = False) -> None:
    """Replace or make a file in one step, also where a link, emptied folders or a read-only
    file stand. When it fails, for a full disk as an example, the file is as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".devflow-{secrets.token_hex(6)}.tmp")
    try:
        with part.open("xb") as fh:
            fh.write(data)
        before = None
        with contextlib.suppress(OSError):
            before = path.lstat()
        if before is not None and stat.S_ISREG(before.st_mode):
            if os.name != "nt":
                part.chmod(stat.S_IMODE(before.st_mode))
            elif getattr(before, "st_file_attributes", 0) & HIDDEN:
                _hide(part)
        if os.name != "nt":
            mode = stat.S_IMODE(part.stat().st_mode)
            part.chmod(mode | 0o111 if executable else mode & ~0o111)
        _swap(part, path)
    except BaseException:
        with contextlib.suppress(OSError):
            part.unlink()
        raise


def _write_link(path: Path, target: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".devflow-{secrets.token_hex(6)}.tmp")
    os.symlink(target, part)  # where this is not allowed, what is there stays
    try:
        _swap(part, path)
    except BaseException:
        with contextlib.suppress(OSError):
            part.unlink()
        raise


def _swap(part: Path, path: Path) -> None:
    """Put a finished file or link in its place."""
    if is_link(path):
        path.unlink()
    _clear(path)
    try:
        os.replace(part, path)
    except PermissionError:
        if not path.is_file():
            raise
        path.chmod(path.stat().st_mode | stat.S_IWRITE)  # Windows keeps a read-only file
        os.replace(part, path)


def _hide(path: Path) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetFileAttributesW(str(path), HIDDEN)
