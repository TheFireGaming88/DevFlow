---
name: devflow-3d-modeling
description: Build detailed, well-made 3D models in Maya from a request - creatures, characters, props, weapons, vehicles, buildings - with DevFlow's maya_run_script, maya_views and maya_check. Load it before you create or improve any model.
---

# Models worth looking at

Bare cubes, spheres and cylinders pushed together are a sketch. What separates a good model
from one: a silhouette you recognise in black, proportions taken from the real thing, forms
that flow or meet with intention, edges that catch light, and small details that tell what it
is for.

## The order of work

1. **Know the subject.** Write down, before any script: real size, 5 to 8 proportions as
   numbers (head to body, leg to height, handle to blade), the 5 to 10 features nobody would
   leave out, the style (realistic, stylised, low poly, studs), and the budget in triangles.
   If the user gave a picture, read the numbers off it. If you do not know the subject well,
   look it up.
2. **Masses.** One script builds the whole body as one skin, or all the main parts of a
   machine, at the right size. Then `maya_views` with `style: "clay"`. Fix proportions now:
   later they cost ten times as much.
3. **Secondary forms.** Muscles, folds, panels, straps, handles, bolts, layers of armour.
   Parts have a thickness and sit in or on each other, never flush and never floating.
4. **Edges and transitions.** Nothing real has a razor edge. Bevel hard surfaces (wide on soft
   material, narrow on metal), blend organic ones.
5. **Story.** The dent, the seam, the wrap on the handle, one asymmetry. Dense near the face or
   the point of use, calm elsewhere: about 70 percent quiet, 30 percent detail.
6. **Materials and UVs.** Three to five materials with clearly different brightness; one accent
   colour on the point of interest.
7. **Check.** `maya_check`, then `maya_views` shaded from every side and once `low`. Name the
   three weakest things you see, fix them, look again. Repeat until the third is a matter of
   taste.

Improving a model that exists: look at it first, keep what works, and rebuild the weak parts
instead of adding more on top. Keep its name, its size, its pivot and the joints or scripts
that depend on it.

## `shapes`: ready in every Python script

Each makes a closed mesh of quads with outward normals, soft shading, UVs and a real name, and
returns that name. All take `at=(x, y, z)`, `turn=(x, y, z)` in degrees, `material=`, and
`soft=` (edges sharper than this many degrees stay hard; 40 unless said otherwise).

| Call | For |
|---|---|
| `shapes.skin(name, parts, blend=0.3, detail=32)` | bodies, heads, hands, rocks, anything that grew: parts melt into one skin |
| `shapes.tube(name, path, radii, sides=12, smooth=4, ends="round", twist=0)` | horns, tails, tentacles, handles, pipes, straps; radii one per point, each a number or `(width, height)`; ends `round`, `point` or `flat` |
| `shapes.lathe(name, profile, sides=24, smooth=0)` | bottles, wheels, columns, pommels, helmets; profile of `(radius, height)` from bottom to top |
| `shapes.box(name, (x, y, z), radius=0.05, segments=2)` | every man-made block: rounded edges included |
| `shapes.ball(name, radius_or_three, detail=4)` | eyes, joints, studs, buttons |
| `shapes.plate(name, outline, thickness, bevel=0)` | blades, wings, ears, armour, leaves, signs; `outline` of `(x, y)` points |
| `shapes.loft(name, sections, closed=False)` | hulls, car bodies, sleeves: a skin over sections you draw |

A part of a skin is a dict:

- ball: `{"at": (0, 3, 0), "radius": 1.2}` or three radii, with `"turn"`
- limb: `{"at": hip, "to": knee, "radius": .6, "radius_to": .4}`
- box: `{"at": p, "size": (1, 1, 2), "radius": .3, "turn": (10, 0, 0)}`
- any of them: `"mirror": True` adds its twin across x = 0, `"cut": True` carves it away
  (nostrils, mouth, eye sockets), `"blend"` sets how softly it joins

`blend` is a length: about a third of the thinner part. Too much and fingers become mittens.
`detail` is the number of cells along the longest side: 24 for a rough look, 40 to 56 for a
finished creature (56 gives about 14,000 triangles), and slower above that. A feature smaller
than two cells disappears: make small things as separate shapes.

Then: `shapes.push(name, at, radius, move=(0, .2, 0))` drags the surface like clay, or
`swell=.1` inflates it (`-.1` dents), with `mirror=True` for both sides.
`shapes.roughen(name, amount, size=.5)` for rock and bark. `shapes.mirror(name, new_name)`.
`shapes.material(name, (r, g, b), roughness=.6, metal=0, glow=0)`.
`shapes.finish(names, group="Creature")` clears history, freezes and sets the pivot at the base.

Ordinary `cmds` work beside them: `polyBevel3`, `polyExtrudeFacet`, `polyCBoolOp`,
`polyBridgeEdge`, `polySmooth`, `polyReduce`, `nonLinear`. Booleans leave poor topology: use
them for hard surfaces only and check afterwards.

## A creature

Facing +Z, up +Y, feet on the ground at y = 0. Body, neck, head and legs are one skin; eyes,
claws, teeth, horns, armour are parts of their own.

```python
fur = shapes.material("fur", (0.46, 0.29, 0.16), roughness=0.85)
dark = shapes.material("skin_dark", (0.12, 0.08, 0.07), roughness=0.5)
eye = shapes.material("eye", (0.02, 0.02, 0.02), roughness=0.08)

parts = [
    {"at": (0, 2.9, -0.7), "radius": (1.45, 1.4, 1.7)},  # hips, heavier than the chest
    {"at": (0, 3.0, 0.9), "radius": (1.25, 1.3, 1.5)},  # chest
    {"at": (0, 3.4, 1.9), "to": (0, 4.1, 2.9), "radius": 1.05, "radius_to": 0.85},  # neck
    {"at": (0, 4.2, 3.2), "radius": (0.85, 0.8, 0.9)},  # skull
    {"at": (0, 4.0, 4.0), "size": (1.2, 1.15, 1.5), "radius": 0.45, "blend": 0.35},  # muzzle
    {
        "at": (0.8, 2.3, 1.3),
        "to": (0.85, 1.2, 1.5),
        "radius": 0.6,
        "radius_to": 0.42,
        "mirror": True,
    },
    {
        "at": (0.85, 1.2, 1.5),
        "to": (0.85, 0.3, 1.35),
        "radius": 0.4,
        "radius_to": 0.33,
        "mirror": True,
    },
    {"at": (0.85, 0.22, 1.6), "radius": (0.42, 0.24, 0.55), "mirror": True, "blend": 0.2},
    {
        "at": (0.85, 2.3, -1.2),
        "to": (0.95, 1.3, -0.9),
        "radius": 0.8,
        "radius_to": 0.5,
        "mirror": True,
    },
    {
        "at": (0.95, 1.3, -0.9),
        "to": (0.95, 0.3, -1.3),
        "radius": 0.45,
        "radius_to": 0.33,
        "mirror": True,
    },
    {"at": (0.95, 0.22, -1.05), "radius": (0.42, 0.24, 0.6), "mirror": True, "blend": 0.2},
    {"at": (0.5, 4.95, 2.7), "radius": (0.2, 0.3, 0.14), "mirror": True, "blend": 0.12},  # ears
    {
        "at": (0.24, 4.3, 4.75),
        "radius": 0.11,
        "cut": True,
        "mirror": True,
        "blend": 0.05,
    },  # nostrils
    {
        "at": (0, 3.72, 4.7),
        "size": (0.9, 0.06, 0.6),
        "radius": 0.03,
        "cut": True,
        "blend": 0.05,
    },  # mouth
]
body = shapes.skin("Body", parts, blend=0.45, detail=44, material=fur)
shapes.push(body, (0.62, 4.45, 3.55), 0.35, swell=0.07, mirror=True)  # brow over the eye
eyes = [
    shapes.ball("Eye_" + side, 0.13, at=(x, 4.42, 3.75), material=eye)
    for side, x in (("L", 0.62), ("R", -0.62))
]
claws = [
    shapes.tube(
        "Claw_%d" % i,
        [(0, 0, 0), (0, 0.02, 0.12), (0, -0.06, 0.24)],
        [0.07, 0.055, 0.015],
        sides=8,
        smooth=2,
        at=(sx * 0.9 + dx, 0.12, z),
        material=dark,
    )
    for i, (sx, dx, z) in enumerate(
        (sx, dx, z) for sx in (1, -1) for dx in (-0.2, 0, 0.2) for z in (2.05, -0.55)
    )
]
result = shapes.finish([body] + eyes + claws, group="Capybara")
```

Bend joints as the real animal does: a hind leg has a knee forward and a heel back. Give the
spine a curve and shift the weight; a creature that stands like a table looks dead.

## A made thing

Think in parts a maker would join, each with its own material and its own edge.

```python
steel = shapes.material("steel", (0.62, 0.65, 0.7), roughness=0.28, metal=1)
gold = shapes.material("gold", (0.85, 0.6, 0.22), roughness=0.35, metal=1)
leather = shapes.material("leather", (0.2, 0.1, 0.06), roughness=0.8)

blade = [(-0.24, 0), (-0.27, 1.6), (-0.21, 3.4), (0, 4.6), (0.21, 3.4), (0.27, 1.6), (0.24, 0)]
pieces = [shapes.plate("Blade", blade, 0.12, bevel=0.05, at=(0, 1.0, 0), material=steel)]
pieces.append(shapes.box("Ricasso", (0.5, 0.35, 0.2), 0.04, at=(0, 1.05, 0), material=steel))
pieces.append(
    shapes.tube(
        "Guard",
        [(-1, 0.18, 0), (-0.5, 0.02, 0), (0, 0, 0), (0.5, 0.02, 0), (1, 0.18, 0)],
        [0.09, 0.12, 0.17, 0.12, 0.09],
        at=(0, 0.85, 0),
        material=gold,
    )
)
pieces.append(
    shapes.lathe("Grip", [(0.11, 0), (0.14, 0.35), (0.12, 0.8)], smooth=3, material=leather)
)
for i in range(7):  # leather wrap
    ring = [(0.145, -0.03), (0.165, 0), (0.145, 0.03)]
    pieces.append(
        shapes.lathe(
            "Wrap_%d" % i,
            ring,
            sides=16,
            at=(0, 0.08 + i * 0.11, 0),
            turn=(9, 0, 0),
            material=leather,
        )
    )
pieces.append(
    shapes.lathe(
        "Pommel",
        [(0, -0.32), (0.13, -0.3), (0.19, -0.18), (0.1, -0.02), (0, 0)],
        smooth=3,
        material=gold,
    )
)
result = shapes.finish(pieces, group="Sword")
```

## For Roblox

One mesh takes at most 20,000 triangles and must be closed; join small parts of one material
(`cmds.polyUnite`) so that a model has few meshes. 1 stud is about 0.28 m. A character's parts
that move are separate meshes with their pivot at the joint. A texture map is at most
4096 x 4096: draw it with `media_render` (see devflow-image-design) when plain materials are not
enough. For a studs look, tile the studs texture on box UVs of one scale on every part.

## When it looks wrong

| You see | Do |
|---|---|
| Balloon animal | fewer balls, longer limbs and boxes; flatten chest and head; less `blend` |
| Everything is melted | `blend` down, or make the part a shape of its own |
| Plastic toy | rougher materials, two sizes of bevel, one more layer of detail |
| Lifeless | curve the spine, turn the head, vary spacing, look of the eyes under a brow |
| Lumpy or stepped skin | `detail` up, or `cmds.polySmooth(name, divisions=1)` at the end |
