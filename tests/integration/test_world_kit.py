"""The library's WorldKit: styles, places and example worlds, built beside a stand-in of Roblox.

Needs Node and the npm package luau-web: DEVFLOW_LUAU_WEB is the path of its src/index.js.
It shows that the modules run and what they build, not how Studio draws it.
"""

import json
import math
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

import devflow

LUAU = Path(__file__).parents[1] / "luau"
SOURCE = Path(devflow.__file__).parent
KIT = SOURCE / "repertoire" / "library" / "world-kit"
# Each needs only the ones before it.
MODULES = ("Core", "Styles", "Nature", "Props", "Buildings", "Dress", "Places", "WorldKit")
STYLES = (
    "anime",
    "block-built",
    "cartoon",
    "dark-fantasy",
    "futuristic",
    "horror",
    "low-poly",
    "modern-roblox",
    "modern-studs",
    "simulator",
    "studs",
)
STUDDED = {"studs", "modern-studs"}
# The style of each example and how many parts it may have.
WORLDS = {
    "blossom-dojo": ("anime", 21_000),
    "brick-lagoon": ("block-built", 21_000),
    "candy-plots": ("simulator", 15_000),
    "copper-mine": ("studs", 14_000),
    "dino-valley": ("modern-studs", 26_000),
    "drowned-town": ("horror", 19_000),
    "egg-lobby": ("simulator", 15_000),
    "ember-arena": ("dark-fantasy", 18_000),
    "facet-pass": ("low-poly", 20_000),
    "frost-lobby": ("modern-roblox", 20_000),
    "harvest-town": ("cartoon", 18_000),
    "jungle-falls": ("modern-studs", 22_000),
    "market-town": ("modern-roblox", 20_000),
    "neon-town": ("futuristic", 18_000),
    "orbital-plots": ("futuristic", 18_000),
    "raven-town": ("dark-fantasy", 20_000),
    "tycoon-street": ("studs", 14_000),
}
MAIN = ("studs", "modern-studs", "modern-roblox", "simulator", "dark-fantasy", "futuristic")
# `require(script.Parent.Core)` finds the module that was given before.
REQUIRE = """
local here = {}
setmetatable(here, { __index = function(_, key) return if key == "Parent" then here else key end })
script, require = here, need
return true
"""
# A flat lawn with a few boxes: what must never pass.
BARE = """
local kit = need("WorldKit")
kit.style("modern-studs", "grove")
local root = Instance.new("Folder")
root.Parent = workspace
local function box(size, at, colour)
	local part = Instance.new("Part")
	part.Size, part.CFrame, part.Color = size, at, colour
	part.Anchored, part.CanCollide, part.Transparency = true, true, 0
	part.Parent = root
end
box(Vector3.new(160, 1, 160), CFrame.new(0, -0.5, 0), Color3.fromRGB(80, 170, 70))
for i = 1, 6 do
	box(Vector3.new(6, 8, 6), CFrame.new(i * 20 - 70, 4, i * 9 - 30), Color3.fromRGB(163, 162, 165))
end
box(Vector3.new(4, 4, 4), CFrame.new(30, 40, 30), Color3.fromRGB(200, 60, 60))
return kit.audit(root).text
"""
AUDIT = """
local kit = need("WorldKit")
local root = Instance.new("Folder")
root.Parent = workspace
need("%s")(kit, root)
return kit.audit(root).text
"""
# Lanes that were asked to stay clear, and the number of pieces that were placed.
LANES = """
local kit = need("WorldKit")
kit.style("studs", "grove")
local root = Instance.new("Folder")
root.Parent = workspace
local way = { Vector3.new(0, 0, -50), Vector3.new(0, 0, 50) }
kit.ground(root, CFrame.new(), { size = Vector2.new(100, 100), hills = 4, seed = 2 })
local model, count = kit.dress(root, { at = Vector3.zero, size = Vector2.new(96, 96) }, {
	seed = 4, budget = 3000, keepClear = { { points = way, width = 20 } },
})
local near = 0
for _, piece in model:GetChildren() do
	if piece:IsA("Model") and math.abs(piece.WorldPivot.X) < 10 then near += 1 end
end
return `{near} {count.small + count.middle}`
"""

runtime = os.environ.get("DEVFLOW_LUAU_WEB", "")
needs_luau = pytest.mark.skipif(
    not (runtime and Path(runtime).is_file() and shutil.which("node")),
    reason="DEVFLOW_LUAU_WEB does not name luau-web's src/index.js, or there is no node",
)


def run(folder: Path, script: Path | str, world: Path | None = None, words: str = "") -> str:
    shim = folder / "require.luau"
    shim.write_text(REQUIRE, encoding="utf-8")
    if isinstance(script, str):
        text, script = script, folder / "script.luau"
        script.write_text(text, encoding="utf-8")
    files = [shim, *(KIT / f"{name}.luau" for name in MODULES), *([world] if world else []), script]
    done = subprocess.run(
        ["node", "--stack-size=4000", str(LUAU / "run.mjs"), runtime, *map(str, files)],
        input=words,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def check(parts: list[dict[str, Any]], studs: bool) -> None:
    def numbers(part: dict[str, Any]) -> list[float]:
        return [*part["at"], *part["axes"], *part["size"], part["transparency"]]

    assert all(part["anchored"] for part in parts)
    assert all(math.isfinite(n) for part in parts for n in numbers(part))
    assert all(0 < side <= 2048 for part in parts for side in part["size"])
    with_studs = [part for part in parts if part["studs"]]
    assert bool(with_studs) is studs
    # the engine draws studs on Plastic only, and they are square only on flat faces
    assert all(part["material"] == "Plastic" and part["form"] in (0, 1, 2) for part in with_studs)


def test_the_item_names_every_file_of_the_kit() -> None:
    item = json.loads((KIT / "item.json").read_text(encoding="utf-8"))
    there = {p.relative_to(KIT).as_posix() for p in KIT.rglob("*.luau")}
    assert set(item["files"]) == there
    assert {Path(f).stem for f in there if f.startswith("worlds/")} == set(WORLDS)
    assert set(item["styles"]) == {f"world-{style}" for style in STYLES}
    # studio_install_kit writes each module in one piece
    assert all(len((KIT / f).read_text(encoding="utf-8")) < 190_000 for f in there)


def test_every_style_has_an_entry_a_picture_and_examples() -> None:
    entries = json.loads(
        (SOURCE / "repertoire" / "catalogue" / "world.json").read_text(encoding="utf-8")
    )
    assert {e["id"] for e in entries} == {f"world-{style}" for style in STYLES}
    pictures = SOURCE / "web" / "static" / "styles"
    assert {p.name for p in pictures.glob("world-*")} == {e["picture"] for e in entries}
    for entry in entries:
        assert 0 < (pictures / entry["picture"]).stat().st_size <= 150_000
        assert "Forbidden:" in entry["recipe"] and "per 100 square studs" in entry["recipe"]
        name = entry["id"].removeprefix("world-")
        assert f'kit.style("{name}", theme)' in entry["recipe"]
    used = [style for style, _ in WORLDS.values()]
    assert set(used) == set(STYLES)
    assert all(used.count(style) >= 2 for style in MAIN)


@needs_luau
@pytest.mark.parametrize("world", sorted(WORLDS))
def test_an_example_is_whole_and_the_same_every_time(world: str, tmp_path: Path) -> None:
    file = KIT / "worlds" / f"{world}.luau"
    first = run(tmp_path, LUAU / "world.luau", file, world)
    assert first == run(tmp_path, LUAU / "world.luau", file, world)
    parts = json.loads(first)["parts"]
    style, most = WORLDS[world]
    assert 5_000 < len(parts) <= most
    check(parts, style in STUDDED)


@needs_luau
@pytest.mark.parametrize("world", sorted(WORLDS))
def test_an_example_passes_the_audit_of_its_own_kit(world: str, tmp_path: Path) -> None:
    said = run(tmp_path, AUDIT % world, KIT / "worlds" / f"{world}.luau")
    assert said.startswith("FINISHED"), said


@needs_luau
@pytest.mark.parametrize("style", STYLES)
def test_every_style_can_build_the_same_place(style: str, tmp_path: Path) -> None:
    place = tmp_path / "place.luau"
    place.write_text(
        "return function(kit, parent, style)\n"
        '\tkit.place(parent, "town", { style = style, theme = "desert", seed = 2 })\nend\n',
        encoding="utf-8",
    )
    parts = json.loads(run(tmp_path, LUAU / "world.luau", place, f"place {style}"))["parts"]
    assert 5_000 < len(parts) <= 25_000
    check(parts, style in STUDDED)


@needs_luau
def test_the_audit_refuses_a_bare_lawn(tmp_path: Path) -> None:
    said = run(tmp_path, BARE)
    assert said.startswith("NOT FINISHED")
    for measure in (
        "bare ground share",
        "small parts on 100 square studs",
        "levels of the ground",
        "largest one-colour share",
        "default grey parts",
    ):
        assert f"FIX  {measure}" in said


@needs_luau
def test_dressing_keeps_the_lanes_clear(tmp_path: Path) -> None:
    near, placed = map(int, run(tmp_path, LANES).split())
    assert near == 0
    assert placed > 60
