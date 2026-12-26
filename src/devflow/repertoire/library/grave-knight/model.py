"""A knight of the grave in the dark fantasy style; 7 units tall, feet at y = 0, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: long proportions, heavy shoulders over a narrow waist, plates that
overlap, torn cloth, dirt in every hollow, worn bright edges and one single cold light.
"""

shapes.begin("Knight")  # takes away what the last run of this script left
STEEL, TRIM, CLOTH, LIGHT = "#5a6072", "#9a7a48", "#3a1420", "#4fe6ff"
SIZE = 1536

# fmt: off
keen = {"smooth": 2, "crisp": 2}
cut = [(0, 1), (0.6, 0.85), (1, 0.2), (0.85, -0.6), (0.4, -1), (0, -1)]
rim = {"edge": 0.5, "facets": True}
shapes.form("Torso", [(0, 1), (0.5, 0.82), (1, 0.3), (0.95, -0.5), (0.5, -0.95), (0, -1)], [
    {"at": (0, 3.55, 0), "size": (0.42, 0.34), "sharp": True}, ((0, 3.95, 0.02), 0.4, 0.33), ((0, 4.5, 0.08), 0.68, 0.5),
    ((0, 4.95, 0.04), 0.76, 0.5), ((0, 5.3, -0.02), 0.5, 0.36)], sharp=(0, 1, 2), up=(0, 0, 1), **keen)
for i, (y, w) in enumerate(((4.3, 0.5), (4.02, 0.44), (3.76, 0.42))):  # bands over the belly
    shapes.blade("Band%d" % i, [(-w, y + 0.1, 0.18), (-w * 0.5, y, 0.42), (0, y - 0.06, 0.5), (w * 0.5, y, 0.42), (w, y + 0.1, 0.18)],
        [0.06, 0.15, 0.18, 0.15, 0.06], 0.35, up=(0, 0.1, 1), smooth=2, crisp=1, edge=0.4)
shapes.blade("Breast_L", [(0.03, 5.2, 0.36), (0.3, 5.0, 0.56), (0.44, 4.66, 0.56), (0.28, 4.38, 0.52)], [0.1, 0.27, 0.27, 0.06], 0.3, 0.3, up=(0.35, 0.1, 1), **rim)
shapes.blade("Rib", [(0, 5.3, 0.42), (0, 4.9, 0.62), (0, 4.4, 0.6), (0, 4.1, 0.5)], [0.05, 0.1, 0.08, 0], 0.8, facets=True, up=(0, 0, 1))
shapes.form("Neck", cut, [((0, 5.2, 0), 0.24, 0.22), ((0, 5.65, 0.06), 0.2, 0.2)], sharp=(2,), **keen)
shapes.form("Gorget", cut, [{"at": (0, 5.22, 0.02), "size": (0.46, 0.38), "sharp": True}, ((0, 5.4, 0.04), 0.33, 0.3),
    {"at": (0, 5.58, 0.06), "size": (0.38, 0.35), "sharp": True}], sharp=(0, 2), **keen)

# --- helm: a beak of steel with a slit, a crown of broken horns ---
helm = [(0, 1.05), (0.55, 0.8), (1, 0.15), (0.9, -0.6), (0.45, -1), (0, -1)]
shapes.form("Helm", helm, [{"at": (0, 5.5, 0.1), "size": (0.2, 0.26), "sharp": True}, ((0, 5.75, 0.12), 0.31, 0.38),
    ((0, 6.1, 0.08), 0.36, 0.41), ((0, 6.42, 0.0), 0.3, 0.34), ((0, 6.62, -0.06), 0.12, 0.14)], sharp=(0, 1, 2), up=(0, 0, 1), **keen)
shapes.blade("Visor", [(0, 5.42, 0.42), (0, 5.72, 0.62), (0, 6.02, 0.56), (0, 6.4, 0.38), (0, 6.8, 0.02)], [0.03, 0.15, 0.1, 0.13, 0], 0.7, up=(0, 0, 1), facets=True)
shapes.blade("Face_L", [(0.06, 5.45, 0.42), (0.2, 5.68, 0.46), (0.3, 5.92, 0.32)], [0.03, 0.12, 0.05], 0.4, up=(0.5, 0, 1), **rim)
shapes.blade("Browplate_L", [(0.05, 6.12, 0.52), (0.22, 6.2, 0.4), (0.4, 6.36, 0.06), (0.5, 6.62, -0.4)], [0.05, 0.1, 0.11, 0], 0.5, up=(0.4, 0.6, 0.7), **rim)
shapes.blade("Eye_L", [(0.07, 5.98, 0.5), (0.2, 6.02, 0.42), (0.33, 6.1, 0.26)], [0.018, 0.04, 0], 0.6, up=(0.3, 0, 1))
for i, (x, tall, lean) in enumerate(((0.0, 0.75, 0.0), (0.18, 1.05, 0.22), (0.32, 0.8, 0.5))):
    shapes.blade("Crown%d_L" % i, [(x, 6.42, -0.05), (x + lean * 0.4, 6.42 + tall * 0.5, -0.1), (x + lean * 0.75, 6.42 + tall, -0.02)],
        [0.08, 0.07, 0], 0.7, facets=True, up=(0.2, 0, 1))

# --- shoulders and arms: three plates that overlap, the upper one with spikes ---
for i, (x, y, w, long) in enumerate(((0.86, 5.2, 0.44, 0.95), (1.02, 4.86, 0.36, 0.8), (1.1, 4.56, 0.29, 0.66))):
    shapes.blade("Pauldron%d_L" % i, [(x, y - 0.06, 0.62), (x + 0.2, y + 0.06, 0.3), (x + 0.24, y + 0.1, -0.12), (x + 0.06, y + 0.1, -0.5)],
        [0.1, w * 0.92, w, 0.12], 0.3, 0.42, up=(0.9, 0.75 - 0.3 * i, 0.1), **rim)
shapes.row("Spike_L", None, [(0.95, 5.5, 0.3), (1.1, 5.55, 0.0), (1.02, 5.5, -0.3)], piece="shard", count=3, size=(0.2, 0.75, 0.2), up=(0.55, 1, 0), swell=(0.8, 1.2, 0.8), lean=0)
limb = {"sharp": (1, 2), "up": (0, 0, 1), **keen}
shapes.form("Arm_L", cut, [((0.98, 4.95, 0), 0.2, 0.24), ((1.2, 4.3, 0.02), 0.2, 0.23), ((1.3, 3.8, 0.08), 0.15, 0.17)], **limb)
shapes.blade("Elbow_L", [(1.3, 4.12, -0.12), (1.38, 3.84, -0.3), (1.34, 3.6, -0.1)], [0.05, 0.17, 0], 0.6, up=(0.3, 0, -1), **rim)
shapes.form("Vambrace_L", cut, [{"at": (1.31, 3.86, 0.08), "size": (0.2, 0.22), "sharp": True}, ((1.38, 3.5, 0.2), 0.24, 0.26),
    {"at": (1.44, 3.06, 0.38), "size": (0.16, 0.18), "sharp": True}], **limb)
shapes.blade("Fin_L", [(1.48, 3.1, 0.2), (1.6, 3.5, 0.02), (1.62, 4.02, -0.3)], [0.05, 0.1, 0], 0.4, up=(0, 0, 1), facets=True)
shapes.form("Fist_L", cut, [((1.45, 3.08, 0.38), 0.14, 0.17), ((1.47, 2.86, 0.46), 0.19, 0.22), ((1.47, 2.62, 0.48), 0.15, 0.19)], **limb)

# --- waist, tassets, legs ---
shapes.form("Hips", cut, [((0, 3.62, 0), 0.44, 0.36), ((0, 3.3, 0), 0.52, 0.4), ((0, 2.95, 0), 0.4, 0.34)], sharp=(1,), **keen)
belt = {"at": (0, 3.52, 0.0), "size": (0.5, 0.42), "sharp": True}
shapes.form("Belt", cut, [belt, {**belt, "at": (0, 3.68, 0.0)}], sharp="all", smooth=1)
shapes.blade("Buckle", [(0, 3.8, 0.42), (0, 3.6, 0.54), (0, 3.38, 0.46)], [0, 0.17, 0], 0.5, up=(0, 0, 1), facets=True)
for i, (y, w) in enumerate(((3.42, 0.32), (3.0, 0.26))):
    shapes.blade("Tasset%d_L" % i, [(0.36, y + 0.1, 0.38), (0.56, y - 0.12, 0.34), (0.66, y - 0.5, 0.36), (0.66, y - 0.78, 0.4)], [w * 0.7, w, w * 0.8, 0.04], 0.3, 0.35, up=(0.75, 0.1, 0.7), **rim)
shapes.form("Thigh_L", cut, [((0.3, 3.15, 0), 0.28, 0.34), ((0.42, 2.5, 0.06), 0.27, 0.3), ((0.48, 1.95, 0.06), 0.19, 0.21)], **limb)
shapes.blade("Knee_L", [(0.48, 2.36, 0.28), (0.5, 1.98, 0.42), (0.5, 1.6, 0.26)], [0.06, 0.21, 0], 0.7, 0.3, up=(0.1, 0, 1), **rim)
shapes.form("Greave_L", cut, [{"at": (0.49, 1.98, 0.05), "size": (0.22, 0.24), "sharp": True}, ((0.52, 1.4, -0.02), 0.27, 0.3), ((0.55, 0.7, 0), 0.17, 0.19),
    {"at": (0.56, 0.32, 0.02), "size": (0.23, 0.26), "sharp": True}], **limb)
shapes.blade("Shin_L", [(0.52, 1.78, 0.28), (0.54, 1.2, 0.34), (0.56, 0.5, 0.3)], [0.1, 0.12, 0.03], 0.6, up=(0, 0, 1), facets=True)
shapes.form("Boot_L", [(0, 1), (0.6, 0.85), (1, 0), (1, -1), (0, -1)], [((0.56, 0.2, -0.24), 0.16, 0.2), ((0.57, 0.24, 0.06), 0.21, 0.24), ((0.6, 0.16, 0.42), 0.21, 0.16),
    ((0.63, 0.08, 0.86), 0.05, 0.06)], sharp=(1, 3), **keen)

# --- cloth: a torn cape from the shoulders, a front cloth between the legs ---
grid = []
for i in range(15):
    a = math.radians(-8 + 196 * i / 14)
    x, z, fold = math.cos(a), -math.sin(a), 0.1 * math.sin(i * 2.2)
    row = []
    for k, (y, wide, deep) in enumerate(((5.36, 0.72, 0.3), (4.9, 0.98, 0.58), (3.6, 1.12, 0.8), (2.2, 1.35, 1.05), (0.7, 1.6, 1.45))):
        torn = 0.55 * (i % 2) + 0.45 * abs(math.sin(i * 1.7)) if k == 4 else 0.12 * (i % 2) * (k == 3)
        row.append((x * (wide + fold * k * 0.6), y + torn, -0.05 + z * (deep + fold * k * 0.6)))
    grid.append(row)
shapes.sheet("Cape", grid, 0.07)
for i, (x, long) in enumerate(((-0.13, 1.9), (0.13, 2.25), (0.0, 2.05))):
    shapes.blade("Cloth%d" % i, [(x, 3.48, 0.42), (x * 1.3, 3.48 - long * 0.5, 0.5), (x * 1.9, 3.48 - long, 0.44)], [0.14, 0.17, 0], 0.16, up=(0, 0, 1), smooth=2, crisp=1)
fur = [(0.75 * math.cos(math.radians(a)), 5.36, -0.02 - 0.36 * math.sin(math.radians(a))) for a in range(0, 181, 15)]
shapes.row("Fur", None, fur, piece="lock", count=19, size=(0.36, 0.3, 0.62), up=(0, 1, -0.2), swell=(1, 1.2, 1), flow=(0, -1, -0.25), lean=10, vary=0.4)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")

# --- the sword, point down in front of the right hand ---
hand = (-1.47, 2.85, 0.48)
x, z = hand[0], hand[2]
shapes.blade("Blade", [(x, 2.45, z), (x, 1.7, z), (x, 0.7, z), (x, -0.02, z)], [0.27, 0.25, 0.2, 0], 0.22, edge=0.35, up=(0, 0, 1), facets=True)
shapes.blade("Fuller", [(x, 2.4, z), (x, 1.6, z), (x, 0.7, z)], [0.05, 0.05, 0], 1.5, up=(0, 0, 1), facets=True)
shapes.blade("Guard_a", [(x, 2.5, z), (x + 0.3, 2.5, z), (x + 0.58, 2.32, z)], [0.12, 0.09, 0], 0.8, up=(0, 0, 1), facets=True)
shapes.blade("Guard_b", [(x, 2.5, z), (x - 0.3, 2.5, z), (x - 0.58, 2.32, z)], [0.12, 0.09, 0], 0.8, up=(0, 0, 1), facets=True)
shapes.form("Grip", cut, [((x, 2.5, z), 0.065), ((x, 3.2, z), 0.055)], sharp="all", smooth=1)
shapes.blade("Pommel", [(x, 3.12, z), (x, 3.27, z), (x, 3.45, z)], [0.05, 0.11, 0], 1, up=(0, 0, 1), facets=True)

grime = {"hollow": 1.6, "colour": "#0b0a12", "amount": 0.85}
worn = {"edge": 1, "colour": "#c9d3e6", "amount": 0.75, "metal": 0.9, "rough": 0.3}
beaten = {"relief": "scratches", "size": 0.3, "depth": 0.01, "vary": 0.6}
steel = [{"colours": ["#2b2f3f", STEEL, "#8089a0"], "along": (0, 1, 0.4), "each": True, "metal": 0.75, "rough": 0.42},
         {"spots": 0.5, "cover": 0.35, "soft": 0.4, "colour": "#3c2f38", "amount": 0.6, "rough": 0.8}, beaten, grime, worn]
trim = [{"colours": ["#4a3420", TRIM, "#e0bd78"], "along": (0, 1, 0.3), "each": True, "metal": 0.7, "rough": 0.55}, grime, {**worn, "colour": "#ffe6b0"}]
rags = [{"colours": ["#12060c", CLOTH, "#5c2030"], "along": (0, 1, 0), "from": 0.4, "to": 5.4},
        {"relief": "strands", "size": 0.12, "depth": 0.01, "vary": 0.7}, grime, {"edge": 0.8, "colour": "#8a4050", "amount": 0.4}]
names = shapes.paint({
    "Torso": steel, "Band?": steel, "Breast_?": steel, "Gorget": trim, "Helm": steel, "Visor": trim, "Face_?": steel, "Browplate_?": trim,
    "Crown*": steel, "Pauldron0_?": [*steel], "Pauldron1_?": steel, "Pauldron2_?": trim, "Spike_?": steel, "Arm_?": {"colour": "#17141f"}, "Neck": {"colour": "#17141f"},
    "Elbow_?": trim, "Vambrace_?": steel, "Fin_?": steel, "Fist_?": steel, "Hips": {"colour": "#17141f"}, "Belt": trim, "Buckle": trim, "Rib": trim,
    "Tasset0_?": steel, "Tasset1_?": trim, "Thigh_?": {"colour": "#1d1925"}, "Knee_?": trim, "Greave_?": steel, "Shin_?": steel, "Boot_?": steel,
    "Cape": rags, "Cloth?": rags, "Fur": [{"colours": ["#1a1720", "#3e3848", "#8d859a"], "along": (0, -1, -0.4), "each": True}, grime],
    "Blade": steel, "Guard_?": trim, "Grip": {"colour": "#2a1820"}, "Pommel": trim,
    "Eye_?": {"colour": LIGHT, "glow": 1}, "Fuller": {"colour": LIGHT, "glow": 0.7},
}, FOLDER + "/knight.png", "Knight", SIZE, shade=0.85, shadow=(0.1, 0.09, 0.2), roughness=0.6, triangles=5500)
# fmt: on
head = ["Helm", "Visor", "Face*", "Browplate*", "Eye*", "Crown*"]
shapes.pose(head, (0, 5.6, 0), turn=(8, -16, 0))
result = shapes.save(names, FOLDER + "/knight.obj")
