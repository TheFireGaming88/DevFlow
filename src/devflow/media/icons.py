"""The user's own collection of icons: found on the computer, searched by name, shown as one sheet.

Nothing is changed there. What the model chooses is copied into the project as a PNG, because
that is what Roblox and every page can take.
"""

from __future__ import annotations

import os
import re
import struct
import tempfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path

from devflow.core.processes import never
from devflow.errors import DevFlowError
from devflow.media.files import Places
from devflow.media.render import Shot, render

KINDS = (".png", ".webp", ".jpg", ".jpeg", ".svg")
MOST = 30_000  # files looked at, so that a wrong folder does not hold the work
DEEPEST = 6
SHEET = 40  # icons on one sheet
SIDE = 512  # the size an icon is taken in when it is not a PNG


@dataclass(frozen=True, slots=True)
class Icon:
    path: Path
    folder: Path  # of the collection

    @property
    def name(self) -> str:
        return self.path.relative_to(self.folder).as_posix()


def collections(chosen: str | None, places: Iterable[Path]) -> list[Path]:
    """The folder the user chose; without one, folders beside their documents that say they
    hold icons."""
    if chosen:
        folder = Path(chosen).expanduser()
        return [folder] if folder.is_dir() else []
    found = []
    for place in places:
        try:
            inside = sorted(place.iterdir())
        except OSError:
            continue
        found += [
            p
            for p in inside
            if re.search(r"(?<![A-Za-z])icon|Icon|ICON", p.name)
            and p.is_dir()
            and next(iter(_walk(p, 400)), None)
        ]
    return found


def _walk(folder: Path, most: int = MOST) -> Iterable[Path]:
    seen = 0
    for here, folders, names in os.walk(folder):
        deep = len(Path(here).relative_to(folder).parts)
        folders[:] = sorted(f for f in folders if not f.startswith(".")) if deep < DEEPEST else []
        for name in sorted(names):
            seen += 1
            if seen > most:
                return
            if name.lower().endswith(KINDS):
                yield Path(here) / name


def all_in(folders: Sequence[Path]) -> list[Icon]:
    return [Icon(path, folder) for folder in folders for path in _walk(folder)]


def words_of(name: str) -> str:
    """``UI/GoldCoin_x2.png`` as words, so that camel case can be searched too."""
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", name.rpartition(".")[0])


def pixels(path: Path) -> str:
    """``512x512`` of a PNG; the other kinds are not opened for it."""
    try:
        with path.open("rb") as fh:
            head = fh.read(24)
    except OSError:
        return ""
    if len(head) < 24 or not head.startswith(b"\x89PNG"):
        return path.suffix[1:].lower()
    width, height = struct.unpack(">II", head[16:24])
    return f"{width}x{height}"


_LOOK = """<!doctype html><meta charset="utf-8"><style>
body { margin: 0; padding: 8px; display: grid; gap: 6px; grid-template-columns: repeat(8, 1fr);
  background: #3c4450; color: #fff; font: 600 13px system-ui, sans-serif; }
div { background: #56606f; border-radius: 6px; padding: 3px; text-align: center; }
img { width: 100px; height: 88px; object-fit: contain; display: block; margin: auto; }
</style>"""


def sheet(
    icons: Sequence[Icon],
    out: Path,
    browsers: Sequence[Path],
    stopped: Callable[[], bool] = never,
) -> list[bytes]:
    """One picture with all of them, numbered from 1."""
    with tempfile.TemporaryDirectory(prefix="devflow-icons-") as tmp:
        root = Path(tmp).resolve()
        cells = []
        for number, icon in enumerate(icons, 1):
            copy = root / f"{number}{icon.path.suffix.lower()}"
            copy.write_bytes(icon.path.read_bytes())
            cells.append(f'<div><img src="{escape(copy.name)}">{number}</div>')
        page = root / "sheet.html"
        page.write_text(_LOOK + "".join(cells), encoding="utf-8")
        rows = -(-len(icons) // 8)
        shot = Shot(width=960, height=16 + rows * 118, seconds=0, fps=30, at=0, transparent=False)
        made = render(
            Places(root), page, root / out.name, shot, browsers=browsers, ffmpeg=_none,
            stopped=stopped,
        )  # fmt: skip
        return made.pictures[:1]


def take(icon: Icon, out: Path, browsers: Sequence[Path]) -> None:
    """A copy as a PNG; other kinds are drawn into one, clear around the icon."""
    if icon.path.suffix.lower() == ".png":
        out.write_bytes(icon.path.read_bytes())
        return
    with tempfile.TemporaryDirectory(prefix="devflow-icons-") as tmp:
        root = Path(tmp).resolve()
        copy = root / f"icon{icon.path.suffix.lower()}"
        copy.write_bytes(icon.path.read_bytes())
        page = root / "icon.html"
        size = f"width:{SIDE}px;height:{SIDE}px;object-fit:contain;display:block"
        page.write_text(
            f'<!doctype html><style>body{{margin:0}}</style><img style="{size}" src="{copy.name}">',
            encoding="utf-8",
        )
        shot = Shot(width=SIDE, height=SIDE, seconds=0, fps=30, at=0, transparent=True)
        render(Places(root), page, root / "icon.png", shot, browsers=browsers, ffmpeg=_none)
        out.write_bytes((root / "icon.png").read_bytes())


def _none() -> Path:
    raise DevFlowError("a picture needs no FFmpeg")
