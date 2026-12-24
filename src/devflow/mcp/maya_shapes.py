"""``shapes``: well-built geometry for the scripts DevFlow runs in Maya.

Maya's primitives give raw boxes and cylinders; a good model needs blended skins, tapering
limbs, soft edges. These functions make such parts in one call, always closed, with normals
outward and quads wherever the form allows, so that a script can spend its lines on the
design. The geometry is plain mathematics on lists; only what is below "In Maya" needs Maya.

DevFlow sends this file to Maya with the scripts that use it, so it imports nothing of DevFlow.
"""

from __future__ import annotations

import contextlib
import fnmatch
import heapq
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
    path, radii, sides=12, smooth=4, ends="round", twist=0.0, up=None, rings=0, depth=0.12
):
    """A limb, horn, tail, trunk, handle or cable along ``path``. ``radii``: one number, or
    one per path point; each a number or (width, height). Width is sideways and height is up;
    on a path that climbs steeply (an ear, a horn) width is along x and height front to back.
    ``rings``: that many growth rings, ``depth`` of the radius deep."""
    if up is None:
        rise = _unit(_sub(path[-1][:3], path[0][:3]))[1]
        up = (0, 0, 1) if abs(rise) > 0.75 else (0, 1, 0)
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(path)
    if len(radii) != len(path):
        raise ValueError("give one radius for each point of the path, or a single number")
    pairs = [r if isinstance(r, (list, tuple)) else (r, r) for r in radii]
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


def box_mesh(size, radius=0.05, segments=2):
    """A box with rounded edges and clean quads. ``size``: (x, y, z)."""
    half = [s / 2.0 for s in size]
    radius = min(radius, *(h * 0.999 for h in half))
    inner = [h - radius for h in half]
    lines = []
    for i in inner:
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


def _distance(part):
    """How far a point is from the surface of a part; negative inside."""
    if "size" in part:
        centre, angles = part["at"], part.get("turn")
        radius = min(part.get("radius", min(part["size"]) * 0.2), min(part["size"]) * 0.49)
        half = [s / 2.0 - radius for s in part["size"]]

        def box(p):
            q = _sub(p, centre)
            if angles:
                q = _turn(q, angles, back=True)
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
    if "path" in part:
        line = _spine(part)
        links = []
        for a, b in zip(line, line[1:]):
            way = _sub(b, a)
            links.append((a[:3], way, _dot(way, way) or 1e-9, a[3], b[3] - a[3]))

        def spine(p):
            best = 1e9
            for a, way, length, radius, more in links:
                x, y, z = p[0] - a[0], p[1] - a[1], p[2] - a[2]
                t = (x * way[0] + y * way[1] + z * way[2]) / length
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                x, y, z = x - way[0] * t, y - way[1] * t, z - way[2] * t
                d = math.sqrt(x * x + y * y + z * z) - radius - more * t
                best = d if d < best else best
            return best

        return spine
    centre, angles = part["at"], part.get("turn")
    radii = part["radius"]
    radii = tuple(radii) if isinstance(radii, (list, tuple)) else (radii,) * 3
    least = min(radii)

    def ball(p):
        q = _sub(p, centre)
        if angles:
            q = _turn(q, angles, back=True)
        near = [c / r for c, r in zip(q, radii)]
        k0 = math.sqrt(_dot(near, near))
        near = [c / r for c, r in zip(near, radii)]
        k1 = math.sqrt(_dot(near, near))
        return k0 * (k0 - 1.0) / k1 if k1 > 1e-9 else -least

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
    return _curve([(*p, r) for p, r in zip(path, radii)], 3)


def _reach(part):
    if "path" in part:
        line = _spine(part)
        return [(min(p[i] - p[3] for p in line), max(p[i] + p[3] for p in line)) for i in range(3)]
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
    for key in ("at", "to"):
        if key in part:
            twin[key] = (-part[key][0], part[key][1], part[key][2])
    if "path" in part:
        twin["path"] = [(-x, y, z) for x, y, z in part["path"]]
    if part.get("turn"):
        x, y, z = part["turn"]
        twin["turn"] = (x, -y, -z)
    return twin


def skin_mesh(parts, blend=0.3, detail=32, relax=3):
    """One closed skin of quads over balls, limbs and boxes that melt into each other.

    Each part is a dict: a ball ``{"at", "radius"}`` (one radius or three, with "turn" in
    degrees), a limb ``{"at", "to", "radius", "radius_to"}``, a bent limb ``{"path",
    "radii"}``, or a box ``{"at", "size", "radius", "turn"}``. "mirror": True adds its twin
    across x = 0; "cut": True takes it away; "blend" is its own softness where it joins.
    ``detail``: cells along the longest side.
    """
    for more in range(4):  # two surfaces inside one cell pinch together: a finer grid parts them
        points, faces = _skin(parts, blend, detail + 5 * more, relax)
        shared = defaultdict(int)
        for face in faces:
            for a, b in zip(face, [*face[1:], face[0]]):
                shared[(min(a, b), max(a, b))] += 1
        if all(times == 2 for times in shared.values()):
            break
    return points, faces


def _skin(parts, blend, detail, relax):
    every = []
    for part in parts:
        every.append(part)
        if part.get("mirror"):
            every.append(_mirrored(part))
    solid = [(p, _distance(p), p.get("blend", blend)) for p in every if not p.get("cut")]
    holes = [(p, _distance(p), p.get("blend", blend * 0.5)) for p in every if p.get("cut")]
    if not solid:
        raise ValueError("a skin needs at least one part that is not cut away")

    def field(p):
        total = None
        for _, distance, soft in solid:
            d = distance(p)
            if total is None:
                total = d
            else:
                h = max(soft - abs(total - d), 0.0) / soft if soft > 0 else 0.0
                total = min(total, d) - h * h * soft * 0.25
        for _, distance, soft in holes:
            d = -distance(p)
            h = max(soft - abs(total - d), 0.0) / soft if soft > 0 else 0.0
            total = max(total, d) + h * h * soft * 0.25
        return total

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

    # Most of the space is far from the skin: whole blocks are skipped after one look.
    values = {}
    block = 4
    for bx in range(0, counts[0] + 1, block):
        for by in range(0, counts[1] + 1, block):
            for bz in range(0, counts[2] + 1, block):
                middle = [s + (b + block / 2.0) * cell for s, b in zip(start, (bx, by, bz))]
                far = field(middle)
                if abs(far) > block * cell * 1.8 + blend:
                    values[(bx // block, by // block, bz // block)] = far
    known = {}

    def value(x, y, z):
        far = values.get((x // block, y // block, z // block))
        if far is not None:
            return far
        key = (x, y, z)
        if key not in known:
            known[key] = field([s + c * cell for s, c in zip(start, key)])
        return known[key]

    corners = [(i & 1, i >> 1 & 1, i >> 2 & 1) for i in range(8)]
    sides = [(a, b) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]
    points, numbers, faces = [], {}, []
    for x in range(counts[0]):
        for y in range(counts[1]):
            for z in range(counts[2]):
                if (
                    (x // block, y // block, z // block) in values
                    and x % block < block - 1
                    and (y % block < block - 1 and z % block < block - 1)
                ):
                    continue
                v = [value(x + a, y + b, z + c) for a, b, c in corners]
                inside = sum(1 for d in v if d < 0)
                if inside in (0, 8):
                    continue
                total, crossed = [0.0, 0.0, 0.0], 0
                for a, b in sides:
                    if (v[a] < 0) != (v[b] < 0):
                        t = v[a] / (v[a] - v[b])
                        for i in range(3):
                            total[i] += corners[a][i] + (corners[b][i] - corners[a][i]) * t
                        crossed += 1
                numbers[(x, y, z)] = len(points)
                at = (x, y, z)
                points.append(
                    tuple(start[i] + (at[i] + total[i] / crossed) * cell for i in range(3))
                )
    for x, y, z in numbers:
        here = value(x, y, z) < 0
        for axis in range(3):
            step = [0, 0, 0]
            step[axis] = 1
            if here == (value(x + step[0], y + step[1], z + step[2]) < 0):
                continue
            u, w = (axis + 1) % 3, (axis + 2) % 3
            face = []
            for da, db in ((1, 1), (0, 1), (0, 0), (1, 0)):
                at = [x, y, z]
                at[u] -= da
                at[w] -= db
                face.append(numbers.get(tuple(at)))
            if None not in face:
                faces.append(face if here else face[::-1])

    def settle(p):
        """Onto the skin itself, along the steepest way."""
        e = cell * 0.05
        d = field(p)
        slope = [field([c + (e if i == k else 0.0) for i, c in enumerate(p)]) - d for k in range(3)]
        size = math.sqrt(_dot(slope, slope))
        if size < 1e-12:
            return p
        move = max(-cell * 0.5, min(cell * 0.5, d / (size / e)))
        return _add(p, slope, -move / size)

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
        points = [settle(p) for p in points]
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
    return out


def _spike():
    path = [(0, -0.18, 0), (0, 0.3, 0.02), (0, 0.7, 0.12), (0, 1.0, 0.32)]
    return tube_mesh(path, [0.5, 0.36, 0.18, 0.02], sides=8, smooth=2, ends="flat")


def _back_plate():
    shape = [(-0.45, -0.15), (-0.5, 0.2), (-0.2, 0.7), (0.15, 1.0), (0.3, 0.6), (0.5, 0.15)]
    points, faces = plate_mesh([*shape, (0.42, -0.15)], 0.36, 0.1)
    return [(z, y, x) for x, y, z in points], [f[::-1] for f in faces]


def _scale():
    path = [(0, -0.12, -0.25), (0, 0.16, 0.1), (0, 0.22, 0.5), (0, 0.16, 0.85)]
    return tube_mesh(path, [(0.4, 0.12), (0.52, 0.17), (0.42, 0.13), (0.03, 0.03)], 8, 2)


def _tuft():
    lock = [(0, -0.12, -0.1), (0, 0.22, 0.2), (0, 0.4, 0.62), (0, 0.34, 1.05)]
    out = []
    for turn, size in ((0, 1.0), (-34, 0.72), (32, 0.78)):
        points, faces = tube_mesh(lock, [(0.3, 0.2), (0.27, 0.17), (0.15, 0.1), 0.01], 8, 2)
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
             up=None, mirror=False):  # fmt: skip
    """``count`` pieces along ``path`` on a surface: spines down a back, teeth, a mane, plates,
    feathers. ``surface``: the mesh they stand on, or None with ``up`` for the way they point.
    ``size``: (width, height, length); ``swell``: how it changes from the first to the last;
    ``lean``: degrees towards the end of the path."""
    form, size = _piece(piece), _three(size)
    line = _resample(_curve(path, 6), max(count - 1, 1))
    normals = _normals(*surface) if surface else None
    out = []
    for i, p in enumerate(line[:count]):
        way = _sub(line[min(i + 1, len(line) - 1)], line[max(i - 1, 0)])
        place, normal = _nearest(surface[0], normals, p) if surface else (p, up or (0, 1, 0))
        x, y, z = _frame(normal, way)
        angle = math.radians(lean)
        y, z = (
            _add(_add((0, 0, 0), y, math.cos(angle)), z, math.sin(angle)),
            _add(_add((0, 0, 0), z, math.cos(angle)), y, -math.sin(angle)),
        )
        grow = _along([(v, 0, 0) for v in swell], i / float(max(count - 1, 1)))[0]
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
    for first in range(len(faces)):
        if done[first]:
            continue
        way = side[first]
        out = _SIDES[way]
        right = (0, 0, -out[0]) if out[0] else (1, 0, 0) if out[1] else (out[2], 0, 0)
        over = _cross(out, right)
        long = math.sqrt(sum(_dot(n, n) for n in [_face_normal(points, faces[first])])) / 2
        cell = max(math.sqrt(long), 1e-6)
        filled = defaultdict(list)
        chart, queue = [], [first]
        done[first] = True
        while queue:
            number = queue.pop()
            face = faces[number]
            middle = [sum(points[v][i] for v in face) / len(face) for i in range(3)]
            u, v, deep = _dot(middle, right), _dot(middle, over), _dot(middle, out)
            key = ((math.floor(u / cell)), (math.floor(v / cell)))
            if any(abs(deep - d) > 3 * cell for d in filled[key]):
                done[number] = False  # it would lie over a part that is already there
                continue
            filled[key].append(deep)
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
    pieces = []  # width, height, mesh, {vertex: (u, v)}, faces
    for number, (points, faces, *_) in enumerate(meshes):
        for chart, right, over in _charts(points, faces):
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
            pieces.append((*((tall, wide) if turn else (wide, tall)), number, flat, chart))
    pieces.sort(key=lambda p: -p[1])
    area = sum(p[0] * p[1] for p in pieces)
    side = max(math.sqrt(area), max(p[0] for p in pieces), 1e-6)

    def packed(side):
        gap, places = side * padding, []
        x = y = gap
        shelf = 0.0
        for wide, tall, *_ in pieces:
            if x + wide + gap > side:
                x, y, shelf = gap, y + shelf + gap, 0.0
            if y + tall + gap > side or x + wide + gap > side:
                return None
            places.append((x, y))
            x += wide + gap
            shelf = max(shelf, tall)
        return places

    places = packed(side)
    while places is None:
        side *= 1.02
        places = packed(side)
    out = [[None] * len(faces) for _, faces, *_ in meshes]
    for (_, _, number, flat, chart), (x, y) in zip(pieces, places):
        faces = meshes[number][1]
        for f in chart:
            out[number][f] = [((flat[v][0] + x) / side, (flat[v][1] + y) / side) for v in faces[f]]
    return out


# --- painting ---------------------------------------------------------------------------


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


def _brush(layer, box):
    """(p, normal, hollow, edge) -> colour and strength, for one layer of paint."""
    known = {
        "colour", "colours", "along", "from", "to", "at", "radius", "soft", "mirror", "path",
        "facing", "spots", "cover", "seed", "stripes", "wave", "hollow", "edge", "amount",
    }  # fmt: skip
    if set(layer) - known:
        raise ValueError(f"unknown in a layer of paint: {', '.join(sorted(set(layer) - known))}")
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

        both = layer.get("mirror")
        way_along = _progress(layer["path"]) if follows else None

        def tint(p):
            x = abs(p[0]) if both else p[0]
            if way_along:
                return shade(way_along((x, p[1], p[2])))
            return shade((x * axis[0] + p[1] * axis[1] + p[2] * axis[2] - first) / span)
    else:
        flat = _rgb(layer["colour"])

        def tint(p):
            return flat

    masks = []
    if "at" in layer:
        reaches = _three(layer.get("radius", 0.5))
        rim = _ramp(1.0, 1.0 - soft)
        centres = [layer["at"]]
        if layer.get("mirror"):
            centres.append((-layer["at"][0], layer["at"][1], layer["at"][2]))

        def spot(p, n, h, e):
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

        def drawn(p, n, h, e):
            d = line(p)
            if layer.get("mirror"):
                d = min(d, line((-p[0], p[1], p[2])))
            return rim2(d / wide) if d < wide else 0.0

        masks.append(drawn)
    if "facing" in layer:
        way, turned = _unit(layer["facing"]), _ramp(0.5 - soft, 0.5 + soft * 0.4)
        masks.append(lambda p, n, h, e: turned(n[0] * way[0] + n[1] * way[1] + n[2] * way[2]))
    seed = layer.get("seed", 1)
    if "spots" in layer:
        size, edge = float(layer["spots"]), 1 - 2 * layer.get("cover", 0.35)
        rim3 = _ramp(edge * 0.55 - soft * 0.12, edge * 0.55 + soft * 0.12)
        masks.append(lambda p, n, h, e: rim3(_noise([c / size for c in p], seed)))
    if "stripes" in layer:
        gap, wave = float(layer["stripes"]), layer.get("wave", 0.3)
        thick = 1 - 2 * layer.get("cover", 0.4)
        rim4 = _ramp(thick - soft * 0.4, thick + soft * 0.4)

        def striped(p, n, h, e):
            t = _dot(p, axis) / gap + wave * _noise([c / gap * 0.7 for c in p], seed)
            return rim4(math.cos(2 * math.pi * t))

        masks.append(striped)
    if "hollow" in layer:
        masks.append(lambda p, n, h, e: min(1.0, h * layer["hollow"]))
    if "edge" in layer:
        masks.append(lambda p, n, h, e: min(1.0, e * layer["edge"]))

    def brush(p, n, h, e):
        weight = amount
        for mask in masks:
            weight *= mask(p, n, h, e)
            if weight <= 0.004:
                return None, 0.0
        return tint(p), weight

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


def _bends(points, faces, normals):
    """How far each vertex stands out (up to 1) against the ones around it."""
    near = _neighbours(faces)
    out = []
    for number, p in enumerate(points):
        others = near[number]
        if not others:
            out.append(0.0)
            continue
        middle = [sum(points[o][i] for o in others) / len(others) for i in range(3)]
        edge = sum(math.dist(points[o], p) for o in others) / len(others) or 1e-9
        out.append(max(0.0, min(1.0, 3.5 * _dot(_sub(p, middle), normals[number]) / edge - 0.25)))
    return out


def paint_texture(meshes, uvs, layers, size=1024, shade=0.6, shadow=(0.42, 0.3, 0.55)):
    """The picture, as rows of bytes from the top, for ``meshes`` with ``uvs``; ``layers``:
    for each mesh its list of layers. ``shade``: how strongly hollows are darkened towards
    ``shadow`` and what faces the light is lifted."""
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

    def dot(row, column, brushes, p, n, hollow, edge, mark):
        r = g = b = 0.5
        for brush in brushes:
            tint, w = brush(p, n, hollow, edge)
            if w:
                r, g, b = r + (tint[0] - r) * w, g + (tint[1] - g) * w, b + (tint[2] - b) * w
        if shade:
            w = min(0.85, hollow * shade)
            r, g, b = (
                r * (1 - w + w * deep[0]),
                g * (1 - w + w * deep[1]),
                b * (1 - w + w * deep[2]),
            )
            lift = shade * (0.16 * n[1] + 0.12 * edge)
            if lift > 0:
                r, g, b = r + (1 - r) * lift, g + (1 - g) * lift, b + (1 - b) * lift
            else:
                r, g, b = r * (1 + lift), g * (1 + lift), b * (1 + lift * 0.6)
        at = column * 3
        rows[row][at : at + 3] = bytes(
            0 if c <= 0 else 255 if c >= 1 else int(c * 255 + 0.5) for c in (r, g, b)
        )
        done[row][column] = mark

    def fill(corners, brushes, mark):
        """One triangle; each corner is (x, y, place, normal, hollow, edge)."""
        (ax, ay, *a), (bx, by, *b), (cx, cy, *c) = corners
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-9:
            return
        for row in range(max(0, int(min(ay, by, cy) - 0.5)), min(size, int(max(ay, by, cy)) + 2)):
            y = row + 0.5
            for column in range(
                max(0, int(min(ax, bx, cx) - 0.5)), min(size, int(max(ax, bx, cx)) + 2)
            ):
                if done[row][column] >= mark:
                    continue
                x = column + 0.5
                v = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / area
                w = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / area
                u = 1 - v - w
                if u < -1e-6 or v < -1e-6 or w < -1e-6:
                    continue
                p = [a[0][i] * u + b[0][i] * v + c[0][i] * w for i in range(3)]
                n = [a[1][i] * u + b[1][i] * v + c[1][i] * w for i in range(3)]
                hollow = a[2] * u + b[2] * v + c[2] * w
                edge = a[3] * u + b[3] * v + c[3] * w
                dot(row, column, brushes, p, n, hollow, edge, mark)

    pad = max(2.0, size / 340.0)
    for (points, faces, *_), corners, some, ways, hollows in zip(
        meshes, uvs, layers, normals, dark
    ):
        brushes = [_brush(one, box) for one in some]
        edges = _bends(points, faces, ways)
        borders = defaultdict(list)
        for face, places in zip(faces, corners):
            full = [
                (u * size, (1 - t) * size, points[v], ways[v], hollows[v], edges[v])
                for v, (u, t) in zip(face, places)
            ]
            for k in range(1, len(full) - 1):
                fill((full[0], full[k], full[k + 1]), brushes, 2)
            for i, first in enumerate(full):
                second = full[(i + 1) % len(full)]
                key = frozenset(((round(first[0], 3), round(first[1], 3)),
                                 (round(second[0], 3), round(second[1], 3))))  # fmt: skip
                borders[key].append((first, second))
        for pair in borders.values():  # a rim of the same paint, against seams
            if len(pair) > 1:
                continue
            first, second = pair[0]
            wx, wy = second[0] - first[0], second[1] - first[1]
            length = math.hypot(wx, wy) or 1e-9
            ox, oy = -wy / length * pad, wx / length * pad
            for ex, ey in ((ox, oy), (-ox, -oy)):
                third = (second[0] + ex, second[1] + ey, *second[2:])
                fourth = (first[0] + ex, first[1] + ey, *first[2:])
                fill((first, second, third), brushes, 1)
                fill((first, third, fourth), brushes, 1)
    known = [
        row[c * 3 : c * 3 + 3] for row, d in zip(rows, done) for c in range(0, size, 37) if d[c]
    ]
    mean = bytes(sum(k[i] for k in known) // max(len(known), 1) for i in range(3))
    for row, marks in zip(rows, done):
        for column, mark in enumerate(marks):
            if not mark:
                row[column * 3 : column * 3 + 3] = mean
    return rows


def png(rows):
    """The bytes of a picture file, from rows of red, green and blue."""

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    head = struct.pack(">IIBBBBB", len(rows[0]) // 3, len(rows), 8, 2, 0, 0, 0)
    data = zlib.compress(b"".join(b"\0" + bytes(row) for row in rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


def _layers_for(name, plan):
    """The layers whose pattern fits a name, in the order they are written in."""
    out = []
    for pattern, layers in plan.items():
        if fnmatch.fnmatchcase(name, pattern):
            out += [layers] if isinstance(layers, dict) else layers
    return out


def obj_text(objects, library=""):
    """An OBJ file of (name, points, faces, uvs or None, material name)."""
    lines, start, used = ([f"mtllib {library}"] if library else []), 1, 1
    for name, points, faces, uvs, paint in objects:
        lines += [f"o {name}", *(f"v {x:.5f} {y:.5f} {z:.5f}" for x, y, z in points)]
        if uvs:
            lines += [f"vt {u:.5f} {v:.5f}" for face in uvs for u, v in face]
        lines += [f"usemtl {paint}"] if paint else []
        for face in faces:
            corners = []
            for v in face:
                corners.append(f"{v + start}/{used}" if uvs else f"{v + start}")
                used += 1 if uvs else 0
            lines.append("f " + " ".join(corners))
        start += len(points)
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
    copy = cmds.duplicate(first, name=name)[0]
    with _not_undone():
        cmds.delete(first)
    cmds.sets(copy, edit=True, forceElement=material or "initialShadingGroup")
    cmds.polySoftEdge(copy, angle=soft, constructionHistory=False)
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
shell = _placed(shell_mesh)
ring = _placed(ring_mesh)
slash = _placed(slash_mesh)
ribbon = _placed(ribbon_mesh)
burst = _placed(burst_mesh)


def row(name, surface, path, material=None, soft=50, **more):
    """Pieces along a path on the object ``surface`` (or None); see row_mesh."""
    return make(name, row_mesh(_read(surface) if surface else None, path, **more),
                material=material, soft=soft)  # fmt: skip


def cover(name, surface, at, radius, material=None, soft=50, **more):
    """Pieces all over a region of the object ``surface``; see cover_mesh."""
    return make(name, cover_mesh(_read(surface), at, radius, **more), material=material, soft=soft)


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


def roughen(name, amount, size=1.0, seed=1):
    """Give an object an uneven surface; see rough_points."""
    _write(name, rough_points(*_read(name), amount, size, seed))


def mirror(name, new_name, material=None):
    """A true mirror image across x = 0, with its normals outward and a scale of 1."""
    return make(new_name, _flip(_read(name)), material=material)


def material(name, colour, roughness=0.5, metal=0.0, glow=0.0, texture=None):
    """A material to give to ``material=``; ``colour``: three numbers from 0 to 1 or
    "#rrggbb"; ``texture``: a picture file instead of it."""
    import maya.cmds as cmds

    group = name + "SG"
    if cmds.objExists(group):
        return group
    tint = _rgb(colour)
    node = cmds.shadingNode("standardSurface", asShader=True, name=name)
    cmds.setAttr(node + ".baseColor", *tint, type="double3")
    cmds.setAttr(node + ".specularRoughness", roughness)
    cmds.setAttr(node + ".metalness", metal)
    if glow:
        cmds.setAttr(node + ".emission", glow)
        cmds.setAttr(node + ".emissionColor", *tint, type="double3")
    if texture:
        _picture(node, name, texture)
    cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=group)
    cmds.connectAttr(node + ".outColor", group + ".surfaceShader", force=True)
    return group


def _picture(node, name, file):
    import maya.cmds as cmds

    picture = cmds.shadingNode("file", asTexture=True, isColorManaged=True, name=name + "_file")
    place = cmds.shadingNode("place2dTexture", asUtility=True, name=name + "_uv")
    cmds.connectAttr(place + ".outUV", picture + ".uvCoord", force=True)
    cmds.connectAttr(place + ".outUvFilterSize", picture + ".uvFilterSize", force=True)
    cmds.setAttr(picture + ".fileTextureName", file.replace(os.sep, "/"), type="string")
    cmds.connectAttr(picture + ".outColor", node + ".baseColor", force=True)


def paint(plan, file, material_name="painted", size=1024, shade=0.6, shadow=(0.42, 0.3, 0.55),
          roughness=0.65):  # fmt: skip
    """Paint one texture for several objects and give it to them. ``plan``: {name or pattern
    such as "Horn_*": layers}; every pattern that fits an object adds its layers. ``file``:
    the PNG to write (whole path). See paint_texture. Returns the names."""
    import maya.cmds as cmds

    names = []
    for pattern in plan:
        for name in cmds.ls(pattern, type="transform") or []:
            shapes = cmds.listRelatives(name, shapes=True, fullPath=True) or []
            if shapes and cmds.nodeType(shapes[0]) == "mesh" and name not in names:
                names.append(name)
    if not names:
        raise ValueError("no object fits the names in the plan")
    meshes = [_read(name) for name in names]
    uvs = unwrap(meshes)
    layers = [_layers_for(name.rpartition("|")[2], plan) for name in names]
    rows = paint_texture(meshes, uvs, layers, size, shade, shadow)
    os.makedirs(os.path.dirname(os.path.abspath(file)), exist_ok=True)
    with open(file, "wb") as out:
        out.write(png(rows))
    group = material_name + "SG"
    if cmds.objExists(group):
        cmds.setAttr(material_name + "_file.fileTextureName", file.replace(os.sep, "/"),
                     type="string")  # fmt: skip
        with contextlib.suppress(RuntimeError):  # read the changed picture again
            import maya.mel as mel

            mel.eval(f'AEfileTextureReloadCmd "{material_name}_file.fileTextureName"')
    else:
        material(material_name, (1, 1, 1), roughness, texture=file)
    out = []
    for name, (points, faces), corners in zip(names, meshes, uvs):
        parent = cmds.listRelatives(name, parent=True, fullPath=True)
        pivot = cmds.xform(name, query=True, worldSpace=True, rotatePivot=True)
        cmds.delete(name)
        short = name.rpartition("|")[2]
        new = make(short, (points, faces, corners), material=group, soft=50)
        cmds.xform(new, worldSpace=True, pivots=pivot)
        out.append(cmds.parent(new, parent[0])[0] if parent else new)
    cmds.select(clear=True)
    return out


def join(name, names):
    """One object out of several that share a material and move together; the others go."""
    import maya.cmds as cmds

    parts, corners = [], []
    for part in names:
        parts.append(_read(part))
        corners.append(_corners(part))
    first = cmds.listRelatives(names[0], shapes=True, fullPath=True)[0]
    group = (cmds.listConnections(first, type="shadingEngine") or [None])[0]
    cmds.delete(list(names))
    mesh = _join(parts)
    if all(corners):
        mesh = (*mesh, [face for some in corners for face in some])
    return make(name, mesh, material=group, soft=50)


def save(names, file):
    """Write objects as OBJ with their materials, for df.stage or another program; Roblox
    Studio imports it too. ``file``: the whole path. Returns it."""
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
            objects.append((short, points, faces, _corners(node), groups[0]))
            paints.setdefault(groups[0], None)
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
    pictures = cmds.listConnections(node + ".baseColor", type="file") or []
    if pictures:
        file = cmds.getAttr(pictures[0] + ".fileTextureName")
        with contextlib.suppress(ValueError):  # another drive has no way from here to there
            file = os.path.relpath(file, folder)
        lines.append("map_Kd " + file.replace(os.sep, "/"))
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
