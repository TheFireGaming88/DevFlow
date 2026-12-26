---
name: devflow-animation
description: Make polished animations - idles, runs, attacks, sword combos, emotes, pet hops, flying creatures, assembling machines, doors, chests, camera moves, cutscenes - in realistic, anime, cartoon, exaggerated or heavy style, as data that plays in Roblox and can be previewed as film before it goes into the game. Load it for any animation, movement or cutscene, of characters, creatures or objects.
---

# Movement with weight

Polish is not more keys. It is poses that read, uneven timing, parts that follow each other, and a
frozen moment where the force lands. Decide those four before the first number.

## The way

1. **Say it in one line**: who moves, how heavy, how do they feel, what must the player read (when does it
   hit, when may I act again)?
2. **Look into the library**: `library_get("clip-player")` has eleven finished R15 clips (stance, run, punch,
   blade combo, flurry, smash, power rise, knocked back, cartoon jump, two walks), a cutscene, pages for a pet hop,
   a dragon flight and an assembly, and the Luau players. Copy the nearest and change it: that is faster and better than from nothing.
3. **Choose the style** (table below) from the game, not from habit, and keep it for everything in that game.
4. **Three to five key poses**, each strong enough for a picture: line of action through the whole body, hips
   and chest turned against each other, weight clearly on one foot, hands never at the same height.
5. **Timing**: write the seconds between the poses. Long, short, long: never even.
6. **Followers**: `lag` for chest, head, arms, hands, tail, ears, cloth (table below).
7. **Render** the page as a sheet of ten moments and as a clip, look, change numbers, look again. Two rounds.
8. **Into the game**, with events for sound, trail and damage, and a playtest at real camera distance.

## Five styles

`"style"` in the clip bakes them in, the same in the preview and in Roblox; poses and seconds must fit too.

| `style` | Between the poses | Past the end | Holds | For |
|---|---|---|---|---|
| `realistic` | soft in and out, .15 s and more | 0 to 3 degrees | none, weight shifts | story, horror, simulation |
| `anime` | 2 to 3 frames | small, then dead still | .1 to .3 s, a poster each | fights, abilities |
| `cartoon` | long wind-up, 4 frames | far, one swing back | anticipation .3 s | pets, simulators, emotes |
| `exaggerated` | huge arc, hangs at the top | far | after the blow .3 to .5 s | ultimates, bosses |
| `heavy` | slow up, fast down | sinks on, shivers | weight on one foot | golems, mechs, giants |

Why something looks mechanical, and what cures it:

- **Everything starts and stops together**: offset the joints (`lag`), and let each one arrive at its own time.
- **Straight ways**: add a key in the middle, off the line; hands and feet draw arcs.
- **Same time for every pose**: write the seconds between the poses in a row; no two alike.
- **Feet that slide or float**: give `feet` keys `[s, [x, y, z], [pitch, yaw, roll]]` and the legs follow by themselves.
- **Mirrored body**: turn hips against chest, one hand higher, weight on one leg.
- **Stiff hair and cloth**: bones of their own and `ClipPlayer.loosen`; never keys by hand.
- **Too many keys**: take out every one whose absence nobody sees. Four good poses beat twelve middling ones.

## Numbers that work

| Move | Wind-up | Action | Hold | Settle |
|---|---|---|---|---|
| light cut | .1 to .15 s | .07 to .1 s | hit stop .04 | .2 s |
| heavy hit | .3 to .5 s | .06 to .1 s | hit stop .08 to .1 | .5 to .8 s |
| jump | .12 s down | flies | .08 at the top | land in 1 frame, .25 s up |
| breath, idle | | 1.6 to 2.4 s loop | | |
| run, R15 | | .5 to .65 s for two steps | | |
| wing beat | up .55 | down .4 of the beat | | small .3 s, dragon 1 to 1.4 s |
| interface, item | .05 s | .12 to .18 s | | overshoot 5 to 12 % |

- **Order**: hips first, then chest (+.03 s), shoulder, elbow, hand (+.1 s), weapon last. Tail, ears, hair and
  cloth +.05 to .15 s and past the end before they rest.
- **Wind-up goes the other way** and is bigger than you think. No wind-up: only for a surprise.
- **Past the target**: the pose after the hit goes 10 to 20 degrees further than the hit itself.
- **Hit stop** freezes both figures while flare and shake run on. Without it nothing is heavy.
- **Arcs**: hands, feet and tips travel on curves. Give the middle of a swing a key of its own.
- **Volume** in soft things: lower means wider (`[1.17, .74, 1.17]`), stretched on the way, normal at the top.
- **Never still**: in a hold the breath goes on, 1 to 3 degrees.
- A loop ends where it starts, also in speed: equal first and last key, no stop at the seam.

## A clip

```json
{
  "length": 1.6, "loop": true,
  "tracks": {
    "LowerTorso": { "at": [[0, [0, -0.12, 0]], [0.8, [0, -0.2, 0]], [1.6, [0, -0.12, 0]]] },
    "UpperTorso": { "turn": [[0, [6, 24, 0]], [0.8, [9, 24, 0]], [1.6, [6, 24, 0]]] }
  },
  "lag": { "Head": 0.15 },
  "events": [[0.8, "breathe"]]
}
```

`turn` in degrees, `at` in studs, `scale`; a third value in a key names the way to the **next** key: `linear`,
`in`, `out`, `inout`, `snap`, `back`, `hold`; without one the curve runs smoothly through all keys.
Joints are the names of R15 parts (`LowerTorso`, `UpperTorso`, `Head`, `LeftUpperArm`, ...); the figure looks
to -Z as in Roblox. Creatures and machines bring joints of their own: `{Wing: ["Body", [x, y, z]]}`.

## See it

```html
<!doctype html><meta charset="utf-8"><style>body { margin: 0; background: #000 }</style>
<canvas id="c" width="960" height="720"></canvas>
<script>
  // a guard that breathes, then a quick straight punch
  const guard = { hips: [0, 26, 0], chest: [8, 10, 0], right: [52, 0, 14], left: [70, 0, -18], bend: [96, 0, 0] };
  const punch = df.clip({
    length: 1.1, loop: true,
    tracks: {
      LowerTorso: { at: [[0, [0, -0.14, 0]], [0.22, [0, -0.24, 0.12], "in"], [0.3, [0, -0.2, -0.4]], [0.38, [0, -0.2, -0.42]], [1.1, [0, -0.14, 0]]], turn: [[0, guard.hips], [0.22, [0, 8, 0], "in"], [0.3, [0, 48, 0]], [0.38, [0, 50, 0]], [1.1, guard.hips]] },
      UpperTorso: { turn: [[0, guard.chest], [0.22, [4, -22, 0], "in"], [0.31, [12, 34, 0]], [0.4, [12, 36, 0]], [1.1, guard.chest]] },
      RightUpperArm: { turn: [[0, guard.right], [0.22, [10, 0, 26], "in"], [0.32, [92, 0, 4]], [0.41, [94, 0, 4]], [1.1, guard.right]] },
      RightLowerArm: { turn: [[0, guard.bend], [0.22, [118, 0, 0], "in"], [0.32, [6, 0, 0]], [0.41, [4, 0, 0]], [1.1, guard.bend]] },
      LeftUpperArm: { turn: [[0, guard.left], [0.3, [40, 0, -24]], [1.1, guard.left]] }, LeftLowerArm: { turn: [[0, guard.bend], [1.1, guard.bend]] },
      LeftUpperLeg: { turn: [[0, [34, 0, -6]], [0.3, [46, 0, -6]], [1.1, [34, 0, -6]]] }, LeftLowerLeg: { turn: [[0, [-38, 0, 0]], [1.1, [-38, 0, 0]]] },
      RightUpperLeg: { turn: [[0, [-12, 0, 8]], [0.3, [-34, 0, 8]], [1.1, [-12, 0, 8]]] }, RightLowerLeg: { turn: [[0, [-26, 0, 0]], [0.3, [-10, 0, 0]], [1.1, [-26, 0, 0]]] },
      Head: { turn: [[0, [-4, -30, 0]], [0.3, [-6, -70, 0]], [1.1, [-4, -30, 0]]] },
    },
    lag: { Head: 0.03, LeftUpperArm: 0.04 }, events: [[0.32, "hit"]],
  });
  window.ready = (async () => {
    const stage = await df.stage(c, { angle: 32, sky: { top: "#2f7fe0", horizon: "#bfe4ff", under: "#6a7290", clouds: 0.6 } });
    const hero = await df.figure(stage);
    const trail = await df.trail(stage, hero, punch, { joint: "RightHand", base: [1.2, 1.9, 0], tip: [1.6, 1.9, 0], from: 0.2, to: 0.33, cold: "#ffd98a", deep: "#ff8a2a" });
    df.play((t) => {
      const at = t % punch.length, kick = at < 0.32 ? 0 : df.clamp(1 - (at - 0.32) / 0.2);
      hero.pose(punch.at(t)); trail(at);
      stage.draw({ yaw: 130, pitch: 6, middle: [0, 2.7, -0.6], size: 3.6, time: t, shake: 0.08 * kick, ground: { colour: "#6f7a98", tiles: 1.24, cracks: 0 } });
    });
  })();
</script>
```

- `df.clip(data, joints?)` gives `at(t)`, `length`, `events`; `df.figure(stage)` is a ready R15 figure with
  `pose(clip.at(t), t)` (the time lets hair and cloth swing), `face("calm" | "shout" | "hurt" | "blink")`,
  `root.at`, `root.turn` and `point(joint, place)`; `{tone: "hue-rotate(200deg)"}` makes a rival of it.
  `df.trail` draws the band a weapon sweeps, `df.arc` the clean drawn cut of an anime blade.
- **A model of your own**: `stage.load(file, {only: "^Wing_L"})` for each part, `df.rig(things, joints)`; the
  pages `bounce`, `flight` and `assemble` of the clip-player show it with a pet, a dragon and a statue.
- Render it with `media_render` as a clip of one or two loops, then look at 10 frames with `media_watch`. Ask at
  every frame: does this pose read in black? At the hit: do I feel it? In the loop: where is the seam?

## Cutscenes: be the director

A cutscene is data: shots, actors, cues. `clip-player/scenes/clash.json` is a duel in seven shots; `pages/scene.html`
shows it, `Director.luau` plays the same file in the game.

```json
{ "shots": [
    { "long": 1.7, "eye": [[0, [-25, 1, 4]], [1.7, [-21.5, 1.4, 1.5]]], "look": [0, 4.2, 0], "angle": 33, "sway": 0.5 },
    { "long": 1.1, "eye": { "of": "hero", "joint": "LowerTorso", "off": [-7, -1.3, -2] }, "look": { "of": "hero", "joint": "Head" }, "angle": 45, "late": 0.06, "shake": 0.01 } ],
  "actors": { "hero": { "at": [[0, [0, 0, 9]], [1.7, [0, 0, 9], "linear"], [2.8, [0, 0, -3]]], "plays": [[0, "fight-idle"], [1.7, "run"]], "faces": [[1.7, "shout"]] } },
  "cues": [[1.7, "dash"]] }
```

1. **One line of story**, then a list: what does the viewer *learn* in each shot? A shot that tells nothing goes.
2. **Order of sizes**: wide (where are we), close (who, what do they feel), low or tracking (power, speed), profile
   (the hit), wide or over the shoulder (what it changed). Two alike in a row look like a mistake.
3. **Length**: 1.5 to 2 s to arrive, shorter and shorter towards the hit (.6 s), then the longest one. Silence and
   stillness before the blow make it large.
4. **The line**: every camera stays on one side of the two actors (here `x` below 0), so that left stays left: who runs
   left in the wide shot runs left in the tracking shot, and in the close-ups one looks left, the other right. Two
   shots in a row differ by 30 degrees or more, and no arm or stone of one hides the face of the other.
5. **Cut on movement**: the leap starts in one shot and lands in the next; the eye lands where it already was.
6. **Lens**: 28 to 34 degrees for faces, 45 to 60 low and near for power; `roll` 4 to 9 for tension, 0 for calm.
   Eyes on the upper third, room in the direction of the look, something near in front and something far behind.
7. **A camera has weight**: it starts late and stops late (`late`), a hand holds it (`sway`), it jumps only at hits.
8. **Look at it** as a sheet of 30 small pictures: is every one readable alone? Then as film. Move the actors, not only
   the camera. Dust, wind and light must live in every shot.
9. In the game: a skip button, copies of the characters instead of the players' own, players safe while it runs, the
   server decides the result. Under 10 s, and only at moments that matter.

## In Roblox

```lua
local ClipPlayer = require(ReplicatedStorage.Shared.ClipPlayer)
local punch = ClipPlayer.load(script.HeavyPunch.Value) -- the JSON, in a StringValue

local playing = ClipPlayer.play(character, punch, {
	onEvent = function(name: string)
		if name == "hit" then
			strikeEvent:FireServer() -- the server checks time, distance and target itself
		end
	end,
})
```

- `ClipPlayer.play` moves R15, the Bones of a skinned mesh and creatures without a Humanoid (set a PrimaryPart).
- `local rest = ClipPlayer.loosen(model, { Tail1 = { stiff = 90, drag = 8 }, Tail2 = { stiff = 60, drag = 7 } })`
  lets bones swing behind the body, on the client; `rest()` ends it. `stiff` 40 (silk) to 200 (stiff hair).
- For characters of players publish it: `ClipPlayer.toKeyframeSequence(clip, ClipPlayer.rig(character))` gives
  a KeyframeSequence that the user saves as an animation in Studio; then `Animator:LoadAnimation` with priority `Action` (attack),
  `Movement` (run), `Idle`. It then replicates and blends by itself. Say that this step needs their account.
- Run speed and stride belong together: `AdjustSpeed(speed / speedOfTheClip)`; otherwise the feet slide.
- Objects, doors, pets and machines: play them on the client; the server owns only place and state. Pets: one
  update for all of them, not one script each.
- Skinned models from Maya: joints and weights there (devflow-blender-to-maya names the commands), keys either
  in Maya or as a clip on the bones; export FBX, one animation for each file.
- Sound at every contact, trail only during the swing, dust at the feet, a small camera kick at the hit: see
  devflow-vfx. An animation without them looks half finished.

What works well goes back with `library_save`, with its timing in words, so that the next move of this
game has the same hand.
