"""Minimal git access: collecting results from branches, and workspace snapshots.

DevFlow runs git as a subprocess with a fixed argument list (no shell), with
prompts disabled and stdin closed so a missing credential fails instead of hanging.
It fetches into remote-tracking refs, reads objects, and writes snapshot objects
(blobs and trees, through a temporary index outside the repository); it never
checks out, commits, merges, pushes, deletes refs, or touches the user's index or
HEAD. Fetching uses the user's own git configuration and credentials. The only
write to the work tree is restoring files when the user asks to revert a task.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from devflow.core import processes
from devflow.core.redaction import redact_text
from devflow.errors import GitError, RuntimeUnavailableError, ValidationError
from devflow.vcs.files import Entry, Old, put_back
from devflow.vcs.notes import Notes

GIT_TIMEOUT_SECONDS = 120.0
_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
# How git writes the kind of a file in a tree.
LFS_POINTER = b"version https://git-lfs.github.com/spec/"
_KINDS = {"100755": "exec", "120000": "link", "160000": "repo"}
_NOT_FOUND = ("couldn't find remote ref", "could not find remote ref")


class RefNotFoundError(GitError):
    """The remote does not have the requested branch (yet)."""


@dataclass(frozen=True)
class Commit:
    sha: str
    author: str
    date: str
    subject: str


@dataclass(frozen=True)
class FileChange:
    status: str  # git's name-status letter: A, M, D, R, C, T, U
    path: str
    old_path: str | None = None


def check_remote_name(remote: str) -> str:
    if not _REMOTE_RE.match(remote):
        raise ValidationError(f"invalid git remote name: {remote!r}")
    return remote


class GitRepo:
    """A git work tree on the DevFlow host."""

    def __init__(
        self,
        root: Path,
        *,
        executable: str | None = None,
        timeout: float = GIT_TIMEOUT_SECONDS,
        stopped: Callable[[], bool] = processes.never,
    ) -> None:
        exe = executable or shutil.which("git")
        if not exe:
            raise RuntimeUnavailableError("git is not installed or not on PATH")
        self.executable = exe
        self.root = root
        self.timeout = timeout
        self.stopped = stopped  # asked while git works: its result is not wanted any more
        if not root.is_dir():
            raise GitError(f"{root} is not a folder")
        out = self._run("rev-parse", "--is-inside-work-tree", check=False)
        if out.returncode != 0 or out.stdout.strip() != b"true":
            raise GitError(f"{root} is not a git work tree")

    # --- low level -----------------------------------------------------------------

    def _run(
        self, *args: str, check: bool = True, env_extra: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        env = {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
            "LANG": "C",
            **(env_extra or {}),
        }
        try:
            proc = processes.run(
                [self.executable, "-C", str(self.root), *args],
                env=env,
                timeout=self.timeout,
                stopped=self.stopped,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f"git {_verb(args)} timed out after {self.timeout:.0f}s") from exc
        except processes.StoppedError as exc:
            raise GitError(f"git {_verb(args)} was stopped") from exc
        except OSError as exc:
            raise GitError(f"git could not start: {exc}") from exc
        if check and proc.returncode != 0:
            raise GitError(f"git {_verb(args)} failed: {_stderr(proc)}")
        return proc

    def check_ref_name(self, ref: str) -> str:
        if ref.startswith("-") or self._run("check-ref-format", ref, check=False).returncode:
            raise ValidationError(f"invalid git ref name: {ref!r}")
        return ref

    # --- remote --------------------------------------------------------------------

    def remote_default_branch(self, remote: str) -> str:
        """The remote's default branch, read from its HEAD symref (network call)."""
        check_remote_name(remote)
        out = self._run("ls-remote", "--symref", remote, "HEAD")
        for line in out.stdout.decode("utf-8", errors="replace").splitlines():
            if line.startswith("ref: refs/heads/") and line.endswith("\tHEAD"):
                return line[len("ref: refs/heads/") : -len("\tHEAD")]
        raise GitError(f"could not read the default branch of remote {remote}; pass it explicitly")

    def fetch_branches(self, remote: str, branches: list[str]) -> dict[str, str]:
        """Fetch branches into ``refs/remotes/<remote>/<branch>``; returns branch -> ref.

        Raises RefNotFoundError when the remote lacks one of them.
        """
        check_remote_name(remote)
        refspecs: list[str] = []
        local: dict[str, str] = {}
        for branch in branches:
            self.check_ref_name(f"refs/heads/{branch}")
            local[branch] = f"refs/remotes/{remote}/{branch}"
            refspecs.append(f"+refs/heads/{branch}:{local[branch]}")
        out = self._run("fetch", "--no-tags", "--quiet", remote, *refspecs, check=False)
        if out.returncode != 0:
            message = _stderr(out)
            if any(marker in message.lower() for marker in _NOT_FOUND):
                raise RefNotFoundError(message)
            raise GitError(f"git fetch failed: {message}")
        return local

    # --- objects -------------------------------------------------------------------

    def resolve(self, ref: str) -> str | None:
        out = self._run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
        sha = out.stdout.decode().strip()
        return sha if out.returncode == 0 and _SHA_RE.match(sha) else None

    def merge_base(self, a: str, b: str) -> str | None:
        out = self._run("merge-base", a, b, check=False)
        sha = out.stdout.decode().strip()
        return sha if out.returncode == 0 and _SHA_RE.match(sha) else None

    def count_commits(self, base: str, head: str) -> int:
        out = self._run("rev-list", "--count", f"{base}..{head}")
        return int(out.stdout.decode().strip() or 0)

    def commits(self, base: str, head: str, *, limit: int = 200) -> list[Commit]:
        out = self._run(
            "log", f"--max-count={limit}", "--format=%H%x1f%an%x1f%aI%x1f%s%x1e", f"{base}..{head}"
        )
        commits = []
        for record in out.stdout.decode("utf-8", errors="replace").split("\x1e"):
            fields = record.strip("\n").split("\x1f")
            if len(fields) == 4 and _SHA_RE.match(fields[0]):
                commits.append(Commit(*fields))
        return commits

    def changed_files(self, base: str, head: str) -> list[FileChange]:
        out = self._run("diff", "--name-status", "-z", "-M", base, head)
        parts = out.stdout.decode("utf-8", errors="replace").split("\0")
        changes: list[FileChange] = []
        i = 0
        while i < len(parts) and parts[i]:
            status = parts[i][0]
            if status in ("R", "C") and i + 2 < len(parts):
                changes.append(FileChange(status, parts[i + 2], old_path=parts[i + 1]))
                i += 3
            elif i + 1 < len(parts):
                changes.append(FileChange(status, parts[i + 1]))
                i += 2
            else:
                break
        return changes

    def shortstat(self, base: str, head: str) -> str:
        return self._run("diff", "--shortstat", base, head).stdout.decode().strip()

    # --- workspace snapshots -----------------------------------------------------------

    def list_files(self) -> list[str]:
        """Tracked and untracked files under this folder, minus ignored ones, relative
        to it (``git ls-files``; deleted tracked files may still be listed)."""
        out = self._run("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        return sorted({p for p in out.stdout.decode("utf-8", "replace").split("\0") if p})

    def toplevel(self) -> Path:
        out = self._run("rev-parse", "--show-toplevel")
        return Path(out.stdout.decode().strip())

    def head(self) -> str | None:
        return self.resolve("HEAD")

    def snapshot_tree(self) -> str:
        """A tree object of the whole work tree as it is now: tracked and untracked
        files, minus ignored ones. Uses a copy of the index in a temporary folder, so
        the user's index, HEAD and files are untouched."""
        index = Path(self._run("rev-parse", "--git-path", "index").stdout.decode().strip())
        if not index.is_absolute():
            index = self.root / index
        with tempfile.TemporaryDirectory(prefix="devflow-snap-") as tmp:
            temp_index = Path(tmp) / "index"
            if index.is_file():
                # Unchanged files are not read again, thanks to the stat data in it. Its own
                # time counts, too: by it git knows which files may have changed unnoticed.
                shutil.copy2(index, temp_index)
            env = {"GIT_INDEX_FILE": str(temp_index)}
            top = str(self.toplevel())
            self._run("-C", top, "add", "--all", "--", ".", env_extra=env)
            out = self._run("write-tree", env_extra=env)
        sha = out.stdout.decode().strip()
        if not re.match(r"^[0-9a-f]{40,64}$", sha):
            raise GitError(f"git write-tree gave {sha!r}")
        return sha

    def tree_changes(
        self, before: str, after: str, paths: list[str] | None = None
    ) -> list[FileChange]:
        """Added, modified, deleted and type-changed files between two trees (no renames)."""
        out = self._run("diff", "--name-status", "-z", "--no-renames", before, after, "--")
        parts = out.stdout.decode("utf-8", errors="replace").split("\0")
        # Chosen here: many paths would not fit in one command line on Windows.
        only = set(paths) if paths is not None else None
        return [
            FileChange(parts[i][0], parts[i + 1])
            for i in range(0, len(parts) - 1, 2)
            if parts[i] and (only is None or parts[i + 1] in only)
        ]

    def tree_patch(self, before: str, after: str, *, max_bytes: int) -> tuple[str, bool]:
        """The unified diff between two trees, cut at ``max_bytes``; (text, truncated)."""
        out = self._run("diff", "--no-color", "--no-ext-diff", before, after).stdout
        text = out[:max_bytes].decode("utf-8", errors="replace")
        return text, len(out) > max_bytes

    def tree_stat(self, before: str, after: str) -> str:
        return self._run("diff", "--shortstat", before, after).stdout.decode().strip()

    def entries(self, tree: str) -> dict[str, Entry]:
        """Every file of a tree, by its path from the top of the work tree."""
        out = self._run("ls-tree", "-r", "-z", "--full-tree", tree).stdout
        found: dict[str, Entry] = {}
        for line in out.decode("utf-8", errors="replace").split("\0"):
            head, tab, path = line.partition("\t")
            if tab:
                mode, _, sha = head.split(" ")
                found[path] = Entry(0, 0, sha, _KINDS.get(mode, "file"))
        return found

    def ignored(self) -> list[str]:
        """The files git ignores, from the top of the work tree; a folder ignored as a whole
        is one entry that ends with "/"."""
        out = self._run(
            "-C",
            str(self.toplevel()),
            *("ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"),
        )
        found = sorted(p for p in out.stdout.decode("utf-8", "replace").split("\0") if p)
        # A folder is listed also when it only happens to hold nothing but ignored files,
        # then together with them. New files in that one are not ignored.
        return [
            p
            for p, after in pairwise([*found, ""])
            if not (p.endswith("/") and after.startswith(p))
        ]

    def unread(self, before: str, after: str) -> list[str]:
        """git fails on what it cannot read, so a snapshot leaves nothing out."""
        return []

    def on_disk(self, path: str, entry: Entry | None) -> bool:
        """Whether the file at ``path`` is this version, also where git ignores it."""
        target = self.toplevel() / path
        if entry is None or entry.kind == "repo":
            return False
        if target.is_symlink() or entry.kind == "link":
            if not target.is_symlink() or entry.kind != "link":
                return False
            data = os.readlink(target).replace(os.sep, "/").encode("utf-8", "surrogateescape")
            name = "sha256" if len(entry.content or "") == 64 else "sha1"
            blob = b"blob %d\0" % len(data) + data
            return hashlib.new(name, blob).hexdigest() == entry.content
        if not target.is_file():
            return False
        # With git's own filters, as ``git add`` does (line endings, Git LFS).
        out = self._run("-C", str(self.toplevel()), "hash-object", "--", path, check=False)
        return out.returncode == 0 and out.stdout.decode().strip() == entry.content

    def restore(
        self, tree: str, changes: list[FileChange], aside: Path, notes: Notes | None = None
    ) -> list[str]:
        """Put the listed files back as they are in ``tree``: files the change added
        are removed, the others are written from the tree with their mode. What was
        there goes to ``aside``; ``notes`` say how the files were on disk.

        Everything is read first, so that nothing is touched when something is missing."""
        notes = notes or Notes()
        entries = self.entries(tree)
        wanted: dict[str, Old | None] = {}
        for change in changes:
            if change.status == "A":
                wanted[change.path] = None
                continue
            entry = entries.get(change.path)
            if entry is None or entry.kind == "repo":
                raise GitError(f"{change.path} is not in the snapshot")
            kind = entry.kind
            if kind == "link" and notes.was_plain(change.path):
                kind = "file"  # core.symlinks=false, usual on Windows: the target as text
            if entry.kind == "link":
                data = self._run("cat-file", "blob", f"{tree}:{change.path}").stdout
            else:
                data = self._content(tree, change.path, notes.size(change.path))
            wanted[change.path] = Old(data, kind)
        put_back(self.toplevel(), wanted, aside)
        return list(wanted)

    def _content(self, tree: str, path: str, size: int | None) -> bytes:
        """A file of a snapshot as it was on disk, where it had ``size`` bytes.

        git's own filters come first, as in a checkout: line endings (core.autocrlf) and Git
        LFS, where the blob is only a pointer. They follow the attributes of the snapshot,
        not those on disk, which the task may have changed (git 2.41 or newer)."""
        spec = f"{tree}:{path}"
        data = self._run("cat-file", "--filters", spec, env_extra={"GIT_ATTR_SOURCE": tree}).stdout
        if size is None or len(data) == size:
            return data
        raw = self._run("cat-file", "blob", spec).stdout
        if _unix_lines(data) == _unix_lines(raw):  # written with the other line endings
            for other in (raw, _unix_lines(raw).replace(b"\n", b"\r\n")):
                if len(other) == size:
                    return other
        if data.startswith(LFS_POINTER):
            raise GitError(
                f"Git LFS did not give the earlier version of {path}. Nothing was changed: "
                "update Git, then undo again"
            )
        return data

    def read_file(self, ref: str, path: str, *, max_bytes: int) -> bytes | None:
        """A file's content at a commit, or None if absent. Raises if over max_bytes."""
        if path.startswith(("-", "/")) or ".." in path.split("/"):
            raise ValidationError(f"invalid repository path: {path!r}")
        spec = f"{ref}:{path}"
        size = self._run("cat-file", "-s", spec, check=False)
        if size.returncode != 0:
            return None
        if int(size.stdout.decode().strip() or 0) > max_bytes:
            raise GitError(f"{path} at {ref} is larger than {max_bytes} bytes")
        return self._run("cat-file", "blob", spec).stdout


def _verb(args: tuple[str, ...]) -> str:
    return args[2] if args[0] == "-C" else args[0]


def _unix_lines(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _stderr(proc: subprocess.CompletedProcess[bytes]) -> str:
    text = redact_text(proc.stderr.decode("utf-8", errors="replace").strip())
    return text[-1000:] or f"exit code {proc.returncode}"
