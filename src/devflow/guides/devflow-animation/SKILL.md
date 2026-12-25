---
name: devflow-animation
description: Make polished animations - idles, runs, attacks, sword combos, emotes, pet hops, flying creatures, assembling machines, doors, chests, camera moves - as data that plays in Roblox and can be previewed as film before it goes into the game. Load it for any animation or movement, of characters, creatures or objects.
---

# Movement with weight

Polish is not more keys. It is poses that read, uneven timing, parts that follow each other, and a
frozen moment where the force lands. Decide those four before the first number.

## The way

1. **Say it in one line**: who moves, how heavy, how do they feel, what must the player read (when does it
   hit, when may I act again)?
2. **Look into the library**: `library_get("clip-player")` has five finished R15 clips (fighting stance, run,
   heavy punch, blade combo, power rise), pages for a pet hop, a dragon flight and an assembly, and the
   Luau player. Copy the nearest and change it: that is faster and better than from nothing.
3. **Three to five key poses**, each strong enough for a picture: line of action through the whole body, hips
   and chest turned against each other, weight clearly on one foot, hands never at the same height.
4. **Timing**: write the seconds between the poses. Long, short, long: never even.
5. **Followers**: `lag` for chest, head, arms, hands, tail, ears, cloth (table below).
6. **Render** the page as a sheet of ten moments and as a clip, look, change numbers, look again. Two rounds.
7. **Into the game**, with events for sound, trail and damage, and a playtest at real camera distance.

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
  `pose(...)`, `root.at`, `root.turn` and `point(joint, place)`; `df.trail` draws the band a weapon sweeps.
- **A model of your own**: `stage.load(file, {only: "^Wing_L"})` for each part, `df.rig(things, joints)`; the
  pages `bounce`, `flight` and `assemble` of the clip-player show it with a pet, a dragon and a statue.
- Render it with `media_render` as a clip of one or two loops, then look at 10 frames with `media_watch`. Ask at
  every frame: does this pose read in black? At the hit: do I feel it? In the loop: where is the seam?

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
