"""The shapes for Maya scripts are closed, face outward and keep their proportions."""

from __future__ import annotations

import math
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


def judged(mesh: Any) -> Report:
    points, faces = mesh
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
    ],
    ids=["tube", "tip", "flat", "lathe", "jar", "loft", "box", "ball", "star", "raw", "skin"],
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
