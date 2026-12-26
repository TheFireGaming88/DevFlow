"""Two koi that circle a column of water, in the block built style; 9 units tall.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: nothing but flat blocks, laid in rows that overlap like shingles, one
family of colour with a small difference from brick to brick, one trim, light painted in by
height. ``shapes.tint`` gives every block its colour, so the whole model has one tiny texture.
"""

shapes.begin("Koi")  # takes away what the last run of this script left
TURNS, RADIUS, TALL = 1.35, 2.7, 9.0
RED, WHITE, GOLD, WATER = ["#c8242c", "#d8402f", "#b01c30"], "#f6ede2", "#f2b134", "#3aa4d8"

# fmt: off


def way(t, start):
    """The path of a fish: up and around the column, closer at the top."""
    a = math.radians(start) + t * TURNS * 2 * math.pi
    r = RADIUS * (1 - 0.3 * t) + 0.25 * math.sin(t * 9)
    return (r * math.cos(a), 2.1 + t * (TALL - 3.0), -r * math.sin(a))


def koi(name, start, size=1.0):
    girth = [(0.0, 0.2), (0.05, 0.34), (0.14, 0.62), (0.28, 0.8), (0.45, 0.78), (0.62, 0.6), (0.78, 0.38), (0.9, 0.22),
             (1.0, 0.16)]  # tail to head is t from 0 to 0.62 of the path; the fish swims up
    body = [(way(0.62 * (1 - t), start), w * 0.78 * size, w * size) for t, w in reversed(girth)]
    shapes.bricks(name + "_scales", body, (0.31 * size, 0.09, 0.38 * size), lap=1.45, tilt=13, vary=0.35, seed=start)
    head, back = way(0.62, start), way(0.55, start)
    go = shapes._unit(shapes._sub(head, back))
    side = shapes._unit(shapes._cross((0, 1, 0), go))
    up = shapes._cross(go, side)

    def at(x, y, z):
        return tuple(h + (x * s + y * u + z * g) * size for h, s, u, g in zip(head, side, up, go))

    frame = {"up": up}
    face = [(0, 1), (0.7, 0.8), (1, 0), (0.75, -0.8), (0, -1)]
    shapes.form(name + "_head", face, [(at(0, 0, -0.62), 0.6 * size, 0.76 * size),
        (at(0, 0.0, -0.1), 0.5 * size, 0.6 * size), (at(0, -0.06, 0.34), 0.34 * size, 0.36 * size),
        {"at": at(0, -0.08, 0.56), "size": (0.22 * size, 0.2 * size), "sharp": True}],
        sharp="all", smooth=1, crisp=1, **frame)
    for s in (-1, 1):
        eye = [((s * 0.47, 0.12, 0.02), 0.13), ((s * 0.52, 0.12, 0.02), 0.13)]
        shapes.form("%s_eye%d" % (name, s), [(0, 1), (0.7, 0.7), (1, 0), (0.7, -0.7), (0, -1)],
            [(at(*p), r * size) for p, r in eye], sharp="all", smooth=1, up=up)
        shapes.blade("%s_whisker%d" % (name, s), [at(s * 0.2, -0.2, 0.45), at(s * 0.5, -0.5, 0.6),
            at(s * 0.75, -0.85, 0.35), at(s * 0.7, -1.1, 0.0)], [0.045 * size, 0.04 * size, 0.03 * size, 0], 0.8)
        fin = shapes._unit(tuple(s * a * 0.9 - b * 0.25 - c * 0.6 for a, b, c in zip(side, up, go)))
        shapes.fan("%s_fin%d" % (name, s), at(s * 0.5, -0.25, -0.85), fin, tuple(-c for c in go), 1.75 * size, 80, 11,
            (0.15 * size, 0.06), split=3, sweep=0.35 * s, seed=start + s)
    for n, (t, long, spread) in enumerate(((0.36, 1.1, 60), (0.3, 1.25, 60), (0.24, 0.95, 60))):  # the fin on the back
        p, q = way(t, start), way(t + 0.02, start)
        g = shapes._unit(shapes._sub(q, p))
        u = shapes._cross(g, shapes._unit(shapes._cross((0, 1, 0), g)))
        root = tuple(a + b * 0.62 * size for a, b in zip(p, u))
        lean = shapes._unit(tuple(a - b * 0.75 for a, b in zip(u, g)))
        shapes.fan("%s_back%d" % (name, n), root, lean, tuple(-c for c in g), long * size, spread, 7,
            (0.12 * size, 0.05), split=2, seed=start + n)
    p, q = way(0.0, start), way(0.03, start)
    g = shapes._unit(shapes._sub(p, q))
    for n, (turn, long) in enumerate(((0.75, 2.4), (-0.75, 2.4), (0.0, 1.8))):  # the veil of the tail
        lean = shapes._unit((g[0], g[1] + turn, g[2]))
        shapes.fan("%s_tail%d" % (name, n), p, lean, (0, 1, 0) if turn else side, long * size, 66, 11, (0.185 * size, 0.06),
            split=3, sweep=0.3 + 0.2 * n, seed=start + 7 * n)


koi("KoiA", 0, 1.0)
koi("KoiB", 180, 0.94)

# The column of water: rows of tiles that rise, with foam, on a stone basin.
column = [((0, 0.4, 0), 1.25), ((0, 1.6, 0), 0.92), ((0, 4.6, 0), 0.72), ((0, 7.4, 0), 0.86), ((0, 8.6, 0), 1.3), ((0, 9.1, 0), 1.75)]
shapes.bricks("Water", column, (0.34, 0.12, 0.45), lap=1.2, tilt=-10, vary=0.6, seed=5)
shapes.make("Core", shapes.lathe_mesh([(0, 0.2), (0.95, 0.4), (0.55, 4.6), (0.95, 8.8), (0, 8.9)], 10), soft=20)  # no light through the gaps
dice = shapes.random.Random(3)
drops, stones = [], []
for i in range(40):
    a, t = dice.uniform(0, 6.283), dice.random() ** 0.6
    r = 1.0 + 1.1 * dice.random() + (1.4 * t if t > 0.8 else 0)
    s = dice.choice((0.07, 0.1, 0.16))
    drops.append(shapes._block((r * math.cos(a), 0.6 + t * 8.8, r * math.sin(a)),
        ((math.cos(a), 0, math.sin(a)), (0, 1, 0), (-math.sin(a), 0, math.cos(a))), (s, s, s)))
for ring, (r, y, h, n) in enumerate(((3.9, 0.12, 0.34, 26), (3.45, 0.34, 0.4, 22), (3.0, 0.5, 0.3, 18))):
    for i in range(n):
        a = (i + 0.5 * (ring % 2)) / n * 2 * math.pi
        w = 2 * math.pi * r / n * 0.97
        stones.append(shapes._block((r * math.cos(a), y + dice.uniform(-0.04, 0.05), r * math.sin(a)),
            ((-math.sin(a), 0, math.cos(a)), (0, 1, 0), (math.cos(a), 0, math.sin(a))), (w, h, 0.62)))
shapes.make("Drops", shapes._join(drops), soft=20)
shapes.make("Stones", shapes._join(stones), soft=20)
shapes.make("Pool", shapes.lathe_mesh([(0, 0.0), (2.9, 0.0), (2.9, 0.46), (0, 0.46)], 24), soft=20)
# fmt: on

patches = {"spots": 0.95, "cover": 0.52, "soft": 0.05, "seed": 11}
fins = [
    {"tints": ["#f4d9c4", "#ffe9d6", "#f2c9b4"], "vary": 0.3},
    {"tints": RED, "spots": 0.7, "cover": 0.5, "soft": 0.05, "seed": 4, "amount": 0.9},
]
fish = [{"tints": [WHITE, "#efe0d0", "#fffaf2"]}, {"tints": RED, **patches}]
fish += [
    {"colour": GOLD, "spots": 0.4, "cover": 0.09, "soft": 0.02, "seed": 9},
    {"colour": "#2b1d2c", "spots": 0.8, "cover": 0.16, "soft": 0.02, "seed": 21},
]
names = shapes.tint(
    {
        "*_scales": fish,
        "*_head": {"tints": ["#d8402f"]},
        "*_eye*": {"colour": "#17121c"},
        "*_whisker*": {"colour": GOLD},
        "*_fin*": fins,
        "*_back*": fins,
        "*_tail*": fins,
        "Water": [{"tints": [WATER, "#2f8fd0", "#58bfe8", "#8fdcf4"]},
                  {"colour": "#e8fbff", "at": (0, 9.1, 0), "radius": (2.4, 0.9, 2.4), "soft": 0.5}],
        "Core": {"colour": "#1d6fb8"},
        "Drops": {"tints": ["#e8fbff", "#8fdcf4", "#58bfe8"]},
        "Stones": {"tints": ["#8b93a8", "#9aa3b8", "#7d8599", "#aab2c6"]},
        "Pool": {"colour": "#2f8fd0"},
    },
    FOLDER + "/koi.png",
    "Koi",
    shade=0.75,
)  # fmt: skip
result = shapes.save(names, FOLDER + "/koi.obj")
