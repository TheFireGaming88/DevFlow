"""The scripts of the modelling guides, run through the real functions on a scene in memory."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import pytest

from devflow.mcp import maya_shapes as shapes
from devflow.mcp.mesh_check import OUTLINE, ROOM, check
from devflow.repertoire.library import SHIPPED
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
        assert 5_000 < triangles <= ROOM["mount"]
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
    "file",
    [
        "devflow-3d-modeling/SKILL.md",
        "devflow-3d-modeling/ram.md",
        "devflow-3d-modeling/studs.md",
        "devflow-vfx/SKILL.md",
    ],
)
def test_the_guides_name_only_functions_that_exist(file: str) -> None:
    text = (GUIDES / file).read_text(encoding="utf-8")
    named = set(re.findall(r"shapes\.([a-z_]+)\(", text))
    assert len(named) >= 6 and all(callable(getattr(shapes, n, None)) for n in named), named


LIBRARY = {  # the finished models, what they are, and the room they have
    "anime-ink-warrior": "character",
    "ink-werewolf": "boss",
    "studded-drake": "mount",
    "studded-guardian": "boss",
    "studded-rex": "mount",
    "block-koi": "boss",
    "round-pet": "pet",
    "grave-knight": "character",
    "facet-fox": "weapon",
    "painted-blade": "character",
    "hover-mech": "character",
}


@pytest.mark.parametrize("name", LIBRARY)
def test_a_finished_model_asks_for_no_more_than_its_room(name: str) -> None:
    script = (SHIPPED / name / "model.py").read_text(encoding="utf-8")
    asked = [int(n) for n in re.findall(r"triangles=(\d+)", script)]
    assert sum(asked) <= ROOM[LIBRARY[name]]
    assert "within=0" not in script and "triangles=0" not in script


@pytest.mark.parametrize("name", ["facet-fox", "ink-werewolf"])
def test_a_finished_model_stays_in_its_room(name: str, tmp_path: Path) -> None:
    script = (SHIPPED / name / "model.py").read_text(encoding="utf-8")
    with scene() as now:
        run(re.sub(r"(?m)^SIZE = \d+", "SIZE = 64", script), tmp_path)
        count = {n: sum(len(f) - 2 for f in m["faces"]) for n, m in now.meshes.items()}
    hull = sum(k for n, k in count.items() if "utline" in n)
    body = sum(count.values()) - hull
    assert min(count.values()) > 0 and 0.4 * ROOM[LIBRARY[name]] < body <= ROOM[LIBRARY[name]]
    assert hull <= 1.02 * OUTLINE * body


@pytest.mark.parametrize("name", ["studded-guardian", "studded-drake"])
def test_a_studded_creature_comes_in_parts_that_move(name: str, tmp_path: Path) -> None:
    script = (SHIPPED / name / "model.py").read_text(encoding="utf-8")
    script = re.sub(r"(?m)^SIZE = \d+", "SIZE = 64", script)
    script = re.sub(r"detail=(\d+)", lambda m: f"detail={int(m[1]) // 3}", script)  # quicker
    with scene():
        file = run(script, tmp_path)
    text = Path(file).read_text(encoding="utf-8")
    parts = re.findall(r"(?m)^o (\S+)\n((?:# .*\n)*)", text)
    assert 15 <= len(parts) <= 22
    assert all("# pivot " in notes for _, notes in parts)
    holds = {n: re.findall(r"# parent (\S+)", notes) for n, notes in parts}
    assert sum(not up for up in holds.values()) == 1  # one body holds all the others
    assert {up[0] for up in holds.values() if up} <= set(holds)


def test_a_finished_object_is_lightened_in_place(tmp_path: Path) -> None:
    with scene() as now:
        shapes.make("Ball", shapes.ball_mesh(1.0, 14))
        shapes.make("Core", shapes.ball_mesh(0.4, 8))
        full = {n: len(m["faces"]) for n, m in now.meshes.items()}
        plan = {"Ball": [{"colour": "#c04030"}], "Core": [{"colour": "#202020"}]}
        shapes.paint(plan, (tmp_path / "ball.png").as_posix(), "Ball", 64, within=0)
        assert {n: len(m["faces"]) for n, m in now.meshes.items()} == full
        assert shapes.drop_hidden(["Ball", "Core"]) == ["Ball", "Core"]
        assert len(now.meshes["Ball"]["faces"]) > 0.8 * full["Ball"]
        shapes.lighten("Ball", triangles=300)
        ball = now.meshes["Ball"]
        assert 150 < sum(len(f) - 2 for f in ball["faces"]) <= 300 and now.sets["Ball"] == "BallSG"
        assert not [p for p in problems(now, "Ball") if "hole" in p or "disagree" in p]


def test_only_what_shares_a_picture_is_joined() -> None:
    with scene():
        for name in ("Mane", "Coat"):
            shapes.make(name, shapes.ball_mesh(1.0, 4), material=shapes.material(name, (1, 0, 0)))
        with pytest.raises(ValueError, match="different materials"):
            shapes.join("Body", ["Mane", "Coat"])


def test_a_model_script_runs_again_and_leaves_other_things_alone(tmp_path: Path) -> None:
    script = """
shapes.begin("Totem")
shapes.box("Stone", (1, 2, 1))
shapes.fang("Horn_L", (0.3, 1, 0), (0.8, 1.6, 0), 0.1)
shapes.mirror("Horn_L", "Horn_R")
shapes.join("Totem_top", ["Horn_?"], parent="Stone")
result = sorted(shapes.mine())
"""
    with scene() as now:
        shapes.make("Users_own", shapes.ball_mesh(1.0, 4))
        for _ in range(2):
            assert run(script, tmp_path) == ["Stone", "Totem_top"]
            assert sorted(now.meshes) == ["Stone", "Totem_top", "Users_own"]
        with pytest.raises(ValueError, match="new scene"):
            run('shapes.begin("Other")\nshapes.box("Stone", (1, 1, 1))', tmp_path)
        assert sorted(now.meshes) == ["Stone", "Totem_top", "Users_own"]


@pytest.mark.parametrize("name", ["facet-fox", "painted-blade"])
def test_a_library_script_replaces_its_last_run(name: str, tmp_path: Path) -> None:
    script = (SHIPPED / name / "model.py").read_text(encoding="utf-8")
    script = re.sub(r"(?m)^SIZE = \d+", "SIZE = 64", script)
    with scene() as now:
        run(script, tmp_path)
        first = (sorted(now.meshes), sorted(now.kinds))
        run(script, tmp_path)
        assert (sorted(now.meshes), sorted(now.kinds)) == first


def test_every_model_script_clears_its_last_run_and_says_how_to_run_it() -> None:
    models = [p for p in SHIPPED.glob("*/model.py") if "shapes." in p.read_text(encoding="utf-8")]
    assert len(models) >= 12
    for path in models:
        assert "\nshapes.begin(" in path.read_text(encoding="utf-8"), path
        use = json.loads((path.parent / "item.json").read_text(encoding="utf-8"))["use"]
        assert f"models/{path.parent.name}/model.py" in use, path


def test_a_changed_colour_reaches_a_material_that_exists() -> None:
    with scene() as now:
        shapes.material("Coat", (1, 0, 0), 0.8)
        assert shapes.material("Coat", (0, 0, 1), 0.3, glow=2) == "CoatSG"
        assert now.attributes["Coat.baseColor"] == [(0, 0, 1)]
        assert now.attributes["Coat.specularRoughness"] == 0.3
        assert now.attributes["Coat.emission"] == 2
        shapes.material("Coat", (1, 1, 1), texture="coat.png")  # now a picture holds the colour
        shapes.material("Coat", (0, 1, 0), texture="other.png")
        assert now.attributes["Coat.baseColor"] == [(1, 1, 1)]
        assert now.attributes["Coat_file.fileTextureName"] == "other.png"


def test_a_mesh_and_its_material_may_have_one_name() -> None:
    with scene() as now:
        assert shapes.box("Fur", (1, 1, 1), material=shapes.material("Fur", (1, 0, 0))) == "Fur"
        shapes.material("Fur", (0, 0, 1))
        assert now.attributes["Fur_material.baseColor"] == [(0, 0, 1)]
        assert now.sets["Fur"] == "FurSG" and list(now.meshes) == ["Fur"]
