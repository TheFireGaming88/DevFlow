---
name: devflow-image-design
description: Design thumbnails, covers, banners, logos, game icons, posters, and draw textures and particle sprites with code through DevFlow's media_render. Load it before you make any image or texture.
---

# Pictures from code

`media_render` writes a page of the project as `.png`, `.jpg` or `.webp`. Use HTML, CSS, SVG and
canvas; `df` is there in every page (`df.paint`, `df.noise`, `df.clouds`, `df.normals`, `df.span`,
`df.mix`). There is no image generator: strength comes from real captures, big shapes and type.

## Thumbnails, covers, banners

1. **One second, one idea.** Finish the sentence "a stranger sees ... and wonders ...". One
   subject, one emotion or question. Everything else supports it or goes.
2. **Get the real subject.** `media_collect` brings captures of Studio and Maya into the project;
   take a new one from a strong angle if needed: low and close, face or weapon towards the
   viewer, against a plain colour so that it can be cut out. For Maya, `maya_views` with
   `only: true` and `size: 1280`.
3. **Two or three different compositions**, small and quick (one page with a class for each, or
   three pages). Different means another arrangement, not another colour.
4. Look at them with `media_look`, which also shows the size people really see. Pick one, finish it.

What makes them work:

- The subject fills 40 to 70 percent of the height, off centre, cut by an edge if that adds force.
- Three values: dark, middle, light, and the subject differs from what is behind it. If it does
  not read in grey, colour will not save it.
- Separate it: a rim light, an outline of 6 to 12 px, a glow or a darkened background behind it.
- Two colours that oppose each other and one accent. Saturated subject, calmer background.
- Text: none to four words, never what the title already says, 15 to 25 percent of the height,
  heavy weight, thick stroke or solid plate, at most two lines. Nothing in the lower right corner
  of a YouTube thumbnail: the duration covers it.
- Lead the eye: rays, a diagonal, a look, an arrow, all pointing at the one thing.
- Depth: blurred foreground pieces, sharp subject, soft background.

```html
<!doctype html><meta charset="utf-8">
<style>
  body { margin: 0; width: 1920px; height: 1080px; overflow: hidden; position: relative;
         background: radial-gradient(circle at 68% 48%, #ffd23f, #ff6a13 45%, #7a1030 100%); }
  .rays { position: absolute; inset: -60%; opacity: .22;
          background: repeating-conic-gradient(from 0deg at 56% 49%, #fff 0 5deg, transparent 5deg 13deg); }
  .hero { position: absolute; right: 40px; bottom: -60px; height: 1080px;
          filter: drop-shadow(0 0 0 #fff) drop-shadow(0 0 6px #fff) drop-shadow(0 24px 40px #0009); }
  h1 { position: absolute; left: 80px; top: 90px; margin: 0; max-width: 900px; color: #fff;
       font: 900 250px/.88 Impact, "Arial Black", sans-serif; text-transform: uppercase; rotate: -4deg;
       paint-order: stroke; -webkit-text-stroke: 26px #1a0610; }
  h1 b { color: #ffe14a; }
  .shade { position: absolute; inset: 0; box-shadow: inset 0 0 320px #1a0610cc; }
</style>
<div class="rays"></div>
<img class="hero" src="shots/creature.png" alt="">
<div class="shade"></div>
<h1>Lvl <b>999</b></h1>
```

A capture on a plain background is cut out with canvas: read the pixels, set alpha by the
distance to the background colour with a soft edge, and draw it. Look at the edge at full size.

Sizes: Roblox experience thumbnail 1920x1080, game icon 512x512 (it is shown small: one face or
object, no text); YouTube thumbnail 1280x720 or larger at 16:9; vertical cover 1080x1920. Check
the limit of the place it goes to if the user names another one.

**Logos**: one idea, readable at 32 px and in one colour; draw it as SVG and hand over the SVG too.
Convert no text to outlines unless a font file is in the project; name the font.

## Textures

A texture must tile. Use `df.noise(x, y, seed, period)` and `df.clouds(x, y, seed, period)` with
whole periods (`[4, 0]` repeats across only), or shapes that wrap. Deliver colour, and a normal map with `df.normals` where the
light should catch relief (Roblox takes OpenGL normal maps, sizes up to 4096).

```html
<!doctype html><meta charset="utf-8">
<style>body { margin: 0 } canvas { display: block }</style>
<canvas id="wood" width="1024" height="1024"></canvas>
<script>
  df.paint(wood, (u, v) => {
    const plank = Math.floor(v * 4), edge = Math.min((v * 4) % 1, 1 - (v * 4) % 1);
    const bend = df.clouds(u * 4, plank * 5, 1, [4, 0]) * 0.35;              // tiles: 4 whole cells
    const grain = df.clouds(u * 4, (v * 4 + bend) * 14, plank, [4, 0], 3);
    const tone = 0.72 + 0.28 * grain - 0.12 * df.noise(plank, 2);
    const gap = df.clamp(edge * 40);                                          // dark between planks
    return [0.62 * tone * gap, 0.39 * tone * gap, 0.2 * tone * gap];
  });
</script>
```

For the normal map, a second page paints the height (grey), then `df.normals(height, target, 3)`.
Check every tiling texture on a page that shows it 2 by 2: no seam, no spot that repeats loudly.

**Particles**: white on transparent (the game tints them), soft edges that reach zero before the
border, 256 or 512 px. A flipbook is a grid of 2x2, 4x4 or 8x8 equal frames on a square texture:
draw frame `i` of `n` at time `i / n` and clip each to its cell.
