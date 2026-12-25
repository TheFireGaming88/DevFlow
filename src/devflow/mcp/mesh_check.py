"""What is wrong with a mesh, worked out from its points and faces.

Maya only hands over the numbers; everything is judged here, so it can be tested without
Maya. Roblox's limits: https://create.roblox.com/docs/art/modeling/specifications.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

ROBLOX_TRIANGLES = 20_000
# What a whole model needs when the texture carries the detail; an outline comes on top.
ROOM = {"weapon": 1_500, "pet": 4_000, "character": 7_000, "mount": 9_000, "boss": 15_000}
ONE_MESH = 7_000  # a whole character; no single part needs more
OUTLINE = 0.4  # of what it wraps
SHOWN = 40  # meshes described one by one
_DEFAULT = re.compile(
    r"(p(Cube|Sphere|Cylinder|Cone|Plane|Torus|Pyramid|Pipe|Prism|Helix|Disc)|polySurface|"
    r"revolvedSurface|extrudedSurface|group|pasted__\w*)\d*"
)
Vector = tuple[float, float, float]


@dataclass
class Report:
    name: str
    line: str
    problems: list[str] = field(default_factory=list)
    triangles: int = 0


def _minus(a: Sequence[float], b: Sequence[float]) -> Vector:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _cross(a: Vector, b: Vector) -> Vector:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _normal(face: Sequence[int], points: Sequence[Sequence[float]]) -> Vector:
    """Newell's method; its length is twice the area."""
    first, total = points[face[0]], (0.0, 0.0, 0.0)
    for a, b in pairwise(face[1:]):
        part = _cross(_minus(points[a], first), _minus(points[b], first))
        total = total[0] + part[0], total[1] + part[1], total[2] + part[2]
    return total


class _Groups:
    """Which vertices hang together."""

    def __init__(self, count: int) -> None:
        self.parent = list(range(count))

    def root(self, item: int) -> int:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, a: int, b: int) -> None:
        self.parent[self.root(a)] = self.root(b)


def _plural(count: int, what: str) -> str:
    return f"{count} {what}{'' if count == 1 else 's'}"


def check(mesh: dict[str, Any]) -> Report:
    points: list[list[float]] = mesh["points"]
    faces: list[list[int]] = []
    at = 0
    for count in mesh["counts"]:
        faces.append(mesh["connects"][at : at + count])
        at += count
    triangles = sum(len(f) - 2 for f in faces)
    used = {v for f in faces for v in f}
    low = [min((points[v][k] for v in used), default=0.0) for k in range(3)]
    high = [max((points[v][k] for v in used), default=0.0) for k in range(3)]
    size = [h - lo for h, lo in zip(high, low, strict=True)]
    longest = max(size) or 1.0
    problems: list[str] = []

    edges: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)  # (face, way)
    groups = _Groups(len(points))
    normals = [_normal(f, points) for f in faces]
    flat = 0
    seen: set[frozenset[int]] = set()
    doubled_faces = 0
    for index, face in enumerate(faces):
        for a, b in zip(face, [*face[1:], face[0]], strict=True):
            edges[(min(a, b), max(a, b))].append((index, 1 if a < b else -1))
            groups.join(a, b)
        length = math.sqrt(_dot(normals[index], normals[index]))
        flat += length < 1e-10 * longest * longest or len(set(face)) < len(face)
        corners = frozenset(face)
        doubled_faces += corners in seen
        seen.add(corners)

    shells: dict[int, list[int]] = defaultdict(list)
    for index, face in enumerate(faces):
        shells[groups.root(face[0])].append(index)
    border = [e for e, sides in edges.items() if len(sides) == 1]
    many = sum(len(sides) > 2 for sides in edges.values())
    against = sum(len(s) == 2 and s[0][1] == s[1][1] for s in edges.values())
    open_shells = {groups.root(a) for a, _ in border}
    inside_out = boxes = tubes = 0
    for root, members in shells.items():
        corners_of = [len(faces[i]) for i in members]
        vertices = {v for i in members for v in faces[i]}
        boxes += len(members) == 6 and len(vertices) == 8
        tubes += (
            sum(c > 4 for c in corners_of) == 2
            and sum(c == 4 for c in corners_of) == len(members) - 2
            and len(vertices) == 2 * (len(members) - 2)
        )
        if root not in open_shells:
            volume = sum(_dot(points[faces[i][0]], normals[i]) for i in members)
            inside_out += volume < 0
    ngons = sum(len(f) > 4 for f in faces)

    if border:
        loops = _Groups(len(points))
        for a, b in border:
            loops.join(a, b)
        holes = len({loops.root(a) for a, _ in border})
        problems.append(
            f"{_plural(holes, 'hole')} ({_plural(len(border), 'open edge')}): close them, or "
            "give the surface a thickness"
        )
    if many:
        problems.append(f"{_plural(many, 'edge')} shared by more than two faces")
    if against:
        problems.append(f"normals disagree along {_plural(against, 'edge')}: conform them")
    if inside_out:
        problems.append(f"{_plural(inside_out, 'part')} inside out: reverse the normals")
    if ngons:
        problems.append(f"{_plural(ngons, 'face')} with more than four sides")
    if flat:
        problems.append(f"{_plural(flat, 'face')} without area")
    if doubled_faces:
        problems.append(f"{_plural(doubled_faces, 'face')} lying on another one")
    loose = len(points) - len(used)
    if loose:
        problems.append(f"loose vertices: {loose}")
    places = {tuple(round(c / (longest * 1e-5)) for c in points[v]) for v in used}
    if len(places) < len(used):
        problems.append(
            f"{len(used) - len(places)} vertices at the same place as another: merge them, "
            "unless they are parts that only touch"
        )
    problems += _uv_problems(mesh, faces, normals)
    problems += _node_problems(mesh, low, high, longest)
    if triangles > ROBLOX_TRIANGLES:
        problems.append(f"{triangles} triangles; Roblox takes at most {ROBLOX_TRIANGLES} per mesh")
    elif triangles > ONE_MESH:
        problems.append(f"{triangles} triangles are more than one mesh needs: shapes.lighten it")
    if boxes + tubes >= 3 and boxes + tubes >= len(shells) / 2:
        problems.append(
            f"{boxes + tubes} of {len(shells)} parts are plain boxes or cylinders with raw "
            "edges: bevel and shape the ones people see"
        )
    elif not (boxes or tubes) and triangles > max(60, 14 * len(shells)):  # not thorns or bricks
        sharp = _raw_edges(edges, normals)
        if sharp > 0.5:
            problems.append(f"{sharp:.0%} of the corners are razor sharp: bevel the visible ones")
    dims = " x ".join(f"{s:.4g}" for s in size)
    line = (
        f"{triangles} triangles, {_plural(len(faces), 'face')}, "
        f"{_plural(len(shells), 'part')}, {dims} (x, y, z)"
    )
    return Report(mesh["name"], line, problems, triangles)


def _raw_edges(edges: dict[tuple[int, int], list[tuple[int, int]]], normals: list[Vector]) -> float:
    """Of the edges where the surface turns, how many turn by 75 degrees or more at once."""
    turning = raw = 0
    for sides in edges.values():
        if len(sides) != 2:
            continue
        a, b = normals[sides[0][0]], normals[sides[1][0]]
        length = math.sqrt(_dot(a, a) * _dot(b, b))
        if not length:
            continue
        angle = math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b) / length))))
        turning += angle > 5
        raw += angle >= 75
    return raw / turning if turning else 0.0


def _uv_problems(mesh: dict[str, Any], faces: list[list[int]], normals: list[Vector]) -> list[str]:
    counts, ids, uvs = mesh.get("uv_counts") or [], mesh.get("uv_ids") or [], mesh.get("uvs") or []
    if not uvs or not any(counts):
        return ["no UVs: a texture cannot be placed on it"]
    out: list[str] = []
    without = sum(1 for c in counts if not c)
    if without:
        out.append(f"{_plural(without, 'face')} without UVs")
    scales: list[float] = []
    at = 0
    for index, count in enumerate(counts):
        corners = [uvs[i] for i in ids[at : at + count]]
        at += count
        if count < 3 or index >= len(faces):
            continue
        shifted = [*corners[1:], corners[0]]
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(corners, shifted, strict=True)))
        real = math.sqrt(_dot(normals[index], normals[index]))
        if real > 0:
            scales.append(math.sqrt(area / real))
    scales.sort()
    if scales:
        low, high = scales[len(scales) // 20], scales[-1 - len(scales) // 20]
        if low <= high * 1e-4:
            out.append("some faces have no room in the UV map: their texture would smear")
        elif high / low > 4:
            out.append(f"the texture is {high / low:.0f} times larger on some faces than on others")
    if any(not (-0.001 <= c <= 1.001) for uv in uvs for c in uv):
        out.append("UVs outside the 0 to 1 square: fine for a tiling texture only")
    return out


def _node_problems(
    mesh: dict[str, Any], low: list[float], high: list[float], longest: float
) -> list[str]:
    out: list[str] = []
    turned = any(abs(r) > 1e-3 for r in mesh.get("rotate") or [])
    scaled = any(abs(s - 1) > 1e-4 for s in mesh.get("scale") or [])
    if turned or scaled:
        out.append("transforms not frozen")
    pivot = mesh.get("pivot")
    if pivot and any(
        p < lo - longest * 0.05 or p > h + longest * 0.05
        for p, lo, h in zip(pivot, low, high, strict=True)
    ):
        out.append("the pivot lies outside the object")
    if mesh.get("history"):
        out.append(f"construction history left ({_plural(mesh['history'], 'node')})")
    if mesh.get("smooth_preview"):
        out.append("smooth preview is on: the export has only the coarse mesh. Smooth it for real")
    materials = [m for m in mesh.get("materials") or [] if m != "initialShadingGroup"]
    if not materials:
        out.append("no material of its own")
    if _DEFAULT.fullmatch(mesh["name"].rpartition("|")[2]):
        out.append("still has its default name")
    return out


def _spent(reports: list[Report]) -> str:
    """Whether the triangles suit the kind of model, and where most of them are."""
    hull = sum(r.triangles for r in reports if "outline" in r.name.lower())
    body = [r for r in reports if "outline" not in r.name.lower()]
    total = sum(r.triangles for r in body)
    if total <= ROOM["weapon"]:
        return ""
    kind = next((name for name, most in ROOM.items() if total <= most), None)
    rooms = ", ".join(f"{name} {most:,}" for name, most in ROOM.items())
    out = f"\n{total:,} triangles" + (" without the outline" if hull else "")
    out += f" are enough for a {kind}" if kind else " are more than any one model needs"
    out += f" (at most: {rooms}). Most are in "
    costly = sorted(body, key=lambda r: -r.triangles)[:5]
    out += ", ".join(f"{r.name.rpartition('|')[2]} {r.triangles:,}" for r in costly) + "."
    advice = "`shapes.lighten(names, triangles=...)`, or `triangles=` in `shapes.paint`"
    if kind:
        out += f" If yours is a smaller kind: {advice}."
    else:
        out += f" Unless this is a place with many models: {advice}."
    if hull > 1.05 * OUTLINE * total:
        out += (
            f" The outline has {hull:,}, more than {OUTLINE:.0%} of what it wraps: make it last, "
            "with `shapes.outline`."
        )
    return out


def summary(data: dict[str, Any]) -> str:
    """The whole answer for the model: totals, then each mesh with something to say."""
    up = str(data.get("up_axis") or "y")
    reports = [check(m) for m in data.get("meshes") or []]
    if not reports:
        return "no polygon meshes found"
    total = sum(r.triangles for r in reports)
    faulty = [r for r in reports if r.problems]
    lines = [
        f"meshes: {len(reports)}, {total} triangles, units {data.get('unit', '?')}, {up} up. "
        + (f"{len(faulty)} with something to fix." if faulty else "Nothing to fix.")
    ]
    if spent := _spent(reports):
        lines.append(spent)
    for report in [*faulty, *(r for r in reports if not r.problems)][:SHOWN]:
        lines.append(f"\n{report.name}: {report.line}")
        lines += [f"- {p}" for p in report.problems]
    if len(reports) > SHOWN:
        lines.append(f"\n({len(reports) - SHOWN} more; name them in `objects` to see them)")
    lines += [f"\n{note}" for note in data.get("notes") or []]
    lines.append("\nThis finds faults in the mesh. Whether it looks right only maya_views shows.")
    return "\n".join(lines)
