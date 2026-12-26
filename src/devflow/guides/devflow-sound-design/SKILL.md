---
name: devflow-sound-design
description: Choose, layer and time sound effects, music and ambience from DevFlow's recordings, for a video through media_render or for a game, and check that they fit what is seen. Load it before you add any sound.
---

# Sound

Sound comes from recordings: 102 effects in 251 takes, 14 loops of music, 7 places, all free of
duties. Sines and noise made in code are the cheap sound people know: use `sub`, `tone` and `air` only
under a recording, never alone. You cannot hear; you can choose by what is seen, time exactly and measure.

## 1. Spot first, choose second

Write a line for every event a viewer sees, before you look at any name:

| second | what is seen | made of | size, distance | feeling |
|---|---|---|---|---|
| 2.9 | the blade goes through the golem | steel, stone | huge, close | relief |

Then find a sound for each line with `media_sounds` (words in English or Italian, material before
mood). What is not in the table gets no sound; what is in it and stays silent is a decision. A sound
that says another material or size than the picture is worse than none.

## 2. Play them

```html
<!doctype html><meta charset="utf-8">
<script>
const BEAT = 60 / 165, HIT = 8 * BEAT; // music-battle: 165 bpm, the blow on bar 3
window.soundtrack = async (ctx, seconds) => {
  const S = df.sound, out = S.master(ctx);
  await S.load(ctx, "music-battle");
  const tune = S.song(ctx, "music-battle", { seconds, bar: 2, db: -5, fade: 0.6 }, out);
  S.duck(tune, [HIT - 0.36], { db: -46, attack: 0.04, hold: 0.33, release: 0.03 }); // the hole
  await S.cues(ctx, [ // [second, name, options]: the loudest moment falls on that second
    [HIT - 1.4, "accent-sheen", { db: 2 }],
    [HIT, "blade-cut", { db: 3, before: 0.02 }], [HIT, "impact-stone", { db: 2 }],
    [HIT, "boom", { db: -3 }], [HIT + 0.15, "debris", { db: -2, pan: 0.3 }],
  ], out);
};
</script>
```

| Call | Does |
|---|---|
| `cues(ctx, list, out)` | loads and plays a list; every time is the loudest moment, a riser's is its end |
| `play(ctx, at, name, options, out)` | one sound after `load`; starts at `at`, with `land: true` peaks there |
| `song(ctx, name, {start, seconds, bar, db, fade, fadeIn}, out)` | a loop of music or a place from any bar; gives `beats` and `bars` in seconds |
| `duck(tune, [seconds], {db, attack, hold, release})` | makes room for hits |
| `master(ctx)`, `room(ctx, {seconds, wet}, out)` | the last node; a hall |

Options: `db`, `pitch` (semitones), `rate`, `pan`, `panTo`, `until` (cut off at this second), `before`
(at most so many seconds ahead of the peak), `from`, `seconds`, `fade`, `fadeIn`, `low`, `high`
(filters in Hz), `room` 0 to 1 with `hall` in seconds, `reverse`, `take`. Takes change and vary by
themselves. A name can be a file of the project: `"media/sounds/own.ogg"`.

## 3. A blow

One **body**, one **low**, one **element**, one **tail**, all on one point. More layers make it smaller.

- What leads up to it lies 10 to 15 dB below and is cut 60 to 90 ms before; under music make a hole
  of 0.3 s in everything. The hole makes the hit, not the volume.
- The first 0.1 s must be at least 12 dB above the 0.3 s before it. Measure it.
- Some takes have a lead-in of up to 2 s (glass, thunder, fire): `before: 0.05` keeps it out of the hole.
- One blow in a scene is the biggest. Everything else stays 6 dB under it.

| Event | From the kit (dB beside the file's own level) |
|---|---|
| sword hits | blade-swing 0.12 s before, blade-cut or blade-clash 0, impact-body -4 |
| finishing cut | accent-sheen 1 s before, hole, blade-cut +3, impact-energy +2, boom -3 |
| punch | whoosh-light 0.1 s before, impact-punch 0; the last one impact-heavy, boom -4 |
| thrown against a wall | impact-stone, debris 0.1 s later -3, impact-body as he falls |
| power aura | magic-charge until the burst, magic-burst, then electric-arc or wind-gust -6 while it stands |
| summoning | magic-summon (hit 1.6 s in), then the creature's own sound |
| explosion | explosion-near or -big, debris +0.2 s; far away explosion-far, later than the light |
| lightning | hole, thunder-near {before: 0.05} on the flash, electric-zap where it lands |
| fire, ice, water | fire-ignite then fire-burst; magic-freeze then break-glass; water-big |
| heal, buff | magic-heal, magic-shimmer -3 |
| teleport | reverse until it goes, magic-teleport where it arrives |
| boss enters | impact-ground nearer and nearer (`low` 900, 2500, open), all out, roar-monster alone, music back on the bar |
| jump, landing | whoosh-cloth -4; the step of the ground, impact-ground -10 when heavy |
| walking | the step of the ground on every contact of the foot, -3, left and right a little apart |
| pet | pet-happy, pet-squeak, pet-bark; wings |
| click, open, buy | ui-click, ui-open, ui-buy; ui-coin one semitone higher for each coin |
| level, rare thing | ui-levelup with magic-shimmer; ui-rare, the picture opens 1.3 s in |
| won, lost, secret | sting-victory, sting-defeat, sting-secret, music out before |
| cut to a new place | whoosh-heavy -6 on the cut, the new bed fades in over it |
| title, reveal | riser, hole, braam or accent-hit with boom |

Close is dry, bright and in the middle; far is dull (`low` 1500), 12 dB down and in a `room`. Large is
the same sound lower (`pitch` -3 to -7), small higher. Panning follows the picture.

## 4. Music and places

- Take music by scene and tempo first, plan the pictures in its bars after, put the biggest moment on
  the strongest bar (`lift` in music.json). Change the piece on a bar, under a whoosh or a hole.
- Under action -5 to -8 dB, under speech -14, calm scenes 0. Every scene in a world has a bed
  (`bed-forest`, `bed-cave` ...) unless silence is meant. Not every second needs music.
- Styles with their recipes and a preview: the sound styles of the Repertoire (epic, anime battle, dark
  boss, horror, cute simulator, cartoon, neon, phonk, tavern).
  Realistic: real layers only, no music under short events, more bed and room, small things audible.

## 5. More sounds

`media_sounds` with `more: true` searches 3,200 CC0 effects of a film archive and, when the user agrees,
Wikimedia Commons, in English words. `take` fetches into the project and writes CREDITS.md. Look at
what came with `media_watch` before you use it: old recordings have hiss, long lead-ins and several
takes in one file (`from`, `seconds`, `low`). Licence CC BY: tell the user the credit they owe. Songs and
effects from other games, films or the web are somebody's: never take them. Speech and well-known
tunes are for the user to bring.

## 6. Check

1. `media_watch`: the wave starts at the event, nothing is cut off, peak under -1 dB, video -16 to
   -14 LUFS.
2. Render the effects without music and watch them again: is what it recognises at each second
   what the table of step 1 says? A stone hit heard as glass is replaced, not turned up. Magic,
   electricity and drawn sounds often have no name there; judge those by time and level.
3. Hits against the 0.3 s before them, each on its frame.
4. Tell the user what you chose for which moment, that you measured and could not hear it, and ask
   them to listen. Never claim that it sounds good.

## 7. In a game

Roblox: `library_get("sound-kit")` gives SoundKit.luau (takes in turn, distance, buses, music on the bar,
ducking, steps by ground, buttons). Two sources for ids:

- **The kit**: `media_sounds` `take`, the user uploads the files (.ogg, .mp3, .wav, .flac; under 20 MB and
  7 minutes; 100 free uploads in 30 days, 2,000 with a verified identity) and gives you the ids.
  Another owner's experience needs permission for each.
- **Creator Store**: free to use by id. Search in Studio with `search_asset`, or, when it finds no audio, with
  `AssetService:SearchAudioAsync(params)` (AudioSearchParams: SearchKeyword, AudioSubType Music or
  SoundEffect, MinDuration, MaxDuration), one page through `execute_luau`; choose by title, length and
  creator, prefer IsEndorsed, and play it in a test before you rely on it: ids can be private.

The server says what happened, clients play it. Repeated sounds need takes and spread. Limit how many
play at once. Give the player a volume for music, effects and interface. Other engines: copy the files,
same buses and levels.
