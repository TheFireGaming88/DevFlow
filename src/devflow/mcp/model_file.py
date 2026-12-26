"""Read a model that ``shapes.save`` wrote (OBJ, MTL and pictures) and pack it for Studio.

Besides plain OBJ it knows two comments after an object's ``o`` line: ``# pivot x y z``, where
the part turns, and ``# parent Name``, the part it hangs on.
"""

from __future__ import annotations

import json
import math
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.errors import DevFlowError

Vec = tuple[float, float, float]
Triangle = tuple[tuple[int, int, int], ...]
MAX_TRIANGLES = 20_000  # of one mesh, in Roblox
MAX_POINTS = 60_000
MAX_FILE = 60 * 1024 * 1024
SOFT = math.cos(math.radians(45))  # edges sharper than this stay sharp without normals
PICTURES = {
    "map_kd": "colour",
    "norm": "normal",
    "map_bump": "normal",
    "bump": "normal",
    "map_pr": "rough",
    "map_pm": "metal",
    "map_ke": "glow",
}


@dataclass
class Look:
    """What an MTL file says about one material."""

    colour: Vec = (0.64, 0.64, 0.64)
    rough: float = 0.5
    metal: float = 0.0
    glow: float = 0.0
    pictures: dict[str, Path] = field(default_factory=dict)


@dataclass
class Part:
    name: str
    look: Look = field(default_factory=Look)
    points: list[Vec] = field(default_factory=list)
    normals: list[Vec] = field(default_factory=list)
    uvs: list[tuple[float, float]] = field(default_factory=list)
    # Three corners each, a corner being (point, normal, uv).
    triangles: list[Triangle] = field(default_factory=list)
    pivot: Vec | None = None
    parent: str | None = None
    shape: str = ""  # the object in the file, and which of its points these are
    source: list[int] = field(default_factory=list)
    centre: Vec = (0.0, 0.0, 0.0)
    size: Vec = (0.0, 0.0, 0.0)


def read(file: Path) -> list[Part]:
    """The objects of an OBJ file; one with several materials becomes several parts."""
    if file.stat().st_size > MAX_FILE:
        raise DevFlowError(f"{file.name} is larger than {MAX_FILE // 1024 // 1024} MB")
    looks: dict[str, Look] = {}
    points: list[Vec] = []
    normals: list[Vec] = []
    uvs: list[tuple[float, float]] = []
    shape, paint = "", ""
    faces: dict[tuple[str, str], list[list[tuple[int, int | None, int | None]]]] = {}
    pivots: dict[str, Vec] = {}
    parents: dict[str, str] = {}
    starts: dict[str, int] = {}
    with file.open(encoding="utf-8", errors="replace") as lines:
        for number, line in enumerate(lines, 1):
            word, _, rest = line.strip().partition(" ")
            try:
                if word == "v":
                    x, y, z = (float(v) for v in rest.split()[:3])
                    points.append((x, y, z))
                elif word == "vn":
                    x, y, z = (float(v) for v in rest.split()[:3])
                    normals.append((x, y, z))
                elif word == "vt":
                    u, v = (float(t) for t in rest.split()[:2])
                    uvs.append((u, v))
                elif word == "f":
                    corners = [_corner(c, points, uvs, normals) for c in rest.split()]
                    faces.setdefault((shape or file.stem, paint), []).append(corners)
                elif word in ("o", "g") and rest.strip():
                    shape = rest.strip().split()[0]
                    starts.setdefault(shape, len(points))
                elif word == "usemtl":
                    paint = rest.strip()
                elif word == "mtllib":
                    looks |= _looks(file.parent / rest.strip())
                elif line.startswith("# pivot "):
                    x, y, z = (float(v) for v in line.split()[2:5])
                    pivots[shape] = (x, y, z)
                elif line.startswith("# parent "):
                    parents[shape] = line.split()[2]
            except (ValueError, IndexError):
                raise DevFlowError(f"{file.name}, line {number}: cannot read {line!r}") from None
    if not faces:
        raise DevFlowError(f"{file.name} holds no faces")
    several = {s for s, _ in faces if sum(1 for one, _ in faces if one == s) > 1}
    parts: list[Part] = []
    firsts: dict[str, str] = {}
    for (name, material), polygons in faces.items():
        own = f"{name}_{material}" if name in several else name
        part = Part(own, looks.get(material, Look()), pivot=pivots.get(name), shape=name)
        # The other materials of an object hang on its first one.
        part.parent = parents.get(name) if name not in firsts else firsts[name]
        firsts.setdefault(name, own)
        _fill(part, polygons, points, normals, uvs, starts.get(name, 0))
        parts.append(part)
    names = {p.name for p in parts}
    for part in parts:
        if part.parent is not None:
            part.parent = firsts.get(part.parent, part.parent)
            if part.parent not in names or part.parent == part.name:
                part.parent = None
    return parts


def _corner(
    text: str, points: list[Vec], uvs: list[tuple[float, float]], normals: list[Vec]
) -> tuple[int, int | None, int | None]:
    given = [*text.split("/"), "", ""][:3]

    def index(value: str, of: list[Any]) -> int | None:
        if not value:
            return None
        i = int(value)
        i = i - 1 if i > 0 else len(of) + i
        if not 0 <= i < len(of):
            raise ValueError(value)
        return i

    point = index(given[0], points)
    if point is None:
        raise ValueError(text)
    return point, index(given[2], normals), index(given[1], uvs)


def _looks(file: Path) -> dict[str, Look]:
    out: dict[str, Look] = {}
    if not file.is_file():
        return out
    now = Look()
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        word, _, rest = line.strip().partition(" ")
        rest = rest.strip()
        if word == "newmtl":
            now = out[rest] = Look()
        elif word == "Kd":
            r, g, b = (float(v) for v in rest.split()[:3])
            now.colour = (r, g, b)
        elif word == "Ns":
            now.rough = max(0.0, min(1.0, 1 - float(rest) / 250))
        elif word == "Pm":
            now.metal = float(rest)
        elif word == "Ke":
            now.glow = max(float(v) for v in rest.split()[:3])
        elif (kind := PICTURES.get(word.lower())) and rest:
            # Options such as "-bm 0.5" stand before the file.
            name = re.sub(r"^(-\w+(\s+-?[\d.]+)*\s+)+", "", rest)
            now.pictures.setdefault(kind, (file.parent / name).resolve())
    return out


def _fill(
    part: Part,
    polygons: list[list[tuple[int, int | None, int | None]]],
    points: list[Vec],
    normals: list[Vec],
    uvs: list[tuple[float, float]],
    start: int,
) -> None:
    here: dict[int, int] = {}
    kept_n: dict[Vec, int] = {}
    kept_t: dict[tuple[float, float], int] = {}
    bare = any(n is None for face in polygons for _, n, _ in face)
    for face in polygons:
        corners = []
        for p, n, t in face:
            if p not in here:
                here[p] = len(part.points)
                part.points.append(points[p])
                part.source.append(p - start)
            uv = uvs[t] if t is not None else (0.0, 0.0)
            uv = (round(uv[0], 5), round(uv[1], 5))
            corner = (here[p], kept_t.setdefault(uv, len(kept_t)))
            if n is not None and not bare:
                normal = _round(_unit(normals[n]))
                corners.append((*corner, kept_n.setdefault(normal, len(kept_n))))
            else:
                corners.append((*corner, -1))
        for i in range(1, len(corners) - 1):
            three = (corners[0], corners[i], corners[i + 1])
            if len({c[0] for c in three}) == 3:
                part.triangles.append(tuple((p, n, t) for p, t, n in three))
    if bare:
        _own_normals(part, kept_n)
    part.normals, part.uvs = list(kept_n), list(kept_t)
    _box(part)
    if len(part.triangles) > MAX_TRIANGLES or len(part.points) > MAX_POINTS:
        raise DevFlowError(
            f"{part.name} has {len(part.triangles)} triangles and {len(part.points)} points; "
            f"Roblox takes at most {MAX_TRIANGLES} and {MAX_POINTS} in one mesh. Make it lighter "
            "with shapes.lighten or cut it into parts."
        )


def _own_normals(part: Part, kept: dict[Vec, int]) -> None:
    """Smooth over soft edges, sharp over hard ones, for a file without normals."""
    flat: list[Vec] = []
    around: dict[Vec, list[int]] = {}
    for i, triangle in enumerate(part.triangles):
        a, b, c = (part.points[corner[0]] for corner in triangle)
        flat.append(_cross(_minus(b, a), _minus(c, a)))  # as long as the triangle is large
        for point in (a, b, c):
            around.setdefault(_round(point, 5), []).append(i)
    units = [_unit(n) for n in flat]
    for i, triangle in enumerate(part.triangles):
        corners: list[tuple[int, int, int]] = []
        for p, _, t in triangle:
            near = [
                j for j in around[_round(part.points[p], 5)] if _dot(units[i], units[j]) >= SOFT
            ]
            normal = _unit(tuple(sum(flat[j][k] for j in near) for k in range(3)))  # type: ignore[arg-type]
            corners.append((p, kept.setdefault(_round(normal), len(kept)), t))
        part.triangles[i] = tuple(corners)


def united(parts: list[Part]) -> list[Part]:
    """One mesh for each look out of the objects that cannot move by themselves: a creature of
    a hundred pieces is a hundred assets to store and a hundred things to draw otherwise. An
    object with a joint stays: it has a pivot, a parent, or something that hangs on it."""
    of = {p.name: p.shape for p in parts}
    joined = {p.shape for p in parts if p.pivot is not None and any(p.pivot)}
    for part in parts:
        above = of.get(part.parent or "", part.shape)
        if above != part.shape:
            joined |= {part.shape, above}
    out: list[Part] = []
    open_: list[Part] = []  # what can still take more, one for each look
    most: dict[int, int] = {}
    for part in parts:
        if part.shape in joined:
            out.append(part)
            continue
        into = next((p for p in open_ if p.look == part.look), None)
        if into is None or (
            len(into.triangles) + len(part.triangles) > MAX_TRIANGLES
            or len(into.points) + len(part.points) > MAX_POINTS
        ):
            open_ = [p for p in open_ if p is not into]
            into = Part(part.name, part.look, shape=part.shape)
            open_.append(into)
            out.append(into)
        if len(part.triangles) > most.get(id(into), 0):  # it has the name of the largest
            into.name, most[id(into)] = part.name, len(part.triangles)
        p, n, t = len(into.points), len(into.normals), len(into.uvs)
        into.points += part.points
        into.normals += part.normals
        into.uvs += part.uvs
        into.source += part.source
        into.triangles += [
            tuple((a + p, b + n, c + t) for a, b, c in tri) for tri in part.triangles
        ]
        _box(into)
    return out


def place(parts: list[Part], *, scale: float, turn: float) -> None:
    """Scale and turn a whole model about the up axis, in degrees."""
    for part in parts:
        part.points = [_turned(p, scale, turn) for p in part.points]
        part.normals = [_turned(n, 1, turn) for n in part.normals]
        part.pivot = _turned(part.pivot, scale, turn) if part.pivot is not None else None
        _box(part)


def packed(part: Part, skin: list[list[float]] | None = None) -> tuple[dict[str, int], bytes]:
    """The mesh around its own middle, as ``jobs.mesh`` in studio.luau reads it. Pictures
    start at the top in Roblox, at the bottom in OBJ. ``skin``: for each point of the object
    joint, share, joint, share ... as ``shapes.rig`` writes it."""
    counts = {
        "points": len(part.points),
        "normals": len(part.normals),
        "uvs": len(part.uvs),
        "triangles": len(part.triangles),
    }
    cx, cy, cz = part.centre
    out = bytearray()
    for x, y, z in part.points:
        out += struct.pack("<3f", x - cx, y - cy, z - cz)
    for n in part.normals:
        out += struct.pack("<3f", *n)
    for u, v in part.uvs:
        out += struct.pack("<2f", u, 1 - v)
    for triangle in part.triangles:
        for corner in triangle:
            out += struct.pack("<3H", *corner)
    if skin is not None:
        counts["skinned"] = 1
        for i in part.source:
            pulls = [(int(j), w) for j, w in zip(skin[i][::2], skin[i][1::2], strict=True)][:4]
            pulls += [(0, 0.0)] * (4 - len(pulls))
            for joint, weight in pulls:
                out += struct.pack("<Hf", joint, weight)
    return counts, bytes(out)


def rig_of(file: Path) -> dict[str, Any] | None:
    """The joints ``shapes.rig`` wrote beside a model, for a skin that bends."""
    if not file.is_file():
        return None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise DevFlowError(f"{file.name} is not a rig: {exc}") from exc
    return data if isinstance(data, dict) and isinstance(data.get("joints"), dict) else None


def bones(rig: dict[str, Any], *, scale: float, turn: float) -> list[dict[str, Any]]:
    """The joints in the file's order, which the skin counts by: name, parent (from 1) and
    place, scaled and turned like the model."""
    names = list(rig["joints"])
    out = []
    for name in names:
        parent, at = rig["joints"][name][:2]
        if parent is not None and names.index(parent) >= names.index(name):
            raise DevFlowError(f"the rig names {name} before its parent {parent}")
        x, y, z = _turned((at[0], at[1], at[2]), scale, turn)
        out.append(
            {"name": name, "parent": names.index(parent) + 1 if parent else None, "at": (x, y, z)}
        )
    return out


def _turned(v: Vec, scale: float, turn: float) -> Vec:
    c, s = round(math.cos(math.radians(turn)), 12), round(math.sin(math.radians(turn)), 12)
    return ((v[0] * c + v[2] * s) * scale, v[1] * scale, (-v[0] * s + v[2] * c) * scale)


def _box(part: Part) -> None:
    low = [min(p[i] for p in part.points) for i in range(3)]
    high = [max(p[i] for p in part.points) for i in range(3)]
    x, y, z = ((a + b) / 2 for a, b in zip(low, high, strict=True))
    part.centre = (x, y, z)
    x, y, z = (max(b - a, 0.001) for a, b in zip(low, high, strict=True))
    part.size = (x, y, z)


def _minus(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _unit(v: Vec) -> Vec:
    size = math.sqrt(_dot(v, v))
    return (v[0] / size, v[1] / size, v[2] / size) if size > 1e-12 else (0.0, 1.0, 0.0)


def _round(v: Vec, digits: int = 3) -> Vec:
    return (round(v[0], digits), round(v[1], digits), round(v[2], digits))
