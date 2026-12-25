// Effects that are drawn, frame by frame, like the key drawings of an anime: flat colours in
// clear steps, flames made of single tongues that are born, run up, tear off and go out. They are
// painted on a canvas: put it into a scene with `stage.sheet(canvas)` and call `renew()` after
// each drawing, or make a flipbook of it for Roblox with `df.flipbook`.
(() => {
  const df = window.df;
  const chance = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const mix = (a, b, p) => a + (b - a) * p;
  // From the outside in: glow, then the steps of colour, the thin light at the rim of the body.
  const AURAS = {
    super: { steps: ["#ff6a00", "#ffab0f", "#ffe14a"], light: "#fffbd6", glow: "#ff8a1a", tongues: 20, wild: 1, lean: 0.55, keen: 1.75, streaks: 26 },
    spirit: { steps: ["#0a5cff", "#27b4ff", "#a4f1ff"], light: "#ffffff", glow: "#2a8cff", tongues: 14, wild: 0.72, lean: 0.4, keen: 1.45, streaks: 20 },
    cursed: { steps: ["#7a28ff", "#1c0838", "#08030f"], light: "#d58cff", glow: "#6a1cff", tongues: 17, wild: 1.15, lean: 0.75, keen: 1.3, streaks: 10 },
    fury: { steps: ["#5a0010", "#e01020", "#ff5a2a"], light: "#ffd0a0", glow: "#ff1a2a", tongues: 24, wild: 1.2, lean: 0.7, keen: 2, streaks: 22 },
    holy: { steps: ["#ffcf6a", "#fff0b8", "#ffffff"], light: "#ffffff", glow: "#ffd98a", tongues: 11, wild: 0.6, lean: 0.25, keen: 1.4, streaks: 34 },
  };
  // The edge of a standing body from the left foot over the head to the right foot: half width
  // and height at p (0 to 1). The canvas is 1 high; the feet stand at 0.05, the head ends at 0.62.
  const edge = (p) => {
    const side = p < 0.5 ? -1 : 1, up = 1 - Math.abs(p - 0.5) * 2; // 0 at the feet, 1 at the top
    const y = 0.045 + 0.575 * Math.sin(up * Math.PI / 2) ** 0.92, wide = (0.098 + 0.092 * Math.sin(Math.min(1, up * 1.45) * Math.PI * 0.62) + 0.05 * (1 - Math.min(1, up * 6)) ** 2) * Math.cos(up ** 3.2 * Math.PI / 2);
    return [side * wide, y];
  };
  // One moment of an aura on a canvas (made for 4 wide by 5 high). power: 0 none, 1 burning, 2 the
  // burst; loop: seconds after which it begins again without a seam; front: only the few flames
  // that burn before the body; hollow: how clear its middle is.
  const aura = (canvas, t, { style = "super", power = 1, loop = 1.6, seed = 5, front = false, hollow = 0.92, ...given } = {}) => {
    const o = { ...(AURAS[style] ?? {}), ...given }, g = canvas.getContext("2d"), H = canvas.height, W = canvas.width, next = chance(seed);
    if (!o.steps) throw new Error(`df.aura: there is no style "${style}": ${Object.keys(AURAS).join(", ")}`);
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; g.filter = "none"; g.clearRect(0, 0, W, H);
    if (power <= 0) return canvas;
    const at = (x, y) => [W / 2 + x * H, H - y * H], swell = 0.55 + 0.45 * Math.min(power, 2);
    // Each tongue climbs along the body, is longest in the middle of its life and bends in an S.
    const cycle = (turns, start) => (((t / loop) * turns + start) % 1 + 1) % 1;
    const tongues = Array.from({ length: o.tongues }, (_, i) => { // spread evenly, then shaken
      const side = i % 2 ? 1 : -1, share = (Math.floor(i / 2) + next()) / Math.ceil(o.tongues / 2), age = cycle(1 + (i % 3 > 0 ? 1 : 0), next()), up = Math.min(1.02, -0.04 + share * 0.72 + 0.36 * age), grown = Math.sin(Math.PI * age ** 0.8) ** 0.75;
      return { p: 0.5 + side * (0.5 - Math.max(0, up) * 0.5), side, tall: mix(0.17, 0.32, next()) * o.wild * grown * (0.7 + 0.45 * up), wide: mix(0.034, 0.058, next()) * (0.55 + 0.45 * grown), bend: mix(-0.1, 0.95, next()), age };
    });
    if (!front) for (let i = 0; i < 7; i++) { const age = cycle(2, i / 7), off = ((i * 3) % 7) / 6 - 0.5; tongues.push({ p: 0.5 + 0.24 * off, side: Math.sign(off) || 1, tall: (0.16 + 0.17 * Math.sin(Math.PI * age)) * o.wild * (1.15 - Math.abs(off)), wide: 0.058, bend: 0.5 * Math.sin(i * 1.9 + age * 5), age }); }
    const fill = (line, colour) => { g.fillStyle = colour; g.beginPath(); line.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.closePath(); g.fill(); };
    const body = (gap) => Array.from({ length: 181 }, (_, k) => {
      const p = k / 180, [x, y] = edge(p), a = edge(Math.max(0, p - 0.004)), b = edge(Math.min(1, p + 0.004)), long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const wide = (gap + 0.008 * Math.sin(p * 60 + (t / loop) * Math.PI * 6) + 0.005 * Math.sin(p * 37 - (t / loop) * Math.PI * 4)) * swell;
      return at(x - ((b[1] - a[1]) / long) * wide, Math.max(0.012, y + ((b[0] - a[0]) / long) * wide));
    });
    const tongue = (f, share, sink) => { // a spine that swings out and curls back in, thick below
      const [x0, y0] = edge(f.p), dir = f.p < 0.5 ? -1 : 1, low = 1 - Math.min(1, y0 / 0.62), left = [], right = [], n = 16, tall = f.tall * share * swell, out = o.lean * (0.45 + 0.9 * low);
      const spine = (u) => [x0 - dir * sink + dir * tall * (out * u - (0.3 + out) * f.bend * u * u * 0.6 + 0.12 * Math.sin(u * 5 - f.age * 9) * u), Math.max(0.012, y0 - 0.03 + tall * u * (1 + 0.15 * u))];
      for (let k = 0; k <= n; k++) {
        const u = k / n, [x, y] = spine(u), [ax, ay] = spine(u + 0.01), long = Math.hypot(ax - x, ay - y) || 1, w = f.wide * swell * (0.35 + 0.65 * share) * (1 - u) ** (0.55 * o.keen) * (0.62 + 0.75 * Math.sin(Math.PI * Math.min(1, u * 1.25 + 0.12)));
        left.push(at(x - ((ay - y) / long) * w, y + ((ax - x) / long) * w)); right.unshift(at(x + ((ay - y) / long) * w, y - ((ax - x) / long) * w));
      }
      return [...left, ...right];
    };
    if (!front) {
      const all = (gap, share, sink, colour) => { fill(body(gap), colour); for (const f of tongues) fill(tongue(f, share, sink), colour); };
      g.filter = `blur(${H * 0.032}px)`; g.globalAlpha = 0.45; all(0.05, 1, 0, o.glow); g.filter = "none"; g.globalAlpha = 1;
      all(0.036, 1, 0, o.steps[0]); all(0.022, 0.74, 0.006, o.steps[1]); all(0.008, 0.46, 0.012, o.steps[2]);
      g.globalCompositeOperation = "destination-out"; g.filter = `blur(${H * 0.034}px)`; g.globalAlpha = hollow; fill(body(-0.03), "#000"); g.filter = "none"; g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
    }
    // Tongues that tore off, and light that runs up.
    const leaf = (x, y, tall, wide, bend, colour) => { // a sliver of flame: pointed at both ends, bent
      const left = [], right = [], n = 12;
      for (let k = 0; k <= n; k++) { const u = k / n, mx = x + bend * tall * (u * u - 0.35 * Math.sin(u * 5)), my = y + tall * u, w = wide * Math.sin(Math.PI * u ** 0.62) * (1 - 0.35 * u); left.push(at(mx - w, my + bend * w * 0.6)); right.unshift(at(mx + w, my - bend * w * 0.6)); }
      fill([...left, ...right], colour);
    };
    const count = front ? 8 : 13;
    for (let i = 0; i < count; i++) {
      const turns = 1 + Math.floor(next() * 2), age = (((t / loop) * turns + next()) % 1 + 1) % 1, side = next() < 0.5 ? -1 : 1, spread = next(), low = front ? 0.02 + 0.2 * next() : 0.28 + 0.3 * next();
      const [ex] = edge(0.5 + side * (0.5 - Math.min(0.96, low * 1.2) * 0.5)), y = low + age * (front ? 0.26 : 0.42), x = (front ? (spread - 0.5) * 0.5 : ex + side * (0.05 + 0.07 * spread) * swell) + side * 0.03 * Math.sin(age * 5 + i), life = Math.sin(Math.PI * age) ** 0.9, tall = (0.07 + 0.09 * next()) * life * swell * o.wild;
      const bend = side * (0.55 - 0.9 * age) + Math.sin(age * 6 + i) * 0.3;
      g.globalAlpha = front ? 0.9 : 1; leaf(x, y, tall, tall * 0.12, bend, o.steps[0]); leaf(x + bend * tall * -0.02, y + tall * 0.1, tall * 0.7, tall * 0.065, bend, o.steps[1]);
    }
    for (let i = 0; i < (front ? o.streaks * 0.5 : o.streaks); i++) {
      const turns = 2 + Math.floor(next() * 3), age = (((t / loop) * turns + next()) % 1 + 1) % 1, x = (next() - 0.5) * 0.46, top = 0.66 - Math.abs(x) * 0.9, y = age * top, long = (0.05 + 0.13 * next()) * swell, w = (0.0012 + 0.0022 * next()) * H, [ax, ay] = at(x, y), end = ay - long * H;
      g.globalAlpha = Math.sin(Math.PI * age) * (front ? 0.9 : 0.75); g.fillStyle = o.light; g.beginPath(); g.moveTo(ax - w, ay - long * H * 0.3); g.lineTo(ax, end); g.lineTo(ax + w, ay - long * H * 0.3); g.lineTo(ax, ay); g.fill();
    }
    g.globalAlpha = 1;
    return canvas;
  };
  // The path of a blade as a band of water, fire... drawn with ink like a woodcut. It lies along the
  // canvas (make it 8 times as wide as high), the edge that cuts on top, and runs to the right:
  // from, to: where it begins and ends now (0 to 1); thin: 0 whole, 1 gone; t moves what is in it.
  const BANDS = {
    water: { ink: "#071a4a", body: "#1450b4", lines: ["#2f8be6", "#0d3a94", "#6cc6ff", "#dff5ff", "#2f8be6"], crest: "#ffffff", shade: "#8fd4ff", foam: true },
    fire: { ink: "#4a0a08", body: "#e0300c", lines: ["#ff6a12", "#b81a08", "#ffa81c", "#ffe25a", "#ff8a14"], crest: "#ff5a10", shade: "#ffd03a", foam: false },
    shadow: { ink: "#b45cff", body: "#12061f", lines: ["#2a0f48", "#07020d", "#4a1c86", "#c98aff", "#1d0a34"], crest: "#170827", shade: "#5a22a0", foam: false },
    ice: { ink: "#0c3a6a", body: "#5cb8ee", lines: ["#a4e2ff", "#3a94d8", "#d8f6ff", "#ffffff", "#7accf6"], crest: "#ffffff", shade: "#b6e8ff", foam: true },
    wind: { ink: "#0f4a3c", body: "#3cc498", lines: ["#8cf0cc", "#249a78", "#c8ffea", "#ffffff", "#5cdcb2"], crest: "#e8fff6", shade: "#94f0d0", foam: false },
  };
  const band = (canvas, t, { style = "water", from = 0, to = 1, thin = 0, seed = 3, ...given } = {}) => {
    const o = { ...(BANDS[style] ?? {}), ...given }, g = canvas.getContext("2d"), W = canvas.width, H = canvas.height, next = chance(seed);
    if (!o.body) throw new Error(`df.band: there is no style "${style}": ${Object.keys(BANDS).join(", ")}`);
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, W, H);
    const long = to - from; if (long < 0.02 || thin >= 1) return canvas;
    const pen = H * 0.022, n = 120, wide = (p) => Math.sin(Math.PI * Math.max(0, Math.min(1, p)) ** 1.5) ** 0.62 * (1 - thin) ** 0.8 * Math.min(1, long * 3);
    const wave = (p, k) => 0.05 * Math.sin(p * 17 - t * 16 + k) + 0.03 * Math.sin(p * 39 - t * 27 + k * 2);
    // v: across the band, 0 the outer edge, 1 the inner one, which runs out thinner
    const point = (p, v) => { const w = wide(p); return [(from + p * long) * W, H * (0.56 + w * (v < 0.5 ? (v * 2 - 1) * (0.29 + wave(p, 1)) : (v * 2 - 1) * (0.36 + wave(p, 4))))]; };
    const shape = (upper, lower, colour, grow = 0) => { g.beginPath(); for (let k = 0; k <= n; k++) { const [x, y] = upper(k / n); k ? g.lineTo(x, y - grow) : g.moveTo(x, y - grow); } for (let k = n; k >= 0; k--) { const [x, y] = lower(k / n); g.lineTo(x, y + grow); } g.closePath(); g.fillStyle = colour; g.fill(); };
    // The crest: foam that curls over, or tongues that lick back.
    const crest = Array.from({ length: 34 }, (_, i) => ({ p: 0.07 + 0.88 * ((i + 0.8 * next()) / 34), big: 0.55 + 0.75 * next(), turn: next(), high: next() })).filter((f) => wide(f.p) > 0.12);
    const flick = (f, colour, grow, share) => {
      const [x, y] = point(f.p, 0), w = wide(f.p), tall = H * 0.24 * f.big * w * share * (0.75 + 0.35 * Math.sin(t * 20 + f.turn * 9)), back = tall * (1.1 + 0.9 * f.turn), foot = W * 0.017 * f.big * (0.5 + 0.5 * w) * share + grow;
      g.fillStyle = colour; g.beginPath(); g.moveTo(x + foot, y + H * 0.04); g.quadraticCurveTo(x + foot * 0.5, y - tall * 0.55 - grow, x - back - grow, y - tall - grow * 1.4); g.quadraticCurveTo(x - foot * 0.3 - back * 0.3, y - tall * 0.25, x - foot, y + H * 0.04); g.fill();
    };
    const ball = (f, colour, grow, share, dy = 0) => { const [x, y] = point(f.p, 0), r = H * 0.078 * f.big * (0.35 + 0.65 * wide(f.p)) * share; g.fillStyle = colour; g.beginPath(); g.arc(x, y - r * 0.35 * f.high + dy * r + H * 0.006 * Math.sin(t * 14 + f.turn * 9), r + grow, 0, Math.PI * 2); g.fill(); };
    const each = (list, draw, ...more) => list.forEach((f) => draw(f, ...more)), head = o.foam ? ball : flick;
    each(crest, head, o.ink, pen, 1); shape((p) => point(p, 0), (p) => point(p, 1), o.ink, pen);
    if (o.foam) { each(crest, ball, o.shade, 0, 1); each(crest, ball, o.crest, 0, 0.82, -0.2); } else { each(crest, flick, o.crest, 0, 1); each(crest, flick, o.shade, 0, 0.5); }
    shape((p) => point(p, 0.06), (p) => point(p, 1), o.body);
    // Long strokes that follow the band: each starts and ends in a point.
    for (let i = 0; i < 15; i++) {
      const v = 0.12 + 0.8 * ((i + next()) / 15), start = next() * 0.45, end = Math.min(1, start + 0.35 + 0.5 * next()), thick = (0.018 + 0.04 * next()) * (i % 4 === 3 ? 0.6 : 1), slide = 0.03 * Math.sin(t * 9 + i);
      const at = (side) => (q) => { const p = start + (end - start) * q, fat = thick * Math.sin(Math.PI * q ** 0.8); return point(p, v + slide * (1 - q) + side * fat); };
      shape(at(-1), at(1), o.lines[i % o.lines.length]);
    }
    if (o.foam) { // light curls in the foam and drops that fly off
      g.lineCap = "round"; for (const f of crest) { if (f.turn < 0.45) continue; const [x, y] = point(f.p, 0), r = H * 0.034 * f.big * wide(f.p); g.strokeStyle = o.lines[0]; g.lineWidth = pen * 0.55; g.beginPath(); g.arc(x, y - r * 0.5, r, Math.PI * (0.1 + f.high), Math.PI * (1.2 + f.high)); g.stroke(); }
    }
    for (let i = 0; i < 26; i++) {
      const p = 0.1 + 0.85 * next(), [x, y] = point(p, 0), far = (0.1 + 0.26 * next()) * (0.5 + thin * 1.6), r = H * (0.009 + 0.018 * next() ** 2) * wide(p) ** 0.3 * (thin ? 1 : 0.9), dx = -H * 0.5 * next() * far, dy = y - H * far * (0.5 + 0.8 * wide(p));
      if (dy < r + pen) continue;
      g.fillStyle = o.ink; g.beginPath(); g.ellipse(x + dx, dy, r * 1.5 + pen * 0.5, r + pen * 0.5, 0.4, 0, Math.PI * 2); g.fill(); g.fillStyle = o.foam ? o.crest : o.shade; g.beginPath(); g.ellipse(x + dx, dy, r * 1.5, r, 0.4, 0, Math.PI * 2); g.fill();
    }
    return canvas;
  };
  // Many moments on one sheet, for the flipbook of a ParticleEmitter: `draw(canvas, p)` paints one
  // on a canvas of its own, p from 0 to 1. Grids Roblox knows: 2, 4 and 8 a side.
  const flipbook = (canvas, side, draw) => {
    if (![2, 4, 8].includes(side)) throw new Error("df.flipbook: 2, 4 or 8 pictures a side");
    const g = canvas.getContext("2d"), w = canvas.width / side, h = canvas.height / side, one = Object.assign(document.createElement("canvas"), { width: w, height: h });
    g.clearRect(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < side * side; i++) { draw(one, i / (side * side)); g.drawImage(one, (i % side) * w, Math.floor(i / side) * h); }
    return canvas;
  };
  Object.assign(df, { aura, band, flipbook, AURAS, BANDS });
})();
