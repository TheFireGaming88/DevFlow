"""An axe of a sunken forge on its stump, in the hand painted style; 5.6 units tall.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: few thick forms with exaggerated bends, everything else in the paint:
big gradients, drawn cracks and chips with a light edge below each dark line, warm light above
and violet in the shadows, no shine from the material itself.
"""

shapes.begin("Axe")  # takes away what the last run of this script left
SIZE = 1536

# fmt: off
chunk = {"smooth": 2, "crisp": 2}
cut = [(0, 1), (0.62, 0.78), (1, 0), (0.62, -0.78), (0, -1)]
# --- the axe leans in the stump: haft along y, blades to +x and -x ---
shapes.form("Haft", cut, [((0.0, 1.0, 0), 0.13, 0.15), ((0.08, 2.0, 0), 0.12, 0.14), ((-0.06, 3.2, 0), 0.13, 0.15), ((0.0, 4.6, 0), 0.15, 0.17),
    ((0, 5.05, 0), 0.12, 0.14)], sharp=(1, 2, 3), up=(0, 0, 1), **chunk)
shapes.form("Socket", cut, [{"at": (0, 3.75, 0), "size": (0.22, 0.25), "sharp": True}, ((0, 4.25, 0), 0.31, 0.34), ((0, 4.6, 0), 0.31, 0.34),
    {"at": (0, 5.0, 0), "size": (0.21, 0.24), "sharp": True}], sharp=(1, 2, 3), up=(0, 0, 1), **chunk)


def head(name, side, wide, up, down):
    """One blade: a drawn outline, thick at the socket and thin at the edge."""
    outline = [(0.15, 0.32), (0.55, 0.36), (0.95, 0.62), (1.3, up), (1.62, up * 0.55), (1.74, 0.05), (1.6, -down * 0.55), (1.22, -down),
               (0.98, -0.6), (0.62, -0.42), (0.15, -0.34)]
    points, faces = [], []
    for z in (1, -1):
        for x, y in outline:
            thick = 0.24 * max(0.0, 1 - (x - 0.1) / 1.62) ** 0.8 + 0.012
            points.append((side * x * wide, 4.4 + y, z * thick))
    n = len(outline)
    for i in range(n - 1):
        faces.append([i, n + i, n + i + 1, i + 1])
    faces.append([n - 1, 2 * n - 1, n, 0])
    mids = []
    for z in (1, -1):  # a ridge line that keeps the cheek of the blade full
        row = [(0.15, 0), (0.75, 0.02), (1.25, 0.03)]
        mids.append(len(points))
        for x, y in row:
            points.append((side * x * wide, 4.4 + y, z * (0.27 * max(0.0, 1 - (x - 0.1) / 1.6) ** 0.7 + 0.03)))
    for z, m in ((0, mids[0]), (1, mids[1])):
        o = z * n
        loop = [([0, 1], [0, 1]), ([1, 2], [1, 1]), ([2, 3], [1, 2]), ([3, 4], [2, 2]), ([4, 5], [2, 2]), ([5, 6], [2, 2]), ([6, 7], [2, 2]),
                ([7, 8], [2, 1]), ([8, 9], [1, 1]), ([9, 10], [1, 0]), ([10, 0], [0, 0])]
        for (a, b), (c, d) in loop:
            face = [o + a, o + b, m + d] + ([m + c] if c != d else [])
            faces.append(face[::-1] if z else face)
    if side > 0:
        faces = [f[::-1] for f in faces]
    shapes.make(name, (points, faces), soft=28)


head("Blade_a", 1, 1.12, 1.25, 1.35)
head("Blade_b", -1, 0.72, 0.8, 0.86)
shapes.blade("Crest", [(0, 4.95, 0), (0.05, 5.35, 0), (0, 5.85, 0)], [0.2, 0.16, 0], 0.9, up=(0, 0, 1), facets=True)
for i, (y, w) in enumerate(((3.62, 0.24), (3.28, 0.2))):
    shapes.form("Ring%d" % i, cut, [{"at": (-0.02, y - 0.1, 0), "size": w, "sharp": True}, ((-0.02, y, 0), w * 1.12), {"at": (-0.02, y + 0.1, 0), "size": w, "sharp": True}],
        sharp=(), up=(0, 0, 1), **chunk)
wrap = [(0.155 * math.cos(a * 0.7), 1.75 + a * 0.042, 0.175 * math.sin(a * 0.7)) for a in range(30)]
shapes.form("Wrap", cut, [((x + 0.04, y, z), 0.05, 0.09) for x, y, z in wrap], smooth=1, up=(0, 1, 0))
shapes.blade("Rune_a", [(0.32, 4.42, 0.3), (0.75, 4.46, 0.255), (1.15, 4.42, 0.16)], [0, 0.1, 0], 0.5, up=(0.1, 0, 1), facets=True)
shapes.blade("Rune_b", [(0.62, 4.75, 0.2), (0.74, 4.46, 0.27), (0.62, 4.14, 0.2)], [0, 0.07, 0], 0.5, up=(0.1, 0, 1), facets=True)
gem = [((0, 4.42, 0.3), 0), ((0, 4.42, 0.4), 0.17, 0.2), ((0, 4.42, 0.5), 0.09, 0.11)]
shapes.form("Gem", cut, gem, sharp="all", smooth=1, up=(0, 1, 0))
for name in ("Rune_a", "Rune_b", "Gem"):
    points, faces = shapes._read(name)
    shapes.make(name + "2", ([(x, y, -z) for x, y, z in points], [f[::-1] for f in faces]), soft=30)

# --- the stump: thick roots, a split top, two mushrooms, a scrap of moss ---
stump = [(math.sin(a * math.pi / 8) * (1 + 0.12 * (a % 2)), math.cos(a * math.pi / 8) * (1 + 0.12 * (a % 2))) for a in range(16)]
shapes.form("Stump", stump, [{"at": (0, -0.05, 0), "size": (1.5, 1.4), "sharp": True}, ((0.02, 0.3, 0), 1.16, 1.1), ((0, 0.8, 0), 0.98, 0.95),
    {"at": (0, 1.28, 0), "size": (1.06, 1.02), "sharp": True}], sharp=(), smooth=2, crisp=1, whole=True)
for i in range(6):
    a = i * 1.05 + 0.3
    x, z, r = math.cos(a), math.sin(a), 1.75 + 0.35 * math.sin(i * 2.1)
    shapes.form("Root%d" % i, cut, [((x * 0.75, 0.55, z * 0.75), 0.24, 0.34), ((x * 1.2, 0.22, z * 1.2), 0.24, 0.26), ((x * r, 0.02, z * r), 0.05, 0.07)], sharp=(1, 2, 3), **chunk)
for i, (x, z, h, r) in enumerate(((1.35, 0.95, 0.55, 0.3), (1.62, 0.55, 0.36, 0.2), (-1.3, 1.05, 0.42, 0.24))):
    shapes.form("Stem%d" % i, cut, [((x, 0, z), r * 0.42), ((x + 0.03, h, z), r * 0.3)], up=(0, 0, 1), **chunk)
    shapes.make("Hat%d" % i, shapes.lathe_mesh([(0, h + r * 0.95), (r * 0.7, h + r * 0.7), (r * 1.15, h + r * 0.1), (r * 1.05, h - r * 0.08), (r * 0.3, h + r * 0.12), (0, h + r * 0.14)][::-1], 18, 2), at=(x + 0.03, 0, z), soft=60)
# fmt: on

steel = [
    {"colours": ["#3b3a63", "#5f79a8", "#a9cbd8", "#f0f7e8"], "along": "x", "from": 0.2, "to": 1.9},
    {"spots": 0.5, "cover": 0.4, "soft": 0.6, "colour": "#7a6aa8", "amount": 0.45},
]
left = [{**steel[0], "from": 0.2, "to": 1.2, "along": (-1, 0, 0)}, *steel[1:]]
dark, pale = "#26203f", "#f7f3d8"


def crack(*lines):
    """A drawn crack: the dark line and, just under it, the light on its lower lip."""
    low = [[(x + 0.012, y - 0.03, z) for x, y, z in line] for line in lines]
    return [
        {"strokes": low, "radius": 0.022, "colour": pale, "soft": 0.4, "amount": 0.8},
        {"strokes": lines, "radius": 0.026, "colour": dark, "soft": 0.3},
    ]


cuts = [
    [(1.75, 5.0, 0.05), (1.5, 4.85, 0.1), (1.42, 4.7, 0.12), (1.2, 4.66, 0.15)],
    [(1.85, 4.0, 0.03), (1.6, 3.95, 0.08), (1.5, 3.8, 0.1)],
    [(1.35, 5.4, 0.04), (1.25, 5.15, 0.1), (1.1, 5.05, 0.12)],
]
edge = [(1.42, 5.55, 0), (1.8, 5.08, 0), (1.95, 4.45, 0), (1.8, 3.7, 0), (1.36, 3.08, 0)]
bright = {"path": edge, "radius": 0.24, "soft": 0.45, "colour": "#fff8dc", "amount": 0.9}
rim = {"edge": 1.3, "colour": "#fff0c4", "amount": 0.8}
gold = [{"colours": ["#6a2f4a", "#c8702e", "#f6c04c", "#fff1a8"], "along": (0, 1, 0.3), "each": True}, rim]
wood = [
    {"colours": ["#40244a", "#7a4038", "#b8743e", "#e0a860"], "along": (0, 1, 0.2)},
    {"stripes": 0.2, "along": (1, 0.05, 0.6), "wave": 0.9, "cover": 0.3, "soft": 0.5, "colour": "#4a2540", "amount": 0.55},
    rim,
]
names = shapes.paint(
    {
        "Blade_a": [*steel, bright, *crack(*cuts), rim], "Blade_b": [*left, rim], "Socket": [{"colours": ["#2c2550", "#56608f", "#93a8c0"]}, rim],
        "Haft": wood, "Ring?": gold, "Crest": gold, "Wrap": [{"colours": ["#6a2a4a", "#c0504a", "#f09a6a"], "along": (0.3, 1, 0.6), "each": False}, rim],
        "Rune*": {"colour": "#7dffd0", "glow": 0.8}, "Gem*": [{"colours": ["#0c8a8a", "#4fffd0", "#eafff0"], "glow": 0.5}],
        "Stump": [*wood, {"colours": ["#e8c088", "#c08a54"], "facing": (0, 1, 0), "amount": 0.9},
                  {"edge": 1, "colour": "#fff0c4", "amount": 0.7}],
        "Root*": wood, "Stem?": {"colours": ["#c9a0b0", "#fff0dc"]},
        "Hat?": [{"colours": ["#7a1f4a", "#e0483a", "#ff9a5a"]}, {"spots": 0.16, "cover": 0.2, "soft": 0.1, "colour": "#fff0dc"}, rim],
    },
    FOLDER + "/axe.png", "Axe", SIZE, shade=0.9, shadow=(0.3, 0.14, 0.42), roughness=0.95,
)  # fmt: skip
axe = ["Haft", "Socket", "Blade_?", "Crest", "Ring?", "Wrap", "Rune*", "Gem*"]
shapes.pose(axe, (0, 1.2, 0), turn=(-6, 0, -13))
result = shapes.save(names, FOLDER + "/axe.obj")
