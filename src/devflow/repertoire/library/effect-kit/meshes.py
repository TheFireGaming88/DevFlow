"""Meshes for effects in many styles. Runs inside Maya through DevFlow's maya_run_script.

Each is saved on its own as ``fx/<name>.obj``. The open ones carry texture coordinates that run
with the movement (u along it, v across it); the solid ones break, orbit and assemble.
"""

import random


# fmt: off
def ring_of(count, make):
    for i in range(count):
        a = 2 * math.pi * i / count
        yield make(i, math.cos(a), math.sin(a), a)


def slab(place, axes, size):
    return shapes._block(place, axes, size)


UP = (0, 1, 0)
made = []


def keep(name, pieces=None, soft=0):
    if pieces is not None:
        shapes.make(name, shapes._join(list(pieces)), soft=soft)
    made.append(name)


# --- open meshes for moving textures ---
shapes.slash("Slash", 2.6, 1.1, 230, lift=0.5, bow=0.25); keep("Slash")
shapes.slash("SlashThin", 2.7, 0.42, 250, lift=0.55, bow=0.2); keep("SlashThin")
shapes.ring("Wave", 0.6, 1.0, 0.12, tile=4); keep("Wave")
shapes.ring("Halo", 0.9, 1.0, 0, tile=6); keep("Halo")
shapes.shell("Dome", [(1, 0), (0.92, 0.38), (0.7, 0.71), (0.38, 0.92), (0.02, 1)], smooth=2, tile=3); keep("Dome")
shapes.shell("Orb", [(0.02, -1), (0.5, -0.87), (0.87, -0.5), (1, 0), (0.87, 0.5), (0.5, 0.87), (0.02, 1)], smooth=2, tile=2); keep("Orb")
shapes.shell("Pillar", [(1.0, 0), (0.62, 0.9), (0.55, 2.4), (0.75, 5)], smooth=3, tile=2, twist=60); keep("Pillar")
shapes.shell("Flames", [(1.0, 0), (1.12, 0.6), (0.86, 1.7), (0.5, 3.0), (0.12, 4.4)], smooth=3, tile=3, twist=35); keep("Flames")
shapes.shell("Tunnel", [(1, 0), (1, 10)], smooth=2, tile=5); keep("Tunnel")
shapes.ribbon("Whirl", shapes.coil(1.5, 3.2, 2.2, radius_to=0.35), 0.6, tile=2); keep("Whirl")
shapes.burst("Burst", 22, 2.4, 0.28); keep("Burst")

# --- a gear with a rim, spokes and teeth, lying about y ---
for name, teeth, bore in (("GearBig", 24, 0.52), ("GearSmall", 12, 0.3)):
    rim = 0.86
    pieces = list(ring_of(48, lambda i, x, z, a: slab((x * (rim + bore) / 2, 0, z * (rim + bore) / 2), ((x, 0, z), UP, (-z, 0, x)), ((rim - bore), 0.12, 2 * math.pi * rim / 48 * 1.04))))
    pieces += list(ring_of(teeth, lambda i, x, z, a: slab((x * 0.93, 0, z * 0.93), ((x, 0, z), UP, (-z, 0, x)), (0.18, 0.1, 2 * math.pi / teeth * 0.52))))
    pieces += list(ring_of(48, lambda i, x, z, a: slab((x * (bore + 0.03), 0.05, z * (bore + 0.03)), ((x, 0, z), UP, (-z, 0, x)), (0.05, 0.14, 2 * math.pi * bore / 48 * 1.1))))
    keep(name, pieces)

# --- a dial: rims, minute marks and Roman numerals made of strokes ---
STROKES = {"I": [((0, -0.5), (0, 0.5))], "V": [((-0.24, 0.5), (0, -0.5)), ((0.24, 0.5), (0, -0.5))], "X": [((-0.24, 0.5), (0.24, -0.5)), ((0.24, 0.5), (-0.24, -0.5))]}
WIDE = {"I": 0.2, "V": 0.56, "X": 0.56}
dial = []
for radius, wide in ((1.0, 0.035), (0.94, 0.012), (0.68, 0.02), (0.36, 0.014)):
    dial += list(ring_of(96, lambda i, x, z, a: slab((x * radius, 0, z * radius), ((x, 0, z), UP, (-z, 0, x)), (wide, 0.03, 2 * math.pi * radius / 96 * 1.05))))
dial += list(ring_of(60, lambda i, x, z, a: slab((x * 0.9, 0, z * 0.9), ((x, 0, z), UP, (-z, 0, x)), (0.07 if i % 5 == 0 else 0.035, 0.03, 0.018 if i % 5 == 0 else 0.008))))
for hour, letters in enumerate(("XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI")):
    a = math.pi / 6 * hour
    out, side = (math.sin(a), 0, -math.cos(a)), (math.cos(a), 0, math.sin(a))
    at = -sum(WIDE[k] for k in letters) / 2
    for letter in letters:
        for (x0, y0), (x1, y1) in STROKES[letter]:
            here = [tuple((0.8 + y * 0.17) * out[k] + (at + WIDE[letter] / 2 + x) * 0.17 * side[k] for k in range(3)) for x, y in ((x0, y0), (x1, y1))]
            way = shapes._unit(shapes._sub(here[1], here[0]))
            middle = tuple((here[0][k] + here[1][k]) / 2 for k in range(3))
            dial.append(slab(middle, (way, UP, shapes._cross(way, UP)), (math.dist(*here), 0.03, 0.022)))
        at += WIDE[letter]
keep("Dial", dial)
for name, long, wide in (("HandLong", 0.86, 0.05), ("HandShort", 0.58, 0.07)):
    shapes.blade(name, [(0, 0, 0.16), (0, 0, -long * 0.25), (0, 0, -long * 0.62), (0, 0, -long)], [wide * 0.5, wide, wide * 1.7, 0], 0.4, up=UP, facets=True, smooth=0); keep(name)

# --- things that break and fly: every piece an object of its own, to be thrown by itself ---
dice = random.Random(4)
for name, count, big in (("Rocks", 14, 1.0), ("Shards", 40, 1.0)):
    some = []
    for i in range(count):
        piece = "%s_%02d" % (name[:-1], i)
        if name == "Rocks":
            stone = shapes._block((0, 0, 0), ((1, 0, 0), UP, (0, 0, 1)), [dice.uniform(0.5, 1.0) for _ in range(3)])
            shapes.make(piece, ([tuple(v + dice.uniform(-0.13, 0.13) for v in p) for p in stone[0]], *stone[1:]))
        else:  # a flat splinter of glass
            turn = dice.uniform(0, 6.3)
            corners = [(math.cos(turn + k * 2.1 + dice.uniform(-0.5, 0.5)) * dice.uniform(0.4, 1), math.sin(turn + k * 2.1) * dice.uniform(0.4, 1)) for k in range(3)]
            points = [(x, y, z) for z in (-0.02, 0.02) for x, y in corners]
            shapes.make(piece, (points, [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]))
        some.append(piece)
    result = shapes.save(some, FOLDER + "/fx/" + name + ".obj")

star = [(math.sin(math.pi * i / 5) * (1 if i % 2 == 0 else 0.46), math.cos(math.pi * i / 5) * (1 if i % 2 == 0 else 0.46)) for i in range(10)]
points = [(0, 0, -0.34), (0, 0, 0.34), *[(x, y, 0) for x, y in star]]
shapes.make("Star", (points, [f for i in range(10) for f in ((0, 2 + i, 2 + (i + 1) % 10), (1, 2 + (i + 1) % 10, 2 + i))])); keep("Star")
shapes.form("Puff", [(math.cos(k * math.pi / 5), math.sin(k * math.pi / 5)) for k in range(10)], [((0, -0.98, 0), 0.24), ((0, -0.7, 0), 0.7), ((0, 0, 0), 1.0), ((0, 0.7, 0), 0.7), ((0, 0.98, 0), 0.24)], smooth=1, up=(0, 0, 1)); keep("Puff")
shapes.outline("Puff_outline", "Puff", 0.07); shapes.outline("Star_outline", "Star", 0.07)  # drawn by hand, for cartoon hits
six = [(math.cos(k * math.pi / 3 + 0.3), math.sin(k * math.pi / 3 + 0.3) * (0.8 if k % 2 else 1)) for k in range(6)]
shapes.form("Spike", six, [((0, -0.2, 0), 0.3), ((0.02, 0.5, 0), 0.34), ((0.05, 1.3, 0.02), 0.2), ((0.09, 2.0, 0.03), 0.01)], sharp=range(6), smooth=0, crisp=0, up=(0, 0, 1)); keep("Spike")
# a sword that lies in the right hand of the R15 figure and points forward
shapes.blade("Edge", [(0, 0, -0.35), (0, 0, -1.2), (0, 0.04, -2.6), (0, 0.2, -3.9)], [0.2, 0.22, 0.26, 0], 0.32, up=(1, 0, 0), facets=True, smooth=0)
shapes.make("Hilt", shapes._join([slab((0, 0, -0.3), ((1, 0, 0), UP, (0, 0, 1)), (0.16, 0.8, 0.14)), slab((0, 0, 0.12), ((1, 0, 0), UP, (0, 0, 1)), (0.12, 0.14, 0.7)), slab((0, 0, 0.52), ((1, 0, 0), UP, (0, 0, 1)), (0.2, 0.22, 0.16))]))
shapes.join("Sword", ["Edge", "Hilt"]); shapes.outline("Sword_outline", "Sword", 0.022); keep("Sword")
for name in made:
    result = shapes.save([name, name + "_outline"] if name in ("Puff", "Star", "Sword") else name, FOLDER + "/fx/" + name + ".obj")
# fmt: on
