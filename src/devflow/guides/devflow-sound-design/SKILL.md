---
name: devflow-sound-design
description: Make sound effects and simple background music with code through DevFlow's media_render, check them with media_look, and set them up in a game. Load it before you create any sound.
---

# Sound from code

A page with `window.soundtrack = async (ctx, seconds) => {...}` becomes a sound file when
`media_render` writes to `.wav`, `.mp3`, `.ogg` or `.m4a`. `ctx` is an OfflineAudioContext at
48 kHz. DevFlow gives every page `df.sound`; when the user opens the page alone it is missing.

```html
<!doctype html><meta charset="utf-8">
<script>
window.soundtrack = async (ctx, seconds) => {
  const S = df.sound, out = S.master(ctx);            // everything through the master
  S.suck(ctx, 0, { seconds: 0.6 }, out);              // the breath before
  S.thunder(ctx, 0.6, { seconds: 3 }, out);           // the crack and the roll
  S.impact(ctx, 0.6, { size: 1.6 }, out);             // the weight
  S.roar(ctx, 1.1, { size: 2.6, seconds: 1.8 }, out); // the creature
  S.electric(ctx, 0.8, { seconds: 1.6, volume: 0.15 }, out);  // life in the tail
};
</script>
```

| Call: `(ctx, at, options, out)` | Is |
|---|---|
| `master(ctx, {volume})` | returns the last node: glues layers, keeps the peaks in |
| `impact` `{size, debris, volume}` | crack, driven body, sub, falling debris, room; size .4 a punch, 1 a hit, 2 a boss |
| `thunder` `{seconds, near}` | torn crack, then a rumble that rolls |
| `electric` `{seconds, pitch}` | an arc that buzzes and spits |
| `roar` `{size, seconds, open}` | a throat: size .6 a cub, 1 a wolf, 2 a bear, 3 a monster; short `seconds` for a growl or a bark |
| `slash` `{seconds, metal}` | torn air and singing steel; `metal: 0` for claws and wind |
| `suck`, `riser` `{seconds}` | tension that ends exactly at `at + seconds`: `suck` breathes in, `riser` pulses faster |
| `braam` `{pitch, seconds}` | the low brass of a trailer, for a title or a reveal |
| `magic` `{pitch, notes, seconds}` | a cloud of glass and light |
| `taiko`, `kick`, `snare`, `hat` | drums |
| `whoosh`, `click`, `pop`, `coin`, `pluck`, `pad` | small things and interfaces |
| `tone`, `air` (filtered noise), `room(ctx, {seconds, wet}, out)`, `drive(ctx, amount, out)` | the parts to build your own: `from`, `to`, `glide`, `wave`, `attack`, `hold`, `fall`, `volume`, `pan`; `kind`, `q`, `panTo` |
| `music(ctx, seconds, {mood, bpm, root, drop, start, volume}, out)` | `epic` and `dark` as a film score (strings that drive, big drums, brass at `drop`), `happy`, `calm`; returns the time of every beat |

## Building an effect

One call alone sounds like a sample from a list. A sound people remember has **a before, a hit, a
body and an after**, and every layer has its own range:

| Layer | Range | From |
|---|---|---|
| before | rising | `suck`, `riser`, .3 to 1 s, then 20 to 60 ms of nothing |
| crack | above 2 kHz, under 40 ms | `thunder` short, `air` high, `click` |
| body | 80 to 800 Hz | `impact`, `roar`, driven `tone`s |
| sub | 30 to 60 Hz | `impact` size above 1, a sine that falls |
| character | what it is made of | `electric`, `magic`, `slash`, `roar`: quieter than you think |
| after | 1 to 3 s | debris, `room`, a second quiet crack, embers |

- Put the layers 5 to 30 ms apart, not on one point; spread the small ones left and right, keep low
  ones in the middle. Two layers in one range: cut one with `air`/filters or drop it.
- Low means large, high means small. Falling pitch means heavy or lost, rising means gained. Silence
  before a hit makes it twice as loud.
- No scales, no beeps, no lone sine tones in a fight; `coin` and `pop` belong to interfaces.
- An action that repeats needs three to five versions: vary pitch by up to 6 percent, length and
  volume a little. The game picks one at random.
- Keep interface sounds under 150 ms and quiet; keep the loudest thing in the mix rare.
- Speech, real animals, engines and crowds are better as recordings: say so, and what to look for.

## Check

`media_watch` tells you what a listener would recognise, when each sound starts, the tempo and the
loudness, and shows the wave and the pitches:
the attack stands at the start, nothing is cut off at the end, the peak stays under -1 dB, and
the pitches lie where you meant them. Ask the user to listen, and never describe how it sounds.
Effects about -16 LUFS or by peak, background music around -20 under speech or effects.

In Roblox, sounds are uploaded by the user and used by asset id: hand over the files with the
names, lengths and places they are for, and set `Volume`, `RollOffMaxDistance`,
`PlaybackSpeed` variation and SoundGroups in the code.
