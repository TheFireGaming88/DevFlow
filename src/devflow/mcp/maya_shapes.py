"""``shapes``: well-built geometry for the scripts DevFlow runs in Maya.

Maya's primitives give raw boxes and cylinders; a good model needs blended skins, tapering
limbs, soft edges. These functions make such parts in one call, always closed, with normals
outward and quads wherever the form allows, so that a script can spend its lines on the
design. The geometry is plain mathematics on lists; only what is below "In Maya" needs Maya.

DevFlow sends this file to Maya with the scripts that use it, so it imports nothing of DevFlow.
"""

from __future__ import annotations

import math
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


def tube_mesh(path, radii, sides=12, smooth=4, ends="round", twist=0.0, up=(0, 1, 0)):
    """A limb, horn, tail, trunk, handle or cable along ``path``. ``radii``: one number, or
    one per path point; each a number or (width, height)."""
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(path)
    if len(radii) != len(path):
        raise ValueError("give one radius for each point of the path, or a single number")
    pairs = [r if isinstance(r, (list, tuple)) else (r, r) for r in radii]
    line = _curve([(*p, *r) for p, r in zip(path, pairs)], smooth)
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
    for h, i in zip(half, inner):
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


def _reach(part):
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
    if part.get("turn"):
        x, y, z = part["turn"]
        twin["turn"] = (x, -y, -z)
    return twin


def skin_mesh(parts, blend=0.3, detail=32, relax=3):
    """One closed skin of quads over balls, limbs and boxes that melt into each other.

    Each part is a dict: a ball ``{"at", "radius"}`` (one radius or three, with "turn" in
    degrees), a limb ``{"at", "to", "radius", "radius_to"}``, or a box ``{"at", "size",
    "radius", "turn"}``. "mirror": True adds its twin across x = 0; "cut": True takes it
    away; "blend" is its own softness where it joins. ``detail``: cells along the longest side.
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

    near = defaultdict(set)
    for face in faces:
        for a, b in zip(face, [*face[1:], face[0]]):
            near[a].add(b)
            near[b].add(a)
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


# --- In Maya ------------------------------------------------------------------------


def make(name, mesh, at=(0, 0, 0), turn=(0, 0, 0), material=None, soft=40, uvs=True):
    """Put (points, faces) into the scene as one object; returns its name.

    Maya's own mesh class cannot be undone, so the object the user keeps is a copy made by
    an ordinary command: one Ctrl+Z still takes the whole script back."""
    import maya.api.OpenMaya as om
    import maya.cmds as cmds

    points, faces = mesh
    points = [_add(_turn(p, turn), at) for p in points]
    undo = cmds.undoInfo(query=True, state=True)
    if undo:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        made = om.MFnMesh().create(
            om.MPointArray([om.MPoint(*p) for p in points]),
            [len(f) for f in faces],
            [v for f in faces for v in f],
        )
        first = om.MFnDagNode(made).fullPathName()
    finally:
        if undo:
            cmds.undoInfo(stateWithoutFlush=True)
    copy = cmds.duplicate(first, name=name)[0]
    if undo:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        cmds.delete(first)
    finally:
        if undo:
            cmds.undoInfo(stateWithoutFlush=True)
    cmds.sets(copy, edit=True, forceElement=material or "initialShadingGroup")
    cmds.polySoftEdge(copy, angle=soft, constructionHistory=False)
    if uvs:
        cmds.polyAutoProjection(
            copy + ".f[*]", planes=6, layout=2, scaleMode=1, percentageSpace=0.2,
            constructionHistory=False,
        )  # fmt: skip
    cmds.select(clear=True)
    return copy


def _placed(function):
    def shape(name, *given, at=(0, 0, 0), turn=(0, 0, 0), material=None, soft=40, **more):
        return make(name, function(*given, **more), at, turn, material, soft)

    shape.__doc__ = function.__doc__
    return shape


tube = _placed(tube_mesh)
lathe = _placed(lathe_mesh)
loft = _placed(loft_mesh)
box = _placed(box_mesh)
ball = _placed(ball_mesh)
plate = _placed(plate_mesh)
skin = _placed(skin_mesh)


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


def _write(name, moved):
    import maya.cmds as cmds

    for number, place in moved.items():
        cmds.xform(f"{name}.vtx[{number}]", worldSpace=True, translation=place)


def push(name, at, radius, move=(0, 0, 0), swell=0.0, mirror=False):
    """Shape an object like clay; see push_points."""
    _write(name, push_points(*_read(name), at, radius, move, swell, mirror))


def roughen(name, amount, size=1.0, seed=1):
    """Give an object an uneven surface; see rough_points."""
    _write(name, rough_points(*_read(name), amount, size, seed))


def mirror(name, new_name, material=None):
    """A true mirror image across x = 0, with its normals outward and a scale of 1."""
    points, faces = _read(name)
    twin = [(-x, y, z) for x, y, z in points], [f[::-1] for f in faces]
    return make(new_name, twin, material=material)


def material(name, colour, roughness=0.5, metal=0.0, glow=0.0):
    """A material to give to ``material=``; ``colour``: three numbers from 0 to 1."""
    import maya.cmds as cmds

    group = name + "SG"
    if cmds.objExists(group):
        return group
    node = cmds.shadingNode("standardSurface", asShader=True, name=name)
    cmds.setAttr(node + ".baseColor", *colour, type="double3")
    cmds.setAttr(node + ".specularRoughness", roughness)
    cmds.setAttr(node + ".metalness", metal)
    if glow:
        cmds.setAttr(node + ".emission", glow)
        cmds.setAttr(node + ".emissionColor", *colour, type="double3")
    cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=group)
    cmds.connectAttr(node + ".outColor", group + ".surfaceShader", force=True)
    return group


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
