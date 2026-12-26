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
- **At least eight layers for a big hit**, each with a job and a time of its own. One mesh with a glow
  is a beginner's effect. This table is a strong start:

| Phase | Time | Layers | Moves like |
|---|---|---|---|
| Gather | -.5 to 0 | sparks drawn in, light dims, small arcs, dust lifts | slow, then faster |
| Contact | 0 to .07 | two frames in black and white (`hit: 1`), then a flash: nothing else is seen | instantly |
| Break | .07 to .25 | flare, needles, bolt, first ring, `rush` and `fringe`, camera `shake` | largest speed |
| Body | .1 to .8 | wall or dome or slash meshes with `warp`, fire, second ring in the accent colour, a `wave` that bends the picture | fast out, long brake (`ease.out`) |
| Debris | .05 to 1.6 | splinters with gravity, long sparks in two colours, ground that cracks and glows (`heat`) | thrown up, fall |
| Echo | .4 to 2.5 | smoke lit by the fire, embers, arcs that jump again, cracks that cool | slow, with drag |

The break is a contrast: something calm must come before it, and the biggest shape stays shortest.
Every part goes in its own way (eaten away by `gone`, thinner, darker): never all fading together.
Loops (auras, portals) breathe instead: two or three layers with different speeds (ratios such as
1 : 1.6 : 2.3), so that nobody sees the repeat.

### The big ones: an effect as a scene

An ultimate, a boss entrance, a reveal: 4 to 12 seconds that take over the world. The library has seven
complete ones with sound and all their meshes: `library_get("effect-kit")`, pages `domain`, `cosmic`,
`clockwork`, `elemental`, `thunder`, `aura`, `pop`. **Start from the nearest**, change shapes, colours and
beats, and render it before you build anything in Studio.

| Beat | Share | What makes it look expensive |
|---|---|---|
| Hook | 5 % | the pose or the eyes, a cut-in, one sound |
| Take over | 15 % | the light of the world goes: sky to black or one colour, the figure keeps a thin coloured rim |
| Build | 40 % | big slow things and small fast things assemble on one beat; each new layer louder than the last |
| Silence | 5 % | everything folds into one point or one line; .15 to .4 s of nothing, also in the sound |
| Impact frame | 1 to 3 frames | black and white, the figure as a cut-out, ink splats or needles; never longer |
| Break | 10 % | the largest shape of all, the camera thrown back, splinters towards the viewer |
| Settle | 25 % | the world comes back changed: ground broken, smoke, dusk light, embers that float |

- **Cut the camera** at take over, impact and break: near, very wide, near. Between cuts it always moves a
  little; `roll` 5 to 12 degrees in the build.
- **Two colours and black.** A third colour is born only in the break.
- **Show the size**: camera low behind the figure's shoulder, the figure dark and large at the side with a
  rim of light, the effect far and as high as the sky. An effect alone on a floor is a sample, not a scene.
- **The figure plays along** (`df.figure`, clips of the clip-player, `face("shout")`): it winds up before,
  freezes at the impact, its hair and cloth answer. Half of the force of an effect is in the body.
- **A drawn style** (anime, cartoon): hard borders, ink splats, speed lines, shapes with an outline that
  shrink instead of fading; section 3 has auras and blade bands drawn picture by picture. **A lit style** (cosmic, clockwork): metal that reflects, thin rims, mist, stars.
- Give it back at the end: light, camera, and control to the player.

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

- `df.effect` for shapes, `warp` and `gone` for life: two layers of one texture at different speeds.
- 512 x 512, or 1024 x 256 for long meshes. Edges across v reach zero, or the mesh shows its border.
- Large, middle and fine structure together; much black. Grey mush reads as fog, so sharpen.
- **Flipbook**: `df.sheet(canvas, 8, (g, p, size, i) => ...)` draws 64 frames into a square sheet,
  each with its origin in its middle: smoke that rolls, a flame that licks, a flash that cracks.
  Movement in the frames plus movement of the particle is what makes a few particles enough.

- **Drawn like an anime**, new pictures on every second frame, with ink, flat steps of colour and shapes
  that split and curl. This is what separates an anime effect from a glowing texture:
  - `df.aura(canvas, t, {style, power, loop, front})` on a canvas 4 wide and 5 high: flames in tongues round a
    standing body. `style`: `super`, `spirit`, `cursed`, `fury`, `holy`; `power` 0 to 2; `front: true` the few
    flames before the body. Put it into the scene with `stage.sheet(canvas, {size: [7.8, 9.75], ahead: -1.4})`, a
    second one with `ahead: 1.6` for the front, and call its `renew()` after each drawing.
  - `df.arc(stage, {from, long, at, turn, radius, wide, sweep, style})` gives `show(t)`: the clean arc of a cut with a
    band of `water`, `fire`, `ice`, `shadow` or `wind`; the band alone is `df.band(canvas, t, {style, from, to, thin})`.
  - `df.flipbook(canvas, 4, (one, p) => df.aura(one, p * 1.33, {loop: 1.33}))` lays 16 of them on a sheet for a
    ParticleEmitter. `effect-kit/pages/sheet.html` makes the sheets for `EffectPlayer.aura` and `.mesh`.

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

`df.stage` plays the whole effect on a page: tune the timing here, where a change takes seconds.
It lights models as in a studio, adds light far above white and films it. `detail: .5` for drafts.

| Call | Gives, with fields to change from frame to frame |
|---|---|
| `await stage.load(file, {at, turn, scale, glow})` | a model with its normal, roughness, metal and glow pictures |
| `await stage.effect(file, {map, hot, cold, deep, power})` | an effect mesh: `at`, `turn`, `scale` (one number or three), `alpha`, `scroll` `[u, v]`, `warp` (0 to .3: it boils), `gone` (0 to 1: burnt away by noise), `edge` (1 glows at the rim), `ends` `[.1, .2]` (fades at first and last v), `visible` |
| `stage.particles({kind, count, at, box, way, spread, speed, drag, fall, wander, swirl, born, life, size, grow, stretch, hot, cold, power, alpha, loop, seed})` | `kind`: `spark`, `smoke`, `fire`, `debris`, `glow`, `flare`. Pairs such as `life: [.4, 1.1]` are ranges; `spread` in degrees about `way`; `born: [1, 1.05]` when it starts. Set `.time = t` in every frame |
| `stage.bolt({from, to, width, jag, branches, rate, cold, power})` | lightning; `.time`, `from`, `to`, `visible` |
| `stage.light({at, colour, power, reach})` | a lamp the effect brings: floor and models light up. `power` 1 to 3 |

`stage.draw({...})` takes the camera (`yaw`, `pitch`, `zoom`, `middle`, `roll`) and the film: `time`,
`shake` (0 to .2), `flash`, `hit` (black and white), `rush` (blur towards `rushAt`), `fringe`,
`waves: [{at, radius, width, power}]`, `exposure`, `bloom`, and
`ground: {colour, cracks, wet, heat, reach, hot, scale}`: a real floor whose cracks glow with `heat`.

```html
<!doctype html><meta charset="utf-8"><style>body { margin: 0; background: #05060c }</style>
<canvas id="c" width="1080" height="1080"></canvas>
<script>
  const HIT = 0.6, { span, clamp, ease } = df;
  const map = (kind, w = 512, h = 256, o = {}) =>
    df.effect(Object.assign(document.createElement("canvas"), { width: w, height: h }), kind, { repeat: 6, ...o });
  window.ready = (async () => {
    const stage = await df.stage(c, { sky: ["#3a1c2a", "#120a14", "#050308"], middle: [0, 1.5, 0], size: 3.4, angle: 32, lit: 0.35 });
    const blue = { hot: "#ffffff", cold: "#ff8a2a", deep: "#7a1408", power: 2.6 };
    const wave = await stage.effect("fx/Wave.obj", { map: map("streaks"), ...blue, warp: 0.12, ends: [0.1, 0.1] });
    const second = await stage.effect("fx/Wave.obj", { map: map("energy"), hot: "#ffffff", cold: "#ffd04a", deep: "#ff5a00", warp: 0.2 });
    const pillar = await stage.effect("fx/Pillar.obj", { map: map("flame", 1024, 512), ...blue, warp: 0.25, ends: [0, 0.4] });
    const slash = await stage.effect("fx/Slash.obj", { map: map("slash", 1024), at: [0, 1.4, 0], ...blue, power: 3 });
    const burst = await stage.effect("fx/Burst.obj", { ...blue, at: [0, 1, 0], ends: [0, 0.7] });
    const lamp = stage.light({ at: [0, 1.2, 0.5], colour: "#ff9a40", reach: 9, power: 0 });
    const up = { at: [0, 0.3, 0], way: [0, 1, 0], born: [HIT, HIT + 0.05] };
    const bits = [
      { ...up, kind: "fire", count: 46, box: 0.5, spread: 85, speed: [2, 7], drag: 4, size: [0.6, 1.3], grow: [0.5, 1.5], life: [0.4, 0.9], power: 1.8 },
      { ...up, kind: "smoke", count: 40, box: 0.8, spread: 85, speed: [2, 6], drag: 2.6, size: [0.7, 1.5], grow: [0.6, 1.8], life: [1, 2], hot: "#ff7a20", cold: "#2a2228", power: 1.2 },
      { ...up, kind: "debris", count: 46, box: 1, spread: 60, speed: [4, 11], drag: 0.5, fall: 15, size: [0.05, 0.2], life: [1, 1.7], cold: "#4a3a3c" },
      { ...up, kind: "spark", count: 160, spread: 86, speed: [6, 20], drag: 2.4, fall: 8, size: [0.025, 0.06], life: [0.3, 1.1], power: 7 },
      { kind: "glow", count: 60, at: [0, 1.5, 0], box: [4, 2, 4], speed: [0.2, 0.8], drag: 0, wander: 0.3, size: [0.02, 0.05], life: [1.5, 3], born: [-3, 0], loop: true, hot: "#ffd9a0", power: 4 },
      { ...up, kind: "flare", count: 1, at: [0, 1, 0], speed: 0, size: 6, grow: [1, 0.3], life: 0.2, power: 4 },
    ].map((o, i) => stage.particles({ seed: i + 1, ...o }));
    df.play((t) => {
      const since = t - HIT, kick = (length) => (since < 0 ? 0 : clamp(1 - since / length)), r = ease.out(clamp(since / 0.7));
      for (const b of bits) b.time = t;
      for (const [part, late, size] of [[wave, 0, 8], [second, 0.08, 5.5]]) {
        const p = clamp((since - late) / 0.75); part.visible = since > late && p < 1;
        part.scale = [1 + size * ease.out(p), 1.8, 1 + size * ease.out(p)]; part.gone = p; part.scroll = [t * (late ? -2 : 1.5), 0];
      }
      pillar.visible = since > 0 && since < 0.9; pillar.scale = [1 + 0.8 * r, 0.3 + r, 1 + 0.8 * r]; pillar.scroll = [t * 0.4, -t * 2]; pillar.gone = clamp(since / 0.9);
      slash.visible = since > 0.12 && since < 0.7; slash.turn = [0, -140 + 260 * span(since, 0.12, 0.4), -16]; slash.gone = 0.95 * span(since, 0.25, 0.7);
      burst.visible = since > 0 && since < 0.28; burst.scale = 1 + 2 * r; burst.alpha = 1 - span(since, 0.05, 0.28);
      lamp.power = 3 * kick(0.9);
      stage.draw({ yaw: 25 + t * 4, pitch: 9, time: t, shake: 0.18 * kick(0.7), hit: since >= 0 && since < 0.067 ? 1 : 0, flash: since > 0.066 ? 0.8 * kick(0.16) : 0, rush: 0.8 * kick(0.4), rushAt: [0, 1, 0], fringe: 0.2 + kick(0.5),
        ground: { colour: "#4a4450", cracks: 0.9, heat: kick(2.2), reach: 0.5 + 4 * r, hot: "#ff6a1c", wide: 7 },
        waves: [{ at: [0, 0.8, 0], radius: 0.4 + 7 * r, width: 0.8, power: kick(0.6) }] });
    });
  })();
  window.soundtrack = (ctx) => df.sound.cues(ctx, [ // recordings; the loudest moment of each falls on its second
    [HIT - 0.07, "magic-charge", { db: -10, until: HIT - 0.06 }],
    [HIT, "impact-heavy", { db: 2 }], [HIT, "boom", { db: -1, until: HIT + 1.4, fade: 1 }], [HIT + 0.03, "fire-burst", { db: -3, before: 0.04 }],
    [HIT + 0.2, "blade-swing-heavy", { db: -4 }], [HIT + 0.6, "debris", { db: -10 }],
  ]);
</script>
```

**Sound**: one body, one low, one element and one tail for a blow, never a pile. What leads up to it lies 10 to
15 dB below and is cut 60 to 90 ms before (`until`): the hole makes the hit. Names: devflow-sound-design.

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

`EffectPlayer.luau` of the effect-kit does this with one clock for everything that plays, checked code
instead of new code each time:

```lua
local EffectPlayer = require(ReplicatedStorage.Shared.EffectPlayer)

local function strike(here: CFrame, target: Model?)
	local restore = EffectPlayer.cut({ ClockTime = 0, Brightness = 0.5 })
	EffectPlayer.sequence({
		{ 0.0, function() EffectPlayer.mesh(fx.Halo, { at = here, from = 6, to = 0.5, life = 0.7, spin = Vector3.new(0, 200, 0) }) end },
		{ 0.9, function() EffectPlayer.impact(0.08, target) end }, -- 0.2 s of nothing before it
		{ 0.98, function()
			restore()
			EffectPlayer.flash(Color3.fromRGB(150, 210, 255), 0.25)
			EffectPlayer.shake(1.2, 0.5)
			EffectPlayer.bolt(here.Position + Vector3.new(0, 60, 0), here.Position, { branches = 4 })
			EffectPlayer.mesh(fx.Wave, { at = here, from = 1, to = 9, life = 0.7 })
			EffectPlayer.shatter(fx.Shards, here, { speed = 45, floor = here.Y })
		end },
	})
end
```


Drawn auras and cuts: `local rest = EffectPlayer.aura(character, backSheetId, frontSheetId)` and
`EffectPlayer.mesh(fx.Slash, { at = here, life = 0.4, pictures = bandIds })`; preload the ids with
`ContentProvider:PreloadAsync`, or the first cut flickers.

Play effects on the client: the server sends one event with place and kind. Let two or three pieces of
the same mesh follow each other by .05 s, a little turned and larger: it looks like far more work.
Cheap: at most about ten meshes and 60 to 100 particles for a big hit, few large transparent layers
over each other, all of it removed at the end; on phones half of that.

Playtest it, capture gather, break, body and echo, and compare with the preview film. Distance, sky
and brightness of the real place change everything: raise `Brightness` or darken the colours there.
