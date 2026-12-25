"""The worlds of the library's WorldKit, built outside of Studio beside a stand-in of Roblox.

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
KIT = Path(devflow.__file__).parent / "repertoire" / "library" / "world-kit"
MODULES = ("Core", "Nature", "Buildings", "WorldKit")  # each needs only the ones before it
# How many parts a world may have: what the guide allows for a showcase.
BUDGETS = {
    "ancient-ruins": 13_000,
    "block-ravine": 15_000,
    "cute-village": 15_000,
    "floating-islands": 14_000,
    "haunted-forest": 14_000,
    "neon-city": 11_000,
    "volcanic-arena": 9_000,
}
# `require(script.Parent.Core)` finds the module that was given before.
REQUIRE = """
local here = {}
setmetatable(here, { __index = function(_, key) return if key == "Parent" then here else key end })
script, require = here, need
return true
"""

runtime = os.environ.get("DEVFLOW_LUAU_WEB", "")
needs_luau = pytest.mark.skipif(
    not (runtime and Path(runtime).is_file() and shutil.which("node")),
    reason="DEVFLOW_LUAU_WEB does not name luau-web's src/index.js, or there is no node",
)


def built(world: str, folder: Path) -> str:
    shim = folder / "require.luau"
    shim.write_text(REQUIRE, encoding="utf-8")
    files = [shim, *(KIT / f"{name}.luau" for name in MODULES), KIT / "worlds" / f"{world}.luau"]
    done = subprocess.run(
        ["node", str(LUAU / "run.mjs"), runtime, *map(str, files), str(LUAU / "world.luau")],
        input=world,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def numbers(part: dict[str, Any]) -> list[float]:
    return [*part["at"], *part["axes"], *part["size"], part["transparency"]]


def test_the_item_names_every_file_of_the_kit() -> None:
    item = json.loads((KIT / "item.json").read_text(encoding="utf-8"))
    there = {p.relative_to(KIT).as_posix() for p in KIT.rglob("*.luau")}
    assert set(item["files"]) == there
    assert {Path(f).stem for f in there if f.startswith("worlds/")} == set(BUDGETS)
    assert set(item["styles"]) == {f"world-{world}" for world in BUDGETS}


@needs_luau
@pytest.mark.parametrize("world", sorted(BUDGETS))
def test_a_world_is_whole_and_the_same_every_time(world: str, tmp_path: Path) -> None:
    first = built(world, tmp_path)
    assert first == built(world, tmp_path)

    parts = json.loads(first)["parts"]
    assert 1_000 < len(parts) <= BUDGETS[world]
    assert all(part["anchored"] for part in parts)
    assert all(math.isfinite(n) for part in parts for n in numbers(part))
    assert all(0 < side <= 2048 for part in parts for side in part["size"])
