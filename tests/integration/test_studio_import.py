"""Models, pictures and kits brought into Roblox Studio, against a stand-in for its MCP server
that really runs the Luau DevFlow sends (tests/luau/studio.mjs).

It needs `luau-web` from npm: DEVFLOW_LUAU_WEB is the path to its src/index.js.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import threading
import time
import zlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from devflow.app_context import AppContext, initialize
from devflow.capabilities.apps import Prepared
from devflow.config.settings import ClaudeCliSettings
from devflow.core.processes import own_command
from devflow.domain.enums import ApprovalState
from devflow.domain.models import Approval
from devflow.errors import DevFlowError
from devflow.mcp import model_file, studio_link
from devflow.mcp.client import Connection
from devflow.mcp.studio_link import Studio, StudioError, lua, studios
from devflow.mcp.studio_server import StudioTools
from devflow.policy import programs as asking
from devflow.policy.inline import InlineApprovals
from devflow.repertoire.library import Library
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude

RUNTIME = os.environ.get("DEVFLOW_LUAU_WEB", "")
SERVER = Path(__file__).parents[1] / "luau" / "studio.mjs"
needs_luau = pytest.mark.skipif(
    not (RUNTIME and shutil.which("node")), reason="needs node and DEVFLOW_LUAU_WEB"
)


def png(
    wide: int,
    high: int,
    rows: list[list[int]],
    *,
    kind: int = 6,
    depth: int = 8,
    palette: bytes = b"",
    clear: bytes = b"",
    level: int = 9,
) -> bytes:
    """A PNG whose lines use the five row filters in turn."""

    def chunk(name: bytes, data: bytes) -> bytes:
        body = name + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[kind]
    step = max(1, channels * depth // 8)
    lines, before = b"", [0] * ((wide * channels * depth + 7) // 8)
    for y, row in enumerate(rows):
        if depth == 8:
            raw = row
        elif depth == 16:
            raw = [b for v in row for b in (v, 255 - v)]
        else:
            bits = "".join(f"{v:0{depth}b}" for v in row)
            bits += "0" * (-len(bits) % 8)
            raw = [int(bits[i : i + 8], 2) for i in range(0, len(bits), 8)]
        out = []
        for x, v in enumerate(raw):
            a = raw[x - step] if x >= step else 0
            b, c = before[x], before[x - step] if x >= step else 0
            p = a + b - c
            near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            out.append((v - (0, a, b, (a + b) // 2, near)[y % 5]) % 256)
        lines += bytes([y % 5, *out])
        before = raw
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", wide, high, depth, kind, 0, 0, 0))
        + (chunk(b"PLTE", palette) if palette else b"")
        + (chunk(b"tRNS", clear) if clear else b"")
        + chunk(b"IDAT", zlib.compress(lines, level)[:40])
        + chunk(b"IDAT", zlib.compress(lines, level)[40:])
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def studio(monkeypatch: pytest.MonkeyPatch) -> Iterator[Studio]:
    opened = Studio({"command": "node", "args": [str(SERVER), RUNTIME]})
    yield opened
    opened.close()


@pytest.fixture
def home(tmp_path: Path) -> AppContext:
    context, _, _ = initialize(tmp_path / "home")
    return context


@pytest.fixture
def tools(home: AppContext, studio: Studio, tmp_path: Path) -> StudioTools:
    root = tmp_path / "game"
    root.mkdir()
    return StudioTools(
        InlineApprovals(home.approvals),
        studio,
        project=root,
        library=Library(home.db),
    )


def luau(studio: Studio, code: str) -> Any:
    """Look into the stand-in's place."""
    studio.choose(None)
    code = f'return game:GetService("HttpService"):JSONEncode((function() {code} end)())'
    return json.loads(
        studio._tool(
            "execute_luau",
            {
                "code": code,
                "datamodel_type": "Edit",
                "studio_id": studio._id,
            },
            30,
        ).removeprefix("Result:\n")
    )


def use(tools: StudioTools, tool: str, **args: Any) -> str:
    said: list[str] = []
    answer = tools.call(tool, args, threading.Event(), said.append)
    assert not answer["isError"], answer
    return str(answer["content"][0]["text"])


# --- reading a model ---------------------------------------------------------------------

BODY = """mtllib dino.mtl
o Body
# pivot 0 1 0
v -1 0 -2
v 1 0 -2
v 1 2 -2
v -1 2 -2
v -1 0 2
v 1 0 2
v 1 2 2
v -1 2 2
vt 0 0
vt 1 0
vt 1 1
vt 0 1
usemtl Skin
f 4/4 3/3 2/2 1/1
f 5/1 6/2 7/3 8/4
f 1/1 2/2 6/3 5/4
f 3/1 4/2 8/3 7/4
f 2/1 3/2 7/3 6/4
f 4/1 1/2 5/3 8/4
o Jaw
# pivot 0 1 2
# parent Body
v -0.5 0.5 2
v 0.5 0.5 2
v 0 0.5 3
v 0 1 2
usemtl Teeth
f 9 11 10
f 9 10 12
f 10 11 12
f 11 9 12
"""
LOOKS = """newmtl Skin
Kd 0.2 0.4 0.6
map_Kd tex/skin.png
norm tex/skin-n.png
newmtl Teeth
Kd 0.9 0.8 0.7
Ke 1 1 0
"""


def model(root: Path) -> Path:
    (root / "models" / "tex").mkdir(parents=True)
    (root / "models" / "dino.obj").write_text(BODY)
    (root / "models" / "dino.mtl").write_text(LOOKS)
    rows = [[x * 20 % 256, y * 30 % 256, 5, 255] for y in range(8) for x in range(8)]
    lines = [[v for p in rows[y * 8 : y * 8 + 8] for v in p] for y in range(8)]
    (root / "models" / "tex" / "skin.png").write_bytes(png(8, 8, lines))
    (root / "models" / "tex" / "skin-n.png").write_bytes(png(8, 8, [[128, 128, 255, 255] * 8] * 8))
    return root / "models" / "dino.obj"


def test_a_model_is_read_with_its_looks_pivots_and_parents(tmp_path: Path) -> None:
    body, jaw = model_file.read(model(tmp_path))
    assert (body.name, len(body.triangles), len(body.points)) == ("Body", 12, 8)
    assert len(body.normals) == 6  # a box without normals keeps its hard edges
    assert body.look.colour == (0.2, 0.4, 0.6)
    assert {k: p.name for k, p in body.look.pictures.items()} == {
        "colour": "skin.png",
        "normal": "skin-n.png",
    }
    assert (jaw.parent, jaw.pivot, jaw.look.glow) == ("Body", (0.0, 1.0, 2.0), 1.0)
    model_file.place([body, jaw], scale=2, turn=180)
    assert jaw.pivot == (0.0, 2.0, -4.0)  # the front is now -Z, as in Roblox
    assert body.size == (4.0, 4.0, 8.0)


def test_a_model_that_roblox_does_not_take_is_named(tmp_path: Path) -> None:
    lines = ["o Wall", *(f"v {i} {i % 7} {i % 3}" for i in range(20_003))]
    lines += [f"f {i} {i + 1} {i + 2}" for i in range(1, 20_002)]
    file = tmp_path / "wall.obj"
    file.write_text("\n".join(lines))
    with pytest.raises(DevFlowError, match="Wall has 20001 triangles"):
        model_file.read(file)
    file.write_text("o Empty\nv 0 0 0\n")
    with pytest.raises(DevFlowError, match="holds no faces"):
        model_file.read(file)
    file.write_text("v 0 0 0\nf 1 2 3\n")
    with pytest.raises(DevFlowError, match="line 2"):
        model_file.read(file)


def test_an_object_with_two_materials_becomes_two_parts(tmp_path: Path) -> None:
    file = tmp_path / "two.obj"
    file.write_text(
        "o Head\nv 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nusemtl A\nf 1 2 3\nusemtl B\nf 1 2 4\n"
    )
    first, second = model_file.read(file)
    assert (first.name, second.name, second.parent) == ("Head_A", "Head_B", "Head_A")
    assert second.source == [0, 1, 3]  # for the skin, which counts the object's points


def test_objects_without_a_joint_become_one_mesh_for_each_look(tmp_path: Path) -> None:
    lines, at = ["mtllib m.mtl"], 0

    def object_(name: str, looks: str, *notes: str) -> None:
        nonlocal at
        lines.extend([f"o {name}", *(f"# {n}" for n in notes)])
        for k, look in enumerate(looks):
            lines.extend(
                [f"v {at + k} 0 0", f"v {at + k} 1 0", f"v {at + k} 0 1", f"usemtl {look}"]
            )
            lines.append(f"f {at + 3 * k + 1} {at + 3 * k + 2} {at + 3 * k + 3}")
        at += 3 * len(looks)

    object_("Scale1", "A", "pivot 0 0 0")
    object_("Horn", "B", "pivot 0 0 0")
    object_("Eye", "AB", "pivot 0 0 0")
    object_("Neck", "A", "pivot 0 0 0")
    object_("Jaw", "A", "pivot 0 0 0", "parent Neck")
    object_("Wheel", "A", "pivot 0 2 0")
    (tmp_path / "m.obj").write_text("\n".join(lines))
    (tmp_path / "m.mtl").write_text("newmtl A\nKd 1 0 0\nnewmtl B\nKd 0 1 0\n")
    parts = model_file.read(tmp_path / "m.obj")
    corners = {p.points[c[0]] for p in parts for t in p.triangles for c in t}
    joined = model_file.united(parts)
    assert [(p.name, p.parent, len(p.triangles)) for p in joined] == [
        ("Scale1", None, 2),
        ("Horn", None, 2),
        ("Neck", None, 1),
        ("Jaw", "Neck", 1),
        ("Wheel", None, 1),
    ]
    assert {p.points[c[0]] for p in joined for t in p.triangles for c in t} == corners


def test_values_and_studios_are_written_and_read() -> None:
    assert lua({"a": [1, 2.5, True, None], "b": 'x"\\\n'}) == (
        '{["a"]={1,2.5,true,nil},["b"]="x\\"\\\\\\n"}'
    )
    one = "0a1b2c3d-0000-1111-2222-333344445555"
    assert studios(f"Studio {one}: Dino Mine") == [{"id": one, "name": ""}]
    assert studios('{"studios": [{"studio_id": "a", "name": "Mine"}]}') == [
        {"id": "a", "name": "Mine"}
    ]
    assert studios("[]") == studios("") == []


# --- the way into the place ----------------------------------------------------------------


@needs_luau
@pytest.mark.parametrize(
    "kind,depth", [(6, 8), (2, 8), (0, 8), (4, 8), (3, 8), (3, 4), (3, 1), (0, 2), (6, 16)]
)
@pytest.mark.parametrize("level", [0, 1, 9])
def test_every_kind_of_png_arrives_as_it_is(
    studio: Studio, kind: int, depth: int, level: int
) -> None:
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[kind]
    top = 2 ** min(depth, 8)
    wide, high = 13, 11
    rows = [[(x * 7 + y * 13 + x * y) % top for x in range(wide * channels)] for y in range(high)]
    colours = bytes((i * k) % 256 for i in range(top) for k in (3, 5, 7)) if kind == 3 else b""
    clear = bytes([0, 100]) if kind == 3 else b""
    data = png(wide, high, rows, kind=kind, depth=depth, palette=colours, clear=clear, level=level)

    def expected(x: int, y: int) -> list[int]:
        v = rows[y][x * channels : (x + 1) * channels]
        if kind == 3:
            alpha = clear[v[0]] if v[0] < len(clear) else 255
            return [*colours[v[0] * 3 : v[0] * 3 + 3], alpha]
        v = [i * 255 // (top - 1) for i in v]
        colour = v[:3] if channels > 2 else [v[0]] * 3
        return [*colour, v[-1] if channels in (2, 4) else 255]

    studio.choose(None)
    made = studio.job("image", {"name": studio.send(data), "title": "x"})
    assert (made["wide"], made["high"]) == (wide, high)
    points = [(0, 0), (12, 10), (5, 1), (6, 2), (7, 3), (12, 4), (3, 9)]
    asked = ",".join(f"studio.pixel({lua(made['uri'])}, {x}, {y})" for x, y in points)
    found = luau(studio, f"return {{{asked}}}")
    assert found == [expected(*p) for p in points]


@needs_luau
def test_a_large_picture_is_halved(studio: Studio) -> None:
    rows = [[200 if (x + y) % 2 else 100 for x in range(1200)] for y in range(6)]
    studio.choose(None)
    made = studio.job("image", {"name": studio.send(png(1200, 6, rows, kind=0)), "title": "x"})
    assert (made["wide"], made["high"]) == (600, 3)
    assert luau(studio, f"return studio.pixel({lua(made['uri'])}, 5, 1)") == [150, 150, 150, 255]


@needs_luau
def test_a_model_becomes_real_mesh_parts(tools: StudioTools, studio: Studio) -> None:
    model(tools.project)
    said = use(tools, "studio_import_model", file="models/dino.obj", name="Rex",
               into="Workspace.Dinos", position=[10, 0, 5], height=4)  # fmt: skip
    assert "Workspace.Dinos.Rex: 2 MeshPart(s), 16 triangles, 4.0 x 4.0 x 10.0 studs" in said
    assert "4 new asset(s) of user:77" in said
    seen = luau(
        studio,
        """
        local rex = workspace.Dinos.Rex
        local left = game:GetService("ServerStorage"):FindFirstChild("DevFlowTransfer")
        local out = { names = {}, clean = left == nil }
        local function xyz(v) return { v.X, v.Y, v.Z } end
        for _, p in rex:GetChildren() do
            local s = p:FindFirstChildOfClass("SurfaceAppearance")
            table.insert(out.names, p.Name)
            out[p.Name] = {
                class = p.ClassName, at = xyz(p.CFrame), size = xyz(p.Size),
                anchored = p.Anchored, material = p.Material.Name,
                maps = if s then { s.ColorMap, s.NormalMap } else nil,
            }
        end
        local j = rex.Body.Jaw
        out.joint = { j.ClassName, j.C0.X, j.C0.Y, j.C0.Z, j.C1.X, j.C1.Y, j.C1.Z }
        out.pivot = { rex:GetPivot().X, rex:GetPivot().Y, rex:GetPivot().Z }
        local mesh = studio.stored[rex.Body.MeshId].object
        local n, f, up = 0, 0, 0
        for id, corners in mesh.Face do
            n += 1
            local function at(k) return mesh.Vertex[corners[k]] end
            local a, b, c = at(1), at(2), at(3)
            local normal = (b - a):Cross(c - a).Unit
            if normal:Dot(mesh.Normal[mesh.of.Normal[id][1]]) > 0.99 then f += 1 end
            if normal:Dot((a + b + c) / 3) > 0 then up += 1 end
        end
        out.faces = { n, f, up }
        out.undo = studio.undo
        return out""",
    )
    assert seen["names"] == ["Body", "Jaw"] and seen["clean"]
    body, jaw = seen["Body"], seen["Jaw"]
    assert body["class"] == "MeshPart" and body["anchored"] and not jaw["anchored"]
    # Twice as large, turned so that the jaw looks to -Z, standing where it was asked to.
    assert (body["at"], body["size"]) == ([10, 2, 5], [4, 4, 8])
    assert jaw["at"] == [10, 1.5, 0]
    assert jaw["material"] == "Neon" and body["maps"][0] != body["maps"][1]
    assert seen["joint"] == ["Motor6D", 0, 0, -4, 0, 0.5, 1]
    assert seen["pivot"] == [10, 0, 5]
    assert seen["faces"] == [12, 12, 12]  # normals fit, and every side looks outwards
    assert seen["undo"] == ["DevFlow: Rex: Commit"]


@needs_luau
def test_a_model_imported_again_takes_the_old_ones_place(
    tools: StudioTools, studio: Studio
) -> None:
    file = model(tools.project)
    use(tools, "studio_import_model", file="models/dino.obj", position=[7, 1, 0])
    file.write_text(BODY.replace("v 0 0.5 3", "v 0 0.5 4"))
    said = use(tools, "studio_import_model", file="models/dino.obj")
    assert "in the place of the old one" in said
    assert "1 new asset(s) of user:77, 3 already stored" in said
    seen = luau(studio, "return { #workspace:GetChildren(), workspace.dino.Body.CFrame.X }")
    assert seen == [1, 7]


@needs_luau
def test_what_is_gone_from_roblox_is_stored_again(tools: StudioTools, studio: Studio) -> None:
    model(tools.project)
    first = use(tools, "studio_import_model", file="models/dino.obj")
    assert "4 new asset(s)" in first
    luau(studio, "local uri = workspace.dino.Jaw.MeshId studio.stored[uri] = nil return 1")
    said = use(tools, "studio_import_model", file="models/dino.obj")
    assert "in the place of the old one" in said and "4 new asset(s)" in said
    assert luau(studio, "return studio.stored[workspace.dino.Jaw.MeshId] ~= nil") is True
    assert "4 already stored" in use(tools, "studio_import_model", file="models/dino.obj")


@needs_luau
def test_a_skin_with_joints_gets_bones(tools: StudioTools, studio: Studio) -> None:
    model(tools.project)
    skin = {"Body": [[0, 1.0]] * 4 + [[0, 0.25, 1, 0.75]] * 4}
    rig = {"joints": {"Hips": [None, [0, 1, -2]], "Chest": ["Hips", [0, 1.5, 2]]}, "skin": skin}
    (tools.project / "rig.json").write_text(json.dumps(rig))
    said = use(tools, "studio_import_model", file="models/dino.obj", rig="rig.json")
    assert "2 bones" in said
    seen = luau(
        studio,
        """
        local body = workspace.dino.Body
        local mesh = studio.stored[body.MeshId].object
        local hips, chest = body.Hips, body.Hips.Chest
        local bones, shares = {}, {}
        for _, b in mesh.bones do bones[b.Name] = { b.CFrame.X, b.CFrame.Y, b.CFrame.Z } end
        for v, p in mesh.pulls do
            local key = string.format("%d", mesh.Vertex[v].Z)
            shares[key] = p[2]
        end
        return {
            bones = bones, shares = shares,
            hips = { hips.ClassName, hips.CFrame.Z }, chest = { chest.CFrame.Y, chest.CFrame.Z },
        }""",
    )
    # In the mesh's own space: around the middle of the body, looking to -Z.
    assert seen["bones"] == {"Hips": [0, 0, 2], "Chest": [0, 0.5, -2]}
    assert seen["shares"] == {"2": [1], "-2": [0.25, 0.75]}
    assert (seen["hips"], seen["chest"]) == (["Bone", 2], [0.5, -4])


@needs_luau
def test_pictures_and_kits_come_from_the_library(tools: StudioTools, studio: Studio) -> None:
    said = use(tools, "studio_install_kit", id="roblox-studs", into="ReplicatedStorage")
    assert "ReplicatedStorage.RobloxStuds.Studs (new)" in said
    said = use(tools, "studio_upload_images", kit="roblox-studs", into="ReplicatedStorage")
    address = re.search(r"studs: (rbxassetid://\S+)", said)
    assert address and "ReplicatedStorage.RobloxStuds.ImageIds" in said
    seen = luau(
        studio,
        'local f = game:GetService("ReplicatedStorage").RobloxStuds '
        "return { f.Studs.Source, f.ImageIds.Source }",
    )
    folder = tools.library.get("roblox-studs").folder
    assert seen[0] == (folder / "Studs.luau").read_text(encoding="utf-8")
    assert f'["studs"] = "{address[1]}"' in seen[1]
    again = use(tools, "studio_upload_images", files=["library:roblox-studs/studs.png"])
    assert "0 new asset(s) of user:77, 1 already stored" in again


@needs_luau
def test_the_check_names_what_gives_unfinished_work_away(
    tools: StudioTools, studio: Studio
) -> None:
    luau(
        studio,
        """
        local function put(name, at, size, into)
            local part = Instance.new("Part")
            part.Name, part.Position, part.Size, part.Anchored = name, at, size, true
            part.Transparency, part.Color = 0, Color3.fromRGB(80, 120, 60)
            part.Parent = into or workspace
            return part
        end
        put("Ground", Vector3.new(0, 0, 0), Vector3.new(100, 2, 100))
        put("Rock", Vector3.new(5, 2, 5), Vector3.new(4, 2, 4))
        put("Bone", Vector3.new(5, 40, 5), Vector3.new(4, 2, 4))
        put("Skull", Vector3.new(5, 41.9, 5), Vector3.new(4, 2, 4))
        put("Crate", Vector3.new(20, 2, 5), Vector3.new(2, 2, 2)).Anchored = false
        -- Healthy: a leaf apart from its trunk, a cloud that is meant to hang, a crumb.
        local tree = Instance.new("Model") tree.Parent = workspace
        put("Trunk", Vector3.new(30, 4, 5), Vector3.new(1, 6, 1), tree)
        put("Leaf", Vector3.new(32, 12, 5), Vector3.new(3, 1, 3), tree)
        local sky = Instance.new("Folder") sky.Parent = workspace
        sky:SetAttribute("Floats", true)
        put("Cloud", Vector3.new(0, 90, 0), Vector3.new(20, 4, 9), sky)
        put("Crumb", Vector3.new(-30, 9, 5), Vector3.new(0.5, 0.5, 0.5))
        local mesh = Instance.new("MeshPart")
        mesh.Name, mesh.Position, mesh.Size = "Rex", Vector3.new(-20, 3, 0), Vector3.new(4, 4, 4)
        mesh.Anchored, mesh.Transparency, mesh.TextureID = true, 0, ""
        mesh.MaterialVariant, mesh.Color = "", Color3.fromRGB(10, 90, 40)
        mesh.Parent = workspace
        local gui = Instance.new("ScreenGui") gui.Parent = game:GetService("StarterGui")
        local label = Instance.new("TextLabel") label.Name = "Icon" label.Text = utf8.char(0x1F4A3)
        label.Visible = true label.Parent = gui
        local data = Instance.new("ModuleScript") data.Name = "TRexData"
        data.Source = 'return "' .. string.rep("TPtvE8YX", 3000) .. '"'
        data.Parent = game:GetService("ReplicatedStorage")
        local shop = Instance.new("Script") shop.Name = "Shop"
        shop.Source = "local a = 1\\nlocal b = 2\\nPay.OnServerEvent:Connect("
            .. "function(player, sum)\\n\\tplayer.leaderstats.Coins.Value += sum\\nend)"
        shop.Parent = game:GetService("ServerScriptService")
        return 1""",
    )
    said = use(tools, "studio_check")

    def line(start: str) -> str:
        found = [x for x in said.splitlines() if x.split(" x ", 1)[-1].startswith(start)]
        assert len(found) == 1, said
        return found[0]

    assert "Workspace.Rex" in line("meshes of one plain colour")
    assert line("groups of parts").startswith("1 x") and "2 part(s)" in line("groups of parts")
    assert "Crate" in line("loose parts")
    assert "StarterGui" in line("emoji")
    assert "TRexData" in line("scripts that carry packed data")
    assert "ServerScriptService.Shop:3: the server takes `sum` from the client as it is" in said
    assert "that is a bare map" in said and "neither Atmosphere nor Sky" in said


@needs_luau
def test_blocks_get_the_engines_own_studs(tools: StudioTools, studio: Studio) -> None:
    source = (tools.library.get("roblox-studs").folder / "Studs.luau").read_text(encoding="utf-8")
    seen = luau(
        studio,
        f"local Studs = (function() {source.replace('--!strict', '')} end)()"
        """
        local root = Instance.new("Folder")
        local function block(y, material)
            local part = Instance.new("Part")
            part.Size, part.Transparency = Vector3.new(4, y, 4), 0
            part.Material = Enum.Material[material]
            part.Parent = root
            return part
        end
        local plain, lamp, chip = block(4, "SmoothPlastic"), block(4, "Neon"), block(0.2, "Plastic")
        chip.Size = Vector3.new(0.3, 0.2, 0.3)
        local count = Studs.all(root)
        return { count, plain.TopSurface.Name, plain.Material.Name, lamp.TopSurface == nil }""",
    )
    assert seen == [1, "Studs", "Plastic", True]


@needs_luau
def test_less_is_sent_at_once_when_studio_takes_less(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STUDIO_LONGEST", "70000")
    studio.choose(None)
    data = os.urandom(100_000)
    name = studio.send(data)
    assert studio_link.PIECES[studio._piece] == 40_000
    seen = luau(
        studio,
        f'local f = game:GetService("ServerStorage").DevFlowTransfer["{name}"] '
        'return { #f:GetChildren(), f:GetAttribute("Pieces") }',
    )
    assert seen == [4, 4]


@needs_luau
def test_studio_says_why_it_stores_nothing(
    tools: StudioTools, studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    model(tools.project)
    luau(studio, "game.GameId = 0 return 1")
    with pytest.raises(StudioError, match="not published") as found:
        use(tools, "studio_import_model", file="models/dino.obj")
    assert found.value.state == "unpublished"
    fail = (
        'game.GameId = 22 table.insert(studio.fail, { Code = "NotAllowed", '
        'Reason = "Declined", Message = "no" }) return 1'
    )
    luau(studio, fail)
    with pytest.raises(StudioError, match=r"\(Declined\)") as found:
        use(tools, "studio_import_model", file="models/dino.obj")
    assert found.value.state == "no_uploads"
    # A limit is waited for, and what Roblox's review said is passed on.
    luau(
        studio,
        'table.insert(studio.fail, { Code = "RateLimited", Message = "slow", RetryAfter = 1 }) '
        'table.insert(studio.fail, { Code = "ContentRejected", Message = "bad" }) return 1',
    )
    monkeypatch.setattr(threading.Event, "wait", lambda self, timeout=None: False)
    with pytest.raises(StudioError, match=r"skin.*review rejected it \(bad\)"):
        use(tools, "studio_import_model", file="models/dino.obj")


@needs_luau
def test_what_is_missing_is_said_before_anything_is_stored(
    tools: StudioTools, studio: Studio
) -> None:
    file = model(tools.project)
    (file.parent / "tex" / "skin.png").write_bytes(b"GIF89a")
    with pytest.raises(DevFlowError, match="not a PNG"):
        use(tools, "studio_import_model", file="models/dino.obj")
    with pytest.raises(DevFlowError, match="outside the project"):
        use(tools, "studio_import_model", file="../dino.obj")
    assert luau(studio, "return studio.count") == 0


@needs_luau
def test_a_task_waits_for_the_user_when_the_place_is_not_published(
    home: AppContext, studio: Studio, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(asking, "LOOK_AGAIN", 0.1)
    root = tmp_path / "game"
    model(root)
    task = home.tasks.submit("a dinosaur")
    tools = StudioTools(
        InlineApprovals(home.approvals, task_id=task.id, poll_seconds=0.02),
        studio,
        project=root,
        library=Library(home.db),
    )
    luau(studio, "game.GameId = 0 return 1")
    answers: list[dict[str, Any]] = []

    def call() -> None:
        given = {"file": "models/dino.obj"}
        answers.append(tools.call("studio_import_model", given, threading.Event(), lambda _: None))

    def question() -> Approval:
        for _ in range(200):
            found = home.approvals.list_approvals(state=ApprovalState.PENDING, task_id=task.id)
            if found:
                return found[0]
            time.sleep(0.05)
        raise AssertionError("nobody was asked")

    work = threading.Thread(target=call, daemon=True)
    work.start()
    asked = question()
    assert asked.resolution_hint["program"]["state"] == "unpublished"
    assert "Publish to Roblox once" in asked.description
    home.approvals.decide(asked.id, approve=False, note="lascia stare")
    work.join(20)
    said = answers[0]["content"][0]["text"]
    assert answers[0]["isError"] and "lascia stare" in said and "into scripts" in said


@needs_luau
def test_the_server_program_brings_a_model_all_the_way(home: AppContext, tmp_path: Path) -> None:
    """As Claude Code starts it: its own process, which starts Studio's server in turn."""
    root = tmp_path / "game"
    model(root)
    studio = {"command": "node", "args": [str(SERVER), RUNTIME]}
    server = Connection(
        {
            **own_command("mcp-server", "studio", "--folder", str(root)),
            "env": {
                "DEVFLOW_HOME": str(home.settings.db_path.parent),
                "DEVFLOW_STUDIO_SERVER": json.dumps(studio),
            },
        }
    )
    try:
        said, failed = server.call("studio_import_model", {"file": "models/dino.obj"}, 60)
        assert not failed and "Workspace.dino: 2 MeshPart(s)" in said
        said, failed = server.call("studio_wait", {}, 60)
        assert not failed and "Dino Mine" in said
        said, failed = server.call("studio_import_model", {"file": "nothing.obj"}, 60)
        assert failed and "there is no .obj file nothing.obj" in said
    finally:
        server.close()


@pytest.mark.parametrize("auto", [True, False])
def test_a_task_with_studio_gets_the_server(
    home: AppContext,
    fake_claude: FakeClaude,
    tmp_path: Path,
    auto: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "game"
    root.mkdir()
    with home.db.transaction() as conn:
        projects_repo.create(conn, "game", root_path=str(root))
    prepared = Prepared({"command": "studio", "args": ["mcp"]})
    monkeypatch.setattr("devflow.capabilities.service.prepare", lambda *a, **k: prepared)
    home.capabilities.connect_app("game", "roblox-studio", test=False)
    task = home.tasks.submit("a dinosaur in Roblox", project="game")
    home.runner.permission_mode = "auto" if auto else "acceptEdits"
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)), base_env=fake_claude.base_env
    )
    options = home.runner.launch_options(task, adapter, None)
    server = options["mcp_servers"]["devflow_studio"]
    assert "studio" in server["args"] and str(root) in server["args"]
    studio = json.loads(server["env"]["DEVFLOW_STUDIO_SERVER"])
    assert studio == {"command": "studio", "args": ["mcp"]}
    link = options["mcp_servers"]["Roblox_Studio"]  # Studio's own, behind the healing link
    assert "studio-link" in link["args"]
    assert json.loads(link["env"]["DEVFLOW_STUDIO_SERVER"]) == studio
    allowed = [a for a in options["mcp_allowed_tools"] if "devflow_studio" in a]
    assert allowed == [f"mcp__devflow_studio__{'*' if auto else 'studio_wait'}"]
    assert "Never write mesh data" in options["append_system_prompt"]
