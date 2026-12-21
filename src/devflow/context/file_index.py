"""Index of a project's files for context retrieval (spec 5.4, CTX-004).

DevFlow lists the project's files (``git ls-files`` in a git work tree, so ignored
files stay out; otherwise a bounded walk), records size, modification time and
language, and reads the names each source file defines with plain regular
expressions (MOD-004: deterministic code, no model call). A keyword index over path
words and those names lets a run's context name the files a request is about.

The refresh is incremental: only files whose size or modification time changed are
read again, so it can run before every context build.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from devflow.core.clock import utcnow_iso
from devflow.core.logging_setup import get_logger
from devflow.errors import DevFlowError
from devflow.inspection.files import SKIP_DIRS
from devflow.storage.db import Database
from devflow.storage.repositories import project_files as files_repo
from devflow.storage.repositories.project_files import IndexedFile
from devflow.vcs.git import GitRepo

log = get_logger("file_index")

MAX_READ_BYTES = 512_000  # larger files are indexed by path only
MAX_SYMBOLS = 40

LANGUAGES = {
    ".luau": "luau",
    ".lua": "lua",
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".md": "markdown",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
}
# Rojo's own file kinds, by full suffix.
ROJO_KINDS = (
    (".project.json", "rojo project"),
    (".model.json", "rojo model"),
    (".meta.json", "rojo meta"),
)

_LUA = [
    re.compile(r"^\s*(?:local\s+)?function\s+([A-Za-z_][\w.:]*)\s*\(", re.M),
    re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_]\w*)", re.M),
]
_PYTHON = [
    re.compile(r"^(?: {4})?(?:async\s+)?def\s+([A-Za-z_]\w*)", re.M),
    re.compile(r"^(?: {4})?class\s+([A-Za-z_]\w*)", re.M),
]
_JS = [
    re.compile(
        r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)", re.M
    ),
    re.compile(
        r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)", re.M
    ),
    re.compile(r"^\s*export\s+(?:const|let|var|type|interface|enum)\s+([A-Za-z_$][\w$]*)", re.M),
]
PATTERNS = {
    "luau": _LUA,
    "lua": _LUA,
    "python": _PYTHON,
    "javascript": _JS,
    "typescript": _JS,
}
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


@dataclass(frozen=True)
class IndexStats:
    total: int
    added: int
    updated: int
    removed: int
    truncated: bool
    source: str  # "git" or "walk"


def language_of(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1].lower()
    for suffix, kind in ROJO_KINDS:
        if name.endswith(suffix):
            return kind
    return LANGUAGES.get(os.path.splitext(name)[1])


def symbols_in(text: str, language: str | None) -> list[str]:
    hits: list[tuple[int, str]] = []
    for pattern in PATTERNS.get(language or "", []):
        hits.extend((m.start(1), m.group(1)) for m in pattern.finditer(text))
    found: list[str] = []
    for _, name in sorted(hits):  # in the order they are defined
        if name not in found:
            found.append(name)
    return found[:MAX_SYMBOLS]


def terms_for(path: str, symbols: list[str]) -> str:
    """Words for the keyword index: path parts and names, split at case changes."""
    words: list[str] = []
    for part in re.split(r"[/\\._\-:\s]+", " ".join([path, *symbols])):
        if not part:
            continue
        words.append(part)
        pieces = _CAMEL.findall(part)
        if len(pieces) > 1:
            words.extend(pieces)
    return " ".join(words)


def _listed(root: Path, max_files: int) -> tuple[list[str], str, bool]:
    try:
        paths = GitRepo(root).list_files()
        source = "git"
    except DevFlowError:
        paths, source = [], "walk"
        for current, dirs, names in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            rel = Path(current).relative_to(root).as_posix()
            for name in sorted(names):
                paths.append(name if rel == "." else f"{rel}/{name}")
            if len(paths) > max_files:
                break
    # Installed packages and build output are not the project's code.
    paths = [p for p in paths if not any(seg in SKIP_DIRS for seg in p.split("/")[:-1])]
    truncated = len(paths) > max_files
    return sorted(paths)[:max_files], source, truncated


def _read(full: Path, size: int, language: str | None) -> list[str]:
    if language not in PATTERNS or size > MAX_READ_BYTES:
        return []
    try:
        data = full.read_bytes()
    except OSError:
        return []
    if b"\0" in data[:8192]:
        return []
    return symbols_in(data.decode("utf-8", "replace"), language)


def refresh(db: Database, project_id: str, root: Path, *, max_files: int = 20_000) -> IndexStats:
    """Bring the project's file index up to date with its folder."""
    paths, source, truncated = _listed(root, max_files)
    with db.read() as conn:
        known = files_repo.stored(conn, project_id)
    changed: list[tuple[IndexedFile, str]] = []
    present: set[str] = set()
    added = updated = 0
    for rel in paths:
        full = root / rel
        try:
            st = full.stat()
        except OSError:
            continue  # deleted from the work tree but still in git's index
        if not full.is_file():
            continue
        present.add(rel)
        before = known.get(rel)
        if before and before[1] == st.st_size and before[2] == st.st_mtime_ns:
            continue
        language = language_of(rel)
        symbols = _read(full, st.st_size, language)
        item = IndexedFile(rel, st.st_size, st.st_mtime_ns, language, symbols)
        changed.append((item, terms_for(rel, item.symbols)))
        if before:
            updated += 1
        else:
            added += 1
    gone = [p for p in known if p not in present]
    if changed or gone:
        now = utcnow_iso()
        with db.transaction() as conn:
            for item, terms in changed:
                files_repo.put(conn, project_id, item, terms, now)
            files_repo.remove(conn, project_id, gone)
    return IndexStats(len(present), added, updated, len(gone), truncated, source)


def refresh_quietly(db: Database, project_id: str, root: str | None, *, max_files: int) -> None:
    """Refresh before a context build; a failure is logged, never raised."""
    if not root:
        return
    path = Path(root)
    if not path.is_dir():
        return
    try:
        refresh(db, project_id, path, max_files=max_files)
    except (DevFlowError, OSError) as exc:
        log.warning("file index of project %s not refreshed: %s", project_id, exc)
