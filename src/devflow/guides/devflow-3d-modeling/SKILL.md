---
name: devflow-3d-modeling
description: Build detailed, finished 3D models in Maya from a request - creatures, pets, characters, props, weapons, vehicles, buildings - sculpted, textured with colour gradients and ready for Roblox, with DevFlow's maya_run_script, maya_views and maya_check. Load it before you create, improve or texture any model.
---

# Models people stop to look at

Bare cubes, spheres and cylinders pushed together are a sketch. The models that are shared have
five things in common, and you can do all of them: a **silhouette** you know in black, a **face**
that looks back, **one idea** nobody expects (crystals instead of spikes, a tail that is a flame),
**detail in three sizes**, and **colour that flows** from dark to light over every part.

## The order of work

1. **Design first, in words and numbers.** Before any script write: the idea in one sentence; the
   shape language (round is friendly, square is strong, pointed is dangerous: choose one, use a
   second as accent); 5 to 8 proportions as numbers; the 5 to 10 features nobody would leave out;
   the palette (one main colour in three to four steps, one for the belly or the inside, one
   accent that glows); the budget in triangles. If the user gave a picture, read the numbers off
   it. If you do not know the subject well, look it up.
2. **Masses.** One script builds the whole body as one skin. `maya_views` with `style: "clay"`.
   Fix proportions now: later they cost ten times as much.
3. **Face.** Sockets, eyes, brows, nose, mouth, cheeks. Look at it from the front and at the height
   of a player. It gets as much care as all the rest together.
4. **Second forms.** Muscles, neck, paws and toes, plates, folds: `shapes.push`, `shapes.stroke`.
5. **What grows on it.** Horns, claws, teeth, spines, scales, fur, wings: `tube`, `row`, `cover`,
   `wing`. Sizes swell and fade along their line; never all alike.
6. **Colour.** `shapes.paint`: one texture for everything.
7. **Check.** `maya_check`, then `maya_views` shaded from every side and once `low`. Name the three
   weakest things you see, fix them, look again, until the third is a matter of taste.

About 70 percent of the surface stays calm; detail gathers at the face, the back line and the
hands. Break the symmetry once: a notch in an ear, a bent horn, a patch of colour.

Improving a model that exists: look at it first, keep what works, and rebuild the weak parts
instead of adding more on top. Keep its name, its size, its pivot and the joints or scripts that
depend on it. Usually the face, the eyes and the colours make the greatest difference.

## `shapes`: ready in every Python script

Each makes a closed mesh of quads with outward normals, soft shading, UVs and a real name, and
returns that name. All take `at=(x, y, z)`, `turn=(x, y, z)` in degrees, `material=`, and
`soft=` (edges sharper than this many degrees stay hard).

| Call | For |
|---|---|
| `shapes.skin(name, parts, blend=0.3, detail=32)` | bodies, heads, rocks, anything that grew: parts melt into one skin |
| `shapes.tube(name, path, radii, sides=12, smooth=4, ends="round", rings=0, depth=0.12)` | horns (`rings=7`), tails, claws, handles, pipes; radii one per point, each a number or `(width, height)`: height is up, on a path that climbs (ears) it is front to back; ends `round`, `point`, `flat` |
| `shapes.lathe(name, profile, sides=24, smooth=0)` | bottles, wheels, columns, helmets; `(radius, height)` from bottom to top |
| `shapes.box(name, (x, y, z), radius=0.05, segments=2)` | every man-made block, edges rounded |
| `shapes.ball(name, radius_or_three, detail=4)`, `shapes.cap(name, radius, spread, thickness)` | joints, studs; shells that lie on a ball: eyelids, shields |
| `shapes.plate(name, outline, thickness, bevel=0)` | blades, ears, armour, signs; `(x, y)` points |
| `shapes.loft(name, sections)`, `shapes.sheet(name, grid, thickness)` | hulls, sleeves; capes, fins, leaves, membranes over rows of points |
| `shapes.eye(name, at, radius, colour=, look=(0.25, 0, 1), iris=.62, pupil=.55, slit=1, lid=.3, mood=0, mirror=True)` | a lively eye of five parts; `slit=.4` cat or dragon, `mood` above 0 grim, below 0 sad, `lid` 0 wide awake to .6 sleepy |
| `shapes.wing(name, fingers, scallop=.25, belly=.1)` | the skin of a wing between finger lines that start at one wrist; add the fingers as tubes |
| `shapes.row(name, surface, path, piece="spike", count=9, size=.4, swell=(.5, 1, .5), lean=20, mirror=False)` | pieces along a line on an object: spines, teeth, a mane |
| `shapes.cover(name, surface, at, radius, piece="scale", gap=.3, size=.3, along=(0, -.3, -1), lean=0, mirror=False)` | pieces all over a region: scales, fur on chest and cheeks, feathers, crystals |
| `shapes.coil(radius, height, turns, radius_to)` | a path that winds: ram horns, curled tails |

Pieces: `spike`, `plate`, `scale`, `tuft` (fur), `feather`, `crystal`, or a mesh of your own such as
`shapes.box_mesh((1, .3, 1), .1)`. `size` is a number or `(width, height, length)`.

A part of a skin is a dict:

- ball: `{"at": (0, 3, 0), "radius": 1.2}` or three radii, with `"turn"`
- bent limb: `{"path": [hip, knee, ankle], "radii": [.6, .4, .3]}`: legs, necks, tails, snouts
- limb: `{"at": hip, "to": knee, "radius": .6, "radius_to": .4}`
- box: `{"at": p, "size": (1, 1, 2), "radius": .3, "turn": (10, 0, 0)}`
- any of them: `"mirror": True` adds its twin across x = 0, `"cut": True` carves it away
  (nostrils, eye sockets), `"blend"` sets how softly it joins

`blend` is a length: about a third of the thinner part. Too much and fingers become mittens.
`detail` is the number of cells along the longest side: 32 to find the form, 48 to 56 for the
finished creature. What is smaller than two cells disappears: make it a shape of its own.

Sculpting on a finished skin:

- `shapes.push(name, at, radius, move=(0, .2, 0))` drags like clay; `swell=.1` inflates, `-.1`
  dents; `mirror=True` for both sides
- `line = shapes.stroke(name, path, radius, depth, pinch=.3, mirror=True)` presses a crease
  (`depth` below 0: mouth, toes, folds, plates of a belly) or raises a ridge (brows, veins). The
  path only has to lie near the surface; it returns the path on the surface. For a crisp mouth
  lay a thin tube on it: `shapes.tube("Mouth_L", line, .02)`
- `shapes.roughen(name, amount, size=.5)` for rock and bark; `shapes.mirror(name, new_name)`

`shapes.material(name, colour, roughness=.6, metal=0, glow=0, texture=None)`,
`shapes.join(name, names)`, `shapes.save(names, "C:/.../model.obj")`, and
`shapes.finish(names, group="Dragon")`: no history, frozen, pivot at the base. Ordinary `cmds`
work beside them (`polyBevel3`, `polyExtrudeFacet`, `polySmooth`, `polyReduce`). Booleans leave
poor topology: hard surfaces only, and check afterwards.

## A creature

**Read `dragon.md` beside this file before you build a creature or a pet**: a whole example, from
the skin to the paint, with the numbers that make it work. Facing +Z, up +Y, feet at y = 0.

- Pets and mascots: head a third to half of the height, eyes low and far apart, a quarter to a
  third of the head's width each, short thick legs, big paws. Fierce ones: small head, long neck
  or jaw, brow over the eye, weight on the chest, claws.
- Bend joints as the real animal does: a hind leg has a knee forward and a heel back. Give the
  spine a curve, turn the head a little, let the tail swing; a creature that stands like a table
  looks dead.
- The eye sits in a carved socket, looks slightly outwards (`look=(.25, 0, 1)`), has a lid with a
  mood and two points of light. Never a black ball.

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

## Colour: `shapes.paint`

One call paints one texture for all named objects, lays out their UVs together and gives them the
material. The paint is worked out in space, so gradients and spots run on over every seam.

```python
belly, cheek = [(0, 2.2, 1.5), (0, 1.3, 1.1), (0, 0.7, 0)], (0.7, 2.7, 1.5)
shapes.paint(
    {
        "Body": [
            {"colours": ["#2a1a6b", "#4b2fb0", "#5fd0ff"], "along": (0, 1, 0.25)},  # base
            {"colours": ["#ffd9a8", "#fff0c8"], "path": belly, "radius": 0.5, "soft": 0.2},
            {"colour": "#ff7ab8", "at": cheek, "radius": 0.25, "mirror": True, "amount": 0.7},
        ],
        "Horn_*": {"colours": ["#3b2a6e", "#fff4d6"], "along": "y"},
    },
    "C:/project/textures/dragon.png",
    material_name="Dragon",
    size=1024,
)
```

Layers lie on each other in the order they are written. `colour` or `colours` (a gradient `along`
an axis or direction, between `from` and `to`, or over the whole model), then where it goes, all
optional and combined: `"along": "path"` with `path` (the colours follow a curved tail or horn from its
first to its last point); `at` + `radius`; `path` + `radius`; `facing` (a direction: `(0, -1, 0)` is
the underside); `spots` (size) and `stripes` (distance, `along`) with `cover` 0 to 1 and `wave`;
`hollow` (creases) and `edge` (rims); with `soft` 0 to 1, `amount` 0 to 1 and `mirror`.

- **A gradient on every part**, three to four steps: dark and cool below or at the root, bright and
  warmer at the top or the tip. Shift the hue on the way (violet, blue, cyan), not only the
  brightness. Extremities (feet, tail, ears, wing tips) get a second colour that flows in.
- **Order of layers**: base gradient, belly, extremities, pattern, cheeks and nose, then dark lines
  along the creases from `stroke`. Patterns stay weak: `amount` .5 to .7, on the back only.
- **Contrast leads the eye**: strongest at the face, one glowing accent (eyes, crystals, horns) in
  the colour opposite the body's.
- `shade` (.6) darkens hollows towards `shadow` and lifts what faces up: light painted in, as in
  the models you see shared. 0 for a plain surface that the game lights. Look at the PNG once.
- **Fire and energy**: tubes with `"along": "path"` from dark red over orange to near white at the tip,
  each a little bent, with three to five small pointed tubes that leave its surface as licks. No
  `stripes`: on a tube they look like wood.
- Try it at `size=512`; finish at 1024 (takes about 15 s, Maya waits). `roughness` .6 to .8.
- Paint before you group, join or rig: the objects are made anew with their UVs.

A pattern that tiles (studs, wood, metal) comes from `media_render`, see devflow-image-design:
`shapes.material("studs", (1, 1, 1), texture="C:/...png")` on box UVs of one scale on every part.

## For Roblox

One mesh takes at most 20,000 triangles and must be closed; 1 stud is about 0.28 m. A showpiece (boss,
rare pet, model for a video) may have 25 to 35 thousand in several meshes. A pet that many players
own at once: 5 to 15 thousand, with `detail` 26 to 34 and 6 to 8 `sides` on small parts; the paint
carries the look. Join what moves together
after painting: `shapes.join("Body", [...])`, and keep `Wing_L`, `Wing_R`, `Tail` and eyes that
blink as objects of their own with the pivot at the joint
(`cmds.xform("Wing_L", worldSpace=True, pivots=shoulder)`). Export FBX with the texture beside it;
Studio's importer takes both. A glowing part in the game: its own mesh with Neon or an emissive
mask, see devflow-vfx for auras and effects around the creature.

## Showing it

`shapes.save(names, file)` writes an OBJ with its texture into the project. On a page for
`media_render`, `df.stage` lights and turns it, for a presentation, a thumbnail or a clip:

```html
<canvas id="c" width="1920" height="1080"></canvas>
<script>
  window.ready = (async () => {
    const stage = await df.stage(c, { sky: ["#7c8bd8", "#2a2550"], pitch: 10, zoom: 1.25, bloom: 0.2 });
    const pet = await stage.load("model.obj");
    df.play((t) => { pet.at = [0, 0.05 * Math.sin(t * 3), 0]; stage.draw({ yaw: 35 + t * 40 }); });
  })();
</script>
```

`middle: [x, y, z]` in `draw` is the point it looks at: with a high `zoom` that is a close look at
the face. Show it from slightly below eye height, head towards the viewer, dark or complementary sky. Send
the user the best picture and the four sides.

## When it looks wrong

| You see | Do |
|---|---|
| Balloon animal | fewer balls, more bent limbs; flatten chest and head; less `blend` |
| Everything is melted | `blend` down, or make the part a shape of its own |
| Plastic toy | gradients on every part, `shade` up, creases, one more size of detail |
| Lifeless | eyes: larger, lid lower, both points of light; curve the spine, turn the head |
| Sleepy or angry by accident | `lid` down to .2, `mood` nearer 0 |
| Colours fight | one main hue, one accent; lower `amount` of the pattern |
| "edges shared by more than two faces" | raise `detail`, or move the parts that only just touch |
| Pieces float or sink | `row` and `cover` on the final skin, after pushes and strokes |
| Lumpy or stepped skin | `detail` up; `pinch=0` on wide ridges; cuts with `blend` .2 or more |
