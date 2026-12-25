"""Faults in a mesh are found from its points and faces alone."""

from __future__ import annotations

import math
from typing import Any

import pytest

from devflow.mcp.mesh_check import check, summary

POINTS = [[x, y, z] for y in (0, 1) for z in (0, 1) for x in (0, 1)]
# Seen from outside, each face runs against the clock.
CUBE = [[0, 1, 3, 2], [4, 6, 7, 5], [2, 3, 7, 6], [1, 0, 4, 5], [0, 2, 6, 4], [3, 1, 5, 7]]


def mesh(faces: list[list[int]] = CUBE, points: Any = POINTS, **given: Any) -> dict[str, Any]:
    corners = [[0, 0], [1, 0], [1, 1], [0, 1]]
    return {
        "name": "|crate",
        "points": points,
        "counts": [len(f) for f in faces],
        "connects": [v for f in faces for v in f],
        "uv_counts": [len(f) for f in faces],
        "uv_ids": [i % 4 for f in faces for i in range(len(f))],
        "uvs": corners,
        "materials": ["crateSG"],
        **given,
    }


def problems(**given: Any) -> str:
    return "\n".join(check(mesh(**given)).problems)


def test_a_clean_closed_mesh_has_nothing_to_fix() -> None:
    report = check(mesh())
    assert report.problems == [] and report.triangles == 12
    assert "12 triangles, 6 faces, 1 part, 1 x 1 x 1" in report.line


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({"faces": CUBE[:-1]}, "1 hole (4 open edges)"),
        ({"faces": [f[::-1] for f in CUBE]}, "1 part inside out"),
        ({"faces": [CUBE[0][::-1], *CUBE[1:]]}, "normals disagree along 4 edges"),
        ({"faces": [*CUBE, [0, 1, 7, 6]]}, "shared by more than two faces"),
        ({"faces": [*CUBE, CUBE[0]]}, "1 face lying on another one"),
        ({"points": [*POINTS, [5, 5, 5]]}, "loose vertices: 1"),
        ({"uvs": []}, "no UVs"),
        ({"uvs": [[0, 0], [3, 0], [3, 1], [0, 1]]}, "outside the 0 to 1 square"),
        ({"rotate": [0, 45, 0]}, "transforms not frozen"),
        ({"scale": [1, 2, 1]}, "transforms not frozen"),
        ({"pivot": [9, 0, 0]}, "pivot lies outside"),
        ({"history": 3}, "construction history left (3 nodes)"),
        ({"smooth_preview": True}, "smooth preview is on"),
        ({"materials": ["initialShadingGroup"]}, "no material of its own"),
        ({"name": "|group1|pCube12"}, "default name"),
    ],
)
def test_each_fault_is_named(given: dict[str, Any], says: str) -> None:
    assert says in problems(**given)


def test_raw_primitives_are_told_from_shaped_parts() -> None:
    points = [[x + 3 * n, y, z] for n in range(4) for x, y, z in POINTS]
    faces = [[v + 8 * n for v in f] for n in range(4) for f in CUBE]
    assert "4 of 4 parts are plain boxes" in problems(points=points, faces=faces)
    # An octagonal column whose upper end is a pyramid: neither a box nor a plain cylinder.
    ring = [[math.cos(a * math.pi / 4), 0.0, math.sin(a * math.pi / 4)] for a in range(8)]
    column = [*ring, *([x, 2.0, z] for x, _, z in ring), [0.0, 3.0, 0.0]]
    sides = [[i, i + 8, (i + 1) % 8 + 8, (i + 1) % 8] for i in range(8)]
    tip = [[i + 8, 16, (i + 1) % 8 + 8] for i in range(8)]
    report = check(mesh(points=column, faces=[*sides, *tip, list(range(8))]))
    assert "1 face with more than four sides" in report.problems
    assert not any("plain" in p or "inside out" in p for p in report.problems)


def test_an_uneven_texture_and_too_many_triangles_are_reported() -> None:
    stretched = [[0, 0], [1, 0], [1, 1], [0, 1], [0.5, 0.5], [0.52, 0.5], [0.52, 0.52], [0.5, 0.52]]
    ids = [0, 1, 2, 3] * 3 + [4, 5, 6, 7] * 3
    assert "50 times larger on some faces" in problems(uvs=stretched, uv_ids=ids)
    many = [[v + 8 * n for v in f] for n in range(1700) for f in CUBE]
    far = [[x + 3 * n, y, z] for n in range(1700) for x, y, z in POINTS]
    assert "Roblox takes at most 20000" in problems(points=far, faces=many)


def test_the_answer_starts_with_the_faulty_meshes() -> None:
    data = {"meshes": [mesh(), mesh(name="|pCube1")], "unit": "cm", "up_axis": "y"}
    said = summary(data)
    assert said.startswith("meshes: 2, 24 triangles, units cm, y up. 1 with something to fix.")
    assert said.index("pCube1") < said.index("|crate")
    assert summary({"meshes": []}) == "no polygon meshes found"


def strip(name: str, cubes: int) -> dict[str, Any]:
    points = [[x + 3 * i, y, z] for i in range(cubes) for x, y, z in POINTS]
    return mesh([[v + 8 * i for v in f] for i in range(cubes) for f in CUBE], points, name=name)


def test_too_many_triangles_are_named_with_the_parts_that_cost_most() -> None:
    said = summary({"meshes": [strip("|Mane", 500), strip("|Tail", 100)]})
    assert "7,200 triangles are enough for a mount" in said
    assert "Most are in Mane 6,000, Tail 1,200." in said and "shapes.lighten" in said
    assert "are enough" not in summary({"meshes": [strip("|Sword", 100)]})
    said = summary({"meshes": [strip("|Body", 300), strip("|Body_outline", 300)]})
    assert "3,600 triangles without the outline" in said and "more than 40% of what" in said
    assert "more than one mesh needs" in "".join(check(strip("|Body", 700)).problems)
    assert "Roblox takes at most 20000" in "".join(check(strip("|Body", 1700)).problems)
