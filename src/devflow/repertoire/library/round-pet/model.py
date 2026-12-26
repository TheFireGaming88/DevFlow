"""A cloud lamb with a sprout, in the cute pet style; 3 units tall, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: two heads tall, one big clear shape, small features set low and wide on
the face, soft gradients with a warm painted shadow, a thin line of light, no noise at all.
"""

shapes.begin("Lamb")  # takes away what the last run of this script left
SKIN, FLEECE, BLUSH, LEAF = "#ffd9b8", "#fff7ef", "#ff8f8a", "#58c46a"
SIZE = 1024

# fmt: off
soft = [(0, 1), (0.56, 0.86), (0.96, 0.4), (0.98, -0.25), (0.62, -0.84), (0, -1)]
keen = {"smooth": 3, "crisp": 0}
shapes.form("Body", soft, [((0, 0.98, -0.78), 0.42, 0.42), ((0, 1.02, -0.3), 0.72, 0.62),
    ((0, 1.0, 0.22), 0.7, 0.6), ((0, 1.0, 0.6), 0.44, 0.42)], **keen)
shapes.form("Head", soft, [((0, 1.98, 0.06), 0.62, 0.6), ((0, 2.0, 0.5), 0.92, 0.8), ((0, 1.94, 0.98), 0.88, 0.74),
    ((0, 1.84, 1.3), 0.56, 0.5), ((0, 1.8, 1.42), 0.3, 0.28)], **keen)
shapes.form("Muzzle", soft, [((0, 1.66, 1.2), 0.3, 0.22), ((0, 1.66, 1.46), 0.27, 0.19), ((0, 1.67, 1.58), 0.16, 0.11)], **keen)
shapes.form("Nose", [(0, 0.8), (1, 0.7), (0.5, -0.7), (0, -1)], [((0, 1.76, 1.55), 0.06, 0.04),
    ((0, 1.755, 1.62), 0.075, 0.055), ((0, 1.75, 1.645), 0.03, 0.02)], (1,), 2, 1)
leg = [(0, 1), (0.75, 0.7), (1, 0), (0.75, -0.7), (0, -1)]
for end, z in (("F", 0.36), ("H", -0.46)):
    shapes.form(f"Leg{end}_L", leg, [((0.38, 0.9, z), 0.22, 0.24), ((0.42, 0.46, z), 0.17, 0.19),
        ((0.43, 0.26, z), 0.18, 0.2)], up=(0, 0, 1), **keen)
    shapes.form(f"Hoof{end}_L", leg, [{"at": (0.43, 0.27, z), "size": (0.2, 0.22), "sharp": True},
        {"at": (0.44, 0.02, z + 0.03), "size": (0.23, 0.26), "sharp": True}], up=(0, 0, 1), smooth=2, crisp=1)
shapes.blade("Ear_L", [(0.74, 2.28, 0.5), (1.06, 2.24, 0.52), (1.34, 2.02, 0.58), (1.44, 1.78, 0.62)],
    [0.13, 0.22, 0.18, 0], 0.4, -0.25, up=(0, 0.5, 1), smooth=3, crisp=1)

# Fleece: balls of different size that melt into one closed skin, a cap on the head and a coat.
dice = shapes.random.Random(7)


def puffs(centre, reach, count, size, low):
    out = [{"at": centre, "radius": tuple(r * 0.92 for r in reach)}]
    for i in range(count):  # even spread over a ball
        y = 1 - 2 * (i + 0.5) / count
        if y < low:
            continue
        a, r = i * 2.39996, math.sqrt(1 - y * y)
        out.append({"at": (centre[0] + reach[0] * r * math.cos(a), centre[1] + reach[1] * y,
                           centre[2] + reach[2] * r * math.sin(a)), "radius": size * dice.uniform(0.85, 1.2)})
    return out


shapes.make("Coat", shapes.skin_mesh(puffs((0, 1.08, -0.12), (0.84, 0.68, 0.94), 44, 0.3, -0.5), 0.09, 34, 2), soft=180)
cap = [p for p in puffs((0, 2.36, 0.42), (0.74, 0.5, 0.62), 30, 0.27, -0.25) if p["at"][2] < 0.98 or p["at"][1] > 2.5]
shapes.make("Cap", shapes.skin_mesh(cap, 0.09, 32, 2), soft=180)
shapes.make("Tail", shapes.skin_mesh([{"at": (0, 1.3, -1.12), "radius": 0.24}, {"at": (0, 1.42, -1.3), "radius": 0.17}], 0.1, 20, 2), soft=180)

# Eyes: tall, dark, far apart and low, with two lights; a sprout as the one odd thing.
eye = [(0, 1), (0.7, 0.72), (1, 0), (0.7, -0.72), (0, -1)]
shapes.form("Eye_L", eye, [((0.42, 1.93, 1.2), 0.13, 0.19), ((0.45, 1.94, 1.36), 0.17, 0.25),
    ((0.465, 1.94, 1.43), 0.12, 0.18)], up=(0, 1, 0), **keen)
shapes.form("Shine_L", eye, [((0.41, 2.04, 1.41), 0.06), ((0.41, 2.045, 1.465), 0.04)], **keen)
shapes.form("Glint_L", eye, [((0.52, 1.84, 1.38), 0.035), ((0.525, 1.84, 1.44), 0.02)], **keen)
shapes.form(
    "Stem", leg, [((0, 2.8, 0.42), 0.045), ((0.03, 3.05, 0.45), 0.035), ((0, 3.2, 0.52), 0.03)], **keen)
for i, (x, s) in enumerate(((1, 1.0), (-1, 0.8))):
    shapes.blade("Leaf%d" % i, [(0, 3.18, 0.52), (x * 0.22 * s, 3.4, 0.56), (x * 0.52 * s, 3.44, 0.6), (x * 0.76 * s, 3.3, 0.62)],
        [0.04, 0.17 * s, 0.15 * s, 0], 0.22, 0.3, up=(0, 1, 0.3), smooth=3, crisp=1)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")

rim = {"edge": 0.7, "colour": "#ffffff", "amount": 0.35}
skin = [{"colours": ["#f0a988", SKIN, "#ffeeda"], "along": (0, 1, 0.3)}, rim]
wool = [{"colours": ["#e9b8c8", "#ffe6dc", FLEECE, "#ffffff"], "along": (0, 1, 0.2)},
        {"dark": (0.2, 1, 0.45), "bias": 0.1, "soft": 0.6, "colour": "#e6b3cf", "mix": "multiply", "amount": 0.75}]
names = shapes.paint({
    "Body": skin, "Leg*": skin, "Muzzle": [{"colour": "#fff1e2"},
        {"strokes": [[(0, 1.7, 1.62), (0, 1.6, 1.62)], [(0, 1.6, 1.62), (0.07, 1.55, 1.6), (0.14, 1.59, 1.56)]],
         "radius": 0.02, "taper": 0.3, "soft": 0.3, "colour": "#7a4038", "mirror": True}],
    "Head": [*skin, {"colour": BLUSH, "at": (0.66, 1.68, 1.16), "radius": (0.2, 0.13, 0.25), "soft": 0.7, "mirror": True, "amount": 0.75}],
    "Ear_?": [{"colours": ["#ffeeda", SKIN], "along": "x"}, {"colour": BLUSH, "facing": (0, 0, 1), "amount": 0.55}, rim],
    "Coat": wool, "Cap": wool, "Tail": wool,
    "Hoof*": [{"colours": ["#8a5648", "#c98a6c"]}, rim], "Nose": {"colour": "#d8606a"},
    "Eye_?": [{"colours": ["#6a4fd0", "#1c1230", "#120a20"], "from": 1.72, "to": 2.16}],
    "Shine_?": {"colour": "#ffffff", "glow": 0.3}, "Glint_?": {"colour": "#cfc4ff", "glow": 0.2},
    "Stem": {"colour": LEAF}, "Leaf*": [{"colours": ["#2f9a56", LEAF, "#c6f08a"], "along": (0, 1, 0.6)}, rim],
}, FOLDER + "/lamb.png", "Lamb", SIZE, shade=0.55, shadow=(0.72, 0.36, 0.5), roughness=0.7, triangles=4000,
   fine={"Head": 1.5, "Eye*": 2.5, "Shine*": 2, "Muzzle": 1.5, "Body": 0.4, "Cap": 0.9})
# fmt: on
head = ["Head", "Muzzle", "Nose", "Ear*", "Cap", "Eye*", "Shine*", "Glint*", "Stem", "Leaf*"]
shapes.pose(head, (0, 1.6, 0.3), turn=(-3, 10, 9))
shapes.pose(["LegF_R", "HoofF_R"], (-0.4, 0.95, 0.36), turn=(-38, 0, 0), move=(0, 0.06, 0.02))
result = shapes.save(names, FOLDER + "/lamb.obj")
