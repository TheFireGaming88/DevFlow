---
name: devflow-lighting
description: Light and atmosphere in Roblox - choose the mood that fits the game, its style and its assets, set Lighting, Atmosphere, sky, clouds and post effects, place lamps, blend moods, zones, weather and day cycles, keep it readable and fast on phones. Load it for lighting, mood, atmosphere, fog, night, sunset, weather or a map that looks flat.
---

# Light and mood

Light decides what a place feels like before anybody sees a model. Choose it by purpose, not by taste.

## 1. Choose

1. Say in one sentence what the player should feel here and what they must see first.
2. Read the styles already chosen (world, models, interface, effects) and the light the place has now. The user's
   words win, then a style of the repertoire (`light-...`), then this table.

| Game or moment | Mood | With these styles |
|---|---|---|
| Simulator, tycoon, obby, long sessions | clear-day | simulator, studs, cartoon |
| Adventure, dinosaurs, trailer look | golden-hour, misty-dawn | modern studs, modern Roblox, low poly |
| Roleplay town, realistic, survival | overcast, golden-hour at the end | modern Roblox |
| Lobby, social, pets in the evening | violet-dusk, dream | simulator, anime, modern studs |
| Fighting, school, summer | anime-sky | anime, cartoon |
| City, race, club | neon-night | futuristic, neon glass UI |
| Boss, volcano, war | ember, storm | dark fantasy, modern studs |
| Dungeon, mine, castle inside | torchlight | dark fantasy, studs |
| Horror, chase | dread | horror |
| Night of any map | moonlight | all |
| Sea, aquarium | deep-water | all |
| Mutation event, swamp, laboratory | toxic | simulator, horror, futuristic |

3. A game has one main mood. Others are for zones and moments, and the way back is always the main one.
   Neighbour zones differ in ONE thing clearly: colour temperature, brightness or air.

## 2. Build, in this order

`studio_install_kit("light-kit")`, then `Light.set(mood, changes)`. Look with a capture at eye height after each step.

1. **Sun**: beside or behind the hero (`latitude`, `clock`), 15 to 50 degrees high. Behind the camera all looks flat.
2. **Shade**: Ambient and OutdoorAmbient in the opposite temperature of the sun. Never grey, never black.
3. **Air**: paler than what stands in it. Near, middle and far must be three values.
4. **Exposure**: a white wall in the sun keeps its texture, a dark corner keeps its form. Exposure before bloom.
5. **Lamps**: each comes from a thing one can see. They mark path, doors and goal, and nothing else.
6. **Post effects**: last and least. If it needs more than contrast .2, saturation .25 or bloom 1, the fault is above.
7. **Particles**: motes, mist, embers, rain, only near the camera and only what the mood needs.

`Lighting.LightingStyle` (Realistic or Soft) and `PrioritizeLightingQuality` hold for the whole place: Realistic for
lamps with real shadows, Soft for a flat classic look. Try to set them once in Edit; if Studio refuses it to a
script, tell the user where they are (Lighting, Properties). ShadowSoftness works only with Realistic.

## 3. Judge

Take two captures: the first view after spawning and the worst corner. Then check:

- In grey (saturation -1 for one capture) player, path and goal still stand apart.
- The brightest or warmest spot is where the player should go.
- Interface texts are readable over the brightest and the darkest view.
- Item colours that matter (rarity, team) are still told apart.
- `Light.check()` is empty. One BloomEffect, one ColorCorrectionEffect, one Atmosphere.

Change one value at a time and by a clear step. If the mood is right but a model looks bad, fix the model's colours.

## 4. In play

- Changes of light are the client's: `blend`, `zones`, `day`, `flash` from a LocalScript. The server only says which
  mood holds (an attribute on workspace), never sends values every frame.
- A change needs a reason and time: weather 4 to 8 s, zones 1.5 to 3 s, a hit under .5 s.
- At most two flashes in a second, never full white on the whole screen; give players a switch for flashes.
- A night must be played: 30 studs away from a lamp the ground is still readable.

## 5. Phones

Shadows of lamps cost most: on at most 24 near the paths, `Range` as small as the pool of light. Weak devices drop
lamp shadows, depth of field and rays by themselves, so the picture must work without them. Particles under 40 a second
for each emitter. Look once with a low graphics level in Studio. These are judgements: measure on a real phone.
