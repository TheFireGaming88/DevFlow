---
name: devflow-vfx
description: Design and build spectacular visual effects - slashes, explosions, auras, beams, portals, shock waves, magic, hatching and level-up effects - from custom animated 3D effect meshes, textures drawn with code, flipbook sheets and particles, with a preview film before anything goes into Roblox. Load it for any visual effect, 2D or 3D.
---

# Effects that feel like something

An effect is not a cloud of particles. It is a short story with force: something gathers, breaks
out, echoes and is gone. Particles alone look cheap; what people share are **meshes with moving
textures** as the body of the effect, with particles, light and camera around them.

## 1. Write the effect down

In `media/plan.md` or your answer, before any file:

- **What it says**: who does it, how strong, which element, what the player must read (where is it
  dangerous, when does it hit). One shape idea: crescent, spiral, column, star, ring, shards.
- **Colours in three values**: a core near white, a saturated middle, a dark, shifted edge (cyan to
  blue to violet; yellow to orange to dark red). One hue family and one accent. Never one flat colour.
- **The timing**, in seconds. This table is a strong start for a hit of about 1.2 s:

| Phase | Time | What | Moves like |
|---|---|---|---|
| Gather | 0 to .35 | whirl closing in, sparks drawn to the middle, light dims | slow, then faster |
| Break | .35 to .42 | flash, white core, star of needles, everything at its largest speed | two or three frames, nothing in between |
| Body | .38 to .8 | slash, dome, wave, column: the custom meshes | fast out, long brake (`ease.out`, Quint) |
| Echo | .5 to 1.2 | smoke, embers, second thinner ring, shards that fall | slow, with gravity or drag |
| Gone | overlapping | eaten away by noise, thinner, darker: never just fading together | each part at its own time |

The break is a contrast: something calm must come before it, and the biggest shape stays shortest.
Loops (auras, portals) breathe instead: two or three layers with different speeds (ratios such as
1 : 1.6 : 2.3), so that nobody sees the repeat.

## 2. Effect meshes, in Maya

`shapes` makes open meshes with texture coordinates that run with the movement: **u along it, v
across it**. So a texture that slides along u flows, and one that slides along v rises or spreads.

| Call | Is |
|---|---|
| `shapes.slash(name, radius=2, width=.7, sweep=200, lift=0, bow=0)` | the sickle of a blade, claw or tail, flat about y |
| `shapes.ring(name, inner, outer, height=0, tile=1)` | shock wave, magic circle, ripple |
| `shapes.shell(name, [(radius, height), ...], smooth=0, tile=1, twist=0)` | dome, cone, funnel, column of light, roar, shield, tornado |
| `shapes.ribbon(name, path, widths, twist=0, tile=1)` | trails, whirls (path from `shapes.coil`), lightning, tentacles of energy |
| `shapes.burst(name, count=14, length=2, width=.25, spread=180)` | needles of light: impact, crown, jet |
| `shapes.skin`, `shapes.tube`, `shapes.row(..., piece="crystal")` | solid parts: shards, rocks, ice, flame bodies |

```python
shapes.slash("Slash", 2.6, 1.1, 230, lift=0.5, bow=0.25)
shapes.ring("Wave", 0.6, 1.0, 0.12, tile=4)
shapes.shell("Dome", [(1, 0), (0.92, 0.38), (0.7, 0.71), (0.38, 0.92), (0.02, 1)], smooth=2, tile=3)
shapes.shell("Pillar", [(0.75, 0), (0.55, 1.2), (0.6, 4.5)], smooth=3, tile=2, twist=60)
shapes.ribbon("Whirl", shapes.coil(1.5, 3.2, 2.2, radius_to=0.35), 0.6, tile=2)
shapes.burst("Burst", 22, 2.4, 0.28)
for name in ("Slash", "Wave", "Dome", "Pillar", "Whirl", "Burst"):
    shapes.save(name, FOLDER + "/media/fx/" + name + ".obj")
```

They are open and single-sided on purpose: `maya_check` calls that holes, here it is right. Keep each
under about 600 triangles. Make a shape of your own when none fits: any rows of points become a
band with `shapes.ribbon` or a surface with `shapes.loft`. Without Maya, build the same with parts,
beams and particles, and say what the meshes would add.

## 3. Textures

White on transparent, coloured in the game. `df.effect(canvas, kind, {seed, repeat, density,
sharp})` draws, for meshes: `slash`, `streaks`, `energy`, `flame`, `trail` (no seam along u); for
particles: `glow`, `spark`, `smoke`, `shock`. Your own with `df.paint` and `df.clouds`.

- 512 x 512, or 1024 x 256 for long meshes. Edges across v reach zero, or the mesh shows its border.
- Large, middle and fine structure together; much black. Grey mush reads as fog, so sharpen.
- **Flipbook**: `df.sheet(canvas, 8, (g, p, size, i) => ...)` draws 64 frames into a square sheet,
  each with its origin in its middle: smoke that rolls, a flame that licks, a flash that cracks.
  Movement in the frames plus movement of the particle is what makes a few particles enough.

```html
<!doctype html><meta charset="utf-8"><style>body { margin: 0 } canvas { display: block }</style>
<canvas id="c" width="1024" height="1024"></canvas>
<script>
  const puffs = [3, 8, 21].map((seed) =>
    df.effect(Object.assign(document.createElement("canvas"), { width: 128, height: 128 }), "smoke", { seed }));
  df.sheet(c, 8, (g, p, size) => {
    const grow = df.ease.out(p), fade = 1 - df.span(p, 0.3, 1, df.ease.linear);
    for (let k = 0; k < 11; k++) {                     // lumps of all sizes that roll out and part
      const own = (n) => df.noise(k * 3.7, n);
      const angle = own(1) * 12, far = size * own(2) * (0.08 + 0.2 * grow);
      const wide = size * (0.2 + 0.26 * grow) * (0.7 + 0.7 * own(3));
      g.save();
      g.globalAlpha = df.span(p, 0, 0.06) * df.clamp(fade * 1.6 - own(4) * 0.6);   // not all at once
      g.translate(Math.cos(angle) * far, Math.sin(angle) * far + size * (0.05 - 0.1 * p));
      g.rotate(angle + (own(5) - 0.5) * p * 4);
      g.drawImage(puffs[k % 3], -wide / 2, -wide / 2, wide, wide);
      g.restore();
    }
  });
</script>
```

## 4. See it before it goes into the game

`df.stage` plays the meshes with their textures on a page: tune the timing here, where a change
takes seconds. `stage.effect(file, options)`; from frame to frame change `at`, `turn`, `scale`
(one number or three), `alpha`, `scroll` `[u, v]`, `gone` (0 to 1: eaten away by noise), `edge` (1 glows
at the rim, for domes), `ends` (`[.1, .2]`: fades at the first and last v), `hot` (core) and `cold`,
`power`, `visible`. Models come in with `stage.load`.

```html
<!doctype html><meta charset="utf-8"><style>body { margin: 0; background: #111 }</style>
<canvas id="c" width="1080" height="1080"></canvas>
<script>
  const map = (kind, w = 512, h = 512, o = {}) =>
    df.effect(Object.assign(document.createElement("canvas"), { width: w, height: h }), kind, o);
  window.ready = (async () => {
    const stage = await df.stage(c, { sky: ["#2b2f63", "#0d0b22"], bloom: 0.45, middle: [0, 1.6, 0], size: 3.6 });
    const whirl = await stage.effect("fx/Whirl.obj", { map: map("streaks", 1024, 256), cold: "#3fd8ff" });
    const pillar = await stage.effect("fx/Pillar.obj", { map: map("flame", 1024, 512), cold: "#a03cff", ends: [0, 0.35] });
    const wave = await stage.effect("fx/Wave.obj", { map: map("energy", 1024, 256), cold: "#4a6bff" });
    const dome = await stage.effect("fx/Dome.obj", { map: map("energy", 1024, 512, { seed: 4 }), edge: 0.7, cold: "#5a7bff" });
    const burst = await stage.effect("fx/Burst.obj", { map: map("trail", 512, 128), at: [0, 1.5, 0], cold: "#ff8ae8" });
    const slash = await stage.effect("fx/Slash.obj", { map: map("slash", 1024, 256), at: [0, 1.4, 0], cold: "#ff4fd8" });
    const { in: gather, out, linear } = df.ease, span = df.span;
    df.play((t) => {
      const g = span(t, 0, 0.45, gather), r = span(t, 0.45, 0.8, out), f = span(t, 0.65, 1.4, linear);
      whirl.turn = [0, -t * 560, 0]; whirl.scroll = [-t * 1.5, 0];
      whirl.scale = [1.7 - 0.7 * g, 0.4 + 0.7 * g, 1.7 - 0.7 * g];
      whirl.alpha = span(t, 0, 0.15) * (1 - span(t, 0.45, 0.7)); whirl.gone = 0.9 * span(t, 0.42, 0.7);
      for (const part of [pillar, wave, dome, burst]) part.visible = t > 0.45;
      pillar.scale = [1.6 - f, 0.3 + r, 1.6 - f]; pillar.scroll = [t * 0.4, -t * 1.8]; pillar.gone = f;
      wave.scale = [0.5 + 4 * r, 1 + 2 * r, 0.5 + 4 * r]; wave.alpha = 1 - span(t, 0.55, 1.1); wave.scroll = [t * 0.3, 0];
      dome.scale = 0.7 + 2 * r; dome.alpha = 0.8 * (1 - f); dome.gone = f;
      burst.scale = 0.4 + 1.1 * span(t, 0.45, 0.6); burst.alpha = 1 - span(t, 0.52, 0.72);
      slash.visible = t > 0.7; slash.turn = [0, -140 + 280 * span(t, 0.7, 1), -18]; slash.gone = 0.95 * span(t, 0.85, 1.25);
      stage.draw({ yaw: 30, pitch: 14 });
    });
  })();
  window.soundtrack = (ctx) => { df.sound.riser(ctx, 0, { seconds: 0.45, volume: 0.3 }); df.sound.impact(ctx, 0.45, { volume: 0.8 }); df.sound.whoosh(ctx, 0.7, { seconds: 0.35 }); };
</script>
```

`media_render` it as a clip, then `media_watch` with `start` and `end` around the break and 9 to 12
frames. The canvas has the size you render. Ask: do I feel the hit? Is there a frame that would make a cover? What is the same size or
the same colour too long? Make the loudest part louder and the rest quieter; repeat until the
clip is worth showing, then send it to the user with the effect.

## 5. In Roblox

Meshes come in through Studio's importer, textures as images: the user uploads them once (or you do,
where the connected Studio has a tool for it) and you use the asset ids. Per part of the effect:

- **MeshPart** with `Material = Neon` and a colour for solid light; or `Transparency = 1` with a
  `Decal` or `Texture` that carries the drawn picture. `Texture` slides with `OffsetStudsU/V` and
  tiles with `StudsPerTileU/V`; `Decal` has `UVOffset` and `UVScale`. The documentation does not say
  how they lie on every mesh: **try one in a playtest and capture two moments** before you build
  the rest on it. If it does not slide there, turn and scale the mesh, or use a Beam.
- For a part that needs glow and cut-out edges: `SurfaceAppearance` with `AlphaMode` transparent,
  `EmissiveMaskContent`, `EmissiveStrength` and `EmissiveTint`.
- **Beam**: ribbons between two attachments, `TextureSpeed` moves the picture, `Width0/1`,
  `CurveSize0/1`, `LightEmission = 1`. **Trail** for what is really swung.
- **ParticleEmitter**: `FlipbookLayout` `Grid2x2`, `Grid4x4` or `Grid8x8` with `FlipbookMode`; `Squash`,
  `Drag`, `Acceleration`, `ZOffset`, `Brightness`; `LightEmission` 1 adds light, 0 covers (smoke).
  `Rate = 0` and `:Emit(n)` for hits. Size and transparency always as sequences, never constant.
- A `PointLight` that jumps up in the break and falls in .3 s; a camera shake under .25 s, small.

```lua
local TweenService, Debris = game:GetService("TweenService"), game:GetService("Debris")

-- One mesh of an effect: grows fast, brakes long, vanishes at its own time.
local function play(template: MeshPart, at: CFrame, life: number, from: number, to: number, spin: number)
	local piece = template:Clone()
	piece.Anchored, piece.CanCollide, piece.CanTouch, piece.CanQuery, piece.CastShadow = true, false, false, false, false
	piece.CFrame, piece.Size = at, template.Size * from
	piece.Parent = workspace
	local grow = TweenInfo.new(life, Enum.EasingStyle.Quint, Enum.EasingDirection.Out)
	TweenService:Create(piece, grow, { Size = template.Size * to, CFrame = at * CFrame.Angles(0, math.rad(spin), 0) }):Play()
	local fade = TweenInfo.new(life * 0.6, Enum.EasingStyle.Quad, Enum.EasingDirection.In, 0, false, life * 0.4)
	local picture = piece:FindFirstChildWhichIsA("Decal")
	TweenService:Create(picture or piece, fade, { Transparency = 1 }):Play()
	Debris:AddItem(piece, life + 0.1)
	return piece
end
```

Play effects on the client: the server sends one event with place and kind. Let two or three pieces of
the same mesh follow each other by .05 s, a little turned and larger: it looks like far more work.
Cheap: at most about ten meshes and 60 to 100 particles for a big hit, few large transparent layers
over each other, all of it removed at the end; on phones half of that.

Playtest it, capture gather, break, body and echo, and compare with the preview film. Distance, sky
and brightness of the real place change everything: raise `Brightness` or darken the colours there.
