"""An armoured tyrannosaur in the modern studs style: 12 studs long, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
The way: masses of muscle that melt into one fine skin, a skull with hard planes, plates and
bands that follow the body, everything painted and baked onto a light mesh, then parted at the
joints. The part Rex_Body holds all others. Change proportions first, colours last.
"""
# fmt: off
OUT = FOLDER + "/models/studded-rex"  # where the OBJ and its pictures go; FOLDER is the project
shapes.begin("Rex")  # takes away what the last run of this script left
SIZE = 1024
# --- trunk, neck and tail: masses of muscle that melt into one skin ---
trunk = [
    {"path": [(0, 3.95, -.9), (0, 3.86, 0), (0, 3.7, 1.04), (0, 3.86, 2.26), (0, 4.35, 3.06)],
     "radii": [(.54, .72), (.5, .7), (.68, 1.0), (.84, 1.26), (.7, .96)], "planes": .8},
    # the long muscles beside the spine, and the hump over the shoulders
    {"at": (.24, 4.74, .1), "radius": (.3, .26, 1.4), "planes": .9, "blend": .07, "mirror": True},
    {"at": (.32, 5, 2.31), "radius": (.4, .34, 1.0), "turn": (-14, 0, 0), "planes": .9, "blend": .07, "mirror": True},
    # shoulder, breast, flank
    {"at": (.7, 4.34, 2.66), "radius": (.34, .8, .56), "turn": (-26, 0, 10), "planes": .9, "blend": .05, "mirror": True},
    {"at": (.46, 3.44, 2.91), "radius": (.44, .64, .56), "turn": (28, 0, 0), "planes": .9, "blend": .05, "mirror": True},
    {"at": (.62, 4.38, 1.4), "radius": (.22, .46, .85), "turn": (12, 0, 14), "planes": .9, "blend": .05, "mirror": True},
    *({"path": [(.6 - .03 * i, 4.3, 1.75 - i * .36), (.74 - .05 * i, 3.75 + .02 * i, 1.62 - i * .34), (.5 - .04 * i, 3.02 + .1 * i, 1.95 - i * .36)], "radii": [.05, .11, .06],
       "blend": .05, "mirror": True} for i in range(4)),
    # neck: an S, two cords behind, throat in front
    {"path": [(0, 4.37, 2.76), (0, 5.08, 3.41), (0, 5.67, 3.86), (0, 5.96, 4.46)],
     "radii": [(.74, .94), (.62, .78), (.56, .64), (.54, .54)], "planes": .8},
    {"path": [(.42, 4.9, 2.46), (.42, 5.59, 3.31), (.37, 6.25, 3.96), (.32, 6.34, 4.46)], "radii": [.24, .35, .33, .24],
     "planes": .9, "blend": .05, "mirror": True},
    {"path": [(.5, 4.1, 3.21), (.52, 4.95, 3.66), (.5, 5.54, 4.26)], "radii": [.3, .28, .25], "planes": .9, "blend": .04, "mirror": True},
    {"path": [(0, 3.6, 3.21), (0, 4.61, 3.82), (0, 5.34, 4.31)], "radii": [(.26, .18), (.24, .18), (.28, .17)], "planes": .8, "blend": .06},
    # tail: deep and narrow, with the great muscle that pulls the thigh
    {"path": [(0, 3.97, -.6), (0, 3.92, -1.7), (.06, 3.92, -2.9), (.28, 4.07, -4.1), (.7, 4.32, -5.2), (1.3, 4.5, -6.1)],
     "radii": [(.58, .76), (.48, .62), (.36, .47), (.25, .32), (.15, .19), (.05, .06)], "planes": .9},
    {"path": [(.46, 3.6, -.2), (.38, 3.58, -1.2), (.28, 3.66, -2.6)], "radii": [(.36, .54), (.28, .4), (.1, .15)],
     "planes": .9, "blend": .05, "mirror": True},
]
shapes.skin("Trunk", trunk, blend=.16, detail=150)
# --- a leg: thigh of three muscles, knee, calf, shin, a foot that grips ---
leg = [
    {"at": (.74, 3.62, .12), "radius": (.54, 1.2, .98), "turn": (-30, 0, 6), "planes": .9},
    {"at": (.98, 3.14, .96), "radius": (.38, 1.05, .52), "turn": (-34, 0, 5), "planes": .9, "blend": .03},
    {"at": (1.02, 2.98, -.06), "radius": (.34, .88, .42), "turn": (-52, 0, 5), "planes": .9, "blend": .04},
    {"at": (1.14, 3.6, .3), "radius": (.2, .85, .38), "turn": (-32, 0, 10), "planes": .9, "blend": .04},
    {"path": [(.96, 3.5, .1), (1.06, 2.55, 1.1), (1.06, 2.3, .84)], "radii": [.44, .37, .32], "planes": .8, "blend": .08},
    {"at": (1.07, 2.5, 1.42), "radius": (.22, .28, .2), "planes": 1, "blend": .04},
    {"path": [(1.06, 2.5, 1.01), (1.06, 1.8, .34), (1.06, 1.12, -.22)], "radii": [(.32, .36), (.25, .32), (.2, .23)], "planes": .9, "blend": .06},
    {"at": (1.1, 2.06, .22), "radius": (.31, .7, .4), "turn": (42, 0, 0), "planes": .9, "blend": .03},
    {"at": (1.06, 2.0, .64), "radius": (.22, .66, .22), "turn": (40, 0, 0), "planes": 1, "blend": .03},
    {"path": [(1.06, 1.2, -.3), (1.06, .74, .0), (1.08, .4, .24)], "radii": [(.24, .26), (.21, .23), (.31, .24)], "planes": .9, "blend": .05},
    {"path": [(1.06, 1.3, -.44), (1.06, .9, -.28), (1.06, .5, .0)], "radii": [.12, .1, .12], "planes": .8, "blend": .04},
]
toes = ((1.08, 0, .96, "b"), (.8, -.28, .78, "a"), (1.36, .28, .82, "c"))
for x, way, long, _ in toes:
    leg += [{"path": [(x * .5 + .54, .42, .2), (x + way * .4, .36, .2 + long * .42), (x + way * .8, .2, .2 + long * .78), (x + way, .16, .2 + long)],
             "radii": [(.17, .22), (.15, .19), (.125, .14), (.11, .115)], "planes": 1, "blend": .04},
            {"at": (x + way * .45, .48, .2 + long * .45), "radius": (.13, .1, .17), "planes": 1, "blend": .02},
            {"at": (x + way * .85, .3, .2 + long * .82), "radius": (.11, .08, .13), "planes": 1, "blend": .02}]
leg += [{"path": [(.88, .62, -.02), (.72, .36, -.32)], "radii": [.13, .1], "planes": .8, "blend": .05}]
shapes.skin("Leg_L", leg, blend=.1, detail=92)
# --- an arm: short, thick, two claws ---
arm = [
    {"at": (.86, 3.72, 2.96), "radius": (.3, .46, .36), "turn": (20, 0, 14), "planes": .9},
    {"path": [(.9, 3.7, 2.96), (1.1, 3.14, 2.78), (1.06, 2.92, 3.22), (1, 2.8, 3.56)], "radii": [.27, .21, .19, .15], "planes": .9, "blend": .05},
    {"at": (1.12, 3.1, 3), "radius": (.19, .2, .32), "turn": (30, 0, 0), "planes": 1, "blend": .03},
    {"path": [(.94, 2.8, 3.54), (.86, 2.7, 3.82)], "radii": [.11, .08], "planes": 1, "blend": .03},
    {"path": [(1.06, 2.8, 3.54), (1.12, 2.7, 3.84)], "radii": [.11, .08], "planes": 1, "blend": .03},
]
shapes.skin("Arm_L", arm, blend=.08, detail=46)

# --- the skull: a box of bone, a wedge of a muzzle, brows that lie over the eyes ---
head = [
    {"at": (0, 6.08, 4.66), "radius": (.62, .46, .6), "planes": 1},
    {"path": [(0, 6.02, 4.86), (0, 5.96, 5.41), (0, 5.92, 6.01), (0, 5.88, 6.38)], "radii": [(.6, .44), (.44, .42), (.37, .36), (.3, .3)], "planes": 1, "smooth": 0, "blend": .03},
    {"at": (.5, 5.76, 4.62), "radius": (.26, .5, .46), "planes": 1, "blend": .03, "mirror": True},
    {"at": (.61, 6.12, 5.16), "radius": (.24, .14, .3), "turn": (16, 0, 0), "cut": True, "blend": .02, "mirror": True},
    {"at": (.5, 5.98, 5.74), "radius": (.14, .12, .24), "turn": (12, 0, 0), "cut": True, "blend": .03, "mirror": True},
    {"at": (.25, 6.03, 6.4), "radius": (.09, .06, .12), "turn": (30, 20, 0), "cut": True, "blend": .015, "mirror": True},
    {"path": [(0, 5.39, 4.56), (0, 5.44, 5.56), (0, 5.46, 6.46)], "radii": [(.43, .22), (.34, .24), (.19, .16)], "cut": True, "blend": .02},
]
shapes.skin("Head", head, blend=.04, detail=104)
jaw = [
    {"path": [(0, 5.42, 4.48), (0, 5.16, 5.06), (0, 4.92, 5.66), (0, 4.78, 6.16)], "radii": [(.54, .38), (.49, .3), (.39, .25), (.28, .19)], "planes": 1},
    {"at": (.51, 5.34, 4.68), "radius": (.17, .32, .42), "turn": (20, 0, 0), "planes": .9, "blend": .07, "mirror": True},
    {"at": (0, 4.58, 6.06), "radius": (.25, .17, .22), "planes": 1, "blend": .04},
    {"at": (.32, 5.06, 5.26), "radius": (.2, .22, .52), "turn": (24, 6, 0), "planes": 1, "blend": .02, "mirror": True},
    {"path": [(0, 5.58, 4.56), (0, 5.42, 5.26), (0, 5.18, 6.06)], "radii": [(.37, .22), (.32, .21), (.18, .15)], "cut": True, "blend": .02},
]
shapes.skin("Jaw", jaw, blend=.05, detail=72)
tongue = [(0, 1), (.7, .8), (1, 0), (.6, -.8), (0, -1)]
shapes.form("Tongue", tongue, [((0, 5.3, 4.76), .24, .1), ((0, 5.16, 5.26), .23, .09), ((0, 5.06, 5.66), .18, .07), ((.03, 5.1, 5.96), .07, .03)], sharp=(1, 3), smooth=1)

# --- hard plates of bone over it: brow, cheek, lips, bridge of the nose, chin ---
def both(points):
    return [*points, *((-x, y, z) for x, y, z in points)]


shapes.slab("Brow_L", [(.13, 6.2, 5.98), (.36, 6.12, 5.82), (.24, 6.4, 5.62), (.76, 6.27, 5.12), (.74, 6.22, 5.3), (.52, 6.62, 4.96), (.84, 6.46, 4.42), (.54, 6.68, 4.3), (.3, 6.5, 4.6), (.48, 6.18, 5.1)], bevel=.035)
shapes.slab("Cheek_L", [(.32, 5.8, 6.0), (.47, 5.92, 5.62), (.7, 6.02, 5.02), (.8, 5.96, 4.42), (.78, 5.62, 4.3), (.66, 5.62, 4.98), (.46, 5.7, 5.5), (.4, 5.86, 4.7)], bevel=.03)
shapes.slab("Lip", both([(.12, 5.52, 6.62), (.12, 5.76, 6.64), (.37, 5.5, 6.18), (.38, 5.74, 6.16), (.49, 5.52, 5.4), (.49, 5.7, 5.4), (.6, 5.44, 4.72), (.58, 5.66, 4.72)]), bevel=.03)
shapes.slab("Bridge", both([(.1, 6.2, 6.52), (.2, 6.12, 6.36), (.12, 6.42, 6.0), (.24, 6.3, 5.7), (.12, 6.46, 5.5), (.16, 6.5, 4.8), (.1, 6.2, 4.9)]), bevel=.03)
shapes.slab("Muzzle", both([(.12, 5.7, 6.7), (.37, 5.68, 6.2), (.49, 5.68, 5.5), (.13, 6.12, 6.6), (.26, 6.12, 6.36), (.36, 6.1, 5.9), (.4, 6.0, 5.5), (.1, 6.36, 6.24), (.2, 6.36, 5.6)]), bevel=.035)
shapes.form("Nostril_L", [(0, 1), (1, 0), (0, -1)], [((.2, 5.98, 6.6), 0), ((.3, 6.05, 6.42), .05, .045), ((.34, 6.13, 6.18), 0)], sharp="all", smooth=1, up=(1, .4, 0))
shapes.slab("Jawplate_L", [(.22, 4.84, 6.3), (.27, 5.06, 6.24), (.36, 5.14, 5.9), (.43, 5.26, 5.4), (.6, 5.44, 4.78), (.7, 5.36, 4.36), (.62, 4.96, 4.7), (.48, 4.86, 5.3), (.3, 5.1, 5.2)], bevel=.03)
shapes.slab("Chin", both([(.1, 4.96, 6.46), (.26, 5.04, 6.18), (.12, 4.7, 6.4), (.26, 4.66, 6.1), (.16, 4.52, 5.86), (.1, 4.8, 5.8)]), bevel=.03)
# --- teeth: two long fangs on each side, the rest short ---
gum = [(.05, 5.56, 6.5), (.25, 5.56, 6.2), (.37, 5.56, 5.7), (.43, 5.55, 5.2), (.47, 5.53, 4.82)]
shapes.teeth("TeethU_L", gum, [.18, .3, .56, .24, .34, .5, .26, .32, .2, .24, .14], way=(0, -1, -.22), width=.21)
gum = [(.05, 4.98, 6.36), (.2, 5.0, 6.1), (.3, 5.1, 5.6), (.4, 5.26, 5.1)]
shapes.teeth("TeethD_L", gum, [.18, .4, .2, .28, .16, .3, .18, .14], way=(0, 1, -.2), width=.22)
shapes.form("Eye_L", [(0, 1), (1, .2), (.3, -1), (0, -1)],
            [((.49, 6.08, 5.38), 0), ((.58, 6.12, 5.18), .06, .062), ((.61, 6.17, 4.96), 0)], sharp="all", smooth=1, up=(-.2, 1, .2))
# --- claws ---
for x, way, long, tag in toes:
    x, z = x + way, .2 + long
    shapes.fang("Claw%s_L" % tag, (x, .24, z + .02), (x + way * .3, 0, z + .5), (.13, .14), bend=(0, .24, 0))
shapes.fang("Clawd_L", (.7, .34, -.34), (.62, .02, -.6), .09, bend=(0, .2, -.1))
for i, (x, dx) in enumerate(((.86, -.05), (1.12, .05))):
    shapes.fang("Talon%d_L" % i, (x, 2.7, 3.84), (x + dx, 2.36, 4.14), .085, bend=(0, .15, .15))
# --- what grows on it: plates down the spine, shields down the throat, horns ---
fin = shapes.form_mesh([(0, 1), (.75, .4), (1, -.35), (.5, -1), (0, -1)], [((0, -.3, .05), .5, .52), ((0, .22, .1), .46, .5),
    ((0, .6, .3), .26, .3), ((0, 1, .7), 0, 0)], "all", 1, 1)
spine = [(0, 6.39, 4.16), (0, 6.07, 3.66), (0, 5.55, 3.06), (0, 5.25, 2.36), (0, 4.98, 1.18), (0, 4.86, 0), (0, 4.72, -.9), (0, 4.5, -1.8),
         (.06, 4.34, -2.9), (.27, 4.36, -3.9), (.6, 4.5, -4.9)]
shapes.row("Plate", "Trunk", spine, piece=fin, count=15, size=(.56, .92, .76), swell=(.5, .9, 1.15, 1.25, 1.05, 1.15, 1, .8, .55, .35), lean=12, vary=.28, seed=4)
side = [(.44, 5.96, 3.56), (.55, 5.41, 2.86), (.6, 5.15, 2.15), (.52, 4.95, .9), (.48, 4.85, -.1), (.42, 4.6, -1.1), (.32, 4.4, -2.0), (.24, 4.3, -2.9)]
shapes.row("Sideplate_L", "Trunk", side, piece=fin, count=10, size=(.42, .52, .58), swell=(.7, 1.1, 1.2, 1, .95, .75, .5), lean=26, vary=.35, seed=9)
low = [(1, 4.75, 1.9), (.92, 4.6, .9), (.62, 4.42, -1.0), (.48, 4.25, -1.9)]
shapes.row("Lowplate_L", "Trunk", low, piece=fin, count=6, size=(.34, .3, .5), swell=(1, 1.1, .8, .6), lean=30, vary=.4, seed=12)
shapes.bands("Shield", "Trunk", [(0, 5.7, 4.3), (0, 5.2, 3.62), (0, 4.72, 2.95), (0, 4.36, 2.2), (0, 4.1, 1.4), (0, 3.98, .6), (0, 3.9, -.2)], count=12, lap=1.55, part=(108, 252), taper=1, sides=13, point=.55)
horn = {"thick": .8, "smooth": 1, "crisp": 1}
shapes.blade("Horn_L", [(.48, 6.32, 4.88), (.74, 6.62, 4.66), (.98, 6.96, 4.36), (1.02, 7.34, 4.32), (.94, 7.62, 4.5)], [.22, .23, .18, .11, 0], up=(.6, .6, .5), **horn)
for i, (root, tip, wide) in enumerate((((.62, 6.36, 4.4), (1.12, 6.66, 3.7), .16), ((.7, 6.02, 4.34), (1.22, 6.1, 3.62), .15),
                                       ((.66, 5.66, 4.32), (1.08, 5.52, 3.7), .13), ((.6, 5.3, 4.4), (.92, 5.02, 3.92), .11))):
    shapes.fang("Hornb%d_L" % i, root, tip, (wide, wide * .7), bend=(.14, -.05, 0))
shapes.fang("Hornn", (0, 6.3, 6.16), (0, 6.78, 5.86), (.12, .19), bend=(0, .05, .14))
shapes.fang("Hornm", (0, 6.42, 5.74), (0, 6.68, 5.5), (.09, .14), bend=(0, .05, .12))
shapes.fang("Chin_L", (.17, 4.6, 5.96), (.24, 4.12, 5.66), .1, bend=(0, -.05, .14))
shapes.fang("Elbow_L", (1.1, 3.1, 2.62), (1.18, 3.12, 2.14), .1, bend=(0, -.12, 0))
shapes.fang("Heel_L", (1.06, 1.24, -.5), (1.08, 1.5, -1.0), .12, bend=(0, -.14, 0))
# --- iron it broke out of: war plates on the shoulders, shackles, a torn chain ---
shapes.band("Shackle_L", "Leg_L", (1.06, .92, -.12), (0, 1, -.5), broad=.32, thick=.08, rim=.6, sides=16)
shapes.chain("Chain", [(1.36, .95, -.34), (1.5, .6, -.52), (1.54, .2, -.64), (1.72, .05, -.95), (2.0, .05, -1.15)], link=.22, bar=.055)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")

# --- paint: one dark stone grey with the light painted in, ox blood on the plates, one ember ---
def edge(colour, amount=.8):
    return {"edge": 1, "colour": colour, "amount": amount}


STUDS = {"relief": "studs", "size": .24}
LIGHT = [{"facing": (.35, 1, .45), "colour": "#55525f", "amount": .34, "soft": .7}, {"facing": (0, -1, -.2), "colour": "#0b0a0f", "amount": .6, "soft": .6},
         {"hollow": 1.2, "colour": "#060508", "amount": .85}]
hide = [{"colours": ["#100f14", "#1d1b22", "#292630", "#131217"], "along": (0, 1, 0), "from": .2, "to": 5.4},
        {"stripes": 1.05, "along": (0, .12, 1), "wave": .7, "cover": .34, "soft": .35, "colour": "#5c1418", "amount": .62, "seed": 5},
        *LIGHT, edge("#8d8899", .42)]
limb = [{"colours": ["#100f14", "#1d1b22", "#292630", "#1d1b22"], "along": (0, 1, 0), "from": 0, "to": 4.6}, *LIGHT, edge("#8d8899", .42)]
bones = [{"colours": ["#131217", "#24222b", "#3d3a46"], "along": (.2, 1, .3), "each": True}, *LIGHT, edge("#c9c4d2", .85), STUDS]
lava = {"strokes": [[(.6, 6.1, 5.5), (.62, 5.8, 5.22), (.6, 5.5, 5.0)], [(.62, 5.8, 5.22), (.74, 5.86, 4.8)],
                    [(.9, 4.9, 2.9), (.96, 4.5, 2.5), (.9, 4.2, 2.1), (.8, 3.8, 1.9)], [(.96, 4.5, 2.5), (.9, 4.7, 2.0)], [(.9, 4.2, 2.1), (.96, 4.0, 2.6)]],
        "radius": .05, "colour": "#ff5a10", "glow": 1, "mirror": True}
skull = [{"colours": ["#17151b", "#2a2730", "#1c1a21"], "along": (0, 1, 0), "from": 5.2, "to": 6.6}, *LIGHT, edge("#a9a4b4", .6),
         {"at": (.6, 6.1, 5.14), "radius": (.34, .17, .38), "mirror": True, "colour": "#040305", "amount": 1, "soft": .4},
         {"facing": (0, -1, 0), "at": (0, 5.5, 5.4), "radius": (.5, .3, 1.4), "colour": "#4a0e12", "amount": .95, "soft": .3}, STUDS]
bone = [{"colours": ["#54402e", "#c9b890", "#efe6cf"], "along": (0, -1, 0), "each": True}]
bone_low = [{"colours": ["#54402e", "#c9b890", "#efe6cf"], "along": (0, 1, 0), "each": True}]
nail = [{"colours": ["#efe6cf", "#8f7f66", "#2a2326"], "along": (0, .6, -1), "each": True}]
thorn = [{"colours": ["#17151b", "#2a2730", "#5d5663", "#d8cfc0"], "along": (.3, .3, -1), "each": True}, {"hollow": 1.2, "colour": "#060508", "amount": .8}, edge("#e2dccf", .4), STUDS]
plate = [{"colours": ["#0a090d", "#15141a", "#2a2731", "#4b4754"], "along": (0, 1, -.3), "each": True}, edge("#c9c4d2", .8), STUDS]
belly = [{"colours": ["#12090c", "#3a0f13", "#701a1c", "#8f2a24"], "along": (0, -1, -.4), "each": True}, {"hollow": 1.2, "colour": "#080406", "amount": .8}, edge("#e08c78", .75), STUDS]
iron = [{"colours": ["#101116", "#2a2c34", "#4a4e5a"], "along": (0, 1, 0), "each": True, "metal": .35, "rough": .6}, {"hollow": 1, "colour": "#08080a", "amount": .6}, edge("#aab0be", .8)]
# Two pictures: the head, where people look, has one of its own.
stone = {"shade": .7, "shadow": (.1, .09, .14), "roughness": .86}
shapes.paint({
    "Head": skull, "Brow_?": bones, "Cheek_?": bones, "Lip": bones, "Bridge": bones, "Muzzle": bones, "Jawplate_?": bones, "Chin": bones, "Nostril_?": {"colour": "#050406"},
    "Jaw": [{"colours": ["#131217", "#24222b"], "along": (0, 1, 0)}, {"facing": (0, 1, 0), "colour": "#4a0e12", "amount": .95, "soft": .3}, *LIGHT[2:], edge("#8d8899", .5), STUDS],
    "Tongue": [{"colours": ["#2a0609", "#8a2024"], "along": "z"}, edge("#e08c78", .3)],
    "TeethU_?": bone, "TeethD_?": bone_low, "Horn*": thorn, "Chin_?": thorn,
    "Eye_?": {"colours": ["#ff2606", "#ff9a1e", "#ff2606"], "along": "z", "each": True, "glow": 1},
}, OUT + "/rex_head.png", "Rex_head", SIZE, triangles=2800, fine={"Head": .8, "Jaw": .8, "Horn*": .8}, **stone)
shapes.paint({
    "Trunk": [*hide, STUDS, lava], "Leg_?": [*limb, STUDS], "Arm_?": [*limb, STUDS], "Claw*": nail, "Talon*": nail, "Elbow_?": thorn, "Heel_?": thorn,
    "Plate": plate, "Sideplate_?": plate, "Lowplate_?": plate, "Shield": belly, "Shackle_?": iron, "Chain*": iron,
}, OUT + "/rex_body.png", "Rex_body", SIZE, triangles=5400, **stone,
    split={"Trunk": {"Neck": ((0, 5.05, 2.95), (0, .7, .75)), "Tail1": ((0, 3.95, -1.0), (0, 0, -1)), "Tail2": ((.05, 3.92, -2.7), (.05, 0, -1)), "Tail3": ((.3, 4.09, -4.2), (.3, .2, -1))},
           "Leg_L": {"Shin_L": ((1.06, 2.5, .9), (0, -.8, -.6)), "Foot_L": ((1.06, 1.14, -.24), (0, -.9, .2))},
           "Plate": "Trunk", "Sideplate_L": "Trunk", "Lowplate_L": "Trunk", "Shield": "Trunk"},
    fine={"Plate": .8, "Chain*": .5, "Claw*": 1.4, "Leg_?": 1.2})
# --- the parts that move, each with its joint, each on the part that holds it ---
shapes.join("Rex_Body", ["Trunk", "Plate", "Sideplate_*", "Lowplate_*", "Shield"], pivot=(0, 3.9, 0))
for part in ("Neck", "Tail1", "Tail2", "Tail3"):
    shapes.join("Rex_" + part, [part, part + "_*"])
shapes.join("Rex_Head", ["Head", "TeethU_*", "Eye_*", "Horn*", "Brow_*", "Cheek_*", "Lip", "Bridge", "Muzzle", "Nostril_*"], pivot=(0, 5.95, 4.35), parent="Rex_Neck")
shapes.join("Rex_Jaw", ["Jaw", "TeethD_*", "Tongue", "Chin_*", "Chin", "Jawplate_*"], pivot=(0, 5.45, 4.55), parent="Rex_Head")
for side, x in (("L", 1), ("R", -1)):
    shapes.join("Rex_Arm_" + side, ["Arm_" + side, "Elbow_" + side, "Talon?_" + side], pivot=(.88 * x, 3.7, 2.96), parent="Rex_Body")
    shapes.join("Rex_Thigh_" + side, ["Leg_" + side], pivot=(.8 * x, 3.7, .1), parent="Rex_Body")
    shapes.join("Rex_Shin_" + side, ["Shin_" + side])
    shapes.join("Rex_Foot_" + side, ["Foot_" + side, "Claw?_" + side, "Heel_" + side, "Shackle_" + side] + ["Chain"] * (side == "L"))
result = shapes.save(shapes.mine(), OUT + "/rex.obj")
