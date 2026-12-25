---
name: devflow-worlds
description: Design and build environments, maps, lobbies and levels in Roblox that look finished at once - floating islands, ruins, cities, villages, forests, volcanoes, underwater ravines - out of thousands of tinted blocks with real light, depth and one landmark. Load it for any map, world, scenery, terrain or lighting work in Studio.
---

# Worlds people stop scrolling for

A map looks expensive for three reasons: **one clear picture idea, thousands of small decisions in the
surfaces, and light that explains itself**. A map looks cheap when big single-coloured boxes stand on a flat
baseplate in noon light. Everything below serves the first and avoids the second.

**Start from the kit.** `library_get("world-kit")` has builders for cliffs, islands, trees, ruins, houses,
towers, neon blocks, lava, coral, light and air, and seven finished worlds. Take the nearest world, then change
story, landmark, palette and route. Never hand over an example unchanged.

## 1. Plan: ten lines before the first part

Write them down in `media/plan.md` or in your answer:

1. **Story in one sentence.** What happened here? ("A kraken pulled a ship into a ravine.") Every object must be
   able to answer "why is this here".
2. **Landmark.** One. Seen from the spawn, on a third of the picture, three to eight times as high as a house
   door, with an outline nobody confuses: a ring gate, a sword in chains, a windmill, a tree.
3. **Route.** Spawn, first view, choice, reward. The player walks from dark to light or from narrow to wide.
4. **Three layers of depth.** Near: dark, large, cut off by the frame (branch, post, edge of rock). Middle: lit,
   the most detail. Far: pale outlines in the fog.
5. **Palette in numbers.** Two families that oppose each other (blue rock, orange light) and one accent under
   5 % of the picture. Each material is a ramp of 4 to 7 tints, not one colour.
6. **Where the light comes from.** One main light and a list of lamps. Every glow has a thing that glows.
7. **Shapes.** Which one leads: upright slabs, hexagons, round clumps, crooked lines? Repeat it in three sizes.
8. **Size** in studs, the spawn, the borders and how they are hidden (cliff, fog, fall, water).
9. **Part budget** (table in section 5).
10. **Cameras.** Three or four fixed views (position and look-at) that you will use for every check.

## 2. Build in this order

1. **Grey masses first.** Ground, cliffs, landmark, three layers, with 20 to 50 boxes. Capture it. If it does
   not work as a grey outline, no detail will save it.
2. **Light preset** next, before detail: `kit.light("ancient-ruins")` or your own table. You judge colour only
   under the final light.
3. **Large pieces** with WorldKit (cliff, island, terrace, basalt, ground).
4. **Landmark**, with more parts and more contrast than anything else.
5. **Middle pieces**: trees, houses, columns, bridges, rocks at every foot where something meets the ground.
6. **Small pieces**: tufts, chips, moss, vines, lanterns, cables, signs. In groups, with empty places between.
7. **Air**: particles, shafts of light, mist in the low places.
8. **Severe review** (section 9), then fix the worst three things, then capture again.

```lua
local kit = require(folder.WorldKit)
local rock = kit.palette({ "#3f3d5c", "#6f6f90", "#b8aeb0" }, 7)
kit.light("floating-islands")
kit.island(parent, CFrame.new(0, 60, 0), { radius = 26, depth = 42, ramp = rock, tufts = 0.7, seed = 3 })
kit.tree(parent, CFrame.new(-6, 60.4, 6), { height = 32, style = "broad", clump = 90, seed = 6 })
kit.bridge(parent, Vector3.new(26, 61, 0), Vector3.new(52, 54, 4), { width = 6, sag = 3 })
```

Build in Edit mode with `execute_luau`, one zone per call, each zone its own Folder with a fixed name that the
script empties first. So you can repeat a zone without doubling it. The same `seed` gives the same zone.

## 3. Rules for blocks

- **Large, middle, small** in about 1 : 4 : 12 in number. Large 8 to 30 studs, middle 2 to 6, small 0.2 to 1.5.
  A surface with only one size looks like a toy.
- **Nothing is quite straight.** Rock tilts 2 to 4 degrees and turns up to 9, planks 2, masonry 1, machines 0.
- **Depth, not paint.** A wall gets slabs that stand 0.3 to 1.5 studs in front of each other. Real edges catch
  light; coloured stripes do not.
- **Tints.** Neighbours differ by 5 to 12 % in brightness, and lean a little warm or cold. Dark at the foot,
  light at the top.
- **Outlines step and overhang.** The top edge of a cliff, a wall or a roof never runs in one line for more
  than 12 studs.
- **Bigger near, fewer far.** What the player touches gets 0.2 stud detail; at 150 studs one block of 6 studs is
  enough.
- **Every meeting place is covered**: stones where a wall meets ground, moss on ledges, foam where water lands,
  roots at a trunk.
- **Overlap instead of touch.** Two faces in the same plane flicker. Shift one by 0.05 studs or turn it.
- **SmoothPlastic** for the block look. Add one or two materials where they tell something (WoodPlanks, Slate,
  Glass, Neon). Many materials together look like a sample board.

**Terrain or parts?** Terrain is good for large natural ground, for water to swim in and for places far from
the camera; it is cheap and collides well. Parts are good for style, straight edges and anything close. A
strong mix: Terrain for the wide base, block cliffs, paths and rocks where the player looks. Colour Terrain with
`Terrain:SetMaterialColor` so that both belong to one palette.

## 4. Sizes for a character of about 5 studs

| Thing | Studs | Thing | Studs |
|---|---|---|---|
| Door | 4 to 5 wide, 7 to 8 high | Path for two | 8 to 10 wide |
| Room height | 10 to 13 | Main street | 20 to 30 wide |
| Step | 0.6 to 1 high, 1.5 to 2 deep | Bridge | 5 to 8 wide |
| Fence, parapet | 3 to 3.5 | Table, counter | 3 |
| Jump up | 7 at most, plan 5 | Jump across a gap | plan 6 to 8, hard at 10 |
| Street lamp | 11 to 14 | House, two floors | 16 to 20 to the eaves |

The way must read without a sign: lighter ground, lamps every 25 to 35 studs, an opening that frames the next
goal. Keep fighting areas clear: at least 40 studs across, no small colliding things, cover 4 or 7 high.
Decoration does not collide (`CanCollide = false`); the kit's kind `detail` does that. Test steps, bridges and
shelves by walking in a playtest: rough ground catches feet, so put an unseen smooth collider over a path that
bumps more than 1 stud.

## 5. Performance

| Place | Parts in view of one place | Lamps near the player | With shadows |
|---|---|---|---|
| Phone first | 3000 to 5000 | 6 to 10 | 0 to 1 |
| Mixed | 6000 to 10000 | 10 to 20 | 2 |
| Showcase | 10000 to 15000 | 20 to 40 | 4 |

These are starting values by judgement, not measured limits; the seven examples have 6,800 to 14,500 parts, so
lower `budget` for phones. Measure on a real phone: the MicroProfiler and the
performance stats in Studio tell more than a count.

- Everything anchored. `CanTouch` off everywhere, `CanQuery` and `CastShadow` off for small parts (the kit does
  it). Few long shadows look better than a thousand tiny ones.
- **StreamingEnabled** on, set by hand in Studio on Workspace: scripts cannot change it. One Model for each piece,
  about 50 to 400 parts, so that it comes and goes as a whole. `Model.LevelOfDetail = StreamingMesh` gives far
  models a cheap stand-in; it has no collision.
- **What repeats becomes a MeshPart.** Thirty equal lanterns or trees: build one, export it, bring it back as one
  mesh, copy it. Same mesh and material are drawn together.
- Avoid unions for decoration: many different unions cost memory and shade badly. Blocks or meshes are better.
- Few transparent parts on top of each other, above all in front of the camera.
- Set `Parent` last, and move many parts with a Model and `PivotTo`.

## 6. Light: numbers for seven worlds

`Lighting.Technology` cannot be set by a script and is old; in Studio choose `LightingStyle` Realistic for
these looks, and switch on `PrioritizeLightingQuality` for a showcase. The presets set the rest.

| World | ClockTime | Brightness | Ambient / Outdoor | Atmosphere: density, haze, colour | Bloom: intensity, size, threshold | Contrast, saturation |
|---|---|---|---|---|---|---|
| block-ravine | 13 | 1.6 | #1c3a5e / #3f7f9c | .42, 2.2, #4fb6cf | .9, 36, .95 | .16, .18 |
| floating-islands | 16.6 | 3 | #6a7a9c / #8fa6c8 | .32, 1.6, #cfe4f7 | .45, 28, 1.1 | .10, .14 |
| ancient-ruins | 17.3 | 3.2 | #4c4a3e / #7c7a5c | .38, 2.1, #e8cf98 | .6, 32, 1.05 | .14, .10 |
| neon-city | 0 | .6 | #2a2148 / #2c2a55 | .36, 1.8, #3a2a66 | 1.1, 40, .9 | .20, .22 |
| cute-village | 15.4 | 2.8 | #8a7f98 / #a59cb8 | .28, 1.3, #ffe4ea | .5, 30, 1.05 | .05, .12 |
| haunted-forest | .6 | 1.1 | #1c2740 / #2f4266 | .48, 2.6, #4a6690 | .8, 34, .95 | .18, -.08 |
| volcanic-arena | 18.2 | 1.2 | #3a1f22 / #54303a | .40, 2.4, #6a2c22 | 1, 38, .92 | .20, .12 |

- **The sun comes from the side or from behind** the landmark, 15 to 40 degrees high. Turn the world or change
  `GeographicLatitude` until the shadows fall towards the player's side. Noon is flat.
- **Shadows have a colour**: `Ambient` cold when the sun is warm, and the other way round. Never grey, never black.
- **Fog is a layer, not a wall.** The far islands keep 20 to 40 % of their contrast. `Atmosphere` hides the old
  `FogEnd`; use one of them.
- **Bloom** only on what glows. If white walls bloom, raise the threshold.
- **Lamps**: warm `PointLight`, range 14 to 26, brightness 1 to 2.5, always inside a visible lantern. Light the
  way, the door and the landmark, and leave dark between them.
- **DepthOfField** for menus, trailers and still pictures. In play keep `NearIntensity` at 0 and `FarIntensity`
  under .3.
- **Wet street**: long thin neon plates on the ground, transparency .8 to .95, drawn out towards the viewer below
  each sign. The engine does not mirror signs by itself.
- **Shafts of light**: thin neon planks, transparency .93, coming down from the hole the light comes through.

## 7. Air and sound

- One particle layer that fits the story, slow and small: motes in sun, bubbles, embers, fireflies, leaves, rain.
  10 to 60 a second for an area; `kit.air` has them ready. Mist lies low and is large and faint.
- Let something move in every view: sails, water, a flag, a lantern that swings. Move it on the client with
  TweenService, not each frame on the server.
- Sound makes a place real: one loop for the whole zone (wind, city, sea), two or three 3D sounds at their source
  (fall, fire, sign that hums) with `RollOffMaxDistance` 40 to 90, a rare single sound every 10 to 30 seconds, and
  `SoundService.AmbientReverb` that fits (Cave, Forest, City). See the guide devflow-sound-design.

## 8. What each of the seven worlds is good for

| World | Idea to keep | What usually goes wrong |
|---|---|---|
| block-ravine | one colour family for each depth, bright to dark, a reveal at the bottom | all depths in one blue; creature too dark to read |
| floating-islands | stepped undersides, falls into clouds, pale far islands | cones without steps; no far layer |
| ancient-ruins | light through a broken ring, broken outlines, roots | yellow over everything; columns in front of the landmark |
| neon-city | narrow street, signs across, light on the wet ground | everything glows; no dark walls between |
| cute-village | pastel roofs, round clumps, humpback bridge, low contrast | washed out light; saturated grass |
| haunted-forest | outline of the house on the moon, warm windows in blue | black without colour; fog hides the house |
| volcanic-arena | dark crust with thin bright cracks, cold edge light on stone | a sheet of yellow; red shadows, red light, red rock |

## 9. Severe self-review

Take `screen_capture` with a camera position and look-at: from the spawn, from the middle of the route, from
above, close at a wall, and one view the player should never reach. For every picture:

1. Squint. Do three layers and one landmark remain? Can you see at once where to go?
2. Is there any bare flat plane larger than 10 by 10 studs? Any wall with one tint? Break it up.
3. Any row of equal things at equal distance? Change size, turn, gap, or take one away.
4. Does something float, stick through, flicker, or end in the air? Look below and behind.
5. Does every glow have a source and every source light something near it?
6. Are the darkest places still coloured? Is only the light source white?
7. Put a 5-stud figure into the view: doors, steps, rails, windows right?
8. What is the cheapest-looking object in the picture? Rebuild or remove it. Then ask again.
9. Walk the route in a playtest: stuck feet, holes, places to fall out, frame rate.

Say honestly what you checked in Studio and what you did not.

## 10. What makes a map look cheap

- A flat green baseplate, or a square edge of the world that can be seen.
- One colour for each material, pure colours (#00ff00), or all colours at once.
- Noon light, grey shadows, no fog, or fog so thick that nothing is behind it.
- Trees made of a cylinder and a ball. Houses made of one box and a wedge.
- Free models of five styles next to each other.
- Detail spread evenly. Busy everywhere is as dull as empty everywhere.
- Neon on everything, bloom on white walls, lens effects that hide a weak scene.
- Doors for giants, stairs for ants.
- Surfaces with a loud texture whose repeat can be counted.
- Text signs that explain what the place should have shown.
