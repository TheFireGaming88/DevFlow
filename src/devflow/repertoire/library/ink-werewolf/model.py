"""A werewolf warrior, anime ink: about 7 units tall, feet at y = 0, facing +z."""

shapes.begin("Wolf")  # takes away what the last run of this script left
FUR, FUR_D, PALE = "#4a5578", "#333761", "#c9d0e4"
INK = "#120c1e"
CLOTH, CLOTH_D = "#a8202e", "#54102a"
LIGHT = (0, 1, 0.75)
SIZE = 1024

round_cut = [(0, 1), (0.62, 0.86), (1, 0.25), (0.92, -0.4), (0.5, -0.9), (0, -1)]
chest_cut = [(0, 0.86), (0.5, 1), (0.95, 0.68), (1, -0.05), (0.7, -0.82), (0, -0.95)]


def form(name, sections, cut=round_cut, sharp=(), crisp=1, **more):
    shapes.form(name, cut, sections, sharp=sharp, smooth=1, crisp=1, **more)


def tufts(name, locks, soft=32, thick=.5, fat=1.0):
    """Pointed blades of fur: (root, bend, tip, width)."""
    meshes = [shapes.blade_mesh([a, b, c], [w * .85 * fat, w * fat, 0], thick, smooth=1) for a, b, c, w in locks]
    shapes.make(name, shapes.merged(meshes), soft=soft)


# --- torso: V shape, huge chest, thin waist, hunched forward ---
form("Torso", [((0, 3.0, -0.1), .46, .34), ((0, 3.45, -0.06), .44, .33), ((0, 3.95, 0.02), .68, .44),
               ((0, 4.5, 0.08), 1.08, .62), ((0, 4.95, 0.05), 1.18, .62), ((0, 5.3, -0.05), .9, .48),
               ((0, 5.52, -0.08), .4, .3)], chest_cut, (2, 3))
form("Pec_L", [((0.04, 4.82, .62), .2, .08), ((.4, 4.72, .7), .38, .17), ((.8, 4.84, .56), .3, .15),
               ((1.04, 5.02, .34), .1, .06)], sharp=(2,), up=(0, .2, 1))
form("Neck", [((0, 5.25, -.05), .5, .42), ((0, 5.6, .14), .38, .36), ((0, 5.86, .32), .28, .28)])
form("Hips", [((0, 3.18, -.1), .5, .36), ((0, 2.9, -.1), .62, .42), ((0, 2.62, -.08), .34, .3)])

# --- arms: long, forearms larger than upper arms ---
form("Shoulder_L", [((.95, 5.2, -.04), .25, .32), ((1.3, 5.12, 0), .46, .48), ((1.55, 4.75, .04), .4, .4),
                    ((1.62, 4.35, .04), .22, .25)], sharp=(2,))
form("Arm_L", [((1.5, 4.7, 0), .24, .26), ((1.72, 4.22, 0), .33, .36), ((1.88, 3.8, -.02), .22, .24),
               ((1.92, 3.62, 0), .2, .2)], sharp=(2,))
form("Fore_L", [((1.88, 3.8, -.04), .24, .26), ((2.04, 3.4, .12), .43, .45), ((2.14, 2.98, .34), .3, .32),
                ((2.18, 2.72, .48), .18, .19)], sharp=(1, 3))
form("Hand_L", [((2.17, 2.76, .46), .19, .16), ((2.22, 2.5, .6), .36, .2), ((2.24, 2.24, .72), .34, .17),
                ((2.24, 2.12, .76), .2, .1)], sharp=(1, 2))
for i, x in enumerate((-.24, 0, .24)):
    base = (2.24 + x, 2.22, .76)
    form(f"Finger{i}_L", [(base, .11, .11), ((2.25 + x * 1.3, 1.98, .9), .09, .1),
                          ((2.25 + x * 1.4, 1.82, .94), .06, .07)])
    # energy claw: a long hooked blade of blue light
    p = [(2.25 + x * 1.4, 1.9, .94), (2.27 + x * 1.75, 1.45, 1.22), (2.25 + x * 1.9, 1.05, 1.6),
         (2.18 + x * 1.9, .9, 2.08)]
    shapes.blade(f"Claw{i}_L", p, [.13, .18, .12, 0], .4, up=(1, 0, 0))
thumb = [((1.98, 2.55, .66), .11, .11), ((1.82, 2.32, .84), .09, .09), ((1.8, 2.14, .94), .06, .06)]
form("Thumb_L", thumb)
shapes.blade("Claw3_L", [(1.8, 2.18, .94), (1.7, 1.86, 1.2), (1.74, 1.62, 1.55)], [.09, .09, 0], .42, up=(1, 0, 0))

# --- digitigrade legs: thigh forward, hock back, long paw ---
form("Thigh_L", [((.38, 3.0, -.1), .34, .4), ((.66, 2.55, .12), .48, .54), ((.9, 2.05, .42), .31, .36),
                 ((.96, 1.86, .5), .22, .25)], sharp=(1, 2))
form("Shin_L", [((.95, 2.0, .48), .24, .26), ((1.04, 1.6, .12), .3, .33), ((1.12, 1.08, -.36), .17, .18),
                ((1.13, .92, -.42), .16, .17)], sharp=(2,))
form("Hock_L", [((1.12, 1.08, -.4), .17, .18), ((1.16, .62, -.2), .15, .16), ((1.2, .28, .1), .2, .18)], sharp=(1, 3))
paw = [(0, 1), (.65, .85), (1, .1), (1, -1), (0, -1)]
shapes.form("Paw_L", paw, [((1.2, .24, -.06), .2, .2), ((1.22, .22, .25), .34, .22), ((1.24, .14, .56), .34, .14)],
            sharp=(2, 3), smooth=1, crisp=1)
for i, x in enumerate((-.22, 0, .22)):
    shapes.blade(f"Toe{i}_L", [(1.24 + x, .16, .5), (1.25 + x * 1.2, .2, .82), (1.25 + x * 1.3, .03, 1.1)],
                 [.13, .09, 0], .8)

# --- head: wolf skull, long muzzle, open jaws ---
skull = [(0, 1), (.5, .92), (1, .25), (.85, -.5), (0, -.8)]
shapes.form("Head", skull, [((0, 5.98, .0), .24, .22), ((0, 6.08, .28), .48, .38), ((0, 6.08, .6), .45, .32),
                            ((0, 5.99, .82), .24, .21), ((0, 5.93, 1.18), .18, .15), ((0, 5.9, 1.5), .13, .11)],
            (1, 2, 3), 2, 1)
shapes.form("Nose", skull, [((0, 5.97, 1.44), .12, .09), ((0, 5.97, 1.58), .13, .1), ((0, 5.93, 1.66), .05, .04)], (1, 2), 2, 1)
jaw = [(0, .7), (.8, .8), (1, 0), (.6, -.85), (0, -1)]
shapes.form("Jaw", jaw, [((0, 5.82, .3), .34, .15), ((0, 5.6, .72), .23, .11), ((0, 5.44, 1.1), .15, .09),
                         ((0, 5.36, 1.36), .08, .06)], (1, 2), 2, 1)
shapes.form("Mouth", jaw, [((0, 5.86, .36), .28, .07), ((0, 5.74, .76), .16, .08), ((0, 5.6, 1.08), .09, .05)], (), 1, 1)
for k, (z, y, long) in enumerate(((1.4, 5.86, .28), (1.14, 5.86, .14), (.92, 5.88, .2))):
    shapes.blade(f"Fang{k}_L", [(.11 + k * .025, y, z), (.13 + k * .025, y - long * .6, z + .03),
                                 (.12 + k * .025, y - long, z - .02)], [.05, .035, 0], .8, up=(1, 0, 0))
shapes.blade("Tooth_L", [(.09, 5.4, 1.26), (.11, 5.54, 1.3), (.1, 5.68, 1.27)], [.045, .03, 0], .8, up=(1, 0, 0))
shapes.blade("Brow_L", [(.02, 6.19, .86), (.24, 6.3, .78), (.5, 6.46, .44), (.68, 6.6, .12)], [.07, .11, .08, 0], .8, up=(0, .6, 1))
shapes.blade("Eye_L", [(.09, 6.13, .9), (.24, 6.17, .84), (.42, 6.3, .66)], [.015, .065, 0], .5, up=(.35, 0, 1))
shapes.form("Ear_L", [(0, 1), (.9, .1), (.5, -.6), (0, -.3)],
            [((.3, 6.28, .2), .22, .14), ((.48, 6.72, .08), .18, .11), ((.62, 7.12, -.1), .08, .05), ((.7, 7.38, -.26), 0)], (1, 2), 2, 1)
tufts("Cheek_L", [((.36, 5.98, .45), (.72, 5.82, .26), (1.0, 5.86, -.1), .17),
                  ((.34, 5.84, .35), (.66, 5.56, .2), (.9, 5.4, -.14), .18),
                  ((.3, 6.12, .3), (.66, 6.14, .06), (.98, 6.28, -.3), .14)])

# --- mane: rows of pointed blades that sweep back and down ---
mane = []
for y, z, r, count, long, wide in ((6.34, .1, .3, 7, .95, .15), (6.02, -.02, .42, 11, 1.25, .2),
                                   (5.6, -.1, .6, 13, 1.35, .25), (5.2, -.22, .72, 11, 1.25, .26)):
    for i in range(count):
        a = math.pi * (-.04 + 1.08 * i / (count - 1))
        x, s = math.cos(a), math.sin(a)
        g = long * (.8 + .35 * math.sin(i * 2.3 + y * 7))
        root = (x * r * .85, y + s * r * .35 - .05, z - .1 * s)
        bend = (x * (r + g * .35), y + s * r * .45 + s * g * .3 - .1, z - g * .45)
        tip = (x * (r + g * .62), y + s * r * .4 + s * g * .34 - g * .3, z - g * .95)
        mane.append(shapes.blade_mesh([root, bend, tip], [wide * 1.15, wide * 1.35, 0], .45, turn=22 * math.sin(i * 1.7), smooth=1))
shapes.make("Mane", shapes.merged(mane), soft=32)
ruff = []
for x, y, z, long, w in ((0, 5.3, .66, 1.25, .2), (.22, 5.42, .6, 1.0, .19), (.45, 5.5, .5, .85, .18),
                         (.68, 5.56, .34, .72, .17), (.12, 5.56, .52, .7, .17), (.36, 5.6, .46, .6, .15)):
    for sx in ((1,) if x == 0 else (1, -1)):
        ruff.append(((sx * x, y, z - .08), (sx * x * 1.35, y - long * .35, z + .24), (sx * x * 1.8, y - long, z + .1), w))
tufts("Ruff", ruff, thick=.25)
# fur that lies over each other and points down the limb
BACK = (60, 300)  # leaves the front planes of the muscles free
shapes.fur("Crest_L", [((1.42, 5.0, -.04), .44, .46), ((1.6, 4.66, 0), .43, .44), ((1.72, 4.3, 0), .35, .37)],
           lock=(.3, .13, .42), tilt=17, part=(-60, 200))
shapes.fur("ThighFur_L", [((.5, 2.95, -.12), .5, .5), ((.7, 2.5, .08), .52, .56), ((.9, 2.05, .4), .36, .42), ((.96, 1.8, .42), .27, .3)],
           lock=(.3, .13, .4), tilt=15)
shapes.fur("Elbow_L", [((1.74, 4.3, 0), .33, .35), ((1.84, 3.95, -.03), .27, .29), ((1.93, 3.62, .02), .32, .34)],
           lock=(.26, .12, .36), tilt=18)
shapes.fur("Calf_L", [((.95, 2.0, .46), .24, .26), ((1.04, 1.6, .1), .31, .34), ((1.12, 1.1, -.36), .2, .21)],
           lock=(.22, .11, .32), tilt=16)
shapes.fur("Tail", [((0, 2.9, -.4), .1, .1), ((.25, 2.5, -1.2), .3, .3), ((.8, 1.8, -1.9), .42, .42), ((1.5, 1.5, -2.3), .3, .3), ((2.0, 1.7, -2.6), .06, .06)],
           lock=(.34, .16, .5), tilt=20)


# --- torn cloak: from the shoulders, long points at the hem, flung to one side ---
grid = []
N = 29
for i in range(N):
    a = math.radians(8 + 164 * i / (N - 1))
    x, z = math.cos(a), -math.sin(a)
    fold = math.sin(i * 1.55)
    torn = (0, .95, .25, 1.35, .1, .6, .35)[i % 7]
    row = []
    for k, (y, wide, deep) in enumerate(((5.28, 1.15, .62), (4.6, 1.3, .95), (3.6, 1.65, 1.25),
                                        (2.6, 2.05, 1.55), (1.7, 2.35, 1.85), (.55, 2.6, 2.1))):
        f = fold * .05 * k
        yy = y + (torn if k == 5 else .3 * torn if k == 4 else 0)
        row.append((x * (wide + f) - .07 * k * k * .5, yy, z * (deep + f * 2) - .05))
    grid.append(row)
shapes.sheet("Cloak", grid, .07)

# --- gear: one pauldron (the broken symmetry), bracers, belt, tabard ---
for k, (y, out, w) in enumerate(((5.5, 1.5, .5), (5.18, 1.82, .46), (4.84, 1.96, .38))):
    shapes.blade(f"Plate{k}", [(out - .15, y - .02, -.6), (out + .02, y + .1, 0), (out - .15, y - .02, .62)],
                 [w * .45, w, 0], .3, .3, .5, up=(.7, .75, 0), facets=True)
shapes.blade("Horn", [(1.6, 5.6, -.1), (2.05, 6.0, -.2), (2.3, 6.55, -.45)], [.19, .13, 0], .7)
form("Bracer_L", [{"at": (1.99, 3.45, .08), "size": .46, "sharp": True}, ((2.1, 3.1, .27), .37, .39),
                  {"at": (2.17, 2.8, .43), "size": .26, "sharp": True}], sharp=(1, 3))
form("Belt", [{"at": (0, 3.08, -.08), "size": (.62, .46), "sharp": True},
              {"at": (0, 3.36, -.07), "size": (.56, .43), "sharp": True}])
form("Buckle", [((0, 3.22, .32), .1, .1), ((0, 3.22, .42), .23, .22), ((0, 3.22, .5), .08, .08)], sharp=(1, 2, 3, 4), up=(0, 1, 0))
shapes.blade("Tabard", [(0, 3.1, .38), (.02, 2.4, .62), (.06, 1.7, .72), (.14, 1.15, .7)], [.3, .28, .34, 0], .12, up=(0, 0, 1))
shapes.blade("Strap", [(1.15, 5.35, .42), (.45, 4.55, .9), (-.15, 3.9, .55), (-.48, 3.35, .34)], [.11, .12, .11, .1], .3, up=(0, 0, 1))

LEFT = ["Pec", "Shoulder", "Arm", "Fore", "Hand", "Thumb", "Thigh", "Shin", "Hock", "Paw", "Brow", "Eye",
        "Ear", "Cheek", "Elbow", "Calf", "Crest", "ThighFur", "Bracer", "Tooth"]
LEFT += [f"Finger{i}" for i in range(3)] + [f"Claw{i}" for i in range(4)] + [f"Toe{i}" for i in range(3)]
LEFT += [f"Fang{i}" for i in range(3)]
for n in LEFT:
    shapes.mirror(n + "_L", n + "_R")

# --- paint: flat tones, one hard shadow, small light, ink strokes ---
shadow = {"dark": LIGHT, "bias": .3, "soft": .03, "wave": .16, "size": .35, "mix": "multiply"}
corner = {"ink": .8, "colour": INK, "amount": .9}
contact = {"hollow": 2.6, "step": .62, "colour": INK, "amount": .75}


def lit(colour, bias=.86, amount=.8, **more):
    return {"light": LIGHT, "bias": bias, "soft": .05, "colour": colour, "amount": amount, **more}


def ink(radius, *lines, **more):
    return {"strokes": lines, "radius": radius, "colour": INK, "soft": .3, **more}


def cel(base, dark, hi, *more):
    return [{"colour": base}, {**shadow, "colour": dark}, lit(hi), *more]


fur = cel(FUR, "#6a5a94", "#94a8d4", contact)
pale = cel(PALE, "#8c84b8", "#ffffff")
locks = [{"colours": [FUR_D, FUR, "#7688b8"], "along": "y", "each": True}, {**shadow, "colour": "#6a5a94"},
         lit("#a4bcec", .66, .9), {"edge": 1, "colour": "#8ea4d8", "amount": .5}]
belly = [[(0, 4.45, .7), (0, 3.9, .5), (0, 3.35, .32)],
         *[[(.04, y, .55), (.22, y - .06, .5), (.4, y + .05, .35)] for y in (4.2, 3.9, 3.6)],
         [(.5, 4.3, .5), (.48, 3.8, .35), (.34, 3.4, .28)]]
plan = {
    "Torso": [*cel(FUR, "#6a5a94", "#94a8d4"),
              {"colour": "#b9bfda", "path": [(0, 4.3, .65), (0, 3.3, .35)], "radius": .36, "soft": .05},
              contact, ink(.028, *belly, mirror=True)],
    "Pec_?": fur, "Neck": fur, "Shoulder_?": fur, "Hips": [{"colour": CLOTH_D}, contact],
    "Arm_?": [*fur, ink(.024, [(1.6, 4.55, .3), (1.76, 4.1, .34), (1.86, 3.85, .2)])],
    "Fore_?": fur, "Thigh_?": [*cel("#35304e", "#6a5a94", "#6c6c9c"),
                               ink(.03, [(.55, 2.95, .35), (.85, 2.5, .62), (.95, 2.1, .72)], colour=INK)],
    "Shin_?": fur, "Hock_?": fur, "Hand_?": fur, "Finger?_?": fur, "Thumb_?": fur, "Paw_?": fur,
    "Head": [*cel(FUR, "#6a5a94", "#94a8d4"),
             {"colour": PALE, "path": [(0, 5.82, .85), (0, 5.8, 1.45)], "radius": .2, "soft": .03},
             corner, ink(.018, [(.13, 6.08, 1.0), (.14, 6.04, 1.2), (.1, 6.0, 1.4)],
                         [(.2, 6.0, .92), (.3, 5.98, .72), (.42, 6.03, .55)],
                         [(.02, 6.36, .6), (.02, 6.2, .86)], mirror=True)],
    "Jaw": pale, "Nose": cel("#1c1830", "#584878", "#7880b0"), "Mouth": {"colours": ["#3a0618", "#b02c48"], "along": "z"},
    "Brow_?": cel(FUR_D, "#6a5a94", "#8ea4d8", corner),
    "Eye_?": {"colour": "#8ff6ff", "glow": 1},
    "Ear_?": [*locks, {"colour": "#8a3858", "facing": (0, 0, 1), "at": (.5, 6.75, .15), "radius": .28,
                       "soft": .03, "mirror": True}],
    "Fang?_?": cel("#f4ecd8", "#b0a0b8", "#ffffff", corner), "Tooth_?": cel("#f4ecd8", "#b0a0b8", "#ffffff"),
    "Toe?_?": cel("#2a2438", "#5a4870", "#8890b8"),
    "Claw?_?": {"colours": ["#6ae8ff", "#0a9cff", "#1030e0"], "along": "y", "each": True, "glow": .7},
    "Mane": locks, "Cheek_?": locks, "Elbow_?": locks, "Calf_?": locks, "Crest_?": locks, "ThighFur_?": locks, "Tail": locks, "Ruff": cel("#8e9cc4", "#6a5a94", "#e4ecff"),
    "Cloak": [*cel(CLOTH, "#70305c", "#e8503c"),
              {"colour": "#2a0c20", "at": (0, .9, -1.6), "radius": (3.5, 1.1, 2.5), "soft": .7, "amount": .7},
              ink(.035, *[[(math.cos(a) * 1.3, 4.7, -math.sin(a) * .95), (math.cos(a) * 1.7 - .2, 3.3, -math.sin(a) * 1.35),
                           (math.cos(a) * 2.2 - .6, 1.8, -math.sin(a) * 1.85)]
                          for a in (.3, .75, 1.15, 1.6, 2.0, 2.45, 2.85)])],
    "Plate?": cel("#3a3c58", "#585078", "#a8b4e0", {"edge": 1, "colour": "#e0b450", "amount": 1, "step": .6}),
    "Bracer_?": cel("#3a3c58", "#585078", "#a8b4e0", {"edge": 1, "colour": "#e0b450", "amount": 1, "step": .6}),
    "Horn": cel("#d8ceb8", "#8c7c98", "#ffffff", corner),
    "Belt": cel("#5a3420", "#70486c", "#b07040", corner),
    "Buckle": {"colour": "#8ff6ff", "glow": .8},
    "Tabard": cel(CLOTH, "#70305c", "#e8503c", {"edge": 1, "colour": "#e0b450", "amount": .9},
                  ink(.03, [(-.05, 2.9, .5), (.0, 2.1, .72), (.08, 1.4, .74)])),
    "Strap": cel("#5a3420", "#70486c", "#b07040", corner),
}
names = shapes.paint(plan, FOLDER + "/wolf.png", "Wolf", SIZE, shade=0, roughness=.9)
head = [n for n in names if n.split("_")[0].rstrip("012") in ("Head", "Nose", "Jaw", "Mouth", "Brow", "Eye", "Ear", "Cheek", "Fang", "Tooth")]
shapes.pose(head, (0, 5.9, .2), (6, -12, 4))
def side(s):
    return [n for n in names if n.endswith("_" + s) and n.split("_")[0].rstrip("0123") in
            ("Shoulder", "Arm", "Fore", "Hand", "Finger", "Thumb", "Claw", "Elbow", "Bracer", "Crest")]


shapes.pose(side("R"), (-1.3, 5.0, 0), (-32, 0, -20))
shapes.pose(side("L"), (1.3, 5.0, 0), (6, 0, 9))
for sx, s_ in ((1, "L"), (-1, "R")):
    leg = [n for n in names if n.endswith("_" + s_) and n.split("_")[0].rstrip("012") in
           ("Thigh", "ThighFur", "Shin", "Calf", "Hock", "Paw", "Toe")]
    shapes.pose(leg, (sx * .4, 3.0, -.1), (0, 0, sx * 11), (0, -.17, 0))
glow = [n for n in names if n.startswith("Claw") or n.startswith("Eye")]
inked = [n for n in names if n not in glow]
fur_parts = [n for n in inked if n.split("_")[0] in ("Strap", "Mane", "Tail", "Ruff", "Crest", "ThighFur", "Elbow", "Calf", "Cheek")]
shapes.outline("Outline", [n for n in inked if n not in fur_parts], .03, INK)
shapes.outline("OutlineFur", fur_parts, .03, INK)
result = shapes.save([*names, "Outline", "OutlineFur"], FOLDER + "/wolf.obj")
print(result)

