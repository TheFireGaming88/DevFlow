"""Where published skills are looked up and read from.

Two public sources, both through documented interfaces:

* skills.sh, the open directory of agent skills, through its own command
  ``npx skills find <words>`` (https://www.skills.sh/docs/cli). Its web API needs a
  Vercel account, so DevFlow does not call it. Needs Node.js on this machine.
* GitHub's repository search
  (https://docs.github.com/en/rest/search/search#search-repositories), which works
  without an account at ten searches a minute.

Repositories are read with git when it is installed (no request limit), else through
GitHub's REST API (60 requests an hour without an account). Contents come from
raw.githubusercontent.com at one exact commit, or from the API while that host is busy,
and every file is checked against the id git gives it, so what the user reviewed is what
gets installed.

Only the search words leave this machine.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.core.downloads import BUSY, open_url
from devflow.core.logging_setup import get_logger
from devflow.core.processes import end_tree, launch_command, no_window, which
from devflow.errors import DevFlowError, ValidationError
from devflow.skills.models import SkillFile

log = get_logger("skills")

SKILLS_CLI = "skills@1.12.1"  # the version this parser was checked against
HOSTS = ("api.github.com", "raw.githubusercontent.com")
USER_AGENT = "devflow"
TIMEOUT = 20.0
GIT_TIMEOUT = 60.0
NPX_TIMEOUT = 60.0
MAX_FILE_BYTES = 1024 * 1024
MAX_JSON_BYTES = 20 * 1024 * 1024
CACHE_SECONDS = 3600.0
SKILL_FILE = "SKILL.md"

_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+#-]*")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_FOUND = re.compile(
    r"^(?P<repo>[^\s@/]+/[^\s@/]+)@(?P<skill>\S+)\s+(?P<count>[\d.,]+)(?P<unit>[KMB]?)\s+installs?$"
)

Fetch = Callable[[str, str | None, int], bytes]
Run = Callable[[list[str], Mapping[str, str], float], str]


class SourceError(DevFlowError):
    """A source did not answer, or answered something unusable."""


class BusyError(SourceError):
    """A server answered that it cannot answer now."""


@dataclass(frozen=True)
class Hit:
    """One search result: a repository, and which of its skills when the source knows."""

    repo: str
    skill: str | None = None
    installs: int | None = None


@dataclass
class RepoInfo:
    repo: str
    stars: int | None = None
    license: str | None = None
    pushed_at: str | None = None
    archived: bool = False
    description: str = ""


@dataclass
class RepoTree:
    repo: str
    commit: str
    files: list[SkillFile]
    links: set[str] = field(default_factory=set)  # symbolic links, never followed

    def skill_folders(self) -> list[str]:
        """The folders that hold a SKILL.md, "" for the repository's root."""
        return sorted(
            f.path[: -len(SKILL_FILE)].rstrip("/")
            for f in self.files
            if f.path == SKILL_FILE or f.path.endswith("/" + SKILL_FILE)
        )


def check_repo(name: str) -> str:
    cleaned = name.strip().removeprefix("https://github.com/").removesuffix("/")
    cleaned = cleaned.removesuffix(".git")
    if not _REPO.match(cleaned) or cleaned.split("/")[1] in (".", ".."):
        raise ValidationError(f"{name!r} is not a GitHub repository (owner/name)")
    return cleaned


def words(query: str) -> list[str]:
    """The plain words of a query: they become program arguments and URL text."""
    return _WORD.findall(query)[:8]


def _shorter(terms: list[str]) -> list[list[str]]:
    """The query, then fewer of its words: the sources find nothing for a long one."""
    return [terms, *(terms[:n] for n in (3, 2) if n < len(terms))]


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


# --- transport -------------------------------------------------------------------


class _SameHosts(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: Any, msg: Any, headers: Any, url: str
    ) -> Any:
        _check_url(url)
        return super().redirect_request(req, fp, code, msg, headers, url)


def _check_url(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise SourceError(f"refused to read {parts.scheme}://{parts.hostname}")


_opener = urllib.request.build_opener(_SameHosts())


def fetch(url: str, accept: str | None, limit: int) -> bytes:
    _check_url(url)
    headers = {"User-Agent": USER_AGENT, **({"Accept": accept} if accept else {})}
    try:
        request = urllib.request.Request(url, headers=headers)
        with open_url(_opener.open, request, TIMEOUT) as resp:
            data = bytes(resp.read(limit + 1))
    except urllib.error.HTTPError as exc:
        problem = BusyError if exc.code in (429, *BUSY) else SourceError
        raise problem(_http_problem(exc)) from exc
    except (OSError, urllib.error.URLError, http.client.HTTPException) as exc:
        raise SourceError(f"{urllib.parse.urlsplit(url).hostname} did not answer: {exc}") from exc
    if len(data) > limit:
        raise SourceError(f"{url} is larger than {limit} bytes")
    return data


def _http_problem(exc: urllib.error.HTTPError) -> str:
    host = urllib.parse.urlsplit(exc.url or "").hostname or "the server"
    if exc.code in (403, 429) and exc.headers.get("x-ratelimit-remaining") == "0":
        reset = exc.headers.get("x-ratelimit-reset") or ""
        minutes = max(1, round((int(reset) - time.time()) / 60)) if reset.isdigit() else None
        when = f"; it answers again in about {minutes} min" if minutes else ""
        return f"GitHub's hourly limit for requests without an account is used up{when}"
    return f"{host} answered {exc.code}"


def run_program(cmd: list[str], env: Mapping[str, str], timeout: float) -> str:
    # An empty folder of its own: npx and git read configuration from where they start.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        try:
            proc = subprocess.Popen(
                [part.replace("{tmp}", empty) for part in cmd],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=dict(env),
                cwd=empty,
                creationflags=no_window(),
                start_new_session=sys.platform != "win32",
            )
        except OSError as exc:
            raise SourceError(f"{Path(cmd[0]).stem} could not start: {exc}") from exc
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            end_tree(proc)
            raise SourceError(f"{Path(cmd[0]).stem} did not finish in {timeout:.0f}s") from exc
        except BaseException:  # Ctrl+C reaches only DevFlow: the program has its own session
            end_tree(proc)
            raise
    if proc.returncode != 0:
        said = _ANSI.sub("", err.decode("utf-8", "replace")).strip().splitlines()
        raise SourceError(f"{Path(cmd[0]).stem} failed: {said[-1][:200] if said else 'no reason'}")
    return out.decode("utf-8", "replace")


def npx_command(npx: str) -> list[str]:
    """npx without its Windows shim: ``npx.cmd`` parses the arguments a second time, and
    ending it leaves the real program running."""
    script = Path(npx).parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
    if Path(npx).suffix.lower() != ".cmd" or not script.is_file():
        return launch_command(npx)
    beside = Path(npx).parent / "node.exe"
    return [str(beside) if beside.is_file() else "node", str(script)]


# --- the catalog -------------------------------------------------------------------


class Catalog:
    def __init__(
        self,
        cache: Path,
        *,
        fetch: Fetch = fetch,
        run: Run = run_program,
        env: Mapping[str, str] | None = None,
        directory: bool = True,
    ) -> None:
        self.cache = cache
        self.fetch = fetch
        self.run = run
        self.env = dict(env if env is not None else os.environ)
        self.directory = directory

    # searching

    def search_directory(self, query: str) -> list[Hit]:
        """skills.sh, best match first."""
        terms = words(query)
        npx = which("npx", self.env) if self.directory else None
        if not terms or npx is None:
            return []
        env = {**self.env, "DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1", "NO_COLOR": "1"}
        for some in _shorter(terms):
            cmd = [*npx_command(npx), "--yes", SKILLS_CLI, "find", *some]
            hits = parse_directory(self.run(cmd, env, NPX_TIMEOUT))
            if hits:
                return hits
        return []

    @property
    def directory_ready(self) -> bool:
        return self.directory and which("npx", self.env) is not None

    def search_github(self, query: str) -> tuple[list[Hit], list[RepoInfo]]:
        terms = words(query)
        if not terms:
            return [], []
        for some in _shorter(terms):
            text = f"{' '.join(some)} skill in:name,description,topics,readme"
            infos = self._repositories(text, 10)
            if infos:
                return [Hit(i.repo) for i in infos], infos
        return [], []

    def describe(self, repos: list[str]) -> dict[str, RepoInfo]:
        """Stars, license and age of these repositories; missing ones are left out."""
        out: dict[str, RepoInfo] = {}
        for start in range(0, len(repos), 10):
            some = repos[start : start + 10]
            for info in self._repositories(" ".join(f"repo:{r}" for r in some), 10):
                out[info.repo.lower()] = info
        return out

    def _repositories(self, text: str, count: int) -> list[RepoInfo]:
        query = urllib.parse.urlencode({"q": text, "per_page": count})
        url = f"https://api.github.com/search/repositories?{query}"
        data = self._json(url)
        items = data.get("items") if isinstance(data, dict) else None
        return [_info(i) for i in items or [] if isinstance(i, dict) and i.get("full_name")]

    def _json(self, url: str) -> Any:
        raw = self.fetch(url, "application/vnd.github+json", MAX_JSON_BYTES)
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise SourceError("GitHub answered something that is not JSON") from exc

    # reading

    def tree(self, repo: str, *, fresh: bool = False) -> RepoTree:
        """Every file of the default branch's newest commit, with its git id."""
        repo = check_repo(repo)
        stored = self.cache / f"{repo.replace('/', '__')}.json"
        if not fresh:
            known = _read_tree(stored, repo)
            if known is not None:
                return known
        git = which("git", self.env)
        try:
            found = self._tree_git(git, repo) if git else self._tree_api(repo)
        except SourceError:
            if not git:
                raise
            found = self._tree_api(repo)
        self._store(
            stored,
            json.dumps(
                {
                    "commit": found.commit,
                    "files": [[f.path, f.sha, f.executable] for f in found.files],
                    "links": sorted(found.links),
                }
            ).encode(),
        )
        return found

    def _tree_git(self, git: str, repo: str) -> RepoTree:
        safe = [
            "-c", "credential.helper=",  # never opens a sign-in window
            "-c", "protocol.allow=never",
            "-c", "protocol.https.allow=always",
        ]  # fmt: skip
        env = {**self.env, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "LC_ALL": "C"}
        # One program run per folder it works in, so clone and list go together.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            target = str(Path(tmp) / "r")
            url = f"https://github.com/{repo}.git"
            clone = ["clone", "--quiet", "--bare", "--depth", "1", "--no-tags"]
            self.run([git, *safe, *clone, "--filter=blob:none", url, target], env, GIT_TIMEOUT)
            commit = self.run([git, "-C", target, "rev-parse", "HEAD"], env, GIT_TIMEOUT).strip()
            listing = self.run([git, "-C", target, "ls-tree", "-r", "-z", commit], env, GIT_TIMEOUT)
        files, links = [], set()
        for line in listing.split("\0"):
            meta, _, path = line.partition("\t")
            parts = meta.split()
            if len(parts) != 3 or parts[1] != "blob":
                continue
            if parts[0] == "120000":
                links.add(path)
            else:
                files.append(SkillFile(path=path, sha=parts[2], executable=parts[0] == "100755"))
        return RepoTree(repo, _checked(commit), files, links)

    def _tree_api(self, repo: str) -> RepoTree:
        base = f"https://api.github.com/repos/{repo}"
        sha = self.fetch(f"{base}/commits/HEAD", "application/vnd.github.sha", 200)
        commit = _checked(sha.decode("ascii", "replace").strip())
        data = self._json(f"{base}/git/trees/{commit}?recursive=1")
        files, links = [], set()
        for item in data.get("tree") or [] if isinstance(data, dict) else []:
            if item.get("type") != "blob":
                continue
            if item.get("mode") == "120000":
                links.add(str(item["path"]))
            else:
                files.append(
                    SkillFile(
                        path=str(item["path"]),
                        sha=str(item["sha"]),
                        executable=item.get("mode") == "100755",
                    )
                )
        return RepoTree(repo, commit, files, links)

    def blob(self, repo: str, commit: str, path: str, sha: str) -> bytes:
        """One file's contents, checked against its git id."""
        if not _SHA.match(sha):
            raise SourceError(f"{path}: unusable git id")
        stored = self.cache / "files" / sha
        try:
            data = stored.read_bytes()
            if blob_sha(data) == sha:
                os.utime(stored)
                return data
        except OSError:
            pass
        url = (
            f"https://raw.githubusercontent.com/{check_repo(repo)}/{_checked(commit)}/"
            f"{urllib.parse.quote(path)}"
        )
        try:
            data = self.fetch(url, None, MAX_FILE_BYTES)
        except BusyError as busy:  # the same file by GitHub's API, which has an hourly limit
            log.warning("%s for %s; asking GitHub's API", busy, path)
            other = f"https://api.github.com/repos/{check_repo(repo)}/git/blobs/{sha}"
            try:
                data = self.fetch(other, "application/vnd.github.raw+json", MAX_FILE_BYTES)
            except SourceError as exc:
                raise SourceError(f"{path}: {busy}; {exc}") from exc
        if blob_sha(data) != sha:
            raise SourceError(f"{path}: what was downloaded is not the file in the repository")
        self._store(stored, data)
        return data

    def _store(self, path: Path, data: bytes) -> None:
        """The cache only saves time, so a full disk or a locked file is not an error."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle, name = tempfile.mkstemp(dir=path.parent)
            with os.fdopen(handle, "wb") as fh:
                fh.write(data)
            os.replace(name, path)
        except OSError as exc:
            log.warning("could not write the skill cache: %s", exc)

    def prune(self, *, days: float = 14) -> None:
        oldest = time.time() - days * 86400
        for path in [*self.cache.glob("*.json"), *(self.cache / "files").glob("*")]:
            try:
                if path.stat().st_mtime < oldest:
                    path.unlink()
            except OSError:
                continue

    def clear(self) -> None:
        shutil.rmtree(self.cache, ignore_errors=True)


def _checked(commit: str) -> str:
    if not _SHA.match(commit):
        raise SourceError("the repository's commit id is unusable")
    return commit


def _read_tree(path: Path, repo: str) -> RepoTree | None:
    try:
        if time.time() - path.stat().st_mtime > CACHE_SECONDS:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        files = [SkillFile(path=p, sha=s, executable=x) for p, s, x in data["files"]]
        return RepoTree(repo, _checked(data["commit"]), files, set(data["links"]))
    except (OSError, ValueError, KeyError, TypeError, SourceError):
        return None


def _info(item: dict[str, Any]) -> RepoInfo:
    license_ = item.get("license")
    spdx = license_.get("spdx_id") if isinstance(license_, dict) else None
    return RepoInfo(
        repo=str(item["full_name"]),
        stars=item.get("stargazers_count"),
        license=str(spdx) if spdx and spdx != "NOASSERTION" else None,
        pushed_at=item.get("pushed_at"),
        archived=bool(item.get("archived")),
        description=str(item.get("description") or ""),
    )


def parse_directory(output: str) -> list[Hit]:
    """The lines ``owner/repo@skill  27.1K installs`` of ``skills find``."""
    hits: list[Hit] = []
    for line in _ANSI.sub("", output).splitlines():
        found = _FOUND.match(line.strip())
        if not found or not _REPO.match(found["repo"]):
            continue
        scale = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[found["unit"]]
        try:
            installs = round(float(found["count"].replace(",", "")) * scale)
        except ValueError:
            continue
        hits.append(Hit(found["repo"], found["skill"], installs))
    return hits
