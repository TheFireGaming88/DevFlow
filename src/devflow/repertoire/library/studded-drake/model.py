"""A dragon in the modern studs style: 8 studs long, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
Four legs, a neck and a tail in one skin that is parted at the joints, wings from wing_mesh,
belly scales as bands, crystals as the one glow. Torso holds all others.
"""
# fmt: off
OUT = FOLDER + "/models/studded-drake"  # where the OBJ and its pictures go; FOLDER is the project
shapes.begin("Drake")  # takes away what the last run of this script left
SIZE = 1024
# --- trunk, neck and tail in one skin ---
trunk = [
    {"path": [(0, 2.16, -1.5), (0, 2.14, -.8), (0, 2.18, 0), (0, 2.4, .7), (0, 2.66, 1.15)], "radii": [(.4, .46), (.38, .46), (.46, .62), (.6, .92), (.48, .68)], "planes": .8},
    {"at": (.16, 2.68, -.4), "radius": (.2, .18, 1.2), "planes": .9, "blend": .05, "mirror": True},
    {"at": (.5, 2.62, .62), "radius": (.28, .6, .46), "turn": (-20, 0, 10), "planes": .9, "blend": .05, "mirror": True},
    {"at": (.3, 1.98, 1.08), "radius": (.3, .48, .38), "turn": (24, 0, 0), "planes": .9, "blend": .05, "mirror": True},
    *({"path": [(.44, 2.5, .3 - i * .28), (.56, 2.15, .24 - i * .28), (.4, 1.74, .4 - i * .28)], "radii": [.05, .08, .05], "blend": .05, "mirror": True} for i in range(4)),
    {"path": [(0, 2.6, .9), (0, 3.15, 1.4), (0, 3.75, 1.42), (0, 4.28, 1.3)], "radii": [(.5, .6), (.4, .46), (.34, .4), (.34, .36)], "planes": .8},
    {"path": [(.24, 2.8, .5), (.24, 3.3, 1.12), (.2, 3.9, 1.14), (.2, 4.4, 1.15)], "radii": [.16, .2, .18, .16], "planes": .9, "blend": .04, "mirror": True},
    {"path": [(.32, 2.5, 1.2), (.28, 3.2, 1.56), (.26, 4.0, 1.5)], "radii": [.17, .16, .15], "planes": .9, "blend": .04, "mirror": True},
    {"path": [(0, 2.12, -1.3), (.12, 1.8, -2.4), (.5, 1.36, -3.2), (1.15, 1.2, -3.85), (1.9, 1.45, -4.15)], "radii": [(.4, .44), (.3, .32), (.21, .23), (.13, .14), (.05, .05)], "planes": .9},
]
shapes.skin("Torso", trunk, blend=.12, detail=140)
fore = [
    {"at": (.62, 2.5, .72), "radius": (.28, .62, .42), "turn": (14, 0, 12), "planes": .9},
    {"path": [(.62, 2.5, .72), (.84, 1.72, .42), (.86, .8, .74), (.86, .36, .82)], "radii": [.3, .24, .16, .2], "planes": .9, "smooth": 1},
    {"at": (.86, 1.5, .6), "radius": (.2, .46, .2), "turn": (-16, 0, 0), "planes": 1, "blend": .03},
    {"at": (.86, 1.76, .22), "radius": (.13, .2, .15), "planes": 1, "blend": .03},
]
hind = [
    {"at": (.54, 2.05, -1.0), "radius": (.34, .78, .6), "turn": (-24, 0, 8), "planes": .9},
    {"at": (.7, 1.8, -.62), "radius": (.24, .66, .3), "turn": (-30, 0, 5), "planes": .9, "blend": .03},
    {"path": [(.6, 2.0, -.95), (.78, 1.4, -.5), (.8, .78, -1.22), (.8, .34, -1.02)], "radii": [.36, .27, .16, .19], "planes": .9, "smooth": 1, "blend": .05},
    {"at": (.8, 1.18, -.82), "radius": (.2, .46, .24), "turn": (42, 0, 0), "planes": .9, "blend": .03},
]
def paw(parts, x, z):
    for way in (-.26, 0, .26):
        parts += [{"path": [(x + way * .5, .36, z), (x + way, .3, z + .3), (x + way * 1.4, .13, z + .56)], "radii": [(.14, .17), (.13, .15), (.09, .1)], "planes": 1, "blend": .03},
                  {"at": (x + way, .4, z + .28), "radius": (.09, .07, .12), "planes": 1, "blend": .02}]
paw(fore, .87, .82)
paw(hind, .81, -1.04)
shapes.skin("Foreleg_L", fore, blend=.07, detail=66)
shapes.skin("Hindleg_L", hind, blend=.07, detail=70)
for end, x, z in (("F", .87, .82), ("H", .81, -1.04)):
    for i, way in enumerate((-.26, 0, .26)):
        shapes.fang("Claw%s%d_L" % (end, i), (x + way * 1.4, .19, z + .56), (x + way * 1.75, 0, z + .92), (.09, .1), bend=(0, .24, 0))
# --- head: a wedge, a crown of thorns, a mouth that opens ---
head = [
    {"at": (0, 4.42, 1.42), "radius": (.4, .36, .5), "planes": 1},
    {"path": [(0, 4.42, 1.6), (0, 4.34, 2.15), (0, 4.26, 2.7), (0, 4.24, 2.96)], "radii": [(.39, .32), (.27, .25), (.2, .18), (.16, .13)], "planes": 1, "smooth": 0, "blend": .02},
    {"at": (.4, 4.5, 1.93), "radius": (.14, .09, .24), "turn": (14, 0, 0), "cut": True, "blend": .015, "mirror": True},
    {"path": [(0, 3.98, 1.6), (0, 4.0, 2.3), (0, 4.02, 3.0)], "radii": [(.3, .16), (.22, .14), (.13, .1)], "cut": True, "blend": .015},
]
shapes.skin("Head", head, blend=.05, detail=84)
jaw = [
    {"path": [(0, 4.1, 1.45), (0, 3.86, 1.95), (0, 3.66, 2.45), (0, 3.6, 2.76)], "radii": [(.36, .24), (.29, .17), (.21, .13), (.15, .1)], "planes": 1, "smooth": 1},
    {"path": [(0, 4.2, 1.6), (0, 4.0, 2.1), (0, 3.84, 2.7)], "radii": [(.24, .15), (.19, .13), (.1, .1)], "cut": True, "blend": .03},
]
shapes.skin("Jaw", jaw, blend=.05, detail=50)
shapes.form("Eye_L", [(0, 1), (1, .2), (.3, -1), (0, -1)], [((.31, 4.44, 2.18), 0), ((.4, 4.49, 1.97), .05, .05), ((.44, 4.56, 1.74), 0)], sharp="all", smooth=1, up=(-.2, 1, .2))
# hard plates over the skull: brow, cheek, lips, nose, jaw, chin
def both(points):
    return [*points, *((-x, y, z) for x, y, z in points)]


shapes.slab("Brow_L", [(.08, 4.5, 2.62), (.24, 4.46, 2.44), (.16, 4.66, 2.3), (.5, 4.6, 1.86), (.36, 4.86, 1.72), (.6, 4.8, 1.2), (.38, 4.94, 1.1), (.2, 4.76, 1.3), (.3, 4.54, 1.9)], bevel=.022)
shapes.slab("Cheek_L", [(.2, 4.24, 2.58), (.3, 4.36, 2.24), (.48, 4.42, 1.78), (.58, 4.38, 1.26), (.54, 4.1, 1.2), (.44, 4.08, 1.7), (.3, 4.18, 2.1), (.26, 4.3, 1.6)], bevel=.02)
shapes.slab("Lip", both([(.06, 4.0, 3.18), (.07, 4.18, 3.18), (.2, 4.02, 2.92), (.2, 4.18, 2.9), (.29, 4.04, 2.3), (.29, 4.18, 2.3), (.42, 4.0, 1.62), (.4, 4.16, 1.62)]), bevel=.02)
shapes.slab("Muzzle", both([(.07, 4.14, 3.22), (.22, 4.14, 2.92), (.3, 4.14, 2.3), (.08, 4.36, 3.14), (.16, 4.4, 2.94), (.22, 4.42, 2.5), (.06, 4.52, 2.86), (.13, 4.56, 2.3)]), bevel=.024)
shapes.slab("Bridge", both([(.05, 4.5, 2.9), (.1, 4.5, 2.6), (.05, 4.64, 2.5), (.1, 4.74, 1.9), (.07, 4.84, 1.5), (.12, 4.6, 1.4)]), bevel=.018)
shapes.form("Nostril_L", [(0, 1), (1, 0), (0, -1)], [((.11, 4.3, 3.16), 0), ((.18, 4.33, 3.02), .03, .028), ((.2, 4.38, 2.86), 0)], sharp="all", smooth=1, up=(1, .4, 0))
shapes.slab("Jawplate_L", [(.12, 3.6, 2.82), (.15, 3.74, 2.76), (.26, 3.92, 2.2), (.4, 4.08, 1.66), (.5, 4.04, 1.3), (.44, 3.76, 1.5), (.28, 3.62, 2.1), (.2, 3.8, 2.0)], bevel=.02)
shapes.slab("Chin", both([(.05, 3.64, 2.92), (.15, 3.7, 2.74), (.07, 3.46, 2.86), (.16, 3.46, 2.64), (.08, 3.36, 2.44), (.06, 3.6, 2.4)]), bevel=.02)
shapes.teeth("TeethU_L", [(.03, 4.05, 3.1), (.14, 4.05, 2.88), (.22, 4.07, 2.3), (.3, 4.06, 1.8)], [.12, .2, .36, .15, .22, .13, .26, .14, .1], way=(0, -1, -.22), width=.2)
shapes.teeth("TeethD_L", [(.03, 3.68, 2.88), (.12, 3.7, 2.7), (.18, 3.84, 2.2), (.26, 4.0, 1.75)], [.12, .28, .12, .18, .1, .16, .1], way=(0, 1, -.2), width=.2)
horn = {"thick": .8, "smooth": 1, "crisp": 1}
shapes.blade("Horn_L", [(.3, 4.68, 1.3), (.5, 4.98, .9), (.62, 5.14, .36), (.6, 5.5, -.1), (.48, 5.86, -.22)], [.17, .16, .12, .08, 0], up=(-.3, 1, .4), **horn)
for i, (root, tip, wide) in enumerate((((.44, 4.66, 1.2), (.86, 4.9, .5), .11), ((.5, 4.4, 1.16), (.92, 4.46, .5), .1), ((.46, 4.16, 1.16), (.8, 4.06, .6), .09), ((.38, 3.94, 1.3), (.62, 3.72, .84), .08))):
    shapes.fang("Hornb%d_L" % i, root, tip, (wide, wide * .7), bend=(.14, -.05, 0))
shapes.fang("Hornn", (0, 4.5, 2.9), (0, 4.82, 2.66), (.07, .11), bend=(0, .05, .14))
shapes.fang("Hornc_L", (.12, 3.42, 2.6), (.17, 3.12, 2.38), .06, bend=(0, -.05, .14))
shapes.fang("Elbow_L", (.86, 1.8, .16), (.92, 1.98, -.28), .09, bend=(0, -.14, 0))
shapes.fang("Hock_L", (.8, .86, -1.36), (.81, 1.08, -1.74), .08, bend=(0, -.14, 0))
# --- wings: an arm of three bones, a taut skin, claws ---
limb = [(0, 1), (.72, .68), (1, -.1), (.62, -.82), (0, -1)]
wrist = (2.3, 4.5, -.3)
bone = {"sharp": "all", "smooth": 1, "crisp": 1}
shapes.form("Arm_L", limb, [((.42, 2.9, .4), .26, .3), ((.95, 3.15, -.15), .2, .24), ((1.5, 3.4, -.62), .13, .15)], **bone)
shapes.form("Forearm_L", limb, [((1.42, 3.34, -.62), .15, .16), ((1.8, 3.86, -.5), .17, .19), (wrist, .11, .12)], **bone)
fingers = [[wrist, (3.4, 5.5, -.75), (4.35, 5.3, -1.5), (4.8, 4.2, -2.1)], [wrist, (3.2, 4.5, -1.2), (3.85, 3.8, -2.05), (3.95, 2.8, -2.6)],
           [wrist, (2.6, 3.75, -1.4), (2.75, 3.0, -2.2), (2.6, 2.05, -2.6)], [(1.5, 3.4, -.62), (1.35, 3.0, -1.2), (1.2, 2.6, -1.7), (.95, 2.2, -1.9)]]
for i, line in enumerate(fingers[:3]):
    shapes.form("Finger%d_L" % i, [(0, 1), (1, 0), (0, -1)], [(p, r) for p, r in zip(line, (.11, .1, .07, 0))], sharp="all", smooth=2, crisp=1)
shapes.make("Skin_L", shapes.wing_mesh(fingers, .34, .16, .05, across=8, along=12), soft=60)
shapes.blade("Thumb_L", [(2.26, 4.56, -.26), (2.4, 4.9, -.06), (2.32, 5.22, .18)], [.11, .1, 0], .9, smooth=1)
shapes.blade("Thumbb_L", [(2.3, 4.52, -.3), (2.6, 4.78, -.1), (2.86, 4.84, .1)], [.09, .08, 0], .9, smooth=1)
# --- scales from throat to belly, blades and crystals down the back ---
shapes.bands("Belly", "Torso", [(0, 4.1, 1.38), (0, 3.6, 1.42), (0, 3.0, 1.42), (0, 2.6, 1.05), (0, 2.44, .5), (0, 2.26, -.1), (0, 2.2, -1.1)], count=14, lap=1.55, part=(106, 254), taper=1, sides=13, point=.55)
fin = shapes.form_mesh([(0, 1), (.75, .4), (1, -.35), (.5, -1), (0, -1)], [((0, -.3, .05), .5, .52), ((0, .22, .1), .46, .5), ((0, .6, .3), .26, .3), ((0, 1, .7), 0, 0)], "all", 1, 1)
spine = [(0, 4.5, 1.0), (0, 3.9, 1.0), (0, 3.4, .9), (0, 3.08, .4), (0, 2.76, -.4), (0, 2.6, -1.2), (.06, 2.2, -2.0), (.36, 1.7, -2.9), (.9, 1.36, -3.6)]
shapes.row("Plate", "Torso", spine, piece=fin, count=17, size=(.24, .5, .4), swell=(.8, 1, 1.1, .9, 1, .9, .7, .4), lean=16, vary=.25, seed=4)
shapes.row("Sideplate_L", "Torso", [(.4, 3.0, .6), (.4, 2.75, 0), (.34, 2.6, -.8), (.26, 2.2, -1.9)], piece=fin, count=8, size=(.22, .3, .38), swell=(1.1, 1, .8, .6), lean=30, vary=.35, seed=9)
shapes.row("Crystal_L", "Torso", [(.46, 3.16, .84), (.56, 3.0, .4), (.46, 2.84, -.1)], piece="shard", count=4, size=(.26, .85, .28), swell=(.8, 1.3, .7), lean=30, vary=.35, seed=3)
tip = (1.86, 1.44, -4.13)
for i, (dx, dy, dz, s) in enumerate(((1, .5, -.15, 1.1), (.5, .95, .1, .8), (.75, -.3, -.5, .8))):
    d = (dx * s, dy * s, dz * s)
    shapes.blade("Tail_crystal%d" % i, [tip, tuple(p + q * .45 for p, q in zip(tip, d)), tuple(p + q for p, q in zip(tip, d))], [.08, .17 * s, 0], .8, facets=True)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")


def edge(colour, amount=.8):
    return {"edge": 1, "colour": colour, "amount": amount}


# --- paint: night violet with the light painted in, one magenta: wings, crystals, eyes ---
GLOW = "#ff3da0"
STUDS = {"relief": "studs", "size": .17}
LIGHT = [{"facing": (.35, 1, .45), "colour": "#4c4a6e", "amount": .36, "soft": .7}, {"facing": (0, -1, -.2), "colour": "#07060c", "amount": .6, "soft": .6},
         {"hollow": 1.2, "colour": "#040308", "amount": .85}]
hide = [{"colours": ["#0d0c15", "#1a1828", "#28243e", "#12101c"], "along": (0, 1, .1), "from": .1, "to": 4.2},
        {"stripes": .7, "along": (0, .3, 1), "wave": .7, "cover": .32, "soft": .4, "colour": "#3a1038", "amount": .5, "seed": 5}, *LIGHT, edge("#8a84b4", .42), STUDS]
skull = [{"colours": ["#0d0c15", "#201d32", "#12101c"], "along": (0, 1, 0), "from": 4.0, "to": 4.9}, *LIGHT, edge("#8a84b4", .5),
         {"at": (.4, 4.48, 1.94), "radius": (.26, .13, .3), "mirror": True, "colour": "#030206", "amount": 1, "soft": .4},
         {"facing": (0, -1, 0), "at": (0, 4.05, 2.3), "radius": (.4, .2, 1), "colour": "#4a0c2a", "amount": .95, "soft": .3}, STUDS]
bones = [{"colours": ["#0f0e18", "#211e34", "#3c3858"], "along": (.2, 1, .3), "each": True}, *LIGHT, edge("#b8b2dc", .85), STUDS]
belly = [{"colours": ["#08070d", "#1d1a2c", "#38345a", "#4c4778"], "along": (0, -1, -.4), "each": True}, {"hollow": 1.2, "colour": "#040308", "amount": .8}, edge("#b8b2dc", .8), STUDS]
plate = [{"colours": ["#08070d", "#14121e", "#28243e", "#4a4570"], "along": (0, 1, -.3), "each": True}, edge("#b8b2dc", .8), STUDS]
thorn = [{"colours": ["#0f0e18", "#24212f", "#57505f", "#d8cfc8"], "along": (.3, .3, -1), "each": True}, {"hollow": 1.2, "colour": "#040308", "amount": .8}, edge("#e2dccf", .4), STUDS]
bone = [{"colours": ["#54402e", "#c9b890", "#efe6cf"], "along": (0, -1, 0), "each": True}]
bone_low = [{"colours": ["#54402e", "#c9b890", "#efe6cf"], "along": (0, 1, 0), "each": True}]
nail = [{"colours": ["#efe6cf", "#8f7f76", "#221f2a"], "along": (0, .6, -1), "each": True}]
gem = [{"colours": ["#3a0632", "#a01464", "#f0288c", "#ff62b0"], "along": (0, 1, -.2), "each": True, "glow": .3}, edge("#ffd0e8", .7)]
stone = {"shade": .7, "shadow": (.09, .08, .16), "roughness": .86}
# Two pictures: the head, where people look, has one of its own.
shapes.paint({
    "Head": skull, "Brow_?": bones, "Cheek_?": bones, "Lip": bones, "Bridge": bones, "Muzzle": bones, "Jawplate_?": bones, "Chin": bones, "Nostril_?": {"colour": "#030206"},
    "Jaw": [{"colours": ["#0f0e18", "#211e34"], "along": (0, 1, 0)}, {"facing": (0, 1, 0), "colour": "#4a0c2a", "amount": .95, "soft": .3}, *LIGHT[2:], edge("#8a84b4", .5), STUDS],
    "TeethU_?": bone, "TeethD_?": bone_low, "Horn*": thorn, "Eye_?": {"colours": ["#ff1c86", "#ffd0e8", "#ff1c86"], "along": "z", "each": True, "glow": 1},
}, OUT + "/drake_head.png", "Drake_head", SIZE, triangles=2500, fine={"Head": .8, "Jaw": .8, "Horn*": .8}, **stone)
shapes.paint({
    "Torso": hide, "Foreleg_?": hide, "Hindleg_?": hide, "Arm_?": hide, "Forearm_?": hide, "Finger*": bones,
    "Skin_?": [{"colours": ["#e04a90", "#9a1c60", "#48104a", "#160a1e"], "along": (.5, -.3, -.75)}, {"spots": .5, "cover": .3, "soft": .8, "colour": "#2a0c30", "amount": .4}, edge("#ff9ac4", .5), STUDS],
    "Elbow_?": thorn, "Hock_?": thorn, "Thumb*": thorn, "Claw*": nail, "Belly": belly, "Plate": plate, "Sideplate_?": plate, "Crystal_?": gem, "Tail_crystal*": gem,
}, OUT + "/drake_body.png", "Drake_body", SIZE, triangles=5700, **stone,
    split={"Torso": {"Neck": ((0, 2.95, 1.2), (0, .9, .35)), "Tail1": ((0, 2.1, -1.45), (.05, -.2, -1)), "Tail2": ((.22, 1.68, -2.65), (.4, -.4, -.8)), "Tail3": ((.8, 1.27, -3.55), (.7, 0, -.6))},
           "Foreleg_L": {"PawF_L": ((.86, .78, .74), (0, -1, .15))}, "Hindleg_L": {"PawH_L": ((.8, .76, -1.21), (0, -1, .3))},
           "Plate": "Torso", "Belly": "Torso", "Sideplate_L": "Torso"},
    fine={"Skin_?": .7, "Claw*": 1.4})
# --- the parts that move, each with its joint ---
shapes.join("Torso", ["Torso", "Plate", "Belly", "Sideplate_*", "Crystal_*"], pivot=(0, 2.3, 0))
for part in ("Neck", "Tail1", "Tail2", "Tail3"):
    shapes.join(part, [part, part + "_*"] + ["Tail_crystal*"] * (part == "Tail3"))
shapes.join("Head", ["Head", "TeethU_*", "Eye_*", "Hornb*", "Horn_*", "Hornn", "Brow_*", "Cheek_*", "Lip", "Bridge", "Muzzle", "Nostril_*"], pivot=(0, 4.3, 1.3), parent="Neck")
shapes.join("Jaw", ["Jaw", "TeethD_*", "Jawplate_*", "Chin", "Hornc_*"], pivot=(0, 4.12, 1.5), parent="Head")
for side, x in (("L", 1), ("R", -1)):
    shapes.join("Arm_" + side, ["Arm_" + side], pivot=(.45 * x, 2.9, .4), parent="Torso")
    shapes.join("Forearm_" + side, ["Forearm_" + side, "Finger*_" + side, "Skin_" + side, "Thumb*_" + side], pivot=(1.46 * x, 3.37, -.62), parent="Arm_" + side)
    shapes.join("Foreleg_" + side, ["Foreleg_" + side, "Elbow_" + side], pivot=(.6 * x, 2.6, .72), parent="Torso")
    shapes.join("PawF_" + side, ["PawF_" + side, "ClawF*_" + side])
    shapes.join("Hindleg_" + side, ["Hindleg_" + side, "Hock_" + side], pivot=(.55 * x, 2.2, -1.0), parent="Torso")
    shapes.join("PawH_" + side, ["PawH_" + side, "ClawH*_" + side])
result = shapes.save(shapes.mine(), OUT + "/drake.obj")
