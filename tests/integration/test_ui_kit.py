"""The interfaces of the library's UiKit: every style outside of Studio beside a strict stand-in
of Roblox's interface classes, its pictures, and the whole scene of each style as it is drawn.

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
MODULES = ("Assets", "Motion", "Themes", "UiKit", "World", "Gallery", "Scenes")
THEMES = [
    "anime-index",
    "anime-store",
    "cosmic-profile",
    "editorial-slant",
    "glossy-simulator",
    "neon-glass",
    "pixel-fantasy",
    "studded-slab",
    "studs",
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
def points(sheet: str) -> tuple[list[bytes], bytes]:
    """The rows of a picture of the kit, as RGBA or as numbers of a palette, whose alphas follow."""
    data = (KIT / "textures" / f"{sheet}.png").read_bytes()
    parts: dict[bytes, bytes] = {}
    at = 8
    while at < len(data):
        size, name = struct.unpack(">I4s", data[at : at + 8])
        parts[name] = parts.get(name, b"") + data[at + 8 : at + 8 + size]
        at += size + 12
    width, height, *form = struct.unpack(">IIBBBBB", parts[b"IHDR"])
    assert form in ([8, 3, 0, 0, 0], [8, 6, 0, 0, 0]), f"{sheet}: neither a palette nor RGBA"
    deep = 4 if form[1] == 6 else 1  # bytes of a point
    see = (parts.get(b"tRNS", b"") + b"\xff" * 256)[:256]
    raw = zlib.decompress(parts[b"IDAT"])
    rows, above, wide = [], bytearray(width * deep), width * deep
    for y in range(height):
        start = y * (wide + 1)
        kind, row = raw[start], bytearray(raw[start + 1 : start + 1 + wide])
        assert kind < 3, "a filter this small reader does not know"
        if kind == 1:
            for x in range(deep, wide):
                row[x] = (row[x] + row[x - deep]) & 255
        elif kind == 2:
            row = bytearray((a + b) & 255 for a, b in zip(row, above, strict=True))
        above = row
        rows.append(bytes(row))
    return rows, see if deep == 1 else b""


@cache
def alpha(sheet: str) -> list[bytes]:
    """How much is to be seen at each point."""
    rows, see = points(sheet)
    return [row.translate(see) if see else row[3::4] for row in rows]


def specks(sheet: str) -> int:
    """Points inside a colour that jump away from both neighbours: what a value above 255 leaves."""
    found = 0
    for row in points(sheet)[0][::4]:
        for x in range(4, len(row) - 4, 4):
            if row[x - 1] == row[x + 3] == row[x + 7] == 255:
                for c in (x, x + 1, x + 2):
                    left, right = row[c] - row[c - 4], row[c] - row[c + 4]
                    if (left > 150 and right > 150) or (left < -150 and right < -150):
                        found += 1
                        break
    return found


def drawn(rows: list[bytes], x: int, y: int, w: int, h: int) -> bool:
    return any(any(row[x : x + w]) for row in rows[y : y + h])


def test_the_item_names_every_file_and_stays_small() -> None:
    item = json.loads((KIT / "item.json").read_text(encoding="utf-8"))
    there = {p.relative_to(KIT).as_posix() for p in KIT.rglob("*") if p.is_file()} - {"item.json"}
    assert set(item["files"]) == there and len(there) <= MAX_FILES
    assert sum((KIT / f).stat().st_size for f in there) < 4_000_000
    assert sorted(item["styles"]) == [f"ui-{theme}" for theme in THEMES]
    shown = {s.id: s for s in built_in() if s.kind == "ui"}
    assert set(item["styles"]) <= set(shown)
    scenes = (KIT / "Scenes.luau").read_text(encoding="utf-8")
    for theme in THEMES:  # the recipe leads to the pictures, the theme and its scene
        recipe = shown[f"ui-{theme}"].recipe
        assert "ui-kit" in recipe and f'theme = "{theme}"' in recipe
        assert "studio_upload_images" in recipe and "Scenes.show" in recipe
        assert f'Scenes["{theme}"]' in scenes or f"Scenes.{theme}(" in scenes
    words = shown["ui-studs"].keywords
    assert {"studs", "stile studs", "ui studs"} <= set(words)
    assert not any("studs" in word for word in shown["ui-glossy-simulator"].keywords)


def test_the_guide_has_the_numbers_of_every_style() -> None:
    guide = KIT.parents[2] / "guides" / "devflow-game-ui"
    text = (guide / "styles.md").read_text(encoding="utf-8")
    assert set(THEMES) <= set(re.findall(r"^## (\S+)$", text, re.M))
    choice = (guide / "SKILL.md").read_text(encoding="utf-8")
    assert all(f"`{theme}`" in choice for theme in THEMES)
    for tool in ("studio_install_kit", "studio_upload_images", "media_icons", "studio_check"):
        assert tool in choice


def test_the_icons_and_pictures_are_the_ones_the_kit_names() -> None:
    source = (KIT / "Assets.luau").read_text(encoding="utf-8")
    listed = source[source.index("Assets.icons = {") : source.index("Assets.also = {")]
    kit = {
        sheet: re.findall(r'"([\w-]+)"', names)
        for sheet, names in re.findall(r'\["(icons-\w+)"\] = \{(.*?)\}', listed, re.S)
    }
    colour = [name for n in (1, 2, 3) for name in kit[f"icons-{n}"]]
    assert len(colour) >= 110 and len(set(colour)) == len(colour)
    page = (KIT / "pages" / "icons.js").read_text(encoding="utf-8")
    words = json.loads((KIT / "icons.json").read_text(encoding="utf-8"))
    assert list(words["icons"]) == colour
    assert words["big"]["names"] == kit["icons-big"] and words["flat"]["names"] == kit["icons-flat"]
    for sheet, names in kit.items():
        big = sheet == "icons-big"
        side, row = (256, 4) if big else (128, 8)
        rows = alpha(sheet)
        assert len(rows) == len(rows[0]) == 1024
        for n, icon in enumerate(names):
            x, y = n % row * side, n // row * side
            assert drawn(rows, x, y, side, side), f"{icon} in {sheet}"
            # clear all around, so that no neighbour shows at the edge of a cell
            assert not drawn(rows, x, y, side, 1) and not drawn(rows, x, y, 1, side), icon
            assert re.search(rf"[\s`\"]{re.escape(icon)}[\s`\"]", page), icon
        if sheet != "icons-flat":
            assert specks(sheet) == 0, sheet
    pixel = alpha("icons-pixel")
    for n, icon in enumerate(colour):
        assert drawn(pixel, n % 16 * 32, n // 16 * 32, 32, 32), icon
        sheet, x, y, english, italian = words["icons"][icon]
        assert [sheet, x, y] == [f"icons-{n // 64 + 1}", n % 8 * 128, n % 64 // 8 * 128]
        assert english.split() and italian.split() and (english + italian).isascii()


def test_the_licences_of_the_icons_lie_beside_them() -> None:
    text = (KIT / "textures" / "LICENSE-icons.txt").read_text(encoding="utf-8")
    assert "MIT License" in text and "Apache 2.0" in text and "Permission is hereby" in text


def test_every_sound_is_a_recording_of_the_sound_kit() -> None:
    there = json.loads((KIT.parent / "sound-kit" / "sounds.json").read_text(encoding="utf-8"))
    kit = (KIT / "Assets.luau").read_text(encoding="utf-8")
    kit = kit[kit.index("Assets.sounds = {") : kit.index("Assets.soundIds = {}")]
    themes = "".join(
        re.findall(r"sounds = \{(.*?)\}", (KIT / "Themes.luau").read_text(encoding="utf-8"))
    )
    named = re.findall(r'= "([\w-]+)"', kit + themes)
    assert len(named) >= 15 and set(named) <= set(there)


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
    assert plain["pictures"] == 0 and plain["warned"] >= 1  # a draft has none and says so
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


@needs_luau
@pytest.mark.parametrize("theme", THEMES)
def test_the_scene_of_a_style_fits_desktop_and_phone(theme: str) -> None:
    for screen, hand in (([1280, 720], None), ([1920, 1080], None), ([800, 360], "Touch")):
        given = {"theme": theme, "screen": screen, "input": hand}
        out = luau(LUAU / "ui-fits.luau", json.dumps(given))
        assert out["wrong"] == [], f"{theme} {screen}"
        assert out["seen"]["texts"] >= 7 and out["seen"]["icons"] >= 5, f"{theme} {screen}"


@needs_luau
def test_every_icon_a_scene_names_is_there() -> None:
    names = set(json.loads((KIT / "icons.json").read_text(encoding="utf-8"))["icons"])
    also = re.findall(r'([\w-]+) = "[\w-]+"', (KIT / "Assets.luau").read_text(encoding="utf-8"))
    source = "".join((KIT / f"{n}.luau").read_text(encoding="utf-8") for n in ("Scenes", "Gallery"))
    named = set(re.findall(r'icon = "([\w-]+)"', source))
    assert len(named) > 30 and named <= names | set(also)


@needs_luau
@needs_browser
@pytest.mark.parametrize("theme", ["studs", "glossy-simulator", "anime-store"])
def test_a_scene_draws_as_the_kit_builds_it(theme: str, project: Path) -> None:
    given = {"theme": theme, "scene": "show", "screen": [1280, 720], "times": [2.2]}
    shot = luau(LUAU / "ui-scene.luau", json.dumps(given))["shots"][0]
    (project / "ui-draw.js").write_bytes((LUAU / "ui-draw.js").read_bytes())
    (project / "scene.html").write_text(
        '<!doctype html><meta charset="utf-8">'
        '<link rel="stylesheet" href="devflow/library/ui-kit/pages/fonts.css">'
        '<body style="margin:0;background:#5b7a94"><div id="ui"></div>'
        f'<script src="ui-draw.js"></script><script>const tree = {json.dumps(shot)};'
        "window.ready = robloxReady([tree]).then("
        '() => roblox(tree, document.getElementById("ui")))</script>',
        encoding="utf-8",
    )
    given = {"width": 1280, "height": 720, "at": 2}
    said, _ = call(server(project), "media_render", page="scene.html", out="scene.png", **given)
    assert "the page reported" not in said, said
    assert (project / "scene.png").stat().st_size > 200_000
