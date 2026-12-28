"""The library: reusable things Claude made, or that came with DevFlow, for every project.

An item is a folder with ``item.json`` and its files. The ones that came with DevFlow are in
``repertoire/library/<id>``. The user's are in the DevFlow home under
``repertoire/library/<id>/versions/<n>``: saving an id again adds a version, the newest
counts, and nothing is overwritten.
"""

from __future__ import annotations

import filecmp
import shutil
import uuid
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any, Literal, get_args

import pydantic
from pydantic import Field

from devflow.core.clock import utcnow_iso
from devflow.core.logging_setup import get_logger
from devflow.core.redaction import contains_secret
from devflow.domain.models import Record
from devflow.errors import NotFoundError, ValidationError
from devflow.repertoire import FOLDER, to_trash
from devflow.repertoire.styles import folded, usable_id
from devflow.skills.inspect import safe_path, same_place
from devflow.storage.db import Database
from devflow.storage.repositories import library as uses_repo

log = get_logger("library")

Kind = Literal[
    "code",
    "model",
    "material",
    "vfx",
    "animation",
    "world",
    "light",
    "sound",
    "ui",
    "video",
    "other",
]
KINDS: tuple[Kind, ...] = get_args(Kind)
FILE = "item.json"
MAX_BYTES = 5 * 1024 * 1024
MAX_FILES = 40
SHIPPED = Path(__file__).parent / "library"


class Item(Record):
    id: str
    kind: Kind
    title: str = Field(min_length=1, max_length=120)
    about: str = Field(min_length=1, max_length=600)
    tags: list[str] = Field(default_factory=list, max_length=40)
    use: str = Field(min_length=1, max_length=4_000)
    files: list[str] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    # Where an own item came from: project, task_id, at.
    origin: dict[str, str] = Field(default_factory=dict)


class Entry(Record):
    """An item as it stands in the library."""

    item: Item
    folder: Path
    own: bool
    versions: list[int] = Field(default_factory=list)  # newest first
    uses: int = 0
    rating: int = 0

    def summary(self) -> dict[str, Any]:
        """What the page shows; no paths of this computer."""
        return {
            **self.item.model_dump(),
            "own": self.own,
            "versions": self.versions,
            "uses": self.uses,
            "rating": self.rating,
            "bytes": sum(
                p.stat().st_size for f in self.item.files if (p := self.folder / f).is_file()
            ),
        }


def _read(folder: Path) -> Item | None:
    try:
        return Item.model_validate_json((folder / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("the library item in %s cannot be read: %s", folder, exc)
        return None


@lru_cache(maxsize=1)
def shipped() -> tuple[Entry, ...]:
    folders = sorted(f.parent for f in SHIPPED.glob(f"*/{FILE}"))
    return tuple(
        Entry(item=item, folder=folder, own=False)
        for folder in folders
        if (item := _read(folder)) is not None
    )


class Library:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.home = db.path.parent
        self.root = self.home / FOLDER / "library"

    # --- reading -----------------------------------------------------------------------

    def _versions(self, item_id: str) -> list[int]:
        found = (self.root / item_id / "versions").glob("*")
        return sorted((int(p.name) for p in found if p.name.isdigit()), reverse=True)

    def all(self) -> list[Entry]:
        """Every item with its counts; an own one takes the place of a shipped one."""
        own = []
        for folder in sorted(self.root.glob("*")):
            versions = self._versions(folder.name)
            for number in versions:  # the newest that can be read
                item = _read(folder / "versions" / str(number))
                if item is not None and item.id == folder.name:
                    place = folder / "versions" / str(number)
                    own.append(Entry(item=item, folder=place, own=True, versions=versions))
                    break
        mine = {e.item.id for e in own}
        entries = [*own, *(e for e in shipped() if e.item.id not in mine)]
        with self.db.read() as conn:
            counts = uses_repo.counts(conn)
        return [
            e.model_copy(update=dict(zip(("uses", "rating"), counts[e.item.id], strict=True)))
            if e.item.id in counts
            else e
            for e in entries
        ]

    def get(self, item_id: str) -> Entry:
        for entry in self.all():
            if entry.item.id == item_id:
                return entry
        raise NotFoundError(f"there is nothing called {item_id!r} in the library")

    def search(self, query: str, kind: str | None = None, *, limit: int = 8) -> list[Entry]:
        """The items that match best; without words the best rated and most used."""
        words = folded(query).split()
        scored = []
        for entry in self.all():
            if kind and entry.item.kind != kind:
                continue
            score = _score(entry.item, words)
            if score or not words:
                scored.append((score, entry.rating, entry.uses, entry))
        scored.sort(key=lambda s: s[:3], reverse=True)
        return [s[3] for s in scored[:limit]]

    # --- writing -----------------------------------------------------------------------

    def save(self, item: Item, root: Path, *, task_id: str | None = None) -> Entry:
        """Keep the files of ``root`` that ``item.files`` names as the item's next version."""
        if not usable_id(item.id):
            raise ValidationError("the id must be small letters, digits and hyphens")
        if contains_secret(item.model_dump_json()):
            raise ValidationError("the description contains what looks like a password or key")
        sources = _sources(root, item.files)
        names = _without_shared_folder([p.relative_to(root.resolve()) for p in sources])
        self._check(sources, names)
        item = item.model_copy(update={"files": names})
        versions = self.root / item.id / "versions"
        versions.mkdir(parents=True, exist_ok=True)
        new = versions / f".new-{uuid.uuid4().hex[:8]}"
        try:
            for source, name in zip(sources, names, strict=True):
                (new / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, new / name)
            (new / FILE).write_text(item.model_dump_json(indent=2), encoding="utf-8")
            number = max(self._versions(item.id), default=0) + 1
            while True:
                try:
                    new.rename(versions / str(number))
                    break
                except OSError:  # another program saved this number in between
                    if not (versions / str(number)).exists():
                        raise
                    number += 1
        finally:
            shutil.rmtree(new, ignore_errors=True)
        if task_id:
            self.note_use(item.id, task_id)
        return self.get(item.id)

    @staticmethod
    def _check(sources: list[Path], names: list[str]) -> None:
        if len(names) > MAX_FILES:
            raise ValidationError(f"at most {MAX_FILES} files fit into one item")
        if sum(p.stat().st_size for p in sources) > MAX_BYTES:
            raise ValidationError(f"the files are larger than {MAX_BYTES // 1024 // 1024} MB")
        for name in names:
            if not safe_path(name) or name.casefold() == FILE:
                raise ValidationError(f"rename {name!r}: this name does not work everywhere")
        twin = same_place(names)
        if twin is not None:
            raise ValidationError(f"{twin!r} would replace another file on Windows; rename one")
        for source, name in zip(sources, names, strict=True):
            try:
                written = source.read_text(encoding="utf-8")
            except UnicodeDecodeError:  # not a text
                continue
            if contains_secret(written):
                raise ValidationError(f"{name} contains what looks like a password or key")

    def add_to_project(self, item_id: str, root: Path, folder: str) -> dict[str, list[str]]:
        """Copy the item's newest files into a folder of the project. A different file that is
        there already stays as it is and is named in ``different``."""
        entry = self.get(item_id)
        root = root.resolve()
        target = (root / (folder.strip() or ".")).resolve()
        if not target.is_relative_to(root) or _hidden(target.relative_to(root)):
            raise ValidationError(f"{folder} is outside the project")
        done: dict[str, list[str]] = {"written": [], "same": [], "different": []}
        for name in entry.item.files:
            source, place = entry.folder / name, target / name
            if not place.resolve().is_relative_to(root):
                raise ValidationError(f"{place.relative_to(root)} leads out of the project")
            if place.exists():
                same = place.is_file() and filecmp.cmp(source, place, shallow=False)
                state = "same" if same else "different"
            else:
                place.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, place)
                state = "written"
            done[state].append(place.relative_to(root).as_posix())
        return done

    def remove(self, item_id: str) -> None:
        folder = self.root / item_id
        if not usable_id(item_id) or not folder.is_dir():
            raise NotFoundError(f"there is nothing of your own called {item_id!r} in the library")
        to_trash(self.home, folder, f"library-{item_id}")

    def note_use(self, item_id: str, task_id: str) -> None:
        with self.db.transaction() as conn:
            uses_repo.note_use(conn, item_id, task_id)


def new_item(**given: Any) -> Item:
    """An item from what a tool was given, or an error that says what is wrong."""
    try:
        return Item.model_validate({**given, "origin": {**given["origin"], "at": utcnow_iso()}})
    except pydantic.ValidationError as exc:
        first = exc.errors()[0]
        raise ValidationError(f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}") from exc


def _score(item: Item, words: list[str]) -> int:
    """How well the words match. An ending more or less, as in a plural, still counts."""
    places = (
        (4, folded(f"{item.title} {item.id}")),
        (3, folded(" ".join([*item.tags, *item.styles]))),
        (2, item.kind),
        (1, folded(item.about)),
    )
    return sum(
        max((worth for worth, text in places if _says(text.split(), word)), default=0)
        for word in words
    )


def _says(text: list[str], word: str) -> bool:
    return any(
        word == other
        or (min(len(word), len(other)) > 3 and (word.startswith(other) or other.startswith(word)))
        for other in text
    )


def _hidden(path: Path) -> bool:
    return any(part.startswith(".") for part in path.parts)


def _sources(root: Path, names: list[str]) -> list[Path]:
    """The named files; a folder stands for everything in it."""
    root = root.resolve()
    found: dict[Path, None] = {}
    for name in names:
        path = (root / name).resolve()
        if not path.is_relative_to(root) or _hidden(path.relative_to(root)):
            raise ValidationError(f"{name} is outside the project")
        if path == root:
            raise ValidationError("name the files to save, not the whole project")
        if not path.exists():
            raise ValidationError(f"there is no file {name} in the project")
        inside = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
        for file in inside:
            if not file.resolve().is_relative_to(root):
                raise ValidationError(f"{file.relative_to(root)} leads out of the project")
            if not _hidden(file.relative_to(root)):
                found[file] = None
            if len(found) > MAX_FILES:
                raise ValidationError(f"at most {MAX_FILES} files fit into one item")
    if not found:
        raise ValidationError("name the files to save")
    return list(found)


def _without_shared_folder(paths: list[Path]) -> list[str]:
    """``src/kit/a.luau`` and ``src/kit/fx/b.luau`` become ``a.luau`` and ``fx/b.luau``."""
    parents = [p.parent.parts for p in paths]
    shared = 0
    while all(len(p) > shared and p[shared] == parents[0][shared] for p in parents):
        shared += 1
    return [PurePosixPath(*p.parts[shared:]).as_posix() for p in paths]
