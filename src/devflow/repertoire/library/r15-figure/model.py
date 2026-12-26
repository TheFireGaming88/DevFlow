"""A fighter in the anime ink style with the joints of a Roblox R15 character, 5.6 studs tall
(6.1 with the hair), looking along -z, feet at y = 0.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there). Arms,
legs and trunk are one skin each that bends at the joints of JOINTS; hair, coat and ribbons hang
on loose joints of their own. DevFlow's preview of animations uses this figure. What makes the
style: a body drawn with real muscles, big shapes with a clear direction, light in one hard step,
shadows and lines DRAWN on as shapes, a face drawn like a picture, an ink hull that is thicker
where the form is large.
"""

shapes.begin("Figure")  # takes away what the last run of this script left
SKIN, SKIN_DARK, SKIN_LIGHT = "#f0b083", "#b5604f", "#ffd9ab"
INK = "#1a0d16"
HAIR, HAIR_DARK, HAIR_LIGHT = "#d8283c", "#74102f", "#ff8a63"
COAT, COAT_DARK, COAT_LIGHT = "#26357e", "#121a4a", "#4b67c9"
TRIM, TRIM_DARK = "#f4c04a", "#a8622c"
PANTS, PANTS_DARK = "#f1ece6", "#9a92b8"
WRAP, WRAP_DARK = "#2a2433", "#120d18"
BAND, BAND_DARK = "#efe2cb", "#b0917f"
SASH, SASH_DARK = "#e8622c", "#8f2423"
SIZE = 1536
TRIANGLES = 5000  # for all of it but the head; the ink line has as many again
FACE = 1024
LIGHT = (0.0, 1.0, -0.45)

# fmt: off
FRONT = (0, 0, -1)
round_cut = [(0, 1), (0.6, 0.86), (1, 0.2), (0.94, -0.4), (0.55, -0.9), (0, -1)]
chest_cut = [(0, 0.84), (0.42, 1), (0.88, 0.76), (1, 0.02), (0.74, -0.8), (0, -0.9)]
JOINTS = {  # name: parent, place, the way of the bone, how softly the skin bends there
    "LowerTorso": (None, (0, 2.72, 0), (0, 1, 0), 0.1),
    "UpperTorso": ("LowerTorso", (0, 3.02, 0.02), (0, 1, 0), 0.26),
    "Head": ("UpperTorso", (0, 4.5, 0.03), (0, 1, 0), 0.1),
}
for side, s in (("Right", 1), ("Left", -1)):
    JOINTS |= {
        side + "UpperArm": ("UpperTorso", (s * 0.6, 4.1, 0.03), (s, -0.55, 0), 0.16),
        side + "LowerArm": (side + "UpperArm", (s * 0.93, 3.2, 0.03), (s * 0.12, -1, -0.05), 0.13),
        side + "Hand": (side + "LowerArm", (s * 1.06, 2.42, -0.03), (s * 0.1, -1, 0), 0.07),
        side + "UpperLeg": ("LowerTorso", (s * 0.27, 2.62, 0), (s * 0.25, -1, 0), 0.22),
        side + "LowerLeg": (side + "UpperLeg", (s * 0.4, 1.46, -0.02), (0, -1, 0.04), 0.17),
        side + "Foot": (side + "LowerLeg", (s * 0.42, 0.28, 0.05), (0, -1, -0.5), 0.1),
        side + "Coat1": ("LowerTorso", (s * 0.34, 2.9, 0.2), (s * 0.12, -1, 0.16), 0.2),
        side + "Coat2": (side + "Coat1", (s * 0.42, 2.1, 0.32), (s * 0.12, -1, 0.2), 0.3),
    }
JOINTS |= {
    "Hair1": ("Head", (0, 5.35, 0.3), (0, -0.25, 1), 0.3),
    "Hair2": ("Hair1", (0, 5.2, 0.72), (0, -0.35, 1), 0.25),
    "Fringe": ("Head", (0, 5.36, -0.34), (0, -1, -0.15), 0.2),
    "Ribbon1": ("LowerTorso", (0.36, 2.86, -0.2), (0.25, -1, -0.12), 0.12),
    "Ribbon2": ("Ribbon1", (0.5, 2.3, -0.28), (0.2, -1, 0.02), 0.2),
}
LOOPS = [(place, 1.2 * soft) for name, (_, place, _, soft) in JOINTS.items() if not name.startswith(("Hair", "Fringe", "Ribbon"))]  # here the mesh stays fine enough to bend
LOOSE = {"Hair1": {"stiff": 190, "drag": 11, "fall": 2}, "Hair2": {"stiff": 110, "drag": 8, "fall": 3},
         "Fringe": {"stiff": 260, "drag": 14, "fall": 0}, "Ribbon1": {"stiff": 70, "drag": 6, "fall": 8}, "Ribbon2": {"stiff": 45, "drag": 5, "fall": 9},
         **{side + "Coat1": {"stiff": 95, "drag": 8, "fall": 5, "long": 0.8} for side in ("Right", "Left")},
         **{side + "Coat2": {"stiff": 60, "drag": 6, "fall": 7, "long": 0.7} for side in ("Right", "Left")}}


def part(name, sections, cut=round_cut, sharp=(), up=FRONT, smooth=1, crisp=1, **more):
    shapes.form(name, cut, sections, sharp=sharp, up=up, smooth=smooth, crisp=crisp, **more)


def edge(at, size, **more):
    return {"at": at, "size": size, "sharp": True, **more}


# --- the trunk: heavy chest, narrow waist ---
points, faces, *_ = shapes.form_mesh([(0, 0.8), (0.24, 0.98), (0.56, 0.98), (0.9, 0.66), (1, 0), (0.74, -0.8), (0, -0.86)], [((0, 2.5, 0.02), 0.3, 0.24), ((0, 2.75, 0.02), 0.385, 0.27), ((0, 3.02, 0.02), 0.365, 0.255), ((0, 3.3, 0.02), 0.42, 0.285), ((0, 3.6, 0.02), 0.54, 0.33),
    ((0, 3.76, 0.02), 0.6, 0.365), ((0, 3.92, 0.02), 0.64, 0.385), ((0, 4.08, 0.05), 0.62, 0.33), ((0, 4.24, 0.07), 0.44, 0.24), ((0, 4.36, 0.06), 0.24, 0.2), ((0, 4.5, 0.03), 0.175, 0.18), ((0, 4.8, 0.0), 0.165, 0.175)], (3,), 1, 1, FRONT)
# where the coat lies over it the back stands further in, so that no skin comes through when it bends
for i, (x, y, z) in enumerate(points):
    turn, high = abs(math.atan2(x, z - 0.03)), max(0, min(1, (y - 2.85) / 0.2, (4.3 - y) / 0.12))
    tuck = 1 - 0.12 * high * min(1, max(0, (2.3 - turn) / 0.5))
    points[i] = (x * tuck, y, 0.03 + (z - 0.03) * tuck)
shapes.make("Trunk", (points, faces), soft=32)
for s in (1, -1):
    shapes.form("Trap%d" % s, round_cut, [((s * 0.05, 4.72, 0.1), 0.07, 0.08), ((s * 0.2, 4.46, 0.09), 0.15, 0.14), ((s * 0.52, 4.24, 0.06), 0.15, 0.19)], smooth=1, crisp=0, up=(0, 1, 0))

# --- an arm and a leg, right side (+x); the left ones are mirror images ---
part("ArmRight", [((0.44, 4.14, 0.03), 0.13, 0.17), ((0.64, 4.15, 0.03), 0.23, 0.24), ((0.815, 3.98, 0.03), 0.255, 0.265), ((0.865, 3.74, 0.03), 0.2, 0.215), ((0.89, 3.52, 0.0), 0.215, 0.245), ((0.915, 3.32, 0.02), 0.165, 0.18),
    ((0.935, 3.18, 0.03), 0.15, 0.165), ((0.97, 2.98, 0.0), 0.21, 0.205), ((1.0, 2.78, -0.01), 0.19, 0.185), ((1.04, 2.56, -0.02), 0.13, 0.145), ((1.07, 2.36, -0.03), 0.105, 0.13)], smooth=1, crisp=0)
part("BandRight", [edge((0.965, 3.0, 0.0), (0.228, 0.222)), ((0.985, 2.86, -0.01), 0.22, 0.215), ((1.02, 2.66, -0.02), 0.168, 0.176), edge((1.055, 2.44, -0.03), (0.13, 0.155))], smooth=1)
# a loose fist: back of the hand, four fingers rolled in, the thumb over them
fist = [shapes.form_mesh([(0, 1), (0.8, 0.86), (1, 0.2), (0.86, -0.8), (0, -1)], [((1.07, 2.46, -0.03), 0.085, 0.115), ((1.095, 2.33, -0.04), 0.12, 0.17), ((1.105, 2.18, -0.05), 0.125, 0.195), ((1.1, 2.09, -0.05), 0.1, 0.18)], (), 1, 1, up=FRONT)]
for i in range(4):
    z, long = -0.2 + i * 0.1, (0.96, 1.0, 0.96, 0.86)[i]
    fist.append(shapes.form_mesh([(0, 1), (0.95, 0.7), (1, -0.6), (0, -1)], [((1.17, 2.24, z), 0.05, 0.05), ((1.17, 2.24 - 0.17 * long, z), 0.055, 0.065), ((1.07, 2.24 - 0.225 * long, z), 0.055, 0.06), ((0.99, 2.24 - 0.13 * long, z), 0.05, 0.05)], (), 1, 1, up=(0.6, -1, 0)))
fist.append(shapes.form_mesh(round_cut, [((1.03, 2.36, -0.15), 0.055, 0.06), ((0.965, 2.23, -0.21), 0.062, 0.066), ((0.96, 2.11, -0.15), 0.056, 0.056), ((0.98, 2.05, -0.06), 0.03, 0.035)], (), 1, 0, up=FRONT))
points, faces = shapes._join(fist)[:2]
grown = [tuple(c + (p[i] - c) * 1.38 for i, c in enumerate((1.07, 2.44, -0.03))) for p in points]
shapes.make("FistRight", (grown, faces), soft=35)
# wide trousers that hang over the boots
part("LegRight", [((0.2, 2.84, 0.01), 0.21, 0.27), ((0.26, 2.62, 0.0), 0.34, 0.34), ((0.38, 2.3, -0.02), 0.44, 0.43), ((0.47, 1.9, -0.03), 0.49, 0.47), ((0.5, 1.52, -0.03), 0.47, 0.46), ((0.49, 1.22, 0.0), 0.48, 0.48),
    ((0.475, 0.98, 0.03), 0.42, 0.42), edge((0.455, 0.84, 0.04), (0.27, 0.28)), ((0.445, 0.8, 0.045), 0.18, 0.19)], [(0, 1), (0.62, 0.84), (1, 0.16), (0.9, -0.5), (0.5, -0.94), (0, -1)], smooth=1)
part("BootRight", [((0.445, 0.98, 0.04), 0.17, 0.18), ((0.44, 0.72, 0.06), 0.185, 0.21), ((0.435, 0.44, 0.06), 0.135, 0.155), ((0.43, 0.24, 0.07), 0.13, 0.17), ((0.43, 0.08, 0.07), 0.13, 0.18)], smooth=1, crisp=0)
part("ShoeRight", [((0.43, 0.17, 0.3), 0.08, 0.13), ((0.43, 0.2, 0.18), 0.14, 0.2), ((0.435, 0.19, -0.06), 0.16, 0.19), ((0.45, 0.13, -0.32), 0.18, 0.125), ((0.455, 0.09, -0.52), 0.14, 0.085), ((0.45, 0.07, -0.62), 0.05, 0.04)],
    [(0, 1), (0.66, 0.8), (1, 0.0), (1, -0.9), (0, -0.9)], (3,), up=(0, 1, 0), smooth=1)
for name in ("Arm", "Band", "Fist", "Leg", "Boot", "Shoe"):
    shapes.mirror(name + "Right", name + "Left")

# --- the head: a drawn face on calm planes, narrow chin ---
head_cut = [(0, 1), (0.5, 0.93), (0.92, 0.45), (1, -0.2), (0.62, -0.86), (0, -1)]
part("Head", [((0, 4.625, -0.235), 0.055, 0.05), ((0, 4.66, -0.175), 0.13, 0.135), ((0, 4.76, -0.085), 0.24, 0.265), ((0, 4.9, -0.02), 0.312, 0.35), ((0, 5.1, 0.01), 0.35, 0.385), ((0, 5.32, 0.03), 0.34, 0.375), ((0, 5.5, 0.05), 0.24, 0.27), ((0, 5.57, 0.06), 0.1, 0.12)],
    head_cut, smooth=1, crisp=0)
shapes.form("Nose", [(0, 1), (1, -0.3), (0, -0.6)], [((0, 4.96, -0.35), 0.006, 0.006), ((0, 4.885, -0.385), 0.02, 0.024), ((0, 4.862, -0.375), 0.024, 0.022), ((0, 4.848, -0.35), 0.008, 0.008)], smooth=1, crisp=0, up=FRONT)
for s in (1, -1):
    shapes.form("Ear%d" % s, [(0, 1), (1, 0.3), (0.7, -0.8), (0, -1)], [((s * 0.335, 5.1, 0.02), 0.03, 0.05), ((s * 0.375, 5.06, 0.04), 0.035, 0.08), ((s * 0.35, 4.92, 0.01), 0.025, 0.05)], smooth=1, crisp=0, up=(s, 0, 0))

# --- hair: few big locks with a direction, from the parting to the back ---
top, back, fringe = [], [], []


def lock(where, root, tip, bend, wide, thick=0.45, up=(0, 1, 0), curl=0.0):
    """A flame of hair: broad at the root, long thin point. ``bend`` pushes the belly out,
    ``curl`` swings the point back across the lock, so that it reads as an S."""
    way = shapes._unit(tuple(t - r for t, r in zip(tip, root)))
    aside = shapes._cross(way, shapes._unit(up))
    path = [root]
    for f, k, c in ((0.28, 1.0, -0.5), (0.55, 0.9, -0.35), (0.8, 0.4, 0.45)):
        path.append(tuple(r + (t - r) * f + b * k + a * c * curl for r, t, b, a in zip(root, tip, bend, aside)))
    where.append(shapes.blade_mesh([*path, tip], [wide * k for k in (0.85, 1.0, 0.66, 0.3, 0)], thick, 0.08, up=up, smooth=1))


skull = [((0, 4.84, 0.17), 0.31, 0.25), ((0, 5.06, 0.1), 0.4, 0.35), ((0, 5.32, 0.05), 0.42, 0.44), ((0, 5.56, 0.04), 0.31, 0.34), ((0, 5.68, 0.05), 0.12, 0.14)]
top.append(shapes.form_mesh(head_cut, skull, (), 1, 0, up=FRONT))
# the fringe falls from a parting on one side; the long locks frame the eyes
for root, tip, bend, wide, curl in (((0.12, 5.7, 0.0), (0.0, 4.99, -0.48), (0.05, 0.1, -0.28), 0.14, 0.05), ((0.2, 5.66, 0.0), (0.24, 5.07, -0.46), (0.07, 0.1, -0.26), 0.13, -0.04), ((0.28, 5.56, 0.04), (0.45, 4.62, -0.3), (0.12, 0.08, -0.2), 0.15, 0.09),
                                    ((0.04, 5.7, 0.0), (-0.2, 5.04, -0.48), (-0.05, 0.11, -0.27), 0.15, 0.05), ((-0.1, 5.66, 0.02), (-0.35, 5.02, -0.42), (-0.12, 0.12, -0.24), 0.14, -0.06), ((-0.26, 5.56, 0.05), (-0.46, 4.6, -0.24), (-0.11, 0.08, -0.18), 0.15, -0.09)):
    lock(fringe, root, tip, bend, wide, 0.4, up=(root[0] + tip[0], 0.5, -1), curl=curl)
# the crown: flames that stand up from the forehead, each with a size and lean of its own
for root, tip, bend, wide, curl in (((0.04, 5.5, -0.14), (0.12, 6.5, 0.02), (-0.1, 0.0, -0.12), 0.2, 0.12), ((0.18, 5.48, -0.12), (0.52, 6.3, 0.0), (-0.02, 0.06, -0.12), 0.19, -0.1), ((-0.12, 5.5, -0.12), (-0.28, 6.36, 0.08), (-0.08, 0.04, -0.12), 0.2, 0.12), ((0.3, 5.4, -0.04), (0.86, 6.02, 0.1), (0.02, 0.1, -0.08), 0.18, -0.12),
                                    ((-0.26, 5.42, -0.05), (-0.72, 6.16, 0.08), (-0.04, 0.08, -0.1), 0.19, 0.12), ((0.0, 5.52, 0.1), (0.3, 6.44, 0.5), (-0.06, 0.14, -0.06), 0.22, 0.1), ((-0.14, 5.5, 0.12), (-0.5, 6.3, 0.52), (-0.06, 0.14, -0.06), 0.21, -0.1), ((0.2, 5.46, 0.14), (0.66, 6.14, 0.54), (0, 0.14, -0.06), 0.2, 0.1)):
    lock(top, root, tip, bend, wide, 0.5, up=(tip[0] * 0.5, 0.25, -1), curl=curl)
# the sides sweep out and up, the nape falls
for x, root, tip, bend, wide, curl in ((1, (0.24, 5.38, 0.04), (0.98, 5.72, 0.3), (0.08, -0.04, -0.06), 0.19, 0.1), (-1, (0.24, 5.38, 0.04), (0.94, 5.82, 0.26), (0.08, -0.04, -0.06), 0.19, -0.1), (1, (0.26, 5.22, 0.08), (0.94, 5.34, 0.42), (0.1, -0.1, -0.06), 0.18, 0.1), (-1, (0.26, 5.22, 0.08), (0.98, 5.44, 0.38), (0.1, -0.1, -0.06), 0.18, -0.1),
                                       (1, (0.25, 5.04, 0.1), (0.76, 4.9, 0.44), (0.12, -0.1, -0.04), 0.16, 0.08), (-1, (0.25, 5.04, 0.1), (0.8, 4.98, 0.4), (0.12, -0.1, -0.04), 0.16, -0.08)):
    lock(back, (x * root[0], *root[1:]), (x * tip[0], *tip[1:]), (x * bend[0], *bend[1:]), wide, 0.45, up=(x * 0.3, 0.5, -1), curl=curl)
for root, tip, bend, wide, curl in (((0.0, 5.42, 0.2), (0.14, 5.82, 1.16), (0, 0.02, 0), 0.24, 0.08), ((0.16, 5.28, 0.2), (0.5, 5.42, 1.04), (0.06, -0.04, 0), 0.22, -0.08), ((-0.16, 5.28, 0.2), (-0.54, 5.5, 1.0), (-0.06, -0.04, 0), 0.22, 0.08), ((0.08, 5.1, 0.24), (0.22, 4.96, 1.04), (0, -0.06, 0.06), 0.21, 0.08), ((-0.12, 5.08, 0.24), (-0.28, 4.9, 0.98), (0, -0.06, 0.06), 0.2, -0.08),
                                    ((0.0, 4.94, 0.22), (0.04, 4.36, 0.7), (0, 0.0, 0.12), 0.18, 0.06), ((0.18, 4.92, 0.18), (0.38, 4.36, 0.52), (0.04, 0.0, 0.12), 0.15, 0.05), ((-0.18, 4.92, 0.18), (-0.4, 4.38, 0.5), (-0.04, 0.0, 0.12), 0.15, -0.05)):
    lock(back, root, tip, bend, wide, 0.5, up=(root[0], 1, 0.6), curl=curl)
shapes.make("HairTop", shapes._join(top), soft=30)
shapes.make("HairBack", shapes._join(back), soft=30)
shapes.make("HairFront", shapes._join(fringe), soft=30)

# --- the coat: open in front, no sleeves, two tails with a torn hem ---


def around(a, y, wide, deep, z=0.03):
    return (math.sin(a) * wide, y, z + math.cos(a) * deep)  # a = 0 is behind


rows = [(4.72, 0.37, 0.4, 1.9), (4.52, 0.31, 0.32, 2.2), (4.36, 0.36, 0.29, 2.4), (4.24, 0.52, 0.32, 2.5), (4.08, 0.69, 0.42, 2.52), (3.84, 0.72, 0.48, 2.5), (3.5, 0.6, 0.42, 2.5), (3.2, 0.47, 0.345, 2.52), (2.94, 0.43, 0.32, 2.55)]
grid = [[around(end * (2 * c / 16 - 1), y, wide, deep) for c in range(17)] for y, wide, deep, end in rows]
shapes.make("Coat", shapes.sheet_mesh(grid, 0.035), soft=40)
for s, side in ((1, "Right"), (-1, "Left")):
    tail = []
    for k, (y, wide, deep) in enumerate(((3.0, 0.44, 0.33), (2.7, 0.53, 0.42), (2.35, 0.62, 0.5), (1.95, 0.72, 0.6), (1.55, 0.82, 0.7))):
        line = []
        for c in range(9):
            a = 0.03 + (2.2 - 0.14 * k) * c / 8
            torn = (0.24 * (c % 2) - 0.1 * math.sin(c * 1.7)) if k == 4 else 0
            wave = 1 + 0.06 * k * math.sin(c * 2.1 + 0.6)
            x, h, z = around(a, y + torn + 0.03 * k * (c / 8), wide * wave, deep * wave)
            line.append((s * x, h, z))
        tail.append(line if s > 0 else line[::-1])
    shapes.make("Tail" + side, shapes.sheet_mesh(tail, 0.035), soft=40)
    # the torn armhole: one piece of cloth on the shoulder with a ragged rim
    cloth = []
    for x, y, r, z, rag in ((0.44, 4.2, 0.2, 0.25, 0), (0.58, 4.17, 0.255, 0.275, 0), (0.7, 4.09, 0.275, 0.29, 0.13)):
        line = []
        for c in range(17):
            a = -2.0 + 4.0 * c / 16  # over the shoulder, from the chest to the back
            out = rag * ((c % 2) * (0.7 + 0.5 * math.sin(c * 2.3)) - 0.25)
            line.append((s * (x + out * 0.8 + math.cos(a) * r * 0.5), y - out * 0.7 + math.cos(a) * r * 0.86, 0.03 + math.sin(a) * z))
        cloth.append(line if s < 0 else line[::-1])
    shapes.make("Cap" + side, shapes.sheet_mesh(cloth, 0.05), soft=40)

# --- sash with a knot and two ribbons ---
part("Sash", [edge((0, 2.78, 0.02), (0.44, 0.335)), ((0, 2.9, 0.02), 0.45, 0.345), edge((0, 3.04, 0.02), (0.425, 0.32))], chest_cut)
shapes.form("Knot", round_cut, [((0.28, 2.98, -0.3), 0.05, 0.05), ((0.35, 2.92, -0.33), 0.1, 0.09), ((0.41, 2.84, -0.3), 0.06, 0.05)], smooth=1, crisp=0, up=(0.4, 0, -1))
shapes.make("RibbonA", shapes.blade_mesh([(0.35, 2.9, -0.33), (0.48, 2.55, -0.42), (0.52, 2.1, -0.36), (0.64, 1.68, -0.4)], [0.06, 0.1, 0.11, 0.0], 0.14, 0.05, up=(0.4, 0, -1), turn=26, smooth=1), soft=40)
shapes.make("RibbonB", shapes.blade_mesh([(0.35, 2.9, -0.32), (0.4, 2.58, -0.4), (0.38, 2.24, -0.42), (0.42, 1.94, -0.4)], [0.05, 0.09, 0.09, 0.0], 0.14, 0.05, up=(0.2, 0, -1), turn=-20, smooth=1), soft=40)

# === paint =============================================================================
hard = {"bias": 0.2, "soft": 0.035}
line = {"ink": 0.8, "colour": INK, "amount": 0.92}


def tones(colour, dark, light=None, *more, bias=0.2, high=0.9):
    """The colour, one hard step of shadow, a narrow light."""
    lit = [{"light": LIGHT, "bias": high, "soft": 0.04, "colour": light, "amount": 0.75}] if light else []
    return [{"colour": colour}, *lit, *more, {**hard, "dark": LIGHT, "bias": bias, "colour": dark}]


def drawn(colour, *some, **more):
    return {"colour": colour, "drawn": list(some), "facing": FRONT, **more}


def stroke(points, *wide):
    return {"line": points, "wide": list(wide) or [0, 0.022, 0]}


# Seen from the front, x to the right of the viewer; the mirror image comes with "mirror".
muscles = [
    drawn(SKIN_DARK, [(0.0, 3.8, 0), (0.12, 3.745), (0.3, 3.73), (0.46, 3.8), (0.57, 3.94, 0), (0.45, 3.86), (0.3, 3.8), (0.13, 3.81)],  # under the chest
        [(0, 3.7, 0), (0.05, 3.68), (0.06, 3.5), (0.045, 3.2), (0.02, 3.05), (0, 3.02, 0)],  # the middle
        [(0.05, 3.56, 0), (0.13, 3.52), (0.22, 3.57, 0), (0.14, 3.485), (0.06, 3.5)], [(0.05, 3.38, 0), (0.13, 3.34), (0.215, 3.39, 0), (0.14, 3.305), (0.06, 3.32)], [(0.05, 3.18, 0), (0.12, 3.14), (0.2, 3.2, 0), (0.13, 3.105), (0.055, 3.12)],
        [(0.25, 3.66, 0), (0.31, 3.5), (0.27, 3.3), (0.22, 3.1, 0), (0.33, 3.28), (0.37, 3.48), (0.36, 3.62)],  # the flank
        [(0.05, 4.2, 0), (0.2, 4.2), (0.42, 4.24, 0), (0.24, 4.15), (0.1, 4.12)], mirror=True),
    drawn(INK, stroke([(0.01, 3.79), (0.13, 3.738), (0.31, 3.722), (0.48, 3.8), (0.58, 3.96)], 0.004, 0.026, 0.03, 0.02, 0), stroke([(0, 4.08), (0.008, 3.92), (0, 3.78)], 0, 0.014, 0.006), stroke([(0, 3.68), (0.004, 3.4), (0, 3.08)], 0, 0.014, 0),
        stroke([(0.05, 3.545), (0.13, 3.505), (0.21, 3.555)]), stroke([(0.05, 3.365), (0.13, 3.325), (0.205, 3.375)]), stroke([(0.05, 3.165), (0.12, 3.125), (0.19, 3.185)]),
        stroke([(0.06, 4.2), (0.22, 4.195), (0.44, 4.25)], 0.02, 0.018, 0), stroke([(0.33, 3.62), (0.39, 3.56), (0.43, 3.6)]), stroke([(0.31, 3.5), (0.37, 3.44), (0.41, 3.48)]), mirror=True),
]
arm = [
    drawn(SKIN_DARK, [(-0.72, 3.86, 0), (-0.8, 3.72), (-0.95, 3.78), (-1.05, 3.92, 0), (-0.98, 3.7), (-0.84, 3.64), (-0.74, 3.72)], [(-0.86, 3.6, 0), (-0.8, 3.45), (-0.84, 3.3, 0), (-0.76, 3.38), (-0.75, 3.5)], [(-0.98, 3.16, 0), (-0.94, 3.0), (-0.86, 2.94), (-0.83, 3.05, 0), (-0.9, 3.1)]),
    drawn(INK, stroke([(-1.03, 3.86), (-0.9, 3.67), (-0.76, 3.7)], 0, 0.022, 0), stroke([(-0.92, 3.6), (-0.86, 3.46), (-0.89, 3.32)], 0, 0.018, 0), stroke([(-1.02, 3.2), (-0.95, 3.14), (-0.86, 3.17)], 0, 0.016, 0)),
]
skin = tones(SKIN, SKIN_DARK, SKIN_LIGHT, high=0.88)
folds = [
    drawn(PANTS_DARK, [(-0.16, 2.72, 0), (-0.24, 2.4), (-0.42, 2.0), (-0.52, 1.72, 0), (-0.36, 2.02), (-0.2, 2.34)], [(-0.36, 2.72, 0), (-0.5, 2.44), (-0.74, 2.1, 0), (-0.52, 2.34)], [(-0.02, 2.5, 0), (-0.14, 2.24), (-0.3, 1.86), (-0.36, 1.5, 0), (-0.2, 1.66), (-0.06, 1.96)],
        [(-0.0, 1.9, 0), (-0.12, 1.7), (-0.18, 1.3), (-0.12, 1.0, 0), (-0.04, 1.2), (0.02, 1.6)], [(-0.4, 0.86, 0), (-0.34, 1.12), (-0.26, 1.46, 0), (-0.24, 1.1), (-0.3, 0.86, 0)], [(-0.6, 0.86, 0), (-0.62, 1.16), (-0.54, 1.62, 0), (-0.72, 1.24), (-0.7, 0.88, 0)], [(-0.94, 1.94, 0), (-0.82, 1.66), (-0.8, 1.2), (-0.84, 0.9, 0), (-0.96, 1.2)]),
    drawn(INK, stroke([(-0.17, 2.72), (-0.27, 2.36), (-0.5, 1.8)], 0.01, 0.026, 0), stroke([(-0.38, 2.72), (-0.54, 2.4), (-0.76, 2.08)], 0.01, 0.024, 0), stroke([(-0.03, 2.48), (-0.18, 2.12), (-0.35, 1.54)], 0.01, 0.028, 0), stroke([(-0.39, 0.86), (-0.33, 1.14), (-0.25, 1.5)], 0.02, 0.018, 0),
        stroke([(-0.6, 0.86), (-0.63, 1.18), (-0.53, 1.68)], 0.022, 0.02, 0), stroke([(-0.5, 0.86), (-0.49, 1.08), (-0.46, 1.24)], 0.018, 0.012, 0), stroke([(-0.72, 0.88), (-0.76, 1.14), (-0.74, 1.36)], 0.018, 0.014, 0), stroke([(-0.62, 2.0), (-0.72, 1.9), (-0.84, 1.88)], 0, 0.016, 0)),
]
wraps = [drawn(BAND_DARK, *[stroke([(-0.7, y), (-1.0, y - 0.07), (-1.3, y - 0.02)], 0.03, 0.045, 0.03) for y in (2.93, 2.82, 2.71, 2.6, 2.5)]), drawn(INK, *[stroke([(-0.7, y - 0.02), (-1.0, y - 0.09), (-1.3, y - 0.04)], 0.012, 0.016, 0.012) for y in (2.93, 2.82, 2.71, 2.6, 2.5)])]
BACK = (0, 0, 1)
sun = [(0.3 * math.cos(a) * k, 3.74 + 0.3 * math.sin(a) * k, 0) for i in range(24) for a, k in [(math.pi * i / 12, 1.0 if i % 2 else 0.66)]]
circle = lambda r: [(r * math.cos(math.pi * i / 6), 3.74 + r * math.sin(math.pi * i / 6)) for i in range(12)]  # noqa: E731
behind = [
    {"colour": COAT_DARK, "drawn": [[(0.34, 4.18, 0), (0.5, 3.9), (0.44, 3.5, 0), (0.4, 3.86)], [(0.6, 3.9, 0), (0.5, 3.4), (0.3, 3.06), (0.12, 2.92, 0), (0.3, 3.2), (0.44, 3.5)], [(0.02, 3.3, 0), (0.12, 3.16), (0.16, 2.92, 0), (0.06, 3.02)]], "facing": BACK, "mirror": True},
    {"colour": INK, "drawn": [stroke([(0.35, 4.18), (0.46, 3.9), (0.42, 3.56)], 0.004, 0.024, 0), stroke([(0.58, 3.7), (0.42, 3.26), (0.16, 2.96)], 0, 0.026, 0.008)], "facing": BACK, "mirror": True},
    {"colour": TRIM, "drawn": [sun], "facing": BACK}, {"colour": COAT_DARK, "drawn": [circle(0.2)], "facing": BACK}, {"colour": TRIM, "drawn": [circle(0.14)], "facing": BACK},
]
seat = [{"colour": PANTS_DARK, "drawn": [[(0.1, 2.5, 0), (0.24, 2.2), (0.44, 1.7), (0.5, 1.3, 0), (0.3, 1.66), (0.14, 2.1)], [(0.4, 0.86, 0), (0.34, 1.2), (0.28, 1.6, 0), (0.24, 1.1)], [(0.62, 0.86, 0), (0.66, 1.3), (0.6, 1.7, 0), (0.76, 1.2)]], "facing": BACK, "mirror": True},
        {"colour": INK, "drawn": [stroke([(0.1, 2.48), (0.28, 2.06), (0.5, 1.36)], 0.006, 0.026, 0), stroke([(0.4, 0.86), (0.34, 1.2), (0.28, 1.56)], 0.02, 0.018, 0), stroke([(0.62, 0.86), (0.66, 1.26), (0.6, 1.66)], 0.022, 0.02, 0)], "facing": BACK, "mirror": True}]
body = {
    "Trunk": [*skin, *muscles], "Trap*": skin,
    "Arm*": [*skin, *[{**one, "mirror": True} for one in arm]], "Band*": [*tones(BAND, BAND_DARK, "#fffaf0"), *[{**one, "mirror": True} for one in wraps], line],
    "Fist*": tones(SKIN, SKIN_DARK, SKIN_LIGHT, bias=-0.12),
    "Leg*": [*tones(PANTS, PANTS_DARK, "#ffffff", bias=0.05), *[{**one, "mirror": True} for one in folds], *seat],
    "Boot*": tones(WRAP, WRAP_DARK, "#6a5c7c", high=0.8), "Shoe*": [*tones(WRAP, WRAP_DARK, "#7c6c92", high=0.82), {"colour": TRIM, "along": "y", "at": (0.44, 0.02, -0.1), "radius": (0.4, 0.075, 0.9), "soft": 0.02, "mirror": True}],
    "Hair*": [{"colours": [HAIR_DARK, HAIR, HAIR], "along": "y", "from": 4.55, "to": 5.4}, {**hard, "dark": (0, 1, -0.35), "bias": 0.1, "colour": HAIR_DARK}, {"light": (0, 1, -0.45), "bias": 0.86, "soft": 0.03, "colour": HAIR_LIGHT, "amount": 0.95}, {"hollow": 1.8, "step": 0.62, "colour": HAIR_DARK}],
    "Coat": [*tones(COAT, COAT_DARK, COAT_LIGHT, bias=0.0, high=0.86), *behind, {"colour": TRIM, "at": (0, 4.74, 0), "radius": (0.7, 0.07, 0.7), "soft": 0.02}, {**line, "ink": 0.6}], "Tail*": [*tones(COAT, COAT_DARK, COAT_LIGHT, bias=0.1, high=0.8), {"stripes": 0.42, "along": "x", "cover": 0.12, "wave": 0.3, "soft": 0.05, "colour": COAT_DARK, "amount": 0.9}, {**line, "ink": 0.6}],
    "Cap*": [*tones(COAT, COAT_DARK, COAT_LIGHT, bias=0.16, high=0.86), {**line, "ink": 0.4}],
    "Sash": [*tones(SASH, SASH_DARK, "#ffb066"), drawn(INK, stroke([(-0.45, 2.98), (0, 2.93), (0.45, 2.99)], 0.012, 0.018, 0.012), stroke([(-0.45, 2.86), (0, 2.83), (0.45, 2.88)], 0.012, 0.018, 0.012)), line], "Knot": [*tones(SASH, SASH_DARK, "#ffb066"), line], "Ribbon*": [*tones(SASH, SASH_DARK, "#ffb066"), {**line, "ink": 0.5}],
}
shapes.paint(body, FOLDER + "/figure.png", "Body", SIZE, shade=0.16, shadow=(0.3, 0.12, 0.3), roughness=0.9, triangles=TRIANGLES, joints=LOOPS, fine={"Trunk": 2, "Coat": 2, "Arm*": 1.5, "Hair*": 1.2})


def face(brow, eye, mouth, *more):
    """One expression: drawn flat, thrown on the head from the front."""
    under = [{"colour": SKIN}, {"dark": (0, 1, -1.2), "bias": -0.32, "soft": 0.03, "colour": SKIN_DARK}, drawn(SKIN_DARK, [(-0.4, 5.34, 0), (-0.33, 5.16), (-0.24, 5.08, 0), (-0.17, 5.2), (-0.08, 5.09), (-0.02, 5.02, 0), (0.06, 5.18), (0.17, 5.07, 0), (0.25, 5.17), (0.35, 5.02, 0), (0.42, 5.34, 0), (0, 5.55, 0)]),  # the shadow of the fringe
             drawn(SKIN_DARK, [(0.31, 4.96, 0), (0.25, 4.83), (0.13, 4.7), (0.2, 4.7), (0.4, 4.86, 0)], mirror=True)]  # the jaw
    nose = [drawn(SKIN_DARK, [(0.0, 4.9, 0), (0.045, 4.862), (0.0, 4.845, 0)]), drawn(INK, stroke([(0.012, 4.905), (0.034, 4.868), (0.006, 4.85)], 0, 0.011, 0))]
    return [*under, *nose, *eye, drawn(INK, *brow, mirror=True), *mouth, *more]


def eyes(iris="#ffb02e", dark="#9c3a1c", open_=1.0, small=1.0):
    y = 4.965
    lid = y + 0.062 * open_
    white = [(0.066, y - 0.012, 0), (0.105, lid - 0.022), (0.17, lid), (0.235, lid + 0.002), (0.274, y + 0.032, 0), (0.232, y - 0.03), (0.15, y - 0.046)]
    w, h, x = 0.047 * small, 0.062 * small, 0.162
    iris_at = [(x, y + 0.004 + h, 0), (x + w * 0.8, y + 0.045), (x + w, y), (x + w * 0.6, y - 0.042), (x, y - 0.05), (x - w * 0.6, y - 0.042), (x - w, y), (x - w * 0.8, y + 0.045)]
    return [drawn("#fff8f2", white, mirror=True), drawn("#a893b4", [(0.066, y - 0.012, 0), (0.105, lid - 0.022), (0.17, lid), (0.235, lid + 0.002), (0.274, y + 0.032, 0), (0.23, lid - 0.024), (0.165, lid - 0.028), (0.11, lid - 0.044)], mirror=True),
            drawn(dark, iris_at, mirror=True), drawn(iris, [(x, y + 0.012), (x + w * 0.74, y - 0.004), (x + w * 0.45, y - 0.034), (x, y - 0.042), (x - w * 0.45, y - 0.034), (x - w * 0.74, y - 0.004)], mirror=True),
            drawn(INK, [(x, y + h * 0.42), (x + w * 0.36, y), (x, y - h * 0.36), (x - w * 0.36, y)], mirror=True), drawn("#ffffff", [(x - 0.018, y + 0.04), (x - 0.002, y + 0.027), (x - 0.018, y + 0.012), (x - 0.034, y + 0.027)], mirror=True),
            drawn(INK, [(0.046, y - 0.03, 0), (0.1, lid - 0.018), (0.17, lid + 0.004), (0.24, lid + 0.006), (0.274, y + 0.026, 0), (0.33, lid + 0.035, 0), (0.26, lid + 0.04), (0.17, lid + 0.034), (0.095, lid + 0.01)],  # lashes in one bold shape
                stroke([(0.12, y - 0.049), (0.18, y - 0.052), (0.245, y - 0.018)], 0, 0.012, 0.004), stroke([(0.11, lid + 0.05), (0.18, lid + 0.066), (0.25, lid + 0.062)], 0, 0.008, 0), mirror=True)]


firm = [stroke([(0.045, 5.075), (0.13, 5.118), (0.23, 5.162), (0.3, 5.15)], 0.03, 0.042, 0.03, 0)]
fierce = [stroke([(0.04, 5.045), (0.13, 5.115), (0.23, 5.18), (0.3, 5.17)], 0.036, 0.048, 0.03, 0), stroke([(0.02, 5.09), (0.035, 5.06), (0.03, 5.02)], 0, 0.012, 0)]
smirk = [drawn(INK, stroke([(-0.075, 4.752), (-0.01, 4.742), (0.06, 4.752), (0.095, 4.772)], 0, 0.012, 0.012, 0.004)), drawn(SKIN_DARK, stroke([(-0.03, 4.712), (0.01, 4.706), (0.05, 4.714)], 0, 0.012, 0))]
roar = [drawn("#5a0f22", [(-0.1, 4.8, 0), (0, 4.815), (0.1, 4.8, 0), (0.085, 4.72), (0, 4.685), (-0.085, 4.72)]), drawn("#fffaf0", [(-0.09, 4.797, 0), (0, 4.81), (0.09, 4.797, 0), (0.08, 4.777), (0, 4.785), (-0.08, 4.777)], [(-0.062, 4.706), (0, 4.692), (0.062, 4.706), (0.05, 4.722), (0, 4.713), (-0.05, 4.722)]),
        drawn("#d8576a", [(-0.05, 4.722), (0, 4.742), (0.05, 4.722), (0, 4.708)]), drawn(INK, stroke([(-0.105, 4.8), (0, 4.817), (0.105, 4.8)], 0.012, 0.014, 0.012), stroke([(-0.105, 4.8), (-0.088, 4.72), (0, 4.683), (0.088, 4.72), (0.105, 4.8)], 0.012, 0.014, 0.016, 0.014, 0.012), stroke([(0.13, 4.83), (0.15, 4.78), (0.13, 4.73)], 0, 0.01, 0), stroke([(-0.13, 4.83), (-0.15, 4.78), (-0.13, 4.73)], 0, 0.01, 0))]
clench = [drawn("#fffaf0", [(-0.085, 4.775, 0), (0, 4.782), (0.09, 4.782, 0), (0.08, 4.73), (0, 4.722), (-0.075, 4.732)]), drawn(INK, stroke([(-0.095, 4.778), (0, 4.784), (0.1, 4.786)], 0.01, 0.014, 0.01), stroke([(-0.095, 4.778), (-0.07, 4.728), (0, 4.72), (0.078, 4.728), (0.1, 4.786)], 0.01, 0.013, 0.013, 0.013, 0.01), stroke([(-0.085, 4.752), (0, 4.751), (0.09, 4.756)], 0.006, 0.008, 0.006), *[stroke([(x, 4.78), (x, 4.725)], 0.006, 0.007, 0.005) for x in (-0.045, 0.0, 0.045)])]
shut = [drawn(INK, stroke([(0.06, 4.975), (0.12, 4.945), (0.2, 4.945), (0.275, 4.985)], 0.01, 0.03, 0.034, 0), mirror=True), drawn(SKIN_DARK, stroke([(0.09, 5.0), (0.17, 4.985), (0.25, 5.01)], 0, 0.016, 0), mirror=True)]
squeezed = [drawn(INK, stroke([(0.075, 5.02), (0.17, 4.985), (0.27, 4.975)], 0.006, 0.03, 0.01), stroke([(0.085, 4.925), (0.17, 4.965), (0.27, 4.975)], 0, 0.018, 0.01), mirror=True)]
FACES = {"calm": (firm, eyes(), smirk), "shout": (fierce, eyes(open_=1.12, small=0.86), roar), "hurt": (fierce, squeezed, clench), "blink": (firm, shut, smirk)}
shapes.lighten(["Head", "Nose", "Ear*"], triangles=620, fine={"Head": 1.4})
for name in [n for n in FACES if n != "calm"] + ["calm"]:  # the last one stays on
    shapes.paint({"Head": face(*FACES[name]), "Nose": tones(SKIN, SKIN_DARK, SKIN_LIGHT, bias=-0.2), "Ear*": [*tones(SKIN, SKIN_DARK), {**line, "ink": 0.5}]}, FOLDER + "/%s.png" % name, "Face_" + name, FACE, shade=0, within=0, roughness=0.9)
shapes.outline("Head_outline", ["Head", "Ear*"], 0.013, INK, triangles=0)  # none around the nose
shapes.join("Head", ["Head", "Nose", *cmds.ls("Ear*", type="transform")])

# === one object for each skin, its ink line and its joints ================================
SKINS = {"Trunk": ["Trunk", "Trap*"], "Coat": ["Coat"], "Sash": ["Sash", "Knot"], "Ribbons": ["Ribbon*"], "Head": ["Head"], "HairTop": ["HairTop"], "HairBack": ["HairBack"], "HairFront": ["HairFront"]}
arms = ["UpperTorso", "RightUpperArm", "LeftUpperArm"]
FOLLOW = {"Trunk": ["LowerTorso", *arms, "Head"], "Coat": ["LowerTorso", *arms], "Sash": ["LowerTorso", "UpperTorso"], "Ribbons": ["LowerTorso", "Ribbon1", "Ribbon2"], "Head": ["Head"], "HairTop": ["Head"], "HairBack": ["Head", "Hair1", "Hair2"], "HairFront": ["Head", "Fringe"]}
for side in ("Right", "Left"):
    SKINS |= {"Arm" + side: ["Arm" + side], "Glove" + side: ["Band" + side, "Fist" + side], "Cap" + side: ["Cap" + side], "Leg" + side: ["Leg" + side], "Boot" + side: ["Boot" + side, "Shoe" + side], "Tail" + side: ["Tail" + side]}
    a, b = [side + n for n in ("UpperArm", "LowerArm", "Hand")], [side + n for n in ("UpperLeg", "LowerLeg", "Foot")]
    FOLLOW |= {"Arm" + side: ["UpperTorso", *a], "Glove" + side: a[1:], "Cap" + side: ["UpperTorso", a[0]], "Leg" + side: ["LowerTorso", *b[:2]], "Boot" + side: b[1:], "Tail" + side: ["LowerTorso", side + "Coat1", side + "Coat2"]}
THIN = {"Glove": 0.013, "Ribbons": 0.013, "HairFront": 0.014}
whole = []
for name, some in SKINS.items():
    some = cmds.ls(*some, type="transform")
    if some != [name]:
        shapes.join(name, some)
    wide = next((w for start, w in THIN.items() if name.startswith(start)), 0.019)
    whole += [name, "Head_outline" if name == "Head" else shapes.outline(name + "_outline", name, wide, INK, triangles=0)]
shapes.rig(FOLLOW, JOINTS, FOLDER + "/figure.json", LOOSE, faces=list(FACES))
result = shapes.save(whole, FOLDER + "/figure.obj")
# fmt: on
