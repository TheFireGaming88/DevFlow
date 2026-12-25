"""Free models, textures and skies from Poly Haven (https://polyhaven.com).

The assets are CC0 (https://polyhaven.com/license). The API may be used by any program for any
purpose when every request carries a user agent that names the program, and the user is told
where the assets come from (https://github.com/Poly-Haven/Public-API/blob/master/ToS.md, 2.1
to 2.6, read 2026-12-25). So every answer here names Poly Haven, the list is asked for once
per run, and nothing about the user goes along: only the search stays here, on this computer.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow import __version__
from devflow.core.downloads import open_url
from devflow.errors import DevFlowError, NotFoundError

API = "https://api.polyhaven.com"
HOSTS = ("api.polyhaven.com", "dl.polyhaven.org", "cdn.polyhaven.com")
USER_AGENT = f"DevFlow/{__version__} (3D assets for Maya)"
CREDIT = "From Poly Haven (polyhaven.com), free and CC0"
KINDS = ("textures", "models", "hdris")
SIZES = ("1k", "2k", "4k")
FOLDER = "assets/polyhaven"
TIMEOUT = 30.0
MAX_ANSWER = 20 * 1024 * 1024
MAX_ASSET = 400 * 1024 * 1024
# The maps a surface is made of, by the ends of the names Poly Haven gives them. The normal map
# is the OpenGL one, which Maya and Roblox both read.
_MAPS = {
    "colour": ("diffuse", "diff"),
    "normal": ("nor_gl",),
    "rough": ("rough", "roughness"),
    "metal": ("metal", "metallic"),
    "alpha": ("alpha",),
}
# How each kind of file begins, so that nothing else gets into the project under its name.
_BEGINS = {
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".exr": b"\x76\x2f\x31\x01",
    ".hdr": b"#?",
    ".fbx": b"Kaydara FBX Binary",
}
_NAME = re.compile(r"[A-Za-z0-9][\w.-]{0,120}")

Fetch = Callable[[str, int], bytes]


@dataclass(frozen=True)
class Part:
    url: str
    name: str
    size: int
    md5: str


@dataclass
class Asset:
    id: str
    title: str
    kind: str
    main: str = ""  # the FBX or the sky
    maps: dict[str, dict[str, str]] = field(default_factory=dict)  # surface: map: file name
    parts: list[Part] = field(default_factory=list)
    about: dict[str, Any] = field(default_factory=dict)

    @property
    def folder(self) -> str:
        return f"{FOLDER}/{self.id}"

    @property
    def size(self) -> int:
        return sum(p.size for p in self.parts)


class _SameHosts(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: Any, msg: Any, headers: Any, url: str
    ) -> Any:
        _check(url)
        return super().redirect_request(req, fp, code, msg, headers, url)


def _check(url: str) -> None:
    where = urllib.parse.urlsplit(url)
    if where.scheme != "https" or where.hostname not in HOSTS:
        raise DevFlowError(f"refused to read {where.scheme}://{where.hostname}")


_opener = urllib.request.build_opener(_SameHosts())


def fetch(url: str, limit: int) -> bytes:
    _check(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with open_url(_opener.open, request, TIMEOUT) as answer:
            data = bytes(answer.read(limit + 1))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NotFoundError("Poly Haven has no asset of this id; look for one first") from exc
        raise DevFlowError(f"Poly Haven answered {exc.code}") from exc
    except OSError as exc:
        raise DevFlowError(f"Poly Haven did not answer: {exc}") from exc
    if len(data) > limit:
        raise DevFlowError("Poly Haven sent more than expected")
    return data


class PolyHaven:
    def __init__(self, fetch: Fetch = fetch) -> None:
        self.fetch = fetch
        self._lists: dict[str, dict[str, Any]] = {}

    def _json(self, path: str) -> dict[str, Any]:
        try:
            data = json.loads(self.fetch(f"{API}/{path}", MAX_ANSWER))
        except ValueError as exc:
            raise DevFlowError("Poly Haven sent something that is not JSON") from exc
        if not isinstance(data, dict):
            raise DevFlowError("Poly Haven sent something unexpected")
        return data

    def search(self, words: str, kind: str, count: int = 10) -> list[dict[str, Any]]:
        """The assets that fit most of the words, the often used ones first."""
        if kind not in KINDS:
            raise DevFlowError(f"kind must be one of {', '.join(KINDS)}")
        if kind not in self._lists:
            self._lists[kind] = self._json(f"assets?type={kind}")
        wanted = set(re.findall(r"[a-z0-9]+", words.lower()))
        rated = []
        for name, info in self._lists[kind].items():
            title = _words(name, info.get("name"))
            tags = _words(*info.get("tags", []))
            rest = _words(info.get("category"), info.get("description"))
            points = sum(3 if w in title else 2 if w in tags else 1 for w in wanted
                         if w in title | tags | rest)  # fmt: skip
            if points:
                rated.append((points, int(info.get("download_count") or 0), name, info))
        rated.sort(key=lambda r: (-r[0], -r[1]))
        return [_brief(name, info) for _, _, name, info in rated[:count]]

    def picture(self, url: str) -> bytes | None:
        """The small picture of a search result; the search is useful without it."""
        try:
            return self.fetch(url, 512 * 1024)
        except DevFlowError:
            return None

    def asset(self, name: str, size: str = "1k") -> Asset:
        """What would be downloaded for this asset. Downloads nothing."""
        if not _NAME.fullmatch(name):
            raise DevFlowError(f"{name!r} is not the id of an asset")
        info = self._json(f"info/{name}")
        kind = {0: "hdris", 1: "textures", 2: "models"}.get(info.get("type", -1), "")
        if not kind:
            raise DevFlowError(f"{name} is of a kind DevFlow does not know")
        files = self._json(f"files/{name}")
        found = Asset(name, str(info.get("name") or name), kind, about=_brief(name, info))
        if kind == "hdris":
            found.main = _take(found, files.get("hdri"), size, ("hdr", "exr"))
            return found
        used = None
        if kind == "models":
            found.main = _take(found, files.get("fbx"), size, ("fbx",))
            along = files["fbx"][_nearest(files["fbx"], size)]["fbx"].get("include") or {}
            used = {_stem(n) for n in along}
        for key, sizes in files.items():
            for what, ends in _MAPS.items():
                part = next((key[: -len(e)] for e in ends if key.lower().endswith(e)), None)
                if part is None or (part and not part.endswith("_")):
                    continue
                forms = ("jpg", "png") if what == "colour" else ("png", "jpg")
                if used is not None and _stem(_address(sizes, size, forms)) not in used:
                    continue  # a variant the model does not wear
                file = _take(found, sizes, size, forms)
                found.maps.setdefault(part.rstrip("_"), {})[what] = file
        if kind == "textures" and not found.maps.get(""):
            raise DevFlowError(f"{name} has no picture DevFlow can use")
        if found.size > MAX_ASSET:
            raise DevFlowError(
                f"{found.title} is {found.size // 1_000_000} MB: too much for DevFlow to fetch"
            )
        return found

    def download(
        self,
        asset: Asset,
        project: Path,
        stop: threading.Event,
        notify: Callable[[str], None],
    ) -> Path:
        """Put the files into the project, each only when it is exactly the announced one."""
        folder = project / asset.folder
        folder.mkdir(parents=True, exist_ok=True)
        if not folder.resolve().is_relative_to(project.resolve()):
            raise DevFlowError(f"{asset.folder} leads out of the project")
        for number, part in enumerate(asset.parts, 1):
            target = folder / part.name
            if target.is_file() and _md5(target.read_bytes()) == part.md5:
                continue
            if stop.is_set():
                raise DevFlowError("the download was stopped")
            notify(f"downloading {part.name} from Poly Haven ({number} of {len(asset.parts)})")
            data = self.fetch(part.url, part.size)
            if (
                len(data) != part.size
                or _md5(data) != part.md5
                or not data.startswith(_BEGINS[target.suffix.lower()])
            ):
                raise DevFlowError(f"{part.name} is not the file Poly Haven announced")
            _write(target, data)
        return folder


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


def _md5(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _words(*texts: Any) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", " ".join(str(t) for t in texts if t).lower()))


def _stem(name: str) -> str:
    """``textures/ball_rough_1k.exr`` and ``ball_rough_1k.png`` are the same map."""
    return name.rpartition("/")[2].rpartition(".")[0].lower()


def _nearest(sizes: dict[str, Any], size: str) -> str:
    """The size asked for, or the next smaller one there is, or the smallest."""

    def number(name: str) -> int:
        return int(name[:-1]) if re.fullmatch(r"\d+k", name) else 0

    known = sorted((s for s in sizes if number(s)), key=number)
    if not known:
        raise DevFlowError("Poly Haven offers no size DevFlow knows")
    return next((s for s in reversed(known) if number(s) <= number(size)), known[0])


def _address(sizes: Any, size: str, forms: tuple[str, ...]) -> str:
    if not isinstance(sizes, dict):
        return ""
    of_size = sizes[_nearest(sizes, size)]
    return next((str(of_size[f]["url"]) for f in forms if f in of_size), "")


def _take(asset: Asset, sizes: Any, size: str, forms: tuple[str, ...]) -> str:
    url = _address(sizes, size, forms)
    name = urllib.parse.unquote(url.rpartition("/")[2])
    if not _NAME.fullmatch(name) or Path(name).suffix.lower() not in _BEGINS:
        raise DevFlowError(f"{asset.title} has no file DevFlow can use ({', '.join(forms)})")
    _check(url)
    file = next(f for f in sizes[_nearest(sizes, size)].values() if f["url"] == url)
    asset.parts.append(Part(url, name, int(file["size"]), str(file["md5"])))
    return name


def _brief(name: str, info: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": name,
        "name": info.get("name"),
        "about": str(info.get("description") or "")[:160],
    }
    if isinstance(info.get("dimensions"), list):
        out["metres"] = [round(float(d) / 1000, 3) for d in info["dimensions"]]
    if info.get("polycount"):
        out["polygons"] = info["polycount"]
    out["picture"] = str(info.get("thumbnail_url") or "")
    return out
