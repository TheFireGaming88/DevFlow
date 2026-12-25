"""A young drake in the studded creature style: 5.4 units tall, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: believable anatomy in crisp planes, colour that runs from dark feet to a
light back, strong painted shadows, layered details, and small square studs pressed into all of
it. Change the numbers at the top first.
"""

DEEP, BODY, HIGH = "#0e2f4c", "#138a86", "#7fe8b0"
BELLY, HORN, GEM = "#f7cf92", "#ecd2a0", "#ff3d74"
STUD = 0.17  # distance of the studs
SIZE = 1536

# fmt: off
keen = {"smooth": 2, "crisp": 2}
body = [(0, 1), (0.42, 0.93), (0.92, 0.5), (1, -0.15), (0.66, -0.82), (0, -1)]
shapes.form("Torso", body, [
    ((0, 2.0, -1.95), 0.26, 0.3), ((0, 2.1, -1.5), 0.6, 0.62), ((0, 2.12, -0.95), 0.72, 0.72),
    ((0, 2.1, -0.3), 0.6, 0.62), ((0, 2.28, 0.4), 0.86, 0.9), ((0, 2.5, 0.95), 0.84, 0.92),
    ((0, 2.7, 1.35), 0.52, 0.6)], sharp=(1, 2, 3), **keen)
shapes.form("Neck", body, [((0, 2.55, 0.85), 0.68, 0.74), ((0, 3.05, 1.3), 0.5, 0.56),
    ((0, 3.6, 1.42), 0.4, 0.44), ((0, 4.15, 1.4), 0.4, 0.42)], sharp=(1, 2, 3), up=(0, 0.3, -1), **keen)
shapes.form("Tail", body, [((0, 2.05, -1.6), 0.46, 0.46), ((0.12, 1.75, -2.4), 0.36, 0.36),
    ((0.5, 1.3, -3.2), 0.26, 0.26), ((1.15, 1.15, -3.85), 0.18, 0.18), ((1.9, 1.4, -4.15), 0.1, 0.1)],
    sharp=(1, 2, 3), up=(0, 1, 0), **keen)

# --- head: flat skull, wedge of a muzzle, heavy brow ---
skull = [(0, 1), (0.6, 0.94), (1, 0.42), (0.92, -0.3), (0.55, -0.85), (0, -0.95)]
snout = [(0, 1), (0.62, 0.9), (1, 0.25), (0.94, -0.5), (0.6, -0.9), (0, -0.95)]
shapes.form("Head", skull, [
    ((0, 4.3, 1.0), 0.36, 0.36), ((0, 4.42, 1.4), 0.6, 0.54), ((0, 4.36, 1.85), 0.62, 0.5),
    {"at": (0, 4.2, 2.2), "size": (0.46, 0.42), "outline": snout},
    {"at": (0, 4.08, 2.6), "size": (0.37, 0.31), "outline": snout},
    {"at": (0, 4.06, 2.92), "size": (0.36, 0.28), "outline": snout, "sharp": True},
    {"at": (0, 4.05, 3.06), "size": (0.24, 0.17), "outline": snout}], sharp=(1, 2, 3), **keen)
jaw = [(0, 1), (0.9, 0.95), (1, 0.1), (0.6, -1), (0, -1.05)]
shapes.form("Jaw", jaw, [((0, 4.06, 1.6), 0.44, 0.24), ((0, 3.78, 2.1), 0.36, 0.17),
    {"at": (0, 3.66, 2.55), "size": (0.29, 0.12), "sharp": True}, ((0, 3.68, 2.8), 0.16, 0.06)],
    sharp=(1, 2, 3), **keen)
face = {"edge": 0.5, "facets": True}
shapes.blade("Brow_L", [(0.2, 4.42, 2.5), (0.42, 4.62, 2.16), (0.62, 4.8, 1.7), (0.78, 5.0, 1.0)],
    [0.08, 0.2, 0.22, 0], 0.5, 0.35, up=(0.6, 0.8, 0.15), **face)
shapes.blade("Bridge", [(0, 4.3, 3.0), (0, 4.42, 2.6), (0, 4.68, 2.1), (0, 4.94, 1.5), (0, 5.05, 0.9)],
    [0.08, 0.2, 0.22, 0.28, 0], 0.35, 0.35, **face)
shapes.blade("Cheek_L", [(0.44, 4.1, 2.1), (0.64, 4.1, 1.75), (0.84, 4.08, 1.3), (1.14, 4.14, 0.7)],
    [0.06, 0.2, 0.22, 0], 0.4, 0.25, up=(1, -0.1, 0.25), **face)
shapes.form("Eye_L", [(0, 1), (1, 0.2), (0.3, -1), (0, -1)],
    [((0.36, 4.27, 2.36), 0), ((0.53, 4.35, 2.12), 0.12, 0.13), ((0.66, 4.48, 1.76), 0)],
    sharp="all", smooth=1, up=(-0.2, 1, 0.2))
shapes.blade("Pupil_L", [(0.56, 4.25, 2.2), (0.6, 4.36, 2.12), (0.62, 4.48, 2.06)], [0, 0.035, 0], 0.7,
    up=(1, 0, 0.6), smooth=1)
shapes.form("Nostril_L", [(0, 1), (1, 0), (0, -1)],
    [((0.14, 4.26, 3.02), 0), ((0.23, 4.25, 2.92), 0.05, 0.05), ((0.29, 4.27, 2.76), 0)],
    sharp="all", smooth=1, up=(1, 0.6, 0))
for i, (x, z, s) in enumerate(((0.24, 2.94, 0.2), (0.33, 2.72, 0.13), (0.35, 2.52, 0.16))):
    shapes.blade("Tooth%d_L" % i, [(x, 3.92, z), (x + 0.02, 3.92 - s * 0.6, z), (x, 3.92 - s * 1.2, z - 0.02)],
        [0.05, 0.045, 0], 0.9, smooth=1, up=(1, 0, 0))
horn = [(0, 1), (0.8, 0.7), (1, -0.1), (0.6, -0.85), (0, -1)]
for name, path, wide in (
    ("Horn_L", [(0.34, 4.72, 1.25), (0.56, 5.05, 0.8), (0.72, 5.24, 0.2), (0.7, 5.62, -0.4)], 0.17),
    ("Hornlet_L", [(0.58, 4.42, 1.2), (0.84, 4.5, 0.82), (1.02, 4.7, 0.44)], 0.1)):
    line = shapes._curve(path, 6)
    rings = []
    for i, p in enumerate(line):  # growth rings: each starts wide, ends narrow
        t = i / (len(line) - 1)
        rings.append({"at": p, "size": 0 if t == 1 else wide * (1 - t * 0.85) * (1 if i % 2 == 0 else 0.84),
                      "sharp": i % 2 == 0})
    shapes.form(name, horn, rings, sharp=(1, 2, 3), smooth=1, crisp=1, up=(-1, 0.4, 0))

# --- legs: a shoulder, an elbow that points back, big feet with claws ---
limb = [(0, 1), (0.72, 0.68), (1, -0.1), (0.62, -0.82), (0, -1)]
leg = {"sharp": (1, 2, 3), "up": (0, 0, 1), **keen}
shapes.form("Foreleg_L", limb, [((0.52, 2.72, 0.72), 0.3, 0.5), ((0.8, 2.15, 0.66), 0.36, 0.5),
    ((0.92, 1.5, 0.5), 0.25, 0.32), ((0.94, 0.95, 0.72), 0.22, 0.26), ((0.95, 0.42, 0.84), 0.24, 0.26)], **leg)
shapes.form("Hindleg_L", limb, [((0.45, 2.35, -1.0), 0.3, 0.66), ((0.8, 1.75, -0.86), 0.42, 0.64),
    ((0.92, 1.25, -0.62), 0.29, 0.4), ((0.92, 0.85, -1.12), 0.18, 0.25), ((0.92, 0.4, -1.1), 0.22, 0.26)], **leg)
paw = [(0, 1), (0.7, 0.8), (1, 0.05), (1, -1), (0, -1)]
for end, z in (("F", 0.9), ("H", -1.02)):
    shapes.form(f"Paw{end}_L", paw, [((0.94, 0.3, z - 0.3), 0.18, 0.2), ((0.95, 0.32, z), 0.33, 0.3),
        ((0.96, 0.24, z + 0.32), 0.38, 0.22), ((0.96, 0.18, z + 0.5), 0.3, 0.14)], sharp=(2, 3), **keen)
    for toe, x in enumerate((0.7, 0.96, 1.22)):
        way = (x - 0.96) * 0.5
        shapes.form("Toe%s%d_L" % (end, toe), paw, [((x, 0.22, z + 0.28), 0.12, 0.16),
            ((x + way * 0.6, 0.2, z + 0.55), 0.15, 0.17), ((x + way, 0.13, z + 0.74), 0.09, 0.1)], sharp=(2, 3), **keen)
        shapes.blade("Claw%s%d_L" % (end, toe), [(x + way, 0.2, z + 0.68), (x + way * 1.4, 0.2, z + 0.88),
            (x + way * 1.7, 0.03, z + 1.04)], [0.075, 0.065, 0], 1.1, smooth=1)
for name, path in (("Guard_F", [(0.98, 1.1, 1.0), (0.98, 1.6, 0.92), (0.96, 2.2, 1.12)]),
                   ("Guard_H", [(1.12, 1.1, -0.5), (1.24, 1.6, -0.42), (1.2, 2.1, -0.6)])):
    shapes.blade(name + "_L", path, [0.05, 0.2, 0], 0.4, 0.4, up=(0.7, 0.1, 0.7), **face)

# --- wings: an arm of three bones, a taut skin, claws ---
wrist = (2.3, 4.35, -0.35)
bones = {"Arm": [((0.55, 2.85, 0.35), 0.2), ((1.3, 3.25, -0.5), 0.17), ((1.5, 3.4, -0.62), 0.14)],
         "Forearm": [((1.42, 3.35, -0.62), 0.15), ((1.9, 3.95, -0.45), 0.13), (wrist, 0.13)]}
for name, sections in bones.items():
    shapes.form(name + "_L", limb, [(p, r, r * 1.1) for p, r in sections], sharp=(1, 2, 3), **keen)
fingers = [[wrist, (3.4, 5.3, -0.75), (4.25, 5.15, -1.5), (4.6, 4.3, -2.1)],
           [wrist, (3.2, 4.45, -1.2), (3.75, 3.8, -2.05), (3.8, 3.0, -2.6)],
           [wrist, (2.6, 3.75, -1.4), (2.75, 3.0, -2.2), (2.6, 2.25, -2.6)],
           [(1.5, 3.4, -0.62), (1.35, 3.0, -1.2), (1.2, 2.6, -1.7), (0.95, 2.2, -1.9)]]
for i, line in enumerate(fingers[:3]):
    shapes.form("Finger%d_L" % i, limb, [(p, r) for p, r in zip(line, (0.1, 0.085, 0.06, 0))],
        sharp=(1, 2, 3), smooth=2, crisp=1)
shapes.make("Skin_L", shapes.wing_mesh(fingers, 0.28, 0.16, 0.05, across=8, along=12), soft=60)
shapes.blade("Thumb_L", [(2.28, 4.42, -0.3), (2.36, 4.72, -0.1), (2.28, 4.98, 0.12)], [0.09, 0.075, 0], 0.9)

# --- layers: belly plates, a frill, crystals down the spine and at the tail ---
belly = [(0, 3.75, 1.86), (0, 3.2, 1.86), (0, 2.6, 1.78), (0, 2.0, 1.36), (0, 1.56, 0.9), (0, 1.42, 0.35),
         (0, 1.46, -0.2), (0, 1.42, -0.75)]
line = shapes._resample(shapes._curve(belly, 6), 13)
for i in range(13):
    a, b = line[i], line[min(i + 2, 13)]
    mid = tuple((p + q) / 2 for p, q in zip(a, b))
    way = shapes._unit(shapes._sub(b, a))
    out = shapes._cross((1, 0, 0), way)
    out = out if out[1] < 0.2 or out[2] > 0 else tuple(-c for c in out)
    wide = (0.24, 0.26, 0.3, 0.36, 0.44, 0.52, 0.54, 0.5, 0.45, 0.42, 0.42, 0.42, 0.3)[i]
    shapes.blade("Belly%02d" % i, [a, mid, b], [wide * 0.9, wide, wide * 0.55], 0.34, 0.3, 0.5, up=out, smooth=1)
for i, (y, z, long, lift) in enumerate(((4.5, 1.0, 1.0, 0.5), (4.2, 1.0, 1.05, 0.12), (3.9, 1.06, 0.85, -0.3))):
    shapes.blade("Frill%d_L" % i, [(0.42, y, z), (0.8, y + lift * 0.35, z - long * 0.45),
        (1.1, y + lift, z - long)], [0.1, 0.2, 0], 0.3, 0.2, up=(1, 0.2, 0.5), **face)
spine = [(0, 4.55, 0.85), (0, 3.7, 0.9), (0, 3.2, 0.5), (0, 3.0, -0.2), (0, 2.85, -1.0), (0, 2.5, -1.7),
         (0.12, 2.12, -2.4), (0.5, 1.6, -3.1)]
shapes.row("Crystal_spine", None, spine, piece="shard", count=12, size=(0.3, 0.85, 0.34), up=(0, 1, -0.25),
    swell=(0.6, 0.9, 1.25, 1.1, 0.8, 0.45), lean=30, vary=0.25)
shapes.row("Crystal_side", None, [(0.3, 3.0, 0.35), (0.34, 2.86, -0.3), (0.32, 2.7, -1.0)], piece="shard",
    count=4, size=(0.18, 0.48, 0.2), up=(0.5, 1, -0.25), swell=(0.8, 1.1, 0.7), lean=35, mirror=True, vary=0.3)
tip = (1.86, 1.4, -4.14)
for i, (dx, dy, dz, s) in enumerate(((1.0, 0.5, -0.15, 1.25), (0.5, 0.95, 0.1, 0.9), (0.75, -0.25, -0.5, 0.85),
                                     (0.8, 0.3, 0.75, 0.7))):
    shapes.blade("Crystal_tail%d" % i, [tip, tuple(p + d * 0.45 * s for p, d in zip(tip, (dx, dy, dz))),
        tuple(p + d * s for p, d in zip(tip, (dx, dy, dz)))], [0.08, 0.19 * s, 0], 0.8, facets=True)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")

# --- paint: a gradient over the whole body, painted light and shade, studs in everything ---
studs = {"relief": "studs", "size": STUD, "depth": 0.014, "vary": 0.42}


def light(colour, amount=0.6):
    return {"edge": 1, "colour": colour, "amount": amount}


back = {"colour": HIGH, "facing": (0, 1, 0), "amount": 0.45}
hide = [{"colours": [DEEP, "#1a7285", BODY, "#58d3a0"], "along": (0, 1, 0.12), "from": 0.1, "to": 4.9}, back,
        {"spots": 0.3, "cover": 0.3, "soft": 0.3, "colour": "#0e5566", "amount": 0.55, "seed": 4},
        {"dark": (0, 1, 0.5), "bias": -0.15, "soft": 0.35, "colour": "#3f5fa8", "mix": "multiply", "amount": 0.7},
        studs, light("#d6ffe6", 0.55)]
plate = [{"colours": ["#e08a4a", BELLY, "#ffe9c0"], "along": (0, 1, 0.4), "each": True}, studs, light("#fffbe8", 0.5)]
bone = [{"colours": ["#8a5a4e", HORN], "along": (0, 0.8, -0.6), "each": True}, light("#fffbe8", 0.5)]
gem = [{"colours": ["#6a0f4c", GEM, "#ff8fa8"], "along": (0, 1, -0.2), "each": True, "glow": 0.12}, light("#ffe0ea", 0.8)]
skin = [{"colours": ["#ff9d5c", "#f0406e", "#7a1f6a"], "along": (0.55, -0.35, -0.75)},
        {"colour": "#ffd08a", "edge": 0.8, "amount": 0.6}, studs]
names = shapes.paint({
    "Torso": hide, "Neck": hide, "Tail": hide, "?oreleg_?": hide, "Hindleg_?": hide, "Paw?_?": hide, "Toe*": hide,
    "Arm_?": hide, "Forearm_?": hide, "Finger*": hide,
    "Head": [*hide, {"colour": BELLY, "facing": (0, -1, 0), "amount": 0.4}], "Jaw": plate,
    "Brow_?": [{"colours": [DEEP, "#1a7285"]}, studs, light("#8ff0d8", 0.8)],
    "Bridge": [{"colours": ["#138a86", "#4fd0a0"], "along": (0, 0, 1)}, studs, light("#d6ffe6", 0.6)],
    "Cheek_?": [{"colours": ["#58d3a0", "#1a7285"], "along": (0.5, 0, -1)}, studs, light("#d6ffe6", 0.6)],
    "Frill*": [{"colours": ["#ffb46a", "#f0406e"], "along": (0.5, 0, -1), "each": True}, studs, light("#ffe6c0", 0.8)],
    "Belly*": plate, "Guard_*": [{"colours": [DEEP, "#1a7285", "#58d3a0"], "each": True}, studs, light("#d6ffe6", 0.8)],
    "Horn*": [*bone, studs], "Claw*": bone, "Tooth*": bone, "Thumb_?": bone,
    "Crystal*": gem, "Skin_?": skin, "Eye_?": {"colour": "#fff04a", "glow": 1}, "Pupil_?": {"colour": "#2a0820"},
    "Nostril*": {"colour": "#0a1c28"},
}, FOLDER + "/drake.png", "Drake", SIZE, shade=0.72, shadow=(0.16, 0.18, 0.42), roughness=0.55)
# fmt: on
head = [
    "Head",
    "Jaw",
    "Brow*",
    "Bridge",
    "Cheek*",
    "Eye*",
    "Pupil*",
    "Nostril*",
    "Tooth*",
    "Horn*",
    "Frill*",
]
shapes.pose(head, (0, 4.1, 1.3), turn=(4, 14, -4))
shapes.pose(["Foreleg_R", "PawF_R", "ToeF*_R", "ClawF*_R", "Guard_F_R"], (-0.6, 2.4, 0.7), turn=(-20, 0, 0),
            move=(0, 0.1, 0))  # fmt: skip
result = shapes.save(names, FOLDER + "/drake.obj")
