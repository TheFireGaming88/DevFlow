# A storm ram: a mount in the modern style, from nothing to its pose

7,700 triangles, two scripts. The idea: a ram in golden armour whose wool is made of blades, with
lightning in its eyes and crest. Look with `maya_views` after each script. Copy the way it is
built, not its shape: every body part is a `form` with planes, everything that grows is a `blade` or
a `row` of them, and only the left side is modelled.

## 1. Forms, armour, wool

```python
# fmt: off
keen = {"smooth": 2, "crisp": 2}
body = [(0, 1), (.36, .97), (.84, .66), (1, -.02), (.62, -.8), (0, -1)]
shapes.form("Torso", body, [  # rump, waist, ribs, chest: never one tube
    ((0, 2.45, -1.95), .3, .32), ((0, 2.52, -1.6), .68, .66), ((0, 2.46, -1.05), .8, .78),
    ((0, 2.36, -.35), .64, .66), ((0, 2.45, .35), .92, .96), ((0, 2.62, 1), 1.06, 1.12),
    ((0, 2.74, 1.5), .78, .88), ((0, 2.78, 1.8), .4, .5)], sharp=(1, 2, 3, 4), **keen)
shapes.form("Neck", body, [((0, 2.75, 1), .84, .86), ((0, 3.3, 1.42), .66, .68),
    ((0, 3.85, 1.75), .5, .54), ((0, 4.3, 1.95), .42, .42)], sharp=(1, 2, 3), up=(0, 1, -.6), **keen)

# The head: three outlines for skull, bridge and muzzle.
skull = [(0, 1), (.5, .96), (.98, .5), (.9, -.15), (.6, -.75), (0, -.95)]
bridge = [(0, 1), (.62, .94), (.9, .42), (1, -.2), (.62, -.8), (0, -1)]
muzzle = [(0, 1), (.56, .9), (.86, .3), (1, -.35), (.7, -.85), (0, -1)]
shapes.form("Head", skull, [
    ((0, 4.48, 1.35), .38, .41), ((0, 4.6, 1.73), .64, .64), ((0, 4.5, 2.2), .69, .64),
    {"at": (0, 4.26, 2.65), "size": (.49, .56), "outline": bridge},
    {"at": (0, 3.98, 3.01), "size": (.35, .47), "outline": bridge},
    {"at": (0, 3.76, 3.34), "size": (.36, .35), "outline": muzzle},
    {"at": (0, 3.66, 3.59), "size": (.31, .23), "outline": muzzle, "sharp": True},
    {"at": (0, 3.63, 3.7), "size": (.17, .12), "outline": muzzle}], sharp=(1, 2, 3), **keen)
jaw = [(0, 1), (.9, .95), (1, .1), (.6, -1), (0, -1.05)]
shapes.form("Jaw", jaw, [((0, 3.94, 2.05), .46, .28), ((0, 3.55, 2.62), .38, .22),
    ((0, 3.3, 3.1), .28, .15), {"at": (0, 3.22, 3.36), "size": (.22, .1), "sharp": True},
    ((0, 3.25, 3.47), .1, .05)], sharp=(1, 2, 3), **keen)
shapes.form("Eye_L", [(0, 1), (1, .2), (.3, -1), (0, -1)],  # a wedge of light under the brow
    [((.38, 4.32, 2.8), 0), ((.52, 4.42, 2.58), .115, .1), ((.68, 4.6, 2.23), 0)],
    sharp="all", smooth=1, up=(-.2, 1, .2))
shapes.form("Nostril_L", [(0, 1), (1, 0), (0, -1)],
    [((.19, 3.73, 3.63), 0), ((.3, 3.77, 3.5), .07, .045), ((.36, 3.86, 3.31), 0)],
    sharp="all", smooth=1, up=(1, .4, 0))
face = {"edge": .5, "facets": True}
shapes.blade("Nose", [(0, 3.91, 3.65), (0, 4.25, 3.36), (0, 4.65, 2.9), (0, 5.13, 2.31),
    (0, 5.29, 1.79), (0, 5.73, 1.22)], [.13, .31, .35, .46, .33, 0], .3, .4, **face)
shapes.blade("Brow_L", [(.17, 4.35, 2.9), (.42, 4.65, 2.61), (.64, 4.88, 2.18), (.79, 5.19, 1.41)],
    [.09, .26, .26, 0], .4, .4, up=(.6, .8, .15), **face)
shapes.blade("Cheek_L", [(.38, 3.84, 2.79), (.59, 3.89, 2.43), (.72, 3.89, 1.92), (.9, 3.58, 1.15)],
    [.08, .26, .29, 0], .35, .3, up=(1, -.1, .25), **face)
shapes.blade("Ear_L", [(.64, 4.32, 1.99), (1.15, 4.22, 1.92), (1.61, 3.96, 1.69), (1.92, 3.76, 1.28)],
    [.13, .28, .22, 0], .35, -.25, up=(0, .5, 1))
shapes.blade("Beard", [(0, 3.25, 2.99), (0, 2.84, 3.11), (0, 2.45, 3.05), (0, 2.02, 2.79)],
    [.17, .26, .19, 0], .9, up=(0, 0, 1))
shapes.blade("Beard_L", [(.1, 3.3, 2.79), (.26, 2.99, 2.88), (.31, 2.66, 2.79), (.26, 2.4, 2.63)],
    [.13, .19, .13, 0], .9, up=(0, 0, 1))

# Horns: each ring starts wide and ends narrow, so that one sits in the next.
spiral, widths, rings = [], [], 15
for i in range(rings):
    for part, size in ((0, 1), (.86, .8)):
        u = (i + part) / rings
        angle, reach = math.radians(46 + u * 430), 1.15 * (1 - .6 * u)
        spiral.append((.34 + .95 * u ** .8, 4.3 + reach * math.sin(angle), 1.12 + reach * math.cos(angle)))
        widths.append(.42 * (1 - u) ** .8 * size)
spiral.append((1.3, 4.62, 1.62))
widths.append(0)
shapes.form("Horn_L", [(0, 1), (.8, .72), (1, -.2), (.5, -.95), (0, -1)],
    [{"at": p, "size": (w * .86, w * 1.1), "sharp": True} for p, w in zip(spiral, widths)],
    sharp=(1, 2, 3), smooth=1, crisp=1, up=(-1, .2, 0))

# Legs: thick at the body, thin above the hoof; the hind leg has a knee and a heel.
limb = [(0, 1), (.72, .66), (1, -.1), (.6, -.85), (0, -1)]
leg = {"sharp": (1, 2, 3), "up": (0, 0, 1), **keen}
shapes.form("Foreleg_L", limb, [((.6, 2.75, 1), .42, .64), ((.76, 2.05, .94), .36, .48),
    ((.78, 1.62, .82), .27, .34), ((.76, 1.14, .98), .24, .27), ((.74, .72, .94), .15, .18),
    ((.74, .42, 1), .2, .22)], **leg)
shapes.form("Hindleg_L", limb, [((.5, 2.65, -1.25), .42, .74), ((.74, 2, -1.02), .4, .62),
    ((.8, 1.5, -.92), .28, .4), ((.76, 1.05, -1.44), .19, .26), ((.73, .68, -1.42), .14, .18),
    ((.73, .42, -1.36), .2, .22)], **leg)
for end, z in (("F", 1.02), ("H", -1.32)):
    for toe, x in enumerate((.6, .87)):
        shapes.form("Hoof%s%d_L" % (end, toe), limb, [((x, .54, z), .13, .22),
            {"at": (x, .42, z + .02), "size": (.17, .29), "sharp": True},
            {"at": (x, 0, z + .13), "size": (.2, .42), "sharp": True}], **leg)
    for i, (x, dx, dz) in enumerate(((.5, -.16, -.05), (.73, 0, -.26), (.97, .16, -.05), (.74, .04, .16))):
        shapes.blade("Fetlock%s%d_L" % (end, i), [(x, .86, z + dz * .5), (x + dx * .6, .62, z + dz * 1.2),
            (x + dx, .3, z + dz * 1.7)], [.1, .17, 0], .7, up=(dx * 3, .1, dz * 3), smooth=1)

# Armour: plates that overlap from top to bottom, each smaller than the one above.
plate = {"thick": .26, "bow": .34, "edge": .52, "facets": True}
for i, (y, w, long) in enumerate(((0, .44, 1.15), (-.5, .38, .95), (-.92, .3, .75))):
    shapes.blade("Pauldron%d_L" % i, [(.98 - .04 * i, 2.92 + y, 1.6), (1.3 - .04 * i, 3.02 + y, 1.25),
        (1.4 - .05 * i, 3.1 + y, .62), (1.34 - .05 * i, 3.34 + y, .62 - .85 * long)],
        [.12, w, w * .82, 0], up=(1, .42 - .2 * i, 0), **plate)
for i, (y, w, long) in enumerate(((0, .4, 1), (-.46, .33, .8))):
    shapes.blade("Tasset%d_L" % i, [(.74, 2.62 + y, -.55), (1, 2.68 + y, -.98), (1.04, 2.74 + y, -1.5),
        (.96, 2.98 + y, -1.5 - .75 * long)], [.1, w, w * .82, 0], up=(1, .4 - .2 * i, 0), **plate)
gem = {"thick": .7, "facets": True, "up": (1, .42, 0)}  # light set into the largest plates
shapes.blade("Inlay0_L", [(1.24, 3.03, 1.42), (1.42, 3.13, 1.14), (1.52, 3.21, .62), (1.47, 3.41, -.12)],
    [0, .13, .11, 0], **gem)
shapes.blade("Inlay1_L", [(.96, 2.7, -.76), (1.1, 2.76, -1.02), (1.15, 2.83, -1.5), (1.08, 3.01, -2.05)],
    [0, .11, .1, 0], **gem)
shapes.blade("Kneeguard_L", [(.76, .84, 1.16), (.78, 1.14, 1.3), (.8, 1.5, 1.24), (.84, 1.98, 1.12)],
    [.06, .2, .2, 0], .4, .45, .5, up=(.15, .1, 1), facets=True)

# Wool: rings of blades from the lowest to the highest, each lying over the one below.
for name, on, y, z, rx, rz, count, size, flow, span, tilt in (
    ("Ruff_a", "Torso", 2.35, 1, 1.15, .95, 7, 1, (0, -1, -.2), 62, 0),
    ("Ruff_b", "Torso", 2.75, 1.05, 1.05, .85, 10, 1, (0, -1, -.3), 100, 0),
    ("Mane_a", "Neck", 3.1, 1.2, .95, .8, 13, .95, (0, -1, -.5), 165, .35),
    ("Mane_b", "Neck", 3.45, 1.42, .85, .7, 12, .9, (0, -.9, -.65), 165, .35),
    ("Mane_c", "Neck", 3.8, 1.62, .72, .6, 11, .82, (0, -.7, -.8), 170, .35),
):
    angles = [math.radians(-span + i * span / 6) for i in range(13)]
    ring = [(rx * math.sin(a), y - tilt * rz * math.cos(a), z + rz * math.cos(a)) for a in angles]
    shapes.row(name, on, ring, piece="lock", count=count, size=(.75 * size, .6 * size, size),
        swell=(1, 1), lean=22, flow=flow, vary=.5, seed=count)
spine = [(0, 3.75, .8), (0, 3.6, .4), (0, 3.35, -.2), (0, 3.2, -.9), (0, 3, -1.7)]
shapes.row("Crest", "Torso", spine, piece="shard", count=7, size=(.42, 1.15, .42),
    swell=(1.15, 1.2, .95, .8, .55), lean=44)
shapes.row("Crest_side", "Torso", [(.36, y - .15, z - .2) for _, y, z in spine[:-1]], piece="shard",
    count=5, size=(.28, .62, .28), swell=(1.1, 1, .8, .6), lean=54, mirror=True)
for i, (x, y, long) in enumerate(((0, .08, 1.3), (.26, 0, 1), (-.26, 0, 1), (.13, -.22, .85), (-.13, -.22, .85))):
    shapes.blade("Tail%d" % i, [(x * .4, 2.62 + y, -1.8), (x * 1.2, 2.98 + y, -2.2),
        (x * 1.9, 3 + y * 1.5, -2.2 - .5 * long), (x * 2.4, 2.6 + y * 2, -2.2 - .95 * long)],
        [.16, .32, .26, 0], .7, .15, crisp=2)
for name in cmds.ls("*_L", type="transform"):
    shapes.mirror(name, name[:-1] + "R")
result = "ready to paint"
```

## 2. Paint, pose, joined parts

The horn's path is written again: every script starts with nothing.

```python
# fmt: off
def light(colour, amount=.6):  # the painted line on every edge
    return {"edge": 1, "colour": colour, "amount": amount}


storm = [{"colours": ["#0a1230", "#16285e", "#2550a6", "#4f8ae0"], "along": (0, 1, .15)}, light("#8fc4ff", .7)]
wool = [{"colours": ["#ffffff", "#e4f0ff", "#8dbcf8", "#2c4fa6"], "along": (0, 1, .25), "each": True}, light("#ffffff")]
gold = [{"colours": ["#8a3c04", "#e88a10", "#ffc53a"], "along": (0, .8, -.6), "each": True, "metal": .55, "rough": .34},
        light("#ffedb0", .75)]
glow = {"colour": "#7ff4ff", "glow": 1}
turns = [i / 20 for i in range(21)]
horn = [(.34 + .95 * u ** .8, 4.3 + 1.15 * (1 - .6 * u) * math.sin(math.radians(46 + u * 430)),
         1.12 + 1.15 * (1 - .6 * u) * math.cos(math.radians(46 + u * 430))) for u in turns]
shapes.paint({
    "Torso": storm, "Neck": storm, "*leg_?": storm, "Ear_*": storm,
    "Head": [{"colours": ["#101a42", "#24489a", "#5b95ea"], "along": (0, 1, -.3)}, light("#8fc4ff", .7)],
    "Jaw": [{"colours": ["#0a1230", "#1d3a80"]}, light("#8fc4ff", .7)],
    "Nostril*": {"colour": "#060814"},
    "Mane_?": wool, "Ruff_?": wool, "Beard*": wool, "Fetlock*": wool,
    "Tail?": [{"colours": ["#ffffff", "#9cc6ff", "#3558b4"], "along": (0, .4, 1)}, light("#ffffff")],
    "Brow_?": gold, "Nose": gold, "Cheek_?": gold, "Pauldron*": gold, "Tasset*": gold, "Kneeguard_?": gold,
    "Horn_?": [{"colours": ["#15111f", "#3d3048", "#a87846", "#ffe09a"], "path": horn, "along": "path", "mirror": True},
               light("#ffeec8", .55)],
    "Hoof*": [{"colours": ["#0a1230", "#22407f"], "from": 0, "to": .5}, light("#7ff4ff", .9)],
    "Eye_?": glow, "Inlay*": glow,
    "Crest*": [{"colours": ["#1b4dff", "#30b8ff", "#e8ffff"], "along": (0, 1, -.4), "each": True}, light("#ffffff", .8),
               {"colour": "#4fd8ff", "facing": (0, 1, 0), "amount": .5, "glow": .25}],
}, FOLDER + "/textures/ram.png", material_name="Ram", size=1536, shade=.38, shadow=(.2, .22, .5), roughness=.5,
    triangles=8000, fine={"Head": 2, "Jaw": 1.5, "Ear_?": 2})

# A pose: it walks and looks aside.
head = ["Head", "Jaw", "Beard*", "Nostril*", "Nose", "Brow*", "Cheek*", "Eye*", "Ear*", "Horn*"]
shapes.pose(head, (0, 4.1, 1.7), turn=(6, 16, -5))
shapes.pose(["Foreleg_R", "HoofF*_R", "FetlockF*_R", "Kneeguard_R"], (-.6, 2.6, 1), turn=(-30, 0, 0), move=(0, .12, 0))
shapes.pose(["Hindleg_L", "HoofH*_L", "FetlockH*_L"], (.6, 2.5, -1.2), turn=(14, 0, 0), move=(0, .05, 0))

# One object for each part that moves (leave out the pose and name joints when it will be rigged).
parts = {
    "Ram_head": head,
    "Ram_body": ["Torso", "Neck", "Mane_?", "Ruff_?", "Crest*", "Pauldron*", "Tasset*", "Inlay*", "Tail?"],
    **{"Ram_%s%s" % (end, side): ["%sleg_%s" % (word, side), "Hoof%s*_%s" % (end, side), "Fetlock%s*_%s" % (end, side)]
       + (["Kneeguard_" + side] if end == "F" else []) for end, word in (("F", "Fore"), ("H", "Hind")) for side in "LR"},
}
whole = [shapes.join(name, cmds.ls(*some, type="transform")) for name, some in parts.items()]
shapes.save(whole, FOLDER + "/media/ram.obj")
result = shapes.finish(whole, group="Ram")
```

## What to change for another creature

Keep the order (forms, face, what grows, armour, mirror, paint, pose) and the numbers of planes.

- **Wolf, lion**: longer neck path held low, `muzzle` narrower, jaw open with a `row` of `spike` teeth,
  mane of `lock`s in five rings, claws as `blade`s, tail of seven long blades.
- **Dragon**: neck and tail as one long `form` each with 6 to 8 sections, `armor` in a `row` down the back,
  wings from `shapes.wing` between `blade` fingers, horns that sweep back instead of a spiral.
- **Bird, phoenix**: `feather` or thin `blade`s in three rows for each wing, long blades for the tail.
- **Golem, robot**: `form` with `smooth=1, crisp=1` and `"sharp": True` on every section, gaps between
  the parts with a glowing core inside.
- **Humanoid**: chest and hips as two forms with a thin waist, forearms and shins thicker than upper
  arms, `armor` on shoulders and shins, hair as 12 to 20 `blade`s.
