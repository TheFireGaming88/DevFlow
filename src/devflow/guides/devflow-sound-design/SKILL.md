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
  const hall = df.sound.room(ctx, { seconds: 1.6, wet: 0.25 });
  df.sound.whoosh(ctx, 0, { seconds: 0.45 }, hall);
  df.sound.impact(ctx, 0.4, { size: 1.2 }, hall);
  df.sound.magic(ctx, 0.5, { volume: 0.25 }, hall);
};
</script>
```

| Call: `(ctx, at, options, out)` | Options |
|---|---|
| `click`, `pop`, `coin` | `volume`, `pitch` |
| `whoosh` | `seconds`, `low`, `high`, `left`, `right`, `volume` |
| `impact` | `size` (2 is huge), `volume` |
| `riser` | `seconds`, `volume`: ends exactly at `at + seconds` |
| `magic` | `pitch`, `notes`, `volume` |
| `kick`, `snare`, `hat`, `pluck`, `pad` | `volume`, `pitch` / `notes` / `seconds` / `bright` |
| `tone` | `from`, `to`, `glide`, `wave`, `attack`, `hold`, `fall`, `volume`, `pan` |
| `air` (filtered noise) | the same with `kind`, `q`, `panTo` |
| `room(ctx, {seconds, wet}, out)` | returns a node to connect sounds to |
| `music(ctx, seconds, {mood, bpm, root, drop, start, volume}, out)` | `epic`, `happy`, `calm`, `dark`; drums and bass enter at `drop`; returns the time of every beat |

## Building an effect

- Three layers: **attack** (a click or burst under 30 ms, says what it is), **body** (tone or
  noise that says how big), **tail** (room or ring that says where).
- Low means large, high means small. Falling pitch means heavy or lost, rising means gained.
- An action that repeats needs three to five versions: vary pitch by up to 6 percent, length and
  volume a little. The game picks one at random.
- Keep interface sounds under 150 ms and quiet; keep the loudest thing in the mix rare.
- Water, voices, animals, engines and crowds sound poor when made this way: tell the user that
  a recording is better there, and what to look for.

## Check

`media_watch` tells you what a listener would recognise, when each sound starts, the tempo and the
loudness, and shows the wave and the pitches:
the attack stands at the start, nothing is cut off at the end, the peak stays under -1 dB, and
the pitches lie where you meant them. Ask the user to listen, and never describe how it sounds.
Effects about -16 LUFS or by peak, background music around -20 under speech or effects.

In Roblox, sounds are uploaded by the user and used by asset id: hand over the files with the
names, lengths and places they are for, and set `Volume`, `RollOffMaxDistance`,
`PlaybackSpeed` variation and SoundGroups in the code.
