---
name: devflow-3d-modeling
description: Build detailed, finished 3D models in Maya from a request - creatures, pets, characters, props, weapons, vehicles, buildings - sculpted, textured with colour gradients and ready for Roblox, with DevFlow's maya_run_script, maya_views and maya_check. Load it before you create, improve or texture any model.
---

# Models people stop to look at

What makes a model look like a toy is its **geometry**, not its paint: balls and even tubes melted
together, everything round, everything the same size. The models people share have planes and crisp
edges, shapes that sweep and end in points, layers that lie over each other, and a pose. Build that
from the first script on; no texture saves a balloon.

**Choose the style first.** The user says Roblox, studs or nothing about it: **modern studs**, read
`studs.md` and nothing else. Any other wish: `styles.md`, and for a creature or character without
studs `ram.md`, a whole example with its numbers. **Then look into the library** (`library_search`
with the kind of thing and the style): a finished model in that style is the best start, and what
you build well goes back there with `library_save`.

## The order of work

1. **Design, in words and numbers.** The idea in one sentence; the style and its table; the direction
   all big shapes sweep in; proportions as numbers; the 5 to 10 features nobody would leave out;
   three colour families and one glow. If the user gave a picture, read the numbers off it. If you
   do not know the subject well, look it up.
2. **Forms.** Torso, neck, head, jaw, limbs: one `shapes.form` each, thick and thin alternating, two
   to four crisp lines. `maya_views` with `style: "clay"`: name top, side and under plane of each
   part. Fix proportions now: later they cost ten times as much.
3. **Face.** Brow plates, a glowing or carved eye, nose, jaw, teeth. As much care as all the rest.
4. **What grows and what is worn.** Horns, mane, claws, wings, armour: `blade`, `row`, `form` with
   rings. Three layers, sizes that differ, one flow. Model the left side, then `shapes.mirror`.
5. **Colour.** `shapes.paint`: a gradient on every piece, a light line on every edge. It also takes off the
   triangles nobody sees, see *For Roblox*.
6. **Pose.** `shapes.pose`: a step, a turned head, weight. Then join the parts that move together.
7. **Check: compulsory.** The clay side view beside a picture of the real animal, the painted one
   beside the picture of the style (`library_styles`). `maya_check`, then `maya_views` from every
   side and once `low`, and the seven questions of `styles.md`. Name the three weakest things, fix
   them, look again, until the third is a matter of taste. Two rounds at least.
8. **Into the game.** `shapes.save`, then `studio_import_model`: see *For Roblox*.

**The script is a file of the project**: write it once to `models/<name>/model.py` (a library model:
`library_add_to_project` into `models/<name>`), first line `shapes.begin("Name")`, and run it with
`maya_run_script(purpose, file="models/<name>/model.py")`. To change the model edit the file and run
it again: `begin` takes away what the last run left. Never send the same script twice as code, never
`exec` it. `FOLDER` is the project: OBJ and maps go to `FOLDER + "/models/<name>/..."`.

Detail gathers at head, shoulders and hands; the rest stays calm. Break the symmetry once.

Improving a model that exists: look at it first, keep what works, and **rebuild round or lumpy parts as
forms** instead of adding more on top. Keep its name, its size, its pivot and the joints or scripts
that depend on it. Usually head, silhouette and edges make the greatest difference.

## `shapes`: ready in every Python script

Each makes a closed mesh of quads with outward normals, soft shading, UVs and a real name, and
returns that name. All take `at=(x, y, z)`, `turn=(x, y, z)` in degrees, `material=`, and
`soft=` (edges sharper than this many degrees stay hard). `cmds`, `math` and `FOLDER` (the
project's folder) are there as well; every script starts anew, only the scene stays.

| Call | For |
|---|---|
| `shapes.form(name, outline, sections, sharp=(1, 3), smooth=2, crisp=1, up=None)` | **bodies, heads, limbs, horns, weapons, vehicles**: one cut with planes that travels through sections |
| `shapes.blade(name, path, widths, thick=.35, bow=0, edge=0, up=None, smooth=2, turn=0, facets=False)` | horns, claws, hair, wool, flames, fins, plates: a curved piece with keen edges that ends in a point |
| `shapes.fang(name, root, tip, width, bend=(0, 0, .12))` | teeth, claws, thorns: a closed round cone; `bend` moves its middle, to the front for teeth, up for claws |
| `shapes.teeth(name, gum, sizes, way=(0, -1, -.25), width=.2)` | a row of fangs along the gum, one for each length in `sizes`: two long, the rest short |
| `shapes.slab(name, corners, bevel=.03)` | a hard plate or rock around 4 to 24 points, edges cut off: brows, cheeks, muzzles, stones |
| `shapes.band(name, surface, at, way, broad=.3, thick=.08, rim=0, part=(0, 360), taper=0, point=0)` | a strap, shackle, bracer that follows the limb |
| `shapes.bands(name, surface, path, count=6, lap=1.35, point=0, ...)` | plates over each other along a body: belly of a dragon (`part=(108, 252), taper=1, point=.55`), lames of armour |
| `shapes.cage(name, points, faces, sharp=[(0, 1)], smooth=2, crisp=1)` | any coarse cage of your own, subdivided, with creased edges |
| `shapes.skin(name, parts, blend=0.3, detail=32)` | muscular bodies (`planes`), rocks, soft things: parts melt into one skin |
| `shapes.tube(name, path, radii, sides=12, smooth=4, ends="round", rings=0, depth=0.12)` | handles, pipes, cables, soft tails; radii one per point, each a number or `(width, height)`: height is up, on a path that climbs (ears) it is front to back; ends `round`, `point`, `flat` |
| `shapes.lathe(name, profile, sides=24, smooth=0)` | bottles, wheels, columns, helmets; `(radius, height)` from bottom to top |
| `shapes.box(name, (x, y, z), radius=0.05)` | every man-made block, edges rounded |
| `shapes.ball(name, radius_or_three, detail=4)`, `shapes.cap(name, radius, spread, thickness)` | joints, studs; shells that lie on a ball: eyelids, shields |
| `shapes.plate(name, outline, thickness, bevel=0)` | blades, ears, armour, signs; `(x, y)` points |
| `shapes.loft(name, sections)`, `shapes.sheet(name, grid, thickness)` | hulls, sleeves; capes, fins, leaves, membranes over rows of points |
| `shapes.bricks(name, sections, brick=(.3, .1, .36), lap=1.25, tilt=9, vary=.3, part=(0, 360))` | bodies, cloaks, water, towers laid out of overlapping blocks, row over row |
| `shapes.fur(name, sections, lock=(.3, .14, .7), lap=1.7, tilt=14, part=(0, 360))` | **coats**: pointed locks row over row around a neck, limb or tail, pointing to its end. Sections of the limb below, a little smaller; `part` leaves muscles free. Fur of single blades looks like spikes stuck on |
| `shapes.fan(name, at, way, side, length, spread=90, count=12, bar=(.12, .08), split=1, sweep=0)` | fins, tails, feathers, crests, rays out of bars |
| `shapes.chain(name, path, link=.22, bar=.05)` | chains and jointed cables |
| `shapes.outline(name, names, width=.03, colour="#0d0812")` | the dark line around drawn figures, as a hull of its own; last of all |
| `shapes.eye(name, at, radius, colour=, look=(0.25, 0, 1), iris=.62, pupil=.55, slit=1, lid=.3, mood=0, mirror=True)` | a lively eye of five parts; `slit=.4` cat or dragon, `mood` above 0 grim, below 0 sad, `lid` 0 wide awake to .6 sleepy |
| `shapes.wing(name, fingers, scallop=.25, belly=.1)` | the skin of a wing between finger lines that start at one wrist; add the fingers as tubes |
| `shapes.row(name, surface, path, piece="spike", count=9, size=.4, swell=(.5, 1, .5), lean=20, flow=None, vary=0, mirror=False)` | pieces along a line on an object: spines, teeth, plates; with `flow=(0, -1, -.3)` a ring of locks that all fall one way; `vary=.5` for life |
| `shapes.cover(name, surface, at, radius, piece="scale", gap=.3, size=.3, along=(0, -.3, -1), lean=0, mirror=False)` | pieces all over a region: scales, fur on chest and cheeks, feathers, crystals |
| `shapes.coil(radius, height, turns, radius_to)` | a path that winds: ram horns, curled tails |

Pieces: `lock` (wool, hair, fur), `armor` (a plate), `shard` (crystal), `spike`, `scale`, `tuft`,
`feather`, `plate`, `crystal`, or a mesh of your own such as `shapes.blade_mesh(path, widths)`.
`size` is a number or `(width, height, length)`.

### Forms: how planes are made

```python
outline = [(0, 1), (0.36, 0.97), (0.84, 0.66), (1, -0.02), (0.62, -0.8), (0, -1)]
rump = [((0, 2.45, -1.95), 0.3, 0.32), ((0, 2.5, -1.4), 0.75, 0.72)]
waist = [((0, 2.36, -0.35), 0.62, 0.64)]
chest = [((0, 2.5, 0.6), 1.0, 1.05), ((0, 2.7, 1.4), 0.8, 0.9), ((0, 2.75, 1.8), 0.4, 0.5)]
shapes.form("Torso", outline, [*rump, *waist, *chest], sharp=(1, 2, 3, 4), smooth=2, crisp=2)
```

- `outline` is the right half of the cut from top `(0, 1)` to bottom `(0, -1)`; the left half is its
  mirror. Corners are what makes planes: `(.36, .97), (.84, .66)` is a flat back and a slanted
  shoulder; an outline on a circle gives a sausage.
- `sections` are `(place, half width, half height)` along the part. Alternate thick and thin; never
  the same size twice. A dict can bring its own `outline` (as many points: skull, then muzzle),
  `turn`, and `"sharp": True` for a crisp ring (the edge of a hoof, a collar, a ring of a horn).
- `sharp`: the numbers of the outline's points whose lines stay edges. `crisp=2` with `smooth=2` is a
  knife edge, `crisp=1` a fine bevel, `smooth=1, crisp=1` flat facets as on crystal and armour.
- On a limb that hangs down the top of the outline looks to the front. `up=` turns it.
- A `blade` has a ridge along its middle; `edge=.5, bow=.35, facets=True` makes a plate of armour that
  bends around a body. `up` is where its face looks: outwards. A width of 0 is a point.
- Parts may stand inside each other; plates, wool and collars hide where they meet.
- `shapes.trace(name, path, lift)` lays a path onto an object, for bands of light and seams;
  `shapes.pose(names, pivot, turn, move)` turns painted parts about a joint.

### Skins

A part of a skin is a dict:

- ball: `{"at": (0, 3, 0), "radius": 1.2}` or three radii, with `"turn"`
- bent limb: `{"path": [hip, knee, ankle], "radii": [.6, .4, .3]}`: legs, necks, tails, snouts; a
  radius may be `(width, height)`: deep chests, flat tails
- limb: `{"at": hip, "to": knee, "radius": .6, "radius_to": .4}`
- box: `{"at": p, "size": (1, 1, 2), "radius": .3, "turn": (10, 0, 0)}`
- `"planes": .8` chisels a ball or a bent limb into flat sides: muscles, bone, rock
- any of them: `"mirror": True` adds its twin across x = 0, `"cut": True` carves it away
  (nostrils, eye sockets), `"blend"` sets how softly it joins

`blend` is a length: about a third of the thinner part. Too much and fingers become mittens.
`detail` is the number of cells along the longest side: 32 to find the form, 90 to 150 for a body that
`paint` bakes down. What is smaller than two cells disappears: make it a shape of its own.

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
work beside them (`polyBevel3`, `polyExtrudeFacet`, `polySmooth`). Booleans leave
poor topology: hard surfaces only, and check afterwards.

## A creature

`ram.md` is the whole way, `styles.md` the measure. Facing +Z, up +Y, feet at y = 0.

- Bend joints as the real animal does: a hind leg has a knee forward and a heel back. The spine is
  a curve, the head turns a little, the tail swings.
- The brow lies **over** the eye and shades it: that is what gives a face its look. A glowing wedge in
  the modern style; `shapes.eye` in a carved socket only for realistic or cute ones, never a ball.
- Mane, fur, feathers: rings of big `lock`s or `blade`s, low rings first, each over the one below. 40
  big ones look like hair, 400 small ones like a brush.

## A made thing

Think in parts a maker would join, each with its own material and its own edge.

```python
hilt = [(0, 1), (0.7, 0.7), (1, 0), (0.7, -0.7), (0, -1)]
edge = {"edge": 0.42, "facets": True, "up": (0, 0, 1)}
steps = [(0, 1.1, 0), (0, 1.5, 0), (0.05, 2.6, 0), (0.12, 3.7, 0), (0.42, 5.0, 0)]
shapes.blade("Blade", steps, [0.3, 0.46, 0.36, 0.5, 0], 0.2, **edge)
shapes.blade("Core", [(0, 1.3, 0), (0.05, 2.6, 0), (0.2, 4.1, 0)], [0.09, 0.13, 0], 1.5, **edge)
for i, (y, out) in enumerate(((1.75, 0.95), (2.75, 0.8))):  # barbs that sweep upwards
    barb = [(0.2, y, 0), (0.55, y + 0.12, 0), (out, y + 0.75, 0)]
    shapes.blade("Barb%d_L" % i, barb, [0.2, 0.16, 0], 0.4, facets=True, up=(0, 0, 1))
guard = [(0.1, 0.95, 0), (0.6, 0.9, 0), (1.05, 1.15, 0), (1.3, 1.75, 0)]
shapes.blade("Guard_L", guard, [0.26, 0.27, 0.2, 0], 0.6, **edge)
shapes.form(
    "Heart", hilt, [((0, 0.62, 0), 0.2), ((0, 0.95, 0), 0.34), ((0, 1.3, 0), 0)], "all", 1, 1
)
grip = [((0, -0.65 + i * 0.16, 0), 0.13 if i % 2 else 0.16) for i in range(9)]
shapes.form("Grip", hilt, grip, sharp="all", smooth=1)
shapes.form(
    "Pommel", hilt, [((0, -1.15, 0), 0), ((0, -0.85, 0), 0.25), ((0, -0.6, 0), 0.12)], "all", 1, 1
)
for name in ("Barb0_L", "Barb1_L", "Guard_L"):
    shapes.mirror(name, name[:-1] + "R")
light = {"edge": 1, "colour": "#ffffff", "amount": 0.7}
steel = {"colours": ["#3a3f5c", "#8f9ccc", "#e8f0ff"], "along": "y", "metal": 0.8, "rough": 0.3}
gold = {"colours": ["#8a3c04", "#ffb52e"], "along": "y", "each": True, "metal": 0.7, "rough": 0.35}
plan = {"Blade": [steel, light], "Barb*": [steel, light], "Guard_?": [gold, light], "Pommel": gold}
plan["Core"] = plan["Heart"] = {"colour": "#ff4a6a", "glow": 1}
plan["Grip"] = [{"colours": ["#1c1020", "#4a2a3a"]}, {**light, "amount": 0.3}]
names = shapes.paint(plan, FOLDER + "/textures/sword.png", material_name="Sword", shade=0.3)
result = shapes.finish(names, group="Sword")
```

## Drawn, or built from blocks

The two styles that need their own way; whole models are in the library (`r15-figure`, `block-koi`).

```python
# a fish of bricks: overlapping rows, a clear pattern, fins as fans
spine = [((0, 1.6, 2.0), 0.1, 0.12), ((0, 1.7, 1.2), 0.5, 0.62), ((0.2, 1.7, 0), 0.62, 0.74)]
spine += [((0, 1.6, -1.3), 0.36, 0.46), ((-0.3, 1.6, -2.2), 0.12, 0.2)]
shapes.bricks("Scales", spine, brick=(0.26, 0.08, 0.34), lap=1.3, tilt=10)
shapes.fan("Tail", (-0.3, 1.6, -2.1), (0, 0, -1), (0, 1, 0), 1.3, spread=110, count=9, split=3)
patch = {"tints": ["#d8402f", "#b92f2a"], "spots": 0.9, "cover": 0.45, "soft": 0.05}
fish = [{"tints": ["#ffffff", "#efe0d0"]}, patch]
shapes.tint({"Scales": fish, "Tail": fish}, FOLDER + "/textures/fish.png", "Fish", shade=0.75)

# a drawn arm: flat tones with a hard border, strokes, corners in ink, a hull around it
LIGHT, INK = (0.5, 1, 0.55), "#1a0f1c"
arm = [((3, 3.0, 0), 0.34, 0.36), ((3, 2.4, 0.05), 0.42, 0.46), ((3, 1.6, 0), 0.24, 0.27)]
arm += [((3, 1.0, 0.05), 0.31, 0.34), ((3, 0.3, 0), 0.17, 0.18)]
cut = [(0, 1), (0.7, 0.72), (1, 0), (0.7, -0.72), (0, -1)]
shapes.form("Arm", cut, arm, sharp=(1, 3), smooth=2, crisp=1)
muscle = [[(3.2, 2.7, 0.42), (3.0, 2.3, 0.5), (2.85, 1.95, 0.4)]]
skin = [{"colour": "#e8a878"}]
skin += [{"dark": LIGHT, "bias": 0.3, "soft": 0.03, "colour": "#c97a68", "mix": "multiply"}]
skin += [
    {"strokes": muscle, "radius": 0.03, "colour": INK, "soft": 0.3},
    {"ink": 0.8, "colour": INK},
]
shapes.paint({"Arm": skin}, FOLDER + "/textures/arm.png", material_name="Arm", size=512, shade=0)
result = shapes.outline("Arm_outline", ["Arm"], 0.025, INK)
```

In Roblox the outline works as a MeshPart of its own with `DoubleSided` off: only its far side is drawn. It
needs no texture and no shadow (`CastShadow` off). It is coarser than what it wraps, at most 40 percent on top;
leave out what glows (energy, eyes) and small parts inside.

## Colour: `shapes.paint`

One call paints one texture for all named objects, lays out their UVs together and gives them the
material. The paint is worked out in space, so gradients and spots run on over every seam.

```python
belly = [(0, 1.8, 1.5), (0, 1.5, 0.5), (0, 1.75, -1.2)]
shapes.paint(
    {
        "Torso": [
            {"colours": ["#0a1230", "#2550a6", "#4f8ae0"], "along": (0, 1, 0.15)},  # base
            {"colours": ["#ffd9a8", "#fff0c8"], "path": belly, "radius": 0.5, "soft": 0.2},
            {"edge": 1, "colour": "#8fc4ff", "amount": 0.7},  # the light on the edges
        ],
        "Horn_*": {"colours": ["#3b2a6e", "#fff4d6"], "along": "y", "each": True},
    },
    FOLDER + "/textures/beast.png",
    material_name="Beast",
    size=1024,
)
```

Layers lie on each other in the order they are written. `colour` or `colours` (a gradient `along`
an axis or direction, between `from` and `to`, or over the whole model), then where it goes, all
optional and combined: `"along": "path"` with `path` (the colours follow a curved tail or horn from its
first to its last point); `"each": True` (the gradient starts anew on every separate piece: wool,
plates, crystals); `at` + `radius`; `path` + `radius`; `facing` (a direction: `(0, -1, 0)` is
the underside); `spots` (size) and `stripes` (distance, `along`) with `cover` 0 to 1 and `wave`;
`hollow` (creases) and `edge` (sharp edges and rims); with `soft` 0 to 1, `amount` 0 to 1 and `mirror`.

- **A gradient on every piece**, three to four steps: dark and cool below or at the root, bright and
  warmer at the top or the tip. Shift the hue on the way (violet, blue, cyan), not only the
  brightness.
- **A light line on every edge**: `{"edge": 1, "colour": lighter, "amount": .6}` as the last layer.
  It is what makes planes readable in a game.
- **Order of layers**: base gradient, belly, extremities, pattern, edges. Patterns stay weak.
- **Contrast leads the eye**: strongest at the face, one glowing accent (eyes, crystals, horns) in
  the colour opposite the body's.
- **Surface**: `rough` and `metal` (0 to 1) in a layer; `"glow": 1` lets it shine; `"relief"` gives the
  skin real depth: `scales`, `plates`, `pebbles`, `cracks`, `dents`, `wrinkles`, `strands`, `rock`,
  `grain`, `scratches`, with `size`, `depth` (.18), `along`, `groove` and `crest` (colours) and `vary`,
  for example `{"relief": "cracks", "size": .5, "groove": "#ff5a10", "glow": 1}`. In the modern style
  one accent; in realistic and dark ones two sizes over each other. Beside the PNG lie then
  `_normal`, `_rough`, `_metal` and `_glow`, already connected in Maya.
- **Drawn styles**: `{"strokes": [path, path], "radius": .03, "colour": ink}` paints lines that swell and taper
  (`taper` 0: even, for panel lines); `{"ink": .8}` fills corners between hard planes (on smooth limbs it gives broken stitches: use strokes); `{"dark": direction,
  "bias": .3, "soft": .03, "mix": "multiply"}` is a shadow with a hard border and `{"light": direction, "bias": .86}`
  its highlight (`wave` and `size` make the border lively); `"step": .6` gives `hollow` and `edge` a hard border.
- **Studs**: `{"relief": "studs", "size": .24}` as the last layer, one size on every part, see `studs.md`.
- A fine skin (`detail` 90 and more) is baked down: its muscles and creases go into the normal map, the mesh
  gets light. `split=` parts it at its joints, see `studs.md`.
- **Hundreds of flat pieces** (bricks, fans, low poly, buildings): `shapes.tint(plan, file, name, shade=.7)` takes the
  same plan, gives every piece one colour (`{"tints": [a, b, c]}` picks one for each) with the shadow
  painted in, in seconds and one tiny texture; `steps=3` for hard tones, `faces=True` for low poly.
- Objects made with `shapes.mirror` share the paint of their twin: twice as fine for nothing.
- `shade` (.6; .3 to .4 for armour) darkens hollows towards `shadow` and lifts what faces up: light painted in, as in
  the models you see shared. 0 for a plain surface that the game lights. Look at the PNG once.
- **Fire and energy**: seven to twelve `blade`s that twist and rise from one root, `"along": "path"` or
  `"each": True` from dark red over orange to near white.
- Try it at `size=512`; finish at 1024 or 1536 (10 to 30 s, Maya waits).
- Paint before you pose, group, join or rig: the objects are made anew with their UVs.

A pattern that tiles (studs, wood, metal) comes from `media_render`, see devflow-image-design:
`shapes.material("studs", (1, 1, 1), texture="C:/...png")` on box UVs of one scale on every part.

## For Roblox

**As few triangles as the look needs.** Room for a whole model: weapon 300 to 1,500, pet 1,500 to 4,000,
character 3,000 to 7,000, mount 5,000 to 9,000, boss or showpiece 8,000 to 15,000, an outline on top. One mesh
takes at most 20,000 and must be closed; 1 stud is about 0.28 m.

- Build as fine as the form needs. `shapes.paint` and `shapes.tint` paint the full shape, then take off what nobody
  misses: flat areas, what lies inside other parts, curves finer than the eye. The picture keeps the detail.
- `triangles=4000` in `paint` fills a room; `fine={"Head": 2, "Cape": .7}` shares it out: what people look at finer.
  Corners in a round outline: more `fine` for that part. `within=0` leaves the meshes alone.
- A skin that bends keeps its loops with `joints=` (the joints of `shapes.rig`, or `[(place, radius)]`), its outline
  with `triangles=0`.
- Plain materials and models from elsewhere: `shapes.lighten(names, triangles=...)`, textures stay in place;
  `shapes.drop_hidden(names)` takes only what is inside others. `maya_check` names the parts that cost most.

**Into Studio**, one way for every model:

1. After painting join what moves together, parents first: `shapes.join("Body", [...], pivot=hip)`,
   `shapes.join("Wing_L", [...], pivot=shoulder, parent="Body")`. Jaw, head, wings, limbs and pieces of the tail
   are objects of their own. **All that has no pivot or parent becomes one MeshPart per material**; a
   creature of 100 loose pieces is a fault.
2. `shapes.save(names, FOLDER + "/models/beast.obj")`: writes the mesh, its maps, pivots and parents into the
   project. Feet at y = 0; one unit is one stud.
3. `studio_import_model` with that file: real MeshParts with colour, normal, roughness and metal maps, joined at their
   pivots. A bone rig: `rig=` with the .json of `shapes.rig`. Limits for one object: 20,000 triangles, 60,000 points,
   pictures of 1024 (larger ones are halved).
4. Look at it in Studio with a capture, from the camera of the game.

Never write mesh data into a script, never rebuild a model from Parts. A glowing part: its own mesh with
Neon or an emissive mask, see devflow-vfx for auras and effects around the creature.

## Showing it

`shapes.save(names, file)` writes an OBJ with its texture into the project. On a page for
`media_render`, `df.stage` lights and turns it, for a presentation, a thumbnail or a clip:

```html
<canvas id="c" width="1920" height="1080"></canvas>
<script>
  window.ready = (async () => {
    const stage = await df.stage(c, { sky: ["#5a6690", "#171624"], pitch: 5, zoom: 1.25 });
    await stage.load("model.obj");
    df.play((t) => stage.draw({ yaw: 35 + t * 40, ground: { colour: "#3a3d58", wet: 0.6 } }));
  })();
</script>
```

`middle: [x, y, z]` in `draw` is the point it looks at: with a high `zoom` that is a close look at
the face. Show it from slightly below eye height, head towards the viewer, dark or complementary sky. Send
the user the best picture and the four sides.

## When it looks wrong

| You see | Do |
|---|---|
| Toy, balloon, sausage | rebuild the part as a `form`: fewer round points in the outline, `sharp` lines, chest against waist; no `ball`, no `skin` without `planes` |
| Smooth like soap | `crisp=2`, the `edge` layer, plates or locks over it |
| Teeth like torn paper, flat claws | `teeth` and `fang`, never `blade` |
| Brows and lips like sausages | `slab` plates with 6 to 10 corners |
| Leaves instead of armour | `edge=.5, facets=True`, more `bow`, let each plate overlap the next |
| A brush instead of wool | fewer and larger `lock`s, `flow`, `vary=.5`, `"each": True` |
| Everything is melted | `blend` down, or make the part a shape of its own |
| Flat, grey | darker roots, brighter tips, one warm against one cold family, `shade` nearer .35 |
| Lifeless | `shapes.pose`: a step, a turned head; brow lower over the eye; curve the spine |
| Sleepy or angry by accident | `lid` down to .2, `mood` nearer 0 |
| Colours fight | one main hue, one accent; lower `amount` of the pattern |
| "edges shared by more than two faces" | raise `detail`, or move the parts that only just touch |
| Pieces float or sink | `row` and `cover` on the final skin, after pushes and strokes |
| Lumpy or stepped skin | `detail` up; `pinch=0` on wide ridges; cuts with `blend` .2 or more |
