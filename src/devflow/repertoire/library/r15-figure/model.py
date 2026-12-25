"""A hero with the fifteen parts of a Roblox R15 character, 5.4 studs tall, looking along -z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there). Every
part is one mesh with the name Roblox expects and lies around its joint, so that it can be
rigged as it is. DevFlow's own preview of animations uses this figure. Change clothes and
colours freely; keep the names and the joints.
"""

SKIN, INK, COAT, TRIM, CLOTH, HAIR = "#efb48a", "#170d16", "#2b56c8", "#ffcf3f", "#262a40", "#f4f1ff"
SIZE = 1024

# fmt: off
LIGHT = (0, 1, -0.75)
boxy = [(0, 1), (0.62, 0.96), (0.97, 0.6), (1, -0.55), (0.66, -0.96), (0, -1)]
front = (0, 0, -1)


def part(name, sections, outline=boxy, sharp=(2,), **more):
    shapes.form(name, outline, sections, **{"sharp": sharp, "smooth": 1, "crisp": 1, "up": front, **more})


def edge(at, size):
    return {"at": at, "size": size, "sharp": True}


part("LowerTorso", [edge((0, 2.02, 0), (0.6, 0.42)), ((0, 2.2, 0), 0.66, 0.46), edge((0, 2.42, 0), (0.6, 0.42))])
part("Belt", [edge((0, 2.3, 0), (0.68, 0.48)), edge((0, 2.52, 0), (0.66, 0.47))], sharp=())
shapes.blade("Buckle", [(0, 2.56, -0.46), (0, 2.41, -0.55), (0, 2.26, -0.46)], [0.04, 0.15, 0.04], 0.5, up=front, facets=True, smooth=1)
part("UpperTorso", [edge((0, 2.42, 0), (0.58, 0.42)), ((0, 2.75, 0), 0.66, 0.46), ((0, 3.3, 0), 0.92, 0.55), ((0, 3.75, 0.02), 0.96, 0.52),
    ((0, 3.98, 0.04), 0.66, 0.4), ((0, 4.1, 0.04), 0.3, 0.28)])
for s in (1, -1):
    shapes.blade("Lapel%d" % s, [(s * 0.34, 4.12, -0.1), (s * 0.36, 3.8, -0.5), (s * 0.16, 3.2, -0.66), (s * 0.04, 2.62, -0.52)], [0.12, 0.15, 0.12, 0.05], 0.3, 0.2, 0.5, up=front, smooth=1)
    shapes.blade("Tail%d" % s, [(s * 0.3, 2.5, 0.42), (s * 0.42, 1.9, 0.62), (s * 0.5, 1.3, 0.72)], [0.24, 0.3, 0.2], 0.14, up=(0, 0, 1), smooth=1)
part("Collar", [edge((0, 3.9, 0.06), (0.42, 0.36)), ((0, 4.1, 0.05), 0.4, 0.34), edge((0, 4.26, 0.08), (0.46, 0.42))], sharp=())

# --- head: a soft block with a drawn face, hair as pointed blades ---
part("Head", [((0, 4.08, 0), 0.34, 0.34), ((0, 4.3, 0), 0.52, 0.5), ((0, 4.75, 0), 0.58, 0.56), ((0, 5.1, 0), 0.52, 0.52), ((0, 5.3, 0), 0.26, 0.28)], smooth=2, crisp=0)
locks = []
for ring, (y, count, long, wide, lift) in enumerate(((5.28, 8, 0.75, 0.2, 0.75), (5.1, 11, 0.8, 0.22, 0.3), (4.8, 9, 0.7, 0.2, -0.12), (4.5, 7, 0.55, 0.18, -0.4))):
    for i in range(count):  # around the back; the crown goes all the way
        a = math.pi * (2 * i / count if ring == 0 else -0.12 + 1.24 * i / (count - 1))
        grow = long * (0.8 + 0.35 * math.sin(i * 2.6 + ring))
        x, z = math.cos(a), math.sin(a)
        locks.append(shapes.blade_mesh([(x * 0.34, y, z * 0.34), (x * (0.44 + grow * 0.45), y + lift * 0.3, z * (0.44 + grow * 0.45)),
            (x * (0.4 + grow), y + lift + 0.08, z * (0.4 + grow) + 0.06)], [wide, wide * 0.95, 0], 0.55, turn=20 * math.sin(i * 1.9), smooth=1))
for i, x in enumerate((-0.46, -0.24, 0.0, 0.24, 0.46)):  # the fringe
    end = (x * 1.25 + 0.1, 4.78 - 0.1 * (i % 2), -0.64)
    locks.append(shapes.blade_mesh([(x * 0.7, 5.32, -0.22), (x * 1.05, 5.16, -0.6), end], [0.13, 0.17, 0], 0.5, up=(0, 0.4, -1), smooth=1))
cap = [((0, 4.3, 0.2), 0.5, 0.38), ((0, 4.7, 0.14), 0.62, 0.5), ((0, 5.1, 0.06), 0.6, 0.56), ((0, 5.38, 0.02), 0.34, 0.36)]
locks.append(shapes.form_mesh(boxy, cap, (), 1, 0, up=front))
shapes.make("Hair", shapes._join(locks), soft=32)

# --- arms and legs, right side (+x); the left is a mirror image ---
part("RightUpperArm", [((0.98, 3.94, 0), 0.26, 0.32), ((1.3, 3.8, 0), 0.4, 0.4), ((1.42, 3.36, 0), 0.34, 0.35), edge((1.42, 2.93, 0), (0.29, 0.29))])
part("RightLowerArm", [((1.42, 3.02, 0), 0.26, 0.26), ((1.42, 2.72, 0), 0.3, 0.31), ((1.42, 2.2, 0), 0.24, 0.25)])
part("RightBracer", [edge((1.42, 2.8, 0), (0.33, 0.34)), ((1.42, 2.56, 0), 0.34, 0.35), edge((1.42, 2.26, 0), (0.29, 0.3))], sharp=())
part("RightHand", [((1.42, 2.24, 0), 0.22, 0.24), ((1.41, 2.02, -0.02), 0.28, 0.31), ((1.4, 1.8, -0.03), 0.23, 0.27)])
part("RightThumb", [((1.2, 2.06, -0.16), 0.09), ((1.18, 1.94, -0.28), 0.1), ((1.26, 1.88, -0.34), 0.08)], up=(0, 1, 0))
part("RightUpperLeg", [((0.42, 2.26, 0), 0.34, 0.38), ((0.5, 1.9, 0), 0.42, 0.44), ((0.5, 1.5, 0), 0.4, 0.41), edge((0.5, 1.14, 0), (0.36, 0.37))])
part("RightLowerLeg", [((0.5, 1.26, 0), 0.31, 0.32), ((0.5, 0.9, 0.02), 0.33, 0.35), ((0.5, 0.26, 0), 0.24, 0.26)])
part("RightBoot", [edge((0.5, 0.96, 0.01), (0.39, 0.41)), ((0.5, 0.7, 0.01), 0.36, 0.38), ((0.5, 0.26, 0), 0.3, 0.32)], sharp=())
part("RightFoot", [((0.5, 0.18, 0.28), 0.26, 0.2), ((0.5, 0.2, 0), 0.33, 0.24), ((0.5, 0.15, -0.36), 0.33, 0.16), ((0.5, 0.1, -0.58), 0.2, 0.1)],
     [(0, 1), (0.66, 0.86), (1, 0.1), (1, -1), (0, -1)], (2, 3), up=(0, 1, 0))
for name in cmds.ls("Right*", type="transform"):
    shapes.mirror(name, "Left" + name[5:])

shade = {"dark": LIGHT, "bias": 0.28, "soft": 0.03, "wave": 0.14, "size": 0.35, "mix": "multiply"}
line = {"ink": 0.75, "colour": INK, "amount": 0.9}


def flat(colour, dark, light, *more):
    return [{"colour": colour}, {**shade, "colour": dark}, {"light": LIGHT, "bias": 0.86, "soft": 0.05, "colour": light, "amount": 0.7}, *more]


def ink(radius, *lines, **more):
    return {"strokes": lines, "radius": radius, "colour": INK, "soft": 0.3, **more}


eyes = [[(0.13, 4.78, -0.55), (0.27, 4.84, -0.53), (0.44, 4.8, -0.44)]]
face = [ink(0.05, *eyes, mirror=True), {"colour": "#ffffff", "at": (0.28, 4.68, -0.52), "radius": (0.12, 0.13, 0.2), "soft": 0.05, "mirror": True},
        {"colour": "#2f7bff", "at": (0.265, 4.68, -0.53), "radius": (0.07, 0.11, 0.2), "soft": 0.05, "mirror": True},
        {"colour": INK, "at": (0.262, 4.67, -0.53), "radius": (0.035, 0.06, 0.2), "soft": 0.05, "mirror": True},
        {"colour": "#ffffff", "at": (0.235, 4.73, -0.53), "radius": (0.022, 0.03, 0.2), "soft": 0.05, "mirror": True},
        ink(0.035, [(0.1, 4.96, -0.54), (0.28, 5.0, -0.52), (0.46, 4.94, -0.44)], [(0.2, 4.55, -0.54), (0.3, 4.54, -0.53), (0.38, 4.58, -0.5)], mirror=True),
        ink(0.022, [(-0.1, 4.4, -0.54), (0.02, 4.37, -0.55), (0.14, 4.41, -0.54)], [(0.0, 4.6, -0.58), (0.03, 4.54, -0.58)])]
coat = flat(COAT, "#6a6ac0", "#6f9cff")
gold = flat(TRIM, "#c98a5a", "#fff2a8", line)
dark = flat(CLOTH, "#6a6488", "#5a6494")
names = shapes.paint({
    "Head": [*flat(SKIN, "#c97a68", "#ffd8b0"), *face], "Hair": [*flat(HAIR, "#a7a3dc", "#ffffff"), {"hollow": 2.2, "step": 0.6, "colour": "#8783c4", "amount": 0.8}],
    "UpperTorso": [*flat("#f7f4ff", "#a9a6d8", "#ffffff"), {"colour": COAT, "at": (1.0, 3.3, 0.15), "radius": (0.8, 1.1, 1.0), "soft": 0.02, "mirror": True}, {**shade, "colour": "#8f8cd0", "amount": 0.6},
        ink(0.03, [(0.62, 3.5, -0.5), (0.5, 3.1, -0.5), (0.42, 2.7, -0.46)], [(0.8, 3.1, -0.36), (0.62, 2.8, -0.4)], [(0.3, 3.7, 0.55), (0.4, 3.1, 0.55), (0.35, 2.6, 0.46)], mirror=True)],
    "Lapel*": gold, "Collar": [*coat, line], "Tail*": [*coat, line], "Belt": [*flat("#4a2f3a", "#8a6a8a", "#8a5a5a"), line], "Buckle": gold, "LowerTorso": dark,
    "*UpperArm": [*coat, ink(0.026, [(1.5, 3.7, -0.3), (1.46, 3.35, -0.34), (1.52, 3.0, -0.3)], [(1.3, 3.2, -0.3), (1.24, 2.98, -0.28)], mirror=True)],
    "*LowerArm": flat(SKIN, "#c97a68", "#ffd8b0"), "*Bracer": gold, "*Hand": [*dark, ink(0.018, *[[(x, 2.0, -0.34), (x, 1.84, -0.32)] for x in (1.33, 1.42, 1.51)], mirror=True)], "*Thumb": dark,
    "*UpperLeg": [*dark, ink(0.026, [(0.3, 2.0, -0.4), (0.42, 1.6, -0.44), (0.4, 1.25, -0.4)], [(0.72, 1.9, -0.34), (0.66, 1.5, -0.38)], mirror=True)],
    "*LowerLeg": dark, "*Boot": [*coat, line], "*Foot": [*coat, line],
}, FOLDER + "/figure.png", "Figure", SIZE, shade=0.12, roughness=0.9)
# fmt: on
body = {
    "LowerTorso": ["LowerTorso", "Belt", "Buckle", "Tail*"],
    "UpperTorso": ["UpperTorso", "Lapel*", "Collar"],
    "Head": ["Head", "Hair"],
}
for side in ("Left", "Right"):
    body |= {side + n: [side + n] for n in ("UpperArm", "UpperLeg")}
    body[side + "LowerArm"] = [side + "LowerArm", side + "Bracer"]
    body[side + "Hand"] = [side + "Hand", side + "Thumb"]
    body[side + "LowerLeg"] = [side + "LowerLeg", side + "Boot"]
    body[side + "Foot"] = [side + "Foot"]
whole = []
for name, some in body.items():
    some = cmds.ls(*some, type="transform")
    whole += [shapes.join(name, some), shapes.outline(name + "_outline", name, 0.022)]
result = shapes.save(whole, FOLDER + "/figure.obj")
