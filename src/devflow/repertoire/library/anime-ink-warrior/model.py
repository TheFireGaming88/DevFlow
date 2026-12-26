"""An oni warrior in the anime ink style: 6.6 units tall, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: large clean forms, light painted in with one hard step, drawn lines that
swell and end in points, an ink hull around everything. Change the numbers at the top first.
"""

shapes.begin("Warrior")  # takes away what the last run of this script left
SKIN, SKIN_DARK, INK = "#e8a674", "#a5583f", "#1b0c12"
CLOTH, CLOTH_DARK = "#c02a24", "#6d1019"
STEEL, BONE, HAIR = "#2a2c3d", "#efe3cb", "#15131c"
LIGHT = (0, 1, 0.75)  # from above and in front: both halves can share their paint
SIZE = 1536

round_cut = [(0, 1), (0.62, 0.86), (1, 0.25), (0.95, -0.35), (0.55, -0.9), (0, -1)]
chest_cut = [(0, 0.86), (0.5, 1), (0.93, 0.72), (1, 0), (0.75, -0.8), (0, -0.95)]


def limb(name, sections, cut=round_cut, sharp=(), crisp=1, **more):
    shapes.form(name, cut, sections, sharp=sharp, smooth=2, crisp=crisp, **more)


# --- body: heavy chest, narrow waist, all built from the hips up ---
limb(
    "Torso",
    [
        ((0, 2.98, 0.0), 0.5, 0.36),
        ((0, 3.3, 0.03), 0.54, 0.38),
        ((0, 3.75, 0.04), 0.64, 0.42),
        ((0, 4.25, 0.02), 0.93, 0.52),
        ((0, 4.7, -0.02), 1.08, 0.55),
        ((0, 5.02, -0.08), 0.92, 0.42),
        ((0, 5.2, -0.1), 0.42, 0.3),
    ],
    chest_cut,
    (2,),
)
for side, x in (("Pec", 0.45),):
    outline = [(0, 1), (0.8, 0.8), (1, 0.1), (0.75, -0.75), (0, -1)]
    slab = [((x - 0.44, 4.58, 0.44), 0.2, 0.05), ((x - 0.1, 4.52, 0.56), 0.36, 0.13)]
    slab += [((x + 0.26, 4.6, 0.46), 0.3, 0.13), ((x + 0.5, 4.74, 0.28), 0.12, 0.05)]
    shapes.form(side + "_L", outline, slab, (2,), 2, 1, up=(0, 0.15, 1))
limb("Neck", [((0, 5.05, -0.1), 0.36, 0.3), ((0, 5.35, -0.02), 0.25, 0.25), ((0, 5.6, 0.04), 0.24)])
trap = [((0.16, 5.38, -0.12), 0.1, 0.12), ((0.5, 5.18, -0.1), 0.17, 0.2)]
limb("Trap_L", [*trap, ((0.92, 5.0, -0.06), 0.14, 0.22)], up=(0, 1, 0))
limb(
    "Shoulder_L",
    [
        ((0.86, 5.0, -0.04), 0.2, 0.28),
        ((1.12, 4.92, -0.02), 0.38, 0.4),
        ((1.34, 4.6, 0.02), 0.36, 0.36),
        ((1.42, 4.22, 0.04), 0.2, 0.24),
    ],
    sharp=(2,),
)
limb(
    "Arm_L",
    [
        ((1.3, 4.55, 0.0), 0.22, 0.24),
        ((1.46, 4.12, 0.04), 0.3, 0.33),
        ((1.6, 3.72, 0.06), 0.22, 0.24),
        ((1.64, 3.55, 0.08), 0.2),
    ],
)

# --- armoured forearms and fists: as large as the thigh, as heroes have them ---
limb(
    "Guard_L",
    [
        {"at": (1.6, 3.72, 0.06), "size": 0.27, "sharp": True},
        ((1.68, 3.42, 0.14), 0.42, 0.44),
        ((1.78, 2.95, 0.3), 0.37, 0.38),
        {"at": (1.84, 2.62, 0.4), "size": 0.29, "sharp": True},
    ],
    sharp=(1, 3),
)
band = [{"at": (1.83, 2.68, 0.39), "size": 0.34, "sharp": True}]
limb("Cuff_L", [*band, {"at": (1.85, 2.56, 0.42), "size": 0.34, "sharp": True}], sharp=())
limb(
    "Fist_L",
    [
        ((1.85, 2.58, 0.42), 0.25, 0.27),
        ((1.87, 2.36, 0.48), 0.34, 0.38),
        ((1.88, 2.06, 0.5), 0.3, 0.35),
        ((1.88, 1.96, 0.5), 0.2, 0.24),
    ],
    [(0, 1), (0.8, 0.85), (1, 0.1), (0.85, -0.8), (0, -1)],
    (1, 3),
)
thumb = [((1.62, 2.42, 0.62), 0.1, 0.1), ((1.7, 2.3, 0.84), 0.12, 0.11), ((1.9, 2.24, 0.88), 0.08)]
limb("Thumb_L", thumb)
spikes = shapes.blade_mesh([(0, -0.1, 0), (0, 0.2, 0.04), (0, 0.5, 0.2)], [0.13, 0.11, 0], 0.8)
shapes.row("Spikes_L", "Guard_L", [(2.1, 3.5, 0.12), (2.16, 2.8, 0.38)], piece=spikes,
           count=3, size=0.9, lean=25)  # fmt: skip

# --- trousers: two bells that narrow at the shin; the folds are drawn ---
limb(
    "Hips",
    [((0, 3.12, 0.0), 0.56, 0.4), ((0, 2.85, 0), 0.66, 0.46), ((0, 2.55, 0), 0.5, 0.42)],
)
limb(
    "Trouser_L",
    [
        ((0.26, 2.9, 0.0), 0.3, 0.38),
        ((0.5, 2.5, 0.08), 0.5, 0.52),
        ((0.82, 1.85, 0.16), 0.62, 0.62),
        ((0.98, 1.35, 0.1), 0.56, 0.58),
        {"at": (1.0, 1.08, 0.04), "size": 0.3, "sharp": True},
    ],
    [(0, 1), (0.55, 0.92), (1, 0.4), (0.92, -0.4), (0.5, -0.95), (0, -1)],
    (2,),
)
shin = [((1.0, 1.2, 0.04), 0.25, 0.27), ((1.03, 0.85, -0.02), 0.27, 0.3)]
limb("Shin_L", [*shin, ((1.06, 0.4, 0.0), 0.19, 0.21), ((1.08, 0.2, 0.02), 0.2, 0.24)], sharp=(1,))
foot = [(0, 1), (0.6, 0.9), (1, 0.1), (1, -1), (0, -1)]
steps = [((1.05, 0.2, -0.24), 0.16, 0.18), ((1.09, 0.24, 0.04), 0.23, 0.24)]
steps += [((1.14, 0.17, 0.42), 0.27, 0.17), ((1.18, 0.12, 0.72), 0.2, 0.12)]
shapes.form("Boot_L", foot, steps, (2, 3), 2, 2)
shin_plate = [(1.0, 1.02, 0.3), (1.05, 0.72, 0.32), (1.09, 0.36, 0.26)]
shapes.blade("Greave_L", shin_plate, [0.2, 0.24, 0.1], 0.4, 0.35, 0.5, up=(0, 0, 1), facets=True)

# --- belt and the ends of its knot ---
ring = [{"at": (0, 3.02, 0.0), "size": (0.66, 0.49), "sharp": True}]
limb("Belt", [*ring, {"at": (0, 3.24, 0.02), "size": (0.63, 0.47), "sharp": True}], sharp=())
knot = [
    ((-0.2, 3.13, 0.5), 0.1, 0.08),
    ((0, 3.13, 0.56), 0.15, 0.13),
    ((0.2, 3.13, 0.5), 0.1, 0.08),
]
limb("Knot", knot, up=(0, 1, 0))
for i, (x, long) in enumerate(((-0.16, 1.35), (0.14, 1.7))):
    way = [(x, 3.08, 0.55), (x * 1.5, 3.08 - long * 0.4, 0.68), (x * 2.2, 3.08 - long, 0.74)]
    shapes.blade(f"Sash{i}", way, [0.1, 0.17, 0.2], 0.16, 0.05, 0.6, up=(0, 0, 1), smooth=1)

# --- head: a carved oni mask under a mane of blades ---
limb(
    "Head",
    [((0, 5.5, 0.06), 0.26, 0.28), ((0, 5.75, 0.06), 0.35, 0.36), ((0, 6.1, 0.0), 0.36, 0.4),
     ((0, 6.35, -0.04), 0.22, 0.25)],
)  # fmt: skip
mask = [(0, 1), (0.5, 0.86), (0.95, 0.2), (1, -0.5), (0, -0.7)]
front = [((0, 5.42, 0.3), 0.12, 0.12), ((0, 5.58, 0.32), 0.26, 0.2), ((0, 5.8, 0.28), 0.35, 0.25)]
front += [((0, 6.0, 0.24), 0.37, 0.26), ((0, 6.2, 0.18), 0.27, 0.2)]
shapes.form("Mask", mask, front, (1, 2), 2, 1)
nose = [((0, 5.98, 0.48), 0.05, 0.05), ((0, 5.86, 0.56), 0.08, 0.1), ((0, 5.76, 0.54), 0.1, 0.06)]
limb("Nose", nose, sharp=(1,))
brow = [(0.03, 5.94, 0.56), (0.2, 6.03, 0.53), (0.4, 6.2, 0.34)]
shapes.blade("Brow_L", brow, [0.06, 0.085, 0], 0.9, up=(0, 0.3, 1))
shapes.blade("Eye_L", [(0.07, 5.9, 0.515), (0.17, 5.925, 0.5), (0.31, 6.0, 0.4)], [0.02, 0.05, 0],
             0.4, up=(0, 0, 1))  # fmt: skip
fang = [(0.13, 5.6, 0.48), (0.16, 5.72, 0.56), (0.17, 5.84, 0.57)]
shapes.blade("Fang_L", fang, [0.045, 0.04, 0], 0.9, up=(0, 0, 1))
horn = [(0.2, 6.18, 0.26), (0.36, 6.44, 0.36), (0.5, 6.82, 0.3), (0.46, 7.2, 0.12)]
horn_cut = [(0, 1), (0.8, 0.6), (1, -0.1), (0.7, -0.7), (0, -1)]
sections = [(p, r) for p, r in zip(horn, (0.12, 0.105, 0.075, 0))]
shapes.form("Horn_L", horn_cut, sections, (1, 3), 2, 1)
mane = []
for ring_y, back, count, long, wide, rise in (
    (6.36, 0.0, 9, 0.8, 0.17, 1.0),
    (6.2, -0.06, 13, 1.25, 0.21, 0.62),
    (5.96, -0.12, 13, 1.35, 0.22, 0.16),
    (5.72, -0.14, 9, 0.85, 0.18, -0.35),
):
    for i in range(count):
        a = math.pi * (1 + 0.04 + 0.92 * i / (count - 1))
        grow = long * (0.85 + 0.3 * math.sin(i * 2.4 + ring_y * 9))
        x, z = math.cos(a), math.sin(a)
        out, up = grow * (1 - 0.45 * abs(rise)), grow * rise
        root = (x * 0.25, ring_y, back + z * 0.25)
        bend = (x * (0.3 + out * 0.6), ring_y + up * 0.35, back + z * (0.3 + out * 0.6))
        end = (x * (0.3 + out * 0.95), ring_y + up + 0.2, back + z * (0.3 + out * 0.85))
        turn = 26 * math.sin(i * 1.7)
        mane.append(shapes.blade_mesh([root, bend, end], [wide * 0.9, wide, 0], 0.55, turn=turn))
shapes.make("Mane", shapes._join(mane), soft=32)

# --- a torn coat that hangs from the shoulders and flares behind ---
grid = []
for i in range(17):
    a = math.radians(-34 + 248 * i / 16)
    x, z = math.cos(a), -math.sin(a)
    fold = 0.09 * math.sin(i * 2.35)
    row = []
    for k, (y, wide, deep) in enumerate(
        (
            (5.12, 1.12, 0.46),
            (4.72, 1.52, 0.66),
            (4.0, 1.62, 0.9),
            (3.1, 1.9, 1.12),
            (2.0, 2.2, 1.4),
        )
    ):
        torn = (0.34 * (i % 2) + 0.2 * math.sin(i * 1.9)) if k == 4 else 0
        row.append((x * (wide + fold * k * 0.5), y + torn, -0.1 + z * (deep + fold * k * 0.5)))
    grid.append(row)
shapes.sheet("Coat", grid, 0.09)
lapel = [((0.72, 4.0, 0.6), 0.04, 0.05), ((0.84, 4.7, 0.56), 0.12, 0.15)]
lapel += [((0.74, 5.26, 0.1), 0.17, 0.17), ((0.0, 5.3, -0.52), 0.18, 0.2)]
limb("Collar_L", lapel, up=(0.7, 0.4, 0.6))

LEFT = "Pec Trap Shoulder Arm Guard Cuff Fist Thumb Spikes Trouser Shin Boot Greave Brow Eye Fang"
for name in [*LEFT.split(), "Horn", "Collar"]:
    shapes.mirror(name + "_L", name + "_R")

# --- paint: flat colour, one hard shadow, drawn lines ---
shadow = {"dark": LIGHT, "bias": 0.3, "soft": 0.03, "wave": 0.16, "size": 0.35, "mix": "multiply"}
corner = {"ink": 0.8, "colour": INK, "amount": 0.9}
contact = {"hollow": 2.6, "step": 0.62, "colour": INK, "amount": 0.75}


def ink(radius, *lines, **more):
    return {"strokes": lines, "radius": radius, "colour": INK, "soft": 0.3, **more}


def lit(colour, bias=0.86, amount=0.8, **more):
    return {"light": LIGHT, "bias": bias, "soft": 0.05, "colour": colour, "amount": amount, **more}


skin = [{"colour": SKIN}, {**shadow, "colour": "#c06a52"}, lit("#ffd2a0", 0.93, 0.7)]
abs_lines = [
    [(0, 4.3, 0.6), (0.01, 3.8, 0.5), (0, 3.3, 0.45)],
    *[[(0.03, y, 0.5), (0.2, y - 0.05, 0.5), (0.36, y + 0.03, 0.4)] for y in (4.05, 3.8, 3.56)],
    [(0.42, 4.15, 0.45), (0.44, 3.7, 0.38), (0.36, 3.3, 0.38)],
    *[[(0.86 - i * 0.05, 4.12 - i * 0.18, 0.3), (0.62 - i * 0.04, 3.98 - i * 0.18, 0.42)]
      for i in range(4)],
    [(0.1, 5.02, 0.4), (0.4, 5.06, 0.4), (0.8, 5.05, 0.25)],
    [(0.5, 3.45, 0.38), (0.3, 3.3, 0.42), (0.16, 3.18, 0.44)],
]  # fmt: skip
folds = [
    [(0.12, 2.86, 0.42), (0.5, 2.4, 0.66), (0.78, 2.0, 0.8)],
    [(0.2, 2.7, 0.45), (0.42, 2.2, 0.66), (0.5, 1.8, 0.7)],
    [(0.62, 2.7, 0.4), (0.9, 2.3, 0.62), (1.15, 1.95, 0.62)],
    [(0.98, 1.12, 0.35), (0.86, 1.45, 0.72), (0.7, 1.75, 0.8)],
    [(1.05, 1.12, 0.35), (1.12, 1.45, 0.66), (1.2, 1.8, 0.62)],
    [(1.2, 1.12, 0.2), (1.4, 1.5, 0.4), (1.42, 1.9, 0.3)],
    [(0.86, 1.1, 0.35), (0.66, 1.35, 0.6), (0.52, 1.55, 0.62)],
]
cloth = [{"colour": CLOTH}, {**shadow, "colour": "#7a2438", "wave": 0.34}, lit("#ea5138", 0.9, 0.6)]
steel = [
    {"colour": STEEL},
    {**shadow, "colour": "#4a4668"},
    lit("#8f9cc6", 0.78, 1, wave=0.2, size=0.25),
]
plan = {
    "Torso": [*skin, contact, ink(0.028, *abs_lines, mirror=True)],
    "Pec_?": [*skin, corner],
    "Neck": [*skin, contact, ink(0.02, [(0.05, 5.2, 0.3), (0.16, 5.5, 0.2)], mirror=True)],
    "Trap_?": [*skin, contact],
    "Shoulder_?": [
        *skin,
        ink(0.026, [(1.0, 4.9, 0.4), (1.2, 4.55, 0.42), (1.36, 4.25, 0.3)],
            [(1.3, 4.95, 0.3), (1.44, 4.62, 0.34)]),
        contact,
    ],
    "Arm_?": [
        *skin,
        ink(0.024, [(1.3, 4.3, 0.3), (1.46, 3.95, 0.4), (1.56, 3.75, 0.3)],
            [(1.62, 4.2, 0.24), (1.72, 3.95, 0.24)]),
        contact,
    ],
    "Trouser_?": [*cloth, ink(0.034, *folds), contact],
    "Hips": [*cloth, contact],
    "Guard_?": [*steel, corner],
    "Greave_?": [*steel, corner],
    "Fist_?": [*steel, corner, contact,
               ink(0.02, *[[(1.56 + i * 0.15, 2.36, 0.9), (1.6 + i * 0.14, 2.16, 0.92),
                            (1.64 + i * 0.13, 1.98, 0.8)] for i in range(1, 4)])],
    "Thumb_?": [*steel, contact],
    "Boot_?": [*steel, corner],
    "Spikes_?": [{"colour": BONE}, {**shadow, "colour": "#a08a94"}, corner],
    "Cuff_?": [{"colour": "#d9a637"}, {**shadow, "colour": "#a0603c"}, corner],
    "Shin_?": [{"colour": BONE}, {**shadow, "colour": "#a08a94"},
               {"stripes": 0.13, "along": (0.25, 1, 0), "cover": 0.13, "wave": 0.4, "soft": 0.1,
                "colour": INK}],
    "Belt": [{"colour": BONE}, {**shadow, "colour": "#a08a94"},
             {"stripes": 0.075, "along": (0.1, 1, 0), "cover": 0.16, "wave": 0.5, "soft": 0.1,
              "colour": INK}],
    "Knot": [{"colour": BONE}, {**shadow, "colour": "#a08a94"}, contact],
    "Sash?": [{"colour": BONE}, {**shadow, "colour": "#a08a94"}, corner],
    "Head": {"colour": HAIR},
    "Mask": [{"colour": "#a81c22"}, {**shadow, "colour": "#6a2440"}, lit("#e8503c", 0.8, 0.8), corner,
             ink(0.022, [(0.02, 5.63, 0.55), (0.14, 5.6, 0.52), (0.3, 5.7, 0.36)],
                 [(0.1, 5.8, 0.56), (0.24, 5.74, 0.5), (0.34, 5.6, 0.3)],
                 [(0.05, 6.1, 0.46), (0.02, 6.24, 0.36)], mirror=True)],
    "Nose": [{"colour": "#a81c22"}, {**shadow, "colour": "#6a2440"}, corner],
    "Brow_?": [{"colour": HAIR}, lit("#54506e", 0.6)],
    "Eye_?": {"colour": "#ffd23a", "glow": 0.8},
    "Fang_?": [{"colour": BONE}, corner],
    "Horn_?": [{"colours": ["#6a5562", BONE, "#fff6e0"], "along": "y"}, {**shadow, "colour": "#a08a94"},
               {"stripes": 0.12, "along": (0.2, 1, 0), "cover": 0.12, "soft": 0.1, "to": 6.7,
                "at": (0.36, 6.4, 0.3), "radius": 0.42, "colour": INK, "mirror": True}],
    "Mane": [{"colour": HAIR}, lit("#4c4b78", 0.62, 1), {"edge": 1, "colour": "#6d6fa8", "amount": 0.5}],
    "Coat": [{"colour": "#2b3050"}, {**shadow, "colour": "#5a5478", "wave": 0.3, "bias": 0.1},
             lit("#474f7c", 0.62, 0.8, wave=0.25),
             {"colour": "#c08a2c", "facing": (0, 0, -1), "at": (0, 2.2, -1.4), "radius": (2.4, 0.42, 1.6),
              "soft": 0.04},
             ink(0.034, *[[(math.cos(a) * 1.5, 4.7, -0.1 - math.sin(a) * 0.7),
                          (math.cos(a) * 1.75, 3.6, -0.1 - math.sin(a) * 1.0),
                          (math.cos(a) * 2.05, 2.4, -0.1 - math.sin(a) * 1.3)]
                         for a in (0.05, 0.5, 0.95, 1.4, 1.75, 2.2, 2.65, 3.1)], colour="#0a0b16")],
    "Collar_?": [{"colour": "#efe3cb"}, {**shadow, "colour": "#a08a94"},
                 {"stripes": 0.2, "along": (0.3, 1, 0.2), "cover": 0.12, "wave": 0.5, "soft": 0.1,
                  "colour": INK}, contact],
}  # fmt: skip
names = shapes.paint(plan, FOLDER + "/warrior.png", "Warrior", SIZE, shade=0, roughness=0.9,
                     triangles=6800, fine={"Head": 1.5, "Mask": 4, "Eye_?": 4, "Nose": 2, "Fist_?": 1.5, "Coat": 0.7})  # fmt: skip
shapes.outline("Outline", names, 0.028)
result = shapes.save([*names, "Outline"], FOLDER + "/warrior.obj")
