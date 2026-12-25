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
| Budget | mount or boss 25,000 to 45,000 triangles, pet 8,000 to 15,000, weapon 2,000 to 6,000 |
| Forbidden | balls as body parts, equal cylinders, round button eyes, spots all over, rows of equal spikes, more than three colour families, standing like a table |

## Others, by request

- **Cute pet** ("cute", "carino", "tenero", "kawaii"): the same planes and layers, but head 45 % of the
  height, legs 20 %, points rounded (`smooth=2, crisp=1`), eyes tall with a glossy gradient and one
  highlight, two colour families. Refined, not swollen: cheeks and paws have planes too.
- **Dark fantasy** (demon, undead, corrupted): 7 heads tall, thin joints, long hands, asymmetry (one
  horn broken, one arm larger); bone plates over torn cloth or `sheet`; `relief` `cracks`, `plates`,
  `strands` at `amount` .8; saturation low, one glow in the cracks, roughness .7.
- **Anime** (sword fighters, spirits): clean large planes, hair and cloth as 12 to 20 `blade`s in
  three lengths, two tones with a hard step (`soft` .05) instead of long gradients, coloured shadow.
- **Low poly**: `smooth=0`, `soft=0`, one colour for each face group, 500 to 3,000 triangles, no
  texture detail; the silhouette is everything.
- **Studs and blocks** (classic Roblox): `box` with `radius` .02 on a grid of whole studs, the studs
  picture at one scale on every part, no gradients across parts.
- **Towards realism** (animal, dinosaur): `skin` at `detail` 56 or more for the body, `form` for the
  skull, `relief` `scales`, `pebbles`, `wrinkles` in two sizes, saturation under 45 %, wet eyes with
  `eye`. Say that pores, real fur and scanned skin are beyond scripts.

## Before you call it finished

Look at `maya_views` and answer each with yes; every no is work to do.

1. Is it known in black at 80 pixels, with at least three points that leave the body?
2. Can I name top, side and under plane of head, chest and thigh?
3. Does every large piece have an edge that catches light?
4. Is there a clear front layer, middle layer and dark gap between them?
5. Are the sizes of repeated pieces really different, and do they follow one flow?
6. Would the face look dangerous, proud or sly (as the design says) without any colour?
7. Does nothing look like a balloon, a sausage or a button?
