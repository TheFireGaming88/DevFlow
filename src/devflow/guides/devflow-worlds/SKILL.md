---
name: devflow-worlds
description: Build maps, lobbies, arenas, towns, jungles, mines and tycoon plots in Roblox in one clear style (studs, modern studs, modern Roblox, simulator, cartoon, dark fantasy, futuristic, anime, block-built, low poly, horror), dense with detail from the player's eye height and never bare. Load it for any map, world, scenery, terrain or lighting work in Studio.
---

# Maps that never look bare

A map fails when a player sees flat empty ground, one colour, box trees and a few stones. A map works when it
has **one style, one landmark, steps in the ground, and something small at every foot**. The kit does the
work; you plan, place, measure and look.

**A style is a way of building, a theme is a land.** Any style takes any theme: a dinosaur jungle in studs, a
town in horror. If the user names neither, ask once or take `modern-studs`. Never mix two styles in one map.

`library_get("world-kit")` gives all calls and options: work from that table. **Do not read the kit's source** (300 KB)
and do not copy it into the project; if one option is unclear, search for that one function. `library_style("world-modern-studs")` gives the numbers, the forbidden
things and the picture of a style: look at that picture before you start.

## 1. Plan, six lines, before the first part

1. Story in one sentence, and why each large thing is there.
2. Style, theme, size in studs. Start with 140 x 140; a larger map is several zones.
3. Landmark: one, seen from the spawn, 3 to 8 times a door's height (a door is 7.5).
4. Route: spawn, first view, choice, goal. Paths 8 to 12 wide, main street 12 to 20.
5. What must stay clear: play lanes, plots, arena floors, the view from the spawn to the landmark.
6. Five cameras (position and look-at): spawn, middle of the route, goal looking back, a side corner, and one
   from 40 studs up. The first four at a player's height, 8 to 12 above the ground.

## 2. Build in this order, one zone per call

1. `studio_install_kit("world-kit")`, then `kit.style(style, theme)` and `kit.light(style)`. Light first: colours
   are judged only under it.
2. **Ground**: `kit.ground` with hills 4 to 7, rim 6 to 9, every path, a raised plaza, a pond or river. Never a
   single flat part. Never a bare Baseplate: delete it.
3. **Back**: `kit.cliff` or `kit.mountain` behind the goal, `kit.waterfall`, then `kit.border` all round (its far
   mountains close the sky line).
4. **Landmark**, with more parts and contrast than anything else.
5. **Buildings and things** along the route with `kit.on(x, z, turn)`: something to look at every 15 to 25 studs.
   A thing never stands alone: crate with barrel and sack, bench with lamp and planter.
6. **Dressing**: `kit.dress` over the whole area, always last, with `keepClear` for line 5 of the plan.
7. **Air**: one particle layer (`kit.air`), one loop of sound (guide devflow-sound-design).

A ready place saves steps 2 to 6: `kit.place(parent, "town", { style = ..., theme = ..., add = function(root) ... end })`.
Change its text, seed, landmark and add your own things; do not hand over an example unchanged.

## 3. Layers a view needs

| Layer | What | Distance |
|---|---|---|
| Front | tufts, stones, a branch or post at the edge of the view, never across it | 0 to 20 |
| Middle | path, props, people, the action; the most detail and light | 20 to 80 |
| Goal | landmark, cliffs, large trees | 60 to 150 |
| Far | pale mountains or towers in the air | over 150 |

- Large, middle and small pieces about 1 : 4 : 12 in number.
- Three tints at least on every surface over 10 studs, neighbours 5 to 12 % apart; dark at the foot, light on top.
- No row of equal things at equal distance, no top edge straight for more than 12 studs (futuristic may).
- Studs are `Enum.SurfaceType.Studs` on Plastic blocks. They are square. Never build them from cylinders or
  spheres, never as a texture with circles.
- Sizes: step 1, fence 3.5, table 3, storey 9 to 11, lamp 9 to 13, jump up 5, gap 7.

## 4. Measure, look, repair

Repeat until everything is reached. Do not say "finished" before.

1. `kit.audit(root).text`. It must say FINISHED: bare ground 12 to 35 % at most, pieces and small parts per 100
   square studs, 4 to 6 heights of ground, 3 layers of size, no tint over 42 % of the ground, no default grey, no
   fake round studs, nothing loose, few floating groups. Every line with FIX says what to do. Numbers differ by
   style; do not lower them.
2. `screen_capture` from the five cameras of the plan, at least three of them at the player's height.
3. Put each picture beside the picture of the style and answer:
   - Is there a bare or one-colour area larger than 10 x 10 studs? Dress it, add steps, patches or props.
   - Can you see where to go? Is the landmark in the first view, and nothing large across it?
   - Would someone name the style from this picture alone?
   - What is the cheapest-looking thing? Rebuild or remove it, then ask again. At least three rounds.
4. `studio_check` as the last step of every map: it finds bare maps, round studs, parts that touch nothing,
   leftovers and meshes without texture. Repair what it names and run it again.
5. Walk the route in a playtest: stuck feet, holes, places to fall out, frame rate.

Then clean up: delete the Baseplate, old zones, test parts, the cloned kit and its folder in ServerStorage unless a
script of the game uses it. Everything of the map lies in one Folder per zone with a clear name.

Say honestly what you checked in Studio and what you did not.

## 5. Budget

- At most 25,000 parts for 200 x 200 studs, 12,000 to 18,000 for 140 x 140, and half of that for old phones:
  lower `budget` of dress, ground and border first, never the landmark.
- `StreamingEnabled` on (set by hand in Studio). Copies of a pattern carry the attribute `Copy`: export one, bring it
  back with `studio_import_model`, replace all with `kit.swap(root, name, meshPart)`.
- Hero pieces (a creature, a statue, a gate) come from Maya as textured meshes: guide for models, then
  `studio_import_model`.
- At most 60 lamps, 2 to 4 with shadows. Small parts cast no shadow and do not collide; the kit sets it.

These are values by judgement, not measured limits. Measure on a real phone.

## 6. Light

`kit.light(name)` sets Lighting, Atmosphere, Bloom, ColorCorrection, SunRays and Clouds; also `sunset night cave
deep`. In Studio choose LightingStyle Realistic by hand, a script cannot. If you change it: sun from the side, 15 to
50 degrees high; shadows coloured, never black; air lighter than what stands in it, so that shapes read; bloom
only on what glows; every glow has a thing that glows. In dark styles the stone must still be readable away from
the torches: raise Ambient, not the number of lamps.
