"""The scripts of the modelling guides, run through the real functions on a scene in memory."""

from __future__ import annotations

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

    scope = {"shapes": shapes, "cmds": cmds, "FOLDER": folder.as_posix()}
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


def test_the_dragon_is_built_painted_and_saved(tmp_path: Path) -> None:
    skin, details, paint = scripts("devflow-3d-modeling/dragon.md")
    # Coarse and small here: the same steps in a fraction of the time.
    assert "detail=52" in skin and 'material_name="Dragon"' in paint
    paint = paint.replace('material_name="Dragon"', 'material_name="Dragon", size=128')
    with scene() as now:
        assert run(skin.replace("detail=52", "detail=28"), tmp_path) == "Body"
        run(details, tmp_path)
        assert run(paint, tmp_path) == ["Dragon"]
        members = now.groups["Dragon"]
        assert {"Body", "Details", "Wing_L", "Wing_R", "Eye_iris_L", "Eye_lid_R"} <= set(members)
        for name in members:
            said = " ".join(problems(now, name))
            for fault in ("hole", "inside out", "disagree"):
                assert fault not in said, f"{name}: {said}"
            assert now.meshes[name]["uvs"], f"{name} lost its texture coordinates"
            assert now.sets[name] == "DragonSG"
        assert now.attributes["Dragon_file.fileTextureName"].endswith("textures/dragon.png")
    assert (tmp_path / "textures" / "dragon.png").read_bytes().startswith(b"\x89PNG")
    model = (tmp_path / "media" / "dragon.obj").read_text(encoding="utf-8")
    assert model.count("\no ") == len(members) and "mtllib dragon.mtl" in model
    library = (tmp_path / "media" / "dragon.mtl").read_text(encoding="utf-8")
    assert "newmtl DragonSG" in library and "dragon.png" in library


def test_the_other_scripts_of_the_guides_run(tmp_path: Path) -> None:
    sword, colours = scripts("devflow-3d-modeling/SKILL.md")
    (effects,) = scripts("devflow-vfx/SKILL.md")
    with scene() as now:
        assert run(sword, tmp_path) == ["Sword"]
        shapes.ball("Body", (1, 2, 1))
        shapes.tube("Horn_L", [(0, 2, 0), (0, 3, 0)], [0.2, 0.05])
        run(colours.replace("C:/project", tmp_path.as_posix()).replace("1024", "64"), tmp_path)
        assert now.sets["Body"] == now.sets["Horn_L"] == "DragonSG"
    with scene():
        run(effects, tmp_path)
    made = {f.stem for f in (tmp_path / "media" / "fx").glob("*.obj")}
    assert made == {"Slash", "Wave", "Dome", "Pillar", "Whirl", "Burst"}


@pytest.mark.parametrize("file", ["devflow-3d-modeling/SKILL.md", "devflow-vfx/SKILL.md"])
def test_the_guides_name_only_functions_that_exist(file: str) -> None:
    text = (GUIDES / file).read_text(encoding="utf-8")
    named = set(re.findall(r"shapes\.([a-z_]+)\(", text))
    assert len(named) >= 6 and all(callable(getattr(shapes, n, None)) for n in named), named
