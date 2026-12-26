"""The shapes for Maya scripts are closed, face outward and keep their proportions."""

from __future__ import annotations

import math
import re
import time
import zlib
from itertools import pairwise
from typing import Any

import pytest

from devflow.mcp import maya_shapes as shapes
from devflow.mcp.mesh_check import Report, check

STAR = [
    (math.cos(a * math.pi / 5) * (1 + a % 2), math.sin(a * math.pi / 5) * (1 + a % 2))
    for a in range(10)
]
CREATURE = [
    {"at": (0, 3, 0), "radius": (1.5, 1.5, 2.6)},
    {"at": (0, 3.6, 2.4), "to": (0, 4.2, 3.4), "radius": 1.1, "radius_to": 1.0},
    {"at": (0, 4.2, 4.0), "size": (1.5, 1.4, 1.9), "radius": 0.5, "turn": (10, 0, 0)},
    {"at": (0.9, 2.2, 1.6), "to": (1, 0.3, 1.7), "radius": 0.6, "radius_to": 0.4, "mirror": True},
    {"at": (0.28, 4.35, 5.0), "radius": 0.15, "cut": True, "mirror": True, "blend": 0.06},
]


BALL = shapes.ball_mesh(1, 5)
SHOULDER = (0, 0, 0)
WING = [
    [SHOULDER, (1, 1, 0), (2, 1.4, 0)],
    [SHOULDER, (1.2, 0.3, 0), (2.2, 0.2, 0)],
    [SHOULDER, (0.8, -0.6, 0), (1.2, -1.2, 0)],
]


def judged(mesh: Any) -> Report:
    points, faces = mesh[:2]
    return check(
        {
            "name": "part",
            "points": points,
            "counts": [len(f) for f in faces],
            "connects": [v for f in faces for v in f],
        }
    )


@pytest.mark.parametrize(
    "mesh",
    [
        shapes.tube_mesh([(0, 0, 0), (0, 2, 0), (1, 4, 0), (3, 5, 1)], [0.6, 0.5, 0.3, 0.1]),
        shapes.tube_mesh([(0, 0, 0), (0, 2, 0)], [(0.6, 0.3), 0.1], sides=9, ends="point"),
        shapes.tube_mesh([(0, 0, 0), (4, 0, 0)], 0.3, ends="flat", twist=40),
        shapes.lathe_mesh([(0, 0), (1, 0), (1.2, 0.5), (0.3, 1.5), (0, 2)], smooth=4),
        shapes.lathe_mesh([(1, 0), (1.2, 0.5), (0.3, 1.5)]),
        shapes.loft_mesh([[(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0)], [(0, 0, 3)]]),
        shapes.box_mesh((2, 1, 3), 0.15, 3),
        shapes.ball_mesh((1, 2, 0.5)),
        shapes.plate_mesh(STAR, 0.4, 0.05),
        shapes.plate_mesh(STAR[::-1], 0.4),
        shapes.skin_mesh(CREATURE, 0.4, 24),
        shapes.tube_mesh(
            [(0, 0, 0), (0, 2, 0), (1, 3, 0)], [0.4, 0.3, 0.05], ends="point", rings=6
        ),
        shapes.skin_mesh(
            [{"path": [(0, 2, 0), (0.4, 1, 0.3), (0, 0, 0)], "radii": [0.5, 0.3, 0.2]}]
        ),
        shapes.sheet_mesh([[(x, math.sin(x) * z / 9, z) for x in range(6)] for z in range(5)], 0.1),
        shapes.wing_mesh(WING),
        shapes.cap_mesh(1, 70, 0.1),
    ],
    ids=lambda mesh: None,
)
def test_every_shape_is_closed_and_faces_outward(mesh: Any) -> None:
    assert_sound(mesh)


def assert_sound(mesh: Any) -> None:
    said = "\n".join(judged(mesh).problems)
    for fault in ("hole", "shared by", "disagree", "inside out", "more than four", "loose"):
        assert fault not in said, said
    assert "same place" not in said and "without area" not in said


def test_a_skin_follows_its_parts() -> None:
    points, faces = shapes.skin_mesh([{"at": (1, 2, 3), "radius": 2.0}], blend=0, detail=16)
    assert all(abs(math.dist(p, (1, 2, 3)) - 2) < 0.05 for p in points)
    assert all(len(f) == 4 for f in faces)
    points, _ = shapes.skin_mesh(CREATURE, 0.4, 24)
    twins = {(round(-x, 2), round(y, 2), round(z, 2)) for x, y, z in points}
    same = sum((round(x, 2), round(y, 2), round(z, 2)) in twins for x, y, z in points)
    assert same > len(points) * 0.9  # both halves are alike
    with pytest.raises(ValueError, match="at least one part"):
        shapes.skin_mesh([{"at": (0, 0, 0), "radius": 1, "cut": True}])


def test_boxes_and_balls_have_the_size_that_was_asked_for() -> None:
    assert "2 x 1 x 3" in judged(shapes.box_mesh((2, 1, 3), 0.1)).line
    assert "2 x 4 x 1" in judged(shapes.ball_mesh((1, 2, 0.5))).line


def test_clay_is_pushed_only_near_the_finger() -> None:
    points, faces = shapes.ball_mesh(1.0)
    moved = shapes.push_points(points, faces, (0, 1, 0), 0.5, move=(0, 0.3, 0))
    top = max(range(len(points)), key=lambda i: points[i][1])
    assert moved[top][1] == pytest.approx(1.3)
    assert 0 < len(moved) < len(points) / 3
    dent = shapes.push_points(points, faces, (0, 1, 0), 0.5, swell=-0.2)
    assert dent[top][1] == pytest.approx(0.8, abs=0.01)
    both = shapes.push_points(points, faces, (1, 0, 0), 0.5, move=(0.2, 0, 0), mirror=True)
    assert min(p[0] for p in both.values()) == pytest.approx(-1.2)


def test_roughness_is_the_same_every_time_and_stays_small() -> None:
    points, faces = shapes.ball_mesh(1.0)
    rough = shapes.rough_points(points, faces, 0.1, 0.5)
    assert rough == shapes.rough_points(points, faces, 0.1, 0.5)
    sizes = [math.sqrt(sum(c * c for c in p)) for p in rough.values()]
    assert 0.9 <= min(sizes) < 0.99 and 1.01 < max(sizes) <= 1.1


def test_wrong_input_is_explained() -> None:
    with pytest.raises(ValueError, match="one radius for each point"):
        shapes.tube_mesh([(0, 0, 0), (0, 1, 0)], [1])
    with pytest.raises(ValueError, match="same number of points"):
        shapes.loft_mesh([[(0, 0, 0)] * 3, [(0, 0, 0)] * 4])
    with pytest.raises(ValueError, match="crosses itself"):
        shapes.plate_mesh([(0, 0), (4, 0), (0, 3), (4, 3), (2, -2)], 0.1)


def parts_of(mesh: Any) -> str:
    """What is wrong with a mesh of many closed parts that may touch each other."""
    return " ".join(p for p in judged(mesh).problems if "same place" not in p)


def test_an_eye_has_its_parts_and_a_lid_that_closes() -> None:
    eye = shapes.eye_meshes(0.5, look=(0.2, 0, 1), slit=0.5, lid=0.2)
    assert set(eye) == {"white", "iris", "pupil", "shine", "lid"}
    for name, mesh in eye.items():
        for fault in ("hole", "inside out", "disagree", "without area"):
            assert fault not in parts_of(mesh), f"{name}: {parts_of(mesh)}"
    # The iris lies in front of the white and the pupil in front of the iris.
    front = {n: max(p[2] for p in eye[n][0]) for n in ("white", "iris", "pupil")}
    assert front["white"] < front["iris"] < front["pupil"]
    tired = shapes.eye_meshes(0.5, look=(0.2, 0, 1), lid=0.6)["lid"]
    assert min(p[1] for p in tired[0] if p[2] > 0.3) < min(
        p[1] for p in eye["lid"][0] if p[2] > 0.3
    )


@pytest.mark.parametrize("piece", sorted(shapes.PIECES))
def test_pieces_grow_out_of_the_surface(piece: str) -> None:
    path = [(0, 1, -0.7), (0, 1.2, 0), (0, 1, 0.7)]
    row = shapes.row_mesh(BALL, path, piece, count=7, size=0.3)
    cover = shapes.cover_mesh(BALL, (0, 1, 0), 0.8, piece, gap=0.3, size=0.3)
    for mesh, few in ((row, 7), (cover, 8)):
        for fault in ("hole", "inside out", "disagree"):
            assert fault not in parts_of(mesh), parts_of(mesh)
        found = re.search(r"(\d+) parts", judged(mesh).line)
        assert found and int(found[1]) >= few
        far = [math.dist(p, (0, 0, 0)) for p in mesh[0]]
        assert max(far) > 1.02 and min(far) > 0.5  # out of the ball, and rooted near its skin
    assert cover == shapes.cover_mesh(BALL, (0, 1, 0), 0.8, piece, gap=0.3, size=0.3)


def test_a_stroke_presses_a_line_and_leaves_the_rest() -> None:
    points, faces = shapes.ball_mesh(1, 12)
    moved = shapes.stroke_points(points, faces, [(-0.5, 0, 1), (0.5, 0, 1)], 0.2, -0.1)
    deepest = min(math.dist(p, (0, 0, 0)) for p in moved.values())
    assert 0.85 < deepest < 0.95
    assert all(points[i][2] > 0.6 for i in moved)
    both = shapes.stroke_points(
        points, faces, [(0.5, 0, 0.9), (0.7, 0.3, 0.7)], 0.2, 0.1, mirror=True
    )
    assert {points[i][0] > 0 for i in both} == {True, False}


@pytest.mark.parametrize(
    "mesh",
    [
        shapes.shell_mesh([(1, 0), (0.8, 1), (0.5, 3)], smooth=3, tile=2, twist=30),
        shapes.ring_mesh(1, 2, 0.2, tile=4),
        shapes.slash_mesh(2, 0.8, 200, lift=0.4, bow=0.2),
        shapes.ribbon_mesh(shapes.coil(1, 2, 2, radius_to=0.3), 0.4, tile=3),
        shapes.ribbon_mesh([(0, 0, 0), (0, 2, 0), (0, 4, 0)], [0.1, 0.5, 0.1]),
        shapes.burst_mesh(12, spread=90),
    ],
    ids=["shell", "ring", "slash", "whirl", "straight up", "burst"],
)
def test_effect_meshes_carry_coordinates_that_run_with_the_movement(mesh: Any) -> None:
    points, faces, uvs = mesh
    assert [len(f) for f in faces] == [len(f) for f in uvs]
    assert all(math.isfinite(x) for p in points for x in p)
    across = [v for face in uvs for _, v in face]
    assert min(across) == 0 and max(across) == 1
    long = [u for face in uvs for u, _ in face]
    assert min(long) == 0 and max(long) == round(max(long))  # a whole number: no seam
    # No face is stretched over the seam of a closed ring.
    assert max(max(u for u, _ in f) - min(u for u, _ in f) for f in uvs) <= 1
    assert "without area" not in parts_of(mesh)


def test_a_burst_goes_where_it_is_sent() -> None:
    assert min(p[1] for p in shapes.burst_mesh(20, spread=60, width=0.05)[0]) > 0
    assert min(p[1] for p in shapes.burst_mesh(20, spread=180)[0]) < -1


def test_texture_coordinates_of_a_creature_share_one_square_without_overlap() -> None:
    meshes = [
        shapes.skin_mesh(CREATURE, 0.4, 20),
        shapes.ball_mesh(1),
        shapes.plate_mesh(STAR, 0.4),
    ]
    side, taken = 300, {}
    for number, corners in enumerate(shapes.unwrap(meshes)):
        assert len(corners) == len(meshes[number][1])
        for f, face in enumerate(corners):
            assert all(0 <= x <= 1 for uv in face for x in uv)
            u, v = (sum(uv[i] for uv in face) / len(face) for i in (0, 1))
            taken.setdefault((int(u * side), int(v * side)), []).append((u, v, number, f))
    # The middle of a face lies in no other face.
    near = 0
    for spot in taken.values():
        for i, (u, v, *_) in enumerate(spot):
            near += sum(math.hypot(u - a, v - b) < 1e-4 for a, b, *_ in spot[i + 1 :])
    assert near == 0


def pixels(rows: Any, uvs: Any, faces: Any, points: Any, wanted: Any) -> list[tuple[int, ...]]:
    """The colours in the middle of the faces whose centre is ``wanted``."""
    size, out = len(rows), []
    for face, corners in zip(faces, uvs, strict=True):
        middle = [sum(points[v][i] for v in face) / len(face) for i in range(3)]
        if wanted(middle):
            u, v = (sum(c[i] for c in corners) / len(corners) for i in (0, 1))
            column, row = int(u * size), int((1 - v) * size)
            out.append(tuple(rows[row][3 * column : 3 * column + 3]))
    return out


def test_paint_puts_colours_where_they_were_asked_for() -> None:
    points, faces = shapes.ball_mesh(1, 8)
    uvs = shapes.unwrap([(points, faces)])
    layers = [
        {"colours": ["#0000ff", "#00ff00"], "along": "y"},
        {"colour": "#ff0000", "at": (0.8, 0, 0.6), "radius": 0.4, "soft": 0.1, "mirror": True},
    ]
    rows = shapes.paint_texture([(points, faces)], uvs, [layers], size=256, shade=0)

    def seen(wanted: Any) -> tuple[int, ...]:
        found = pixels(rows, uvs[0], faces, points, wanted)
        assert found
        return tuple(sum(p[i] for p in found) // len(found) for i in range(3))

    top, bottom = seen(lambda p: p[1] > 0.9), seen(lambda p: p[1] < -0.9)
    assert top[1] > 200 > 80 > top[2] and bottom[2] > 200 > 80 > bottom[1]
    for side in (1, -1):
        spot = seen(lambda p, side=side: math.dist(p, (0.8 * side, 0, 0.6)) < 0.2)
        assert spot[0] > 230 and spot[1] < 40
    assert seen(lambda p: p[2] < -0.9)[0] < 20

    shaded = shapes.paint_texture([(points, faces)], uvs, [{"colour": "#808080"}], size=64)
    assert len({bytes(row) for row in shaded}) > 1
    assert shapes.paint_texture([(points, faces)], uvs, [layers], 64) == shapes.paint_texture(
        [(points, faces)], uvs, [layers], 64
    )


def test_a_painted_texture_is_a_picture_file() -> None:
    rows = [bytearray([1, 2, 3] * 4), bytearray([9, 8, 7] * 4)]
    data = shapes.png(rows)
    assert data.startswith(b"\x89PNG\r\n\x1a\n") and data[16:24] == b"\0\0\0\x04\0\0\0\x02"
    at = data.index(b"IDAT")
    length = int.from_bytes(data[at - 4 : at], "big")
    raw = zlib.decompress(data[at + 4 : at + 4 + length])
    assert raw == b"\0" + bytes(rows[0]) + b"\0" + bytes(rows[1])


def test_wrong_paint_is_explained() -> None:
    with pytest.raises(ValueError, match="unknown in a layer of paint: color"):
        shapes.paint_texture([BALL], shapes.unwrap([BALL]), [[{"color": "#ffffff"}]], size=16)
    with pytest.raises(ValueError, match="#"):
        shapes.paint_texture([BALL], shapes.unwrap([BALL]), [[{"colour": "blue"}]], size=16)


def test_a_traced_line_lies_on_the_surface_and_keeps_its_ends() -> None:
    points, faces = shapes.ball_mesh(1, 10)
    line = shapes.traced(points, shapes._normals(points, faces), [(0, 0, 1.3), (0.9, 0.3, 0.8)])
    assert all(abs(math.dist(p, (0, 0, 0)) - 1) < 0.02 for p in line)
    assert abs(line[0][0]) < 1e-6 and line[-1][0] > 0.6


def test_colours_follow_a_curved_tail() -> None:
    path = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)]  # there and back: no straight way fits
    tail = shapes.tube_mesh(path, 0.2, sides=10, smooth=6)
    uvs = shapes.unwrap([tail])
    layer = {"colours": ["#000000", "#ffffff"], "along": "path", "path": path}
    rows = shapes.paint_texture([tail], uvs, [layer], size=256, shade=0)
    first = pixels(rows, uvs[0], tail[1], tail[0], lambda p: p[0] < 0.3 and p[1] < 0.5)
    last = pixels(rows, uvs[0], tail[1], tail[0], lambda p: p[0] < 0.3 and p[1] > 1.5)
    assert first and last and max(p[0] for p in first) < 60 and min(p[0] for p in last) > 195
    with pytest.raises(ValueError, match="path"):
        shapes.paint_texture([tail], uvs, [{"colour": "#ffffff", "along": "path"}], size=16)


@pytest.mark.parametrize("way", [(0, 1, 0), (0.4, 1, 0), (-0.4, 1, 0.2)])
def test_the_width_of_an_ear_lies_sideways(way: Any) -> None:
    ear = shapes.tube_mesh([(0, 0, 0), way], [(0.5, 0.1), (0.5, 0.1)], ends="flat")
    low = [p for p in ear[0] if p[1] < 0.3]
    assert max(p[0] for p in low) - min(p[0] for p in low) > 0.8
    assert max(p[2] for p in low) - min(p[2] for p in low) < 0.4


CUT = [(0, 1), (0.8, 0.7), (1, -0.1), (0, -1)]


def test_a_crease_keeps_its_edge_and_the_rest_gets_round() -> None:
    corners = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    ring = [(2, 3), (3, 7), (7, 6), (6, 2)]
    soft, _ = shapes.cage_mesh(corners, sides, smooth=3)
    hard, faces = shapes.cage_mesh(corners, sides, ring, smooth=3, crisp=3)
    assert max(y for _, y, _ in soft) < 0.9  # subdividing pulls a cube towards a ball
    assert max(y for _, y, _ in hard) == pytest.approx(1)
    assert len(faces) == 6 * 4**3 and all(len(f) == 4 for f in faces)
    assert_sound((hard, faces))


def test_a_form_has_the_width_of_its_sections_and_mirrors_its_outline() -> None:
    steps = [((0, 0, -2), 0), ((0, 0, -1), 0.6, 0.8), ((0, 0, 1), 1.2, 0.9), ((0, 0, 2), 0)]
    points, faces = shapes.form_mesh(CUT, steps, sharp=(1, 2))
    assert_sound((points, faces))
    wide = max(x for x, _, _ in points)
    assert 0.8 < wide <= 1.2 and min(x for x, _, _ in points) == pytest.approx(-wide)
    chest = max(x for x, _, z in points if z > 0.5)
    assert chest > 1.5 * max(x for x, _, z in points if z < -0.8)
    with pytest.raises(ValueError, match="two sections"):
        shapes.form_mesh(CUT, steps[:1])


@pytest.mark.parametrize("edge", [0, 0.5])
def test_a_blade_ends_in_a_point_and_looks_where_it_should(edge: float) -> None:
    path = [(0, 0, 0), (0, 1, 0.2), (0, 2, 0.8), (0, 2.6, 1.8)]
    mesh = shapes.blade_mesh(path, [0.3, 0.4, 0.25, 0], 0.3, edge=edge, facets=bool(edge))
    assert_sound(mesh)
    assert min(math.dist(p, path[-1]) for p in mesh[0]) < 0.05
    with pytest.raises(ValueError, match="one width"):
        shapes.blade_mesh(path, [1, 0])


def test_a_ring_of_locks_falls_one_way_and_no_two_are_equal() -> None:
    ring = [(math.sin(a / 2), 0.0, math.cos(a / 2)) for a in range(-4, 5)]
    points, faces = shapes.row_mesh(
        BALL, ring, "lock", count=7, size=(0.3, 0.2, 1), lean=70, flow=(0, -1, 0), vary=0.5
    )
    pieces = shapes._pieces_of(points, faces)
    low: dict[int, float] = {}
    for piece, face in zip(pieces, faces, strict=True):
        low[piece] = min(low.get(piece, 9.0), *(points[v][1] for v in face))
    assert len(low) == 7 and all(y < -0.15 for y in low.values())
    assert len({round(y, 3) for y in low.values()}) == 7


def _painted(layers: Any, mesh: Any = BALL, size: int = 96, **more: Any) -> Any:
    return shapes.paint_maps([mesh], shapes.unwrap([mesh]), [layers], size=size, shade=0, **more)


def test_every_relief_gives_the_surface_depth() -> None:
    for kind in shapes.RELIEFS:
        maps = _painted([{"colour": "#808080"}, {"relief": kind, "size": 0.4}])
        assert {"colour", "normal", "rough"} <= set(maps), kind
        tilted = sum(abs(row[i] - 128) > 6 for row in maps["normal"] for i in range(0, 288, 3))
        assert tilted > 200, kind
    with pytest.raises(ValueError, match="scales"):
        _painted([{"relief": "fluff"}])


def test_roughness_metal_and_glow_are_pictures_of_their_own() -> None:
    assert set(_painted({"colour": "#ff0000"})) == {"colour"}
    top = {"facing": (0, 1, 0), "soft": 0.05}
    maps = _painted(
        [{"colour": "#404040"}, {**top, "colour": "#ffcc00", "metal": 1, "rough": 0.2, "glow": 1}],
        roughness=0.8,
    )
    assert "normal" not in maps
    for kind, low, high in (("rough", 51, 204), ("metal", 0, 255)):
        values = {v for row in maps[kind] for v in row}
        assert min(values) == low and max(values) == high, kind
    assert max(v for row in maps["glow"] for v in row) > 200


def test_a_light_line_lies_on_sharp_edges_only() -> None:
    line = [{"colour": "#000000"}, {"edge": 1, "colour": "#ffffff"}]

    def lit(mesh: Any) -> float:
        rows = _painted(line, mesh, 128)["colour"]
        values = [v for row in rows for v in row]
        return sum(v > 128 for v in values) / len(values)

    assert lit(shapes.ball_mesh(1, 12)) < 0.002
    assert 0.01 < lit(shapes.box_mesh((2, 2, 2), 0.1, 1)) < 0.4


def test_a_gradient_starts_anew_on_every_piece() -> None:
    first = shapes.box_mesh((1, 1, 1), 0.1)
    points, faces = shapes._join([first, ([(x, y + 5, z) for x, y, z in first[0]], first[1])])
    uvs = shapes.unwrap([(points, faces)])

    def top_of_the_lower(layer: Any) -> int:
        rows = shapes.paint_texture([(points, faces)], uvs, [layer], size=128, shade=0)
        found = pixels(rows, uvs[0], faces, points, lambda p: 0.45 < p[1] < 1)
        return max(c[0] for c in found)

    dark = {"colours": ["#000000", "#ffffff"], "along": "y"}
    assert top_of_the_lower(dark) < 60 < 230 < top_of_the_lower({**dark, "each": True})


SPINE = [((0, 1, 1.5), 0.1, 0.1), ((0, 1, 0.5), 0.5, 0.6), ((0, 1, -1), 0.2, 0.25)]


def test_bricks_fans_fur_and_chains_are_many_sound_blocks() -> None:
    scales = shapes.bricks_mesh(SPINE, brick=(0.25, 0.08, 0.3))
    bars = shapes.fan_mesh((0, 0, 0), (0, 0, -1), (0, 1, 0), 1.0, count=7, split=3)
    links = shapes.chain_mesh([(0, 0, 0), (0, 2, 0)])
    coat = shapes.fur_mesh(SPINE, lock=(0.25, 0.1, 0.4))
    for mesh, least in ((scales, 40), (bars, 21), (links, 5), (coat, 30)):
        report = judged(mesh)
        pieces = re.search(r"(\d+) parts", report.line)
        assert pieces and int(pieces[1]) >= least
        assert not [p for p in report.problems if "hole" in p or "inside out" in p]
    assert scales == shapes.bricks_mesh(SPINE, brick=(0.25, 0.08, 0.3))  # the same every time


def test_an_open_cloak_of_bricks_leaves_its_front_free() -> None:
    whole, cloak = (shapes.bricks_mesh(SPINE, part=part) for part in ((0, 360), (90, 270)))
    assert len(cloak[1]) < 0.7 * len(whole[1])
    assert max(p[1] for p in cloak[0]) < max(p[1] for p in whole[0])  # 0 degrees is the top


def test_an_outline_is_a_larger_copy_turned_inside_out() -> None:
    ball = shapes.ball_mesh(1.0)
    line = shapes.outline_mesh([ball], 0.05)
    assert len(line[1]) == len(ball[1])
    assert max(p[1] for p in line[0]) == pytest.approx(1.05, abs=0.01)
    assert any("inside out" in p for p in judged(line).problems)


def test_a_ramp_gives_every_piece_one_colour_with_its_shadow_painted_in() -> None:
    fan = shapes.fan_mesh((0, 0, 0), (0, 0, -1), (0, 1, 0), 1.0, count=6)
    layers = [{"tints": ["#d8402f", "#ffffff", "#2b1d2c"]}]
    (corners,), rows = shapes.ramp_maps([fan], [layers])
    assert len(rows) <= 512  # thousands of pieces share one small picture
    assert len(corners[0]) and all(-1e-6 <= v <= 1 + 1e-6 for uv in corners[0] for v in uv)
    hard = shapes.ramp_maps([fan], [layers], steps=3)[1]
    assert len({bytes(r) for r in hard}) <= len({bytes(r) for r in rows})
    with pytest.raises(ValueError):
        shapes.ramp_maps([fan], [[{"colour": "no colour"}]])


def painted(layers: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
    mesh = shapes.ball_mesh(1.0)
    maps: dict[str, Any] = shapes.paint_maps(
        [mesh], shapes.unwrap([mesh]), [layers], size=128, **more
    )
    return maps


def colours(maps: dict[str, Any]) -> dict[tuple[int, ...], int]:
    count: dict[tuple[int, ...], int] = {}
    for row in maps["colour"]:
        for i in range(0, len(row) - 2, 3):
            key = tuple(row[i : i + 3])
            count[key] = count.get(key, 0) + 1
    return count


def test_drawn_styles_have_hard_shadows_and_lines() -> None:
    base = {"colour": "#e08040"}
    plain = colours(painted([base], shade=0))
    shadow = {"dark": (0, 1, 0), "bias": 0.0, "soft": 0.01, "colour": "#603020"}
    toned = colours(painted([base, shadow], shade=0))
    two = sorted(toned.values(), reverse=True)[:2]  # the rest is their border
    assert len(plain) <= 2 and sum(two) > 0.6 * sum(toned.values())  # two flat tones
    path = [(-0.7, 0.2, 0.7), (0, 0.4, 0.95), (0.7, 0.2, 0.7)]
    line = {"strokes": [path], "radius": 0.08, "colour": "#000000"}
    inked = colours(painted([base, line], shade=0))
    dark = sum(n for c, n in inked.items() if sum(c) < 60)
    assert 0 < dark < 0.1 * sum(inked.values())


def test_studs_stand_out_of_the_surface() -> None:
    maps = painted([{"colour": "#4060a0"}, {"relief": "studs", "size": 0.6, "depth": 0.08}])
    assert "normal" in maps
    leaning = sum(
        abs(row[i] - 128) > 20 for row in maps["normal"] for i in range(0, len(row) - 2, 3)
    )
    assert leaning > 200


def test_a_lighter_mesh_stays_closed_and_near_the_old_one() -> None:
    knot = shapes.tube_mesh([(0, 0, 0), (0, 2, 0), (1, 4, 0), (3, 5, 1)], [0.8, 0.6, 0.4, 0], 12)
    for mesh in (shapes.ball_mesh(1.0, 8), knot, shapes.box_mesh((2, 1, 3), 0.2, 4)):
        size = max(max(c) - min(c) for c in zip(*mesh[0], strict=True))
        counts = []
        for within in (size / 1000, size / 250, size / 60):
            ((points, faces),) = shapes.lighten_meshes([mesh], within)
            assert_sound((points, faces))
            low = [min(c) for c in zip(*points, strict=True)]
            full = [min(c) for c in zip(*mesh[0], strict=True)]
            assert low == pytest.approx(full, abs=1.5 * within)
            counts.append(sum(len(f) - 2 for f in faces))
        assert counts == sorted(counts, reverse=True)
        assert counts[1] < 0.6 * sum(len(f) - 2 for f in mesh[1])


def test_a_lighter_ball_keeps_the_distance_that_was_allowed() -> None:
    ball = shapes.ball_mesh(1.0, 20)
    for within in (0.004, 0.02):
        ((points, faces),) = shapes.lighten_meshes([ball], within)
        for face in faces:  # the middle of a flat face lies deepest under the round skin
            middle = [sum(points[v][i] for v in face) / len(face) for i in range(3)]
            assert 1 - 3 * within < math.hypot(*middle) < 1 + within


def test_hard_edges_and_flat_sides_survive_with_the_fewest_triangles() -> None:
    assert len(shapes.box_mesh((2, 1, 3), 0)[1]) == 6
    lines = [[at + h * k / 4 for k in range(-4, 5)] for at, h in ((3, 1), (0, 0.5), (0, 1.5))]
    block = shapes._cube_grid(lines, lambda *p: p)  # a plain block of far too many faces
    ((points, faces),) = shapes.lighten_meshes([block], 0.01)
    corners = {tuple(round(abs(c), 2) for c in p) for p in points}
    assert corners == {(x, 0.5, 1.5) for x in (2.0, 4.0)}
    assert sum(len(f) - 2 for f in faces) == 12
    star = shapes.plate_mesh(STAR, 0.4, 0.05)
    ((points, faces),) = shapes.lighten_meshes([star], 0.01)
    tips = [p for p in star[0] if math.hypot(p[0], p[1]) > 1.9]
    assert all(min(math.dist(p, q) for q in points) < 0.02 for p in tips)


def test_a_symmetric_mesh_stays_symmetric() -> None:
    steps = [((0, 0, z / 4), 1.2 - abs(z) / 8, 1.0) for z in range(-8, 9)]
    mesh = shapes.form_mesh(CUT, steps, smooth=2)
    ((points, faces),) = shapes.lighten_meshes([mesh], 0.02)
    assert len(faces) < 0.5 * len(mesh[1])
    spots = {tuple(round(c, 5) + 0.0 for c in p) for p in points}
    assert spots == {(-x + 0.0, y, z) for x, y, z in spots}


def row_of_balls(count: int, detail: int, start: float = 0) -> Any:
    points, faces = shapes.ball_mesh(1.0, detail)
    each = [([(x + start + 3 * i, y, z) for x, y, z in points], faces) for i in range(count)]
    return shapes.merged(each)


def test_a_budget_is_filled_and_shared_out() -> None:
    balls = [row_of_balls(1, 12), row_of_balls(1, 12, 4)]
    even = shapes.lighten_meshes(balls, triangles=400)
    count = [sum(len(f) - 2 for f in m[1]) for m in even]
    assert 280 < sum(count) <= 400 and abs(count[0] - count[1]) < 60
    finer = shapes.lighten_meshes(balls, triangles=400, fine=[3, 1])
    first, second = (len(m[1]) for m in finer)
    assert first > 1.7 * second


def test_what_lies_inside_goes_and_nothing_opens() -> None:
    body, core = shapes.ball_mesh(2.0, 10), shapes.ball_mesh(0.5, 6)
    both = shapes.merged([body, core])
    ((points, faces),) = shapes.lighten_meshes([both], 1e-4)
    assert min(math.hypot(*p) for p in points) > 1.9  # the core is gone
    assert_sound((points, faces))
    alone = shapes.lighten_meshes([body, core], 0.01)
    assert alone[1][1]  # an object of its own never vanishes: a script may move it
    horn = shapes.tube_mesh([(0, 1, 0), (0, 4, 0)], [0.4, 0.1], 12, smooth=8)
    of_body, of_horn = shapes.buried([body, horn])
    for p, deep in zip(horn[0], of_horn, strict=True):  # only its root is out of sight
        if abs(math.hypot(*p) - 2) > 0.1:
            assert (deep > 0) == (math.hypot(*p) < 2)
    assert all(math.hypot(p[0], p[2]) < 0.4 for p, d in zip(body[0], of_body, strict=True) if d)


def test_the_loops_of_a_joint_stay() -> None:
    arm = shapes.tube_mesh([(0, i / 4, 0) for i in range(17)], 0.4, 12, ends="flat")

    def near(mesh: Any) -> int:
        return sum(abs(p[1] - 2) < 0.5 for p in mesh[0])

    (plain,) = shapes.lighten_meshes([arm], 0.02)
    (bent,) = shapes.lighten_meshes([arm], 0.02, joints=[((0, 2, 0), 0.8)])
    assert near(plain) < 12 and near(bent) > 2 * near(plain)


def test_texture_coordinates_travel_with_the_mesh() -> None:
    mesh = shapes.ball_mesh(1.0, 14)
    (corners,) = shapes.unwrap([mesh])
    ((points, faces, now),) = shapes.lighten_meshes([(*mesh, corners)], 0.01)
    assert len(faces) < 0.6 * len(mesh[1]) and [len(f) for f in faces] == [len(c) for c in now]
    assert all(-1e-6 <= v <= 1 + 1e-6 for uvs in now for uv in uvs for v in uv)
    old = [
        (p, uv)
        for f, uvs in zip(mesh[1], corners, strict=True)
        for p, uv in zip((mesh[0][v] for v in f), uvs, strict=True)
    ]
    for face, uvs in zip(faces, now, strict=True):  # each corner shows the picture it showed
        for v, uv in zip(face, uvs, strict=True):
            near = [q for p, q in old if math.dist(p, points[v]) < 0.12]
            assert min(math.dist(q, uv) for q in near) < 0.05

    def way(uvs: Any) -> float:
        return sum(a[0] * b[1] - b[0] * a[1] for a, b in pairwise([*uvs, uvs[0]]))

    assert {way(uvs) > 0 for uvs in now} == {way(uvs) > 0 for uvs in corners}  # none turned over


def test_many_triangles_take_seconds() -> None:
    pieces = [row_of_balls(1, 22, 2.5 * i) for i in range(2)]
    assert sum(len(f) - 2 for m in pieces for f in m[1]) > 11_000
    start = time.perf_counter()
    out = shapes.lighten_meshes(pieces)
    assert time.perf_counter() - start < 30  # one or two on a quiet machine
    assert sum(len(f) - 2 for m in out for f in m[1]) < 4_000


def closed(mesh: Any) -> bool:
    sides: dict[tuple[int, int], int] = {}
    for face in mesh[1]:
        for pair in pairwise([*face, face[0]]):
            sides[pair] = sides.get(pair, 0) + 1
    return all(n == 1 and sides.get((b, a)) == 1 for (a, b), n in sides.items())


@pytest.mark.parametrize("within", [None, 0.01, 0.05])
def test_a_fang_stays_a_closed_round_cone_with_its_tip(within: float | None) -> None:
    """Teeth out of flat blades came out as cut strips; these keep sides, taper and tip."""
    root, tip, width = (0, 0, 0), (0, -1, -0.2), 0.16
    fang = shapes.fang_mesh(root, tip, width)
    assert_sound(fang)
    ball = shapes.ball_mesh(2, 6)
    far = [(x + 9, y, z) for x, y, z in ball[0]]  # a large thing beside it sets the measure
    light = shapes.lighten_meshes([fang, (far, ball[1])], within=within)[0]
    assert closed(light) and len(light[1]) < 90
    points = [p for i, p in enumerate(light[0]) if any(i in f for f in light[1])]
    assert min(math.dist(p, tip) for p in points) < 0.04

    def round_at(low: float, high: float) -> list[tuple[float, ...]]:
        return [p for p in points if low < p[1] < high]

    top, below = round_at(-0.12, 0.3), round_at(-0.85, -0.4)
    assert len(top) >= 5  # five sides at least
    wide = max(abs(p[0]) for p in top)
    assert wide > 0.13 and max((abs(p[0]) for p in below), default=0) < 0.75 * wide


def test_a_row_of_teeth_has_gaps_and_two_long_ones() -> None:
    gum = [(-1, 0, 0), (0, 0, 0.4), (1, 0, 0)]
    teeth = shapes.teeth_mesh(gum, [0.2, 0.6, 0, 0.2, 0.6, 0.2], way=(0, -1, 0))
    assert_sound(teeth)
    pieces = shapes._shells(*teeth)
    assert len(pieces) == 5
    ends = sorted(min(teeth[0][v][1] for f in piece for v in teeth[1][f]) for piece in pieces)
    assert ends[1] < -0.55 and ends[2] > -0.25
    with pytest.raises(ValueError, match="length"):
        shapes.teeth_mesh(gum, [0, 0])


def test_the_tip_of_a_thorn_is_lit_like_its_sides() -> None:
    points, faces = shapes.fang_mesh((0, 0, 0), (0, 1, 0), 0.1, bend=(0, 0, 0))
    tip = max(range(len(points)), key=lambda v: points[v][1])
    assert shapes._tips(points, faces) == [tip]
    ways = shapes._soft_normals(points, faces, 60)
    at_tip = [n[f.index(tip)] for f, n in zip(faces, ways, strict=True) if tip in f]
    assert at_tip and all(n[1] < 0.4 for n in at_tip)
    assert shapes._tips(*shapes.ball_mesh(1, 4)) == []


def test_a_slab_is_a_hard_body_with_cut_edges() -> None:
    cube = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    more = [(0.5, 0.5, 0.5), (0.5, 0.5, 1), (0.5, 0, 1), (0, 0, 0)]  # inside, on a side, twice
    points, faces = shapes.slab_mesh([*cube, *more], bevel=0.1)
    assert_sound((points, faces))
    assert len(points) == 24 and len(faces) == 6 + 12 + 8
    assert len(shapes.slab_mesh(cube, bevel=0)[1]) == 6
    with pytest.raises(ValueError, match="corners"):
        shapes.slab_mesh([(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)])


def test_plates_follow_the_limb_and_run_out_in_a_point() -> None:
    limb = shapes.tube_mesh([(0, 0, 0), (0, 4, 0)], [1, 1], sides=24)
    plates = shapes.bands_mesh(limb, [(0, 3.5, 0), (0, 0.5, 0)], count=4, part=(-80, 80), point=0.5)
    assert_sound(plates)
    assert len(shapes._shells(*plates)) == 4
    assert all(0.8 < math.hypot(x, z) < 1.5 and z > 0 for x, _, z in plates[0])
    lowest = min(plates[0], key=lambda p: p[1])
    assert abs(lowest[0]) < 0.1  # the middle runs ahead
    ring = shapes.band_mesh(limb, (0, 2, 0), (0, 1, 0), broad=0.4, thick=0.1, rim=0.5)
    assert_sound(ring)
    assert max(math.hypot(x, z) for x, _, z in ring[0]) == pytest.approx(1.16, abs=0.05)


def test_a_chiselled_skin_has_flat_sides_and_an_oval_cut() -> None:
    part = {"path": [(0, 0, -2), (0, 0, 2)], "radii": [(0.5, 1), (0.5, 1)], "smooth": 0}
    low, high = [], []
    for planes, out in ((0, low), (1, high)):
        points, faces = shapes.skin_mesh([{**part, "planes": planes}], detail=40)
        assert_sound((points, faces))
        middle = [p for p in points if abs(p[2]) < 0.5]
        out += [max(p[0] for p in middle), max(p[1] for p in middle)]
    assert low == pytest.approx([0.5, 1], abs=0.05) and high[1] > 1.6 * high[0]


def test_a_stud_is_a_square_of_one_size_on_every_side() -> None:
    at = shapes._studs(0.5, 0.56)
    for n in ((0, 0, 1), (1, 0, 0), (0, 1, 0), (0, 0, -1)):
        flat = [i for i in range(3) if not n[i]]
        up, dark, light = [], 0, 0
        for i in range(50):
            for j in range(50):
                p = [0.0, 0.0, 0.0]
                p[flat[0]], p[flat[1]] = i / 100, j / 100
                high, glint, line = at(p, n)
                dark += line > 0.3
                light += glint > 0.3
                if high > 0.5:
                    up.append((i, j))
        wide = [max(c) - min(c) + 1 for c in zip(*up, strict=True)]
        assert wide[0] == wide[1] and 24 <= wide[0] <= 29  # of 50: a bit over half the pitch
        assert len(up) > 0.93 * wide[0] * wide[1]  # a square, never a round button
        assert 0 < light < dark < 0.3 * 2500  # thin lines
    assert at((0.1, 0.1, 0.1), (0.7, 0.7, 0)) == (0, 0, 0)  # where two sides of the box meet


def test_a_skin_is_parted_at_its_joints() -> None:
    limb = shapes.tube_mesh([(0, 0, 0), (0, 4, 0)], [1, 0.8], sides=12, rings=0)
    cut = {"Hand": ((0, 2, 0), (0, 1, 0))}
    (points, faces), names, holds = shapes.split_mesh(*limb, cut)
    assert set(names) == {None, "Hand"} and holds == {"Hand": None}
    for name in (None, "Hand"):
        some = [f for f, own in zip(faces, names, strict=True) if own == name]
        assert closed((points, some))
        heights = [points[v][1] for f in some for v in f]
        assert min(heights) >= 1 if name else max(heights) <= 3
    with pytest.raises(ValueError, match="joint"):
        shapes.split_mesh(*limb, {"Hand": ((0, 9, 0), (0, 1, 0))})
