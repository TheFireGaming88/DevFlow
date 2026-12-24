---
name: devflow-video-director
description: Direct, animate, cut and score videos with DevFlow's media tools - game trailers, teasers, short vertical clips, intros, showcases, motion graphics. Load it before you plan or make any video.
---

# Directing a video

You have footage (the user's files, `media_record` of Studio, Roblox or Maya), captures
(`media_collect`), scenes you draw as pages (`media_render`), a cutting table (`media_edit`) and
eyes (`media_look`). You have no generator for realistic film or voices.

## 1. Decide, in a file

`media/plan.md`: who watches, where, the one thing they should feel or do at the end, and a shot
list. Every row: time, what is seen, movement, words on screen, sound. Read it as a viewer: if
a row could go without loss, it goes.

| Kind | Size | Length | Shape |
|---|---|---|---|
| Trailer | 1920x1080 | 30 to 60 s | hook, world, what you do, rising variety, biggest moment, title and call |
| Teaser | 1920x1080 | 8 to 15 s | one question, one strong picture, title |
| Short clip (Shorts, TikTok, Reels) | 1080x1920 | 7 to 25 s | result first, then how, ends where it began so that it loops |
| Showcase | 1920x1080 | 15 to 40 s | whole, details, in use, whole |
| Intro | 1920x1080 | 2 to 4 s | one movement, one sound |

- **The first two seconds** show the best or strangest thing in motion. No logo, no fade from
  black, no "welcome".
- **Rhythm**: change something every 1 to 3 seconds (shot, size, text), faster towards the peak,
  then half a second of stillness before the biggest moment.
- **Sizes alternate**: wide, close, medium. Two similar shots in a row look like a mistake.
- **Movement goes on across a cut**: if the eye is on the right at the end of a shot, the next
  one starts there. Cut in the middle of a movement.
- **Words**: at most five at once, on screen long enough to read twice (0.35 s for each word plus
  0.5 s), inside the middle 80 percent; in vertical clips keep the lowest fifth and the right
  edge free, buttons lie there.
- Most people watch without sound: the story must work mute. Sound makes it land.

## 2. Get the pictures

Best first: gameplay the user recorded, then `media_record`, then captures and model renders,
then drawn scenes. Real footage of a game always beats an abstract animation about it. If a shot
needs footage that does not exist, build the moment in Studio, film it, or tell the user exactly
which 5 seconds to record.

For `media_record`: take one picture first (`seconds: 0`), read off the edges of the 3D view, and
pass them as `crop`. The window must stay visible. For a camera move in Studio, start a tween of
`workspace.CurrentCamera` (CameraType Scriptable), then film. Shoot a second longer at each end.

## 3. Draw scenes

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

## 4. Sound

One page makes the soundtrack of the whole video (see devflow-sound-design):

```html
<!doctype html><meta charset="utf-8">
<script>
window.soundtrack = async (ctx, seconds) => {
  const hall = df.sound.room(ctx, { seconds: 2, wet: 0.2 });
  df.sound.music(ctx, seconds, { mood: "epic", bpm: 120, drop: 2, volume: 0.7 });
  df.sound.riser(ctx, 0, { seconds: 2 }, hall);
  for (const cut of [2, 4, 6]) df.sound.impact(ctx, cut, { volume: 0.6 }, hall);
  for (const move of [3.8, 5.8]) df.sound.whoosh(ctx, move, { seconds: 0.4 }, hall);
};
</script>
```

Choose the tempo so that cuts fall on beats: at 120 bpm a beat is 0.5 s and a bar 2 s. Every cut
that matters gets a sound, every word that flies in a small one, and silence before the peak. If
the user has a track they may use, use that and cut to it.

## 5. Cut and look

`media_edit` joins the clips (cuts by default; a `join` of 0.2 to 0.5 s only where time or place
changes), lays titles as `layers`, and mixes `sounds`. Give all footage the same `look`, e.g.
`eq=contrast=1.06:saturation=1.12`. 16:9 footage in a vertical clip: `fit: "cover"` when the
subject is in the middle, else `"blur"`.

Then `media_look` on the finished file, and on the first two seconds with 9 frames. Ask of every
frame: where do I look, is it readable at the size of a phone, is it better than nothing? Check
against the plan: length, cuts on the beats, no black or frozen part that is not meant, loudness
near -14 LUFS. Fix the weakest shot first, twice. Hand over the file, a still for the cover, and
what footage of the user would lift it most.
