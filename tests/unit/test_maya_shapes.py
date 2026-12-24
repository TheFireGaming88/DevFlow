"""The shapes for Maya scripts are closed, face outward and keep their proportions."""

from __future__ import annotations

import math
import re
import zlib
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
