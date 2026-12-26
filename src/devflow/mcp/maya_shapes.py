"""``shapes``: well-built geometry for the scripts DevFlow runs in Maya.

Maya's primitives give raw boxes and cylinders; a good model needs blended skins, tapering
limbs, soft edges. These functions make such parts in one call, always closed, with normals
outward and quads wherever the form allows, so that a script can spend its lines on the
design. The geometry is plain mathematics on lists; only what is below "In Maya" needs Maya.

DevFlow sends this file to Maya with the scripts that use it, so it imports nothing of DevFlow.
"""

from __future__ import annotations

import array
import bisect
import contextlib
import fnmatch
import heapq
import itertools
import json
import math
import os
import random
import struct
import zlib
from collections import defaultdict

# --- vectors ------------------------------------------------------------------------


def _add(a, b, s=1.0):
    return (a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    length = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / length, a[1] / length, a[2] / length)


def _turn(p, angles, back=False):
    """Rotate by degrees about x, then y, then z, as Maya does; ``back`` undoes it."""
    order = ((0, 1, 2), (1, 2, 0), (2, 0, 1))
    for axis, i, j in reversed(order) if back else order:
        angle = math.radians(angles[axis]) * (-1 if back else 1)
        c, s = math.cos(angle), math.sin(angle)
        q = list(p)
        q[i], q[j] = p[i] * c - p[j] * s, p[i] * s + p[j] * c
        p = q
    return (p[0], p[1], p[2])


def _turner(angles, back=False):
    """``_turn`` by the same angles for many points: worked out once."""
    a, b, c = (_turn(axis, angles, back) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = a, b, c

    def turned(p):
        x, y, z = p
        return ax * x + bx * y + cx * z, ay * x + by * y + cy * z, az * x + bz * y + cz * z

    return turned


# --- lofted forms -------------------------------------------------------------------


def _curve(points, steps):
    """Points on a smooth curve through the given ones (centripetal Catmull-Rom)."""
    if steps < 2 or len(points) < 3:
        return [tuple(p) for p in points]
    size = len(points[0])
    out = []
    for k in range(len(points) - 1):
        p1, p2 = points[k], points[k + 1]
        p0 = points[k - 1] if k else [2 * a - b for a, b in zip(p1, p2)]
        p3 = points[k + 2] if k + 2 < len(points) else [2 * b - a for a, b in zip(p1, p2)]
        for step in range(steps):
            t = step / steps
            out.append(
                tuple(
                    0.5
                    * (
                        2 * p1[i]
                        + (p2[i] - p0[i]) * t
                        + (2 * p0[i] - 5 * p1[i] + 4 * p2[i] - p3[i]) * t * t
                        + (3 * p1[i] - p0[i] - 3 * p2[i] + p3[i]) * t * t * t
                    )
                    for i in range(size)
                )
            )
    return [*out, tuple(points[-1])]


def _cap(ring, start):
    """Close a ring of vertex numbers: quads across it, without a vertex of its own."""
    count = len(ring)
    faces = []
    low, high = 0, count - 1
    while high - low >= 2:
        if high - low == 2:
            faces.append([ring[low], ring[low + 1], ring[high]])
        else:
            faces.append([ring[low], ring[low + 1], ring[high - 1], ring[high]])
        low, high = low + 1, high - 1
    return faces if start else [f[::-1] for f in faces]


def _loft(rings, closed=False):
    """Skin over rings with the same number of points, which run against the clock when
    seen from the far end. A ring of one point is a tip."""
    points, numbers, faces = [], [], []
    for ring in rings:
        numbers.append(list(range(len(points), len(points) + len(ring))))
        points += ring
    pairs = list(zip(numbers, numbers[1:]))
    if closed:
        pairs.append((numbers[-1], numbers[0]))
    for a, b in pairs:
        count = max(len(a), len(b))
        for i in range(count):
            j = (i + 1) % count
            if len(a) == 1:
                faces.append([a[0], b[j], b[i]])
            elif len(b) == 1:
                faces.append([a[i], a[j], b[0]])
            else:
                faces.append([a[i], a[j], b[j], b[i]])
    if not closed:
        if len(numbers[0]) > 2:
            faces += _cap(numbers[0][::-1], True)
        if len(numbers[-1]) > 2:
            faces += _cap(numbers[-1], True)
    return points, faces


def coil(radius, height=0.0, turns=1.0, radius_to=None, start=0.0, steps=10):
    """A path that winds about the y axis: ram horns, curled tails, springs, whirls."""
    count = max(3, int(abs(turns) * steps) + 1)
    last = radius if radius_to is None else radius_to
    out = []
    for i in range(count):
        t = i / (count - 1.0)
        angle, wide = math.radians(start) + 2 * math.pi * turns * t, radius + (last - radius) * t
        out.append((math.cos(angle) * wide, height * t, math.sin(angle) * wide))
    return out


def tube_mesh(
    path, radii, sides=None, smooth=4, ends="round", twist=0.0, up=None, rings=0, depth=0.12
):
    """A limb, horn, tail, trunk, handle or cable along ``path``. ``radii``: one number, or
    one per path point; each a number or (width, height). Width is sideways and height is up;
    on a path that climbs steeply (an ear, a horn) width is along x and height front to back.
    ``rings``: that many growth rings, ``depth`` of the radius deep. ``sides``: 12, on a cable or
    a whisker 8 or 6."""
    if up is None:
        rise = _unit(_sub(path[-1][:3], path[0][:3]))[1]
        up = (0, 0, 1) if abs(rise) > 0.75 else (0, 1, 0)
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(path)
    if len(radii) != len(path):
        raise ValueError("give one radius for each point of the path, or a single number")
    pairs = [r if isinstance(r, (list, tuple)) else (r, r) for r in radii]
    if not sides:
        thin = sum(math.dist(p[:3], q[:3]) for p, q in zip(path, path[1:]))
        thin /= max(max(pair) for pair in pairs)
        sides = 12 if thin < 20 or rings else 8 if thin < 50 else 6
    if rings:
        smooth = max(smooth, math.ceil(rings * 4.0 / (len(path) - 1)))
    line = _curve([(*p, *r) for p, r in zip(path, pairs)], smooth)
    if rings:  # thick at the lower end of each ring, then a step in
        waves = [(i * rings / (len(line) - 1.0)) % 1.0 for i in range(len(line))]
        line = [(*p[:3], *(r * (1 - depth * w**1.5) for r in p[3:])) for p, w in zip(line, waves)]
    centres = [p[:3] for p in line]
    widths = [(max(p[3], 1e-6), max(p[4], 1e-6)) for p in line]
    count = len(centres)
    ways = [
        _unit(_sub(centres[min(i + 1, count - 1)], centres[max(i - 1, 0)])) for i in range(count)
    ]
    side = _cross(up, ways[0])
    if _dot(side, side) < 1e-6:
        side = _cross((0, 0, 1) if abs(ways[0][2]) < 0.9 else (1, 0, 0), ways[0])
    side = _unit(side)

    def ring(centre, way, side, size, turn):
        over = _cross(way, side)
        out = []
        for k in range(sides):
            angle = 2 * math.pi * (k + 0.5) / sides + turn
            out.append(
                _add(
                    _add(centre, side, math.cos(angle) * size[0]),
                    over,
                    math.sin(angle) * size[1],
                )
            )
        return out

    rings = []
    for i in range(count):
        side = _unit(_add(side, ways[i], -_dot(side, ways[i])))  # carried along, never flips
        turn = math.radians(twist) * i / max(count - 1, 1)
        if i == 0 and ends == "round":
            for step in (0.35, 0.75):
                far = math.sqrt(1 - step * step) * min(widths[0]) * 0.8
                size = [w * step for w in widths[0]]
                rings.append(ring(_add(centres[0], ways[0], -far), ways[0], side, size, turn))
        rings.append(ring(centres[i], ways[i], side, widths[i], turn))
        if i == count - 1 and ends in ("round", "point"):
            if ends == "point":
                rings.append([_add(centres[i], ways[i], max(widths[i]) * 1.5)])
            else:
                for step in (0.75, 0.35):
                    far = math.sqrt(1 - step * step) * min(widths[i]) * 0.8
                    size = [w * step for w in widths[i]]
                    rings.append(ring(_add(centres[i], ways[i], far), ways[i], side, size, turn))
    return _loft(rings)


def lathe_mesh(profile, sides=24, smooth=0):
    """A turned form about the y axis from (radius, height) points, bottom to top."""
    line = _curve(profile, smooth)
    rings = []
    for radius, height in line:
        if radius <= 1e-6:
            rings.append([(0.0, height, 0.0)])
        else:
            turns = [-2 * math.pi * k / sides for k in range(sides)]
            rings.append([(math.cos(a) * radius, height, math.sin(a) * radius) for a in turns])
    return _loft(rings)


def loft_mesh(sections, closed=False):
    """A skin over sections you drew yourself: lists of 3D points, each with as many."""
    if len({len(s) for s in sections if len(s) > 1}) > 1:
        raise ValueError("every section needs the same number of points (or one, for a tip)")
    points, faces = _loft([[tuple(p) for p in s] for s in sections], closed)
    return points, (faces if _volume(points, faces) >= 0 else [f[::-1] for f in faces])


# --- boxes, balls, plates -----------------------------------------------------------


def _cube_grid(lines, place):
    """Six grids over a box that share their vertices along the edges."""
    points, known, faces = [], {}, []

    def vertex(i, j, k):
        key = (i, j, k)
        if key not in known:
            known[key] = len(points)
            points.append(place(lines[0][i], lines[1][j], lines[2][k]))
        return known[key]

    last = [len(line) - 1 for line in lines]
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for end in (0, last[axis]):
            for a in range(last[u]):
                for b in range(last[v]):
                    face = []
                    for da, db in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        at = [0, 0, 0]
                        at[axis], at[u], at[v] = end, a + da, b + db
                        face.append(vertex(*at))
                    faces.append(face if end else face[::-1])
    return points, faces


def box_mesh(size, radius=0.05, segments=None):
    """A box with rounded edges and clean quads. ``size``: (x, y, z); ``segments``: across a
    rounded edge, 2 or, where it is small, 1."""
    half = [s / 2.0 for s in size]
    radius = min(radius, *(h * 0.999 for h in half))
    segments = segments or (2 if radius > 0.05 * max(size) else 1)
    inner = [h - radius for h in half]
    lines = [] if radius > 0 else [[-h, h] for h in half]
    for i in inner if radius > 0 else ():
        bend = [i + radius * math.tan(math.pi / 4 * k / segments) for k in range(segments + 1)]
        lines.append([-b for b in reversed(bend)] + bend)

    def place(*p):
        core = [max(-i, min(i, c)) for c, i in zip(p, inner)]
        return _add(core, _unit(_sub(p, core)), radius)

    return _cube_grid(lines, place)


def ball_mesh(radii, detail=4):
    """An ellipsoid of quads, without the pinched poles of a sphere."""
    if not isinstance(radii, (list, tuple)):
        radii = (radii,) * 3
    line = [math.tan(math.pi / 4 * k / detail) for k in range(-detail, detail + 1)]
    return _cube_grid([line] * 3, lambda *p: tuple(c * r for c, r in zip(_unit(p), radii)))


def _ears(outline):
    """Triangles of a simple polygon that runs against the clock."""
    left = list(range(len(outline)))
    faces = []

    def area(a, b, c):
        (ax, ay), (bx, by), (cx, cy) = outline[a], outline[b], outline[c]
        return (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)

    while len(left) > 3:
        best = None
        for i in range(len(left)):
            a, b, c = left[i - 1], left[i], left[(i + 1) % len(left)]
            size = area(a, b, c)
            if size <= 0:
                continue
            others = (p for p in left if p not in (a, b, c))
            if any(
                area(a, b, p) >= 0 and area(b, c, p) >= 0 and area(c, a, p) >= 0 for p in others
            ):
                continue
            longest = max(math.dist(outline[x], outline[y]) for x, y in ((a, b), (b, c), (c, a)))
            score = size / longest**2  # the roundest ear first: no needles
            if best is None or score > best[0]:
                best = (score, i, [a, b, c])
        if best is None:
            raise ValueError("the outline crosses itself")
        faces.append(best[2])
        del left[best[1]]
    if area(*left) < 0:
        raise ValueError("the outline crosses itself")
    return [*faces, left]


def plate_mesh(outline, thickness, bevel=0.0):
    """A flat piece with a drawn outline: blade, wing, ear, armour, sign. ``outline``:
    (x, y) points; it lies in the xy plane, half of its thickness on either side."""
    outline = [tuple(map(float, p)) for p in outline]
    count = len(outline)
    if (
        sum(
            outline[i - 1][0] * outline[i][1] - outline[i][0] * outline[i - 1][1]
            for i in range(count)
        )
        < 0
    ):
        outline.reverse()
    inset = []
    for i, (x, y) in enumerate(outline):
        (ax, ay), (bx, by) = outline[i - 1], outline[(i + 1) % count]
        a, b = _unit((x - ax, y - ay, 0)), _unit((bx - x, by - y, 0))
        nx, ny = -(a[1] + b[1]), a[0] + b[0]
        length = math.hypot(nx, ny) or 1.0
        wide = max((-a[1] * nx + a[0] * ny) / length, 0.35)  # a needle point does not run away
        inset.append((x + nx / length * bevel / wide, y + ny / length * bevel / wide))
    half = thickness / 2.0
    edge = max(half - bevel, half * 0.05) if bevel else half
    levels = [(inset, -half), (outline, -edge), (outline, edge), (inset, half)]
    if not bevel:
        levels = levels[1:3]
    points = [(x, y, z) for ring, z in levels for x, y in ring]
    faces = []
    for level in range(len(levels) - 1):
        low = level * count
        for i in range(count):
            j = (i + 1) % count
            faces.append([low + i, low + j, low + count + j, low + count + i])
    top = (len(levels) - 1) * count
    ears = _ears(levels[0][0])
    faces += [[v + top for v in f] for f in ears] + [f[::-1] for f in ears]
    return points, faces


# --- blended skins ------------------------------------------------------------------


def _some_links(distance, links):
    """A distance that also knows itself with only the links near a place: ``near``."""

    def near(p, reach):
        far = [distance(p, [one]) for one in links]
        most = min(far) + reach
        some = [links[i] for i in sorted(range(len(far)), key=far.__getitem__) if far[i] < most]
        return lambda q: distance(q, some)

    if len(links) > 2:
        distance.near = near
    return distance


def _distance(part):
    """How far a point is from the surface of a part; negative inside."""
    if "size" in part:
        centre, angles = part["at"], part.get("turn")
        radius = min(part.get("radius", min(part["size"]) * 0.2), min(part["size"]) * 0.49)
        half = [s / 2.0 - radius for s in part["size"]]
        turned = _turner(angles, back=True) if angles else None

        def box(p):
            q = _sub(p, centre)
            if turned:
                q = turned(q)
            d = [abs(c) - h for c, h in zip(q, half)]
            out = math.sqrt(sum(max(c, 0.0) ** 2 for c in d))
            return out + min(max(d), 0.0) - radius

        return box
    if "to" in part:
        a, b = part["at"], part["to"]
        ra, rb = part["radius"], part.get("radius_to", part["radius"])
        way = _sub(b, a)
        length = _dot(way, way) or 1e-9

        def limb(p):
            q = _sub(p, a)
            t = max(0.0, min(1.0, _dot(q, way) / length))
            q = _add(q, way, -t)
            return math.sqrt(_dot(q, q)) - (ra + (rb - ra) * t)

        return limb
    chisel = part.get("planes", 0.0)
    if "path" in part:
        line = _spine(part)
        if all(p[3] == p[4] for p in line) and not chisel:
            links = []
            for a, b in zip(line, line[1:]):
                way = _sub(b, a)
                links.append((*a[:3], *way, _dot(way, way) or 1e-9, a[3], b[3] - a[3]))

            def spine(p, links=links):
                best, (px, py, pz) = 1e9, p
                for ax, ay, az, wx, wy, wz, length, radius, more in links:
                    x, y, z = px - ax, py - ay, pz - az
                    t = (x * wx + y * wy + z * wz) / length
                    t = 0.0 if t < 0 else 1.0 if t > 1 else t
                    x, y, z = x - wx * t, y - wy * t, z - wz * t
                    d = math.sqrt(x * x + y * y + z * z) - radius - more * t
                    best = d if d < best else best
                return best

            return _some_links(spine, links)
        first = _unit(_sub(line[1], line[0]))
        up = part.get("up") or ((0, 0, 1) if abs(first[1]) > 0.8 else (0, 1, 0))
        links = []
        for a, b in zip(line, line[1:]):
            way = _sub(b, a)
            length = _dot(way, way) or 1e-9
            along = _unit(way)
            up = _unit(_add(up, along, -_dot(up, along)))
            links.append((*a[:3], *way, length, *_cross(up, along), *up, a[3], b[3] - a[3],
                          a[4], b[4] - a[4], max(*a[3:], *b[3:])))  # fmt: skip
        turned = 0.7071 * 1.05

        def oval(p, links=links):
            best, (px, py, pz) = 1e9, p
            for one in links:
                ax, ay, az, wx, wy, wz, length, sx, sy, sz, ox, oy, oz, wide, w, high, h, most = one
                x, y, z = px - ax, py - ay, pz - az
                t = (x * wx + y * wy + z * wz) / length
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                x, y, z = x - wx * t, y - wy * t, z - wz * t
                far = x * x + y * y + z * z
                if best < 1e9 and far > (best + most) ** 2 and best > -most:
                    continue  # another link is nearer in any case
                rw, rh = wide + w * t or 1e-6, high + h * t or 1e-6
                u, v = x * sx + y * sy + z * sz, x * ox + y * oy + z * oz
                rest = max(far - u * u - v * v, 0.0)
                u, v, least = u / rw, v / rh, rw if rw < rh else rh
                flat = u * u + v * v
                if chisel:
                    m = max(abs(u) * 1.05, abs(v) * 1.05, abs(u + v) * turned, abs(u - v) * turned)
                    g = math.sqrt(flat) * (1 - chisel) + m * chisel
                    g = math.sqrt(g * g + rest / (least * least))
                else:
                    g = math.sqrt(flat + rest / (least * least))
                flat += rest / (least * least)
                k = math.sqrt((u / rw) ** 2 + (v / rh) ** 2 + rest / least**4)
                d = (g - 1.0) * math.sqrt(flat) / k if k > 1e-9 else -least
                best = d if d < best else best
            return best

        return _some_links(oval, links)
    centre, angles = part["at"], part.get("turn")
    radii = part["radius"]
    radii = tuple(radii) if isinstance(radii, (list, tuple)) else (radii,) * 3
    least = min(radii)
    turned = _turner(angles, back=True) if angles else None

    def ball(p):
        q = _sub(p, centre)
        if turned:
            q = turned(q)
        near = [c / r for c, r in zip(q, radii)]
        k0 = g = math.sqrt(_dot(near, near))
        if chisel:
            x, y, z = near
            x1, y1, z1 = x * 0.5257, y * 0.5257, z * 0.5257
            x, y, z = x * 0.8507, y * 0.8507, z * 0.8507
            m = max(abs(y1 + z), abs(y1 - z), abs(x1 + y), abs(x1 - y), abs(x + z1), abs(x - z1))
            g = g * (1 - chisel) + m * 1.09 * chisel
        near = [c / r for c, r in zip(near, radii)]
        k1 = math.sqrt(_dot(near, near))
        return k0 * (g - 1.0) / k1 if k1 > 1e-9 else -least

    return ball


def _neighbours(faces):
    near = defaultdict(set)
    for face in faces:
        for a, b in zip(face, [*face[1:], face[0]]):
            near[a].add(b)
            near[b].add(a)
    return near


def _spine(part):
    path, radii = part["path"], part.get("radii", part.get("radius", 0.2))
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(path)
    if len(radii) != len(path):
        raise ValueError("give one radius for each point of the path, or a single number")
    pairs = [r if isinstance(r, (list, tuple)) else (r, r) for r in radii]
    return _curve([(*p, *r) for p, r in zip(path, pairs)], part.get("smooth", 3))


def _reach(part):
    if "path" in part:
        line = _spine(part)
        return [(min(p[i] - max(p[3:]) for p in line), max(p[i] + max(p[3:]) for p in line))
                for i in range(3)]  # fmt: skip
    if "size" in part:
        r = math.sqrt(sum(s * s for s in part["size"])) / 2 if part.get("turn") else None
        r = [r] * 3 if r else [s / 2.0 for s in part["size"]]
        return [(c - s, c + s) for c, s in zip(part["at"], r)]
    if "to" in part:
        ra, rb = part["radius"], part.get("radius_to", part["radius"])
        return [(min(a - ra, b - rb), max(a + ra, b + rb)) for a, b in zip(part["at"], part["to"])]
    r = part["radius"]
    r = list(r) if isinstance(r, (list, tuple)) else [r] * 3
    if part.get("turn"):
        r = [max(r)] * 3
    return [(c - s, c + s) for c, s in zip(part["at"], r)]


def _mirrored(part):
    twin = dict(part)
    for key in ("at", "to", "up"):
        if part.get(key):
            twin[key] = (-part[key][0], part[key][1], part[key][2])
    if "path" in part:
        twin["path"] = [(-x, y, z) for x, y, z in part["path"]]
    if part.get("turn"):
        x, y, z = part["turn"]
        twin["turn"] = (x, -y, -z)
    return twin


def skin_mesh(parts, blend=0.3, detail=32, relax=3, zone=None):
    """One closed skin of quads over balls, limbs and boxes that melt into each other.

    Each part is a dict: a ball ``{"at", "radius"}`` (one radius or three, with "turn" in
    degrees), a limb ``{"at", "to", "radius", "radius_to"}``, a bent limb ``{"path",
    "radii"}`` (each a number or (width, height)), or a box ``{"at", "size", "radius",
    "turn"}``. "planes": 0 to 1 cuts a ball or a bent limb into flat sides with edges, as if
    chiselled: muscles, bone, rock. "mirror": True adds its twin across x = 0; "cut": True takes
    it away; "blend" is its own softness where it joins, near 0 for a crease between two muscles.
    ``detail``: cells along the longest side. ``zone``: only what lies inside these parts: pieces
    of one skin that move, whose surfaces meet exactly.
    """
    for more in range(4):  # two surfaces inside one cell pinch together: a finer grid parts them
        points, faces = _skin(parts, blend, detail + 5 * more, relax, zone)
        shared = defaultdict(int)
        for face in faces:
            for a, b in zip(face, [*face[1:], face[0]]):
                shared[(min(a, b), max(a, b))] += 1
        if all(times == 2 for times in shared.values()):
            break
    return points, faces


_sheets_of = {}


def _sheets(inside):
    """The edges of a cell that a skin crosses, as (corner, corner), in one group for each sheet
    of the skin; ``inside``: a bit for each corner (x, y, z are its bits 4, 2, 1)."""
    if inside not in _sheets_of:
        crossed = [(a, a | bit) for a in range(8) for bit in (1, 2, 4)
                   if not a & bit and (inside >> a & 1) != (inside >> (a | bit) & 1)]  # fmt: skip
        group = {edge: {edge} for edge in crossed}
        for bit in (1, 2, 4):
            for side in (0, bit):
                here = [e for e in crossed if all(c & bit == side for c in e)]
                pairs = [here] if len(here) == 2 else [
                    [e for e in here if c in e] for c in range(8)
                    if len(here) == 4 and c & bit == side and inside >> c & 1]  # fmt: skip
                for one, two in pairs:  # where a side is cut twice, what is inside stays apart
                    both = group[one] | group[two]
                    for edge in both:
                        group[edge] = both
        _sheets_of[inside] = [sorted(g) for g in {id(g): g for g in group.values()}.values()]
    return _sheets_of[inside]


def _skin(parts, blend, detail, relax, zone=None):
    def both(some):
        return [q for p in some for q in ([p, _mirrored(p)] if p.get("mirror") else [p])]

    every = both(parts)
    solid = [(p, _distance(p), p.get("blend", blend)) for p in every if not p.get("cut")]
    holes = [(p, _distance(p), p.get("blend", blend * 0.5)) for p in every if p.get("cut")]
    kept = [(p, _distance(p), p.get("blend", 0.0)) for p in both(zone or ())]
    if not solid:
        raise ValueError("a skin needs at least one part that is not cut away")

    def melted(p, some):
        total = None
        for _, distance, soft in some:
            d = distance(p)
            if total is None:
                total = d
            else:
                h = max(soft - abs(total - d), 0.0) / soft if soft > 0 else 0.0
                total = min(total, d) - h * h * soft * 0.25
        return total

    def field(p, solid=solid, holes=holes):
        total = melted(p, solid)
        for _, distance, soft in holes:
            d = -distance(p)
            h = max(soft - abs(total - d), 0.0) / soft if soft > 0 else 0.0
            total = max(total, d) + h * h * soft * 0.25
        return max(total, melted(p, kept)) if kept else total

    reach = [_reach(p) for p, _, _ in solid]
    low = [min(r[i][0] for r in reach) for i in range(3)]
    high = [max(r[i][1] for r in reach) for i in range(3)]
    cell = max(h - lo for h, lo in zip(high, low)) / float(detail)
    even = any(p.get("mirror") for p in parts)
    counts, start = [], []
    for i in range(3):
        middle = 0.0 if even and i == 0 else (low[i] + high[i]) / 2
        half = max(high[i] - middle, middle - low[i]) + blend * 0.25
        steps = int(half / cell) + 2
        counts.append(2 * steps)
        start.append(middle - steps * cell)

    # Most of the space is far from the skin: whole blocks are skipped after one look, and in the
    # others only the parts count that are near.
    block, near_by = 4, {}
    around = block * cell * 0.87
    rows, layers = counts[2] + 1, (counts[1] + 1) * (counts[2] + 1)
    values = array.array("d", [1e9]) * (layers * (counts[0] + 1))
    corners = [i * layers + j * rows + k for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    cells, last = [], [range(0, c + 1, block) for c in counts]
    for bx in last[0]:
        for by in last[1]:
            for bz in last[2]:
                middle = [s + (b + block / 2.0) * cell for s, b in zip(start, (bx, by, bz))]
                here = field(middle)
                if abs(here) > 2.1 * around + 0.1 * blend:
                    continue
                far, room = [distance(middle) for _, distance, _ in solid], 2.6 * around
                least = min(far) + room
                some = [one for one, d in zip(solid, far) if d < least + one[2]]
                gone = [one for one in holes if one[1](middle) < room + one[2]]
                some, gone = ([(p, d.near(middle, room) if hasattr(d, "near") else d, soft)
                               for p, d, soft in group] for group in (some, gone))  # fmt: skip
                near_by[bx // block, by // block, bz // block] = some, gone
                ends = [min(b + block, c) for b, c in zip((bx, by, bz), counts)]
                for x in range(bx, ends[0] + 1):
                    for y in range(by, ends[1] + 1):
                        at = x * layers + y * rows
                        for z in range(bz, ends[2] + 1):
                            if values[at + z] == 1e9:
                                p = (start[0] + x * cell, start[1] + y * cell, start[2] + z * cell)
                                values[at + z] = field(p, some, gone)
                cells += [(x, y, z) for x in range(bx, ends[0]) for y in range(by, ends[1])
                          for z in range(bz, ends[2])]  # fmt: skip

    def there(p):
        """The skin at a place, quickly."""
        key = tuple(int((c - s) / cell) // block for c, s in zip(p, start))
        return field(p, *near_by.get(key, ()))

    points, numbers, faces = [], {}, []
    steps = (layers, rows, 1)
    for x, y, z in cells:
        at = x * layers + y * rows + z
        v = [values[at + c] for c in corners]
        inside = sum(1 << i for i, d in enumerate(v) if d < 0)
        if inside in (0, 255):
            continue
        for group in _sheets(inside):  # one point for each sheet of the skin in this cell
            total = [0.0, 0.0, 0.0]
            for a, b in group:
                t = v[a] / (v[a] - v[b])
                for i in range(3):
                    low = a >> (2 - i) & 1
                    total[i] += low + ((b >> (2 - i) & 1) - low) * t
                numbers[at + corners[a], b - a] = numbers.get((at + corners[a], b - a), {})
                numbers[at + corners[a], b - a][at] = len(points)
            points.append(tuple(start[i] + ((x, y, z)[i] + total[i] / len(group)) * cell
                                for i in range(3)))  # fmt: skip
    for (at, way), owners in numbers.items():
        if len(owners) != 4:
            continue
        axis = 2 - way // 2 if way < 4 else 0  # 4, 2, 1: along x, y, z
        u, w = steps[(axis + 1) % 3], steps[(axis + 2) % 3]
        face = [owners[at - u - w], owners[at - w], owners[at], owners[at - u]]
        faces.append(face if values[at] < 0 else face[::-1])

    near = _neighbours(faces)
    for _ in range(relax):  # evens out the quads, which pure cells leave crooked
        points = [
            _add(
                p,
                _sub([sum(points[n][i] for n in near[v]) / len(near[v]) for i in range(3)], p),
                0.5,
            )
            if near[v]
            else p
            for v, p in enumerate(points)
        ]
        most = cell * 0.5  # and back onto the skin itself
        points = [_add(p, n, -max(-most, min(most, there(p))))
                  for p, n in zip(points, _normals(points, faces))]  # fmt: skip
    return points, faces


# --- changes to points --------------------------------------------------------------


def _volume(points, faces):
    total = 0.0
    for face in faces:
        for a, b in zip(face[1:], face[2:]):
            total += _dot(points[face[0]], _cross(points[a], points[b]))
    return total / 6.0


def _normals(points, faces):
    out = [(0.0, 0.0, 0.0)] * len(points)
    for face in faces:
        n = (0.0, 0.0, 0.0)
        for a, b in zip(face[1:], face[2:]):
            n = _add(n, _cross(_sub(points[a], points[face[0]]), _sub(points[b], points[face[0]])))
        for v in face:
            out[v] = _add(out[v], n)
    return [_unit(n) for n in out]


def push_points(points, faces, at, radius, move=(0, 0, 0), swell=0.0, mirror=False):
    """Move what lies within ``radius`` of ``at``, most in the middle and nothing at the rim;
    ``swell`` pushes along the normals instead (negative: a dent). {number: new place}."""
    normals = _normals(points, faces) if swell else None
    pulls = [(tuple(at), tuple(move))]
    if mirror and abs(at[0]) > 1e-9:
        pulls.append(((-at[0], at[1], at[2]), (-move[0], move[1], move[2])))
    out = {}
    for number, p in enumerate(points):
        new = p
        for centre, way in pulls:
            t = math.dist(p, centre) / radius
            if t < 1:
                weight = (1 - t * t) ** 2
                new = _add(new, way, weight)
                if normals:
                    new = _add(new, normals[number], swell * weight)
        if new != p:
            out[number] = new
    return out


def traced(points, normals, path):
    """The path laid onto the surface: its points need to be near it only."""

    def onto(p):  # between the planes of the points around it: no steps from one to the next
        near = heapq.nsmallest(8, range(len(points)), key=lambda i: math.dist(points[i], p))
        reach = math.dist(points[near[-1]], p) or 1e-9
        total, out = 0.0, [0.0, 0.0, 0.0]
        for i in near:
            weight = (1.001 - math.dist(points[i], p) / reach) ** 2
            q = _add(p, normals[i], _dot(_sub(points[i], p), normals[i]))
            out = [o + weight * c for o, c in zip(out, q)]
            total += weight
        return tuple(c / total for c in out)

    line = [_nearest(points, normals, p)[0] for p in _curve(path, 4)]
    for _ in range(3):
        inner = [
            onto([(a + 2 * b + c) / 4 for a, b, c in zip(*three)])
            for three in zip(line, line[1:], line[2:])
        ]
        line = [onto(line[0]), *inner, onto(line[-1])]  # the ends stay where they were put
    return line


def stroke_points(points, faces, path, radius, depth, pinch=0.4, mirror=False):
    """Draw on the surface with a chisel: a line pressed in (negative ``depth``: folds, mouth,
    the gap between two muscles) or raised (veins, ribs, brows). ``pinch`` draws the surface
    towards the line, so that it stays crisp. {number: new place}."""
    normals = _normals(points, faces)
    lines = [traced(points, normals, path)]
    if mirror:
        lines.append([(-x, y, z) for x, y, z in lines[0]])
    out = {}
    for line in lines:
        low = [min(p[i] for p in line) - radius for i in range(3)]
        high = [max(p[i] for p in line) + radius for i in range(3)]
        count = max(len(line) - 1, 1)
        for number, p in enumerate(points):
            if not all(lo <= c <= hi for lo, c, hi in zip(low, p, high)):
                continue
            best = None
            for i, (a, b) in enumerate(zip(line, line[1:])):
                way = _sub(b, a)
                t = max(0.0, min(1.0, _dot(_sub(p, a), way) / (_dot(way, way) or 1e-9)))
                foot = _add(a, way, t)
                far = math.dist(p, foot)
                if best is None or far < best[0]:
                    best = (far, foot, (i + t) / count)
            t = best[0] / radius
            if t >= 1:
                continue
            fade = min(1.0, 4 * min(best[2], 1 - best[2]) + 0.25)  # thin at both ends
            weight = (1 - t * t) ** 2 * fade
            new = _add(out.get(number, p), _sub(best[1], p), pinch * weight * t)
            out[number] = _add(new, normals[number], depth * weight)
    near, now = _neighbours(faces), [out.get(i, p) for i, p in enumerate(points)]
    for _ in range(3):  # evens the net out along the surface, and leaves the crease
        fresh = {}
        for number in out:
            others = near[number]
            way = _sub(
                [sum(now[o][i] for o in others) / len(others) for i in range(3)], now[number]
            )
            way = _add(way, normals[number], -0.8 * _dot(way, normals[number]))
            fresh[number] = _add(now[number], way, 0.5)
        for number, p in fresh.items():
            now[number] = p
    return {number: now[number] for number in out}


def _noise(p, seed):
    """Smooth random value between -1 and 1 that depends on the place alone."""
    cell = [math.floor(c) for c in p]
    f = [c - i for c, i in zip(p, cell)]
    f = [t * t * (3 - 2 * t) for t in f]
    total = 0.0
    for corner in range(8):
        at = [cell[i] + (corner >> i & 1) for i in range(3)]
        h = (
            at[0] * 374761393 + at[1] * 668265263 + at[2] * 2147483647 + seed * 974711
        ) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        weight = 1.0
        for i in range(3):
            weight *= f[i] if corner >> i & 1 else 1 - f[i]
        total += weight * ((h ^ (h >> 16)) / 2147483647.5 - 1)
    return total


def rough_points(points, faces, amount, size=1.0, seed=1):
    """Uneven, as rock, bark or beaten metal is: bumps about ``size`` wide."""
    normals = _normals(points, faces)
    out = {}
    for number, p in enumerate(points):
        q = [c / size for c in p]
        rough = _noise(q, seed) + 0.5 * _noise([c * 2.03 for c in q], seed + 1)
        out[number] = _add(p, normals[number], amount * rough / 1.5)
    return out


# --- forms with planes and crisp edges --------------------------------------------------


def cage_mesh(points, faces, sharp=(), smooth=2, crisp=None, still=()):
    """Subdivide a coarse cage as modellers do (Catmull-Clark). ``sharp``: edges, as pairs of
    point numbers, that stay creased for ``crisp`` levels (None: all but the
    last one, an edge with a fine bevel; the same as ``smooth``: a knife edge). ``still``:
    points that stay where they are, such as the tip of a claw."""
    points, faces = [tuple(map(float, p)) for p in points], [list(f) for f in faces]
    creases, still = {frozenset(e) for e in sharp}, set(still)
    crisp = max(smooth - 1, 1) if crisp is None else crisp
    for level in range(smooth):
        if level >= crisp:
            creases = set()
        edges, own = defaultdict(list), [[] for _ in points]
        middles = []
        for number, face in enumerate(faces):
            middles.append(tuple(sum(points[v][i] for v in face) / len(face) for i in range(3)))
            for a, b in zip(face, face[1:] + face[:1]):
                edges[frozenset((a, b))].append(number)
                own[a].append(number)
        out = list(points)
        first_middle = len(out)
        out += middles
        spot, kept, beside, hard = {}, set(), defaultdict(list), defaultdict(list)
        for edge, sides in edges.items():
            a, b = edge
            beside[a].append(b)
            beside[b].append(a)
            half = tuple((points[a][i] + points[b][i]) / 2 for i in range(3))
            if edge in creases or len(sides) != 2:
                hard[a].append(b)
                hard[b].append(a)
            else:
                c, d = middles[sides[0]], middles[sides[1]]
                half = tuple((2 * half[i] + c[i] + d[i]) / 4 for i in range(3))
            spot[edge] = len(out)
            if edge in creases:
                kept |= {frozenset((a, len(out))), frozenset((b, len(out)))}
            out.append(half)
        for v, p in enumerate(points):
            ends = hard.get(v, ())
            if len(ends) > 2 or not own[v] or v in still:
                continue
            if len(ends) == 2:
                a, b = (points[o] for o in ends)
                out[v] = tuple((6 * p[i] + a[i] + b[i]) / 8 for i in range(3))
                continue
            n = len(own[v])
            around = [sum(middles[f][i] for f in own[v]) / n for i in range(3)]
            next_to = [sum(points[o][i] for o in beside[v]) / len(beside[v]) for i in range(3)]
            out[v] = tuple((around[i] + next_to[i] + (n - 2) * p[i]) / n for i in range(3))
        fine = []
        for number, face in enumerate(faces):
            for i, v in enumerate(face):
                after = spot[frozenset((v, face[(i + 1) % len(face)]))]
                before = spot[frozenset((face[i - 1], v))]
                fine.append([v, after, first_middle + number, before])
        points, faces, creases = out, fine, kept
    return points, faces


def form_mesh(outline, sections, sharp=(), smooth=2, crisp=None, up=None, whole=False):
    """A body with planes and edges, drawn as a modeller draws it: one ``outline`` that
    travels through ``sections``.

    ``outline``: half of the cut, from the top (0, 1) over the right side to the bottom
    (0, -1), three to nine points in the unit square; the left side is its mirror image.
    ``whole``: the full cut instead, clockwise from the top. ``sections``: (place, width,
    height) from one end to the other, width and height as half sizes; or a dict with "at",
    "size" and, optional, "outline" (of as many points), "turn" (roll in degrees), "sharp" (a
    crisp ring here). A size of 0 is a point. ``sharp``: numbers of the outline's points whose
    lines stay crisp edges, or "all". The top of the outline looks up, or to the front (+z) on
    a path that climbs or falls; ``up`` sets it. See cage_mesh for ``smooth`` and ``crisp``."""
    steps = []
    for one in sections:
        if not isinstance(one, dict):
            place, wide, *high = one
            one = {"at": place, "size": (wide, high[0] if high else wide)}
        size = one["size"]
        steps.append({**one, "size": size if isinstance(size, (tuple, list)) else (size, size)})
    if len(steps) < 2:
        raise ValueError("a form needs at least two sections")
    count = len(outline)
    if count < 3:
        raise ValueError("an outline needs at least three points")
    places = [s["at"] for s in steps]
    ways = [_unit(_sub(places[min(i + 1, len(places) - 1)], places[max(i - 1, 0)]))
            for i in range(len(places))]  # fmt: skip
    if up is None:
        up = (0, 0, 1) if abs(ways[0][1]) > 0.8 else (0, 1, 0)
    points, rings = [], []
    for step, way in zip(steps, ways):
        up = _unit(_sub(up, tuple(c * _dot(up, way) for c in way)))
        side = _cross(up, way)
        wide, high = step["size"]
        if wide < 1e-6 and high < 1e-6:
            rings.append([len(points)])
            points.append(tuple(step["at"]))
            continue
        shape = step.get("outline", outline)
        if len(shape) != count:
            raise ValueError("every outline of a form needs the same number of points")
        full = list(shape) if whole else [*shape, *((-x, y) for x, y in reversed(shape[1:-1]))]
        roll = math.radians(step.get("turn", 0))
        c, t = math.cos(roll), math.sin(roll)
        rings.append(list(range(len(points), len(points) + len(full))))
        for x, y in full:
            x, y = x * wide, y * high
            x, y = x * c + y * t, y * c - x * t
            points.append(tuple(p + side[i] * x + up[i] * y for i, p in enumerate(step["at"])))
    around = count if whole else 2 * count - 2
    crisp_lines = set(range(around)) if sharp == "all" else set()
    if sharp != "all":
        for n in sharp:
            crisp_lines |= {n % around} if whole else {n % count, -(n % count) % around}
    faces, creased = [], []
    for ring, after in zip(rings, rings[1:]):
        for i in range(around):
            j = (i + 1) % around
            if len(ring) == 1 and len(after) == 1:
                raise ValueError("two sections of size 0 follow each other")
            if len(ring) == 1:
                faces.append([ring[0], after[i], after[j]])
            elif len(after) == 1:
                faces.append([ring[j], ring[i], after[0]])
            else:
                faces.append([ring[j], ring[i], after[i], after[j]])
            if i in crisp_lines:
                creased.append((ring[i % len(ring)], after[i % len(after)]))
    for number, (ring, step) in enumerate(zip(rings, steps)):
        end = number in (0, len(rings) - 1)
        if len(ring) == 1:
            continue
        if step.get("sharp"):
            creased += zip(ring, ring[1:] + ring[:1])
        if end:
            cap = []
            for i in range(around // 2):
                a, b = ring[i], ring[i + 1]
                d, c = ring[-i % around], ring[(-i - 1) % around]
                cap.append([v for k, v in enumerate((a, b, c, d)) if v not in (a, b, c, d)[:k]])
            cap = [f for f in cap if len(f) > 2]
            faces += cap if number == 0 else [f[::-1] for f in cap]
    if _volume(points, faces) < 0:
        faces = [f[::-1] for f in faces]
    tips = [ring[0] for ring in rings if len(ring) == 1]
    return cage_mesh(points, faces, creased, smooth, crisp, tips)


def blade_mesh(path, widths, thick=0.35, bow=0.0, edge=0.0, up=None, smooth=2, crisp=None, turn=0,
               facets=False):  # fmt: skip
    """A curved, tapering piece with keen edges: horns, spikes, claws, tufts of hair or wool,
    fins, flames, plates of armour. ``widths``: half the width at every point of the path (0
    at the end is a tip). ``thick``: how thick against the width; ``bow``: the sides bend
    down, for plates that lie on a body; ``edge``: 0 a rhomb with a ridge along the middle, up
    to 0.6 flat on top with bevelled sides. ``up``: where the ridge looks; ``turn``: twist in
    degrees from the start to the end; ``facets``: corners at every point of the path, for
    armour and crystal, instead of a flowing line."""
    if facets:
        smooth = crisp = 1
    if len(path) != len(widths):
        raise ValueError("a blade needs one width for each point of its path")
    low = -thick * 0.5 - bow
    if edge:
        outline = [(0, thick), (edge, thick * 0.92), (1, -bow), (edge, low), (0, low * 1.1)]
        sharp = (1, 2, 3)
    else:
        outline, sharp = [(0, thick), (1, -bow), (0, low)], "all"
    last = len(path) - 1
    sections = [{"at": p, "size": w, "turn": turn * i / last, "sharp": facets}
                for i, (p, w) in enumerate(zip(path, widths))]  # fmt: skip
    return form_mesh(outline, sections, sharp, smooth, crisp, up)


def fang_mesh(root, tip, width, bend=(0, 0, 0.12), sides=8, sunk=0.25):
    """A tooth, claw, thorn or small horn: a closed round cone from ``root`` (where it leaves the
    gum or the toe) to a sharp ``tip``. ``width``: half its width at the root, or (side, depth);
    ``bend``: how far its middle leaves the straight line, as a share of its length: to the front
    for a tooth that points back, up for a claw; ``sunk``: what stands in the gum below."""
    way = _sub(tip, root)
    long = math.sqrt(_dot(way, way))
    if long < 1e-9:
        raise ValueError("root and tip of a fang need to be apart")
    pair = tuple(width) if isinstance(width, (tuple, list)) else (width, width)
    up = tuple(bend) if _dot(_cross(bend, way), _cross(bend, way)) > 1e-9 * long else (0, 0, 1)
    if abs(_dot(_unit(up), _unit(way))) > 0.98:
        up = (1, 0, 0)
    sections = []
    for t, full in ((-sunk, 0.8), (0, 1), (0.22, 0.88), (0.48, 0.66), (0.74, 0.38), (1, 0)):
        off = 4 * t * (1 - t) * long if t > 0 else 0.0
        sections.append((_add(_add(root, way, t), bend, off), pair[0] * full, pair[1] * full))
    ring = [(math.sin(a), math.cos(a)) for a in (2 * math.pi * k / sides for k in range(sides))]
    return form_mesh(ring, sections, smooth=0, up=up, whole=True)


def teeth_mesh(path, sizes, way=(0, -1, -0.25), width=0.2, bend=(0, 0, 0.12), sides=8):
    """A row of fangs along the gum ``path``, one for each length in ``sizes`` (0: a gap): long
    ones far apart among short ones look dangerous, equal ones look like a comb. ``width``: half
    the width of a tooth as a share of its length, more for the short ones."""
    usual = sorted(v for v in sizes if v)
    if not usual:
        raise ValueError("a row of teeth needs at least one length above 0")
    usual, way = usual[len(usual) // 2], _unit(way)
    spots = _resample(_curve([tuple(p) for p in path], 8), max(len(sizes) - 1, 1))
    return _join([
        fang_mesh(p, _add(p, way, long), width * math.sqrt(long * usual), bend, sides)
        for p, long in zip(spots, sizes) if long
    ])  # fmt: skip


def slab_mesh(corners, bevel=0.03):
    """A hard plate or rock from its corners: the tightest body with flat sides around 4 to 24
    points, every edge cut off by ``bevel``: brows, cheek plates, muzzles, shards of stone, armour.
    Points inside it are left out."""
    points = list(dict.fromkeys(tuple(float(c) + 0.0 for c in p) for p in corners))
    long = max(max(c) - min(c) for c in zip(*points))
    tiny, sides = 1e-5 * long, {}
    for i, j, k in itertools.combinations(range(len(points)), 3):
        n = _cross(_sub(points[j], points[i]), _sub(points[k], points[i]))
        if _dot(n, n) < (tiny * long) ** 2:
            continue
        n = _unit(n)
        far = [_dot(n, _sub(p, points[i])) for p in points]
        if max(far) > tiny:
            if min(far) < -tiny:
                continue
            n, far = tuple(-c for c in n), [-d for d in far]
        sides.setdefault(tuple(v for v, d in enumerate(far) if d > -tiny), n)
    if len(sides) < 4:
        raise ValueError("a slab needs at least four corners that do not lie in one plane")
    rings = []
    for on, n in sides.items():
        right = _unit(_sub(points[on[1]], points[on[0]]))
        over = _cross(n, right)
        flat = sorted((_dot(points[v], right), _dot(points[v], over), v) for v in on)
        whole = []  # the outline of this side, without what lies inside it or on a straight line
        for some in (flat, flat[::-1]):
            half = []
            for one in some:
                while (
                    len(half) > 1
                    and (
                        (half[-1][0] - half[-2][0]) * (one[1] - half[-2][1])
                        - (half[-1][1] - half[-2][1]) * (one[0] - half[-2][0])
                    )
                    <= tiny * long
                ):
                    half.pop()
                half.append(one)
            whole += [v for *_, v in half[:-1]]
        rings.append(whole)
    if bevel <= 0:
        used = sorted({v for ring in rings for v in ring})
        return [points[v] for v in used], [[used.index(v) for v in ring] for ring in rings]
    out, own, faces = [], {}, []
    for number, ring in enumerate(rings):
        for a, b, c in zip(ring[-1:] + ring[:-1], ring, ring[1:] + ring[:1]):
            back, on = _sub(points[a], points[b]), _sub(points[c], points[b])
            sizes = math.sqrt(_dot(back, back)), math.sqrt(_dot(on, on))
            back, on = _unit(back), _unit(on)
            slope = max(0.2, math.sqrt(max(0.0, 1 - _dot(back, on) ** 2)))
            p = points[b]
            for way, size in ((back, sizes[0]), (on, sizes[1])):
                p = _add(p, way, min(bevel / slope, 0.35 * size))
            own[number, b] = len(out)
            out.append(p)
        faces.append([own[number, v] for v in ring])
    beside = {(a, b): number for number, ring in enumerate(rings)
              for a, b in zip(ring, ring[1:] + ring[:1])}  # fmt: skip
    for (a, b), one in beside.items():
        two = beside[b, a]
        if a < b:
            faces.append([own[one, b], own[one, a], own[two, a], own[two, b]])
    for v in sorted({v for ring in rings for v in ring}):
        after = {beside[a, b]: beside[b, a] for a, b in beside if a == v}
        first = next(iter(after))
        ring, one = [own[first, v]], after[first]
        while one != first:
            ring.append(own[one, v])
            one = after[one]
        faces.append(ring[::-1])
    return (out, faces) if _volume(out, faces) > 0 else (out, [f[::-1] for f in faces])


# --- parts that make a creature ------------------------------------------------------


def _join(meshes):
    points, faces = [], []
    for mesh in meshes:
        start = len(points)
        points += mesh[0]
        faces += [[v + start for v in f] for f in mesh[1]]
    return points, faces


def _frame(normal, along):
    """Three axes: x to the side, y out of the surface, z along it."""
    y = _unit(normal)
    z = _add(along, y, -_dot(along, y))
    if _dot(z, z) < 1e-9:
        z = _cross(y, (1, 0, 0) if abs(y[0]) < 0.9 else (0, 0, 1))
    z = _unit(z)
    return _cross(y, z), y, z


def _set(mesh, place, axes, size=(1, 1, 1)):
    x, y, z = axes
    out = []
    for p in mesh[0]:
        q = _add(place, x, p[0] * size[0])
        out.append(_add(_add(q, y, p[1] * size[1]), z, p[2] * size[2]))
    return out, mesh[1]


def sheet_mesh(grid, thickness=0.05):
    """A thin closed sheet over rows of points: membranes, capes, leaves, fins, cloth. Thin at
    its border, ``thickness`` in the middle."""
    rows, columns = len(grid), len(grid[0])
    if rows < 2 or columns < 2 or any(len(r) != columns for r in grid):
        raise ValueError("a sheet needs at least two rows with the same number of points")
    flat = [tuple(p) for row in grid for p in row]
    faces = []
    for i in range(rows - 1):
        for j in range(columns - 1):
            a = i * columns + j
            faces.append([a, a + 1, a + columns + 1, a + columns])
    normals = _normals(flat, faces)
    rim = [i in (0, rows - 1) or j in (0, columns - 1) for i in range(rows) for j in range(columns)]
    half = [thickness * (0.15 if edge else 0.5) for edge in rim]
    points = [_add(p, n, h) for p, n, h in zip(flat, normals, half)]
    points += [_add(p, n, -h) for p, n, h in zip(flat, normals, half)]
    under = len(flat)
    edge = [*range(columns), *(i * columns + columns - 1 for i in range(1, rows))]
    edge += [(rows - 1) * columns + j for j in range(columns - 2, -1, -1)]
    edge += [i * columns for i in range(rows - 2, 0, -1)]
    sides = [[b, a, a + under, b + under] for a, b in zip(edge, [*edge[1:], edge[0]])]
    return points, faces + [[v + under for v in f[::-1]] for f in faces] + sides


def wing_mesh(fingers, scallop=0.25, belly=0.1, thickness=0.04, across=6, along=10):
    """The skin of a bat or dragon wing between ``fingers``: lists of points from the wrist to
    each tip, from the front one to the one at the body. ``scallop``: how far the edge runs in
    between two tips; ``belly``: how much the skin hangs."""
    lines = [_resample(_curve(f, 6), along) for f in fingers]
    grid = []
    for k, (a, b) in enumerate(zip(lines, lines[1:])):
        for step in range(across + (k == len(lines) - 2)):
            s = step / float(across)
            bow = math.sin(math.pi * s)
            row = []
            for i in range(along + 1):
                t = 0.05 + 0.95 * i / float(along) * (1 - scallop * bow)  # they meet at the wrist
                p, q = _along(a, t), _along(b, t)
                here = _add(p, _sub(q, p), s)
                row.append(_add(here, (0, -1, 0), belly * bow * math.dist(p, q) * t))
            grid.append(row)
    return sheet_mesh(grid, thickness)


def _along(line, t):
    at = max(0.0, min(1.0, t)) * (len(line) - 1)
    i = min(int(at), len(line) - 2)
    return _add(line[i], _sub(line[i + 1], line[i]), at - i)


def _resample(line, count):
    """``count`` steps of the same length."""
    far = [0.0]
    for a, b in zip(line, line[1:]):
        far.append(far[-1] + math.dist(a, b))
    out, i = [], 0
    for step in range(count + 1):
        want = far[-1] * step / count
        while i < len(line) - 2 and far[i + 1] < want:
            i += 1
        long = far[i + 1] - far[i] or 1e-9
        out.append(_add(line[i], _sub(line[i + 1], line[i]), min(1.0, (want - far[i]) / long)))
    return out


def cap_mesh(radius, spread, thickness=0.1, sides=24, steps=4):
    """A shell on a ball about the origin, facing +z, that covers ``spread`` degrees from its
    middle to its rim (one number, or across and up): iris, pupil, eyelid, shield, shell."""
    wide, tall = spread if isinstance(spread, (list, tuple)) else (spread, spread)

    def ring(part, r):
        out = []
        for k in range(sides):
            angle = 2 * math.pi * k / sides
            c, s = math.cos(angle), math.sin(angle)
            reach = math.radians(1 / math.sqrt((c / wide) ** 2 + (s / tall) ** 2)) * part
            out.append((r * math.sin(reach) * c, r * math.sin(reach) * s, r * math.cos(reach)))
        return out

    inner = radius - thickness
    rings = [[(0.0, 0.0, inner)]]
    rings += [ring(i / float(steps), inner) for i in range(1, steps + 1)]
    rings += [ring(i / float(steps), radius) for i in range(steps, 0, -1)]
    return _loft([*rings, [(0.0, 0.0, radius)]])


def eye_meshes(radius, look=(0, 0, 1), iris=0.62, pupil=0.55, slit=1.0, lid=0.3, mood=0.0):
    """The parts of a lively eye about the origin: white, iris, pupil, shine, lid.
    ``iris``: how much of what shows it fills; ``slit``: width of the pupil, 1 is round, 0.3 a
    cat; ``lid``: how far the upper lid comes down, 0 to 1; ``mood``: its tilt in degrees,
    more than 0 is grim (for an eye at x > 0)."""
    x, _, z = _frame((0, 1, 0), look)
    up = _cross(z, x)
    axes = (x, up, z)

    def turned(mesh, right=0.0, over=0.0, roll=0.0):
        points = [_turn(_turn(p, (0, 0, roll)), (-over, right, 0)) for p in mesh[0]]
        return _set((points, mesh[1]), (0, 0, 0), axes)

    size = 72 * iris
    inside = size * pupil
    step = radius * 0.02
    shine = [
        turned(cap_mesh(radius + 3 * step, size * 0.3, step, 14, 2), -size * 0.42, size * 0.46),
        turned(cap_mesh(radius + 3 * step, size * 0.13, step, 10, 2), size * 0.4, -size * 0.42),
    ]
    out = {
        "white": turned(ball_mesh(radius, 4)),
        "iris": turned(cap_mesh(radius + step, size, step * 2, 28, 4)),
        "pupil": turned(cap_mesh(radius + 2 * step, (inside * slit, inside), step * 1.6, 24, 3)),
        "shine": _join(shine),
    }
    if lid:
        shell = cap_mesh(radius * 1.08, 80, radius * 0.12, 28, 6)
        out["lid"] = turned(shell, 0, 75 * (1 - 2 * lid) + 80, mood)
    return dict(zip(out, (_lighter(m, [0.0] * len(m[0]), radius * 0.012) for m in out.values())))


def _spike():
    path = [(0, -0.18, 0), (0, 0.3, 0.02), (0, 0.72, 0.16), (0, 1.05, 0.46)]
    return blade_mesh(path, [0.42, 0.38, 0.22, 0], 0.8, up=(0, 0, -1), smooth=1)


def _shard():
    path = [(0, -0.2, 0), (0, 0.5, 0.03), (0, 0.74, 0.05), (0, 1.05, 0.1)]
    outline = [(0, 1), (0.95, 0.45), (0.8, -0.6), (0, -0.9)]
    return form_mesh(outline, [(p, w) for p, w in zip(path, (0.3, 0.42, 0.34, 0))], "all", 1, 1)


def _lock():
    path = [(0, -0.16, -0.1), (0, 0.2, 0.22), (0, 0.3, 0.66), (0, 0.06, 1.0), (0, 0.1, 1.3)]
    return blade_mesh(path, [0.26, 0.4, 0.34, 0.17, 0], 0.9, 0.05, smooth=1)


def _armor():
    path = [(0, -0.1, -0.25), (0, 0.16, 0.1), (0, 0.22, 0.6), (0, 0.12, 1.1)]
    return blade_mesh(path, [0.4, 0.58, 0.44, 0], 0.3, 0.3, 0.5, facets=True)


def _back_plate():
    shape = [(-0.45, -0.15), (-0.5, 0.2), (-0.2, 0.7), (0.15, 1.0), (0.3, 0.6), (0.5, 0.15)]
    points, faces = plate_mesh([*shape, (0.42, -0.15)], 0.36, 0.1)
    return [(z, y, x) for x, y, z in points], [f[::-1] for f in faces]


def _scale():
    path = [(0, -0.12, -0.25), (0, 0.14, 0.1), (0, 0.2, 0.5), (0, 0.12, 0.95)]
    return blade_mesh(path, [0.36, 0.52, 0.4, 0], 0.3, 0.2, smooth=1)


def _tuft():
    lock, out = [(0, -0.12, -0.1), (0, 0.22, 0.2), (0, 0.4, 0.62), (0, 0.3, 1.1)], []
    for turn, size in ((0, 1.0), (-34, 0.72), (32, 0.78)):
        points, faces = blade_mesh(lock, [0.3, 0.3, 0.2, 0], 0.7, 0.1, smooth=1)
        points = [_turn((x * size, y * size, z * size), (0, turn, 0)) for x, y, z in points]
        out.append((points, faces))
    return _join(out)


def _feather():
    path = [(0, 0, -0.1), (0, 0.03, 0.25), (0, 0.05, 0.6), (0, 0.02, 1.0)]
    return tube_mesh(path, [(0.12, 0.05), (0.42, 0.06), (0.46, 0.05), (0.06, 0.02)], 8, 3)


def _crystal():
    return lathe_mesh([(0, -0.2), (0.36, -0.2), (0.5, 0.62), (0, 1.0)], sides=6)


PIECES = {
    "spike": _spike,
    "shard": _shard,
    "lock": _lock,
    "armor": _armor,
    "plate": _back_plate,
    "scale": _scale,
    "tuft": _tuft,
    "feather": _feather,
    "crystal": _crystal,
}


def _piece(piece):
    if isinstance(piece, str):
        if piece not in PIECES:
            raise ValueError("piece is one of " + ", ".join(PIECES) + ", or a mesh")
        return PIECES[piece]()
    return piece


def _three(size):
    return tuple(size) if isinstance(size, (list, tuple)) else (size,) * 3


def _nearest(points, normals, p):
    number = min(range(len(points)), key=lambda i: math.dist(points[i], p))
    # On the plane of the nearest point: smoother than jumping from point to point.
    n = normals[number]
    return _add(p, n, _dot(_sub(points[number], p), n)), n


def row_mesh(surface, path, piece="spike", count=9, size=0.4, swell=(0.5, 1, 0.5), lean=20,
             up=None, mirror=False, flow=None, vary=0.0, seed=1):  # fmt: skip
    """``count`` pieces along ``path`` on a surface: spines down a back, teeth, a mane, plates,
    feathers. ``surface``: the mesh they stand on, or None with ``up`` for the way they point.
    ``size``: (width, height, length); ``swell``: how it changes from the first to the last;
    ``lean``: degrees towards the end of the path, or towards ``flow``: a direction all pieces
    follow, such as (0, -1, -0.3) for the locks of a ring around a neck. ``vary``: 0 to 1, how
    far size, lean and direction stray."""
    form, size = _piece(piece), _three(size)
    line = _resample(_curve(path, 6), max(count - 1, 1))
    normals = _normals(*surface) if surface else None
    dice = random.Random(seed)
    out = []
    for i, p in enumerate(line[:count]):
        way = flow or _sub(line[min(i + 1, len(line) - 1)], line[max(i - 1, 0)])
        place, normal = _nearest(surface[0], normals, p) if surface else (p, up or (0, 1, 0))
        if vary:
            way = [c + vary * 0.5 * dice.uniform(-1, 1) for c in _unit(way)]
        x, y, z = _frame(normal, way)
        angle = math.radians(lean + vary * 25 * dice.uniform(-1, 1))
        y, z = (
            _add(_add((0, 0, 0), y, math.cos(angle)), z, math.sin(angle)),
            _add(_add((0, 0, 0), z, math.cos(angle)), y, -math.sin(angle)),
        )
        grow = _along([(v, 0, 0) for v in swell], i / float(max(count - 1, 1)))[0]
        grow *= 1 + vary * 0.4 * dice.uniform(-1, 1)
        out.append(_set(form, place, (x, y, z), [s * grow for s in size]))
        if mirror:
            out.append(_flip(out[-1]))
    return _join(out)


def _flip(mesh):
    return [(-x, y, z) for x, y, z in mesh[0]], [f[::-1] for f in mesh[1]]


def cover_mesh(surface, at, radius, piece="scale", gap=0.3, size=0.3, along=(0, -0.3, -1), lean=0,
               vary=0.2, seed=1, mirror=False):  # fmt: skip
    """Pieces all over a region of a surface, laid along ``along``: scales on a back, fur on a
    chest, feathers, crystals, studs. ``gap``: distance between them; smaller at the rim."""
    points, faces = surface
    form, size = _piece(piece), _three(size)
    normals = _normals(points, faces)
    dice = random.Random(seed)
    reach = _three(radius)
    inside = []
    for number, p in enumerate(points):
        far = math.sqrt(sum(((a - b) / r) ** 2 for a, b, r in zip(p, at, reach)))
        if far < 1:
            inside.append((far, number))
    dice.shuffle(inside)
    taken, chosen = defaultdict(list), []
    for far, number in inside:
        p = points[number]
        cell = tuple((math.floor(c / gap)) for c in p)
        near = (
            q
            for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
            for q in taken.get((cell[0] + dx, cell[1] + dy, cell[2] + dz), ())
        )  # fmt: skip
        if all(math.dist(p, q) >= gap for q in near):
            taken[cell].append(p)
            chosen.append((far, number))
    out = []
    for far, number in chosen:
        x, y, z = _frame(normals[number], along)
        angle = math.radians(lean + dice.uniform(-8, 8) * vary)
        y, z = (
            _add(_add((0, 0, 0), y, math.cos(angle)), z, -math.sin(angle)),
            _add(_add((0, 0, 0), z, math.cos(angle)), y, math.sin(angle)),
        )
        grow = (1 - 0.5 * far**3) * dice.uniform(1 - vary, 1 + vary)
        out.append(_set(form, points[number], (x, y, z), [s * grow for s in size]))
        if mirror:
            out.append(_flip(out[-1]))
    if not out:
        raise ValueError("nothing of the surface lies in this region")
    return _join(out)


def band_mesh(surface, at, way, broad=0.3, thick=0.08, rim=0.0, lift=0.01, sides=24, part=(0, 360),
              flare=0.0, taper=0.0, point=0.0, up=None):  # fmt: skip
    """A strap, bracelet, collar or plate that lies around a limb and follows it: ``at``: a place
    inside the limb, ``way``: along it. ``rim``: how much thicker the two borders are, as on
    forged iron. ``part``: only from this to that degree around, 0 is the top, or the front of
    what stands; ``taper``: 0 to 1, how pointed the ends of such a piece are. ``flare``: how far
    the border that ``way`` points to stands off, as on a tile. ``point``: how far, in breadths,
    its middle runs ahead in a V with a ridge, as on the throat of a dragon or on a breastplate.
    See bands_mesh for many."""
    way = _unit(way)
    right = _unit(_cross(up or _top(way), way))
    over = _cross(way, right)
    whole = part[1] - part[0] >= 360
    turns = [math.radians(part[0] + (part[1] - part[0]) * k / (sides if whole else sides - 1))
             for k in range(sides)]  # fmt: skip
    rays = [(math.sin(a), math.cos(a)) for a in turns]
    rings = []
    steps = [-0.5, 0.0, 0.5, *((0.5 + point,) if point else ())]
    for step in steps:
        place = _add(at, way, broad * step)
        loops = _cut_across(*surface, place, way)[2]
        if not loops:  # past the end of the limb
            rings.append(None)
            continue
        _, _, spots, _ = min(loops, key=lambda one: one[0])
        flat = [(_dot(_sub(p, place), right), _dot(_sub(p, place), over)) for p in spots]
        reach = []
        for x, y in rays:
            best = 0.0
            for (ax, ay), (bx, by) in zip(flat, flat[1:] + flat[:1]):
                p, q = ax * y - ay * x, bx * y - by * x
                if (p < 0) != (q < 0):
                    t = p / (p - q)
                    best = max(best, (ax + (bx - ax) * t) * x + (ay + (by - ay) * t) * y)
            reach.append(best)
        rings.append(reach)
    if not any(rings):
        raise ValueError("the band finds no closed limb at this place")
    known = rings[1] or rings[0] or rings[2] or next(r for r in rings if r)
    rings = [r or [0.8 * v for v in known] for r in rings]
    # a plane that also cuts the shoulder below the neck would make a collar that stands off
    rings = [[min(v, m + 0.55 * broad * abs(step)) for v, m in zip(r, rings[1])]
             for step, r in zip(steps, rings)]  # fmt: skip
    # taut: it spans hollows, and it is one straight sleeve
    beside = [(k - 1, (k + 1) % sides) if whole or 0 < k < sides - 1 else (k, k)
              for k in range(sides)]  # fmt: skip
    for _ in range(2):
        rings = [[max(r[k], (r[i] + r[j]) / 2 * 0.995) for k, (i, j) in enumerate(beside)]
                 for r in rings]  # fmt: skip
    outer, under = thick * (1 + rim), (0.5, -thick * 0.5)
    half = [(0.44, outer), (0.5, outer * 0.75), under]
    if rim:
        half[:0] = [(0.28, thick), (0.34, outer)]
    cut = [*((-t, high) for t, high in half[::-1]), *half]
    sections = []
    for k, (x, y) in enumerate(rays):
        first, last = rings[0][k], rings[2][k]
        first, last = (max(v, 2 * rings[1][k] - w) for v, w in ((first, last), (last, first)))
        side = 0.0 if whole else abs(2 * k / (sides - 1) - 1)
        end, ahead = side**3, point * (1 - side)
        if ahead:  # there it lies on another place of the limb
            begin = min(ahead + 0.5, 1.0) if ahead > 0 else 0.5
            first = first + (last - first) * (begin - 0.5)
            last += (rings[3][k] - last) * ahead / point
        far = 1 - 0.7 * taper * end
        sections.append([])
        for t, high in cut:
            t = 0.5 - (0.5 - t) * (1 - taper * end) if taper else t
            r = first + (last - first) * (t + 0.5) + lift + high * far + flare * (t + 0.5) * far
            r += 0.9 * thick * (1 - side) * (t + 0.5) if point and high > 0 else 0.0
            p = _add(_add(at, way, (t + ahead) * broad), right, x * r)
            sections[-1].append(_add(p, over, y * r))
    return loft_mesh(sections, closed=whole)


def _top(way):
    return (0, 0, 1) if abs(way[1]) > 0.8 else (0, 1, 0)


def bands_mesh(surface, path, count=6, lap=1.35, swell=(1,), **more):
    """Plates that lie over each other along a limb and follow it: the scales of a belly from
    throat to hips (part=(120, 240), taper=1), the lames of armour over a shoulder or a shin.
    ``path``: inside the limb; each plate covers the start of the next. ``swell``: how broad they
    are from first to last. The rest as in band_mesh."""
    line = _resample(_curve([tuple(p) for p in path], 8), count * 2)
    step = sum(math.dist(p, q) for p, q in zip(line, line[1:])) / count
    more = {"thick": step * 0.14, "flare": step * 0.16, "lift": 0.0, **more}
    ways = [_unit(_sub(line[2 * i + 2], line[2 * i])) for i in range(count)]
    flat = min(range(count), key=lambda i: abs(ways[i][1]))
    ups = {flat: _top(ways[flat])}  # and carried on from there: a neck that rises keeps its back
    for i in [*range(flat - 1, -1, -1), *range(flat + 1, count)]:
        before = ups[i + 1 if i < flat else i - 1]
        ups[i] = _unit(_add(before, ways[i], -_dot(before, ways[i])))
    out = []
    for i, way in enumerate(ways):
        grow = _along([(v, 0, 0) for v in swell], i / max(count - 1, 1))[0]
        out.append(band_mesh(surface, line[2 * i + 1], way, broad=step * lap * grow, up=ups[i],
                             **more))  # fmt: skip
    return _join(out)


def outline_mesh(meshes, width=0.03):
    """The dark line around drawn figures, as geometry: a copy that is ``width`` larger and
    turned inside out. Where back faces are not drawn, as on a MeshPart of Roblox, only its far
    side is seen, as a line around the model and in front of what lies behind it."""
    points, faces = _join([(list(m[0]), m[1]) for m in meshes])
    same = defaultdict(lambda: ((0.0, 0.0, 0.0), 1e-9))
    keys = [tuple(round(c, 4) for c in p) for p in points]
    for face in faces:
        n = _unit(_face_normal(points, face))
        for before, v, after in zip(face[-1:] + face[:-1], face, face[1:] + face[:1]):
            one, two = (_unit(_sub(points[w], points[v])) for w in (before, after))
            angle = math.acos(max(-1.0, min(1.0, _dot(one, two))))
            total, angles = same[keys[v]]
            same[keys[v]] = _add(total, n, angle), angles + angle
    out = []
    for p, k in zip(points, keys):  # farther out at a corner, so that the line stays as wide
        total, angles = same[k]
        far = max(0.45, math.sqrt(_dot(total, total)) / angles)
        out.append(_add(p, _unit(total), width / far))
    return out, [f[::-1] for f in faces]


def _shingle(place, axes, size, dice=None):
    """A flat block that lies under the one before it: full where it stands out, nothing where
    nobody sees it. Eight triangles instead of twelve."""
    points, _ = _block(place, axes, size)
    return points[2:], [[2, 3, 5, 4], [0, 1, 3, 2], [0, 4, 5, 1], [2, 4, 0], [1, 5, 3]]


def _block(place, axes, size, dice=None):
    """A plain box of six faces: ``axes`` to its side, out of the surface and along."""
    x, y, z = axes
    if _dot(_cross(x, y), z) < 0:  # a mirrored box would be inside out
        x = tuple(-c for c in x)
    a, b, c = (v / 2 for v in size)
    points = []
    for k in (-1, 1):
        for j in (-1, 1):
            for i in (-1, 1):
                points.append(_add(_add(_add(place, x, i * a), y, j * b), z, k * c))
    return points, [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2],
                    [1, 3, 7, 5]]  # fmt: skip


def _lock(place, axes, size, dice):
    """A pointed lock of hair: a keel under a ridge, widest near its root, the tip bent aside."""
    x, y, z = axes
    if _dot(_cross(x, y), z) < 0:
        x = tuple(-c for c in x)
    wide, thick, long = size
    aside, points = dice.uniform(-0.22, 0.22) * long, [_add(place, z, -0.5 * long)]
    for t, w in ((0.3, 1.0), (0.7, 0.58)):
        middle = _add(_add(place, z, (t - 0.5) * long), x, aside * t * t)
        middle = _add(middle, y, 0.1 * long * t * t)
        for i, j in ((-0.5, -0.1), (0.5, -0.1), (0, 0.6)):
            points.append(_add(_add(middle, x, i * w * wide), y, j * w * thick))
    points.append(_add(_add(_add(place, z, long / 2), x, aside), y, 0.1 * long))
    faces = []
    for a, b in ((1, 2), (2, 3), (3, 1)):
        faces += [[0, b, a], [a, b, b + 3, a + 3], [a + 3, b + 3, 7]]
    return points, faces


def fur_mesh(sections, lock=(0.3, 0.14, 0.7), lap=1.7, tilt=14, vary=0.45, **more):
    """Fur, hair or feathers as pointed locks that lie over each other, row over row, around a
    body, a neck, a limb or a tail and point to the end of ``sections``: the coat of a stylised
    animal. ``lock``: (width, thickness, length of a row); ``tilt``: how far the tips stand off;
    ``part`` as in bricks_mesh, for a mane or the back of a leg only. Give the sections of the
    limb below, a little smaller. 12 triangles a lock."""
    return bricks_mesh(sections, lock, lap, tilt, vary, piece=_lock, **more)


def bricks_mesh(sections, brick=(0.3, 0.1, 0.36), lap=1.25, tilt=9, vary=0.3, outline=None, up=None,
                seed=1, smooth=6, part=(0, 360), piece=None):  # fmt: skip
    """A body laid out of flat blocks, row over row like scales or shingles: fish, dragons,
    cloaks, trunks, towers. ``sections``: (place, half width, half height) as in form_mesh, laid
    along a soft curve. ``brick``: (width, thickness, length) of one; ``lap``: how far each lies
    over the next row; ``tilt``: degrees its end stands off; ``vary``: how uneven they lie;
    ``part``: only from this to that degree around, 0 is the top (an open cloak: (40, 320))."""
    places = _curve([tuple(s[0]) for s in sections], smooth)
    sizes = _curve([(s[1], s[2] if len(s) > 2 else s[1], 0.0) for s in sections], smooth)
    wide, thick, long = brick
    count = max(2, round(sum(math.dist(a, b) for a, b in zip(places, places[1:])) / long))
    marks = _resample([(i, 0, 0) for i in range(len(places))], len(places) - 1)
    far = [0.0]
    for a, b in zip(places, places[1:]):
        far.append(far[-1] + math.dist(a, b))
    dice, out = random.Random(seed), []
    turned = piece is None and tilt < 0  # the other end stands out
    piece = piece or (_shingle if abs(tilt) >= 4 else _block)
    shape = outline or [(math.sin(a * math.pi / 12), math.cos(a * math.pi / 12)) for a in range(24)]
    if outline and outline[-1][0] == 0 and len(outline) > 2:  # only the right half was given
        shape = [*outline, *((-x, y) for x, y in reversed(outline[1:-1]))]
    if up is None:
        up = (0, 0, 1) if abs(_unit(_sub(places[-1], places[0]))[1]) > 0.8 else (0, 1, 0)
    for number in range(count):
        want, i = far[-1] * (number + 0.5) / count, 0
        while i < len(far) - 2 and far[i + 1] < want:
            i += 1
        t = i + (want - far[i]) / ((far[i + 1] - far[i]) or 1e-9)
        t = t / (len(marks) - 1)
        centre = _along(places, t)
        way = _unit(_sub(_along(places, min(1, t + 0.02)), _along(places, max(0, t - 0.02))))
        half = _along(sizes, t)
        up = _unit(_add(up, way, -_dot(up, way)))
        side = _cross(up, way)
        ring = [_add(_add(centre, side, x * half[0]), up, y * half[1]) for x, y in shape]
        first, last = (round(p / 360 * len(ring)) for p in part)
        whole = last - first >= len(ring)
        ring = [ring[k % len(ring)] for k in range(first, last + 1)]
        around = sum(math.dist(a, b) for a, b in zip(ring, ring[1:]))
        many = max(3, round(around / wide))
        line = _resample(ring, many * 2)
        for k in range(many):
            at = 2 * k + 1
            if whole and number % 2:
                at = (at + 1) % (2 * many)
            p, before, after = line[at], line[max(at - 1, 0)], line[min(at + 1, 2 * many)]
            if whole and at == 0:
                before = line[2 * many - 1]
            tangent = _unit(_sub(after, before))
            out_way = _cross(way, tangent)
            if _dot(out_way, _sub(p, centre)) < 0:
                out_way = tuple(-c for c in out_way)
            y, z = _unit(out_way), way
            angle = math.radians(-tilt * (1 + vary * dice.uniform(-1, 1)))
            y, z = (
                _add(tuple(c * math.cos(angle) for c in y), z, math.sin(angle)),
                _add(tuple(c * math.cos(angle) for c in z), y, -math.sin(angle)),
            )
            lift = thick * vary * dice.uniform(-0.6, 1.0)
            size = (
                around / many * (1.04 + 0.1 * vary * dice.uniform(-1, 1)),
                thick * (1 + vary * dice.uniform(-0.3, 0.6)),
                far[-1] / count * lap * (1 + vary * dice.uniform(-0.2, 0.25)),
            )
            z = tuple(-c for c in z) if turned else z
            out.append(piece(_add(p, y, lift), (_cross(y, z), y, z), size, dice))
    return _join(out)


def fan_mesh(at, way, side, length, spread=90, count=12, bar=(0.12, 0.08), uneven=0.15, seed=1,
             split=1, sweep=0.0):  # fmt: skip
    """Flat bars that spread from one root: tail and side fins, feathers, a crest, rays.
    ``way``: the middle of the fan; ``side``: the direction it opens to; ``split``: pieces a bar
    is made of, so that its tips can have another colour; ``sweep``: bends the ends back."""
    way, side = _unit(way), _unit(side)
    side = _unit(_add(side, way, -_dot(side, way)))
    face, dice, out = _cross(way, side), random.Random(seed), []
    for i in range(count):
        share = i / max(count - 1, 1) * 2 - 1
        angle = math.radians(spread / 2 * share)
        go = _add(tuple(c * math.cos(angle) for c in way), side, math.sin(angle))
        far = length * (1 - 0.28 * share * share) * (1 + uneven * dice.uniform(-1, 1))
        start = tuple(at)
        for k in range(split):
            step = _unit(_add(go, face, sweep * (k + 0.5) / split))
            long = far / split
            across = _cross(face, step)
            size = (bar[0] * (0.55 + 0.75 * (k + 0.5) / split), bar[1], long * 1.03)
            middle = _add(_add(start, step, long / 2), face, bar[1] * 0.3 * (i % 2))
            out.append(_block(middle, (_unit(across), _cross(step, _unit(across)), step), size))
            start = _add(start, step, long)
    return _join(out)


def chain_mesh(path, link=0.22, bar=0.05):
    """Links along a path, every second one turned: chains, cables with joints."""
    line = _curve([tuple(p) for p in path], 8)
    long = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    line, out = _resample(line, max(2, round(long / (link * 0.72)))), []
    for number, (a, b) in enumerate(zip(line, line[1:])):
        x, y, z = _frame((0, 1, 0) if abs(_unit(_sub(b, a))[1]) < 0.9 else (1, 0, 0), _sub(b, a))
        if number % 2:
            x, y = y, tuple(-c for c in x)
        middle = _along([a, b], 0.5)
        for sign in (-1, 1):
            out.append(_block(_add(middle, x, sign * link * 0.28), (x, y, z), (bar, bar, link)))
            end = _add(middle, z, sign * (link / 2 - bar / 2))
            out.append(_block(end, (x, y, z), (link * 0.56 - bar, bar, bar)))
    return _join(out)


# --- effect meshes: open, with texture coordinates that run with the movement ------------


def _ribbon(rows, along=1.0, closed=False):
    """(points, faces, uvs) over rows of points: u goes along the rows, v across them.
    ``closed``: the last row runs on into the first."""
    count, wide = len(rows), len(rows[0])
    steps = count if closed else count - 1
    points = [tuple(p) for row in rows for p in row]
    faces, uvs = [], []
    for i in range(steps):
        for j in range(wide - 1):
            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            faces.append([a % count * wide + b for a, b in corners])
            uvs.append([(a / float(steps) * along, b / (wide - 1.0)) for a, b in corners])
    return points, faces, uvs


def shell_mesh(profile, sides=32, smooth=0, tile=1, twist=0.0):
    """An open turned surface from (radius, height) points: dome, cone, funnel, beam, column of
    light, ground wave. u runs around it (``tile`` times), v from the first point to the last;
    ``twist`` winds it by degrees."""
    line = _curve(profile, smooth)
    rows = []
    for k in range(sides):
        row = []
        for i, (radius, height) in enumerate(line):
            angle = 2 * math.pi * k / sides + math.radians(twist) * i / (len(line) - 1.0)
            row.append((math.cos(angle) * radius, height, -math.sin(angle) * radius))
        rows.append(row)
    return _ribbon(rows, tile, closed=True)


def ring_mesh(inner, outer, height=0.0, sides=40, steps=4, tile=1):
    """A flat or rising ring on the ground: shock wave, magic circle, ripple. v: inner to outer."""
    line = []
    for i in range(steps + 1):
        t = i / float(steps)
        line.append((inner + (outer - inner) * t, height * math.sin(math.pi * t)))
    return shell_mesh(line, sides, tile=tile)


def slash_mesh(radius=2.0, width=0.7, sweep=200.0, lift=0.0, steps=28, across=4, bow=0.0):
    """The sickle a blade leaves in the air, flat about the y axis: pointed at both ends, widest
    after the middle. u from tail to head, v from the inner edge to the sharp outer one.
    ``lift``: how much it climbs; ``bow``: how far it is domed."""
    rows = []
    for i in range(steps + 1):
        t = i / float(steps)
        angle = math.radians(sweep) * (t - 0.5)
        wide = width * math.sin(math.pi * t**1.35) ** 0.8
        row = []
        for j in range(across + 1):
            s = j / float(across)
            r = radius - wide * (1 - s)
            y = lift * (t - 0.5) + bow * math.sin(math.pi * s) * wide
            row.append((math.sin(angle) * r, y, math.cos(angle) * r))
        rows.append(row)
    return _ribbon(rows)


def ribbon_mesh(path, widths, up=(0, 1, 0), smooth=6, twist=0.0, across=2, tile=1):
    """A band along a path: trails, whirls (with ``coil``), lightning, energy that flows. u runs
    along it, v across."""
    if not isinstance(widths, (list, tuple)):
        widths = [widths] * len(path)
    line = _curve([(*p, w) for p, w in zip(path, widths)], smooth)
    rows, before = [], None
    for i, p in enumerate(line):
        way = _unit(_sub(line[min(i + 1, len(line) - 1)][:3], line[max(i - 1, 0)][:3]))
        side = _cross(up, way)
        if _dot(side, side) < 1e-3:  # it runs along ``up``: goes on as it was
            side = _cross(way, _cross(before or (1, 0, 0), way))
        side = _unit(side)
        if before and _dot(side, before) < 0:
            side = _add((0, 0, 0), side, -1)
        before = side
        angle = math.radians(twist) * i / (len(line) - 1.0)
        side = _add(_add((0, 0, 0), side, math.cos(angle)), _cross(way, side), math.sin(angle))
        rows.append(
            [_add(p[:3], side, p[3] * (j / float(across) - 0.5)) for j in range(across + 1)]
        )
    return _ribbon(rows, along=tile)


def burst_mesh(count=14, length=2.0, width=0.25, spread=180.0, vary=0.5, hole=0.15, seed=1):
    """Needles of light from the middle: impact, flash, crown. Two crossed blades each, so that
    they show from every side; ``spread``: 180 all around, 90 upwards only, 20 a jet along +y.
    u from the middle to the tip, v across."""
    dice = random.Random(seed)
    points, faces, uvs = [], [], []
    for i in range(count):
        # Even over the ball, by the golden angle, then a little off.
        high = 1 - (1 - math.cos(math.radians(min(spread, 180)))) * (i + 0.5) / count
        flat, angle = math.sqrt(max(0.0, 1 - high * high)), 2.399963 * i + dice.uniform(-0.3, 0.3)
        way = _unit((math.cos(angle) * flat, high, math.sin(angle) * flat))
        long = length * dice.uniform(1 - vary, 1)
        side, _, over = _frame(way, (0.3, 0.2, 1))
        for blade in (side, over):
            near, far = _add((0, 0, 0), way, long * hole), _add((0, 0, 0), way, long)
            waist = _add((0, 0, 0), way, long * (hole + 0.25))
            start = len(points)
            points += [near, _add(waist, blade, width / 2), far, _add(waist, blade, -width / 2)]
            faces.append([start, start + 1, start + 2, start + 3])
            uvs.append([(0.0, 0.5), (0.35, 1.0), (1.0, 0.5), (0.35, 0.0)])
    return points, faces, uvs


# --- texture coordinates ---------------------------------------------------------------

_SIDES = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]


def _face_normal(points, face):
    n = (0.0, 0.0, 0.0)
    for a, b in zip(face[1:], face[2:]):
        n = _add(n, _cross(_sub(points[a], points[face[0]]), _sub(points[b], points[face[0]])))
    return n


def _over_each_other(one, two):
    """Whether two flat convex faces share more than a border."""
    for shape in (one, two):
        for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1]):
            x, y = by - ay, ax - bx
            p, q = [x * u + y * v for u, v in one], [x * u + y * v for u, v in two]
            low, high = max(min(p), min(q)), min(max(p), max(q))
            if high - low <= 1e-3 * (max(*p, *q) - min(*p, *q)):
                return False
    return True


def _charts(points, faces):
    """Groups of joined faces that look the same way and do not lie over each other, each with
    its axes: ([face numbers], right, over)."""
    normals = [_unit(_face_normal(points, f)) for f in faces]
    beside = defaultdict(list)
    for number, face in enumerate(faces):
        for a, b in zip(face, [*face[1:], face[0]]):
            beside[(min(a, b), max(a, b))].append(number)
    near = [[] for _ in faces]
    for pair in beside.values():
        for a in pair:
            near[a] += [b for b in pair if b != a]
    side = [max(range(6), key=lambda k: _dot(n, _SIDES[k])) for n in normals]
    for _ in range(3):  # a few faces of another side inside a region join the region
        for number, others in enumerate(near):
            votes = defaultdict(int)
            for other in others:
                votes[side[other]] += 1
            if votes:
                best = max(votes, key=votes.get)
                if votes[best] > votes[side[number]] and _dot(normals[number], _SIDES[best]) > 0.4:
                    side[number] = best
    done, charts = [False] * len(faces), []
    area = sum(math.sqrt(_dot(n, n)) for n in (_face_normal(points, f) for f in faces)) / 2
    cell = max(1.5 * math.sqrt(area / max(len(faces), 1)), 1e-6)
    for first in range(len(faces)):
        if done[first]:
            continue
        way = side[first]
        out = _SIDES[way]
        right = (0, 0, -out[0]) if out[0] else (1, 0, 0) if out[1] else (out[2], 0, 0)
        over = _cross(out, right)
        filled = defaultdict(list)
        chart, queue = [], [first]
        done[first] = True
        while queue:
            number = queue.pop()
            face = faces[number]
            flat = [(_dot(points[v], right), _dot(points[v], over)) for v in face]
            us, vs = zip(*flat)
            cells = [
                (i, j)
                for i in range(math.floor(min(us) / cell), math.floor(max(us) / cell) + 1)
                for j in range(math.floor(min(vs) / cell), math.floor(max(vs) / cell) + 1)
            ]
            others = {f: p for key in cells for f, p in filled[key]}
            if any(len(set(face) & set(faces[f])) < 2 and _over_each_other(flat, p)
                   for f, p in others.items()):  # fmt: skip
                done[number] = False  # it would lie over a part that is already there
                continue
            for key in cells:
                filled[key].append((number, flat))
            chart.append(number)
            for other in near[number]:
                if not done[other] and side[other] == way:
                    done[other] = True
                    queue.append(other)
        charts.append((chart, right, over))
    return charts


def unwrap(meshes, padding=0.006):
    """Texture coordinates for several meshes on one square, all at the same scale: for each
    mesh a list of corners for each face."""
    return _layout(meshes, padding)[0]


def _filled(shapes, wide, tall, grain):
    """The squares of a grid that a chart touches, a whole number of bits for each row, with a
    square of air to the right and above."""
    rows = [0] * (int(tall / grain) + 2)
    for flat in shapes:
        lows = [min(p[i] for p in flat) for i in (0, 1)]
        for row in range(int(lows[1] / grain), int(max(p[1] for p in flat) / grain) + 1):
            low, high, left, right = row * grain, (row + 1) * grain, 1e18, -1e18
            for (ax, ay), (bx, by) in zip(flat, flat[1:] + flat[:1]):
                if (ay < low and by < low) or (ay > high and by > high):
                    continue
                for y in (max(low, min(high, ay)), max(low, min(high, by))):
                    x = ax + (bx - ax) * ((y - ay) / (by - ay)) if by != ay else ax
                    left, right = min(left, x, *((bx,) if by == ay else ())), max(
                        right, x, *((bx,) if by == ay else ()))  # fmt: skip
            if right >= left:
                bits = (1 << (int(right / grain) + 2)) - (1 << int(left / grain))
                rows[row] |= bits
                rows[row + 1] |= bits
    return rows


def _spots(shape, side):
    """Where charts, given as rows of bits, find room on a square of ``side``: the largest
    first, each as low and as far left as it goes. None if they do not all fit."""
    taken, whole, out, first = [0] * side, (1 << side) - 1, [], {}
    for rows in shape:
        wide = max(r.bit_length() for r in rows)
        if wide > side or len(rows) > side:
            return None
        runs = []  # each row of the chart as runs of bits: (row, first, length)
        for y, row in enumerate(rows):
            x = 0
            while row >> x:
                x += (row >> x & -(row >> x)).bit_length() - 1
                long = ((row >> x) + 1 & -((row >> x) + 1)).bit_length() - 1
                runs.append((y, x, long))
                x += long
        runs.sort(key=lambda r: -r[2])
        size, found = (wide, len(rows)), None
        for y in range(first.get(size, 0), side - len(rows) + 1):
            free = whole >> (wide - 1)  # the places from which it does not reach over the rim
            for up, x, long in runs:
                line = taken[y + up] >> x
                step = 1
                while step < long:  # every bit spreads over the length of the run
                    line |= line >> min(step, long - step)
                    step *= 2
                free &= ~line
                if not free:
                    break
            if free:
                found = ((free & -free).bit_length() - 1, y)
                break
        if not found:
            return None
        first[size] = max(first.get(size, 0), found[1] - len(rows))
        for up, row in enumerate(rows):
            taken[found[1] + up] |= row << found[0]
        out.append(found)
    return out


def _layout(meshes, padding=0.006, scales=None):
    """The corners of ``unwrap``, and its charts: (mesh, face numbers, u, v), where u and v are
    (x, y, z, 1) weights that take a place in space to the picture. ``scales``: how much more of
    the picture each mesh gets than its size asks for."""
    pieces = []  # width, height, mesh, {vertex: (u, v)}, faces
    for number, (points, faces, *_) in enumerate(meshes):
        more = scales[number] if scales else 1.0
        for chart, right, over in _charts(points, faces):
            right, over = (tuple(more * c for c in way) for way in (right, over))
            flat = {}
            for f in chart:
                for v in faces[f]:
                    flat[v] = (_dot(points[v], right), _dot(points[v], over))
            low = [min(p[i] for p in flat.values()) for i in (0, 1)]
            high = [max(p[i] for p in flat.values()) for i in (0, 1)]
            wide, tall = high[0] - low[0], high[1] - low[1]
            turn = tall > wide
            flat = {
                v: (high[1] - q, p - low[0]) if turn else (p - low[0], q - low[1])
                for v, (p, q) in flat.items()
            }
            back = tuple(-c for c in over)
            ways = ((*back, high[1]), (*right, -low[0])) if turn else (
                (*right, -low[0]), (*over, -low[1]))  # fmt: skip
            pieces.append((*((tall, wide) if turn else (wide, tall)), number, flat, chart, ways))
    pieces.sort(key=lambda p: (-p[1], -p[0]))
    area = sum(p[0] * p[1] for p in pieces)
    side = max(math.sqrt(area) * 0.72, max(p[0] for p in pieces) * 1.01, 1e-6)
    cells = max(32, min(int(1 / padding), 256))
    while True:
        grain = side / cells
        shapes = [_filled([[flat[v] for v in meshes[number][1][f]] for f in chart], w, t, grain)
                  for w, t, number, flat, chart, _ in pieces]  # fmt: skip
        places = _spots(shapes, cells)
        if places:
            break
        side *= 1.035
    out, charts = [[None] * len(faces) for _, faces, *_ in meshes], []
    for (_, _, number, flat, chart, ways), at in zip(pieces, places):
        faces, at = meshes[number][1], [(c + 0.5) * grain for c in at]
        for f in chart:
            out[number][f] = [tuple((c + o) / side for c, o in zip(flat[v], at)) for v in faces[f]]
        ways = [tuple(c / side for c in (*way[:3], way[3] + o)) for way, o in zip(ways, at)]
        charts.append((number, chart, *ways))
    return out, charts


# --- one skin, many moving parts ----------------------------------------------------------


def _cut_across(points, faces, place, way):
    """A plane through a mesh: how far each point is from it, the edges it cuts with their faces,
    and its closed lines: (distance from the place, edges, places on them, middle)."""
    way = _unit(way)
    size = max(max(p[i] for p in points) - min(p[i] for p in points) for i in range(3))
    flat = [_dot(_sub(p, place), way) for p in points]
    flat = [d if abs(d) > 1e-5 * size else 1e-5 * size for d in flat]
    sides, loops = defaultdict(list), []
    for number, face in enumerate(faces):
        for a, b in zip(face, face[1:] + face[:1]):
            if (flat[a] < 0) != (flat[b] < 0):
                sides[min(a, b), max(a, b)].append(number)
    crossed, seen = defaultdict(list), set()
    for edge, some in sides.items():
        for f in some:
            crossed[f].append(edge)
    for first in sides:
        loop, edge, face = [], first, None
        while edge not in seen:  # around the skin, from face to face
            seen.add(edge)
            loop.append(edge)
            face = next((f for f in sides[edge] if f != face), None)
            if face is None or len(crossed[face]) != 2:
                loop = []
                break
            edge = next(e for e in crossed[face] if e != edge)
        if len(loop) > 2:
            spots = []
            for a, b in loop:
                t = flat[a] / (flat[a] - flat[b])
                spots.append(_add(points[a], _sub(points[b], points[a]), t))
            middle = tuple(sum(c) / len(spots) for c in zip(*spots))
            loops.append((math.dist(middle, place), loop, spots, middle))
    return flat, sides, loops


def split_mesh(points, faces, cuts):
    """A closed skin in pieces that turn about their joints. ``cuts``: {name: (place, way)}: at the
    place the skin is cut across, and what lies on the side ``way`` points to is a piece of its
    own. It reaches into what holds it, so that no gap opens when it turns. Returns one mesh of
    triangles with all pieces, for each face the name of its piece (None: what stays), and
    {name: the piece that holds it}."""
    points, faces = list(points), [list(f) for f in faces]
    label, lids = [None] * len(faces), {}
    for name, (place, way) in cuts.items():
        way, flat, sides, loops = _unit(way), *_cut_across(points, faces, place, way)
        if not loops:
            raise ValueError(f"the skin has no closed cut at the joint {name}")
        _, loop, spots, middle = min(loops, key=lambda one: one[0])
        near, far = {}, {}  # the points of the cut, once for each side
        for edge, p in zip(loop, spots):
            near[edge], far[edge] = len(points), len(points) + 1
            points += [p, p]
        cut = {f for edge in loop for f in sides[edge]}
        holder = label[next(iter(cut))]
        out, marks, beyond = [], [], []
        for number, face in enumerate(faces):
            if number not in cut:
                out.append(face)
                marks.append(label[number])
                continue
            here, there = [], []
            for a, b in zip(face, face[1:] + face[:1]):
                (there if flat[a] > 0 else here).append(a)
                edge = (min(a, b), max(a, b))
                if edge in near:
                    here.append(near[edge])
                    there.append(far[edge])
            beyond.append(len(out) + 1)
            out += [here, there]
            marks += [label[number]] * 2
        beside, left = defaultdict(list), list(beyond)
        for number, face in enumerate(out):
            for v in face:
                beside[v].append(number)
        while left:  # all that hangs on the far side
            number = left.pop()
            if marks[number] != name:
                marks[number] = name
                left += [f for v in out[number] for f in beside[v] if marks[f] != name]
        if any(marks[number - 1] == name for number in beyond):
            raise ValueError(f"the cut at the joint {name} does not part the skin")
        wide = sum(math.dist(p, middle) for p in spots) / len(spots)
        turned = sum(_dot(_cross(_sub(p, middle), _sub(q, middle)), way)
                     for p, q in zip(spots, spots[1:] + spots[:1])) > 0  # fmt: skip
        lids[name] = len(points)
        points.append(middle)
        ring = [near[e] for e in loop]
        for v, w in zip(ring, ring[1:] + ring[:1]):
            out.append([v, w, lids[name]] if turned else [w, v, lids[name]])
            marks.append(holder)
        ring, tip = [far[e] for e in loop], len(points)
        points.append(_add(middle, way, -0.8 * wide))
        for v, w in zip(ring, ring[1:] + ring[:1]):
            out.append([w, v, tip] if turned else [v, w, tip])
            marks.append(name)
        faces, label = out, marks
    of = {v: mark for face, mark in zip(faces, label) for v in face}
    three = [((f[0], f[i], f[i + 1]), mark) for f, mark in zip(faces, label)
             for i in range(1, len(f) - 1)]  # fmt: skip
    faces, label = [list(f) for f, _ in three], [mark for _, mark in three]
    return (points, faces), label, {name: of[lid] for name, lid in lids.items()}


# --- fewer triangles --------------------------------------------------------------------


def _shells(points, faces):
    """The separate pieces of a mesh, as lists of face numbers."""
    out = defaultdict(list)
    for number, piece in enumerate(_pieces_of(points, faces)):
        out[piece].append(number)
    return list(out.values())


def _closed(faces):
    sides = defaultdict(int)
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            sides[(a, b) if a < b else (b, a)] += 1
    return all(times == 2 for times in sides.values())


def _cover(points, faces, box):
    """p -> how deep it lies in this closed piece, 0 outside. Three rays must agree; the depth is
    never more than the true one where the cover is flat."""
    cell = max(max(b - a for a, b in box) / max(1.0, min(24.0, math.sqrt(len(faces)) / 2)), 1e-9)
    grids = []
    for axis in range(3):
        i, j = (axis + 1) % 3, (axis + 2) % 3
        grid = defaultdict(list)
        for face in faces:
            a = points[face[0]]
            for b, c in zip(face[1:], face[2:]):
                b, c = points[b], points[c]
                area = (b[i] - a[i]) * (c[j] - a[j]) - (c[i] - a[i]) * (b[j] - a[j])
                if abs(area) < 1e-14:
                    continue
                one = (a[i], a[j], a[axis], b[i] - a[i], b[j] - a[j], b[axis] - a[axis],
                       c[i] - a[i], c[j] - a[j], c[axis] - a[axis], area)  # fmt: skip
                us, vs = (a[i], b[i], c[i]), (a[j], b[j], c[j])
                for u in range(math.floor(min(us) / cell), math.floor(max(us) / cell) + 1):
                    for v in range(math.floor(min(vs) / cell), math.floor(max(vs) / cell) + 1):
                        grid[(u, v)].append(one)
        grids.append((axis, i, j, grid))

    def at(p):
        for (low, high), c in zip(box, p):
            if not low < c < high:
                return 0.0
        deep = 1e9
        for axis, i, j, grid in grids:
            x, y, z = p[i] + 1.7e-6, p[j] + 1.3e-6, p[axis]
            above = below = 0
            for ax, ay, az, bx, by, bz, cx, cy, cz, area in grid.get(
                (math.floor(x / cell), math.floor(y / cell)), ()
            ):
                v = ((x - ax) * cy - cx * (y - ay)) / area
                w = (bx * (y - ay) - (x - ax) * by) / area
                if v < 0 or w < 0 or v + w > 1:
                    continue
                far = az + bz * v + cz * w - z
                if far > 0:
                    above += 1
                else:
                    below += 1
                    far = -far
                deep = far if far < deep else deep
            if not above % 2 or not below % 2:
                return 0.0
        return deep / 1.7321

    return at


def buried(meshes):
    """For every mesh how deep each of its points lies inside the closed pieces of the others or
    of its own (0: in sight)."""
    pieces = []
    for number, (points, faces, *_) in enumerate(meshes):
        for shell in _shells(points, faces):
            some = [faces[f] for f in shell]
            used = {v for f in some for v in f}
            box = [(min(points[v][i] for v in used), max(points[v][i] for v in used))
                   for i in range(3)]  # fmt: skip
            pieces.append((number, some, used, box))
    out = [[0.0] * len(m[0]) for m in meshes]
    order = sorted(range(len(pieces)), key=lambda k: pieces[k][3][0][0])
    starts = [pieces[k][3][0][0] for k in order]
    for one, (number, faces, _, box) in enumerate(pieces):
        if len(faces) < 4 or not _closed(faces):
            continue
        at = None
        for k in order[: bisect.bisect_left(starts, box[0][1])]:
            other, _, used, theirs = pieces[k]
            if k == one or any(a >= d or b <= c for (a, b), (c, d) in zip(box, theirs)):
                continue
            at = at or _cover(meshes[number][0], faces, box)
            deep, points = out[other], meshes[other][0]
            for v in used:
                deep[v] = max(deep[v], at(points[v]))
    return out


def _triangles(points, faces, corners):
    """Triangles with the corners they came with; the shorter way across a quad. Points of an
    edge without length become one."""
    one, tiny = {}, 1e-5 * max(max(c) - min(c) for c in zip(*points))
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            if a != b and math.dist(points[a], points[b]) < tiny:
                while a in one:
                    a = one[a]
                while b in one:
                    b = one[b]
                if a != b:
                    one[max(a, b)] = min(a, b)
    out, marks = [], []
    for number, face in enumerate(faces):
        while any(v in one for v in face):
            face = [one.get(v, v) for v in face]
        mark = corners[number] if corners else [()] * len(face)
        order = range(len(face))
        if len(face) == 4:
            a, b, c, d = (points[v] for v in face)
            if math.dist(b, d) < math.dist(a, c) * 0.9999:
                order = (1, 2, 3, 0)
        first = order[0]
        for i, j in zip(order[1:], order[2:]):
            three = [face[first], face[i], face[j]]
            if len(set(three)) == 3:
                out.append(three)
                marks.append([mark[first], mark[i], mark[j]])
    return out, marks


def _half(points, faces, corners, loose):
    """The half at x >= 0 of a mesh that is its own mirror image, cut along the middle, with the
    corners of both sides; None for any other mesh."""
    size = max(max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)) or 1.0
    fine = size * 2e-5
    points = [(0.0 if abs(p[0]) < fine else p[0], p[1], p[2]) for p in points]
    if min(p[0] for p in points) >= 0 or max(p[0] for p in points) <= 0:
        return None
    spots = {tuple(round(c / fine / 4) for c in p): i for i, p in enumerate(points)}
    twin = []
    for x, y, z in points:
        key = tuple(round(c / fine / 4) for c in (-x, y, z))
        other = spots.get(key)
        if other is None:  # just over the border of a step
            other = next((spots[k] for k in ((key[0] + i, key[1] + j, key[2] + k)
                          for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1))
                          if k in spots), None)  # fmt: skip
        if other is None:
            return None
        twin.append(other)
    both = corners
    if corners:
        known = {frozenset(f): i for i, f in enumerate(faces)}
        both = []
        for face, marks in zip(faces, corners):
            other = known.get(frozenset(twin[v] for v in face))
            if other is None:
                return None
            there = dict(zip(faces[other], corners[other]))
            both.append([(*m, *there[twin[v]]) for v, m in zip(face, marks)])
    points, spare, cuts = list(points), list(loose), {}
    out, marks = [], []
    for face, mark in zip(*_triangles(points, faces, both)):
        xs = [points[v][0] for v in face]
        if max(xs) <= 0:
            if min(xs) == 0:
                return None  # a wall in the middle
            continue
        if min(xs) >= 0:
            out.append(face)
            marks.append(mark)
            continue
        ring, own = [], []
        for i in range(3):
            a, b, m, n = face[i], face[(i + 1) % 3], mark[i], mark[(i + 1) % 3]
            if points[a][0] >= 0:
                ring.append(a)
                own.append(m)
            if points[a][0] * points[b][0] < 0:
                t = points[a][0] / (points[a][0] - points[b][0])
                key = (min(a, b), max(a, b))
                if key not in cuts:
                    cuts[key] = len(points)
                    p = _add(points[a], _sub(points[b], points[a]), t)
                    points.append((0.0, p[1], p[2]))
                    spare.append(min(spare[a], spare[b]))
                ring.append(cuts[key])
                own.append(tuple(p + (q - p) * t for p, q in zip(m, n)))
        for i, j in zip(range(1, len(ring)), range(2, len(ring))):
            out.append([ring[0], ring[i], ring[j]])
            marks.append([own[0], own[i], own[j]])
    sides = defaultdict(int)
    for face in out:
        for a, b in zip(face, face[1:] + face[:1]):
            sides[(min(a, b), max(a, b))] += 1
    if any(t == 1 and (points[a][0] or points[b][0]) for (a, b), t in sides.items()):
        return None
    return points, out, marks, spare


def _near_triangle(p, a, b, c):
    """The square of the distance from a point to a triangle."""
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    x, y, z = p[0] - a[0], p[1] - a[1], p[2] - a[2]
    uu, uv, vv = (
        ux * ux + uy * uy + uz * uz,
        ux * vx + uy * vy + uz * vz,
        vx * vx + vy * vy + vz * vz,
    )
    d, e = x * ux + y * uy + z * uz, x * vx + y * vy + z * vz
    det = uu * vv - uv * uv
    if det > 1e-24:
        s, t = (vv * d - uv * e) / det, (uu * e - uv * d) / det
        if s >= 0 and t >= 0 and s + t <= 1:
            x, y, z = x - s * ux - t * vx, y - s * uy - t * vy, z - s * uz - t * vz
            return x * x + y * y + z * z
    s = d / uu if uu > 0 else 0.0
    s = 0.0 if s < 0 else 1.0 if s > 1 else s
    i, j, k = x - s * ux, y - s * uy, z - s * uz
    best = i * i + j * j + k * k
    t = e / vv if vv > 0 else 0.0
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    i, j, k = x - t * vx, y - t * vy, z - t * vz
    far = i * i + j * j + k * k
    best = far if far < best else best
    wx, wy, wz = vx - ux, vy - uy, vz - uz
    x, y, z = x - ux, y - uy, z - uz
    ww = wx * wx + wy * wy + wz * wz
    t = (x * wx + y * wy + z * wz) / ww if ww > 0 else 0.0
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    i, j, k = x - t * wx, y - t * wy, z - t * wz
    far = i * i + j * j + k * k
    return far if far < best else best


def _collapse(points, faces, marks, loose, within, bends=(), turned=26.0):
    """Edge collapse by quadric error (Garland and Heckbert) over triangles, in place. An edge
    goes only if every point of the old surface stays within ``within`` of the new one (points
    out of sight or in small pieces: ``loose``), no face turns over or becomes a needle, and
    borders and seams of the texture stay lines. ``bends``: [(place, radius)...] keep loops."""
    around = defaultdict(set)
    for number, face in enumerate(faces):
        for v in face:
            around[v].add(number)
    ways, quads = [], {v: [0.0] * 11 for v in around}
    full = {v: (0.0, 0.0, 0.0) for v in around}
    slack = {v: loose[v] / within for v in around}
    longest = {}  # where the skin bends its loops stay
    for place, radius in bends:
        for v in around:
            if math.dist(points[v], place) < radius:
                longest[v] = min(longest.get(v, radius), radius / 3)

    def plane(v, n, d, w):
        a, b, c = n
        q = quads[v]
        for i, more in enumerate((a * a, a * b, a * c, b * b, b * c, c * c, a * d, b * d, c * d,
                                  d * d, 1.0)):  # fmt: skip
            q[i] += more * w

    edges = defaultdict(list)
    for number, (a, b, c) in enumerate(faces):
        p = points[a]
        n = _cross(_sub(points[b], p), _sub(points[c], p))
        area = math.sqrt(_dot(n, n))
        n = _unit(n)
        ways.append(n)
        share = area / min(slack[a], slack[b], slack[c]) ** 2 + 1e-12
        for v in (a, b, c):
            plane(v, n, -_dot(n, p), share)
            full[v] = _add(full[v], n, area)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            v, w = faces[number][i], faces[number][j]
            edges[(v, w) if v < w else (w, v)].append((number, *((i, j) if v < w else (j, i))))
    # borders and seams: planes that stand on them, and who may slide along them
    seams = defaultdict(set)
    for (a, b), sides in edges.items():
        if len(sides) == 2:
            (f, i, j), (g, k, m) = sides
            if marks[f][i] == marks[g][k] and marks[f][j] == marks[g][m]:
                continue
        seams[a].add(b)
        seams[b].add(a)
        way = _sub(points[b], points[a])
        for f, *_ in sides:
            n = _unit(_cross(way, ways[f]))
            for v in (a, b):
                plane(v, n, -_dot(n, points[v]), 4 * _dot(way, way) / slack[v] ** 2)
    middle = {
        v for v in seams if points[v][0] == 0.0 and all(points[o][0] == 0.0 for o in seams[v])
    }
    fixed = {v for v, others in seams.items() if len(others) != 2}

    # every old point rides on a face; how far its normal may lie from that of the face
    riders, straight = [[] for _ in faces], {}
    for v, some in around.items():
        riders[min(some)].append(v)
        n = _unit(full[v])
        spread = max(math.degrees(math.acos(max(-1.0, min(1.0, _dot(n, ways[f]))))) for f in some)
        limit = min(100.0, spread + turned) if slack[v] <= 1 else 180.0
        straight[v] = (*n, math.cos(math.radians(limit)))
    old, bound = points[:], within * within

    def price(a, b):
        q = [i + j for i, j in zip(quads[a], quads[b])]
        xx, xy, xz, yy, yz, zz, x, y, z, c, w = q
        p, o = points[a], points[b]
        if a in fixed:
            u, v, t = p
        elif b in fixed:
            u, v, t = o
        else:
            pull = w * 1e-4
            i, j, k = ((s + t) * 0.5 * pull for s, t in zip(p, o))
            i, j, k = i - x, j - y, k - z
            a1, b1, c1 = xx + pull, yy + pull, zz + pull
            d1, d2, d3 = b1 * c1 - yz * yz, xz * yz - xy * c1, xy * yz - b1 * xz
            det = a1 * d1 + xy * d2 + xz * d3
            u = (d1 * i + d2 * j + d3 * k) / det
            v = (d2 * i + (a1 * c1 - xz * xz) * j + (xy * xz - a1 * yz) * k) / det
            t = (d3 * i + (xy * xz - a1 * yz) * j + (a1 * b1 - xy * xy) * k) / det
            if a in middle or b in middle:
                u = 0.0
        far = (
            u * (xx * u + 2 * (xy * v + xz * t + x))
            + v * (yy * v + 2 * (yz * t + y))
            + t * (zz * t + 2 * z)
            + c
        ) / w
        s = min(slack[a], slack[b])
        long = (p[0] - o[0]) ** 2 + (p[1] - o[1]) ** 2 + (p[2] - o[2]) ** 2
        return max(far, 0.0) / (s * s) + min(long * 2e-6, bound * 0.5), (u, v, t)

    count, age = len(faces), dict.fromkeys(around, 0)
    alive = [True] * len(faces)

    def push(a, b):
        cost, p = price(a, b)
        if cost <= bound:
            heapq.heappush(heap, (cost, a, b, age[a], age[b], p))

    def old_shape(f):
        q, r, s = (points[v] for v in faces[f])
        n = _cross(_sub(r, q), _sub(s, q))
        long = max(math.dist(q, r), math.dist(r, s), math.dist(s, q)) ** 2
        return math.sqrt(_dot(n, n)) / (long or 1.0)

    def fits(a, b, p):
        """The faces after the collapse and where the riders go, or None."""
        mine, others = around[a], around[b]
        shared = mine & others
        next_a = {v for f in mine for v in faces[f]}
        next_b = {v for f in others for v in faces[f]}
        if len((next_a & next_b) - {a, b}) != len(shared):
            return None
        if a in seams and b in seams and b not in seams[a]:
            return None
        if a in fixed and b in fixed:
            return None
        for v, w, those in ((a, b, next_b), (b, a, next_a)):  # no new edge along the middle
            if v in middle and w not in middle and (those & middle) - {v} - seams[v]:
                return None
        far_a = {frozenset(faces[f]) - {a} for f in mine - shared}
        if any(frozenset(faces[f]) - {b} in far_a for f in others - shared):
            return None  # two faces would lie on each other
        most = min(longest.get(a, 1e30), longest.get(b, 1e30))
        if longest and any(
            math.dist(p, points[v]) > min(most, longest.get(v, 1e30))
            for v in (next_a | next_b) - {a, b}
        ):
            return None
        fresh, ring = [], (mine | others) - shared
        if len(ring) < 2:
            return None
        for f in ring:
            i, j, k = faces[f]
            q = p if i in (a, b) else points[i]
            r = p if j in (a, b) else points[j]
            s = p if k in (a, b) else points[k]
            ux, uy, uz = r[0] - q[0], r[1] - q[1], r[2] - q[2]
            vx, vy, vz = s[0] - q[0], s[1] - q[1], s[2] - q[2]
            x, y, z = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            area = math.sqrt(x * x + y * y + z * z)
            if area < 1e-12:
                return None
            n = (x / area, y / area, z / area)
            o = ways[f]
            if n[0] * o[0] + n[1] * o[1] + n[2] * o[2] < 0.3:
                return None
            wx, wy, wz = vx - ux, vy - uy, vz - uz
            long = max(ux * ux + uy * uy + uz * uz, vx * vx + vy * vy + vz * vz,
                       wx * wx + wy * wy + wz * wz)  # fmt: skip
            if area < 0.06 * long and area < 0.9 * old_shape(f) * long:
                return None
            fresh.append((f, n, q, r, s))
        moved = []
        for f in (*ring, *shared):
            for v in riders[f]:
                o, (nx, ny, nz, least) = old[v], straight[v]
                room, best, seat = bound * slack[v] ** 2, 1e30, None
                for g, n, q, r, s in fresh:
                    if nx * n[0] + ny * n[1] + nz * n[2] < least:
                        continue
                    far = _near_triangle(o, q, r, s)
                    if far < best:
                        best, seat = far, g
                        if far < room * 0.01:
                            break
                if best > room:
                    return None
                moved.append((v, seat))
        return shared, fresh, moved

    def carried(a, b, p):
        """What the corners at the new point carry: each side of a seam goes on straight."""
        out = {}
        for v in (a, b):
            for f in around[v]:
                q, r, s = (points[w] for w in faces[f])
                u, w = _sub(r, q), _sub(s, q)
                uu, uw, ww = _dot(u, u), _dot(u, w), _dot(w, w)
                det = uu * ww - uw * uw
                if det < 1e-24:
                    continue
                o = _sub(p, q)
                d, e = _dot(o, u), _dot(o, w)
                i, j = (ww * d - uw * e) / det, (uu * e - uw * d) / det
                inside = min(i, j, 1 - i - j)
                one = marks[f][faces[f].index(v)]
                value = tuple(x + (y - x) * i + (z - x) * j for x, y, z in zip(*marks[f]))
                key = (v, one)
                if key not in out or inside > out[key][0]:
                    out[key] = (inside, value)
        for f in around[a] & around[b]:  # the sides of a and b that meet over a face are one
            i, j = marks[f][faces[f].index(a)], marks[f][faces[f].index(b)]
            both = [o for o in (out.get((a, i)), out.get((b, j))) if o]
            if both:
                out[(a, i)] = out[(b, j)] = max(both, key=lambda o: o[0])
        return out

    textured = bool(marks and marks[0][0])
    before = None
    while before is None or count < before * 0.97:
        before, heap = count, []
        for a, b in {(min(v, w), max(v, w)) for f, on in zip(faces, alive) if on
                     for v, w in zip(f, f[1:] + f[:1])}:  # fmt: skip
            push(a, b)
        while heap:
            _, a, b, i, j, p = heapq.heappop(heap)
            if age.get(a) != i or age.get(b) != j:
                continue
            new = fits(a, b, p)
            if not new:
                continue
            shared, fresh, moved = new
            wedges = carried(a, b, p) if textured else {}
            for f in shared:
                alive[f] = False
                for v in faces[f]:
                    around[v].discard(f)
                riders[f] = []
            for f, n, *_ in fresh:
                ways[f], riders[f] = n, []
                if textured:
                    marks[f] = [wedges[(v, m)][1] if (v, m) in wedges else m
                                for v, m in zip(faces[f], marks[f])]  # fmt: skip
                faces[f] = [a if v == b else v for v in faces[f]]
            for v, seat in moved:
                riders[seat].append(v)
            around[a] |= around.pop(b)
            points[a] = p
            quads[a] = [x + y for x, y in zip(quads[a], quads[b])]
            slack[a] = min(slack[a], slack[b])
            if b in longest:
                longest[a] = min(longest[a], longest[b]) if a in longest else longest[b]
            if b in seams:
                others = seams.pop(b) - {a}
                seams[a] = (seams[a] - {b}) | others if a in seams else others
                for v in others:
                    seams[v] = (seams[v] - {b}) | {a}
                if b in fixed:
                    fixed.add(a)
                if b in middle:
                    middle.add(a)
            count -= len(shared)
            age[a] += 1
            del age[b]
            for v in {v for f in around[a] for v in faces[f]} - {a}:
                push(a, v)
    return [f for f, on in zip(faces, alive) if on], [m for m, on in zip(marks, alive) if on]


def _whole(points, faces, marks, half, corners):
    """Without the points that are left over; the other half of a symmetric mesh added."""
    wide = 2 if corners else 0
    number, spots, out, own = {}, [], [], []
    for face, mark in zip(faces, marks):
        for v in face:
            if v not in number:
                number[v] = len(spots)
                spots.append(points[v])
        out.append([number[v] for v in face])
        own.append([m[:wide] for m in mark])
    if half:
        twin = {}
        for i, (x, y, z) in enumerate(spots[:]):
            twin[i] = i
            if x:
                twin[i] = len(spots)
                spots.append((-x, y, z))
        out += [[twin[v] for v in face[::-1]] for face in out]
        own += [[m[wide:] for m in mark[::-1]] for mark in marks]
    return (spots, out, own) if corners else (spots, out)


def lighten_meshes(meshes, within=None, triangles=None, fine=None, joints=(), times=None):
    """The same meshes with as few triangles as their look needs. ``within``: how far the surface
    may move; without it a 500th of the whole model, less than a point on a screen. ``triangles``:
    room for all of them together, filled as evenly as the look allows. ``fine``: for each mesh
    how much finer it is than the others. ``joints``: [(place, radius)...] or the joints of
    ``rig``: there the loops stay that let a skin bend. ``times``: how often a mesh is used. What
    lies inside other closed parts goes, and every mesh stays closed. Meshes: (points, faces) or
    (points, faces, corners)."""
    every = [p for points, *_ in meshes for p in points]
    size = max(max(p[i] for p in every) - min(p[i] for p in every) for i in range(3))
    room, deep = within or size / 500, buried(meshes)
    fine, times = fine or [1] * len(meshes), times or [1] * len(meshes)
    if isinstance(joints, dict):
        joints = [(place, 2.5 * soft) for _, place, _, soft in joints.values()]

    def all_within(room):
        return [_lighter(m, some, room / f, joints) for m, some, f in zip(meshes, deep, fine)]

    if not triangles:
        return all_within(room)
    # one careful pass over all of it, then the search has little left to look at
    meshes = all_within(size / 3000)
    deep, best, low, high = buried(meshes), meshes, 0.0, None
    for _ in range(9):
        out = all_within(room)
        count = sum(len(m[1]) * k for m, k in zip(out, times))
        if count <= triangles:
            best, high = out, room
            if count > 0.94 * triangles or room <= size / 3000:
                break
        else:
            best, low = best if high else out, room
        # about four times the triangles for a tenth of the distance
        guess = max(size / 3000, room * max(0.3, min(3.0, (count / triangles / 0.97) ** 1.5)))
        if low and high:
            guess = max(low * 1.02, min(high * 0.98, guess))
            if high < low * 1.04:
                break
        room = guess
    return best


def _lighter(mesh, deep, within, bends=()):
    points, faces, *more = mesh
    corners = more[0] if more else None
    # what is hidden may move more, but not so much that a joint that turns shows it
    loose = [max(within, min(12 * within, (d - 2 * within) * 0.5)) for d in deep]
    keep, shells = [], _shells(points, faces)
    for shell in shells:  # a piece that lies inside another goes as a whole
        some = {v for f in shell for v in faces[f]}
        if all(loose[v] > within for v in some):
            continue
        keep += shell
        long = max(max(points[v][i] for v in some) - min(points[v][i] for v in some)
                   for i in range(3))  # fmt: skip
        room = max(0.4 * within, min(within, long / 60))  # small things keep their outline
        for v in some:
            if loose[v] <= within:
                loose[v] = room
    keep = sorted(keep or max(shells, key=len, default=[]))
    faces = [faces[f] for f in keep]
    corners = [corners[f] for f in keep] if corners else None
    half = _half(points, faces, corners, loose) if faces else None
    p, f, m, s = half or (list(points), *_triangles(points, faces, corners), loose)
    if f:
        f, m = _collapse(p, f, m, s, within, bends)
    return _whole(p, f, m, bool(half), corners)


# --- painting ---------------------------------------------------------------------------

SOFT = 50  # edges that bend by more degrees are hard on a painted model


def _rgb(value):
    """(r, g, b) from 0 to 1, from three numbers or "#rrggbb"."""
    if isinstance(value, str):
        text = value.lstrip("#")
        if len(text) != 6 or set(text.lower()) - set("0123456789abcdef"):
            raise ValueError(f"write a colour as #rrggbb or as three numbers, not {value!r}")
        return tuple(int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return tuple(float(c) for c in value)


def _gradient(colours):
    stops = [_rgb(c) for c in colours]
    last = len(stops) - 1

    def at(t):
        t = (0.0 if t < 0 else 1.0 if t > 1 else t) * last
        i = min(int(t), max(last - 1, 0))
        t -= i
        a, b = stops[i], stops[min(i + 1, last)]
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t

    return at


_AXES = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def _ramp(low, high):
    span = (high - low) or 1e-9

    def at(v):
        t = (v - low) / span
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        return t * t * (3 - 2 * t)

    return at


def _progress(path):
    """point -> how far along the path it lies, 0 to 1."""
    line = _curve(path, 5)
    pieces, length = [], 0.0
    for a, b in zip(line, line[1:]):
        way = _sub(b, a)
        size = math.sqrt(_dot(way, way))
        if size > 1e-9:
            pieces.append((a, way, size * size, length, size))
            length += size

    def at(p):
        best, found = 1e18, 0.0
        for a, way, square, before, size in pieces:
            x, y, z = p[0] - a[0], p[1] - a[1], p[2] - a[2]
            t = (x * way[0] + y * way[1] + z * way[2]) / square
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            x, y, z = x - way[0] * t, y - way[1] * t, z - way[2] * t
            far = x * x + y * y + z * z
            if far < best:
                best, found = far, before + size * t
        return found / length

    return at


def _grain(seed):
    """Smooth random values from 0 to 1 in space, quick enough for every point of a picture."""
    table = list(range(256))
    random.Random(seed).shuffle(table)
    table += table
    floor = math.floor

    def at(x, y, z):
        i, j, k = floor(x), floor(y), floor(z)
        x, y, z = x - i, y - j, z - k
        x, y, z = x * x * (3 - 2 * x), y * y * (3 - 2 * y), z * z * (3 - 2 * z)
        i, j, k = i & 255, j & 255, k & 255
        a, b = table[i] + j, table[i + 1] + j
        c, d, e, f = table[a] + k, table[a + 1] + k, table[b] + k, table[b + 1] + k
        p, q = table[c], table[e]
        near = p + (q - p) * x
        p, q = table[d], table[f]
        near += (p + (q - p) * x - near) * y
        p, q = table[c + 1], table[e + 1]
        far = p + (q - p) * x
        p, q = table[d + 1], table[f + 1]
        far += (p + (q - p) * x - far) * y
        return (near + (far - near) * z) / 255.0

    return at


def _cells(seed, uneven=0.85):
    """(x, y, z) -> distance to the nearest and to the second nearest of the seeds strewn
    through space (one for each unit cube), the way from the nearest, and its own number."""
    seeds, lists, floor = {}, {}, math.floor

    def seed_in(cell):
        if cell not in seeds:
            chance = random.Random(hash((seed, *cell)))
            seeds[cell] = (
                *(c + 0.5 + uneven * (chance.random() - 0.5) for c in cell),
                chance.random(),
            )
        return seeds[cell]

    def listed(key):  # the seeds that can matter in one half cube
        i, j, k = (c // 2 for c in key)
        low = [c / 2.0 for c in key]
        found = []
        for x in (i - 1, i, i + 1):
            for y in (j - 1, j, j + 1):
                for z in (k - 1, k, k + 1):
                    one = seed_in((x, y, z))
                    least = most = 0.0
                    for c, a in zip(one, low):
                        d = a - c if c < a else c - a - 0.5 if c > a + 0.5 else 0.0
                        least += d * d
                        most += max(abs(c - a), abs(c - a - 0.5)) ** 2
                    found.append((most, least, one))
        found.sort(key=lambda f: f[0])
        lists[key] = out = [one for most, least, one in found if least <= found[1][0]]
        return out

    def at(x, y, z):
        key = (floor(x * 2), floor(y * 2), floor(z * 2))
        first = second = 1e9
        best = None
        for one in lists.get(key) or listed(key):
            a, b, c = x - one[0], y - one[1], z - one[2]
            d = a * a + b * b + c * c
            if d < first:
                first, second, best, way = d, first, one, (a, b, c)
            elif d < second:
                second = d
        return math.sqrt(first), math.sqrt(second), way, best[3]

    return at


RELIEFS = ("scales", "plates", "pebbles", "cracks", "dents", "wrinkles", "strands", "rock",
           "grain", "scratches", "studs")  # fmt: skip


def _studs(size, wide, dot=0.0):
    """(p, normal) -> height, light, dark: the square studs of Roblox, one in each cell of a grid
    of ``size`` that is thrown on the model along its axes, as on a box. A stud keeps its size and
    its right angles on a slope, only the gaps grow; where one side of the box gives way to the
    next it fades out. Its top is the skin itself; what one sees is its outline: a thin ``dark``
    line, strongest below, with a thin ``light`` one on the edge above it. ``dot``: the size of a
    point of the picture; a line is never thinner than one and a half."""
    half, corner = wide / 2, 0.07
    line = bevel = max(0.075, 1.5 * dot / size)
    inner, floor, root = half - corner, math.floor, math.sqrt

    def at(p, n):
        a, b, c = abs(n[0]), abs(n[1]), abs(n[2])
        most = max(a, b, c)
        # how far the second side is behind: where a face turns, no stud is better than half one
        fade = (2 * most + min(a, b, c) - a - b - c - 0.07) * 11
        if fade <= 0.02:
            return 0.0, 0.0, 0.0
        x, y, z = p[0] / size, p[1] / size, p[2] / size
        nx, ny, nz = n
        # right and up as one sees them who looks at this side
        if most == a:
            s = 1.0 if nx > 0 else -1.0
            u, v, nu, nv, nw = -z * s, y, -nz * s, ny, a
        elif most == c:
            s = 1.0 if nz > 0 else -1.0
            u, v, nu, nv, nw = x * s, y, nx * s, ny, c
        else:
            s = 1.0 if ny > 0 else -1.0
            u, v, nu, nv, nw = x, -z * s, nx, -nz * s, b
        u, v = u - floor(u) - 0.5, v - floor(v) - 0.5
        w = -(u * nu + v * nv) / nw  # along the surface, not along the grid
        long = root(max(1 - nu * nu, 1e-6))
        right = ((1 - nu * nu) * u - nu * nv * v - nu * nw * w) / long
        up = (nw * v - nv * w) / long
        x, y = abs(right) - inner, abs(up) - inner
        if x > 0 and y > 0:
            far = root(x * x + y * y)
            low = y / (far or 1.0)
            far -= corner
        elif x > y:
            far, low = x - corner, 0.0
        else:
            far, low = y - corner, 1.0
        low, fade = -low if up > 0 else low, min(1.0, fade)
        if far >= line:
            return 0.0, 0.0, 0.0
        if far >= 0:
            t = 1 - abs(2 * far / line - 0.7) / 1.3
            return 0.0, 0.0, fade * min(1.0, 1.6 * t) * (0.62 + 0.38 * low)
        t = -far / bevel
        if t >= 1:
            return fade, 0.0, 0.0
        glint = fade * max(0.0, low) * min(1.0, 2.6 * (1 - abs(2 * t - 0.9)))
        return t * t * (3 - 2 * t) * fade, max(0.0, glint), 0.0

    return at


def _relief(layer, axis):
    """p -> (height from 0 in the gaps to 1 on top, a number of its own for each cell or 0.5)."""
    kind, size, seed = layer["relief"], float(layer.get("size", 0.1)), layer.get("seed", 1)
    if kind not in RELIEFS:
        raise ValueError(f"relief must be one of {', '.join(RELIEFS)}, not {kind!r}")
    if size <= 0:
        raise ValueError("the size of a relief must be above 0")
    if kind == "studs":
        return _studs(size, layer.get("wide", 0.56))
    ax, ay, az = axis
    noise, ramp = _grain(seed), _ramp(0.0, 1.0)
    # Longer along the axis (below 0) or finer along it (above 0).
    pull = {"scales": -0.3, "strands": -0.9, "scratches": -0.95, "wrinkles": 2.0}.get(kind, 0.0)

    def placed(p):
        x, y, z = p[0] / size, p[1] / size, p[2] / size
        if pull:
            t = (x * ax + y * ay + z * az) * pull
            return x + ax * t, y + ay * t, z + az * t
        return x, y, z

    if kind in ("scales", "plates", "pebbles", "cracks", "dents"):
        cells = _cells(seed, 0.6 if kind == "scales" else 0.9)

        def shaped(p):
            x, y, z = placed(p)
            if kind in ("cracks", "plates"):  # broken lines, not ruled ones
                bend = 0.55 if kind == "cracks" else 0.18
                a = (noise(x * 2.1, y * 2.1, z * 2.1) - 0.5) * bend
                b = (noise(x * 2.1 + 40, y * 2.1, z * 2.1) - 0.5) * bend
                x, y, z = x + a, y + b, z + a - b
            near, other, way, own = cells(x, y, z)
            gap = other - near
            if kind == "scales":
                lift = 0.5 + 0.85 * (way[0] * ax + way[1] * ay + way[2] * az)
                lift = 0.0 if lift < 0 else 1.0 if lift > 1 else lift
                return ramp(gap / 0.24) * (0.3 + 0.7 * lift), own
            if kind == "plates":
                return ramp(gap / 0.16) * (1.0 - 0.22 * near), own
            if kind == "pebbles":
                return ramp(gap / 0.5) * (1.0 - 0.35 * near * near), own
            if kind == "cracks":
                return ramp(gap / (0.05 + 0.08 * own)), own
            return min(1.0, near * near * 1.7), own

        return shaped

    def flowing(p):
        x, y, z = placed(p)
        if kind == "wrinkles":
            v = 0.65 * noise(x, y, z) + 0.35 * noise(x * 2.3 + 9, y * 2.3, z * 2.3)
            return min(1.0, abs(2 * v - 1) * 3.2), 0.5
        if kind == "strands":
            v = 0.6 * noise(x, y, z) + 0.4 * noise(x * 2.7 + 5, y * 2.7, z * 2.7)
            return ramp((v - 0.22) / 0.56), 0.5
        if kind == "scratches":
            return 1.0 - ramp((noise(x, y, z) - 0.8) / 0.1), 0.5
        if kind == "grain":
            return noise(x, y, z), 0.5
        total, weight, share = 0.0, 0.0, 1.0
        for i in range(4):
            v = noise(x + 7 * i, y, z)
            total += share * (1 - abs(2 * v - 1))
            weight += share
            x, y, z, share = x * 2.1, y * 2.1, z * 2.1, share * 0.52
        return total / weight, 0.5

    return flowing


def _strokes(layer, surface):
    """p -> 0 to 1: drawn lines that swell in the middle and end in points, as ink does.
    Every line is laid onto the surface first, so it only has to be near it."""
    wide, soft, taper = layer.get("radius", 0.03), layer.get("soft", 0.25), layer.get("taper", 1.0)
    points, normals = surface
    cells, size = defaultdict(list), max(wide * 4, 1e-3)
    lines = [*layer["strokes"]]
    if layer.get("mirror"):
        lines += [[(-x, y, z) for x, y, z in line] for line in lines]
    for line in lines:
        line = _resample(_curve([tuple(p) for p in line], 6), max(8, 3 * len(line)))
        if layer.get("lay", True):
            line = traced(points, normals, line)
        last = len(line) - 1
        for i, (a, b) in enumerate(zip(line, line[1:])):
            fat = [
                wide * (1 - taper + taper * math.sin(math.pi * min(1.0, 0.04 + t / last)) ** 0.7)
                for t in (i, i + 1)
            ]
            way = _sub(b, a)
            piece = (a, way, _dot(way, way) or 1e-12, max(fat[0], wide * 0.12), fat[1])
            low = [math.floor((min(p, q) - wide) / size) for p, q in zip(a, b)]
            high = [math.floor((max(p, q) + wide) / size) for p, q in zip(a, b)]
            for x in range(low[0], high[0] + 1):
                for y in range(low[1], high[1] + 1):
                    for z in range(low[2], high[2] + 1):
                        cells[(x, y, z)].append(piece)

    def at(p):
        best = 0.0
        key = (math.floor(p[0] / size), math.floor(p[1] / size), math.floor(p[2] / size))
        for a, way, square, thick, after in cells.get(key, ()):
            x, y, z = p[0] - a[0], p[1] - a[1], p[2] - a[2]
            t = (x * way[0] + y * way[1] + z * way[2]) / square
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            x, y, z = x - way[0] * t, y - way[1] * t, z - way[2] * t
            here = thick + (after - thick) * t
            far = 1 - math.sqrt(x * x + y * y + z * z) / (here or 1e-9)
            if far > 0:
                best = max(best, min(1.0, far / max(soft, 0.02)))
        return best

    return at


def _sun_map(meshes, way, fine=420):
    """(p, normal) -> 0 in the light to 1 in the shadow that other parts throw, for light from
    ``way``: what stands nearest to the light, looked up in a picture taken from there."""
    way = _unit(way)
    right = _unit(_cross((0, 1, 0) if abs(way[1]) < 0.95 else (0, 0, 1), way))
    over = _cross(way, right)
    flat = [
        [(_dot(p, right), _dot(p, over), _dot(p, way)) for p in points] for points, *_ in meshes
    ]
    every = [p for some in flat for p in some]
    left, low = min(p[0] for p in every), min(p[1] for p in every)
    cell = max(max(p[0] for p in every) - left, max(p[1] for p in every) - low, 1e-6) / fine
    near = [array.array("f", [-1e9]) * (fine + 2) for _ in range(fine + 2)]
    for some, (_, faces, *_) in zip(flat, meshes):
        for face in faces:
            corners = [
                ((some[v][0] - left) / cell, (some[v][1] - low) / cell, some[v][2]) for v in face
            ]
            (ax, ay, az) = corners[0]
            for (bx, by, bz), (cx, cy, cz) in zip(corners[1:], corners[2:]):
                area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                if abs(area) < 1e-9:
                    continue
                for y in range(int(min(ay, by, cy)), int(max(ay, by, cy)) + 1):
                    row = near[y]
                    for x in range(int(min(ax, bx, cx)), int(max(ax, bx, cx)) + 1):
                        v = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / area
                        w = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / area
                        if v < -0.02 or w < -0.02 or v + w > 1.02:
                            continue
                        deep = az + (bz - az) * v + (cz - az) * w
                        if deep > row[x]:
                            row[x] = deep

    def at(p, n, blur=1.0):
        u, v = (_dot(p, right) - left) / cell, (_dot(p, over) - low) / cell
        steep = max(0.0, _dot(n, way))
        mine = _dot(p, way) + cell * (2.5 + 5 * (1 - steep)) * (1 + 0.5 * blur)
        total = 0.0
        for i, j in ((0, 0), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)):
            x, y = int(u + i * blur + 0.5), int(v + j * blur + 0.5)
            if 0 <= x <= fine and 0 <= y <= fine and near[y][x] > mine:
                total += 0.2
        return total

    return at


def _sided(layer, side, soft, seed, suns):
    """The mask of a layer for the side of the form that looks away from a light and what lies
    in shadow ("dark"), or for the spots that look straight into it ("light")."""
    way, wander, size = _unit(layer[side]), layer.get("wave", 0.0), layer.get("size", 0.3)
    bias = layer.get("bias", 0.12 if side == "dark" else 0.6)
    lit = _ramp(bias - soft * 0.5, bias + soft * 0.5)
    thrown = suns(way) if side == "dark" and suns else None

    def mask(p, n, h, e, k):
        t = n[0] * way[0] + n[1] * way[1] + n[2] * way[2]
        if wander:
            t += wander * _noise([c / size for c in p], seed)
        t = lit(t)
        if side == "light":
            return t
        return max(1 - t, thrown(p, n, 1 + 5 * soft)) if thrown and t > 0 else 1 - t

    return mask


_drawings = {}  # the same drawing often lies on several objects


def _drawing(layer, fine=700):
    """(p, normal) -> how much of a drawing lies there: flat shapes with clean edges, thrown on
    the form from the side it faces, as with a stencil."""
    known = repr([layer["drawn"], layer.get("facing"), layer.get("mirror")])
    if known not in _drawings:
        if len(_drawings) > 40:
            _drawings.clear()
        _drawings[known] = _drawn(layer, fine)
    return _drawings[known]


def _drawn(layer, fine):
    way = _unit(layer.get("facing", (0, 0, 1)))
    right = _unit(_cross((0, 1, 0) if abs(way[1]) < 0.95 else (0, 0, 1), way))
    over = _cross(way, right)
    shapes = []
    for shape in layer["drawn"]:
        if isinstance(shape, dict):  # a line with a width at each of its points
            path = _flowing(shape["line"], False)
            wide = shape.get("wide", 0.02)
            wide = wide if isinstance(wide, (list, tuple)) else [0, wide, 0]
            sides = [[], []]
            for i, (x, y) in enumerate(path):
                t = i / (len(path) - 1) * (len(wide) - 1)
                k = min(int(t), len(wide) - 2)
                half = (wide[k] + (wide[k + 1] - wide[k]) * (t - k)) / 2
                (ax, ay), (bx, by) = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
                long = math.hypot(bx - ax, by - ay) or 1e-9
                for side, sign in zip(sides, (1, -1)):
                    side.append((x - sign * (by - ay) / long * half,
                                 y + sign * (bx - ax) / long * half))  # fmt: skip
            shapes.append(sides[0] + sides[1][::-1])
        else:
            shapes.append(_flowing(shape, True))
    left, low = (min(p[i] for s in shapes for p in s) for i in (0, 1))
    wide = max(max(p[i] for s in shapes for p in s) - least for i, least in ((0, left), (1, low)))
    cell = max(wide, 1e-6) / fine
    rows = [bytearray(fine + 2) for _ in range(fine + 2)]
    for shape in shapes:
        cuts = defaultdict(list)  # where the rim crosses each line of the grid, four to a row
        for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1]):
            (ay, ax), (by, bx) = sorted(((y - low) / cell * 4, (x - left) / cell)
                                        for x, y in ((ax, ay), (bx, by)))  # fmt: skip
            lean = (bx - ax) / (by - ay) if by > ay else 0.0
            for k in range(math.ceil(ay - 0.5), math.ceil(by - 0.5)):
                cuts[k].append(ax + (k + 0.5 - ay) * lean)
        sums = {}
        for k, some in cuts.items():
            row = sums.setdefault(k // 4, array.array("f", bytes(4 * (fine + 3))))
            some.sort()
            for a, b in zip(some[::2], some[1::2]):
                first, last = max(0, int(a)), min(int(b), fine)
                if first == last:
                    row[first] += (b - a) * 63.75
                    continue
                row[first] += (first + 1 - a) * 63.75
                row[last] += (b - last) * 63.75
                for x in range(first + 1, last):
                    row[x] += 63.75
        for y, some in sums.items():
            if 0 <= y <= fine:
                row = rows[y]
                for x in range(fine + 1):
                    if some[x] > row[x]:
                        row[x] = min(255, int(some[x] + 0.5))
    turned, both = _ramp(0.05, 0.25), layer.get("mirror")

    def there(p, n):
        faced = turned(_dot(n, way))
        if faced <= 0:
            return 0.0
        best = 0.0
        for q in (p, (-p[0], p[1], p[2])) if both else (p,):
            x, y = (_dot(q, right) - left) / cell, (_dot(q, over) - low) / cell
            i, j = int(x), int(y)
            if x > 0 and y > 0 and i < fine and j < fine:
                u, v = x - i, y - j
                a, b = rows[j], rows[j + 1]
                best = max(best, (a[i] * (1 - u) + a[i + 1] * u) * (1 - v)
                           + (b[i] * (1 - u) + b[i + 1] * u) * v)  # fmt: skip
        return best / 255 * faced

    return there


def _flowing(points, closed, steps=8):
    """A smooth line through points (x, y); a point with a third number is a corner."""
    count, out = len(points), []
    for i in range(count if closed else count - 1):
        a, b, c, d = (points[(i + k) % count] if closed else points[max(0, min(count - 1, i + k))]
                      for k in (-1, 0, 1, 2))  # fmt: skip
        if len(b) > 2:
            a = b
        if len(c) > 2:
            d = c
        for k in range(steps):
            t = k / steps
            out.append(tuple(0.5 * (2 * b[j] + (c[j] - a[j]) * t
                                    + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                                    + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t**3)
                             for j in (0, 1)))  # fmt: skip
    return out if closed else [*out, tuple(points[-1][:2])]


def _brush(layer, box, suns=None, surface=None):
    """(p, normal, hollow, edge, line) -> colour (or None) and strength, for one layer of
    paint. ``line``: how far the next corner of the form is, in widths of an ink line."""
    known = {
        "colour", "colours", "along", "from", "to", "at", "radius", "soft", "mirror", "path",
        "facing", "spots", "cover", "seed", "stripes", "wave", "hollow", "edge", "amount",
        "each", "relief", "size", "depth", "groove", "crest", "vary", "rough", "metal", "glow",
        "tints", "strokes", "taper", "lay", "ink", "dark", "light", "bias", "step", "mix", "wide",
        "drawn",
    }  # fmt: skip
    if set(layer) - known:
        raise ValueError(f"unknown in a layer of paint: {', '.join(sorted(set(layer) - known))}")
    if layer.get("relief") == "studs" and "size" not in layer:  # 30 along the whole creature
        layer = {**layer, "size": max(high - low for low, high in box) / 30}
    fit = [0.0, 1.0] if layer.get("each") else []
    amount, soft = layer.get("amount", 1.0), max(layer.get("soft", 0.5), 0.02)
    along = layer.get("along", "y")
    if along == "path" and not ("path" in layer and "colours" in layer):
        raise ValueError('"along": "path" needs "colours" and the "path" they run along')
    follows, axis = along == "path", (0.0, 1.0, 0.0)
    if not follows:
        axis = _unit(_AXES[along] if isinstance(along, str) else along)
    reach = [_dot(axis, [box[i][c >> i & 1] for i in range(3)]) for c in range(8)]
    low, high = min(reach), max(reach)
    if "colours" in layer:
        shade = _gradient(layer["colours"])
        first, last = layer.get("from", low), layer.get("to", high)
        span = (last - first) or 1e-9

        both = layer.get("mirror") and not layer.get("each")
        way_along = _progress(layer["path"]) if follows else None

        def tint(p):
            x = abs(p[0]) if both else p[0]
            if way_along:
                return shade(way_along((x, p[1], p[2])))
            t = x * axis[0] + p[1] * axis[1] + p[2] * axis[2]
            return shade((t - fit[0]) / fit[1] if fit else (t - first) / span)
    elif "tints" in layer:
        some = [_rgb(c) for c in layer["tints"]]

        def tint(p):  # every separate piece has one of them
            return some[brush.own % len(some)]

    else:
        if "colour" not in layer and not {"relief", "rough", "metal"} & set(layer):
            raise ValueError(
                'a layer needs "colour", "colours", "tints", "relief", "rough" or "metal"'
            )
        flat = _rgb(layer["colour"]) if "colour" in layer else None

        def tint(p):
            return flat

    masks = []
    if "at" in layer:
        reaches = _three(layer.get("radius", 0.5))
        rim = _ramp(1.0, 1.0 - soft)
        centres = [layer["at"]]
        if layer.get("mirror"):
            centres.append((-layer["at"][0], layer["at"][1], layer["at"][2]))

        def spot(p, n, h, e, k):
            best = 9.0
            for c in centres:
                x, y, z = ((p[i] - c[i]) / reaches[i] for i in range(3))
                best = min(best, x * x + y * y + z * z)
            return rim(math.sqrt(best)) if best < 1 else 0.0

        masks.append(spot)
    if "path" in layer and not (follows and "radius" not in layer):
        wide = layer.get("radius", 0.1)
        rim2 = _ramp(1.0, 1.0 - soft)
        line = _distance({"path": layer["path"], "radius": 0.0})

        def drawn(p, n, h, e, k):
            d = line(p)
            if layer.get("mirror"):
                d = min(d, line((-p[0], p[1], p[2])))
            return rim2(d / wide) if d < wide else 0.0

        masks.append(drawn)
    if "drawn" in layer:
        there = _drawing(layer)
        masks.append(lambda p, n, h, e, k: there(p, n))
    elif "facing" in layer:
        way, turned = _unit(layer["facing"]), _ramp(0.5 - soft, 0.5 + soft * 0.4)
        masks.append(lambda p, n, h, e, k: turned(n[0] * way[0] + n[1] * way[1] + n[2] * way[2]))
    seed = layer.get("seed", 1)
    if "spots" in layer:
        size, edge = float(layer["spots"]), 1 - 2 * layer.get("cover", 0.35)
        rim3 = _ramp(edge * 0.55 - soft * 0.12, edge * 0.55 + soft * 0.12)
        masks.append(lambda p, n, h, e, k: rim3(_noise([c / size for c in p], seed)))
    if "stripes" in layer:
        gap, wave = float(layer["stripes"]), layer.get("wave", 0.3)
        thick = 1 - 2 * layer.get("cover", 0.4)
        rim4 = _ramp(thick - soft * 0.4, thick + soft * 0.4)

        def striped(p, n, h, e, k):
            t = _dot(p, axis) / gap + wave * _noise([c / gap * 0.7 for c in p], seed)
            return rim4(math.cos(2 * math.pi * t))

        masks.append(striped)
    if "hollow" in layer:
        masks.append(lambda p, n, h, e, k: min(1.0, h * layer["hollow"]))
    if "edge" in layer:
        masks.append(lambda p, n, h, e, k: min(1.0, e * layer["edge"]))
    if "ink" in layer:  # a drawn line on every corner of the form, ridge or valley
        thick, rim5 = float(layer["ink"]), max(0.15, layer.get("soft", 0.3))
        masks.append(lambda p, n, h, e, k: max(0.0, min(1.0, (1 - k / thick) / rim5)))
    if "strokes" in layer:
        line_at = _strokes(layer, surface)
        masks.append(lambda p, n, h, e, k: line_at(p))
    for side in ("dark", "light"):
        if side in layer:
            masks.append(_sided(layer, side, soft, seed, suns))
    hard = layer.get("step")
    cut = _ramp(hard - 0.06, hard + 0.06) if hard is not None else None

    def brush(p, n, h, e, k=9.0):
        weight = 1.0 if cut else amount
        for mask in masks:
            weight *= mask(p, n, h, e, k)
            if weight <= 0.004:
                return None, 0.0
        if cut:
            weight = cut(weight) * amount
            if weight <= 0.004:
                return None, 0.0
        return tint(p), weight

    brush.own, brush.seed = 0, seed
    brush.mix = ("over", "multiply", "screen").index(layer.get("mix", "over"))

    brush.each, brush.fit = axis if fit else None, fit
    brush.relief = _relief(layer, axis) if "relief" in layer else None
    brush.studs = layer.get("relief") == "studs"
    brush.deep = layer.get("depth", 0.035 if brush.studs else 0.18) * layer.get("size", 0.1)
    brush.groove = _rgb(layer["groove"]) if "groove" in layer else None
    brush.crest = _rgb(layer["crest"]) if "crest" in layer else None
    brush.vary = layer.get("vary", 0.5 if brush.studs else 0.16)
    brush.rough, brush.metal, brush.glow = (layer.get(k) for k in ("rough", "metal", "glow"))
    return brush


def _shadows(meshes, normals, reach):
    """How closed in each vertex is by what is around it, 0 to 1: the light a corner misses."""
    size = reach / 4.0
    cells = defaultdict(lambda: [0.0] * 7)
    for points, faces, *_ in meshes:
        for face in faces:
            n = _face_normal(points, face)
            middle = [sum(points[v][i] for v in face) / len(face) for i in range(3)]
            area = math.sqrt(_dot(n, n)) / 2
            cell = cells[tuple((math.floor(c / size)) for c in middle)]
            cell[0] += area
            for i in range(3):
                cell[1 + i] += middle[i] * area
                cell[4 + i] += n[i] / 2
    blocks = defaultdict(list)
    for key, (area, x, y, z, a, b, c) in cells.items():
        if area > 0:
            blocks[tuple(k // 4 for k in key)].append(
                (x / area, y / area, z / area, a / area, b / area, c / area, area)
            )
    out, square = [], reach * reach
    around = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)]
    for (points, faces, *_), ways in zip(meshes, normals):
        dark = []
        for p, n in zip(points, ways):
            block = [(math.floor(c / size)) // 4 for c in p]
            total = 0.0
            for i, j, k in around:
                for x, y, z, a, b, c, area in blocks.get(
                    (block[0] + i, block[1] + j, block[2] + k), ()
                ):
                    dx, dy, dz = x - p[0], y - p[1], z - p[2]
                    far = dx * dx + dy * dy + dz * dz
                    if far > square or far < 1e-12:
                        continue
                    root = math.sqrt(far)
                    rise = (dx * n[0] + dy * n[1] + dz * n[2]) / root
                    turned = -(dx * a + dy * b + dz * c) / root
                    if rise > 0.05 and turned > 0:
                        fade = 1 - far / square
                        total += area * rise * turned * fade / (math.pi * far + area)
            dark.append(min(1.0, total * 1.6))
        near = _neighbours(faces)
        for _ in range(5):  # the blocks must not show
            dark = [
                (d + sum(dark[o] for o in near[i])) / (1 + len(near[i])) for i, d in enumerate(dark)
            ]
        out.append(dark)
    return out


def _bends(points, faces, normals, reach=0.0):
    """How far each vertex stands out (up to 1) against the ones around it, or lies back (-1).
    On a skin finer than ``reach`` it is the form over that distance, not that of one cell."""
    near = _neighbours(faces)
    out = []
    if _step(points, faces) < reach:
        some, spots = [list(near[v]) for v in range(len(points))], points
        for _ in range(min(24, math.ceil((1.5 * reach / _step(points, faces)) ** 2))):
            spots = [tuple((p[i] + sum(spots[o][i] for o in others)) / (len(others) + 1)
                           for i in (0, 1, 2)) for p, others in zip(spots, some)]  # fmt: skip
        for p, q, n in zip(points, spots, normals):
            far = 4.5 * _dot(_sub(p, q), n) / reach
            out.append(min(1.0, far - 0.2) if far > 0.2 else max(-1.0, far + 0.2) if far < -0.2
                       else 0.0)  # fmt: skip
        return out
    for number, p in enumerate(points):
        others = near[number]
        if not others:
            out.append(0.0)
            continue
        middle = [sum(points[o][i] for o in others) / len(others) for i in range(3)]
        edge = sum(math.dist(points[o], p) for o in others) / len(others) or 1e-9
        far = 3.5 * _dot(_sub(p, middle), normals[number]) / edge
        out.append(min(1.0, far - 0.25) if far > 0.25 else max(-1.0, far + 0.25) if far < -0.25
                   else 0.0)  # fmt: skip
    return out


def _step(points, faces):
    """How long the edges of a mesh are, in the middle."""
    some = faces[:: max(1, len(faces) // 500)]
    long = sorted(math.dist(points[a], points[b]) for f in some for a, b in zip(f, f[1:]))
    return max(long[len(long) // 2], 1e-9) if long else 1e-9


def _soft_normals(points, faces, soft):
    """The normals at the corners of each face as Maya shows them: smooth over edges that bend
    by less than ``soft`` degrees."""
    ways = [_unit(_face_normal(points, face)) for face in faces]
    limit, beside, around = math.cos(math.radians(soft)), defaultdict(list), defaultdict(list)
    for number, face in enumerate(faces):
        for i, v in enumerate(face):
            beside[frozenset((v, face[i - 1]))].append(number)
            p = _sub(points[face[i - 1]], points[v])
            q = _sub(points[face[(i + 1) % len(face)]], points[v])
            c = _dot(p, q) / (math.sqrt(_dot(p, p) * _dot(q, q)) or 1e-12)
            angle = math.acos(max(-1.0, min(1.0, c)))
            around[v].append((number, i, angle * math.sqrt(_dot(_cross(q, p), _cross(q, p)))))
    out = [[None] * len(face) for face in faces]
    for v, all_here in around.items():
        left = {number: (number, i, weight) for number, i, weight in all_here}
        while left:
            group, queue = [], [left.popitem()[1]]
            while queue:
                one = queue.pop()
                group.append(one)
                face, i = faces[one[0]], one[1]
                for other in (face[i - 1], face[(i + 1) % len(face)]):
                    pair = beside[frozenset((v, other))]
                    if len(pair) == 2:
                        there = pair[0] if pair[1] == one[0] else pair[1]
                        if there in left and _dot(ways[one[0]], ways[there]) > limit:
                            queue.append(left.pop(there))
            total = (0.0, 0.0, 0.0)
            for number, _, weight in group:
                total = _add(total, ways[number], weight + 1e-12)
            total = _unit(total)
            tip = all(_dot(total, ways[number]) < TIP for number, *_ in group)
            for number, i, _ in group:
                out[number][i] = ways[number] if tip else total
    return out


TIP = 0.55  # where every face lies this far from the common normal a fang or thorn ends


def _tips(points, faces):
    """The points of fangs, claws and thorns: a common normal there would look along the tip and
    paint its end black."""
    ways, here = [_unit(_face_normal(points, face)) for face in faces], defaultdict(list)
    for number, face in enumerate(faces):
        for v in face:
            here[v].append(ways[number])
    out = []
    for v, some in here.items():
        total = _unit(tuple(map(sum, zip(*some))))
        if len(some) > 2 and all(_dot(total, n) < TIP for n in some):
            out.append(v)
    return out


def _even_normals(points, faces, normals, reach):
    """The normals without the small forms: how the surface lies over about ``reach``. A studded
    skin follows these, so that a wrinkle does not break a stud."""
    near = [list(o) for o in map(_neighbours(faces).__getitem__, range(len(points)))]
    edge = sum(math.dist(points[o], p) for p, some in zip(points, near) for o in some)
    edge /= max(sum(map(len, near)), 1)
    for _ in range(min(16, int((0.6 * reach / (edge or 1e9)) ** 2))):
        fresh = []
        for (a, b, c), some in zip(normals, near):
            x, y, z = a, b, c
            for o in some:
                d, e, f = normals[o]
                w = a * d + b * e + c * f  # the other side of a thin piece does not count
                if w > 0.3:
                    x, y, z = x + d * w, y + e * w, z + f * w
            long = math.sqrt(x * x + y * y + z * z) or 1.0
            fresh.append((x / long, y / long, z / long))
        normals = fresh
    return normals


def _keen(points, faces):
    """For each face its sharp outer edges: (start, way, length squared, strength)."""
    ways = [_unit(_face_normal(points, face)) for face in faces]
    middles = [[sum(points[v][i] for v in f) / len(f) for i in range(3)] for f in faces]
    sides, out = defaultdict(list), [[] for _ in faces]
    for number, face in enumerate(faces):
        for a, b in zip(face, face[1:] + face[:1]):
            sides[frozenset((a, b))].append(number)
    for edge, pair in sides.items():
        if len(pair) != 2 or len(edge) != 2:
            continue
        if _dot(ways[pair[0]], _sub(middles[pair[1]], middles[pair[0]])) >= 0:
            continue  # a valley, or flat
        angle = math.degrees(math.acos(max(-1.0, min(1.0, _dot(*(ways[f] for f in pair))))))
        if angle > 20:
            a, b = (points[v] for v in edge)
            way = _sub(b, a)
            for f in pair:
                out[f].append((a, way, _dot(way, way) or 1e-12, min(1.0, (angle - 20) / 25.0)))
    return out


def _own(piece, seed):
    """A number that belongs to a piece and looks like chance."""
    return (piece * 2654435761 + seed * 40503) % 4294967296 >> 7


def _corners_of_form(points, faces, least=28):
    """For each face the corners of the form around it, ridges and valleys: (start, way, length
    squared). Those that only touch the face count too, so that lines are not cut off."""
    ways = [_unit(_face_normal(points, face)) for face in faces]
    sides, at_point, out = defaultdict(list), defaultdict(list), []
    for number, face in enumerate(faces):
        for a, b in zip(face, face[1:] + face[:1]):
            sides[frozenset((a, b))].append(number)
    limit = math.cos(math.radians(least))
    for edge, pair in sides.items():
        if len(edge) == 2 and (len(pair) != 2 or _dot(*(ways[f] for f in pair)) < limit):
            a, b = (points[v] for v in edge)
            way = _sub(b, a)
            for v in edge:
                at_point[v].append((a, way, _dot(way, way) or 1e-12))
    for face in faces:
        out.append(list({id(line): line for v in face for line in at_point.get(v, ())}.values()))
    return out


def _pieces_of(points, faces):
    """For each face the number of the separate piece it belongs to."""
    top = list(range(len(points)))

    def root(v):
        while top[v] != v:
            top[v] = top[top[v]]
            v = top[v]
        return v

    for face in faces:
        for v in face[1:]:
            top[root(v)] = root(face[0])
    return [root(face[0]) for face in faces]


def paint_texture(meshes, uvs, layers, size=1024, shade=0.6, shadow=(0.42, 0.3, 0.55)):
    """Only the colours of paint_maps."""
    return paint_maps(meshes, uvs, layers, size, shade, shadow)["colour"]


def _covered(a, b, c, size):
    """The points of a picture that lie in a triangle: row, column, and the share of each corner."""
    (ax, ay), (bx, by), (cx, cy) = a[:2], b[:2], c[:2]
    area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
    if abs(area) < 1e-9:
        return
    left, right = max(0, int(min(ax, bx, cx) - 0.5)), min(size, int(max(ax, bx, cx)) + 2)
    for row in range(max(0, int(min(ay, by, cy) - 0.5)), min(size, int(max(ay, by, cy)) + 2)):
        y = row + 0.5 - ay
        for column in range(left, right):
            x = column + 0.5 - ax
            v = (x * (cy - ay) - (cx - ax) * y) / area
            w = ((bx - ax) * y - x * (by - ay)) / area
            u = 1 - v - w
            if u >= -1e-6 and v >= -1e-6 and w >= -1e-6:
                yield row, column, u, v, w


def _spread(marks, steps, copy):
    """What is marked grows by ``steps`` points where copy(row, column, from row, from column)
    does not refuse."""
    size, rim = len(marks), []
    for r, row in enumerate(marks):
        above, below = marks[max(r - 1, 0)], marks[min(r + 1, size - 1)]
        for c, mark in enumerate(row):
            if mark and not (above[c] and below[c] and row[c - 1] and row[c + 1 - size]):
                rim.append((r, c))
    for _ in range(steps):
        fresh = []
        for r, c in rim:
            for i, j in ((r, c - 1), (r, c + 1), (r - 1, c), (r + 1, c)):
                free = 0 <= i < size and 0 <= j < size and not marks[i][j]
                if free and copy(i, j, r, c) is not False:
                    marks[i][j] = marks[r][c]
                    fresh.append((i, j))
        rim = fresh


def _carry(dense, light, charts, normals):
    """Where the faces of a dense mesh lie on the picture of its light copy: for each face
    [(chart, corners)...]; and for each point of the light mesh the dense point next to it."""
    points, faces = dense[0], dense[1]
    spots, sides = light[0], light[1]
    of_face = {f: number for number, (chart, *_) in charts.items() for f in chart}
    size = max(max(p[i] for p in spots) - min(p[i] for p in spots) for i in range(3)) or 1.0
    cell, grid = size / 32, defaultdict(list)
    ways = [_unit(_face_normal(spots, f)) for f in sides]
    for number, face in enumerate(sides):
        a, b, c = (spots[v] for v in face)
        reach = [
            range(math.floor(min(q) / cell - 0.96), math.floor(max(q) / cell + 0.96) + 1)
            for q in zip(a, b, c)
        ]
        flat = _dot(ways[number], a)
        for x in reach[0]:
            for y in reach[1]:
                for z in reach[2]:
                    middle = ((x + 0.5) * cell, (y + 0.5) * cell, (z + 0.5) * cell)
                    if abs(_dot(ways[number], middle) - flat) < 1.9 * cell:
                        grid[(x, y, z)].append((number, a, b, c))
    home, near = [], {}
    for number, (p, n) in enumerate(zip(points, normals)):
        best, seat = 1e30, None
        for f, a, b, c in grid.get(tuple(math.floor(q / cell) for q in p), ()):
            far = _near_triangle(p, a, b, c) + (0.0 if _dot(ways[f], n) > 0.2 else size * size)
            if far < best:
                best, seat = far, f
        home.append(of_face.get(seat))
        for v in sides[seat] if seat is not None else ():
            far = math.dist(p, spots[v])
            if v not in near or far < near[v][0]:
                near[v] = (far, number)
    out = []
    for face in faces:
        places = []
        for chart in {home[v] for v in face} - {None}:
            _, u, w = charts[chart]
            flat = [(_dot(points[v], u) + u[3], _dot(points[v], w) + w[3]) for v in face]
            if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(flat, flat[1:] + flat[:1])) > 0:
                places.append((chart, flat))
        out.append(places)
    return out, {v: number for v, (_, number) in near.items()}


def paint_maps(meshes, uvs, layers, size=1024, shade=0.6, shadow=(0.42, 0.3, 0.55),
               roughness=0.65, metal=0.0, light=None, bake=None):  # fmt: skip
    """The pictures, as rows of bytes from the top, for ``meshes`` with ``uvs``; ``layers``:
    for each mesh its list of layers. ``shade``: how strongly hollows are darkened towards
    ``shadow`` and what faces the light is lifted. "colour" is always there; "normal" (red
    right, green up), "rough", "metal" (one byte a point) and "glow" when a layer asks for
    them. ``light``: (lighter copies of the meshes, charts): the paint, the shade and the lines are
    those of ``meshes``, the picture belongs to the copies, whose corners are ``uvs``. ``bake``:
    the normal map also carries the forms the copies have lost; without a word it does when
    there is a normal map."""
    layers = [[some] if isinstance(some, dict) else some for some in layers]
    every = [p for points, *_ in meshes for p in points]
    box = [(min(p[i] for p in every), max(p[i] for p in every)) for i in range(3)]
    long = max(b - a for a, b in box)
    normals = [_normals(points, faces) for points, faces, *_ in meshes]
    needs = shade > 0 or any("hollow" in one for some in layers for one in some)
    dark = _shadows(meshes, normals, long * 0.16) if needs else [[0.0] * len(m[0]) for m in meshes]
    rows = [bytearray(3 * size) for _ in range(size)]
    done = [bytearray(size) for _ in range(size)]
    deep = _rgb(shadow)
    asked = set().union(*(one for some in layers for one in some))
    maps = {}

    def suns(way):
        key = tuple(round(c, 3) for c in way)
        if key not in maps:
            maps[key] = _sun_map(meshes, way)
        return maps[key]

    uneven = "relief" in asked
    baked = bool(light) and (uneven if bake is None else bool(bake))
    heights = [array.array("f", bytes(4 * size)) for _ in range(size if uneven or baked else 0)]
    leans = [[array.array("f", bytes(4 * size)) for _ in range(size if baked else 0)]
             for _ in range(2)]  # fmt: skip
    seats = [array.array("f", bytes(12 * size)) for _ in range(size if baked else 0)]
    pitch = [one.get("size", long / 30) for some in layers for one in some
             if one.get("relief") == "studs"]  # fmt: skip
    studded = max(pitch, default=0)
    evens = [_even_normals(points, faces, n, studded) if studded else n
             for (points, faces, *_), n in zip(meshes, normals)]  # fmt: skip
    plain = bytes([int(roughness * 255 + 0.5)]), bytes([int(metal * 255 + 0.5)])
    roughs, metals = (
        [bytearray(first * size) for _ in range(size)] if wanted else None
        for first, wanted in zip(plain, (uneven or "rough" in asked, "metal" in asked))
    )
    glows = [bytearray(3 * size) for _ in range(size)] if "glow" in asked else None

    def dot(row, column, brushes, p, n, hollow, edge, mark, line=9.0, even=None):
        r = g = b = 0.5
        high, dull, hard, fire, fired = 0.0, roughness, metal, (0.0, 0.0, 0.0), 0.0
        for brush in brushes:
            tint, w = brush(p, n, hollow, edge, line)
            if not w:
                continue
            if tint and brush.mix:
                a, b2, c = tint
                if brush.mix == 1:
                    a, b2, c = r * a, g * b2, b * c
                else:
                    a, b2, c = 1 - (1 - r) * (1 - a), 1 - (1 - g) * (1 - b2), 1 - (1 - b) * (1 - c)
                r, g, b = r + (a - r) * w, g + (b2 - g) * w, b + (c - b) * w
            elif tint:
                r, g, b = r + (tint[0] - r) * w, g + (tint[1] - g) * w, b + (tint[2] - b) * w
                fired *= 1 - w
            if brush.rough is not None:
                dull += (brush.rough - dull) * w
            if brush.metal is not None:
                hard += (brush.metal - hard) * w
            low = 0.0
            if brush.studs:  # drawn by their outline, in the tone of the skin they stand on
                up, lean, foot = brush.relief(p, even or n)
                high += w * brush.deep * up
                m = min(1.0, 2 * brush.vary * w)
                if lean:
                    m *= lean
                    r, g, b = (c + (min(1.0, c * 1.55 + 0.17) - c) * m for c in (r, g, b))
                elif foot:
                    m = 1 - 0.72 * m * foot
                    r, g, b = r * m, g * m, b * m
            elif brush.relief:
                up, own = brush.relief(p)
                high += w * brush.deep * up
                low = (1 - up) * w
                dull += 0.18 * low - 0.1 * w * up
                m = 1 + brush.vary * w * (2 * own - 1)  # no two alike
                r, g, b = r * m, g * m, b * m
                c, m = brush.groove, low * (0.95 if brush.groove else 0.62)
                if c:
                    r, g, b = r + (c[0] - r) * m, g + (c[1] - g) * m, b + (c[2] - b) * m
                else:
                    r, g, b = r * (1 - m), g * (1 - m), b * (1 - m)
                c, m = brush.crest, w * up**5
                if c:
                    m *= 0.8
                    r, g, b = r + (c[0] - r) * m, g + (c[1] - g) * m, b + (c[2] - b) * m
                else:
                    m *= 0.08
                    r, g, b = r + (1 - r) * m, g + (1 - g) * m, b + (1 - b) * m
            if brush.glow:
                m = (low * low if brush.relief else w) * brush.glow
                if m > fired:
                    fire, fired = (brush.groove or tint or (r, g, b)), m
        if shade:
            w = min(0.85, hollow * shade)
            r, g, b = (
                r * (1 - w + w * deep[0]),
                g * (1 - w + w * deep[1]),
                b * (1 - w + w * deep[2]),
            )
            lift = shade * (0.16 * n[1] + 0.12 * edge)
            if lift > 0:  # towards a lighter tone of its own: dark stays dark
                r, g, b = (c + (min(1.0, c * 1.7 + 0.08) - c) * 2.2 * lift for c in (r, g, b))
            else:
                r, g, b = r * (1 + lift), g * (1 + lift), b * (1 + lift * 0.6)
        at = column * 3
        rows[row][at : at + 3] = bytes(
            0 if c <= 0 else 255 if c >= 1 else int(c * 255 + 0.5) for c in (r, g, b)
        )
        done[row][column] = mark
        if uneven:
            heights[row][column] = high * scale[owner[row][column] if light else 0]
        if roughs:
            roughs[row][column] = max(0, min(255, int(dull * 255 + 0.5)))
        if metals:
            metals[row][column] = max(0, min(255, int(hard * 255 + 0.5)))
        if glows and fired:
            glows[row][at : at + 3] = bytes(min(255, int(c * fired * 255 + 0.5)) for c in fire)

    point = _texel(light[0] if light else meshes, uvs, size)
    thin = max(long * 0.005, 1.2 * point)  # how wide the light on a sharp edge is

    ink = "ink" in asked

    copies, charts = light or ((), ())
    # how much larger than the others a chart lies on the picture
    scale = [math.sqrt(_dot(chart[2][:3], chart[2][:3])) for chart in charts] or [1.0]
    usual = 1 / (size * _texel(copies or meshes, uvs, size))
    scale = [1.0, *(s / usual for s in scale)] if light else [1.0]

    def bend(row, column, n):
        """How the dense surface leans against the light one, for the normal map."""
        x, y, z = seats[row][column * 3 : column * 3 + 3]
        own = owner[row][column]
        if not own or not (x or y or z):
            return
        m = _unit((x, y, z))
        t = _unit(_add(charts[own - 1][2][:3], m, -_dot(m, charts[own - 1][2][:3])))
        w = _cross(m, t)
        if _dot(w, charts[own - 1][3][:3]) < 0:
            w = tuple(-c for c in w)
        out = max(0.25, _dot(n, m) / (math.sqrt(_dot(n, n)) or 1.0))
        leans[0][row][column] = max(-3.0, min(3.0, _dot(n, t) / out))
        leans[1][row][column] = max(-3.0, min(3.0, _dot(n, w) / out))

    def fill(corners, brushes, mark, keen=(), lines=(), own=0):
        """One triangle; each corner is (x, y, place, normal, hollow, edge)."""
        a, b, c = (one[2:] for one in corners)
        for row, column, u, v, w in _covered(*corners, size):
            if done[row][column] >= mark or (own and owner[row][column] != own):
                continue
            p = [a[0][i] * u + b[0][i] * v + c[0][i] * w for i in range(3)]
            n = [a[1][i] * u + b[1][i] * v + c[1][i] * w for i in range(3)]
            hollow = a[2] * u + b[2] * v + c[2] * w
            edge = a[3] * u + b[3] * v + c[3] * w
            if edge < 0:  # a crease between two muscles, under a plate
                hollow, edge = min(1.0, hollow - 0.7 * edge), 0.0
            for q, way, square, strength in keen:
                x0, y0, z0 = p[0] - q[0], p[1] - q[1], p[2] - q[2]
                t = (x0 * way[0] + y0 * way[1] + z0 * way[2]) / square
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                x0, y0, z0 = x0 - way[0] * t, y0 - way[1] * t, z0 - way[2] * t
                t = 1.6 - math.sqrt(x0 * x0 + y0 * y0 + z0 * z0) / thin
                if t > 0:
                    edge = max(edge, strength * min(1.0, t))
            even = None
            if studded:
                even = [a[4][i] * u + b[4][i] * v + c[4][i] * w for i in range(3)]
                long = math.sqrt(_dot(even, even)) or 1.0
                even = [q / long for q in even]
            line = 81.0
            for q, way, square in lines:
                x0, y0, z0 = p[0] - q[0], p[1] - q[1], p[2] - q[2]
                t = (x0 * way[0] + y0 * way[1] + z0 * way[2]) / square
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                x0, y0, z0 = x0 - way[0] * t, y0 - way[1] * t, z0 - way[2] * t
                line = min(line, (x0 * x0 + y0 * y0 + z0 * z0) / (thin * thin))
            dot(row, column, brushes, p, n, hollow, edge, mark, math.sqrt(line), even)
            if seats:
                bend(row, column, [a[5][i] * u + b[5][i] * v + c[5][i] * w for i in range(3)])

    pad = max(2.0, size / 340.0)
    owner = [array.array("i", bytes(4 * size)) for _ in range(size if light else 0)]
    for own, (number, chart, *_) in enumerate(charts, 1):  # whose point of the picture it is
        for f in chart:
            for row, column, *_ in _covered(*((u * size, (1 - t) * size)
                                              for u, t in uvs[number][f]), size):  # fmt: skip
                owner[row][column] = own
    _spread(owner, math.ceil(pad), lambda *_: True)
    if baked:  # how the light mesh itself is shaded at each point of the picture
        soft = [_soft_normals(points, faces, SOFT) for points, faces, *_ in copies]
        for number, chart, *_ in charts:
            for f in chart:
                for one in range(1, len(uvs[number][f]) - 1):
                    a, b, c = (soft[number][f][k] for k in (0, one, one + 1))
                    flat = [(u * size, (1 - t) * size)
                            for u, t in (uvs[number][f][k] for k in (0, one, one + 1))]  # fmt: skip
                    for row, column, u, v, w in _covered(*flat, size):
                        seats[row][column * 3 : column * 3 + 3] = array.array(
                            "f", [a[i] * u + b[i] * v + c[i] * w for i in range(3)])  # fmt: skip
    later = []  # what the dense mesh does not reach
    for index, ((points, faces, *_), corners, some, ways, hollows, even) in enumerate(
        zip(meshes, uvs, layers, normals, dark, evens)
    ):
        shown = _soft_normals(points, faces, SOFT) if baked else None
        brushes = [_brush(one, box, suns, (points, ways)) for one in some]
        for brush, one in zip(brushes, some):
            if brush.studs:
                brush.relief = _studs(one.get("size", long / 30), one.get("wide", 0.56), point)
        edges = _bends(points, faces, ways, 1.3 * thin)
        keens = [()] * len(faces)
        if _step(points, faces) > thin:  # a few large faces: a line on the edge, not all of it
            keens = _keen(points, faces)
            edges = [e if e < 0 else 0.15 * e for e in edges]
        corners_near = _corners_of_form(points, faces) if ink else [()] * len(faces)
        fitted = [b for b in brushes if b.each]
        mixed = [b for b, one in zip(brushes, some) if "tints" in one]
        pieces = _pieces_of(points, faces) if fitted or mixed else ()
        many = len(fitted)
        spans = {p: ([1e18] * many, [-1e18] * many) for p in pieces}
        for piece, face in zip(pieces, faces):
            low, high = spans[piece]
            for i, b in enumerate(fitted):
                for v in face:
                    t = _dot(points[v], b.each)
                    low[i], high[i] = min(low[i], t), max(high[i], t)

        def turn_to(number, fitted=fitted, mixed=mixed, pieces=pieces, spans=spans):
            """The brushes that start anew on every piece."""
            for b, low, high in zip(fitted, *(spans[pieces[number]] if fitted else ((), ()))):
                b.fit[:] = low, high - low or 1e-9
            for b in mixed:
                b.own = _own(pieces[number], b.seed)

        if light:
            mine = {own: chart[1:] for own, chart in enumerate(charts, 1) if chart[0] == index}
            places, near = _carry((points, faces), copies[index], mine, ways)
            home = {v: number for number, face in enumerate(faces) for v in face}
            for number, (face, every) in enumerate(zip(faces, places)):
                turn_to(number)
                for own, flat in every:
                    full = [(u * size, (1 - t) * size, points[v], ways[v], hollows[v], edges[v],
                             even[v], n) for v, (u, t), n in zip(
                                 face, flat, shown[number] if baked else ways)]  # fmt: skip
                    for k in range(1, len(full) - 1):
                        fill((full[0], full[k], full[k + 1]), brushes, 2, keens[number],
                             corners_near[number], own)  # fmt: skip
            spots, sides = copies[index][:2]
            for own, (chart, *_) in mine.items():  # what is out of sight and was simplified away
                for f in chart:
                    n, full = _unit(_face_normal(spots, sides[f])), []
                    for v, (u, t) in zip(sides[f], corners[f]):
                        o = near.get(v)
                        same = o is not None and _dot(n, ways[o]) > 0.3
                        full.append((u * size, (1 - t) * size, spots[v], ways[o] if same else n,
                                     hollows[o] if o is not None else 0.5, 0.0,
                                     even[o] if same else n, n))  # fmt: skip
                    later.append((turn_to, home[o] if o is not None else 0, full, brushes, own))
            continue
        borders = defaultdict(list)
        for number, (face, places) in enumerate(zip(faces, corners)):
            turn_to(number)
            full = [
                (u * size, (1 - t) * size, points[v], ways[v], hollows[v], edges[v], even[v])
                for v, (u, t) in zip(face, places)
            ]
            for k in range(1, len(full) - 1):
                three = full[0], full[k], full[k + 1]
                fill(three, brushes, 2, keens[number], corners_near[number])
            for i, first in enumerate(full):
                second = full[(i + 1) % len(full)]
                key = frozenset(((round(first[0], 3), round(first[1], 3)),
                                 (round(second[0], 3), round(second[1], 3))))  # fmt: skip
                borders[key].append((first, second, keens[number]))
        for pair in borders.values():  # a rim of the same paint, against seams
            if len(pair) > 1:
                continue
            first, second, keen = pair[0]
            wx, wy = second[0] - first[0], second[1] - first[1]
            length = math.hypot(wx, wy) or 1e-9
            ox, oy = -wy / length * pad, wx / length * pad
            for ex, ey in ((ox, oy), (-ox, -oy)):
                third = (second[0] + ex, second[1] + ey, *second[2:])
                fourth = (first[0] + ex, first[1] + ey, *first[2:])
                fill((first, second, third), brushes, 1, keen)
                fill((first, third, fourth), brushes, 1, keen)

    def copied(i, j, r, c):
        if owner[i][j] != owner[r][c]:
            return False
        rows[i][j * 3 : j * 3 + 3] = rows[r][c * 3 : c * 3 + 3]
        for some in (heights, roughs, metals, *leans):
            if some:
                some[i][j] = some[r][c]
        if glows:
            glows[i][j * 3 : j * 3 + 3] = glows[r][c * 3 : c * 3 + 3]

    if light:
        _spread(done, 3, copied)
        for turn_to, number, full, brushes, own in later:
            turn_to(number)
            fill(full, brushes, 1, own=own)
        _spread(done, 4 * math.ceil(pad), copied)
        _soften(rows, owner)
    known = [
        row[c * 3 : c * 3 + 3] for row, d in zip(rows, done) for c in range(0, size, 37) if d[c]
    ]
    mean = bytes(sum(k[i] for k in known) // max(len(known), 1) for i in range(3))
    for row, marks in zip(rows, done):
        for column, mark in enumerate(marks):
            if not mark:
                row[column * 3 : column * 3 + 3] = mean
    out = {"colour": rows}
    if uneven or baked:
        unit = _texel(copies or meshes, uvs, size)
        out["normal"] = _normal_rows(heights, done, unit, leans if baked else None)
    for name, some in (("rough", roughs), ("metal", metals), ("glow", glows)):
        if some:
            out[name] = some
    return out


def ramp_maps(meshes, layers, light=(0.45, 1.0, 0.6), shade=0.6, shadow=(0.42, 0.3, 0.55),
              steps=0, fall=0.25, faces=False):  # fmt: skip
    """Texture coordinates and one tiny picture for models of many flat pieces: every piece
    takes one colour (the layers of paint, looked up at its middle) and each corner its place on
    that colour's ramp from shadow to light. So the light is painted in, thousands of pieces
    cost one small texture, and edges stay sharp however near one looks. ``steps``: hard steps
    instead of a soft ramp; ``fall``: how much darker the foot of a piece is than its top;
    ``faces``: a colour and one flat tone for every face, as low poly models have them.
    Returns (corners for each mesh, rows of the picture)."""
    every = [p for points, *_ in meshes for p in points]
    box = [(min(p[i] for p in every), max(p[i] for p in every)) for i in range(3)]
    long = max(b - a for a, b in box)
    normals = [_normals(points, some) for points, some, *_ in meshes]
    dark = _shadows(meshes, normals, long * 0.12) if shade else [[0.0] * len(m[0]) for m in meshes]
    sun, light = _sun_map(meshes, light) if shade else None, _unit(light)
    colours, chosen = {}, []
    for (points, sides, *_), ways, hollows, some in zip(meshes, normals, dark, layers):
        some = [some] if isinstance(some, dict) else some
        brushes = [_brush(one, box, None, (points, ways)) for one in some]
        pieces = [*range(len(sides))] if faces else _pieces_of(points, sides)
        groups = defaultdict(set)
        for piece, face in zip(pieces, sides):
            groups[piece].update(face)
        own = {}
        for number, (piece, group) in enumerate(sorted(groups.items())):
            middle = [sum(points[v][i] for v in group) / len(group) for i in range(3)]
            n = _unit([sum(ways[v][i] for v in group) + 1e-9 for i in range(3)])
            n = _unit(_face_normal(points, sides[piece])) if faces else n
            hollow = sum(hollows[v] for v in group) / len(group)
            r = g = b = 0.5
            for brush in brushes:
                brush.own = _own(number, brush.seed)
                if brush.each:
                    reach = [_dot(points[v], brush.each) for v in group]
                    brush.fit[:] = min(reach), (max(reach) - min(reach)) or 1e-9
                tint, w = brush(middle, n, hollow, 0.0)
                if w and tint:
                    r, g, b = r + (tint[0] - r) * w, g + (tint[1] - g) * w, b + (tint[2] - b) * w
                own_shift = brush.vary * w * ((_own(number, 77) % 1000) / 500 - 1) * 0.35
                r, g, b = (c * (1 + own_shift) if tint else c for c in (r, g, b))
            tall = [points[v][1] for v in group]
            own[piece] = ((r, g, b), min(tall), (max(tall) - min(tall)) or 1e-9)
        chosen.append((pieces, own))
    fine = 64
    while True:  # as many colours as fit side by side
        colours = {}
        for _, own in chosen:
            for tone, _, _ in own.values():
                key = tuple(round(max(0.0, min(1.0, c)) * fine) for c in tone)
                colours.setdefault(key, len(colours))
        if len(colours) <= 256 or fine <= 6:
            break
        fine = int(fine * 0.75)
    across = min(256, len(colours))
    out = []
    for (points, sides, *_), hollows, (pieces, own) in zip(meshes, dark, chosen):
        corners = []
        for piece, face in zip(pieces, sides):
            tone, foot, tall = own[piece]
            key = tuple(round(max(0.0, min(1.0, c)) * fine) for c in tone)
            u = (colours[key] % 256 + 0.5) / across
            n = _unit(_face_normal(points, face))
            places = []
            for v in face:
                p = points[v]
                lit = 0.62 + 0.26 * _dot(n, light) + 0.06 * n[1]
                lit += fall * ((p[1] - foot) / tall - 0.6) * (1 - abs(n[1]))
                lit -= shade * (0.75 * hollows[v] + (0.3 * sun(p, n, 2.0) if sun else 0.0))
                if steps:
                    lit = (math.floor(max(0.0, min(0.999, lit)) * steps) + 0.5) / steps
                places.append((u, max(0.02, min(0.98, lit))))
            if faces:
                places = [(u, sum(v for _, v in places) / len(places))] * len(places)
            corners.append(places)
        out.append(corners)
    deep, rows, tall = _rgb(shadow), [], 64
    names = sorted(colours, key=colours.get)[:across]
    wide = 4 if across <= 64 else 2 if across <= 128 else 1
    for y in range(tall):
        t = 1 - (y + 0.5) / tall
        row = bytearray()
        for key in names:
            tone = [c / fine for c in key]
            if t < 0.6:
                k = (0.6 - t) / 0.6
                tone = [c * (1 - k + k * d * 0.75) for c, d in zip(tone, deep)]
            else:
                k = (t - 0.6) / 0.4
                warm = (0.5, 0.42, 0.3)
                tone = [c + (1 - c) * k * (0.12 + w * 0.5 * c) for c, w in zip(tone, warm)]
            row += bytes(max(0, min(255, int(c * 255 + 0.5))) for c in tone) * wide
        rows.append(row)
    return out, rows


def _texel(meshes, uvs, size):
    """How long one point of the picture is on the model."""
    solid = flat = 0.0
    for (points, faces, *_), corners in zip(meshes, uvs):
        for face, places in zip(faces, corners):
            n = _face_normal(points, face)
            solid += math.sqrt(_dot(n, n)) / 2
            flat += abs(sum(a[0] * b[1] - b[0] * a[1]
                            for a, b in zip(places, places[1:] + places[:1]))) / 2  # fmt: skip
    return math.sqrt(solid / (flat or 1e-9)) / size


def _soften(rows, owner, step=26):
    """Without the stairs where two colours meet at an angle: each point there takes a part of
    its neighbours in the same chart."""
    size, green = len(rows), [bytes(row[1::3]) for row in rows]
    fresh = []
    for y in range(1, size - 1):
        line, over, under, own = green[y], green[y - 1], green[y + 1], owner[y]
        some = [x for x in range(1, size - 1)
                if abs(line[x] - line[x + 1]) + abs(line[x] - line[x - 1])
                + abs(line[x] - over[x]) + abs(line[x] - under[x]) > step and own[x]]  # fmt: skip
        for x in some:
            sums, many, mark = [4 * c for c in rows[y][x * 3 : x * 3 + 3]], 4, own[x]
            for i, j in ((y, x - 1), (y, x + 1), (y - 1, x), (y + 1, x)):
                if owner[i][j] == mark:
                    sums = [a + b for a, b in zip(sums, rows[i][j * 3 : j * 3 + 3])]
                    many += 1
            fresh.append((y, x, bytes(c // many for c in sums)))
    for y, x, colour in fresh:
        rows[y][x * 3 : x * 3 + 3] = colour


def _normal_rows(heights, done, unit, leans=None):
    """Heights as a normal map: red to the right, green up (OpenGL, as Roblox and Maya).
    ``leans``: slopes to the right and up that lie under them."""
    size, flat = len(heights), bytes((128, 128, 255))
    out = []
    for number, (line, marks) in enumerate(zip(heights, done)):
        above, below = max(number - 1, 0), min(number + 1, size - 1)
        up, down, over, under = heights[above], heights[below], done[above], done[below]
        row = bytearray(flat * size)
        for x, mark in enumerate(marks):
            if not mark:
                continue
            here = line[x]
            left = line[x - 1] if x and marks[x - 1] else here
            right = line[x + 1] if x + 1 < size and marks[x + 1] else here
            top, bottom = up[x] if over[x] else here, down[x] if under[x] else here
            a, b = (left - right) / 2 / unit, (bottom - top) / 2 / unit
            if leans:
                a, b = a + leans[0][number][x], b + leans[1][number][x]
            if a or b:
                long = 127.0 / math.sqrt(a * a + b * b + 1)
                row[x * 3 : x * 3 + 3] = bytes(
                    (int(128.5 + a * long), int(128.5 + b * long), int(128.5 + long))
                )
        out.append(row)
    return out


def png(rows, channels=3):
    """The bytes of a picture file, from rows of red, green and blue, or of one grey."""

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    kind = {3: 2, 1: 0}[channels]
    head = struct.pack(">IIBBBBB", len(rows[0]) // channels, len(rows), 8, kind, 0, 0, 0)
    data = zlib.compress(b"".join(b"\0" + bytes(row) for row in rows), 6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


def _layers_for(name, plan):
    """The layers whose pattern fits a name, in the order they are written in."""
    out = []
    for pattern, layers in plan.items():
        if fnmatch.fnmatchcase(name, pattern):
            out += [layers] if isinstance(layers, dict) else layers
    return out


def obj_text(objects, library=""):
    """An OBJ file of (name, points, faces, uvs or None, material name, normals or None, notes):
    uvs and normals for each corner of each face, each different one written once; ``notes``:
    lines of comment such as "pivot 0 1 0"."""
    lines, start, used, bent = ([f"mtllib {library}"] if library else []), 1, 1, 1
    for name, points, faces, uvs, paint, *more in objects:
        normals, notes = (*more, None, None)[:2]
        lines += [f"o {name}", *(f"# {note}" for note in notes or ())]
        lines += [f"v {x:.5f} {y:.5f} {z:.5f}" for x, y, z in points]
        places, ways = {}, {}
        rows = []
        for number, face in enumerate(faces):
            corners = []
            for i, v in enumerate(face):
                t = n = ""
                if uvs:
                    key = tuple(round(c, 5) + 0.0 for c in uvs[number][i])
                    t = places.setdefault(key, len(places)) + used
                if normals:
                    key = tuple(round(c, 3) + 0.0 for c in normals[number][i])
                    n = ways.setdefault(key, len(ways)) + bent
                corners.append(f"{v + start}/{t}/{n}".rstrip("/"))
            rows.append("f " + " ".join(corners))
        lines += ["vt {:.5f} {:.5f}".format(*c) for c in places]
        lines += ["vn {:.3f} {:.3f} {:.3f}".format(*c) for c in ways]
        lines += [f"usemtl {paint}"] if paint else []
        lines += rows
        start, used, bent = start + len(points), used + len(places), bent + len(ways)
    return "\n".join(lines) + "\n"


# --- In Maya ------------------------------------------------------------------------


@contextlib.contextmanager
def _not_undone():
    import maya.cmds as cmds

    undo = cmds.undoInfo(query=True, state=True)
    if undo:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        yield
    finally:
        if undo:
            cmds.undoInfo(stateWithoutFlush=True)


_model = ""  # what begin() called the model that this script builds


def begin(model):
    """The first line of a script that builds a whole model and is run again after each change:
    takes away what its last run left, and only that. A name that is taken by another object is
    then an error instead of a second "Head1". ``mine()`` are the objects of this model."""
    global _model
    import maya.cmds as cmds

    _model = str(model)
    for name in mine():
        if cmds.objExists(name):
            cmds.delete(name)
    return _model


def mine():
    """The objects that the model of ``begin`` has made up to now."""
    import maya.cmds as cmds

    marked = cmds.ls("*.devflowModel", objectsOnly=True) or []
    return [n for n in marked if cmds.getAttr(n + ".devflowModel") == _model]


def make(name, mesh, at=(0, 0, 0), turn=(0, 0, 0), material=None, soft=40, uvs=True):
    """Put (points, faces) or (points, faces, uvs) into the scene as one object; returns its
    name.

    Maya's own mesh class cannot be undone, so the object the user keeps is a copy made by
    an ordinary command: one Ctrl+Z still takes the whole script back."""
    import maya.api.OpenMaya as om
    import maya.cmds as cmds

    points, faces, *corners = mesh
    points = [_add(_turn(p, turn), at) for p in points]
    counts = [len(f) for f in faces]
    with _not_undone():
        shape = om.MFnMesh()
        made = shape.create(
            om.MPointArray([om.MPoint(*p) for p in points]), counts, [v for f in faces for v in f]
        )
        if corners:
            flat = [uv for face in corners[0] for uv in face]
            shape.setUVs([u for u, _ in flat], [v for _, v in flat])
            shape.assignUVs(counts, list(range(len(flat))))
        first = om.MFnDagNode(made).fullPathName()
    if cmds.objExists(name) and cmds.nodeType(name) == "standardSurface":
        cmds.rename(name, name + "_material")  # or Maya calls the mesh "Fur1", not "Fur"
    copy = cmds.duplicate(first, name=name)[0]
    with _not_undone():
        cmds.delete(first)
    if _model:
        if copy != name:
            cmds.delete(copy)
            raise ValueError(f"another object is called {name}: build this model in a new scene")
        cmds.addAttr(copy, longName="devflowModel", dataType="string")
        cmds.setAttr(copy + ".devflowModel", _model, type="string")
    cmds.sets(copy, edit=True, forceElement=material or "initialShadingGroup")
    cmds.polySoftEdge(copy, angle=soft, constructionHistory=False)
    tips = [f"{copy}.vtx[{v}]" for v in _tips(points, faces)]
    if tips:
        edges = cmds.polyListComponentConversion(tips, fromVertex=True, toEdge=True)
        cmds.polySoftEdge(edges, angle=0, constructionHistory=False)
    if uvs and not corners:
        cmds.polyAutoProjection(
            copy + ".f[*]", planes=6, layout=2, scaleMode=1, percentageSpace=0.2,
            constructionHistory=False,
        )  # fmt: skip
    cmds.select(clear=True)
    return copy


def _placed(function, edge=40):
    def shape(name, *given, at=(0, 0, 0), turn=(0, 0, 0), material=None, soft=edge, **more):
        return make(name, function(*given, **more), at, turn, material, soft)

    shape.__doc__ = function.__doc__
    return shape


tube = _placed(tube_mesh)
lathe = _placed(lathe_mesh)
loft = _placed(loft_mesh)
box = _placed(box_mesh)
ball = _placed(ball_mesh)
plate = _placed(plate_mesh)
skin = _placed(skin_mesh, 60)
sheet = _placed(sheet_mesh)
wing = _placed(wing_mesh)
cap = _placed(cap_mesh)
form = _placed(form_mesh, 32)
blade = _placed(blade_mesh, 32)
fang = _placed(fang_mesh, 60)
teeth = _placed(teeth_mesh, 60)
slab = _placed(slab_mesh, 24)
cage = _placed(cage_mesh, 32)
shell = _placed(shell_mesh)
ring = _placed(ring_mesh)
slash = _placed(slash_mesh)
ribbon = _placed(ribbon_mesh)
burst = _placed(burst_mesh)
bricks = _placed(bricks_mesh, 20)
fan = _placed(fan_mesh, 20)
fur = _placed(fur_mesh, 50)
merged = _join  # several (points, faces) as one, for `make`
chain = _placed(chain_mesh, 20)


def row(name, surface, path, material=None, soft=50, **more):
    """Pieces along a path on the object ``surface`` (or None); see row_mesh."""
    return make(name, row_mesh(_read(surface) if surface else None, path, **more),
                material=material, soft=soft)  # fmt: skip


def cover(name, surface, at, radius, material=None, soft=50, **more):
    """Pieces all over a region of the object ``surface``; see cover_mesh."""
    return make(name, cover_mesh(_read(surface), at, radius, **more), material=material, soft=soft)


def band(name, surface, at, way, material=None, soft=30, **more):
    """A strap, bracelet or collar around the object ``surface``; see band_mesh."""
    return make(name, band_mesh(_read(surface), at, way, **more), material=material, soft=soft)


def bands(name, surface, path, material=None, soft=30, **more):
    """Plates that lap over each other along the object ``surface``; see bands_mesh."""
    return make(name, bands_mesh(_read(surface), path, **more), material=material, soft=soft)


def eye(name, at, radius, colour=(0.95, 0.6, 0.1), lid_material=None, mirror=False, look=(0, 0, 1),
        **more):  # fmt: skip
    """A lively eye of white, iris, pupil, shine and lid; see eye_meshes. Returns the names."""
    paints = {
        "white": material("eye_white", (0.95, 0.95, 0.97), 0.15),
        "iris": material(name + "_colour", colour, 0.2),
        "pupil": material("eye_pupil", (0.015, 0.01, 0.02), 0.1),
        "shine": material("eye_shine", (1, 1, 1), 0.1, glow=1),
    }
    out = []
    for part, mesh in eye_meshes(radius, look, **more).items():
        mesh = ([_add(p, at) for p in mesh[0]], mesh[1])
        paint = paints.get(part, lid_material)
        side = "_L" if mirror else ""
        out.append(make(f"{name}_{part}{side}", mesh, material=paint, soft=60))
        if mirror:
            out.append(make(f"{name}_{part}_R", _flip(mesh), material=paint, soft=60))
    return out


def _read(name):
    import maya.api.OpenMaya as om

    chosen = om.MSelectionList()
    chosen.add(name)
    path = chosen.getDagPath(0)
    path.extendToShape()
    mesh = om.MFnMesh(path)
    counts, connects = mesh.getVertices()
    faces, at = [], 0
    for count in counts:
        faces.append(list(connects[at : at + count]))
        at += count
    return [(p.x, p.y, p.z) for p in mesh.getPoints(om.MSpace.kWorld)], faces


def _corners(name):
    """The texture coordinates of an object, for each face; None when it has none."""
    import maya.api.OpenMaya as om

    chosen = om.MSelectionList()
    chosen.add(name)
    path = chosen.getDagPath(0)
    path.extendToShape()
    mesh = om.MFnMesh(path)
    across, up = mesh.getUVs()
    counts, numbers = mesh.getAssignedUVs()
    if not len(numbers) or not all(counts):
        return None
    out, at = [], 0
    for count in counts:
        out.append([(across[n], up[n]) for n in numbers[at : at + count]])
        at += count
    return out


def _shown_normals(name):
    """The normals at the corners of each face as Maya shows them, hard and soft edges."""
    import maya.api.OpenMaya as om

    chosen = om.MSelectionList()
    chosen.add(name)
    path = chosen.getDagPath(0)
    path.extendToShape()
    mesh = om.MFnMesh(path)
    ways = [(n[0], n[1], n[2]) for n in mesh.getNormals(om.MSpace.kWorld)]
    counts, numbers = mesh.getNormalIds()
    out, at = [], 0
    for count in counts:
        out.append([ways[n] for n in numbers[at : at + count]])
        at += count
    return out


def _write(name, moved):
    import maya.cmds as cmds

    for number, place in moved.items():
        cmds.xform(f"{name}.vtx[{number}]", worldSpace=True, translation=place)


def push(name, at, radius, move=(0, 0, 0), swell=0.0, mirror=False):
    """Shape an object like clay; see push_points."""
    _write(name, push_points(*_read(name), at, radius, move, swell, mirror))


def stroke(name, path, radius, depth, pinch=0.4, mirror=False):
    """Press a crease into an object or raise a ridge along a path; see stroke_points.
    Returns the path as it lies on the object, to paint along it."""
    points, faces = _read(name)
    line = traced(points, _normals(points, faces), path)
    moved = stroke_points(points, faces, path, radius, depth, pinch, mirror)
    _write(name, moved)
    points = [moved.get(i, p) for i, p in enumerate(points)]
    return traced(points, _normals(points, faces), line[::4])


def trace(name, path, lift=0.0):
    """A path that only passes near an object, as it lies on it (``lift`` above it): for bands
    of light, seams, straps, plates."""
    points, faces = _read(name)
    normals = _normals(points, faces)
    line = traced(points, normals, path)
    return [_add(p, _nearest(points, normals, p)[1], lift) for p in line]


def pose(names, pivot, turn=(0, 0, 0), move=(0, 0, 0)):
    """Turn objects (names or patterns) about a point and move them: a head that looks aside, a
    leg that steps. After painting: the paint stays where it is. Joints go along."""
    import maya.cmds as cmds

    def moved(p):
        return _add(_add(_turn(_sub(p, pivot), turn), pivot), move)

    for name in cmds.ls(*([names] if isinstance(names, str) else names), type="transform") or []:
        joint = cmds.xform(name, query=True, worldSpace=True, rotatePivot=True)
        _write(name, dict(enumerate(map(moved, _read(name)[0]))))
        cmds.xform(name, worldSpace=True, pivots=moved(joint))


def roughen(name, amount, size=1.0, seed=1):
    """Give an object an uneven surface; see rough_points."""
    _write(name, rough_points(*_read(name), amount, size, seed))


def mirror(name, new_name, material=None):
    """A true mirror image across x = 0, with its normals outward and a scale of 1."""
    return make(new_name, _flip(_read(name)), material=material)


def material(name, colour, roughness=0.5, metal=0.0, glow=0.0, texture=None, normal=None,
             rough=None, metals=None, glows=None):  # fmt: skip
    """A material to give to ``material=``; ``colour``: three numbers from 0 to 1 or
    "#rrggbb"; ``texture``: a picture file instead of it; ``normal``, ``rough``, ``metals``
    and ``glows``: the picture files for the other parts of the surface. The same name again
    changes that material."""
    import maya.cmds as cmds

    group, tint = name + "SG", _rgb(colour)
    files = {"colour": texture, "normal": normal, "rough": rough, "metal": metals, "glow": glows}
    if cmds.objExists(group):
        node = (cmds.listConnections(group + ".surfaceShader") or [""])[0]
        if node and cmds.nodeType(node) == "standardSurface":
            values = [(".specularRoughness", [roughness], {}), (".metalness", [metal], {})]
            values += [(".baseColor", tint, {"type": "double3"}), (".emission", [glow], {})]
            values += [(".emissionColor", tint, {"type": "double3"})] * bool(glow)
            pictured = cmds.listConnections(node + ".emissionColor", source=True, destination=False)
            for channel, value, more in values:
                if channel == ".emission" and pictured:
                    continue  # its picture says how much
                if not cmds.listConnections(node + channel, source=True, destination=False):
                    cmds.setAttr(node + channel, *value, **more)
            _pictures(node, name, files)
        return group
    node = cmds.shadingNode("standardSurface", asShader=True, name=name)
    cmds.setAttr(node + ".baseColor", *tint, type="double3")
    cmds.setAttr(node + ".specularRoughness", roughness)
    cmds.setAttr(node + ".metalness", metal)
    if glow:
        cmds.setAttr(node + ".emission", glow)
        cmds.setAttr(node + ".emissionColor", *tint, type="double3")
    for kind, file in files.items():
        if file:
            _picture(node, name, file, kind)
    cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=group)
    cmds.connectAttr(node + ".outColor", group + ".surfaceShader", force=True)
    return group


def _picture(node, name, file, kind="colour"):
    import maya.cmds as cmds

    end = "" if kind == "colour" else "_" + kind
    picture = cmds.shadingNode(
        "file", asTexture=True, isColorManaged=True, name=name + end + "_file"
    )
    place = cmds.shadingNode("place2dTexture", asUtility=True, name=name + end + "_uv")
    cmds.connectAttr(place + ".outUV", picture + ".uvCoord", force=True)
    cmds.connectAttr(place + ".outUvFilterSize", picture + ".uvFilterSize", force=True)
    cmds.setAttr(picture + ".fileTextureName", file.replace(os.sep, "/"), type="string")
    if kind in ("normal", "rough", "metal"):  # numbers, not colours
        cmds.setAttr(picture + ".ignoreColorSpaceFileRules", True)
        cmds.setAttr(picture + ".colorSpace", "Raw", type="string")
    if kind == "normal":
        bump = cmds.shadingNode("bump2d", asUtility=True, name=name + "_bump")
        cmds.setAttr(bump + ".bumpInterp", 1)  # a normal map in tangent space
        cmds.connectAttr(picture + ".outAlpha", bump + ".bumpValue", force=True)
        cmds.connectAttr(bump + ".outNormal", node + ".normalCamera", force=True)
    elif kind == "glow":
        cmds.setAttr(node + ".emission", 1)
        cmds.connectAttr(picture + ".outColor", node + ".emissionColor", force=True)
    elif kind == "colour":
        cmds.connectAttr(picture + ".outColor", node + ".baseColor", force=True)
    else:
        target = ".specularRoughness" if kind == "rough" else ".metalness"
        cmds.connectAttr(picture + ".outColorR", node + target, force=True)


def _twins(names, meshes, layers):
    """Which objects are the mirror image of another one, made by ``mirror``: both take their
    paint from the same place of the picture, which is then twice as fine."""
    known = {name.rpartition("|")[2]: i for i, name in enumerate(names)}
    out = {}
    for name, i in known.items():
        first = known.get(name[:-1] + "L") if name.endswith("_R") else None
        if first is None or layers[first] != layers[i]:
            continue
        (points, faces), (others, sides) = meshes[first], meshes[i]
        if (
            len(points) == len(others)
            and all(f[::-1] == g for f, g in zip(faces, sides))
            and all(
                abs(p[0] + q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) < 1e-3
                for p, q in zip(points, others)
            )
        ):
            out[i] = first
    return out


def paint(plan, file, material_name="painted", size=1024, shade=0.6, shadow=(0.42, 0.3, 0.55),
          roughness=0.65, metal=0.0, within=None, triangles=None, fine=None, joints=(),
          bake=None, split=None):  # fmt: skip
    """Paint one texture for several objects and give it to them. ``plan``: {name or pattern
    such as "Horn_*": layers}; every pattern that fits an object adds its layers. ``file``:
    the PNG to write (whole path); beside it, when the layers ask for them, file_normal,
    file_rough, file_metal and file_glow. See paint_maps. Returns the names.

    The objects come out light: the paint is that of the full shape, then every triangle goes
    whose loss nobody sees. ``triangles``: room for all of them together; ``within``: how far the
    surface may move (0: leave the meshes as they are); ``fine``: {pattern: how much finer than
    the rest}, 2 for a face, 0.5 for a back; ``joints``: those of ``rig``, or [(place,
    radius)...], for a skin that bends. ``bake``: True puts the forms that go with the triangles
    into the normal map; without a word they are there when the paint has a relief. ``split``:
    {object: {name of a piece: (joint, way)}} parts a painted skin at its joints: see split_mesh.
    Each piece turns about its joint and hangs on the one that holds it; the paint runs on over
    the cut. {"Plates": "Body"} shares the plates out to the pieces of Body they stand on, as
    Neck_Plates and so on, for ``join``. The mirror image of an object is split like it."""
    names = _named(plan)
    meshes = [_read(name) for name in names]
    layers = [_layers_for(name.rpartition("|")[2], plan) for name in names]
    twins = _twins(names, meshes, layers)
    own = [i for i in range(len(names)) if i not in twins]
    light = [meshes[i] for i in own]
    if within != 0:
        light = lighten_meshes(light, within, triangles, _finer([names[i] for i in own], fine),
                               joints, [1 + (i in twins.values()) for i in own])  # fmt: skip
    parted, shorts = {}, [name.rpartition("|")[2] for name in names]
    for k, i in enumerate(own):
        cuts = (split or {}).get(shorts[i])
        if isinstance(cuts, dict) and within != 0:
            light[k], marks, held = split_mesh(*light[k][:2], cuts)
            parted[i] = marks, held, {name: place for name, (place, _) in cuts.items()}
    for k, i in enumerate(own):
        skin = (split or {}).get(shorts[i])
        if isinstance(skin, str) and shorts.index(skin) in parted:
            skin = shorts.index(skin)
            marks = _seated(light[k], light[own.index(skin)], parted[skin][0], shorts[i])
            parted[i] = marks, dict.fromkeys(filter(None, marks), ""), {}
    finer = _finer([names[i] for i in own], fine)
    corners, charts = _layout(light, scales=[max(0.5, min(2.0, f**0.6)) for f in finer])
    places = dict(zip(own, corners))
    made = paint_maps([meshes[i] for i in own], corners, [layers[i] for i in own], size, shade,
                      shadow, roughness, metal, within != 0 and (light, charts), bake)  # fmt: skip
    for i, mesh in zip(own, light):
        meshes[i] = mesh[:2]
    for number, first in twins.items():
        places[number] = [corners[::-1] for corners in places[first]]
        meshes[number] = _flip(meshes[first])
    uvs = [places[i] for i in range(len(names))]
    os.makedirs(os.path.dirname(os.path.abspath(file)), exist_ok=True)
    files = {}
    for kind, rows in made.items():
        stem, end = os.path.splitext(file)
        files[kind] = file if kind == "colour" else f"{stem}_{kind}{end}"
        with open(files[kind], "wb") as out:
            out.write(png(rows, 1 if kind in ("rough", "metal") else 3))
    group = _painted(material_name, files, roughness, metal)
    for number, first in twins.items():
        if first in parted:
            marks, held, places = parted[first]
            parted[number] = (
                [_right(m) for m in marks],
                {_right(name): _right(holder) for name, holder in held.items()},
                {_right(name): (-x, y, z) for name, (x, y, z) in places.items()},
            )
    return _replace(names, meshes, uvs, group, SOFT, parted)


def _seated(mesh, skin, marks, name):
    """For each face of loose pieces the piece of a split skin they stand on, as a name."""
    points, faces = mesh[:2]
    label = {v: mark for face, mark in zip(skin[1], marks) for v in face}
    some = [(skin[0][v], mark) for v, mark in label.items()]
    pieces, spots = _pieces_of(points, faces), defaultdict(set)
    for piece, face in zip(pieces, faces):
        spots[piece].update(face)
    home = {}
    for piece, own in spots.items():
        middle = [sum(points[v][i] for v in own) / len(own) for i in range(3)]
        home[piece] = min(some, key=lambda one: math.dist(one[0], middle))[1]
    return [f"{home[piece]}_{name}" if home[piece] else None for piece in pieces]


def _right(name):
    return name[:-2] + "_R" if name and name.endswith("_L") else name


def _finer(names, fine):
    shorts = (name.rpartition("|")[2] for name in names)
    return [max([v for k, v in (fine or {}).items() if fnmatch.fnmatchcase(short, k)] or [1])
            for short in shorts]  # fmt: skip


def lighten(names, within=None, triangles=None, fine=None, joints=()):
    """Take the triangles off objects (names or patterns) that nobody misses: flat areas, round
    ones finer than the eye, what lies inside other parts. Edges, outline, mirror symmetry and
    texture stay, nothing opens; see lighten_meshes. ``paint`` and ``tint`` do it by themselves;
    this is for objects with a plain material or from elsewhere. Returns the names."""
    import maya.cmds as cmds

    names = _named([names] if isinstance(names, str) else names)
    meshes, marks, groups = [], [], []
    for name in names:
        shape = cmds.listRelatives(name, shapes=True, fullPath=True)[0]
        group = (cmds.listConnections(shape, type="shadingEngine") or [None])[0]
        groups.append(group)
        meshes.append(_read(name))
        marks.append(_corners(name) if group and _pictured(group) else None)
    twins = {i: first for i, first in _twins(names, meshes, marks).items()}
    own = [i for i in range(len(names)) if i not in twins]
    light = lighten_meshes([(*meshes[i], marks[i]) if marks[i] else meshes[i] for i in own],
                           within, triangles, _finer([names[i] for i in own], fine), joints,
                           [1 + (i in twins.values()) for i in own])  # fmt: skip
    out = dict(zip(own, light))
    for i, first in twins.items():
        points, faces, *some = out[first]
        out[i] = (*_flip((points, faces)), *([c[::-1] for c in one] for one in some))
    new = []
    for i, name in enumerate(names):
        points, faces, *some = out[i]
        new += _replace([name], [(points, faces)], some or [None], groups[i], 50)
    return new


def drop_hidden(names):
    """Only what nobody can see goes: the faces of these objects (names or patterns) that lie
    inside other closed ones, such as a body under armour or the root of a horn. What is in sight
    does not move and no hole opens. Part of ``paint``, ``tint`` and ``lighten``."""
    spots = [p for name in _named([names] if isinstance(names, str) else names)
             for p in _read(name)[0]]  # fmt: skip
    return lighten(names, max(max(c) - min(c) for c in zip(*spots)) / 20000)


def _pictured(group):
    """Whether a shading group shows a picture, so that its corners matter."""
    import maya.cmds as cmds

    nodes = cmds.listConnections(group + ".surfaceShader") or []
    return not nodes or any(cmds.listConnections(node + plug) for node in nodes
                            for plug in (".baseColor", ".normalCamera", ".color"))  # fmt: skip


def _named(plan):
    """The mesh objects that fit the patterns of a plan."""
    import maya.cmds as cmds

    names = []
    for pattern in plan:
        for name in cmds.ls(pattern, type="transform") or []:
            shapes = cmds.listRelatives(name, shapes=True, fullPath=True) or []
            if shapes and cmds.nodeType(shapes[0]) == "mesh" and name not in names:
                names.append(name)
    if not names:
        raise ValueError("no object fits the names in the plan")
    return names


def _painted(material_name, files, roughness, metal):
    """The material with these pictures, new or with the changed files read again."""
    return material(material_name, (1, 1, 1), roughness, metal, texture=files["colour"],
                    normal=files.get("normal"), rough=files.get("rough"),
                    metals=files.get("metal"), glows=files.get("glow"))  # fmt: skip


def _pictures(node, name, files):
    """These pictures on a material that exists; a file that is there already is read again."""
    import maya.cmds as cmds

    for kind, one in files.items():
        picture = name + ("" if kind == "colour" else "_" + kind) + "_file"
        if not one:
            continue
        if not cmds.objExists(picture):
            _picture(node, name, one, kind)
            continue
        cmds.setAttr(picture + ".fileTextureName", one.replace(os.sep, "/"), type="string")
        with contextlib.suppress(RuntimeError):
            import maya.mel as mel

            mel.eval(f'AEfileTextureReloadCmd "{picture}.fileTextureName"')


def _replace(names, meshes, uvs, group, soft, parted=None):
    """The same objects made anew with texture coordinates and a material. ``parted``: {number of
    an object: (the name of the piece for each face, what holds each piece, its joint)}."""
    import maya.cmds as cmds

    out = []
    for number, (name, (points, faces), corners) in enumerate(zip(names, meshes, uvs)):
        parent = cmds.listRelatives(name, parent=True, fullPath=True)
        pivot = cmds.xform(name, query=True, worldSpace=True, rotatePivot=True)
        held_by_it = _set_free([name])
        cmds.delete(name)
        short = name.rpartition("|")[2]
        marks, held, joints = (parted or {}).get(number, ([None] * len(faces), {}, {}))
        made = []
        for piece in (None, *held):
            some = [f for f, mark in enumerate(marks) if mark == piece]
            if held and not some:
                continue
            known = {v: i for i, v in enumerate(sorted({v for f in some for v in faces[f]}))}
            if piece is None and not held:
                known = {v: v for v in range(len(points))}
            mesh = [points[v] for v in known], [[known[v] for v in faces[f]] for f in some]
            mesh = (*mesh, [corners[f] for f in some]) if corners else mesh
            new = make(piece or short, mesh, material=group, soft=soft)
            cmds.xform(new, worldSpace=True, pivots=joints.get(piece, pivot))
            over = held[piece] if piece else ""
            over = short if over is None else over or (parent and parent[0])
            made.append((new, over))
        for child in held_by_it:
            cmds.parent(child, made[0][0])
        out += [cmds.parent(new, over)[0].rpartition("|")[2] if over else new
                for new, over in made]  # fmt: skip
    cmds.select(clear=True)
    return out


def _set_free(names):
    """The objects that hang on ``names`` and are not among them, now under nothing: what is
    deleted takes along all below it."""
    import maya.cmds as cmds

    own, out = {name.rpartition("|")[2] for name in names}, []
    for name in names:
        for child in cmds.listRelatives(name, children=True, type="transform", fullPath=True) or []:
            if child.rpartition("|")[2] not in own:
                out.append(cmds.parent(child, world=True)[0].rpartition("|")[2])
    return out


def _thin(points, faces, thick):
    """1 for a solid part, up to 2 for a cloak or a lock: a coarse hull would show through it."""
    area = sum(math.sqrt(_dot(n, n)) for n in (_face_normal(points, f) for f in faces)) / 2
    return max(1.0, min(2.0, thick * area / max(2 * abs(_volume(points, faces)), 1e-9)))


def _bare(meshes, width):
    """Without the faces inside the figure, where nobody sees its line."""
    return [(points, [f for f in faces if min(deep[v] for v in f) < width])
            for (points, faces), deep in zip(meshes, buried(meshes))]  # fmt: skip


def outline(name, names, width=0.03, colour="#0d0812", triangles=None):
    """One hull around objects (names or patterns) that shows as a dark line around them; see
    outline_mesh. Make it last, and keep it a mesh of its own when you export. ``triangles``: how
    many it may have, at most 40 percent of what it wraps if you give no number; 0: as many as
    that, for a skin that bends."""
    import maya.cmds as cmds

    found = cmds.ls(*([names] if isinstance(names, str) else names), type="transform") or []
    found = [n for n in found if cmds.listRelatives(n, shapes=True)]
    if not found:
        raise ValueError("no object fits the names")
    ink = material("ink_line", colour, 1.0, glow=0.0)
    meshes = [_read(n) for n in found]
    if triangles != 0:
        most = triangles or 0.4 * sum(len(f) - 2 for _, faces in meshes for f in faces)
        fine = [_thin(*mesh, 3 * width) for mesh in meshes]
        light = lighten_meshes(meshes, width / 3, fine=fine)
        hull = _bare(light, width)
        count, left = (sum(len(faces) for _, faces in some) for some in (light, hull))
        if left > most:
            hull = _bare(lighten_meshes(meshes, None, most * count / left, fine), width)
        meshes = hull
    new = make(name, outline_mesh(meshes, width), material=ink, soft=180)
    shape = cmds.listRelatives(new, shapes=True, fullPath=True)[0]
    cmds.setAttr(shape + ".doubleSided", False)
    cmds.setAttr(shape + ".castsShadows", False)
    return new


def tint(plan, file, material_name="tinted", within=None, triangles=None, fine=None, **more):
    """Colour objects made of many flat pieces (bricks, fan, box, leaves, low poly): the plan of
    ``paint``, one colour for each piece with the light painted in; see ramp_maps. Seconds
    instead of a minute, one small texture for a whole map. ``within``, ``triangles`` and
    ``fine`` as in ``paint``; with faces=True nothing goes unless you say so."""
    names = _named(plan)
    meshes = [_read(name) for name in names]
    if within or triangles or (within is None and not more.get("faces")):  # each facet counts
        meshes = lighten_meshes(meshes, within, triangles, _finer(names, fine))
    layers = [_layers_for(name.rpartition("|")[2], plan) for name in names]
    corners, rows = ramp_maps(meshes, layers, **more)
    os.makedirs(os.path.dirname(os.path.abspath(file)), exist_ok=True)
    with open(file, "wb") as out:
        out.write(png(rows))
    group = _painted(material_name, {"colour": file}, 0.75, 0.0)
    return _replace(names, meshes, corners, group, 0 if more.get("faces") else 20)


def join(name, names, pivot=None, parent=None):
    """One object out of several (names or patterns) that share a material and move together; the
    others go. ``pivot``: the joint it turns about; ``parent``: the object that takes it along;
    without a word both are those of the first. What hung on the others hangs on it. ``save``
    writes both, and in Roblox they become joints."""
    import maya.cmds as cmds

    names = _named([names] if isinstance(names, str) else names)
    parts, corners = [_read(part) for part in names], [_corners(part) for part in names]
    groups = {}
    for part in names:
        shape = cmds.listRelatives(part, shapes=True, fullPath=True)[0]
        groups[part] = (cmds.listConnections(shape, type="shadingEngine") or [None])[0]
    group = groups[names[0]]
    other = [part for part in names if groups[part] != group]
    if other:
        raise ValueError(
            f"{names[0]} and {', '.join(other[:4])} have different materials: join only what one "
            "call of paint has painted together, or it shows the wrong picture"
        )
    pivot = pivot or cmds.xform(names[0], query=True, worldSpace=True, rotatePivot=True)
    parent = [parent] if parent else cmds.listRelatives(names[0], parent=True, fullPath=True)
    free = _set_free(names)
    for part in names:
        if cmds.objExists(part):
            cmds.delete(part)
    mesh = _join(parts)
    if all(corners):
        mesh = (*mesh, [face for some in corners for face in some])
    new = make(name, mesh, material=group, soft=SOFT)
    cmds.xform(new, worldSpace=True, pivots=pivot)
    for child in free:
        if not parent or child != parent[0].rpartition("|")[2]:
            cmds.parent(child, new)
    if parent and cmds.objExists(parent[0]):
        return cmds.parent(new, parent[0])[0].rpartition("|")[2]
    return new


def save(names, file):
    """Write objects as OBJ with their materials, normals, pivots and parents, for df.stage and
    for the tool studio_import_model. ``file``: the whole path. Returns it."""
    import maya.cmds as cmds

    objects, paints = [], {}
    for name in [names] if isinstance(names, str) else names:
        for node in [name, *(cmds.listRelatives(name, allDescendents=True, type="transform",
                                                fullPath=True) or [])]:  # fmt: skip
            shapes = cmds.listRelatives(node, shapes=True, fullPath=True) or []
            if not shapes or cmds.nodeType(shapes[0]) != "mesh":
                continue
            groups = cmds.listConnections(shapes[0], type="shadingEngine") or [""]
            points, faces = _read(node)
            short = node.rpartition("|")[2]
            pivot = cmds.xform(node, query=True, worldSpace=True, rotatePivot=True)
            notes = ["pivot {:.5f} {:.5f} {:.5f}".format(*pivot)]
            above = cmds.listRelatives(node, parent=True, fullPath=True)
            if above:
                notes.append(above[0].rpartition("|")[2])
            if short not in {one[0] for one in objects}:
                objects.append((short, points, faces, _corners(node), groups[0],
                                _shown_normals(node), notes))  # fmt: skip
            paints.setdefault(groups[0], None)
    known = {one[0] for one in objects}
    for *_, notes in objects:
        notes[1:] = [f"parent {above}" for above in notes[1:] if above in known]
    folder = os.path.dirname(os.path.abspath(file))
    os.makedirs(folder, exist_ok=True)
    lines = []
    for group in filter(None, paints):
        lines += _paint_lines(group, folder)
    library = os.path.splitext(os.path.basename(file))[0] + ".mtl"
    with open(os.path.join(folder, library), "w", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n")
    with open(file, "w", encoding="utf-8") as out:
        out.write(obj_text(objects, library))
    return file


def _paint_lines(group, folder):
    """What a shading group looks like, in the words of an MTL file."""
    import maya.cmds as cmds

    lines = [f"newmtl {group}"]
    nodes = cmds.listConnections(group + ".surfaceShader") or []
    if not nodes or cmds.nodeType(nodes[0]) != "standardSurface":
        return [*lines, "Kd 0.7 0.7 0.7"]
    node = nodes[0]
    tint = cmds.getAttr(node + ".baseColor")[0]
    lines.append("Kd {:.4f} {:.4f} {:.4f}".format(*tint))
    lines.append("Ns {:.0f}".format(250 * (1 - cmds.getAttr(node + ".specularRoughness"))))
    glow = cmds.getAttr(node + ".emission")
    if glow:
        lines.append("Ke {:.4f} {:.4f} {:.4f}".format(*(c * glow for c in tint)))
    bumps = cmds.listConnections(node + ".normalCamera") or []
    for word, plug in (
        ("map_Kd", node + ".baseColor"),
        ("norm", bumps[0] + ".bumpValue" if bumps else ""),
        ("map_Pr", node + ".specularRoughness"),
        ("map_Pm", node + ".metalness"),
        ("map_Ke", node + ".emissionColor"),
    ):
        pictures = (cmds.listConnections(plug, type="file") or []) if plug else []
        if pictures:
            file = cmds.getAttr(pictures[0] + ".fileTextureName")
            with contextlib.suppress(ValueError):  # another drive has no way from here to there
                file = os.path.relpath(file, folder)
            lines.append(f"{word} " + file.replace(os.sep, "/"))
    if not cmds.listConnections(node + ".metalness"):
        lines.append("Pm {:.3f}".format(cmds.getAttr(node + ".metalness")))
    return lines


def finish(names, group=None, pivot="base"):
    """Ready to export: no history, frozen transforms, pivot at the base or the centre."""
    import maya.cmds as cmds

    names = [names] if isinstance(names, str) else list(names)
    cmds.delete(names, constructionHistory=True)
    if group:
        names = [cmds.group(names, name=group)]
    for name in names:
        cmds.makeIdentity(name, apply=True, translate=True, rotate=True, scale=True, normal=0)
        x0, y0, z0, x1, y1, z1 = cmds.exactWorldBoundingBox(name)
        place = [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]
        if pivot == "base":
            up = 2 if cmds.upAxis(query=True, axis=True) == "z" else 1
            place[up] = (x0, y0, z0)[up]
        cmds.xform(name, worldSpace=True, pivots=place)
    cmds.select(clear=True)
    return names


# --- A skeleton for a skin that bends -------------------------------------------------


def shares(points, joints, names):
    """For each point the joints that move it: [(name, share)...], at most four, 1 in all.

    ``joints``: {name: (parent or None, place, way, soft)}: ``way`` points along the bone that
    turns there, ``soft`` is how far around the joint the skin bends. ``names``: the joints this
    skin may follow, the first one is where it hangs. A limb in one piece then bends like skin,
    and two pieces that meet at a joint stay together."""
    under = {n: [c for c in names if joints[c][0] == n] for n in names}
    ways = {n: _unit(joints[n][2]) for n in names}
    out = []
    for p in points:
        rest, found = [(names[0], 1.0)], []
        while rest:
            name, share = rest.pop()
            pulls = []
            for child in under[name]:
                _, place, _, soft = joints[child]
                t = (_dot(_sub(p, place), ways[child]) / max(soft, 1e-6) + 1) / 2
                t = 0.0 if t <= 0 else 1.0 if t >= 1 else t * t * (3 - 2 * t)
                if t:
                    pulls.append((child, t))
            total = sum(t for _, t in pulls)
            for child, t in pulls:
                rest.append((child, share * t / max(total, 1.0)))
            if total < 1:
                found.append((name, share * (1 - total)))
        found = sorted((f for f in found if f[1] > 0.004), key=lambda f: -f[1])[:4]
        whole = sum(f[1] for f in found)
        out.append([(name, share / whole) for name, share in found])
    return out


def rig(skins, joints, file, loose=None, faces=()):
    """Write a rig beside an OBJ of ``save``: the joints and what they pull, for df.figure.
    ``skins``: {object: names of joints} as in ``shares``; its "_outline" follows it. ``loose``:
    joints that swing by themselves (hair, cloth, a tail): {name: {"stiff", "drag", "fall"}}.
    ``faces``: names of other pictures for the object Head, as PNG beside it."""
    order = list(joints)
    out = {"joints": {n: [j[0], *(list(x) for x in j[1:3])] for n, j in joints.items()},
           "loose": loose or {}, "faces": list(faces), "skin": {}}  # fmt: skip
    for name, some in skins.items():
        for node in _named({name: None, name + "_outline": None}):
            out["skin"][node.rpartition("|")[2]] = [
                [round(v, 3) for joint, share in one for v in (order.index(joint), share)]
                for one in shares(_read(node)[0], joints, some)
            ]
    with open(file, "w", encoding="utf-8") as text:
        json.dump(out, text, separators=(",", ":"))
    return file
