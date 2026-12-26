# Modern studs: creatures and warriors, the default

A hard, realistic body whose whole skin carries small square studs. The bar: people say "what a
beast" before they notice the studs. Finished models: `studded-rex` (two legs, tail), `studded-drake`
(four legs, wings), `studded-guardian` (a warrior). **Take the nearest one**:
`library_add_to_project` into `models/<name>`, `maya_run_script(file="models/<name>/model.py")`, edit its numbers, run the
file again. Faster and better than an empty scene.

## From the request to numbers

1. Look the real animal up: side, front, head. Write down, in parts of its hip or shoulder height, the
   numbers of the table, and where knee, heel and elbow point.
2. Make it stronger, not cuter: skull +15 %, jaw +20 %, neck root, chest and thighs +15 %, horns and
   claws 1.4 times. Never a larger eye.
3. One line each: idea, dark base, one accent, one glow.

| Measured on life | T-Rex (hip height 1) | Wolf, lion (shoulder 1) | Bear | Warrior (height 1) |
|---|---|---|---|---|
| Body | length 3.2, hip to snout 1.45 | chest to rump 1.05 | 1.3 | shoulders .3 to .36 wide, waist .17 |
| Head | skull .38, half as high | .38 | .4, wide | .14 to .16 |
| Chest : waist (depth) | .55 : .32, narrow | .45 : .28 | .6 : .5 | .19 : .13 |
| Legs | knee at .6, heel at .3 | elbow .5, wrist .2, heel .27 | elbow .5, flat feet | hip .5, knee .28 |
| Tail | half of the length, level | .5 | none | - |

## Sculpt high, bake down

`shapes.skin` with muscles as parts gives the fine body (20,000 quads and more); `shapes.paint` paints it,
bakes its forms into the normal map and leaves a light mesh. Detail costs nothing in the game.

- One skin for trunk, neck and tail; one per leg and arm; one each for skull and jaw. `detail`: trunk 150,
  head 100, leg 90, arm 50.
- **Spine first**: `{"path": [...], "radii": [(wide, high), ...], "planes": .8}`: the ribcage deep and narrow,
  the waist cut in to 60 %.
- **Then the muscles**, balls with three radii turned along the bone, `"mirror": True`: shoulder, breast, two
  long ones beside the spine, 4 ribs, thigh in three (it lies over the flank), calf, cords of the
  neck. `blend` .03 to .06 leaves the crease between them; the blend of the skin .1 to .16.
- **The face is plates, not sausages.** The skull skin gives volume, eye socket and mouth (`"cut": True`);
  over it lie `shapes.slab`s, hard bodies from 6 to 10 corner points: one brow plate that falls towards the nose and
  hangs over the eye, cheek plate, lip, muzzle, bridge, jaw plate, chin.
- **Eye**: a slit deep in the dark socket, 1/12 of the skull long, inner corner lower, `glow` 1.
- **Teeth**: `shapes.teeth` along the gum, roots inside the lip: two long fangs a side, the rest short, no two
  alike. Claws, thorns, small horns: `shapes.fang(name, root, tip, width, bend=)`. Never flat blades.
- **Feet stand**: toes with 2 knuckles each, claw tips at y = 0.

```text
shapes.slab("Brow_L", [(.13, 6.2, 5.98), (.36, 6.12, 5.82), (.24, 6.4, 5.62), (.76, 6.27, 5.12), ...], bevel=.035)
shapes.teeth("TeethU_L", gum, [.18, .3, .56, .24, .34, .5, .26, .32, .2], way=(0, -1, -.22), width=.21)
```

## Layers over it: three sizes

- Throat to hips: `shapes.bands(name, skin, path, count=12, lap=1.55, part=(108, 252), taper=1, point=.55)`: dark plates that
  wrap the body in a V, one over the next. `part` in degrees around, 0 = back (front on what stands).
- Armour the same way: `rim=.5, thick=.07` for lames of shoulder, chest `(-116, 116)`, thigh, shin;
  `shapes.band(name, skin, at, way, broad=.3)` for a shackle or bracer. Nothing floats: every plate follows the body or grows out of it.
- `shapes.row` of keeled plates down the spine (15) and beside it (10), `vary` .3; a crown of 4 `fang`s
  behind the jaw; `shapes.fur` for manes; one story: broken chain, scar, nicked blade.

## Paint

Fewer hues than you think: a dark base (60 %), its lighter tone on what faces up, one accent on the
plates, one glow. Copy `LIGHT`, `bones`, `belly`, `plate` of the library model. Layers in this order:

1. gradient of 3 or 4 dark tones, `#100f14` to `#292630`; on plates `"each": True`, dark root, lighter rim
2. painted light: `{"facing": (.35, 1, .45), "colour": lighter, "amount": .34}`, the same downwards with near black
3. `{"hollow": 1.2, "colour": near black, "amount": .85}`: dark gaps are what makes layers readable
4. `{"edge": 1, "colour": pale, "amount": .8}` on plates and slabs, .4 on skin
5. `{"relief": "studs", "size": s}` last

Head and body get a picture each (two calls of `paint`): the face stays sharp. `shade=.7, roughness=.86`.

**Studs**: thin square outlines, **one size on every part**, face, horns, plates, wings and paws too, free
are only eyes, teeth and claws. Size: length of the body without tail / 28 (`studded-rex` .24). Without `size`
30 go along the longest side. Never round, never thick, never larger on one part than on another.

## Parts that move

`split` parts a skin at its joints after painting, `join` makes one object of each part that moves:

- `paint(..., split={"Trunk": {"Neck": (joint, way), "Tail1": (joint, way)}, "Plate": "Trunk"})`: what lies
  beyond the joint in that direction is the new part; plates go with the part they stand on.
- `shapes.join("Rex_Head", ["Head", "Horn*", "Eye_*"], pivot=(0, 5.9, 4.3), parent="Rex_Neck")`, parents
  first. Jaw, head, neck, arms, thighs, shins, feet, 2 or 3 pieces of tail: 12 to 20 objects.

## The check: compulsory

1. Clay (`maya_views`, `style: "clay"`) from the side, beside the picture of the real animal: hip, head and tail at
   the right height, waist cut in? Then front and face. No paint before this is right.
2. Painted: `maya_views` beside the picture of the style (`library_styles`). Name the cheapest-looking
   thing, fix it, three times.
3. Forbidden, unless the user wants it cute: big head or eyes, white eyeballs, smile, balloon limbs,
   sausages as brows or lips, equal tubes, plastic gloss (roughness under .6), one flat hue, round or large
   studs, floating plates, feet without toes, neon over large areas.
4. At most 9,000 triangles; every part that should move is an object with its pivot.
