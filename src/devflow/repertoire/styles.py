"""The styles a request can name: how a model, an effect, an animation, a place, its
light or an interface looks, and how a game sounds.

The built-in ones are in ``catalogue``, one file for each kind, with their pictures, clips
and sounds in the web interface's own files. The user's are in the DevFlow home, one folder
each, with the picture beside the description; one that cannot be read is left out with a
note and never stops anything.
"""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Literal, get_args

import pydantic
from pydantic import Field, field_validator

from devflow.core.redaction import contains_secret
from devflow.domain.models import Record
from devflow.errors import NotFoundError, ValidationError
from devflow.repertoire import FOLDER, to_trash

Kind = Literal["model", "vfx", "animation", "world", "light", "ui", "sound"]
KINDS: tuple[Kind, ...] = get_args(Kind)
PER_KIND = 2  # styles of one kind that one request can name
FILE = "style.json"
CATALOGUE = Path(__file__).parent / "catalogue"
PICTURES = Path(__file__).parent.parent / "web" / "static" / "styles"
PICTURE_ENDINGS = (".jpg", ".jpeg", ".png", ".webp")
MAX_PICTURE = 5 * 1024 * 1024
MAX_RECIPE = 6_000
_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_DEVICE = re.compile(r"con|prn|aux|nul|com\d|lpt\d")  # names Windows keeps for itself


class Words(Record):
    en: str = Field(min_length=1)
    it: str = Field(min_length=1)


class Style(Record):
    id: str
    kind: Kind
    title: Words
    about: Words
    keywords: list[str] = Field(default_factory=list)
    say: Words  # what the user writes to ask for it
    recipe: str = Field(min_length=1)
    guide: str = ""
    picture: str = ""
    clip: str = ""
    sound: str = ""  # heard only when somebody presses play

    @field_validator("id")
    @classmethod
    def _plain_id(cls, value: str) -> str:
        if not usable_id(value):
            raise ValueError("small letters, digits and hyphens only")
        return value

    @field_validator("picture", "clip", "sound")
    @classmethod
    def _beside_it(cls, value: str) -> str:
        if value and not re.fullmatch(r"\w[\w-]*(\.\w+)+", value):
            raise ValueError("the plain name of a file, without a folder")
        return value

    @property
    def heading(self) -> str:
        return f"{self.title.en} ({self.id})"


def usable_id(value: str) -> bool:
    """Whether it can name a folder everywhere, on Windows too."""
    return len(value) <= 64 and bool(_ID.fullmatch(value)) and not _DEVICE.fullmatch(value)


def made_id(value: object) -> str:
    """A usable id out of what was given, or an error that says what is wrong."""
    made = re.sub(r"[^a-z0-9]+", "-", folded(str(value or ""))).strip("-")[:64].strip("-")
    if not usable_id(made):
        raise ValidationError("give it an id such as cartoon-smoke: letters, digits and hyphens")
    return made


def folded(text: str) -> str:
    """Only the words, without accents and capital letters, one space apart."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    kept = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", kept))


def named_in(text: str, styles: list[Style], *, fitting: set[str] | None = None) -> list[Style]:
    """The styles whose keywords or title occur in the text as whole words, longest first.

    Words inside a longer match of the same kind do not count again: "anime ink" does not
    also name plain "anime". Where the same words name styles of several kinds, those of the
    ``fitting`` kinds count, if there is one."""
    said = f" {folded(text)} "
    found: list[tuple[int, int, Style]] = []  # length, place, style
    for style in styles:
        for words in {folded(w) for w in (*style.keywords, style.title.en, style.title.it)}:
            at = said.find(f" {words} ") if words else -1
            while at >= 0:
                found.append((len(words), at, style))
                at = said.find(f" {words} ", at + 1)
    found.sort(key=lambda f: (-f[0], f[1]))
    shared: dict[tuple[int, int], set[str]] = {}
    for length, at, style in found:
        shared.setdefault((at, length), set()).add(style.kind)
    taken: list[tuple[str, int, int]] = []
    out: list[Style] = []
    for length, at, style in found:
        if fitting and style.kind not in fitting and shared[at, length] & fitting:
            continue
        inside = any(
            kind == style.kind and a <= at and at + length <= a + n and n > length
            for kind, a, n in taken
        )
        if inside or style in out or sum(s.kind == style.kind for s in out) == PER_KIND:
            continue
        taken.append((style.kind, at, length))
        out.append(style)
    return out


def _read(path: Path) -> Style:
    return Style.model_validate_json(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def built_in() -> tuple[Style, ...]:
    return tuple(
        Style.model_validate(entry)
        for kind in KINDS
        for entry in json.loads((CATALOGUE / f"{kind}.json").read_text(encoding="utf-8"))
    )


class Styles:
    """The catalogue of one DevFlow home. An own style takes the place of a built-in one with
    the same id until it is removed."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.root = home / FOLDER / "styles"

    def own(self) -> tuple[list[Style], list[str]]:
        """The user's own styles, and why others could not be read."""
        styles: list[Style] = []
        notes: list[str] = []
        for file in sorted(self.root.glob(f"*/{FILE}")):
            if file.parent.name.startswith("."):  # one that is being saved right now
                continue
            try:
                style = _read(file)
            except (OSError, ValueError) as exc:
                notes.append(f"{file.parent.name}: {_reason(exc)}")
                continue
            if style.id != file.parent.name:
                notes.append(f"{file.parent.name}: its id is {style.id}, not its folder's name")
                continue
            styles.append(style)
        return styles, notes

    def all(self) -> list[Style]:
        own = self.own()[0]
        mine = {s.id for s in own}
        return [*own, *(s for s in built_in() if s.id not in mine)]

    def get(self, style_id: str) -> Style:
        for style in self.all():
            if style.id == style_id:
                return style
        raise NotFoundError(f"there is no style {style_id!r}")

    def file(self, style: Style, name: str) -> Path | None:
        """Where the style's picture, clip or sound is, when there is one."""
        if not name:
            return None
        own = self.root / style.id
        folder = own if (own / FILE).is_file() else PICTURES
        return folder / name if (folder / name).is_file() else None

    def save(self, style: Style, picture: Path | None = None) -> Style:
        """Keep an own style; the same id again replaces it, the old one goes to the trash."""
        if contains_secret(style.model_dump_json()):
            raise ValidationError("the style contains something that looks like a password or key")
        if len(style.recipe) > MAX_RECIPE:
            raise ValidationError(f"the recipe is longer than {MAX_RECIPE} characters")
        if picture is not None:
            ending = picture.suffix.lower()
            if ending not in PICTURE_ENDINGS or picture.stat().st_size > MAX_PICTURE:
                raise ValidationError("the picture must be a .jpg, .png or .webp of at most 5 MB")
            style = style.model_copy(update={"picture": f"picture{ending}"})
        self.root.mkdir(parents=True, exist_ok=True)
        new = self.root / f".new-{uuid.uuid4().hex[:8]}"
        new.mkdir()
        try:
            (new / FILE).write_text(style.model_dump_json(indent=2), encoding="utf-8")
            if picture is not None:
                shutil.copyfile(picture, new / style.picture)
            target = self.root / style.id
            if target.exists():
                to_trash(self.home, target, f"style-{style.id}")
            new.rename(target)
        finally:
            shutil.rmtree(new, ignore_errors=True)
        return style

    def remove(self, style_id: str) -> None:
        folder = self.root / style_id
        if not usable_id(style_id) or not folder.is_dir():
            raise NotFoundError(f"there is no style of your own called {style_id!r}")
        to_trash(self.home, folder, f"style-{style_id}")


def _reason(exc: Exception) -> str:
    if isinstance(exc, pydantic.ValidationError):
        first = exc.errors()[0]
        return ": ".join(filter(None, (".".join(str(p) for p in first["loc"]), first["msg"])))
    return str(exc)
