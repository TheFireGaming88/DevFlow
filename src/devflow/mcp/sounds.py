"""Recordings and music with a free licence: the shipped kits first, then more from outside.

The kits (sound-kit, sound-kit-music) lie in DevFlow's own library, all CC0 or public domain.
``more.json`` lists the recordings of the USC and Sunset Editorial effects collection at the
Internet Archive (CC0, licences read on 2026-12-26), so looking there sends nothing; only a
chosen recording is fetched. Wikimedia Commons is asked with the words of the search. From
there only CC0, public domain and CC BY are taken: other licences carry duties a game or a
video would easily break.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import html
import json
import math
import os
import re
import shutil
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow import __version__
from devflow.core.downloads import open_url
from devflow.errors import DevFlowError
from devflow.media.files import LIBRARY

KITS = {"sound-kit": "sounds.json", "sound-kit-music": "music.json"}
MORE = LIBRARY / "sound-kit" / "more.json"
COMMONS = "https://commons.wikimedia.org/w/api.php"
ARCHIVE = "https://archive.org"
USER_AGENT = f"DevFlow/{__version__} (free sounds for games and videos)"
FOLDER = "media/sounds"
CREDITS = "CREDITS.md"
TIMEOUT = 60.0
MAX_FILE = 80 * 1024 * 1024
MAX_ANSWER = 5 * 1024 * 1024
COLLECTION = "USC and Sunset Editorial effects collection, Internet Archive"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
_BEGINS = {
    ".wav": (b"RIFF",),
    ".mp3": (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xfa"),
    ".ogg": (b"OggS",),
    ".oga": (b"OggS",),
    ".opus": (b"OggS",),
    ".flac": (b"fLaC",),
}
# The codes of Wikimedia Commons; a two-letter ending is a country, never a further duty.
_FREE = re.compile(r"(cc0|pd[-\w]*|cc-by-\d(\.\d)?(-(?!sa|nc|nd)[a-z]{2})?)")

Fetch = Callable[[str, int], bytes]


@dataclass
class Found:
    id: str
    about: str
    seconds: float
    licence: str
    author: str
    page: str
    url: str
    file: str
    size: int = 0
    check: tuple[str, str] = ("", "")  # the kind of sum and the sum the source announces
    licence_url: str = CC0

    @property
    def must_be_named(self) -> bool:
        return self.licence.upper().startswith("CC BY")


@dataclass
class Taken:
    files: list[str] = field(default_factory=list)
    owed: list[str] = field(default_factory=list)  # credits a licence asks for


def _allowed(url: str) -> None:
    where = urllib.parse.urlsplit(url)
    host = where.hostname or ""
    if where.scheme != "https" or not (
        host in ("commons.wikimedia.org", "upload.wikimedia.org", "archive.org")
        or host.endswith(".archive.org")
    ):
        raise DevFlowError(f"refused to read {where.scheme}://{host}")


class _SameHosts(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: Any, msg: Any, headers: Any, url: str
    ) -> Any:
        _allowed(url)
        return super().redirect_request(req, fp, code, msg, headers, url)


_opener = urllib.request.build_opener(_SameHosts())


def fetch(url: str, limit: int) -> bytes:
    _allowed(url)
    host = urllib.parse.urlsplit(url).hostname
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with open_url(_opener.open, request, TIMEOUT) as answer:
            data = bytes(answer.read(limit + 1))
    except urllib.error.HTTPError as exc:
        busy = "; it is busy, try again in a minute" if exc.code == 429 else ""
        raise DevFlowError(f"{host} answered {exc.code}{busy}") from exc
    except OSError as exc:
        raise DevFlowError(f"{host} did not answer: {exc}") from exc
    if len(data) > limit:
        raise DevFlowError(f"{host} sent more than expected")
    return data


@functools.cache
def kit() -> dict[str, dict[str, Any]]:
    """What ships: name -> what the index says, with ``item``, the folder it lies in."""
    out: dict[str, dict[str, Any]] = {}
    for item, index in KITS.items():
        for name, one in json.loads((LIBRARY / item / index).read_text("utf-8")).items():
            out[name] = {**one, "item": item}
    return out


@functools.cache
def _sources(item: str) -> dict[str, Any]:
    return dict(json.loads((LIBRARY / item / "sources.json").read_text("utf-8")))


@functools.cache
def _more() -> list[tuple[Found, str]]:
    out = []
    for item, rows in json.loads(MORE.read_text("utf-8")).items():
        for name, seconds, kilobytes, md5, note in rows:
            said = re.sub(r"[-_]+", " ", name.rpartition(".")[0])
            about = f"{said}. {note}" if note else said
            quoted = urllib.parse.quote(name)
            one = Found(
                id=f"archive:{item}/{name}",
                about=about,
                seconds=seconds,
                licence="CC0",
                author=COLLECTION,
                page=f"{ARCHIVE}/details/{item}",
                url=f"{ARCHIVE}/download/{item}/{quoted}",
                file=_plain(name),
                size=kilobytes * 1000,
                check=("md5", md5),
            )
            out.append((one, _folded(f"{item} {about}")))
    return out


def _folded(words: str) -> str:
    flat = unicodedata.normalize("NFKD", words.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", re.sub(r"[\u0300-\u036f]", "", flat)))


def _plain(name: str) -> str:
    stem, _, ending = name.rpartition(".")
    return f"{re.sub(r'[^A-Za-z0-9]+', '-', stem).strip('-')[:80] or 'sound'}.{ending.lower()}"


_SMALL = frozenset(
    _folded(
        "a an and the of for with to in on is un una uno il lo la i gli le di del della dei "
        "delle che per con da e o al alla si prima suono sound effect effetto sfx"
    ).split()
)


def _point(word: str, texts: tuple[tuple[str, int], ...]) -> int:
    """How well one word fits: whole words count double, the first texts most."""
    stem = word[: max(4, len(word) - 2)]
    for text, worth in texts:
        have = text.split()
        if word in have:
            return worth * 2
        if len(word) > 3 and any(h.startswith(stem) for h in have):
            return worth
    return 0


def _best(words: str, entries: Iterable[tuple[tuple[str, int], ...]], count: int) -> list[int]:
    """The numbers of the entries that fit best. A rare word says more than a common one."""
    texts = list(entries)
    rated = [0.0] * len(texts)
    for word in _wanted(words):
        points = [_point(word, t) for t in texts]
        rare = 1 / math.sqrt(sum(p > 0 for p in points) or 1)
        rated = [r + p * rare for r, p in zip(rated, points, strict=True)]
    order = sorted(range(len(texts)), key=lambda n: (-rated[n], n))
    return [n for n in order if rated[n]][:count]


def _wanted(words: str) -> list[str]:
    return [w for w in dict.fromkeys(_folded(words).split()) if w not in _SMALL]


def search(words: str, *, longest: float = 0, count: int = 12) -> list[str]:
    """The names of the kits that fit best; words in English or Italian."""
    fits = [
        (name, one) for name, one in kit().items() if not longest or min(one["seconds"]) <= longest
    ]
    texts = (
        ((_folded(n), 3), (_folded(o["words"]), 2), (_folded(f"{o['kind']} {o['about']}"), 1))
        for n, o in fits
    )
    return [fits[n][0] for n in _best(words, texts, count)]


def told(name: str) -> str:
    """One line about a sound of the kits."""
    one = kit()[name]
    takes, seconds = len(one["files"]), one["seconds"]
    length = f"{min(seconds):g} to {max(seconds):g} s" if takes > 1 else f"{seconds[0]:g} s"
    parts = [length, f"{takes} takes" if takes > 1 else "", f"{one['loud']:g} dB"]
    if one.get("bpm"):
        parts.append(f"{one['bpm']:g} beats a minute, {one['bars']} bars, loops")
    elif one["kind"] == "beds":
        parts.append("loops")
    elif max(one["hit"]) > 0.3:
        parts.append("loudest at " + ", ".join(f"{h:g}" for h in one["hit"]) + " s")
    return f"{name}: {one['about']} ({', '.join(p for p in parts if p)})"


class Sounds:
    def __init__(self, fetch: Fetch = fetch) -> None:
        self.fetch = fetch
        self._seen: dict[str, Found] = {}

    def archive(self, words: str, *, longest: float = 0, count: int = 8) -> list[Found]:
        """More recordings by their description, in English; looks only on this computer."""
        fits = [(one, text) for one, text in _more() if not longest or one.seconds <= longest]
        texts = (((text, 1),) for _, text in fits)
        return self._keep([fits[n][0] for n in _best(words, texts, count)])

    def commons(self, words: str, *, longest: float = 0, count: int = 8) -> list[Found]:
        """What Wikimedia Commons has under a licence DevFlow takes."""
        query = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f"filetype:audio {words}",
            "gsrnamespace": "6",
            "gsrlimit": "40",
            "prop": "imageinfo",
            "iiprop": "url|size|sha1|mime|extmetadata",
            "iiextmetadatafilter": "License|LicenseShortName|LicenseUrl|Artist|ImageDescription",
        }
        try:
            data = json.loads(
                self.fetch(f"{COMMONS}?{urllib.parse.urlencode(query)}", MAX_ANSWER) or b"{}"
            )
            pages = sorted(
                (data.get("query") or {}).get("pages", {}).values(), key=lambda p: p["index"]
            )
            found = [one for p in pages if (one := _of_commons(p)) is not None]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise DevFlowError("Wikimedia Commons sent something unexpected") from exc
        found = [f for f in found if not longest or f.seconds <= longest]
        found.sort(key=lambda f: f.must_be_named)  # what asks for nothing comes first
        return self._keep(found[:count])

    def _keep(self, found: list[Found]) -> list[Found]:
        self._seen.update({f.id: f for f in found})
        return found

    def named(self, name: str) -> Found:
        """A recording from outside by the id a search gave."""
        if name.startswith("archive:"):
            for one, _ in _more():
                if one.id == name:
                    return one
        if name in self._seen:
            return self._seen[name]
        raise DevFlowError(f"there is no sound {name}; take the ids a search gives")

    def take(self, names: list[str], folder: Path) -> Taken:
        """Put sounds into a folder of the project, with their credits beside them."""
        taken, lines = Taken(), []
        for name in names:
            if name in kit():
                one = kit()[name]
                for file in one["files"]:
                    target = folder / Path(file).name
                    shutil.copyfile(LIBRARY / one["item"] / file, target)
                    taken.files.append(target.name)
                    sources = _sources(one["item"])
                    from_ = {sources["sources"][n]["page"]: sources["sources"][n]["author"]
                             for n, _ in sources["files"][file]}  # fmt: skip
                    said = "; ".join(f"{author} ({page})" for page, author in from_.items())
                    lines.append(f"- {target.name}: DevFlow sound kit, CC0, from {said}")
                continue
            found = self.named(name)
            data = self.fetch(found.url, MAX_FILE)
            _genuine(found, data)
            _write(folder / found.file, data)
            taken.files.append(found.file)
            credit = f"{found.about.splitlines()[0][:100]} by {found.author}, {found.licence} "
            credit += f"({found.licence_url}), {found.page}"
            lines.append(f"- {found.file}: {credit}")
            if found.must_be_named:
                taken.owed.append(credit)
        _note(folder / CREDITS, lines)
        return taken


def _of_commons(page: dict[str, Any]) -> Found | None:
    info = page["imageinfo"][0]
    said = {k: _bare(v.get("value")) for k, v in (info.get("extmetadata") or {}).items()}
    url = str(info["url"]).partition("?")[0]
    code, ending = said.get("License", "").lower(), Path(url).suffix.lower()
    if not _FREE.fullmatch(code) or ending not in _BEGINS or int(info["size"]) > MAX_FILE:
        return None
    by = code.startswith("cc-by")
    title = page["title"].removeprefix("File:")
    if by and not said.get("Artist"):
        return None  # a name is owed, and nobody is named
    about = said.get("ImageDescription", "")
    return Found(
        id=f"commons:{title}",
        about=f"{title.rpartition('.')[0]}. {about}"[:220],
        seconds=round(float(info.get("duration") or 0), 1),
        licence=said.get("LicenseShortName") or code,
        author=said.get("Artist") or "unknown",
        page=info["descriptionurl"],
        url=url,
        file=_plain(title),
        size=int(info["size"]),
        check=("sha1", info["sha1"]),
        licence_url=said.get("LicenseUrl") or info["descriptionurl"],
    )


def _bare(value: object) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(value or ""))).split())


def _genuine(found: Found, data: bytes) -> None:
    kind, announced = found.check
    if hashlib.new(kind, data, usedforsecurity=False).hexdigest() != announced:
        raise DevFlowError(f"{found.file} is not the file its page announced")
    if not data.startswith(_BEGINS[Path(found.file).suffix]):
        raise DevFlowError(f"{found.file} is not a sound")


def _write(target: Path, data: bytes) -> None:
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".download-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(name, target)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise DevFlowError(f"{target.name} could not be written: {exc}") from exc


def _note(path: Path, lines: list[str]) -> None:
    """Every file once, with whom it is from; what stands there already stays."""
    old = path.read_text("utf-8") if path.is_file() else "# Where these sounds are from\n\n"
    new = [line for line in dict.fromkeys(lines) if line not in old.splitlines()]
    if new:
        path.write_text(old.rstrip("\n") + "\n" + "\n".join(new) + "\n", encoding="utf-8")
