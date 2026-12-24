# A young crystal dragon, from nothing to painted

About 33,000 triangles with everything at `detail=52`, 20,000 at `detail=36`. The idea: a cute body
(head 40 percent of the height, huge eyes) with one fierce accent, crystals that grow out of its
back and turn from violet to pink. Three scripts: look with `maya_views` after each one.

## 1. Body, face, sculpting

```python
parts = [
    {"at": (0, 1.25, -0.35), "radius": (0.72, 0.66, 0.8)},  # hips
    {"at": (0, 1.42, 0.45), "radius": (0.66, 0.68, 0.66)},  # chest
    {"path": [(0, 1.7, 0.7), (0, 2.15, 1.0), (0, 2.55, 1.05)], "radii": [0.52, 0.42, 0.42]},
    {"at": (0, 2.95, 1.1), "radius": (0.86, 0.76, 0.8)},  # a big skull
    {"at": (0, 2.66, 1.78), "size": (0.92, 0.5, 0.8), "radius": 0.24, "blend": 0.3},  # muzzle
    {"at": (0, 2.45, 1.62), "size": (0.76, 0.26, 0.8), "radius": 0.12, "blend": 0.12},  # jaw
    {"at": (0.5, 2.62, 1.35), "radius": (0.36, 0.32, 0.34), "mirror": True, "blend": 0.25},
    {"at": (0.24, 2.86, 2.08), "radius": (0.13, 0.1, 0.12), "mirror": True, "blend": 0.12},
    {
        "path": [(0.48, 1.35, 0.7), (0.62, 0.82, 0.85), (0.6, 0.24, 0.78)],  # fore legs
        "radii": [0.36, 0.25, 0.23],
        "mirror": True,
    },
    {
        "path": [(0.52, 1.2, -0.45), (0.78, 0.78, -0.2), (0.7, 0.42, -0.62), (0.7, 0.2, -0.5)],
        "radii": [0.52, 0.4, 0.24, 0.22],
        "mirror": True,
    },  # hind legs: knee, then heel
    {"at": (0.6, 0.17, 0.92), "radius": (0.3, 0.18, 0.36), "mirror": True, "blend": 0.12},
    {"at": (0.7, 0.17, -0.34), "radius": (0.31, 0.18, 0.4), "mirror": True, "blend": 0.12},
    {
        "path": [
            (0, 1.2, -0.9),
            (0, 0.85, -1.6),
            (0.2, 0.62, -2.3),
            (0.62, 0.78, -2.8),
            (0.95, 1.2, -2.95),
        ],
        "radii": [0.5, 0.36, 0.25, 0.16, 0.08],
    },  # tail, with a swing
    {
        "at": (0.42, 3.1, 1.72),
        "radius": (0.3, 0.32, 0.2),
        "cut": True,
        "mirror": True,
        "blend": 0.3,
    },
    {"at": (0.22, 2.86, 2.22), "radius": 0.055, "cut": True, "mirror": True, "blend": 0.05},
]
body = shapes.skin("Body", parts, blend=0.4, detail=52)
mouth = [(0.0, 2.56, 2.22), (0.3, 2.55, 2.1), (0.47, 2.56, 1.75), (0.6, 2.7, 1.42)]
shapes.stroke(body, mouth, 0.1, -0.07, mirror=True)
brow = [(0.16, 3.36, 1.78), (0.42, 3.5, 1.68), (0.72, 3.36, 1.4)]
shapes.stroke(body, brow, 0.2, 0.07, pinch=0, mirror=True)
for y, z in ((2.02, 1.4), (1.8, 1.3), (1.56, 1.2), (1.32, 1.15), (1.08, 1.05), (0.88, 0.8)):
    plate = [(-0.33, y + 0.04, z - 0.12), (0, y - 0.03, z), (0.33, y + 0.04, z - 0.12)]
    shapes.stroke(body, plate, 0.1, -0.05, pinch=0.2)
for dx in (-0.11, 0.11):  # toes
    shapes.stroke(body, [(0.6 + dx, 0.3, 1.18), (0.6 + dx, 0.05, 1.3)], 0.07, -0.05, mirror=True)
    shapes.stroke(body, [(0.7 + dx, 0.3, -0.04), (0.7 + dx, 0.05, 0.08)], 0.07, -0.05, mirror=True)
shapes.eye(
    "Eye",
    (0.4, 3.05, 1.5),
    0.31,
    colour="#39e6ff",
    look=(0.28, 0.02, 1),
    iris=0.7,
    pupil=0.6,
    slit=0.55,
    lid=0.24,
    mood=14,
    mirror=True,
)
result = body
```

## 2. What grows on it

```python
horn = [(0.42, 3.5, 0.95), (0.62, 3.95, 0.72), (0.74, 4.3, 0.25), (0.66, 4.45, -0.2)]
shapes.tube("Horn_L", horn, [0.2, 0.16, 0.1, 0.02], sides=14, ends="point", rings=7, depth=0.2)
shapes.mirror("Horn_L", "Horn_R")
cheek = [(0.78, 2.72, 0.95), (1.08, 2.74, 0.7), (1.25, 2.86, 0.42)]
shapes.tube("Cheek_horn_L", cheek, [0.11, 0.08, 0.015], sides=10, ends="point", rings=3)
shapes.mirror("Cheek_horn_L", "Cheek_horn_R")

spine = [
    (0, 3.75, 0.9),
    (0, 3.4, 0.35),
    (0, 2.6, 0.45),
    (0, 2.05, 0),
    (0, 1.95, -0.6),
    (0, 1.55, -1.2),
    (0, 1.1, -1.8),
    (0.3, 0.86, -2.4),
]
shapes.row(
    "Crystals",
    "Body",
    spine,
    piece="crystal",
    count=11,
    size=(0.3, 0.62, 0.3),
    swell=(0.75, 1, 1.05, 1.1, 0.8, 0.5),
    lean=28,
)
shapes.cover(
    "Tail_crystals",
    "Body",
    (0.95, 1.2, -2.95),
    0.3,
    piece="crystal",
    gap=0.11,
    size=(0.2, 0.62, 0.2),
    along=(0.4, 1, -0.2),
    lean=-50,
    vary=0.5,
)
shapes.cover(
    "Scales",
    "Body",
    (0, 1.9, -0.6),
    (0.85, 0.7, 1.5),
    piece="scale",
    gap=0.17,
    size=(0.2, 0.2, 0.24),
    along=(0, -0.2, -1),
    lean=6,
)

wrist, shoulder = (1.5, 2.75, -0.35), (0.42, 1.95, -0.05)
fingers = [
    [wrist, (2.1, 3.3, -0.55), (2.75, 3.55, -0.95), (3.2, 3.45, -1.4)],
    [wrist, (2.2, 2.85, -0.8), (2.75, 2.65, -1.2), (3.0, 2.3, -1.6)],
    [wrist, (1.95, 2.3, -0.8), (2.2, 1.85, -1.15), (2.25, 1.45, -1.45)],
    [wrist, (1.05, 2.3, -0.5), (0.7, 1.95, -0.7), (0.5, 1.6, -0.95)],  # the last at the body
]
wing = [shapes.wing("Wing_skin_L", fingers, scallop=0.3, belly=0.12, thickness=0.05)]
wing.append(shapes.tube("Wing_arm_L", [shoulder, (0.95, 2.45, 0.05), wrist], [0.17, 0.13, 0.12]))
for i, finger in enumerate(fingers[:3]):
    wing.append(
        shapes.tube("Wing_finger%d_L" % i, finger, [0.1, 0.07, 0.05, 0.02], sides=8, ends="point")
    )
wing.append(
    shapes.tube(
        "Wing_claw_L",
        [wrist, (1.6, 3.0, -0.2), (1.78, 3.12, 0.05)],
        [0.09, 0.06, 0.01],
        sides=8,
        ends="point",
    )
)
for name in wing:
    shapes.mirror(name, name[:-1] + "R")
for i, (side, x, dx, z) in enumerate(
    (side, x, dx, z)
    for side in (1, -1)
    for x, z in ((0.6, 1.22), (0.7, 0.02))
    for dx in (-0.19, 0, 0.19)
):
    shapes.tube(
        "Claw_%d" % i,
        [(0, 0, 0), (0, 0.03, 0.1), (0, -0.06, 0.2)],
        [0.075, 0.06, 0.012],
        sides=8,
        smooth=2,
        ends="point",
        at=(side * (x + dx), 0.13, z),
    )
```

## 3. Colour, then one object for each part that moves

`FOLDER` is the project folder, as a whole path. The dark line of the mouth follows the crease.

```python
mouth = [(0.0, 2.56, 2.22), (0.3, 2.55, 2.1), (0.47, 2.56, 1.75), (0.6, 2.7, 1.42)]
mouth = shapes.stroke("Body", mouth, 0.06, -0.01, mirror=True)
belly = [
    (0, 2.4, 1.9),
    (0, 2.2, 1.55),
    (0, 1.8, 1.3),
    (0, 1.3, 1.15),
    (0, 0.85, 0.7),
    (0, 0.65, -0.3),
]
tail = [(0, 0.85, -1.6), (0.2, 0.62, -2.3), (0.95, 1.2, -2.95)]
base = {"colours": ["#2a1a6b", "#4b2fb0", "#3f7df0", "#5fd0ff"], "along": (0, 1, 0.25)}
horn = {"colours": ["#3b2a6e", "#c9a7ff", "#fff4d6"], "along": (0.2, 1, -0.5)}
dark = {"colour": "#1b1248", "mirror": True, "soft": 0.8}
shapes.paint(
    {
        "Body": [
            base,
            {**dark, "at": (0.7, 0.1, -0.4), "radius": (0.7, 0.55, 0.7)},  # feet
            {**dark, "at": (0.6, 0.1, 0.8), "radius": (0.6, 0.55, 0.6)},
            {"colours": ["#ffd9a8", "#fff0c8"], "path": belly, "radius": 0.46, "soft": 0.2},
            {"colour": "#8df5ff", "facing": (0, 1, 0), "spots": 0.2, "cover": 0.24, "amount": 0.7},
            {
                "colour": "#ff7ab8",
                "at": (0.72, 2.66, 1.55),
                "radius": 0.24,
                "mirror": True,
                "soft": 0.9,
                "amount": 0.7,
            },  # cheeks
            {"colour": "#b06bff", "path": tail, "radius": 0.7, "soft": 0.9, "amount": 0.6},
            {"colour": "#54246b", "path": mouth, "radius": 0.05, "mirror": True},
            {"colour": "#54246b", "at": (0.22, 2.86, 2.2), "radius": 0.075, "mirror": True},
        ],
        "Eye_iris*": {"colours": ["#a6fff4", "#25d0f5", "#0a4fb8"]},
        "Eye_white*": {"colour": "#f4f4ff"},
        "Eye_pupil*": {"colour": "#080510"},
        "Eye_shine*": {"colour": "#ffffff"},
        "Eye_lid*": {"colours": ["#3f7df0", "#4b2fb0"]},
        "Horn_*": horn,
        "Cheek_horn_*": {"colours": ["#c9a7ff", "#fff4d6"], "along": (0, 0.3, -1)},
        "Claw_*": {"colours": ["#fff4d6", "#c9a7ff"]},
        "Scales": {"colours": ["#3f7df0", "#5fd0ff", "#a8f6ff"]},
        "*rystals": {"colours": ["#7a3cff", "#ff6bd6", "#fff0ff"]},
        "Wing_skin_*": {
            "colours": ["#ff6bd6", "#8a3cff", "#2a1a6b"],
            "along": (1, 0.1, -0.2),
            "from": 0.4,
            "to": 3.2,
            "mirror": True,
        },
        "Wing_arm*": base,
        "Wing_finger*": {"colours": ["#4b2fb0", "#5fd0ff"]},
        "Wing_claw*": horn,
    },
    FOLDER + "/textures/dragon.png",
    material_name="Dragon",
)

wings = [shapes.join("Wing_" + s, cmds.ls("Wing_*_" + s, type="transform")) for s in "LR"]
for wing, x in zip(wings, (0.42, -0.42)):
    cmds.xform(wing, worldSpace=True, pivots=(x, 1.95, -0.05))
eyes = cmds.ls("Eye_*", type="transform")
rest = cmds.ls("*orn_?", "Claw_*", "*rystals", "Scales", type="transform")
whole = [shapes.join("Details", rest), "Body", *wings, *eyes]
shapes.save(whole, FOLDER + "/media/dragon.obj")
result = shapes.finish(whole, group="Dragon")
```

## What to change for another creature

Keep the order and the kinds of layers; change the proportions, the piece that grows on it and the
palette. A wolf: longer muzzle box, `tuft` on cheeks, chest and tail with `lean` 20 to 35, ears as
bent plates. A fish: `sheet` fins with a scalloped edge, `scale` all over with a small gap. A
golem: boxes in the skin with `blend` .08, `crystal` or moss pieces in the gaps, `glow` in the
cracks along strokes. A bird: `feather` in three rows of `row` with growing `size` for each wing.
