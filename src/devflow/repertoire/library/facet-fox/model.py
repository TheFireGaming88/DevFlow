"""A fox on a rock in the low poly style; 4 units tall with its rock, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: few large facets that follow the form, one flat colour each, light from
the angle of the facet alone, clean silhouette. No texture detail, no small parts.
"""

shapes.begin("Fox")  # takes away what the last run of this script left
ORANGE, DARK, CREAM = "#f07a2a", "#7a2c22", "#ffeeda"

# fmt: off
five = [(0, 1), (0.9, 0.35), (0.62, -0.8), (0, -0.95)]
flat = {"sharp": "all", "smooth": 0}
shapes.form("Torso", five, [((0, 2.5, -1.3), 0.3, 0.34), ((0, 2.55, -0.9), 0.5, 0.5), ((0, 2.45, -0.2), 0.42, 0.44),
    ((0, 2.55, 0.5), 0.56, 0.62), ((0, 2.75, 0.95), 0.4, 0.5)], **flat)
shapes.form("Neck", five, [((0, 2.65, 0.6), 0.5, 0.58), ((0, 3.1, 0.98), 0.38, 0.42), ((0, 3.42, 1.12), 0.3, 0.32)], up=(0, 0.2, -1), **flat)
shapes.form("Head", five, [((0, 3.52, 0.85), 0.3, 0.26), ((0, 3.62, 1.2), 0.46, 0.38), ((0, 3.52, 1.55), 0.4, 0.32),
    ((0, 3.4, 1.85), 0.19, 0.17), ((0, 3.34, 2.25), 0.1, 0.09)], **flat)
shapes.form("Nose", five, [((0, 3.36, 2.2), 0.07, 0.07), ((0, 3.37, 2.33), 0.06, 0.05)], **flat)
shapes.blade("Ear_L", [(0.28, 3.84, 1.1), (0.4, 4.1, 1.04), (0.48, 4.5, 0.92)], [0.18, 0.15, 0], 0.5, up=(0.3, 0, 1), facets=True, smooth=0)
shapes.blade("Cheek_L", [(0.3, 3.5, 1.5), (0.5, 3.42, 1.2), (0.66, 3.26, 0.86)], [0.12, 0.17, 0], 0.5, up=(1, 0, 0.3), facets=True, smooth=0)
shapes.form("Eye_L", [(0, 1), (1, 0), (0, -1)], [((0.24, 3.56, 1.74), 0), ((0.31, 3.6, 1.62), 0.05, 0.05), ((0.38, 3.66, 1.5), 0)], up=(-0.2, 1, 0.2), **flat)
for i, (x, y, long) in enumerate(((0, 0, 1.0), (0.22, 0.1, 0.8), (-0.22, 0.1, 0.8))):
    shapes.blade("Bib%d" % i, [(x * 0.6, 3.15 + y, 1.3), (x, 2.75 + y, 1.42), (x * 1.1, 2.75 + y - long * 0.65, 1.22)],
        [0.14, 0.2, 0], 0.6, up=(0, 0, 1), facets=True, smooth=0)
three = [(0, 1), (0.9, 0), (0, -1)]
for end, path in (("Fore", [((0.3, 2.5, 0.7), 0.22, 0.3), ((0.34, 1.9, 0.72), 0.13, 0.17), ((0.34, 1.4, 0.66), 0.09, 0.11), ((0.34, 1.05, 0.72), 0.1, 0.13)]),
                  ("Hind", [((0.3, 2.5, -0.85), 0.26, 0.42), ((0.38, 1.95, -0.7), 0.18, 0.26), ((0.38, 1.55, -1.1), 0.09, 0.12), ((0.38, 1.05, -1.0), 0.1, 0.13)])):
    shapes.form(end + "_L", three, path, up=(0, 0, 1), **flat)
    x, y, z = path[-1][0]
    shapes.form(f"Paw{end}_L", five, [((x, y + 0.02, z - 0.08), 0.1, 0.08), ((x, y + 0.0, z + 0.12), 0.14, 0.1), ((x, y - 0.03, z + 0.28), 0.09, 0.06)], **flat)
shapes.form("Tail", five, [((0, 2.6, -1.2), 0.14), ((0.1, 2.75, -1.7), 0.3, 0.32), ((0.3, 3.1, -2.2), 0.42, 0.44), ((0.55, 3.7, -2.5), 0.36, 0.38)], **flat)
shapes.form("Tip", five, [((0.53, 3.64, -2.49), 0.33, 0.35), ((0.56, 3.72, -2.5), 0.42, 0.44), ((0.72, 4.15, -2.5), 0.24, 0.24), ((0.8, 4.6, -2.3), 0)], **flat)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")
dice = shapes.random.Random(4)


def stone(name, at, size, seed):
    """A rock: the corners of a ball, thrown about, in large facets."""
    points, faces = shapes.ball_mesh(size, 1)
    dice.seed(seed)
    points = [tuple(c * (1 + dice.uniform(-0.16, 0.16)) for c in p) for p in points]
    shapes.make(name, ([shapes._add(at, p) for p in points], faces), soft=0)


stone("Rock_a", (0, 0.35, -0.1), (1.35, 0.78, 1.75), 5)
stone("Rock_b", (1.25, 0.1, 0.9), (0.6, 0.42, 0.55), 8)
stone("Rock_c", (-1.2, 0.05, -1.1), (0.75, 0.5, 0.6), 12)
for i in range(26):
    a, r = i * 2.4, 1.5 + 0.8 * dice.random()
    x, z, tall = r * math.cos(a), r * 1.15 * math.sin(a), 0.35 + 0.35 * dice.random()
    rows = [[(x * lean + w * p, y, z * lean + w * q) for p, q in ((1, 0), (-0.5, 0.87), (-0.5, -0.87))] for lean, y, w in ((1, -0.02, 0.06), (1.05, tall * 0.6, 0.05))]
    shapes.make("Grass%02d" % i, shapes.loft_mesh([*rows, [(x * 1.16, tall, z * 1.16)]]), soft=0)  # ten triangles a blade
shapes.make("Ground", shapes.lathe_mesh([(0, -0.35), (1.7, -0.3), (2.7, -0.02), (2.5, 0.05), (0, 0.05)], 14), soft=0)
# fmt: on
fur = [{"colours": ["#c9501f", ORANGE, "#ffa24a"], "along": (0, 1, 0.2)}]
names = shapes.tint(
    {
        "Torso": fur, "Neck": fur, "Head": [*fur, {"colour": CREAM, "at": (0, 3.2, 2.0), "radius": (0.6, 0.18, 0.7), "soft": 0.1}],
        "Cheek_?": {"colour": CREAM}, "Bib*": {"tints": [CREAM, "#fff8ee"]}, "Nose": {"colour": "#2a1820"}, "Eye_?": {"colour": "#2a1820"},
        "Ear_?": {"colour": DARK}, "Fore_?": [{"colour": ORANGE}], "Hind_?": [{"colour": ORANGE}], "Paw*": {"colour": DARK},
        "Tail": fur, "Tip": {"colour": CREAM}, "Rock*": {"tints": ["#8a93a8", "#7b849b", "#98a1b4"]},
        "Grass*": {"tints": ["#5fae4c", "#79c257", "#4a9a4a"]}, "Ground": {"colour": "#6db653"},
    },
    FOLDER + "/fox.png", "Fox", shade=0.5, fall=0.12, faces=True,
)  # fmt: skip
result = shapes.save(names, FOLDER + "/fox.obj")
