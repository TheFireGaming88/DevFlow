"""A horned temple guard in bronze: modern studs style, 7 studs tall, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
Shows a figure on two legs: muscle under armour, lames that follow chest, arm and thigh, a mane of
locks, torn cloth, a weapon in the fist. Guardian_Hips holds all others; to put it on an R15 rig
keep the names of the parts and move them by their joints.
"""
# fmt: off
OUT = FOLDER + "/models/studded-guardian"  # where the OBJ and its pictures go; FOLDER is the project
shapes.begin("Guardian")  # takes away what the last run of this script left
SIZE = 1024
# --- torso: a wedge of muscle, bull's neck pushed forward ---
torso = [
    {"path": [(0, 3.0, 0), (0, 3.6, .04), (0, 4.4, .06), (0, 5.05, 0)], "radii": [(.62, .44), (.58, .42), (.92, .6), (.84, .52)], "planes": .8},
    {"at": (.42, 4.72, .46), "radius": (.46, .38, .24), "turn": (-8, 16, 0), "planes": .9, "blend": .04, "mirror": True},
    {"at": (.78, 4.3, -.12), "radius": (.28, .8, .4), "turn": (0, 0, -12), "planes": .9, "blend": .05, "mirror": True},
    *({"at": (.17, y, .43), "radius": (.17, .15, .11), "planes": 1, "blend": .03, "mirror": True} for y in (3.45, 3.76, 4.07)),
    {"path": [(.2, 5.6, .0), (.62, 5.32, -.08), (1.0, 5.1, -.04)], "radii": [.34, .34, .26], "planes": .9, "blend": .06, "mirror": True},
    {"path": [(0, 4.95, -.05), (0, 5.4, .16), (0, 5.8, .46)], "radii": [(.52, .52), (.46, .5), (.4, .44)], "planes": .8},
    {"path": [(.24, 5.0, .4), (.24, 5.5, .62)], "radii": [.2, .18], "planes": .9, "blend": .05, "mirror": True},
]
shapes.skin("Torso", torso, blend=.12, detail=84)
arm = [
    {"at": (1.2, 4.98, -.02), "radius": (.42, .5, .44), "turn": (0, 0, 14), "planes": .9},
    {"path": [(1.16, 5.0, -.02), (1.44, 4.02, -.08)], "radii": [.32, .28], "planes": .8},
    {"at": (1.38, 4.45, .16), "radius": (.25, .46, .22), "turn": (0, 0, 14), "planes": .9, "blend": .04},
    {"at": (1.4, 4.42, -.26), "radius": (.25, .5, .2), "turn": (0, 0, 14), "planes": .9, "blend": .04},
    {"path": [(1.44, 4.05, -.08), (1.56, 3.55, .06), (1.62, 2.95, .3)], "radii": [(.26, .27), (.33, .33), (.2, .22)], "planes": .9, "blend": .05},
    {"at": (1.64, 2.66, .38), "radius": (.27, .28, .25), "turn": (-12, 0, 0), "planes": 1, "blend": .04},
    *({"path": [(1.8, 2.78 - .13 * i, .46), (1.8, 2.76 - .13 * i, .68), (1.6, 2.75 - .13 * i, .74), (1.5, 2.77 - .13 * i, .62)], "radii": [.085, .09, .085, .07], "planes": 1, "blend": .015} for i in range(4)),
    {"path": [(1.5, 2.86, .4), (1.42, 2.84, .62), (1.54, 2.86, .78)], "radii": [.1, .1, .08], "planes": 1, "blend": .02},
]
shapes.skin("Arm_L", arm, blend=.08, detail=84)
leg = [
    {"at": (.44, 2.72, .04), "radius": (.42, .84, .5), "turn": (-14, 0, 8), "planes": .9},
    {"at": (.62, 2.45, .28), "radius": (.28, .76, .32), "turn": (-20, 0, 6), "planes": .9, "blend": .04},
    {"path": [(.46, 2.9, 0), (.62, 1.9, .34), (.66, 1.0, -.26), (.7, .3, .02)], "radii": [(.4, .42), (.28, .3), (.17, .2), (.21, .22)], "planes": .9, "smooth": 1, "blend": .05},
    {"at": (.62, 1.92, .5), "radius": (.2, .28, .18), "planes": 1, "blend": .04},
    {"at": (.66, 1.52, -.02), "radius": (.25, .52, .28), "turn": (32, 0, 0), "planes": .9, "blend": .04},
    {"path": [(.66, 1.06, -.42), (.68, .6, -.22)], "radii": [.1, .1], "planes": .9, "blend": .04},
]
shapes.skin("Leg_L", leg, blend=.1, detail=76)
head = [
    {"at": (0, 6.02, .52), "radius": (.44, .4, .46), "planes": .95},
    {"path": [(0, 6.04, .7), (0, 5.84, 1.16), (0, 5.66, 1.52)], "radii": [(.36, .36), (.26, .29), (.27, .23)], "planes": 1, "smooth": 0, "blend": .06},
    {"at": (.3, 5.72, .6), "radius": (.16, .3, .3), "turn": (28, 0, 0), "planes": 1, "blend": .05, "mirror": True},
    {"at": (.14, 5.7, 1.62), "radius": (.13, .13, .13), "planes": 1, "blend": .04, "mirror": True},
    {"at": (.36, 5.99, .88), "radius": (.13, .08, .2), "turn": (18, 0, 0), "cut": True, "blend": .03, "mirror": True},
    {"at": (.17, 5.7, 1.73), "radius": (.055, .036, .09), "turn": (0, 30, 24), "cut": True, "blend": .02, "mirror": True},
    {"path": [(0, 5.5, 1.78), (.2, 5.48, 1.5), (.27, 5.52, 1.1)], "radii": [.03, .035, .03], "cut": True, "blend": .02, "mirror": True},
    {"path": [(0, 5.5, .7), (0, 5.38, 1.2), (0, 5.42, 1.5)], "radii": [(.24, .16), (.18, .13), (.13, .1)], "planes": 1, "blend": .05},
]
shapes.skin("Head", head, blend=.04, detail=80)
shapes.form("Eye_L", [(0, 1), (1, .2), (.3, -1), (0, -1)], [((.27, 5.915, 1.08), 0), ((.37, 5.955, .93), .045, .04), ((.43, 6.03, .75), 0)], sharp="all", smooth=1, up=(-.2, 1, .2))
# hard plates over the skull: brow, cheek, bridge of the nose, muzzle
def both(points):
    return [*points, *((-x, y, z) for x, y, z in points)]


shapes.slab("Brow_L", [(.03, 5.94, 1.34), (.17, 5.92, 1.26), (.07, 6.1, 1.14), (.45, 6.06, .94), (.54, 6.14, .66), (.34, 6.3, .74), (.52, 6.3, .44), (.26, 6.36, .46), (.24, 5.98, .9)], bevel=.022)
shapes.slab("Cheek_L", [(.19, 5.68, 1.42), (.24, 5.8, 1.32), (.43, 5.91, .84), (.52, 5.94, .5), (.5, 5.66, .42), (.43, 5.54, .62), (.3, 5.6, 1.06), (.24, 5.74, .7)], bevel=.02)
shapes.slab("Bridge", both([(.09, 5.8, 1.72), (.14, 5.84, 1.5), (.07, 5.98, 1.42), (.1, 6.16, 1.08), (.06, 6.38, .72), (.14, 6.2, .6), (.1, 5.7, 1.4)]), bevel=.02)
horn = {"thick": .85, "smooth": 1, "crisp": 1}
shapes.blade("Horn_L", [(.3, 6.26, .5), (.74, 6.44, .42), (1.18, 6.5, .52), (1.42, 6.82, .78), (1.36, 7.22, .98)], [.22, .23, .18, .11, 0], up=(0, .8, .6), **horn)
shapes.blade("Ear_L", [(.4, 6.08, .36), (.72, 6.08, .3), (1.0, 5.94, .32)], [.12, .15, 0], .3, bow=.3, smooth=1, up=(0, .6, 1))
for i, x in enumerate((-.17, .17)):  # a split hoof on each side
    shapes.form("Hoof%d_L" % i, [(0, 1), (.8, .7), (1, -.6), (.5, -1), (0, -1)], [((.7 + x * .8, .46, -.02), .17, .24), ((.7 + x, .2, .08), .19, .34), ((.7 + x * 1.05, 0, .13), .2, .42)], "all", 1, 1)
# --- a mane like a mantle, a beard, tufts over the hoofs ---
shapes.make("Mane", shapes.fur_mesh([((0, 6.26, .24), .2, .16), ((0, 6.05, .06), .42, .38), ((0, 5.65, -.12), .72, .62), ((0, 5.2, -.22), 1.02, .66), ((0, 4.8, -.3), 1.12, .62)], lock=(.4, .16, .4), lap=1.9, tilt=20, vary=.5, seed=5, part=(-1, 359)), soft=30)
for i, (x, y, z, long) in enumerate(((0, 5.4, 1.28, .62), (.15, 5.42, 1.1, .54), (.24, 5.46, .86, .5))):
    shapes.blade("Beard%d_L" % i, [(x, y + .1, z - .04), (x * 1.1, y - long * .45, z + .08), (x * 1.0, y - long, z - .08)], [.12, .14, 0], .5, smooth=1, up=(0, 0, 1))
shapes.make("Tuft_L", shapes.fur_mesh([((.66, 1.0, -.26), .22, .25), ((.7, .34, .0), .3, .34)], lock=(.24, .1, .26), lap=1.8, tilt=16, vary=.4, seed=3), soft=30)
# --- bronze that has seen war ---
shapes.bands("Breast", "Torso", [(0, 5.16, .02), (0, 4.4, .05), (0, 3.46, .0)], count=5, lap=1.35, part=(-116, 116), taper=.25, rim=.4, thick=.055, flare=.05, sides=17, point=.5)
shapes.bands("Pauldron_L", "Arm_L", [(1.08, 5.36, -.02), (1.2, 4.95, -.02), (1.36, 4.4, -.02)], count=3, lap=1.5, part=(-40, 220), taper=.25, rim=.4, thick=.08, flare=.16, sides=13)
shapes.bands("Bracer_L", "Arm_L", [(1.49, 3.86, -.03), (1.56, 3.5, .08), (1.62, 3.04, .27)], count=2, lap=1.25, rim=.5, thick=.06, flare=.05, sides=14)
shapes.bands("Tasset_L", "Leg_L", [(.45, 3.05, .02), (.56, 2.3, .16)], count=3, lap=1.4, part=(-30, 170), taper=.3, rim=.4, thick=.06, flare=.09, sides=11)
shapes.bands("Greave_L", "Leg_L", [(.63, 1.82, .26), (.66, 1.12, -.18)], count=2, lap=1.3, part=(-95, 95), taper=.4, rim=.4, thick=.06, flare=.05, sides=11)
shapes.band("Belt", "Torso", (0, 3.18, 0), (0, 1, 0), broad=.28, thick=.1, rim=.3, sides=22)
shapes.slab("Buckle", both([(0, 3.44, .46), (.2, 3.32, .46), (.24, 3.1, .46), (0, 2.86, .48), (0, 3.36, .62), (.13, 3.24, .6), (.14, 3.12, .6), (0, 2.96, .62)]), bevel=.02)
for i, (a, b, bend) in enumerate((((1.12, 5.42, 0), (1.3, 6.08, -.1), (.12, 0, 0)), ((1.42, 5.26, -.02), (1.98, 5.62, -.1), (.05, -.1, 0)))):
    shapes.fang("Spike%d_L" % i, a, b, .12, bend=bend)
# --- torn cloth, front and back ---
def cloth(name, z, way, long):
    rows, ends = [], (0, -.22, -.05, -.34, -.08, -.26, .02)
    for t in (0, .33, .66, 1):
        rows.append([((k - 3) * (.15 + .02 * t), 3.12 - long * t + (ends[k] if t == 1 else 0), z + way * (.14 + .2 * min(1, t * 2) + .05 * math.sin(k * 1.9 + t * 2))) for k in range(7)])
    shapes.make(name, shapes.sheet_mesh(rows, .05), soft=30)
cloth("Cloth", .42, 1, 1.5)
cloth("Cloth_back", -.42, -1, 1.7)
# --- the great axe ---
foot, top = (-1.36, 0, .66), (-2.06, 6.2, .1)
def on(t, x=0, z=0):
    return tuple(a + (b - a) * t + c for a, b, c in zip(foot, top, (x, 0, z)))
shapes.make("Shaft", shapes.tube_mesh([on(0), on(.5), on(1)], [.075, .08, .075], 6))
for i, s in enumerate((-1, 1)):
    shapes.form("Axe%d" % i, [(0, 1), (.55, .0), (0, -1)], [
        {"at": on(.82, s * .1, s * .07), "size": (.11, .26)}, {"at": on(.825, s * .42, s * .3), "size": (.075, .36)},
        {"at": on(.825, s * .7, s * .5), "size": (.05, .8)}, {"at": on(.825, s * .84, s * .6), "size": (.004, .92)}], "all", 1, 1, up=(-.1, 1, 0))
shapes.form("Axe_hub", [(0, 1), (.7, .7), (1, 0), (.7, -.7), (0, -1)], [(on(.72), .1), (on(.75), .16), (on(.9), .16), (on(.93), .1), (on(1.03), 0)], "all", 1, 1)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")


def edge(colour, amount=.8):
    return {"edge": 1, "colour": colour, "amount": amount}


# --- paint: night blue hide, one metal, one rune that glows; the light is painted in ---
GLOW = "#27e0ff"
STUDS = {"relief": "studs", "size": .17}
LIGHT = [{"facing": (.35, 1, .45), "colour": "#4a5570", "amount": .36, "soft": .7}, {"facing": (0, -1, -.2), "colour": "#06070c", "amount": .6, "soft": .6},
         {"hollow": 1.2, "colour": "#030408", "amount": .85}]
hide = [{"colours": ["#0d1018", "#1a2031", "#28314a", "#1c2233"], "along": (0, 1, 0)}, *LIGHT, edge("#7f8fb4", .42), STUDS]
face = [{"colours": ["#1a2031", "#121622", "#0b0d15"], "along": (0, 1, -.5), "from": 4.9, "to": 6.1}, *LIGHT, edge("#7f8fb4", .5),
        {"at": (.37, 5.98, .9), "radius": (.24, .13, .26), "mirror": True, "colour": "#020306", "amount": 1, "soft": .4}, STUDS]
bones = [{"colours": ["#0e111b", "#20283c", "#3a4560"], "along": (.2, 1, .3), "each": True}, *LIGHT, edge("#a9b8dc", .85), STUDS]
fur = [{"colours": ["#06070c", "#10141f", "#222b42", "#465376"], "along": (0, -1, 0), "each": True}, {"hollow": 1.2, "colour": "#030408", "amount": .8}, edge("#8fa2cc", .6), STUDS]
bronze = [{"colours": ["#0f0906", "#2a1a12", "#4c3320"], "along": (0, 1, 0), "each": True, "metal": .35, "rough": .55}, {"facing": (.35, 1, .45), "colour": "#7a5a34", "amount": .3, "soft": .7},
          {"hollow": 1.3, "colour": "#080403", "amount": .85}, edge("#c49a60", .6), STUDS]
rune = {"drawn": [{"line": [(0, 5.02), (0, 4.12)], "wide": .05}, {"line": [(-.3, 4.86), (0, 4.62), (.3, 4.86)], "wide": .05}, {"line": [(-.2, 4.3), (0, 4.46), (.2, 4.3)], "wide": .045}], "facing": (0, 0, 1), "colour": GLOW, "glow": 1}
steel = [{"colours": ["#12141b", "#2a2f3a", "#4c5462"], "along": (0, 1, 0), "each": True, "metal": .4, "rough": .5}, {"hollow": 1, "colour": "#07080c", "amount": .6}, edge("#d4deea", .85), STUDS]
bone = [{"colours": ["#0e0c10", "#1e1b1e", "#4a423c", "#cbbfa8"], "along": (.1, 1, .3), "each": True}, {"hollow": 1.2, "colour": "#050406", "amount": .8}, edge("#e2dccf", .5), STUDS]
stone = {"shade": .7, "shadow": (.08, .09, .15), "roughness": .86}
# Two pictures: the head, where people look, has one of its own.
shapes.paint({
    "Head": face, "Brow_?": bones, "Cheek_?": bones, "Bridge": bones, "Horn_?": bone, "Beard*": fur, "Ear_?": [{"colour": "#141926"}, {"facing": (0, 0, 1), "colour": "#2c2a3a", "amount": .7}, edge("#8a9ab8", .5), STUDS],
    "Eye_?": {"colours": ["#12b8ff", "#b8fbff", "#12b8ff"], "along": "z", "each": True, "glow": 1},
}, OUT + "/guardian_head.png", "Guardian_head", SIZE, triangles=2100, **stone)
shapes.paint({
    "Torso": hide, "Arm_?": hide, "Leg_?": hide, "Tuft_?": fur, "Mane": fur, "Hoof*": [{"colours": ["#3a3230", "#17141a"], "along": (0, 1, 0)}, edge("#a8988a", .7), STUDS],
    "Breast": [*bronze, rune], "Pauldron_?": bronze, "Bracer_?": bronze, "Tasset_?": bronze, "Greave_?": bronze, "Buckle": bronze, "Axe_hub": bronze,
    "Belt": [{"colour": "#1c120d"}, edge("#7a5a3a", .7), STUDS], "Spike*": bone, "Axe?": steel,
    "Cloth*": [{"colours": ["#081012", "#0d2a30", "#154850"], "along": (0, 1, 0)}, {"hollow": 1.2, "colour": "#040808", "amount": .7}, edge("#4f9aa0", .6), STUDS],
    "Shaft": [{"colours": ["#0e0a08", "#241a14"], "along": (0, 1, 0)}, edge("#6a5038", .6)],
}, OUT + "/guardian_body.png", "Guardian_body", SIZE, triangles=6100, **stone,
    split={"Arm_L": {"Forearm_L": ((1.45, 4.02, -.08), (.12, -1, .1)), "Hand_L": ((1.62, 2.94, .3), (.1, -1, .3))},
           "Leg_L": {"Shin_L": ((.62, 1.9, .34), (0, -1, -.3)), "Foot_L": ((.66, 1.0, -.26), (0, -1, .2))}, "Torso": {"Chest": ((0, 3.3, .02), (0, 1, 0))}},
    fine={"Torso": .7, "Mane": .8})
shapes.join("Guardian_Hips", ["Torso", "Belt", "Buckle", "Cloth*"], pivot=(0, 3.2, 0))
shapes.join("Guardian_Torso", ["Chest", "Mane", "Breast"], parent="Guardian_Hips")
shapes.join("Guardian_Head", ["Head", "Eye_*", "Horn_*", "Ear_*", "Beard*", "Brow_*", "Cheek_*", "Bridge"], pivot=(0, 5.7, .35), parent="Guardian_Torso")
for side, x in (("L", 1), ("R", -1)):
    shapes.join("Guardian_Arm_" + side, ["Arm_" + side, "Pauldron_" + side, "Spike?_" + side], pivot=(1.14 * x, 5.0, 0), parent="Guardian_Torso")
    shapes.join("Guardian_Forearm_" + side, ["Forearm_" + side, "Bracer_" + side], parent="Guardian_Arm_" + side)
    shapes.join("Guardian_Hand_" + side, ["Hand_" + side], parent="Guardian_Forearm_" + side)
    shapes.join("Guardian_Thigh_" + side, ["Leg_" + side, "Tasset_" + side], pivot=(.44 * x, 3.0, 0), parent="Guardian_Hips")
    shapes.join("Guardian_Shin_" + side, ["Shin_" + side, "Greave_" + side], parent="Guardian_Thigh_" + side)
    shapes.join("Guardian_Foot_" + side, ["Foot_" + side, "Hoof?_" + side, "Tuft_" + side], parent="Guardian_Shin_" + side)
shapes.join("Guardian_Axe", ["Shaft", "Axe0", "Axe1", "Axe_hub"], pivot=(-1.66, 2.68, .42), parent="Guardian_Hand_R")
result = shapes.save(shapes.mine(), OUT + "/guardian.obj")
