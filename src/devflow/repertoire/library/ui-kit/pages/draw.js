// What the pages share: SVG drawing with inks, gradients, gloss, halftone, studs and text with
// depth, and motion with the same springs as Motion.luau. The board is 1440 x 1080.
const { clamp, ease, span } = df;
const defs = [];
let count = 0;
const smooth = (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2); // slow, fast, slow
const uid = (p) => `${p}${count++}`;
const mix = (a, b, p) => a + (b - a) * p;
const dice = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const n1 = (v) => +v.toFixed(2);

// --- paint ------------------------------------------------------------------------------
const stops = (list) => list.map((s, i) => { const [c, at = i / (list.length - 1 || 1), o] = [].concat(s); return `<stop offset="${at}" stop-color="${c}"${o === undefined ? "" : ` stop-opacity="${o}"`}/>`; }).join("");
// A gradient across the shape, 90: from top to bottom.
const grad = (list, angle = 90) => {
  const id = uid("g"), a = (angle * Math.PI) / 180, [c, s] = [Math.cos(a) / 2, Math.sin(a) / 2], k = Math.max(Math.abs(c), Math.abs(s)) * 2;
  defs.push(`<linearGradient id="${id}" x1="${n1(0.5 - c / k)}" y1="${n1(0.5 - s / k)}" x2="${n1(0.5 + c / k)}" y2="${n1(0.5 + s / k)}">${stops(list)}</linearGradient>`);
  return `url(#${id})`;
};
const radial = (list, cx = 0.5, cy = 0.5, r = 0.5) => { const id = uid("g"); defs.push(`<radialGradient id="${id}" cx="${cx}" cy="${cy}" r="${r}">${stops(list)}</radialGradient>`); return `url(#${id})`; };
const blur = (by) => { const id = uid("b"); defs.push(`<filter id="${id}" x="-60%" y="-60%" width="220%" height="220%" color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="${by}"/></filter>`); return `filter="url(#${id})"`; };
const clipped = (d, inner) => { const id = uid("c"); defs.push(`<clipPath id="${id}"><path d="${d}"/></clipPath>`); return `<g clip-path="url(#${id})">${inner}</g>`; };
const faded = (paint, inner) => { const id = uid("m"); defs.push(`<mask id="${id}" maskContentUnits="objectBoundingBox"><rect width="1" height="1" fill="${paint}"/></mask>`); return `<g mask="url(#${id})">${inner}</g>`; };

const shade = (hex, by) => tone(hex, by);

// --- shapes -----------------------------------------------------------------------------
const box = (x, y, w, h, r = 0) => R(x, y, w, h, Math.min(r, w / 2, h / 2));
// A polygon with round corners; a point may bring its own radius: [x, y, r].
const poly = (points, r = 0) => points.map((p, i) => {
  const a = points[(i + points.length - 1) % points.length], b = points[(i + 1) % points.length], q = p[2] ?? r;
  if (!q) return `${i ? "L" : "M"}${n1(p[0])},${n1(p[1])}`;
  const to = (o) => { const l = Math.hypot(o[0] - p[0], o[1] - p[1]) || 1, k = Math.min(q, l / 2) / l; return [n1(p[0] + (o[0] - p[0]) * k), n1(p[1] + (o[1] - p[1]) * k)]; };
  return `${i ? "L" : "M"}${to(a)}Q${n1(p[0])},${n1(p[1])} ${to(b)}`;
}).join("") + "Z";
const slant = (x, y, w, h, by, r = 0) => poly([[x + by, y], [x + w + by, y], [x + w - by, y + h], [x - by, y + h]], r);
// fill, line [colour, width], ink [colour, width]: the ink lies outside of the line.
const path = (d, o = {}) => {
  const { fill = "none", line, ink, glow, more = "", join = "round" } = o;
  let out = "";
  if (glow) out += `<path d="${d}" fill="${glow[3] || "none"}" stroke="${glow[0]}" stroke-width="${glow[2] ?? 8}" stroke-linejoin="round" ${blur(glow[1])}/>`;
  if (ink) out += `<path d="${d}" fill="${ink[0]}" stroke="${ink[0]}" stroke-width="${2 * ink[1] + (line ? line[1] : 0)}" stroke-linejoin="${join}"/>`;
  return `${out}<path d="${d}" fill="${fill}" ${line ? `stroke="${line[0]}" stroke-width="${line[1]}"` : ""} stroke-linejoin="${join}" ${more}/>`;
};
const spark = (x, y, r, o = {}) => {
  const { colour = "#fff", glow = "#c58bff", thin = 0.1, id = "", turn = 0 } = o, k = r * thin;
  const d = `M0,${-r}Q${k},${-k} ${r},0Q${k},${k} 0,${r}Q${-k},${k} ${-r},0Q${-k},${-k} 0,${-r}Z`;
  return `<g transform="translate(${n1(x)} ${n1(y)}) rotate(${turn})"><g ${id ? `id="${id}"` : ""} data-c="0 0">${glow ? `<path d="${d}" fill="${glow}" stroke="${glow}" stroke-width="${r * 0.12}" ${blur(r * 0.13)}/>` : ""}<path d="${d}" fill="${colour}"/></g></g>`;
};
// Dots that grow along `angle`; the box is filled from nothing to `most` (share of the cell).
const halftone = (x, y, w, h, o = {}) => {
  const { cell = 14, colour = "#000", alpha = 0.3, angle = 90, most = 0.62, from = 0, to = 1, square = false } = o, a = (angle * Math.PI) / 180;
  let d = "";
  for (let j = 0, v = y; v <= y + h; v += cell / 2, j++) for (let u = x + (j % 2 ? cell / 2 : 0); u <= x + w; u += cell) {
    const p = ((u - x - w / 2) * Math.cos(a) + (v - y - h / 2) * Math.sin(a)) / (Math.abs(w * Math.cos(a)) + Math.abs(h * Math.sin(a))) + 0.5;
    const r = clamp((p - from) / (to - from)) * cell * most * 0.5;
    if (r > 0.35) d += square ? P(`${n1(u - r)},${n1(v)} ${n1(u)},${n1(v - r)} ${n1(u + r)},${n1(v)} ${n1(u)},${n1(v + r)}`) : C(n1(u), n1(v), n1(r));
  }
  return `<path d="${d}" fill="${colour}" opacity="${alpha}"/>`;
};
// Slanted bands of light: [[start, width, alpha], ...] in shares of the width.
const gloss = (x, y, w, h, bands = [[0.16, 0.1, 0.22], [0.29, 0.03, 0.18], [0.66, 0.16, 0.16]], lean = 0.6, colour = "#fff") => bands.map(([a, b, o]) => `<path d="M${n1(x + a * w + h * lean)},${y}h${n1(b * w)}L${n1(x + (a + b) * w)},${y + h}h${n1(-b * w)}Z" fill="${colour}" opacity="${o}"/>`).join("");
// Studs pressed out of a coloured plate: light from the top left.
const studs = (x, y, w, h, o = {}) => {
  const { cell = 34, size = 0.5, light = 0.26, dark = 0.3, round = 3, face = 0.05 } = o, r = (cell * size) / 2, [cols, rows] = [Math.max(1, Math.floor(w / cell)), Math.max(1, Math.floor(h / cell))];
  const [dx, dy] = [x + (w - (cols - 1) * cell) / 2, y + (h - (rows - 1) * cell) / 2];
  let all = "", up = "", low = "";
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
    const [cx, cy] = [n1(dx + i * cell), n1(dy + j * cell)];
    all += box(cx - r, cy - r, 2 * r, 2 * r, round);
    up += `M${cx - r},${cy + r - 1}V${cy - r}H${cx + r - 1}`; low += `M${cx + r},${cy - r + 1}V${cy + r}H${cx - r + 1}`;
  }
  return `<path d="${all}" fill="#fff" opacity="${face}"/><path d="${low}" fill="none" stroke="#000" stroke-width="${n1(cell * 0.075)}" opacity="${dark}"/><path d="${up}" fill="none" stroke="#fff" stroke-width="${n1(cell * 0.06)}" opacity="${light}"/>`;
};
// A plate of the simulator styles: ink, colour that falls, studs, bands of gloss, a lit edge above
// and a dark one below.
const plate = (x, y, w, h, colour, o = {}) => {
  const { r = 7, ink = 6, stud = 0, bands, inner = "", edge = 4, lip = 7, low = -0.22, up = 0.16, inkColour = "#15101f" } = o, d = box(x, y, w, h, r);
  return path(d, { fill: grad([shade(colour, up), colour, shade(colour, low)]), ink: [inkColour, ink] })
    + clipped(d, (stud ? studs(x, y, w, h, { cell: stud, light: 0.2, dark: 0.14, ...o.studs }) : "") + inner + (bands === null ? "" : gloss(x, y, w, h, bands)) + (lip ? `<rect x="${x}" y="${y + h - lip}" width="${w}" height="${lip}" fill="${shade(colour, -0.55)}" opacity=".55"/>` : ""))
    + (edge ? path(box(x + edge / 2, y + edge / 2, w - edge, h - edge, Math.max(0, r - edge / 2)), { line: [grad([[shade(colour, 0.62), 0], [shade(colour, 0.3), 0.55], [shade(colour, 0.1), 1]]), edge] }) : "");
};
// Text: fill, ink [colour, width], depth [dx, dy, colour] pulled out of the ink, shade below.
const txt = (x, y, words, o = {}) => {
  const { font = "Montserrat", size = 40, weight = 900, fill = "#fff", ink, depth, anchor = "start", italic = false, track = 0, skew = 0, id = "", glow, turn = 0, more = "", squeeze = 1, alpha = 1 } = o;
  const face = `font-family="${font}" font-size="${size}" font-weight="${weight}" ${italic ? `font-style="italic"` : ""} letter-spacing="${track}" text-anchor="${anchor}" stroke-linejoin="round"`;
  const line = (paint, dx = 0, dy = 0, extra = "") => `<text x="${dx}" y="${dy}" fill="${paint}" ${extra}>${words}</text>`;
  let out = "";
  if (glow) out += `<g ${blur(glow[1])} opacity="${glow[2] ?? 1}">${line(glow[0], 0, 0, `stroke="${glow[0]}" stroke-width="${glow[3] ?? size * 0.12}"`)}</g>`;
  if (depth) { const n = Math.ceil(Math.hypot(depth[0], depth[1]) / 2); for (let i = n; i > 0; i--) out += line(depth[2], (depth[0] * i) / n, (depth[1] * i) / n, ink ? `stroke="${depth[2]}" stroke-width="${2 * ink[1]}"` : ""); }
  if (ink) out += line(ink[0], 0, 0, `stroke="${ink[0]}" stroke-width="${2 * ink[1]}"`);
  return `<g transform="translate(${n1(x)} ${n1(y)}) rotate(${turn}) skewX(${skew}) scale(${squeeze} 1)" ${face} opacity="${alpha}" ${more}>${out}${words === "" ? "" : `<text ${id ? `id="${id}"` : ""} fill="${fill}">${words}</text>`}</g>`;
};
// Text whose words change (counters): every layer is set at once with `say(id, words)`.
const live = (id, x, y, words, o = {}) => txt(x, y, words, { ...o, more: `data-live="${id}"` });
const say = (id, words) => document.querySelectorAll(`[data-live="${id}"] text`).forEach((e) => { if (e.textContent !== words) e.textContent = words; });
const commas = (n) => Math.round(n).toString().replace(/\B(?=(\d{3})+$)/g, ",");
const hand = (id) => `<g id="${id}" data-c="0 0"><path d="M0,0L0,52L13,41L22,61L33,56L24,37L41,36Z" fill="#fff" stroke="#15131c" stroke-width="5" stroke-linejoin="round" style="filter:drop-shadow(0 4px 4px #0006)"/></g>`;

// --- shapes of single styles that the textures need too -------------------------------------
// A stroke of a dry brush: heavy lumps, a rough edge, and hooks that lean the way it was drawn.
const torn = (x, y, w, h, seed, lean = 1) => {
  const next = dice(seed), up = [], low = [], n = Math.round(w / 13);
  let rest = 0;
  for (let i = 0; i <= n; i++) {
    const p = i / n, lump = df.clouds(p * 5.2, seed, 2), ends = Math.min(1, p * 9) * Math.min(1, (1 - p) * 7), thick = h * ends * (0.34 + 1.15 * Math.max(0, lump - 0.22)), mid = y + h * 0.2 * (df.clouds(p * 3, seed + 5, 4) - 0.5);
    for (const [row, way, off] of [[up, -1, 0.31], [low, 1, 0.67]]) {
      const a = x + p * w, b = mid + way * (thick * (0.4 + 0.35 * df.clouds(p * 9, seed + off * 100, 6)) + (next() - 0.5) * 9);
      if (rest-- > 0 && way < 0) continue;
      const hook = next() < 0.17 && ends > 0.4 ? h * (0.14 + 0.36 * next() ** 1.8) : 0, wide = 14 + hook * 0.42, flip = lean * (next() < 0.8 ? 1 : -1);
      if (!hook) row.push([a, b]);
      else row.push([a - wide * 0.5, b], [a + flip * hook * 0.3, b + way * hook * 0.42], [a + flip * hook * 1.05, b + way * hook], [a + flip * hook * 0.52 + wide * 0.3, b + way * hook * 0.3], [a + wide * 0.6, b]);
    }
  }
  return poly([[x - w * 0.07, y + h * 0.04], [x - w * 0.012, y - h * 0.1], ...up, [x + w * 1.05, y - h * 0.16], [x + w * 1.0, y + h * 0.02], [x + w * 1.075, y + h * 0.12], ...low.reverse(), [x + w * 0.005, y + h * 0.16], [x - w * 0.05, y + h * 0.26]], 0);
};
// A blot with room for a menu: a rough box whose rim throws short hooks.
const blot = (x, y, w, h, seed) => {
  const next = dice(seed), out = [], round = [[x, y, 1, 0], [x + w, y, 0, 1], [x + w, y + h, -1, 0], [x, y + h, 0, -1]];
  round.forEach(([px, py, dx, dy], side) => {
    const long = dx ? w : h, n = Math.round(long / 17);
    for (let i = 0; i < n; i++) {
      const p = i / n, ends = Math.min(1, p * 7, (1 - p) * 7), lift = (df.clouds(p * 6 + side * 9, seed, 3) - 0.42) * 54 * ends + (next() - 0.5) * 10 - (1 - ends) * 26, a = px + dx * p * long + dy * lift, b = py + dy * p * long - dx * lift;
      out.push([a, b]);
      if (next() < 0.17 && ends > 0.6) { const hook = 24 + 62 * next() ** 1.7, lean = (next() < 0.75 ? 1 : -1) * hook * 0.8; out.push([a + dx * (4 + lean * 0.35) + dy * hook * 0.5, b + dy * (4 + lean * 0.35) - dx * hook * 0.5], [a + dx * lean + dy * hook, b + dy * lean - dx * hook], [a + dx * (12 + lean * 0.4) + dy * hook * 0.3, b + dy * (12 + lean * 0.4) - dx * hook * 0.3]); }
    }
  });
  return poly(out, 0);
};
// A cloud of the old prints: round lobes with ink, a violet shadow line and swirls inside.
const cloud = (x, y, k, lobes, swirls, mirror = 1, dark = "#1b0733") => {
  const d = lobes.map(([a, b, r]) => C(a, b, r)).join(""), spiral = ([a, b, r, turn = 0]) => `<path transform="translate(${a} ${b}) rotate(${turn})" d="M${r},${r * 0.1}C${r},${-r * 0.9} ${-r},${-r * 0.95} ${-r},${r * 0.12}C${-r},${r * 0.86} ${r * 0.52},${r * 0.9} ${r * 0.5},${r * 0.12}C${r * 0.48},${-r * 0.44} ${-r * 0.46},${-r * 0.42} ${-r * 0.4},${r * 0.14}C${-r * 0.36},${r * 0.42} ${r * 0.1},${r * 0.4} ${r * 0.08},${r * 0.1}" fill="none" stroke="#6a2bd0" stroke-width="6" stroke-linecap="round"/>`;
  return `<g transform="translate(${x} ${y}) scale(${k * mirror} ${k})"><path d="${d}" fill="${dark}" stroke="${dark}" stroke-width="40" stroke-linejoin="round"/><path d="${d}" fill="#7a35e8" stroke="#7a35e8" stroke-width="17"/><path d="${d}" fill="${grad(["#fff6d6", "#f0dfae"])}"/>${clipped(d, `<g transform="translate(0 16)"><path d="${d}" fill="none"/></g>` + lobes.map(([a, b, r]) => `<path d="M${a - r * 0.72},${b - r * 0.42}A${r * 0.84},${r * 0.84} 0 0 1 ${a + r * 0.2},${b - r * 0.82}" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity=".9"/>`).join("") + swirls.map(spiral).join(""))}</g>`;
};
// Bronze in pixels: 1 dark to 4 light. The corner, the ornament above a frame, the one of a slot.
const B1 = "#4a3833", B2 = "#7d5f51", B3 = "#ab8c6e", B4 = "#e2d2a4", tint = { 1: B1, 2: B2, 3: B3, 4: B4 };
const CORNER = ["2222222222", "2333332211", "23443321..", "2343321...", "2333.2....", "23321.....", "2321......", "221.......", "21........", "21........"], CROWN = ["........3........", "...1...343...1...", "..121.23432.121..", ".1232123432123 21", "22333343434333322"], SMALL = ["..1.3.1..", ".1234321.", "223343322"];

// --- motion -----------------------------------------------------------------------------
// The answer of a spring to a step: the closed form of Motion.luau. f: swings a second, z: damping.
const spring = (t, f = 2.4, z = 0.55) => {
  if (t <= 0) return 0;
  const w = 2 * Math.PI * f;
  if (z >= 1) return 1 - Math.exp(-w * t) * (1 + w * t);
  const d = w * Math.sqrt(1 - z * z);
  return 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + ((z * w) / d) * Math.sin(d * t));
};
const held = (t, from, to, f = 3.2, z = 0.6) => spring(t - from, f, z) - spring(t - to, f, z); // up, and down again
const pressed = (t, at) => (t < at ? 0 : t < at + 0.08 ? ease.out((t - at) / 0.08) : 1 - spring(t - at - 0.1, 3.4, 0.38)); // 1: squashed
const tour = (t, stops) => { // where the pointer is: [[time, x, y], ...], arriving softly
  let i = 0; while (i < stops.length - 1 && t >= stops[i + 1][0]) i++;
  const a = stops[i], b = stops[Math.min(i + 1, stops.length - 1)], go = Math.min(0.42, b[0] - a[0]);
  const p = b === a ? 1 : smooth(clamp((t - (b[0] - go)) / (go || 1)));
  return [mix(a[1], b[1], p), mix(a[2], b[2], p) - 26 * Math.sin(Math.PI * p) * (Math.hypot(b[1] - a[1], b[2] - a[2]) > 200 ? 1 : 0)];
};
const part = (id, inner, cx = 720, cy = 540, more = "") => `<g id="${id}" data-c="${n1(cx)} ${n1(cy)}" ${more}>${inner}</g>`;
const seen = {};
// Moves a part about its own middle: x, y, s (or sx, sy), r (degrees), k (skew), o (opacity).
const put = (id, { x = 0, y = 0, s = 1, sx = s, sy = s, r = 0, k = 0, o = 1 } = {}) => {
  const e = (seen[id] ??= document.getElementById(id));
  if (!e) throw new Error(`no part ${id}`);
  const [cx, cy] = (e.dataset.c || "0 0").split(" ").map(Number);
  e.setAttribute("transform", `translate(${n1(cx + x)} ${n1(cy + y)}) rotate(${n1(r)}) skewX(${n1(k)}) scale(${sx.toFixed(4)} ${sy.toFixed(4)}) translate(${-cx} ${-cy})`);
  e.setAttribute("opacity", clamp(o).toFixed(3));
};
// What is heard: [[time, name, { db, pitch, pan, land }], ...] with recordings of the sound-kit.
const sounds = (list) => {
  window.soundtrack = async (ctx) => {
    const S = df.sound, out = S.master(ctx);
    await S.load(ctx, ...new Set(list.map(([, name]) => name)));
    for (const [at, name, how] of list) S.play(ctx, at, name, how, out);
  };
};
// build() gives the SVG, or a list of layers { id, inner, style } that lie on each other, each
// with its own CSS (a tilt in space); tick(t) moves it. 1440 x 1080 always fits into the view.
const board = (build, tick, { fit = "meet", under = "#101014", host = "board" } = {}) => {
  document.body.style.background = under;
  window.ready = (async () => {
    await document.fonts.ready;
    const given = await build(), layers = Array.isArray(given) ? given : [{ inner: given }];
    const view = document.getElementById(host) || document.body.appendChild(Object.assign(document.createElement("div"), { id: host }));
    view.innerHTML = layers.map(({ id = "", inner, style = "" }, i) => `<div ${id ? `id="${id}"` : ""} style="position:absolute;inset:0;${style}"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 1080" preserveAspectRatio="xMidYMid ${fit}" style="position:absolute;inset:0;width:100%;height:100%;overflow:visible">${i ? "" : `<defs>${defs.join("")}</defs>`}${inner}</svg></div>`).join("");
    await Promise.all(["900 20px Montserrat", "800 20px Montserrat", "700 20px Montserrat", "italic 900 20px Montserrat", "20px 'Fredoka One'", "600 20px Oswald", "400 20px Oswald", "600 20px 'Grenze Gotisch'", "20px 'Jacquard 12'", "600 20px 'Titillium Web'", "900 20px 'Titillium Web'"].map((f) => document.fonts.load(f)));
    df.play(tick);
  })();
};
