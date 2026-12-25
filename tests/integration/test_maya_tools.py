"""What the Maya server reads, shows and fetches, against a stand-in for Maya and for Poly
Haven. It shows that DevFlow asks the right things and puts everything back; it cannot show how
Maya itself answers."""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import types
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.errors import DevFlowError
from devflow.mcp import maya_file, polyhaven
from devflow.mcp.maya_port import run as run_in_maya
from devflow.mcp.maya_server import MayaTools
from devflow.policy.inline import InlineApprovals
from tests.fakes.fake_maya import FakeMaya

QUIET = lambda _: None  # noqa: E731


class RichMaya(FakeMaya):
    """Answers for one rigged knight, a few commands and one node type."""

    def _answer(self, name: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        first = args[0] if args else None
        if name == "help":
            if kwargs.get("list"):
                return ["polyBevel3", "polyCube", "move"]
            if first == "polyBevel3":
                return "\nSynopsis: polyBevel3 [flags]\nFlags:\n  -f -fraction Float\n"
            raise RuntimeError(f"Object {first} not found")
        if name == "allNodeTypes":
            return ["standardSurface", "polyBevel3", "mesh"]
        if name == "attributeInfo":
            return ["base", "baseColor", "baseColorR", "coat", "polygon"]
        if name == "attributeQuery":
            if kwargs.get("listParent"):
                return ["baseColor"] if first == "baseColorR" else None
            if kwargs.get("attributeType"):
                return "float3" if first == "baseColor" else "enum" if first == "coat" else "float"
            if kwargs.get("listEnum"):
                return ["off:on"] if first == "coat" else None
            if kwargs.get("listDefault"):
                return [0.8] if first == "base" else None
            if kwargs.get("rangeExists"):
                return first == "base"
            return [0.0, 1.0]
        if name == "pluginInfo":
            return ["mtoa"] if kwargs.get("listPlugins") else True
        if name == "ls":
            if kwargs.get("type") == "transform":
                return ["|Knight"]
            wanted = {"file": "steel_file", "skinCluster": "skin1", "blendShape": "faces1"}
            found = wanted.get(str(kwargs.get("type")))
            if found:
                return [found] if found in first else []
            if kwargs.get("type") == "aiSkyDomeLight":
                return ["sky|skyShape"]
            return super()._answer(name, args, kwargs)
        if name == "listRelatives":
            if kwargs.get("type") == "constraint":
                return None
            if kwargs.get("shapes"):
                return ["|Knight|KnightShape"]
            return ["|Knight|Sword"] if kwargs.get("children") else ["|Knight"]
        if name == "nodeType":
            kinds = {"|Knight": "transform", "steel": "standardSurface", "skin1": "skinCluster"}
            return kinds.get(first, "blendShape" if first == "faces1" else "mesh")
        if name == "getAttr":
            attribute = str(first).rpartition(".")[2]
            if attribute in ("translate", "rotate", "scale", "jointOrient"):
                return [(0.0, 1.0, 2.0)]
            if attribute == "fileTextureName":
                return "C:/gone/steel.png"
            return "sRGB" if attribute == "colorSpace" else True
        if name == "listHistory":
            return ["steel_file"] if first == "steel" else ["skin1", "faces1", "KnightShape"]
        if name == "listConnections":
            if kwargs.get("type") == "animCurve":
                return ["Knight.translateY", "curve1", "Knight.rotateX", "curve2"]
            if kwargs.get("type") == "shadingEngine":
                return ["steelSG", "steelSG"]
            if kwargs.get("plugs"):
                return ["defaultTextureList1.textures", "steel.baseColor"]
            return ["steel"]
        if name == "keyframe":
            return [1.0, 12.0, 24.0, 1.0]
        if name == "skinCluster":
            return ["hips", "spine"] if kwargs.get("influence") else 4
        if name == "listAttr":
            return ["smile"] if kwargs.get("multi") else None
        if name == "polyUVSet":
            return ["map1"]
        if name == "playbackOptions":
            return 1.0 if kwargs.get("minTime") else 31.0
        return super()._answer(name, args, kwargs)


@pytest.fixture
def maya() -> Iterator[RichMaya]:
    fake = RichMaya()
    yield fake
    fake.close()


@pytest.fixture
def ctx(home: Path) -> AppContext:
    return initialize(home)[0]


def said(answer: dict[str, Any]) -> str:
    return str(answer["content"][-1]["text"])


def call(tools: MayaTools, name: str, **args: Any) -> dict[str, Any]:
    return tools.call(name, args, threading.Event(), QUIET)


# --- looking things up ---------------------------------------------------------------------


def test_the_running_maya_tells_its_own_commands_and_nodes(ctx: AppContext, maya: RichMaya) -> None:
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port)
    answer = call(tools, "maya_help", names=["polyBevel3", "standardSurface", "POLY cube", "xyz"])
    assert not answer["isError"], said(answer)
    text = said(answer)
    assert "-fraction Float" in text and "CommandsPython/polyBevel3.html" in text
    assert "base float = 0.8 [0..1]" in text and "coat enum {off:on}" in text
    assert "baseColorR" not in text  # one channel of baseColor
    assert "POLY cube: commands: polyCube; nodes: none" in text
    assert "xyz: commands: none; nodes: none. It may belong to a plug-in" in text
    some = said(call(tools, "maya_help", names=["standardSurface.coat"]))
    assert "coat enum" in some and "\nbase " not in some
    assert call(tools, "maya_help", names=[])["isError"]


def test_one_object_is_told_in_full(ctx: AppContext, maya: RichMaya) -> None:
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port)
    answer = call(tools, "maya_scene", pattern="Knight", detail=True)
    assert not answer["isError"], said(answer)
    knight = json.loads(said(answer))["objects"][0]
    assert knight["world_box"]["size"] == [2.0, 4.0, 2.0]
    assert knight["animation"] == {
        "attributes": ["translateY", "rotateX"],
        "keys": 3,
        "from": 1.0,
        "to": 24.0,
    }
    (shape,) = knight["shapes"]
    assert shape["counts"]["triangle"] == 12 and shape["uv_sets"] == ["map1"]
    assert shape["skin"]["joints"] == ["hips", "spine"] and shape["skin"]["most_per_point"] == 4
    assert shape["blend_shapes"] == {"faces1": ["smile"]}
    (steel,) = shape["materials"]
    assert steel["type"] == "standardSurface" and steel["group"] == "steelSG"
    assert steel["pictures"] == [
        {
            "file": "C:/gone/steel.png",
            "found": False,
            "colour_space": "sRGB",
            "into": ["steel.baseColor"],
        }
    ]


def test_an_error_shows_the_line_of_the_script(maya: RichMaya) -> None:
    failed = run_in_maya("a = 1\ndef build():\n    return a / 0\nbuild()", port=maya.port)
    assert "return a / 0" in failed["error"] and "line 3" in failed["error"]
    assert "ZeroDivisionError" in failed["error"] and "_devflow_job" not in failed["error"]
    wrong = run_in_maya("x = (1", port=maya.port)
    assert "SyntaxError" in wrong["error"] and "_devflow_job" not in wrong["error"]


# --- looking at an animation -----------------------------------------------------------------


class Drawing:
    """Stands in for PySide6.QtGui, which Maya brings along."""

    pages: list[Drawing] = []

    def __init__(self, *given: Any) -> None:
        self.given, self.drawn, self.words = given, [], []  # type: ignore[var-annotated]
        self.pages.append(self)

    def __getattr__(self, name: str) -> Any:
        return lambda *a: None

    def drawImage(self, x: int, y: int, picture: Any) -> None:
        self.drawn.append((x, y))

    def drawText(self, x: int, y: int, words: str) -> None:
        self.words.append(words)

    def save(self, path: str, kind: str) -> None:
        Path(path).write_bytes(b"\x89PNG sheet")


def test_moments_of_an_animation_come_as_one_sheet(
    ctx: AppContext, maya: RichMaya, monkeypatch: pytest.MonkeyPatch
) -> None:
    Drawing.pages = []

    class Image(Drawing):
        Format = types.SimpleNamespace(Format_RGB32=4)

    drawing = types.SimpleNamespace(QImage=Image, QPainter=Drawing, QColor=Drawing)
    monkeypatch.setitem(sys.modules, "PySide6", types.SimpleNamespace(QtGui=drawing))
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port)
    maya.nodes = ["|knight"]
    answer = call(tools, "maya_views", frames=6, style="xray")
    assert not answer["isError"], said(answer)
    assert [c["type"] for c in answer["content"]] == ["image", "text"]
    assert "frames 1, 7, 13, 19, 25, 31" in said(answer)
    shots = [k["frame"] for n, _, k in maya.calls if n == "playblast"]
    assert shots == [[1.0], [7.0], [13.0], [19.0], [25.0], [31.0]]
    painter = next(p for p in Drawing.pages if p.drawn)
    assert painter.drawn[:5] == [(0, 0), (384, 0), (768, 0), (1152, 0), (0, 384)]
    assert painter.words[-1] == "frame 31"
    page = next(p for p in Drawing.pages if len(p.given) == 3)
    assert page.given[:2] == (1536, 768)
    seen = [k for n, _, k in maya.calls if n == "modelEditor" and "xray" in k and k.get("edit")]
    assert seen[0]["xray"] is True and seen[0]["joints"] is True
    # The time and the drawing settings of the user are back.
    assert [a for n, a, k in maya.calls if n == "currentTime" and k.get("edit")][-1] == (1.0,)
    drawn = [a for n, a, _ in maya.calls if n == "setAttr" and "ssaoEnable" in a[0]]
    assert drawn == [
        ("hardwareRenderingGlobals.ssaoEnable", False),
        ("hardwareRenderingGlobals.ssaoEnable", True),
    ]


def test_a_look_this_maya_refuses_is_said(ctx: AppContext, maya: RichMaya) -> None:
    answer = maya._answer

    def refuse(name: str, args: Any, kwargs: Any) -> Any:
        if name == "modelEditor" and kwargs.get("displayLights") == "flat":
            raise RuntimeError("Invalid value")
        return answer(name, args, kwargs)

    maya._answer = refuse  # type: ignore[method-assign]
    maya.nodes = ["|knight"]
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port)
    done = call(tools, "maya_views", views=["front"], style="flat")
    assert not done["isError"] and "refused flat light" in said(done)
    assert call(tools, "maya_views", style="shiny")["isError"]


# --- a scene that is not open ------------------------------------------------------------------

SCENE = """//Maya ASCII 2027 scene
//Name: knight.ma
requires maya "2027";
requires -nodeType "aiStandardSurface" "mtoa" "5.6.0";
currentUnit -l centimeter -a degree -t film;
file -rdi 1 -ns "sword" -rfn "swordRN" -typ "mayaAscii" "C:/game/sword.ma";
file -r -ns "sword" -dr 1 -rfn "swordRN" -typ "mayaAscii" "C:/game/sword.ma";
createNode transform -s -n "persp";
\trename -uid "A";
\tsetAttr ".t" -type "double3" 28 21 28 ;
createNode camera -s -n "perspShape" -p "persp";
\tsetAttr -k off ".v" no;
createNode transform -n "Knight";
\tsetAttr ".t" -type "double3" 1 2.5 0 ;
createNode transform -n "Body" -p "Knight";
createNode mesh -n "BodyShape" -p "Body";
\tsetAttr -s 4 ".vt[0:3]"  0 0 0 1 0 0 1 1 0 0 1 0;
\tsetAttr -s 2 -ch 7 ".fc[0:1]" -type "polyFaces"
\t\tf 4 0 1 2 3
\t\tmu 0 4 0 1 2 3
\t\tf 3 0 1 4
\t\tmu 0 3 0 1 2;
createNode file -n "steel_file";
\tsetAttr ".ftn" -type "string" "C:/game/steel.png";
createNode script -n "sceneConfigurationScriptNode";
\tsetAttr ".b" -type "string" "playbackOptions -min 1 -max 48 -ast 1 -aet 48 ";
connectAttr "steel_file.oc" "steel.bc";
"""


def test_a_scene_that_is_not_open_is_read_as_text(
    ctx: AppContext, maya: RichMaya, tmp_path: Path
) -> None:
    (tmp_path / "knight.ma").write_text(SCENE, encoding="utf-8")
    tools = MayaTools(InlineApprovals(ctx.approvals), port=maya.port, project=tmp_path)
    found = json.loads(said(call(tools, "maya_scene", file="knight.ma")))
    assert maya.calls == []  # Maya was not asked
    assert found["maya"] == "2027" and found["plugins"] == ["mtoa"]
    assert found["references"] == ["C:/game/sword.ma"] and found["pictures"] == [
        "C:/game/steel.png"
    ]
    assert found["playback"] == [1.0, 48.0] and "centimeter" in found["units"]
    assert found["objects"] == [
        {"name": "|Knight", "type": "transform", "translate": [1.0, 2.5, 0.0]},
        {
            "name": "|Knight|Body",
            "type": "transform",
            "shapes": ["mesh"],
            "mesh": {"faces": 2, "triangles": 3},
        },
    ]
    for wrong in ("../knight.ma", "none.ma", "/etc/passwd"):
        assert call(tools, "maya_scene", file=wrong)["isError"]
    (tmp_path / "knight.mb").write_bytes(b"FOR8")
    with pytest.raises(DevFlowError, match="without opening"):
        maya_file.read(tmp_path / "knight.mb")
    (tmp_path / "notes.ma").write_text("hello", encoding="utf-8")
    with pytest.raises(DevFlowError, match="not a Maya ASCII"):
        maya_file.read(tmp_path / "notes.ma")


# --- Poly Haven --------------------------------------------------------------------------------

PNG, JPG, FBX = b"\x89PNG\r\n\x1a\nxx", b"\xff\xd8\xff\xe0yy", b"Kaydara FBX Binary  z"


def _file(name: str, data: bytes) -> dict[str, Any]:
    return {
        "url": f"https://dl.polyhaven.org/file/{name}",
        "size": len(data),
        "md5": hashlib.md5(data).hexdigest(),
    }


class Haven:
    """The answers of api.polyhaven.com in the form it gave them on 2026-12-25."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.files = {
            "ball_1k.fbx": FBX,
            "ball_diff_1k.jpg": JPG,
            "ball_nor_gl_1k.png": PNG,
            "ball_rough_1k.png": PNG + b"r",
            "ball_old_diff_1k.jpg": JPG + b"o",
        }

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        name = url.rpartition("/")[2]
        if name in self.files:
            return self.files[name]
        if "thumbs" in url:
            return b"RIFF\0\0\0\0WEBPVP8 "
        info = {
            "name": "Old Ball",
            "type": 2,
            "tags": ["toy", "leather"],
            "description": "A worn ball",
            "download_count": 5,
            "polycount": 37486,
            "dimensions": [221.4, 220, 220],
            "thumbnail_url": "https://cdn.polyhaven.com/asset_img/thumbs/ball.png?format=webp",
        }
        if "assets?" in url:
            return json.dumps({"ball": info, "tree": {**info, "name": "Tree", "tags": []}}).encode()
        if "/info/" in url:
            return json.dumps(info).encode()

        def one(name: str, form: str) -> dict[str, Any]:
            return {"1k": {form: _file(name, self.files[name])}}

        fbx = one("ball_1k.fbx", "fbx")
        along = ("ball_diff_1k.jpg", "ball_nor_gl_1k.exr", "ball_rough_1k.exr")
        fbx["1k"]["fbx"]["include"] = {f"textures/{n}": {} for n in along}
        return json.dumps(
            {
                "Diffuse": one("ball_diff_1k.jpg", "jpg"),
                "nor_gl": one("ball_nor_gl_1k.png", "png"),
                "Rough": one("ball_rough_1k.png", "png"),
                "old_diff": one("ball_old_diff_1k.jpg", "jpg"),
                "nor_dx": one("ball_nor_gl_1k.png", "png"),
                "fbx": fbx,
            }
        ).encode()


def test_the_search_names_its_source_and_shows_pictures(ctx: AppContext) -> None:
    fetch = Haven()
    tools = MayaTools(InlineApprovals(ctx.approvals), haven=polyhaven.PolyHaven(fetch))
    answer = call(tools, "maya_find_asset", words="leather ball", kind="models")
    assert [c["type"] for c in answer["content"]] == ["image", "image", "text"]
    text = said(answer)
    assert "Poly Haven" in text and "CC0" in text and '"id": "ball"' in text
    assert text.index('"ball"') < text.index('"tree"') and "20,000" in text
    call(tools, "maya_find_asset", words="toy", kind="models")
    assert sum("assets?" in u for u in fetch.asked) == 1  # the list is asked for once
    assert not any("leather" in u for u in fetch.asked)  # the words stay on this computer
    assert call(tools, "maya_find_asset", words="zzz", kind="models")["isError"]


def test_an_asset_is_fetched_after_the_yes_and_put_into_the_scene(
    ctx: AppContext, maya: RichMaya, tmp_path: Path
) -> None:
    fetch = Haven()
    task = ctx.tasks.submit("add a ball")
    asker = InlineApprovals(ctx.approvals, task_id=task.id, poll_seconds=0.01)
    tools = MayaTools(asker, port=maya.port, project=tmp_path, haven=polyhaven.PolyHaven(fetch))
    out: list[dict[str, Any]] = []
    worker = threading.Thread(target=lambda: out.append(call(tools, "maya_add_asset", id="ball")))
    worker.start()
    while not (waiting := ctx.approvals.list_approvals()):
        worker.join(0.02)
    assert "Poly Haven" in waiting[0].description and "4 files" in waiting[0].description
    assert not (tmp_path / "assets").exists()
    ctx.approvals.decide(waiting[0].id, approve=False)
    worker.join(10)
    assert out[0]["isError"] and not any("dl.polyhaven" in u for u in fetch.asked)
    assert maya.calls == []

    free = MayaTools(
        asker, port=maya.port, ask=False, project=tmp_path, haven=polyhaven.PolyHaven(fetch)
    )
    levels = {"|ball_LOD0|s": 74_000, "|ball_LOD1|s": 18_000, "|ball_LOD2|s": 4_000}
    answer = maya._answer

    def scene(name: str, args: Any, kwargs: Any) -> Any:
        if name == "ls" and kwargs.get("type") == "mesh":
            return list(levels)
        if name == "listRelatives" and kwargs.get("parent"):
            return [args[0].rpartition("|")[0]]
        if name == "polyEvaluate":
            return levels[args[0]]
        if name == "listConnections" and kwargs.get("type") == "shadingEngine":
            return ["ballSG"]
        if name == "listConnections" and args[0] == "ballSG.surfaceShader":
            return ["ball"]
        if name == "sets" and kwargs.get("query"):
            return ["|ball_LOD1|s"]
        if name == "objExists":
            return False
        if name == "file" and kwargs.get("i"):
            return ["|ball_LOD0"]
        return answer(name, args, kwargs)

    maya._answer = scene  # type: ignore[method-assign]
    done = call(free, "maya_add_asset", id="ball")
    assert not done["isError"], said(done)
    result = json.loads(said(done).partition("\n")[2])
    assert result["triangles"] == {"|ball_LOD1": 18_000} and result["level"] == 1
    assert result["material_as_the_file_has_it"] == []
    assert ("delete", (["|ball_LOD0", "|ball_LOD2"],), {}) in maya.calls
    folder = tmp_path / "assets" / "polyhaven" / "ball"
    assert {f.name for f in folder.iterdir()} == {
        "ball_1k.fbx",
        "ball_diff_1k.jpg",
        "ball_nor_gl_1k.png",
        "ball_rough_1k.png",
    }
    links = [a for n, a, _ in maya.calls if n == "connectAttr"]
    assert ("ball_mat_file.outColor", "ball_mat.baseColor") in links
    assert ("sets", (["|ball_LOD1|s"],), {"edit": True, "forceElement": "ball_matSG"}) in maya.calls


@pytest.mark.parametrize("change", ["other", "larger", "kind"])
def test_a_file_that_is_not_the_announced_one_stays_out(tmp_path: Path, change: str) -> None:
    fetch = Haven()
    haven = polyhaven.PolyHaven(fetch)
    asset = haven.asset("ball")
    if change == "other":
        fetch.files["ball_diff_1k.jpg"] = JPG[:-1] + b"!"
    elif change == "larger":
        fetch.files["ball_diff_1k.jpg"] = JPG + b"more"
    else:  # announced correctly, but not a picture
        fetch.files["ball_diff_1k.jpg"] = b"MZ program"
        asset = haven.asset("ball")
    with pytest.raises(DevFlowError, match="not the file"):
        haven.download(asset, tmp_path, threading.Event(), QUIET)
    assert not (tmp_path / asset.folder / "ball_diff_1k.jpg").exists()


def test_only_the_documented_hosts_are_read() -> None:
    for url in ("http://api.polyhaven.com/x", "https://example.com/x", "file:///etc/passwd"):
        with pytest.raises(DevFlowError, match="refused"):
            polyhaven.fetch(url, 10)
    haven = polyhaven.PolyHaven(lambda url, limit: b"{}")
    for name in ("../../x", "", "a/b"):
        with pytest.raises(DevFlowError):
            haven.asset(name)
