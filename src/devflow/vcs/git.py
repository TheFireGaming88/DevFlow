"""Minimal git access for collecting results from branches.

DevFlow runs git as a subprocess with a fixed argument list (no shell), with
prompts disabled and stdin closed so a missing credential fails instead of hanging.
It only fetches into remote-tracking refs and reads objects: it never checks out,
merges, pushes, deletes, or rewrites anything in the user's repository. Fetching
uses the user's own git configuration and credentials.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from devflow.core.redaction import redact_text
from devflow.errors import GitError, RuntimeUnavailableError, ValidationError

GIT_TIMEOUT_SECONDS = 120.0
_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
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
    ) -> None:
        exe = executable or shutil.which("git")
        if not exe:
            raise RuntimeUnavailableError("git is not installed or not on PATH")
        self.executable = exe
        self.root = root
        self.timeout = timeout
        if not root.is_dir():
            raise GitError(f"{root} is not a folder")
        out = self._run("rev-parse", "--is-inside-work-tree", check=False)
        if out.returncode != 0 or out.stdout.strip() != b"true":
            raise GitError(f"{root} is not a git work tree")

    # --- low level -----------------------------------------------------------------

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[bytes]:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", "LANG": "C"}
        try:
            proc = subprocess.run(
                [self.executable, "-C", str(self.root), *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                env=env,
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise GitError(f"git {args[0]} timed out after {self.timeout:.0f}s") from exc
        except OSError as exc:
            raise GitError(f"git could not start: {exc}") from exc
        if check and proc.returncode != 0:
            raise GitError(f"git {args[0]} failed: {_stderr(proc)}")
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


def _stderr(proc: subprocess.CompletedProcess[bytes]) -> str:
    text = redact_text(proc.stderr.decode("utf-8", errors="replace").strip())
    return text[-1000:] or f"exit code {proc.returncode}"
