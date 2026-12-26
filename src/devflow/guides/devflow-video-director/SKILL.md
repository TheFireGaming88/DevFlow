---
name: devflow-video-director
description: Direct, animate, cut and score videos with DevFlow's media tools - game trailers, teasers, short vertical clips, intros, showcases, motion graphics. Load it before you plan or make any video.
---

# Directing a video

You have footage (the user's files, `media_record` of Studio, Roblox or Maya), captures
(`media_collect`), scenes you draw as pages (`media_render`), a cutting table (`media_edit`), and
eyes and ears (`media_look`, `media_watch`). You have no generator for realistic film or voices.

## 1. Find the hook first

A viewer who scrolls decides within the first second. Everything else in the video is worth
nothing if that second is ordinary, so it is made first, on its own.

Write in `media/plan.md`:

1. **One sentence**: who stops scrolling for this, and what do they feel at the end? "Players of
   pet games, 9 to 16: I need that dragon." Not two feelings, one.
2. **Five hooks, really different**, each as: what is seen at 0.0 s, what moves, up to five words
   on screen, the sound. Take them from different rows:

| Hook | What the viewer thinks | Example for a pet game |
|---|---|---|
| Result first | how did that happen? | the finished giant dragon lands on the camera |
| Question | what is the answer? | "Which egg is worth 1,000,000?" over three eggs |
| Contradiction | that cannot be true | the weakest pet beats the boss in one hit |
| Loss or danger | will it survive? | 3 s on the clock, the bridge breaks behind the player |
| Rarity or number | I want one | "1 in 10,000" and the egg cracks |
| Before and after | what a change | grey block, cut on the beat, the refined creature |
| Challenge | I could do that | "You have 7 seconds. Find the fake." |
| Strange picture | what am I looking at? | a capybara as big as the map, asleep |

3. **Judge them** as a stranger with the sound off: understood in half a second? a question left
   open? never seen like this? possible with the material there is? Take the best, say in one line
   why, and keep the second best: it is the alternative opening you offer the user.

A hook is a **promise**: the video must answer it, late enough to keep people, and completely.
Never promise what the game does not have; players leave and say so.

## 2. Build it to hold

| Part | Vertical, 7 to 25 s | Trailer, 30 to 60 s | What it does |
|---|---|---|---|
| Hook | 0 to 1.5 s | 0 to 3 s | the strongest picture, already moving; no logo, no fade, no "welcome" |
| Promise | to 3 s | to 8 s | what is at stake; the question stays open |
| Rise | most of it | two or three waves | each shot tops the last; something new every 1 to 2.5 s |
| Turn | about 70 % | about 70 % | the unexpected: a failure, a reveal, half a second of silence |
| Payoff | 1.5 to 3 s | 5 to 8 s | the promise kept, bigger than expected, held long enough to enjoy |
| Call | last 1 to 1.5 s | last 3 to 5 s | one thing to do, name of the game readable, or the loop back to the start |

Then the shot list. Every row: time, what is seen, size (wide, close, detail), movement, words,
sound, and **why the viewer stays for the next one**. If you cannot fill in the last column, the
shot goes. Sizes: trailer 1920x1080, vertical 1080x1920, both when both are wanted, composed for
each and never just cropped.

- **Something new** means a new shot, a new size, a word, a turn of the camera or a hit in the
  music, not a slow zoom. Faster towards the turn, then half a second of stillness, then the peak.
- **Sizes alternate**; two similar shots in a row look like a mistake. Cut in the middle of a
  movement, and start the next shot where the eye already is.
- **Subject first**: one thing per shot, large, bright against dark or the other way round. If a
  thumb covers it, it is too small.
- **Words**: at most five at once, long enough to read twice (0.35 s for each word plus 0.5 s),
  inside the middle 80 percent; in vertical video keep the lowest fifth and the right edge free,
  buttons lie there. Words say what the picture cannot; they never describe it.
- **Mute and loud**: most watch without sound, so the story works mute. With sound, every cut that
  matters lands on a beat and the hook has a sound of its own in the first 0.2 s.
- **Players** want to see play: what I can do, get, become. Show the reward, the enemy's size
  beside a player, the rare thing. Others need the feeling: scale, humour, tension, beauty.
- **Loop** (vertical): the last picture flows into the first, so that it is watched twice.
- Fashions of a platform change faster than this guide: when it matters and you can search the web,
  look up what works there now, and note where you read it.

## 3. Get the pictures

Best first: gameplay the user recorded, then `media_record`, then captures and model renders,
then drawn scenes. Real footage of a game always beats an abstract animation about it. If a shot
needs footage that does not exist, build the moment in Studio, film it, or tell the user exactly
which 5 seconds to record.

For `media_record`: take one picture first (`seconds: 0`), read off the edges of the 3D view, and
pass them as `crop`. The window must stay visible. For a camera move in Studio, start a tween of
`workspace.CurrentCamera` (CameraType Scriptable), then film. Shoot a second longer at each end.

A model from Maya can act in the video itself: save it with `shapes.save(names, file)`, then
`df.stage` lights, turns and films it on a page, with effects around it (see devflow-3d-modeling
and devflow-vfx). A turning model with a reveal effect is a stronger hook than a still.

**A scene with actors** is stronger than any turning model: two figures, a blow, an answer. `df.scene(data, figures,
clips)` plays shots, actors, clips and faces from one JSON (`clip-player/scenes/clash.json` and `pages/scene.html` in the
library are a finished duel; devflow-animation tells how to direct one). `df.shots(list)` is the camera alone, for any
page with a stage: each shot has its length, a camera that starts and stops with weight, a hand that holds it, and may
follow a joint of an actor. The same file plays in the game through `Director.luau`.

What a director decides for every shot, before any number:

| Decision | Ask | Typical |
|---|---|---|
| Whose shot is it? | who has the power now? | low camera: power; high: lost; at eye level: with them |
| Size | place, action or feeling? | wide, then medium, then face; never the same size twice |
| Lens and distance | pressed or lonely? | 28 to 34 degrees from afar: calm, noble; 50 to 65 from near: wild, fast |
| Side | where does everyone look? | the hero always looks to the same side; cross that line only on purpose |
| Movement | what does it reveal? | push in: it matters; pull back: how small; track: speed; still: before the blow |
| Light | where does the eye go? | rim behind the subject, background darker or one hue away |
| Cut | why now? | on the movement, on a look, on the beat; the last frame points to the next |

## 4. Draw scenes

One page for each scene, at the size of the video, rendered with `media_render`. Everything is a
function of time, so any frame can be drawn alone. `df` is there in every page.

```html
<!doctype html><meta charset="utf-8">
<style>
  body { margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #0b0d1c; color: #fff;
         font: 900 210px/0.95 "Segoe UI", system-ui, sans-serif; }
  canvas, h1 { position: absolute; inset: 0; }
  h1 { display: grid; place-content: center; margin: 0; text-align: center; letter-spacing: -0.03em; }
</style>
<canvas id="sky" width="1920" height="1080"></canvas>
<h1 id="title">CREATURE CLASH</h1>
<script>
  const g = sky.getContext("2d");
  const letters = df.split(df.fit(title, 1540));          // no wider than the middle 80 percent
  df.play((t) => {
    g.globalCompositeOperation = "source-over";
    const glow = g.createRadialGradient(960, 620, 0, 960, 620, 1100);
    glow.addColorStop(0, "#5b2bd6"); glow.addColorStop(1, "#0b0d1c");
    g.fillStyle = glow; g.fillRect(0, 0, 1920, 1080);
    g.globalCompositeOperation = "lighter";
    for (let i = 0; i < 140; i++) {                       // embers, nearer ones larger and faster
      const near = df.noise(i, 3), y = 1080 - ((t * (60 + 260 * near) + i * 97) % 1200);
      const x = df.noise(i, 7) * 1920 + Math.sin(t * 1.5 + i) * 30 * near;
      g.fillStyle = `rgba(255, ${120 + 100 * near}, 60, ${0.25 + 0.5 * near})`;
      g.beginPath(); g.arc(x, y, 1 + 5 * near ** 3, 0, 7); g.fill();
    }
    const push = df.span(t, 0, 3, df.ease.linear), hand = df.shake(t, 10 * (1 - df.span(t, 0.3, 1)));
    title.style.transform = `translate(${hand.x}px, ${hand.y}px) scale(${1 + 0.06 * push})`;
    letters.forEach((letter, i) => {
      const p = df.span(t, 0.1 + i * 0.03, 0.45 + i * 0.03, df.ease.back);
      letter.style.transform = `translateY(${(1 - p) * 160}px) scale(${df.mix(1.8, 1, p)})`;
      letter.style.opacity = df.span(t, 0.1 + i * 0.03, 0.2 + i * 0.03);
    });
  });
</script>
```

- `df.span(t, start, end, df.ease.back)` is the progress of a move from 0 to 1; eases: `out`,
  `in`, `inOut`, `snap`, `back`, `bounce`, `linear`. Nothing moves at one speed, nothing starts at
  the same instant: offset by 30 to 80 ms.
- Always at least three depths that move by different amounts, and a slow push of the camera
  (3 to 6 percent in a shot).
- `df.shake`, `df.noise`, `df.clouds`, `df.split(element, "words")`, `df.fit(element, width)`, `df.paint`,
  `df.mix`.
- A picture in a scene is an `<img src="shots/1.png">`; footage is `<video data-at="0.5"
  data-from="12" src="...">` (starts at 0.5 s of the scene, 12 s into the file).
- Titles over footage: a page with no background, `transparent: true`, `.webm`, then a layer in
  `media_edit`.
- WebGL works too; three.js only if the project has it as a file, because pages have no network.
- Try a scene as pictures first (`at: 0.2`, `at: 1`): seconds instead of minutes.

## 5. Sound

One page makes the soundtrack of the whole video, from recordings (names: devflow-sound-design):

```html
<!doctype html><meta charset="utf-8">
<script>
const BAR = (60 / 88) * 4, HIT = 2 * BAR, CUT = 3 * BAR; // music-boss: 88 bpm, 2.73 s a bar
window.soundtrack = async (ctx, seconds) => {
  const S = df.sound, out = S.master(ctx);
  await S.load(ctx, "music-boss");
  const tune = S.song(ctx, "music-boss", { start: 0, seconds, db: -12, fade: 0.8 }, out);
  S.duck(tune, [HIT], { db: -14, attack: 0.02, hold: 0.4, release: 1 });
  await S.cues(ctx, [ // [second, name, options]: the loudest moment of the sound falls on that second
    [HIT - 0.07, "riser-air", { db: -10, until: HIT - 0.06 }], // cut off: a breath of silence
    [HIT, "impact-heavy", { db: 2 }], [HIT, "boom", { db: -1 }], [HIT + 0.5, "debris", { db: -9 }],
    [CUT, "whoosh-heavy", { db: -8 }],
  ], out);
};
</script>
```

Choose the music first, read its tempo, and plan the shots in bars: every cut on a bar or a beat, the
drop on the strongest picture. Another mood is another piece, changed on a cut. What matters gets a
sound that says what it is made of (metal, stone, water), every word that flies in a small one, and
the peak gets silence before it. Music 8 to 12 dB under the blows. After `media_render`, measure:
the first 0.1 s of a blow at least 12 dB above the 0.3 s before it. If
the user has a track they may use, use that and cut to it.

## 6. Cut, then watch it as a stranger

`media_edit` joins the clips (cuts by default; a `join` of 0.2 to 0.5 s only where time or place
changes), lays titles as `layers`, and mixes `sounds`. Give all footage the same `look`, e.g.
`eq=contrast=1.06:saturation=1.12`. 16:9 footage in a vertical clip: `fit: "cover"` when the
subject is in the middle, else `"blur"`.

Make the **first three seconds** before the rest and `media_watch` them. If they would not stop
you, take the second hook and compare the two. Only then build the whole.

Watch the finished file with `media_watch` (see devflow-watching). It shows the frames that matter
and tells you when the picture starts to move, dead stretches, cuts beside the beat, how loud it
is and whether it loops. Then answer in writing, honestly:

1. At 0.5 s: what do I see, what do I want to know? At 3 s: why am I still here?
2. The weakest two seconds: which are they? Cut or replace them, do not decorate them.
3. Is the promise kept, and is the payoff the biggest moment of all?
4. Every word readable at the size of a phone, no line outside the safe area?
5. Everything marked WEAK gone, or on purpose with a reason?

Fix the worst thing first, watch again, two or three rounds. `critic` watches it too, as somebody
who scrolls. Hand over the video, a still for the cover that carries the hook, the second opening
as an alternative, and which 5 seconds of real footage would lift it most.
