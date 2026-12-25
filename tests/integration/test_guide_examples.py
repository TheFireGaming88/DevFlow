"""The scripts of the modelling guides, run through the real functions on a scene in memory."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import pytest

from devflow.mcp import maya_shapes as shapes
from devflow.mcp.mesh_check import check
from devflow.skills.service import GUIDES
from tests.maya_scene import Scene, scene


def scripts(file: str) -> list[str]:
    text = (GUIDES / file).read_text(encoding="utf-8")
    return re.findall(r"```python\n(.*?)```", text, re.DOTALL)


def run(code: str, folder: Path) -> Any:
    import maya.cmds as cmds  # type: ignore[import-not-found]

    scope = {"shapes": shapes, "cmds": cmds, "math": math, "FOLDER": folder.as_posix()}
    exec(compile(code, "guide", "exec"), scope)
    return scope.get("result")


def problems(now: Scene, name: str) -> list[str]:
    mesh = now.meshes[name]
    given = {
        "name": name,
        "points": mesh["points"],
        "counts": [len(f) for f in mesh["faces"]],
        "connects": [v for f in mesh["faces"] for v in f],
    }
    return [p for p in check(given).problems if "UV" not in p and "material" not in p]


def test_the_ram_is_built_painted_posed_and_saved(tmp_path: Path) -> None:
    build, paint = scripts("devflow-3d-modeling/ram.md")
    assert "size=1536" in paint
    with scene() as now:
        assert run(build, tmp_path) == "ready to paint"
        assert {"Head", "Brow_R", "Horn_R", "Pauldron0_L", "Mane_a"} <= set(now.meshes)
        for name in ("Torso", "Head", "Horn_L", "Pauldron0_R", "Mane_a", "Crest"):
            said = " ".join(problems(now, name))
            for fault in ("hole", "inside out", "disagree", "no area"):
                assert fault not in said, f"{name}: {said}"
        assert run(paint.replace("size=1536", "size=128"), tmp_path) == ["Ram"]
        members = set(now.groups["Ram"])
        assert members == {"Ram_head", "Ram_body", "Ram_FL", "Ram_FR", "Ram_HL", "Ram_HR"}
        triangles = 0
        for name in members:
            assert now.sets[name] == "RamSG"
            own = sum(len(f) - 2 for f in now.meshes[name]["faces"])
            assert own < 20_000, f"{name} has {own}: more than Roblox takes in one mesh"
            triangles += own
        assert 25_000 < triangles < 45_000
        assert now.attributes["Ram_file.fileTextureName"].endswith("textures/ram.png")
    for kind in ("", "_rough", "_metal", "_glow"):
        picture = tmp_path / "textures" / f"ram{kind}.png"
        assert picture.read_bytes().startswith(b"\x89PNG"), kind
    model = (tmp_path / "media" / "ram.obj").read_text(encoding="utf-8")
    assert model.count("\no ") == len(members) and "mtllib ram.mtl" in model
    library = (tmp_path / "media" / "ram.mtl").read_text(encoding="utf-8")
    assert "newmtl RamSG" in library and "map_Ke" in library and "map_Pm" in library


def test_the_other_scripts_of_the_guides_run(tmp_path: Path) -> None:
    torso, sword, drawn, colours = scripts("devflow-3d-modeling/SKILL.md")
    (effects,) = scripts("devflow-vfx/SKILL.md")
    with scene() as now:
        assert run(sword.replace("shade=0.3", "shade=0.3, size=64"), tmp_path) == ["Sword"]
        assert len(now.groups["Sword"]) >= 10
    with scene() as now:
        run(torso, tmp_path)
        shapes.blade("Horn_L", [(0, 2, 0), (0, 3, 0)], [0.2, 0])
        run(colours.replace("1024", "64"), tmp_path)
        assert now.sets["Torso"] == now.sets["Horn_L"] == "BeastSG"
    with scene() as now:
        assert run(drawn.replace("size=512", "size=64"), tmp_path) == "Arm_outline"
        assert {now.sets[n] for n in ("Scales", "Tail", "Arm")} == {"FishSG", "ArmSG"}
        assert (tmp_path / "textures" / "fish.png").read_bytes().startswith(b"\x89PNG")
    with scene():
        run(effects, tmp_path)
    made = {f.stem for f in (tmp_path / "media" / "fx").glob("*.obj")}
    assert made == {"Slash", "Wave", "Dome", "Pillar", "Whirl", "Burst"}


@pytest.mark.parametrize(
    "file", ["devflow-3d-modeling/SKILL.md", "devflow-3d-modeling/ram.md", "devflow-vfx/SKILL.md"]
)
def test_the_guides_name_only_functions_that_exist(file: str) -> None:
    text = (GUIDES / file).read_text(encoding="utf-8")
    named = set(re.findall(r"shapes\.([a-z_]+)\(", text))
    assert len(named) >= 6 and all(callable(getattr(shapes, n, None)) for n in named), named
