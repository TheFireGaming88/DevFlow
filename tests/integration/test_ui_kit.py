"""The interfaces of the library's UiKit: every style outside of Studio beside a strict stand-in
of Roblox's interface classes, its pictures, its preview pages.

The Luau part needs Node and the npm package luau-web: DEVFLOW_LUAU_WEB is the path of its
src/index.js. It shows that the kit runs and which classes and properties it uses, not how
Studio draws it.
"""

import json
import os
import re
import shutil
import struct
import subprocess
import zlib
from functools import cache
from pathlib import Path
from typing import Any

import pytest

import devflow
from devflow.repertoire.library import MAX_FILES
from devflow.repertoire.styles import built_in
from tests.integration.test_media import call, needs_browser, project, server

__all__ = ["project"]  # the fixture

LUAU = Path(__file__).parents[1] / "luau"
KIT = Path(devflow.__file__).parent / "repertoire" / "library" / "ui-kit"
MODULES = ("Assets", "Motion", "Themes", "UiKit", "World", "Gallery")
THEMES = [
    "anime-index",
    "anime-store",
    "cosmic-profile",
    "editorial-slant",
    "glossy-simulator",
    "neon-glass",
    "pixel-fantasy",
    "studded-slab",
    "torn-ink",
]

runtime = os.environ.get("DEVFLOW_LUAU_WEB", "")
needs_luau = pytest.mark.skipif(
    not (runtime and Path(runtime).is_file() and shutil.which("node")),
    reason="DEVFLOW_LUAU_WEB does not name luau-web's src/index.js, or there is no node",
)


def luau(script: Path, given: str) -> Any:
    files = [KIT / f"{name}.luau" for name in MODULES]
    done = subprocess.run(
        ["node", str(LUAU / "ui.mjs"), runtime, *map(str, files), str(script)],
        input=given,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout)


@cache
def used(theme: str, **how: Any) -> dict[str, Any]:
    given = {k: list(v) if isinstance(v, tuple) else v for k, v in how.items()}
    out: dict[str, Any] = luau(LUAU / "ui-check.luau", json.dumps({"theme": theme, **given}))
    return out


@cache
def alpha(sheet: str) -> list[bytes]:
    """How much is to be seen at each point of a picture of the kit: PNG with a palette."""
    data = (KIT / "textures" / f"{sheet}.png").read_bytes()
    parts: dict[bytes, bytes] = {}
    at = 8
    while at < len(data):
        size, name = struct.unpack(">I4s", data[at : at + 8])
        parts[name] = parts.get(name, b"") + data[at + 8 : at + 8 + size]
        at += size + 12
    width, height, *form = struct.unpack(">IIBBBBB", parts[b"IHDR"])
    assert form == [8, 3, 0, 0, 0], f"{sheet}: not a palette of 256 colours"
    see = parts[b"tRNS"] + b"\xff" * (256 - len(parts[b"tRNS"]))
    raw = zlib.decompress(parts[b"IDAT"])
    rows, above = [], bytearray(width)
    for y in range(height):
        start = y * (width + 1)
        kind, row = raw[start], bytearray(raw[start + 1 : start + 1 + width])
        assert kind < 3, "a filter this small reader does not know"
        if kind == 1:
            for x in range(1, width):
                row[x] = (row[x] + row[x - 1]) & 255
        elif kind == 2:
            row = bytearray((a + b) & 255 for a, b in zip(row, above, strict=True))
        above = row
        rows.append(bytes(row).translate(see))
    return rows


def drawn(rows: list[bytes], x: int, y: int, w: int, h: int) -> bool:
    return any(any(row[x : x + w]) for row in rows[y : y + h])


def test_the_item_names_every_file_and_stays_small() -> None:
    item = json.loads((KIT / "item.json").read_text(encoding="utf-8"))
    there = {p.relative_to(KIT).as_posix() for p in KIT.rglob("*") if p.is_file()} - {"item.json"}
    assert set(item["files"]) == there and len(there) <= MAX_FILES
    assert sum((KIT / f).stat().st_size for f in there) < 2_500_000
    assert {f"pages/{theme}.html" for theme in THEMES} <= there
    assert sorted(item["styles"]) == [f"ui-{theme}" for theme in THEMES]
    shown = {s.id: s for s in built_in() if s.kind == "ui"}
    assert set(item["styles"]) <= set(shown)
    for theme in THEMES:  # the recipe leads to the theme and its page
        recipe = shown[f"ui-{theme}"].recipe
        assert "ui-kit" in recipe and f'theme = "{theme}"' in recipe
        assert f"pages/{theme}.html" in recipe


def test_the_guide_has_the_numbers_of_every_style() -> None:
    guide = KIT.parents[2] / "guides" / "devflow-game-ui"
    text = (guide / "styles.md").read_text(encoding="utf-8")
    assert set(THEMES) <= set(re.findall(r"^## (\S+)$", text, re.M))
    choice = (guide / "SKILL.md").read_text(encoding="utf-8")
    assert all(f"`{theme}`" in choice for theme in THEMES)


def test_the_icons_and_pictures_are_the_ones_the_kit_names() -> None:
    source = (KIT / "Assets.luau").read_text(encoding="utf-8")
    listed = source[source.index("Assets.icons") :]
    icons = re.findall(r'"([\w-]+)"', listed[: listed.index("\n}")])
    assert len(icons) >= 40 and len(set(icons)) == len(icons)
    source = (KIT / "pages" / "icons.js").read_text(encoding="utf-8")
    for icon in icons:
        assert re.search(rf'^\s*"?{re.escape(icon)}"?\s*[:(]', source, re.M), icon
    for sheet in ("icons-sticker", "icons-flat", "icons-ghost"):
        rows = alpha(sheet)
        assert len(rows) == len(rows[0]) == 1024
        for n, icon in enumerate(icons):
            assert drawn(rows, n % 8 * 128, n // 8 * 128, 128, 128), f"{icon} in {sheet}"


def test_every_sound_is_a_recording_of_the_sound_kit() -> None:
    there = json.loads((KIT.parent / "sound-kit" / "sounds.json").read_text(encoding="utf-8"))
    kit = (KIT / "Assets.luau").read_text(encoding="utf-8")
    kit = kit[kit.index("Assets.sounds = {") : kit.index("Assets.soundIds = {}")]
    themes = "".join(
        re.findall(r"sounds = \{(.*?)\}", (KIT / "Themes.luau").read_text(encoding="utf-8"))
    )
    named = re.findall(r'= "([\w-]+)"', kit + themes)
    assert len(named) >= 15 and set(named) <= set(there)
    for theme in THEMES:
        page = (KIT / "pages" / f"{theme}.html").read_text(encoding="utf-8")
        heard = re.findall(r'"([a-z]+-[a-z-]+)"', page[page.index("\nsounds([") :])
        assert len(heard) >= 8 and set(heard) <= set(there), theme


@needs_luau
def test_the_pictures_have_the_sizes_the_kit_cuts_by(tmp_path: Path) -> None:
    script = tmp_path / "sizes.luau"
    script.write_text(
        'local out = {} for n, t in require("Assets").textures do '
        "out[n] = { t.sheet or n, t.at and t.at.X or 0, t.at and t.at.Y or 0, t.size.X, t.size.Y } "
        "end return json.encode(out)",
        encoding="utf-8",
    )
    cut = luau(script, "")
    assert {sheet for sheet, *_ in cut.values()} == {
        p.stem for p in (KIT / "textures").glob("*.png")
    }
    for name, (sheet, x, y, w, h) in cut.items():
        rows = alpha(sheet)
        assert x + w <= len(rows[0]) and y + h <= len(rows), name
        assert drawn(rows, x, y, w, h), name


@needs_luau
@pytest.mark.parametrize("theme", THEMES)
def test_a_style_builds_and_moves_everything(theme: str) -> None:
    with_pictures, plain = used(theme, ids=True), used(theme, ids=False)
    assert with_pictures["pictures"] > 20
    assert {"ui-hover", "ui-error", "ui-buy", "ui-reward"} <= set(with_pictures["heard"])
    assert plain["heard"] == []  # silent, not broken
    assert plain["pictures"] == 0  # without ids: rectangles and letters, no broken pictures
    for made in (with_pictures, plain):
        said = made["said"]
        assert said["pressed"] == 1  # a disabled button does nothing
        assert abs(said["music"] - 0.25) < 1e-6
        assert said["resting"] == 0  # nothing runs while nothing happens
        assert said["studs"] > 0 and said["faces"] >= 8 and said["item"] == 3
        assert made["strokes"] <= 150  # what the guide allows
        assert said["home"] == 0  # shaken twice, still in its place
        # Over is over.
        assert [made[k] for k in ("left", "busy", "gui", "world", "camera")] == [0] * 5


@needs_luau
def test_other_screens_hands_and_less_motion() -> None:
    desk = used("glossy-simulator", ids=True)
    assert desk["scale"] == 1 and not desk["touch"]
    phone = used("glossy-simulator", ids=True, screen=(812, 375), input="Touch")
    assert phone["touch"] and phone["scale"] > 375 / 720 * 1.2  # larger than the plain fit
    assert used("neon-glass", ids=True, screen=(1920, 1080), input="Gamepad")["scale"] > 1.5
    # A player of the project's own hears the event and the recording that fits the style.
    told = used("neon-glass", ids=True, own=True)["heard"]
    assert {"press ui-click-tech", "open ui-open", "confirm ui-confirm", "buy ui-buy"} <= set(told)
    calm = used("cosmic-profile", ids=True, reduced=True)
    assert calm["said"]["pressed"] == 1 and calm["left"] == 0


@needs_luau
def test_the_stand_in_refuses_what_the_engine_does_not_have(tmp_path: Path) -> None:
    script = tmp_path / "wrong.luau"
    for line, fault in (
        ('Instance.new("Frame").CornerRadius = UDim.new(0, 8)', "has no property CornerRadius"),
        ('Instance.new("TextLabel").Size = Vector2.new(1, 1)', "takes UDim2"),
        ("return Enum.Font.Comic", "has no Comic"),
    ):
        script.write_text(line, encoding="utf-8")
        with pytest.raises(AssertionError, match=fault):
            luau(script, "")


@needs_browser
def test_every_preview_page_draws(project: Path) -> None:
    (project / "pages").mkdir()
    for file in (KIT / "pages").glob("*.html"):  # alone: the rest comes from the library
        shutil.copy(file, project / "pages")
    media = server(project)
    for page in (*THEMES, "textures"):
        given = {"width": 640, "height": 480, "at": 2}
        said, _ = call(media, "media_render", page=f"pages/{page}.html", out=f"{page}.png", **given)
        assert "the page reported" not in said, f"{page}: {said}"
        assert (project / f"{page}.png").stat().st_size > (20_000 if page != "textures" else 1_000)
