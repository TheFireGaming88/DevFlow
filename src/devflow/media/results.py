"""The pictures, videos and sounds a task made, for the user to see where they asked for them.

Only files the task really made can be reached this way: those the media tools wrote, and
media files among the ones it changed, inside the folder it worked in.
"""

from __future__ import annotations

import hashlib
import mimetypes
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from devflow.domain.models import Task
from devflow.errors import DevFlowError
from devflow.media.files import MADE, PICTURES, SOUNDS, Places
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import outcomes as outcomes_repo

EVENT = "media.made"  # a media tool wrote a file
FINISHED_EVENT = "media.finished"  # which files the answer calls the result
MAX_SHOWN = 24


@dataclass(frozen=True)
class Made:
    id: str
    name: str  # as the project calls it, such as media/trailer.mp4
    kind: str  # picture, video or sound
    path: Path
    size: int

    @property
    def media_type(self) -> str:
        return mimetypes.guess_type(self.path.name)[0] or "application/octet-stream"


def of_task(conn: sqlite3.Connection, task: Task, folder: Path | None) -> list[Made]:
    """What the answer calls the result; else every piece, newest last, without what went
    into another one."""
    if folder is None or not folder.is_dir():
        return []
    finished = events_repo.payloads(conn, task.id, FINISHED_EVENT)
    chosen = _found(Places(folder), finished[-1].get("files") or [] if finished else [])
    if chosen:
        return chosen[:MAX_SHOWN]
    names: dict[str, None] = {}
    used: set[str] = set()
    outcome = outcomes_repo.get(conn, task.id)
    for name in outcome.changed_files if outcome else []:
        if Path(name).suffix.lower() in MADE:
            names[name] = None
    for payload in events_repo.payloads(conn, task.id, EVENT):
        name = str(payload.get("file"))
        names.pop(name, None)
        names[name] = None
        used.discard(name)
        used.update(str(n) for n in payload.get("used") or [])
    return _found(Places(folder), [n for n in names if n not in used])[-MAX_SHOWN:]


def _found(places: Places, names: Iterable[object]) -> list[Made]:
    out: dict[Path, Made] = {}
    for given in names:
        try:
            path = places.source(given)
            size = path.stat().st_size
        except (DevFlowError, OSError):  # moved, deleted, never there or not the project's
            continue
        ending = path.suffix.lower()
        if ending not in MADE:
            continue
        kind = "picture" if ending in PICTURES else "sound" if ending in SOUNDS else "video"
        name = places.named(path)
        key = hashlib.sha256(name.encode()).hexdigest()[:16]
        out.setdefault(path, Made(key, name, kind, path, size))
    return list(out.values())
