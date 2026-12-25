"""``devflow mcp-server library``: the library and the styles, for the model that works.

It reads the user's library and adds to it, copies items into the project, and writes down
lessons. It never changes a file that is there: neither in the project nor in the library.
"""

from __future__ import annotations

import base64
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pydantic

from devflow.domain.models import Task
from devflow.errors import DevFlowError
from devflow.experience.service import ExperienceService
from devflow.mcp.server import text
from devflow.orchestrator.areas import AREAS
from devflow.policy.inline import Notify
from devflow.repertoire import library as library_mod
from devflow.repertoire.library import Library, new_item
from devflow.repertoire.styles import KINDS, Style, Styles, Words, made_id
from devflow.storage.db import Database
from devflow.storage.repositories import projects as projects_repo

INSTRUCTIONS = (
    "Reusable pieces and styles from all of the user's projects. Paths are relative to the project."
)
SAVED_EVENT = "library.saved"
MAX_TEXT = 24_000  # characters of an item's files in one answer
MAX_SHOWN_PICTURE = 1_500_000

_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
_TEXT = {"type": "string"}
_LIST = {"type": "array", "items": {"type": "string"}}


def _tool(name: str, about: str, hints: dict[str, Any], given: dict[str, Any], *need: str) -> Any:
    schema = {"type": "object", "properties": given, "required": list(need)}
    return {"name": name, "description": about, "inputSchema": schema, "annotations": hints}


TOOLS: list[dict[str, Any]] = [
    _tool(
        "library_search",
        "Find reusable pieces by English words.",
        _READ,
        {"query": _TEXT, "kind": {**_TEXT, "enum": list(library_mod.KINDS)}},
        "query",
    ),
    _tool("library_get", "How to use a piece, and its files.", _READ, {"id": _TEXT}, "id"),
    _tool(
        "library_add_to_project",
        "Copy a piece's files into a folder. Different files there stay and are reported.",
        _WRITE,
        {"id": _TEXT, "folder": _TEXT},
        "id",
        "folder",
    ),
    _tool(
        "library_save",
        "Keep something general for other projects. The same id again adds a version.",
        _WRITE,
        {
            "id": {**_TEXT, "description": "e.g. round-timer"},
            "kind": {**_TEXT, "enum": list(library_mod.KINDS)},
            "title": _TEXT,
            "about": {**_TEXT, "description": "what it does, in one or two sentences"},
            "use": {**_TEXT, "description": "how to use it, a few lines"},
            "tags": _LIST,
            "files": {**_LIST, "description": "files or folders, 5 MB at most"},
            "styles": {**_LIST, "description": "ids of styles it fits"},
        },
        *("id", "kind", "title", "about", "use", "tags", "files"),
    ),
    _tool("library_style", "A style's recipe and picture.", _READ, {"id": _TEXT}, "id"),
    _tool(
        "library_save_style",
        "Keep a style, when the user asks to remember one.",
        _WRITE,
        {
            "id": _TEXT,
            "kind": {**_TEXT, "enum": list(KINDS)},
            "title": {**_TEXT, "description": "in the user's language"},
            "about": {**_TEXT, "description": "how it looks, one sentence, in their language"},
            "keywords": {**_LIST, "description": "words they would ask for it with"},
            "recipe": {**_TEXT, "description": "exact instructions in English to make it again"},
            "picture": {**_TEXT, "description": ".jpg, .png or .webp that shows it"},
        },
        *("id", "kind", "title", "about", "keywords", "recipe"),
    ),
    _tool(
        "library_lesson",
        "Note what later work should know: a general rule in English and what showed it.",
        _WRITE,
        {
            "statement": _TEXT,
            "evidence": _TEXT,
            "area": {**_TEXT, "enum": [a.id for a in AREAS]},
            "style": {**_TEXT, "description": "a style's id"},
        },
        "statement",
        "evidence",
    ),
]


class LibraryTools:
    name = "devflow-library"
    instructions = INSTRUCTIONS
    tools = TOOLS
    workers = 1

    def __init__(
        self,
        db: Database,
        *,
        root: Path,
        task: Task | None = None,
        tell: Callable[[str, dict[str, Any]], None] = lambda kind, payload: None,
    ) -> None:
        """``task``: the work that asks, for the counts. ``tell`` records what it saved."""
        self.db = db
        self.library = Library(db)
        self.styles = Styles(db.path.parent)
        self.root = root
        self.task = task
        self.tell = tell

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        works: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "library_search": self._search,
            "library_get": self._get,
            "library_add_to_project": self._add,
            "library_save": self._save,
            "library_style": self._style,
            "library_save_style": self._save_style,
            "library_lesson": self._lesson,
        }
        if name not in works:
            return text(f"unknown tool {name}", error=True)
        return works[name](args)

    def _used(self, item_id: str) -> None:
        if self.task is not None:
            self.library.note_use(item_id, self.task.id)

    def _search(self, args: dict[str, Any]) -> dict[str, Any]:
        found = self.library.search(_said(args, "query"), args.get("kind"))
        if not found:
            return text("nothing like it in the library")
        return text(
            "\n".join(
                f"- {e.item.id} ({e.item.kind}): {e.item.title}. {e.item.about}"
                + f" Used {e.uses} times, rating {e.rating:+d}." * bool(e.uses)
                for e in found
            )
        )

    def _get(self, args: dict[str, Any]) -> dict[str, Any]:
        entry = self.library.get(_said(args, "id"))
        item = entry.item
        parts = [f"# {item.title} ({item.id})\n\n{item.about}\n\n{item.use}"]
        left = MAX_TEXT
        for name in item.files:
            path = entry.folder / name
            try:
                written = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                parts.append(f"## {name}\n\n(not a text, {path.stat().st_size // 1024 + 1} KB)")
                continue
            if len(written) > left:
                parts.append(f"## {name}\n\n(too long to show: add it to the project to read it)")
                continue
            left -= len(written)
            parts.append(f"## {name}\n\n{written}")
        self._used(item.id)
        return text("\n\n".join(parts))

    def _add(self, args: dict[str, Any]) -> dict[str, Any]:
        item_id = _said(args, "id")
        done = self.library.add_to_project(item_id, self.root, str(args.get("folder") or ""))
        self._used(item_id)
        lines = [
            f"{says}: {', '.join(done[state])}"
            for state, says in (
                ("written", "copied"),
                ("same", "there already"),
                ("different", "NOT copied, a different file is there"),
            )
            if done[state]
        ]
        return text("\n".join(lines) or "this piece has no files")

    def _save(self, args: dict[str, Any]) -> dict[str, Any]:
        item = new_item(
            id=made_id(args.get("id")),
            **{k: _said(args, k) for k in ("kind", "title", "about", "use")},
            tags=_several(args, "tags"),
            files=_several(args, "files"),
            styles=[s for s in _several(args, "styles") if s in {x.id for x in self.styles.all()}],
            origin=self._origin(),
        )
        entry = self.library.save(item, self.root, task_id=self.task.id if self.task else None)
        self.tell(SAVED_EVENT, {"id": item.id, "title": item.title, "version": entry.versions[0]})
        return text(f"saved {item.id}, version {entry.versions[0]}: {', '.join(entry.item.files)}")

    def _origin(self) -> dict[str, str]:
        if self.task is None:
            return {}
        origin = {"task_id": self.task.id}
        if self.task.project_id:
            with self.db.read() as conn:
                origin["project"] = projects_repo.get(conn, self.task.project_id).name
        return origin

    def _style(self, args: dict[str, Any]) -> dict[str, Any]:
        style = self.styles.get(_said(args, "id"))
        said = f"# {style.heading}\n\n{style.about.en}\n\n{style.recipe}"
        if style.guide:
            said += f"\n\nMethods for it: the {style.guide} skill."
        answer = text(said)
        picture = self.styles.file(style, style.picture)
        if picture is not None and picture.stat().st_size <= MAX_SHOWN_PICTURE:
            kind = {".png": "image/png", ".webp": "image/webp"}
            answer["content"].append(
                {
                    "type": "image",
                    "data": base64.b64encode(picture.read_bytes()).decode("ascii"),
                    "mimeType": kind.get(picture.suffix.lower(), "image/jpeg"),
                }
            )
        return answer

    def _save_style(self, args: dict[str, Any]) -> dict[str, Any]:
        title, about = _said(args, "title"), _said(args, "about")
        picture = None
        if args.get("picture"):
            picture = (self.root / str(args["picture"])).resolve()
            if not picture.is_relative_to(self.root.resolve()) or not picture.is_file():
                raise DevFlowError(f"there is no picture {args['picture']} in the project")
        try:
            style = Style(
                id=made_id(args.get("id")),
                kind=args.get("kind"),
                title=Words(en=title, it=title),
                about=Words(en=about, it=about),
                keywords=_several(args, "keywords"),
                say=Words(en=f"in the {title} style", it=f"in stile {title}"),
                recipe=_said(args, "recipe"),
            )
        except pydantic.ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first["loc"])
            raise DevFlowError(f"{where}: {first['msg']}") from exc
        self.styles.save(style, picture)
        return text(f"saved the style {style.id}; the user finds it on the Repertoire page")

    def _lesson(self, args: dict[str, Any]) -> dict[str, Any]:
        if self.task is None:
            raise DevFlowError("lessons are kept only for a task of DevFlow")
        area, style = args.get("area"), args.get("style")
        report = ExperienceService(self.db).propose(
            self.task,
            _said(args, "statement"),
            _said(args, "evidence"),
            area=area if area in {a.id for a in AREAS} else None,
            style=style if style in {s.id for s in self.styles.all()} else None,
        )
        if report.rejected:
            raise DevFlowError(f"not kept: {report.rejected[0]['reason']}")
        return text("known already" if report.duplicates else "noted")


def _said(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DevFlowError(f"say `{key}`")
    return value.strip()


def _several(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key)
    return [str(v).strip() for v in value if str(v).strip()] if isinstance(value, list) else []
