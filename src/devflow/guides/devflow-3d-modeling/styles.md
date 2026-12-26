# Styles, as numbers

Choose one before you model, write its name and its numbers into the design, and hold every part
against it. The request decides ("cute", "dark", "realistic"); without a word about it, look at the
models the project already has (`maya_views`, a capture of Studio) and match them; with neither, take
**modern Roblox**. Do not mix two styles in one model.

## Modern Roblox: the default for creatures, mounts, bosses, weapons and armour

What front-page games show: clean planes, crisp edges, big swept shapes, armour in layers, one glow.

| | |
|---|---|
| Built from | `form`, `blade`, `row` with `lock`, `armor`, `shard`. `skin` only for what is hidden or truly soft |
| Proportions | head 1/4 of the height (pet 1/3); chest 1.5 times the waist; limbs taper 2.5 to 1; horns, claws, hooves, weapon 1.3 to 1.6 times life size |
| Silhouette | three big shapes that sweep the same way (horns, mane, tail), all ending in points; air between them; never a closed potato |
| Planes | 5 to 7 points in an outline, 2 to 4 of them `sharp`; every body part has a top plane, a side plane and an under plane |
| Layers | dark body, a mass over it (wool, plates, feathers), armour on shoulder, thigh, brow, shin, light in the gaps |
| Sizes | about 5 large, 15 middle, 40 small pieces; the small ones at head, shoulders and feet only |
| Eyes | a glowing wedge under a heavy brow plate. No white ball, no round pupil |
| Colour | dark body 60 %, light mass 25 %, warm metal 10 %, glow 5 %; a gradient on every single piece (`"each": True`), a light line on every edge (`"edge": 1`) |
| Surface | roughness .45 to .6, metal .5 with roughness .35 on armour; planes stay calm, `relief` only as an accent |
| Pose | walking, turned head, weight on one side: `shapes.pose` |
| Budget | triangles without the outline: weapon 300 to 1,500, pet 1,500 to 4,000, character 3,000 to 7,000, mount 5,000 to 9,000, boss 8,000 to 15,000 |
| Forbidden | balls as body parts, equal cylinders, round button eyes, spots all over, rows of equal spikes, more than three colour families, standing like a table |

## The other styles

Each has a finished model in the library that shows how it is done: `library_search("anime ink")`,
`library_get`, then copy its `model.py` and change it. **Shade, strokes and outline are part of every
style**: the table says which; a model without them is not finished.

| Style | Library model | Shadow painted in | Lines | Outline |
|---|---|---|---|---|
| Modern Roblox | (`ram.md`) | soft, `shade` .3 to .4, violet or blue | light line on edges | none |
| Anime ink | `r15-figure` (people), `ink-werewolf` (beasts), `anime-ink-warrior` (mask, cloak) | hard step, coloured | tapered strokes, ink in creases | hull, .6 to 1 % |
| Studded creature | `studded-drake` | strong, under every overlap | light on edges, dark in creases | none |
| Built from blocks | `block-koi` | in the ramp of each brick, `shade` .75 | gaps between bricks | none |
| Cute pet | `round-pet` | soft and warm (pink, violet) | none, or thin coloured ones | none or thin, coloured |
| Dark fantasy | `grave-knight` | deep, nearly black | worn bright edges | none |
| Low poly | `facet-fox` | one tone for each face | none | none |
| Hand-painted | `painted-blade` | all of it, cooler hue | broad scratches, wood, folds | none |
| Sci-fi hard surface | `hover-mech` | soft, in gaps and joints | panel lines | none |

**Anime ink** ("anime", "manga", "cel"). Seven heads tall, shoulders three heads wide, waist half of
that, big hands and feet; hair, cloak and fire are `blade`s in three lengths with points. Colour: two or
three flat tones. The base, a shadow `{"dark": LIGHT, "bias": .3, "soft": .03, "wave": .16, "size": .35,
"mix": "multiply"}`, a small light `{"light": LIGHT, "bias": .86, "soft": .05}`; `shade=0`. Lines inside
with `strokes` where a muscle, a fold or a seam ends, thick in the middle; `{"ink": .8}` in the corners
of hard planes only.`shapes.outline` last, its colour a very dark tint of the model, never pure black. Black cloth gets one
sharp highlight. A figure stands with its weight on one leg. **Beast people** (`ink-werewolf`): muzzle as long as
the skull is wide, brow low over the eyes, neck forward, shoulders above the chin; the leg goes knee forward,
heel back at a third of its height, toes forward; `fur` on shoulders, back of the arms, thighs and tail, chest
and belly smooth.

**Studded creature** ("studs", "studded"). The shape is a full modern creature: anatomy, planes, plates,
leaves, crystals. Over the paint lies `{"relief": "studs", "size": .17, "depth": .014, "vary": .42}`: one size in
studs of the world on **every** part, head, ears and tail included. Big studs on small parts look like
buttons: about 12 to 16 across the chest. Shade strong, light from above, glow in eyes and cracks.
If a mesh shows no studs in Studio, its SurfaceAppearance, its texture ID or its UVs are missing:
check every mesh by name, do not trust the first look.

**Built from blocks** ("bricks", "voxel animal", "made of blocks"). Not a grid of cubes: bricks that turn
with the form, in rows, overlapping (`shapes.bricks`), `fan` for fins and wings, `chain` for chains. Two or
three colours in clear patches, one trim, `tints` for uneven bricks. Loose cubes around it. Paint with
`shapes.tint`: seconds, one tiny texture for thousands of bricks.

**Cute pet** ("cute", "kawaii", "carino"). Head 45 % of the height, legs 20 %, eyes low on the face and a third
of its height, one large and one small highlight. Points rounded (`smooth=2, crisp=1`), two colour
families. Refined, not swollen: cheeks, paws, ears and wool have planes, creases and one direction.

**Dark fantasy** (demon, undead, knight). Seven to eight heads tall, thin joints, long hands, everything
sweeps up and back; one thing broken or missing. Rolled edges on plates, torn cloth below them;
`relief` `cracks`, `plates`, `strands`. Saturation low, one glow. It needs light from behind.

**Low poly**. `smooth=0`, `soft=0`, 300 to 1,500 triangles, `shapes.tint(..., faces=True)`: one tone for a face.
The silhouette is everything: long lines against short ones. A small island finishes the piece.

**Hand-painted**. Thick, slightly bent, wide bevels. Everything lies in the colour: gradient, light on
edges, cool shadows, warm lights, scratches as `strokes`; roughness .8 everywhere, no normal map.

**Sci-fi**. What carries, what turns, what pushes: joints, pistons and vents follow. 70 % calm panels, 30 %
dense places. Panel lines are dark `strokes` with `taper` 0; one accent colour, few small lights.

**Towards realism** (animal, dinosaur): `skin` at `detail` 56 or more for the body, `form` for the skull,
`relief` `scales`, `pebbles`, `wrinkles` in two sizes, saturation under 45 %, wet eyes with `eye`. Say that
pores, real fur and scanned skin are beyond scripts.

**A style from pictures or videos of the user**: read off heads tall, widths, number of tones, colour and
width of lines, size of the surface pattern, kind of shadow; write them into the design and, when the
user likes the result, keep it with `library_save_style`: then one word is enough next time.

## Before you call it finished

Look at `maya_views` and answer each with yes; every no is work to do.

1. Is it known in black at 80 pixels, with at least three points that leave the body?
2. Can I name top, side and under plane of head, chest and thigh?
3. Does every large piece have an edge that catches light?
4. Is there a clear front layer, middle layer and dark gap between them?
5. Are the sizes of repeated pieces really different, and do they follow one flow?
6. Would the face look dangerous, proud or sly (as the design says) without any colour?
7. Does nothing look like a balloon, a sausage or a button?
8. Are shadow, lines and outline there as the table of the style says, on every part?
