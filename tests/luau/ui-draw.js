// Draws a tree of Roblox interface objects in a page the way the engine does: what the kit's
// Luau builds, outside of Studio. tests/luau/ui-scene.luau writes the trees. `roblox(tree, into)`
// draws one; `robloxReady(trees)` waits for their pictures and fonts.
const FACES = { Montserrat: "Montserrat", FredokaOne: "Fredoka One", Oswald: "Oswald", GrenzeGotisch: "Grenze Gotisch", TitilliumWeb: "Titillium Web", PressStart2P: "Press Start 2P" };
const PICTURES = {}, LINES = {}, pen = document.createElement("canvas").getContext("2d");
const rgba = (hex, see) => { const n = parseInt(hex, 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${1 - see})`; };
const css = (face, size) => `${face?.[2] ? "italic " : ""}${face?.[1] ?? 400} ${size}px "${FACES[face?.[0]] ?? face?.[0] ?? "Montserrat"}"`;
// TextSize is the height of a line in Roblox, not the size of the letters.
const line = (face) => { const key = css(face, 100); if (!LINES[key]) { pen.font = key; const m = pen.measureText("H"); LINES[key] = (m.fontBoundingBoxAscent + m.fontBoundingBoxDescent) / 100; } return LINES[key]; };
const mix = (list, at) => { // a value of a sequence
  const i = list.findIndex(([t]) => t >= at); if (i <= 0) return list[i < 0 ? list.length - 1 : 0][1];
  const [a, u] = list[i - 1], [b, v] = list[i], k = b === a ? 1 : (at - a) / (b - a);
  if (typeof u === "number") return u + (v - u) * k;
  const c = (h, s) => (parseInt(h, 16) >> s) & 255;
  return [16, 8, 0].map((s) => Math.round(c(u, s) + (c(v, s) - c(u, s)) * k).toString(16).padStart(2, "0")).join("");
};
// The stops of a UIGradient over a colour and a transparency of the object.
const stops = (g, colour, see) => {
  const times = [...new Set([...(g.c ?? []), ...(g.a ?? [])].map(([t]) => t))].sort((a, b) => a - b);
  const times2 = colour && g.c ? 1 : 0;
  return times.map((t) => {
    let c = g.c ? mix(g.c, t) : "ffffff";
    if (times2 || colour) { const n = parseInt(colour ?? "ffffff", 16), m = parseInt(c, 16); c = [16, 8, 0].map((s) => Math.round(((n >> s) & 255) * ((m >> s) & 255) / 255).toString(16).padStart(2, "0")).join(""); }
    return [t, rgba(c, 1 - (1 - see) * (1 - (g.a ? mix(g.a, t) : 0)))];
  });
};
const along = (g, w, h) => { // the line of the gradient: start, end
  const a = (g.r * Math.PI) / 180, x = Math.cos(a), y = Math.sin(a), l = Math.abs(w * x) + Math.abs(h * y);
  const cx = w / 2 + g.o[0] * w, cy = h / 2 + g.o[1] * h;
  return [cx - (x * l) / 2, cy - (y * l) / 2, cx + (x * l) / 2, cy + (y * l) / 2, l];
};
const falling = (g, colour, see, w, h) => {
  const [x0, y0, , , l] = along(g, w, h), a = (g.r * Math.PI) / 180, l0 = Math.abs(w * Math.cos(a)) + Math.abs(h * Math.sin(a));
  const shift = ((x0 - (w / 2 - Math.cos(a) * l0 / 2)) * Math.cos(a) + (y0 - (h / 2 - Math.sin(a) * l0 / 2)) * Math.sin(a)) / l;
  return `linear-gradient(${g.r + 90}deg,${stops(g, colour, see).map(([t, c]) => `${c} ${((t + shift) * 100).toFixed(2)}%`).join(",")})`;
};
const box = (x, y, w, h, z) => { const d = document.createElement("div"); d.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${w}px;height:${h}px;${z == null ? "" : `z-index:${z};`}`; return d; };
const DENSE = () => Math.min(3, Math.max(1, window.devicePixelRatio || 1)) * 1.5;

function image(o, w, h) {
  const i = o.i, pic = PICTURES[i.u], [sx, sy, sw, sh] = i.r ?? [0, 0, pic.width, pic.height];
  const k = DENSE(), c = document.createElement("canvas"); c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
  const g = c.getContext("2d"); g.scale(c.width / w, c.height / h); g.imageSmoothingEnabled = !i.px; g.imageSmoothingQuality = "high";
  if (i.t) {
    const one = document.createElement("canvas"); one.width = Math.max(1, Math.round(i.t[0] * k)); one.height = Math.max(1, Math.round(i.t[1] * k));
    const e = one.getContext("2d"); e.imageSmoothingQuality = "high"; let from = pic, fw = pic.width, fh = pic.height;
    while (fw > one.width * 2) { const s = document.createElement("canvas"); s.width = fw / 2; s.height = fh / 2; const q = s.getContext("2d"); q.imageSmoothingQuality = "high"; q.drawImage(from, 0, 0, s.width, s.height); from = s; fw /= 2; fh /= 2; }
    e.drawImage(from, 0, 0, one.width, one.height);
    for (let y = 0; y < h; y += i.t[1]) for (let x = 0; x < w; x += i.t[0]) g.drawImage(one, x, y, i.t[0], i.t[1]);
  } else if (i.s) {
    const [l, t, r, b, s] = i.s, f = Math.min(1, w / Math.max(0.01, (l + sw - r) * s), h / Math.max(0.01, (t + sh - b) * s)) * s;
    const X = [0, l, r, sw], Y = [0, t, b, sh], U = [0, l * f, w - (sw - r) * f, w], V = [0, t * f, h - (sh - b) * f, h];
    for (let y = 0; y < 3; y++) for (let x = 0; x < 3; x++) if (X[x + 1] > X[x] && Y[y + 1] > Y[y] && U[x + 1] > U[x] && V[y + 1] > V[y]) g.drawImage(pic, sx + X[x], sy + Y[y], X[x + 1] - X[x], Y[y + 1] - Y[y], U[x], V[y], U[x + 1] - U[x] + 0.2, V[y + 1] - V[y] + 0.2);
  } else {
    let [dw, dh] = [w, h]; if (i.fit) { const f = Math.min(w / sw, h / sh); dw = sw * f; dh = sh * f; }
    g.drawImage(pic, sx, sy, sw, sh, (w - dw) / 2, (h - dh) / 2, dw, dh);
  }
  const over = (paint, how) => { g.globalCompositeOperation = how; g.fillStyle = paint; g.fillRect(0, 0, w, h); };
  if ((i.f && i.f !== "FFFFFF" && i.f !== "ffffff") || o.g) {
    const keep = document.createElement("canvas"); keep.width = c.width; keep.height = c.height; keep.getContext("2d").drawImage(c, 0, 0);
    let paint = `#${i.f ?? "ffffff"}`;
    if (o.g) { const [x0, y0, x1, y1] = along(o.g, w, h); paint = g.createLinearGradient(x0, y0, x1, y1); for (const [t, col] of stops({ ...o.g, a: undefined, c: o.g.c ?? [[0, "ffffff"], [1, "ffffff"]] }, i.f ?? "ffffff", 0)) paint.addColorStop(Math.min(1, Math.max(0, t)), col); }
    over(paint, "multiply"); g.globalCompositeOperation = "destination-in"; g.drawImage(keep, 0, 0, w, h);
    if (o.g?.a) { const [x0, y0, x1, y1] = along(o.g, w, h), m = g.createLinearGradient(x0, y0, x1, y1); for (const [t, a] of o.g.a) m.addColorStop(t, `rgba(0,0,0,${1 - a})`); over(m, "destination-in"); }
  }
  c.style.cssText = `position:absolute;left:0;top:0;width:${w}px;height:${h}px;opacity:${1 - i.a};${o.c ? `border-radius:${o.c}px;` : ""}`;
  return c;
}

const wrapped = (words, face, size, w) => { // the lines, or null when a word is wider than the label
  pen.font = css(face, size / line(face)); const out = [];
  for (const part of words.split("\n")) { let now = ""; for (const word of part.split(" ")) { const next = now ? `${now} ${word}` : word; if (pen.measureText(next).width <= w || !now) { now = next; if (!out.length && pen.measureText(word).width > w) return null; } else { out.push(now); now = word; } if (pen.measureText(word).width > w) return null; } out.push(now); }
  return out;
};
function words(o, w, h, parent) {
  const t = o.t; let size = t.z, lines;
  if (size) lines = t.w ? wrapped(t.s, t.face, size, w) ?? [t.s] : t.s.split("\n");
  else for (size = Math.min(100, Math.floor(h)); size > 1; size -= size > 20 ? 0.5 : 0.25) { lines = wrapped(t.s, t.face, size, w); if (lines && lines.length * size <= h + 0.01) break; }
  lines ??= [t.s];
  const lead = size * (t.l ?? 1), high = lines.length * lead, top = t.y === "Top" ? 0 : t.y === "Bottom" ? h - high : (h - high) / 2;
  pen.font = css(t.face, 100); const m = pen.measureText("H"), up = m.fontBoundingBoxAscent / (m.fontBoundingBoxAscent + m.fontBoundingBoxDescent) * size + (lead - size) / 2;
  const x = t.x === "Left" ? 0 : t.x === "Right" ? w : w / 2, anchor = t.x === "Left" ? "start" : t.x === "Right" ? "end" : "middle";
  const safe = (v) => v.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const rows = (paint) => lines.map((v, i) => `<text x="${x}" y="${top + i * lead + up}" text-anchor="${anchor}" ${paint}>${safe(v)}</text>`).join("");
  const id = `t${(words.n = (words.n ?? 0) + 1)}`; let out = "";
  for (const k of (o.k ?? []).filter((k) => k.t && k.w > 0)) out += rows(`fill="${rgba(k.f, k.a)}" stroke="${rgba(k.f, k.a)}" stroke-width="${k.w * 2}" stroke-linejoin="${k.j === "Miter" ? "miter" : k.j === "Bevel" ? "bevel" : "round"}"`);
  if (o.g) { const [x0, y0, x1, y1] = along(o.g, w, h); out += `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="${x0}" y1="${y0}" x2="${x1}" y2="${y1}">${stops(o.g, t.f, t.a).map(([q, c]) => `<stop offset="${q}" stop-color="${c}"/>`).join("")}</linearGradient>`; }
  out += rows(`fill="${o.g ? `url(#${id})` : rgba(t.f, t.a)}"`);
  const d = box(0, 0, w, h);
  d.innerHTML = `<svg width="${w}" height="${h}" style="position:absolute;left:0;top:0;overflow:visible;font:${css(t.face, size / line(t.face)).replace(/"/g, "'")};white-space:pre">${out}</svg>`;
  parent.append(d);
}

function border(k, w, h, corner) {
  const t = k.w, off = k.o ?? 0, inside = k.p === "Inner" ? -t : k.p === "Center" ? -t / 2 : 0, grow = t + inside + off;
  const d = box(-grow, -grow, w + grow * 2, h + grow * 2), r = corner > 0 ? Math.max(0, corner + grow) : k.j === "Miter" ? 0 : t;
  d.style.boxSizing = "border-box"; d.style.borderRadius = `${r}px`;
  if (k.g) { d.style.background = falling(k.g, k.f, k.a, w + grow * 2, h + grow * 2); d.style.padding = `${t}px`; d.style.mask = "linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0)"; if (r > t) { d.style.mask = ""; d.style.webkitMask = ""; d.style.background = "none"; const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), W = w + grow * 2, H = h + grow * 2, id = `k${(border.n = (border.n ?? 0) + 1)}`, [x0, y0, x1, y1] = along(k.g, W, H); s.setAttribute("width", W); s.setAttribute("height", H); s.style.cssText = "position:absolute;left:0;top:0;overflow:visible"; s.innerHTML = `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="${x0}" y1="${y0}" x2="${x1}" y2="${y1}">${stops(k.g, k.f, k.a).map(([q, c]) => `<stop offset="${q}" stop-color="${c}"/>`).join("")}</linearGradient><rect x="${t / 2}" y="${t / 2}" width="${W - t}" height="${H - t}" rx="${r - t / 2}" fill="none" stroke="url(#${id})" stroke-width="${t}"/>`; d.style.padding = 0; d.append(s); } }
  else d.style.border = `${t}px solid ${rgba(k.f, k.a)}`;
  return d;
}

function draw(o, turned) {
  const [x, y, w, h] = o.b, d = box(x, y, w, h, o.z ?? 1), spun = turned || !!o.r;
  d.style.isolation = "isolate"; if (o.r) d.style.transform = `rotate(${o.r}deg)`;
  if (o.clip && !spun) d.style.overflow = "hidden"; // the engine does not clip what is turned
  if (w <= 0 || h <= 0) return d;
  const radius = o.c ? `border-radius:${o.c}px;` : "";
  if (o.s) for (const s of o.s) { const e = box(0, 0, w, h); e.style.cssText += `${radius}box-shadow:${s.i ? "inset " : ""}${s.x}px ${s.y}px ${s.b}px ${s.e}px ${rgba(s.f, s.a)};`; d.append(e); }
  for (const k of [...(o.k ?? [])].filter((k) => !(k.t && o.t) && k.w > 0).sort((a, b) => (a.z ?? 1) - (b.z ?? 1))) d.append(border(k, w, h, o.c ?? 0));
  if (o.f) { const e = box(0, 0, w, h); e.style.cssText += `${radius}background:${o.g && !o.t ? falling(o.g, o.f[0], o.f[1], w, h) : rgba(o.f[0], o.f[1])};`; d.prepend(e); }
  if (o.s) d.prepend(...[...d.children].filter((e) => e.style.boxShadow));
  if (o.i) d.append(image(o, w, h));
  if (o.t) words(o, w, h, d);
  for (const kid of o.kids ?? []) d.append(draw(kid, spun));
  if (o.bar) { const e = box(w - o.bar[0], 0, o.bar[0], h * o.bar[1], 9999); e.style.background = `#${o.bar[2]}`; d.append(e); }
  return d;
}
function roblox(tree, into) { const d = draw(tree); into.replaceChildren(d); return d; }

async function robloxReady(trees) {
  const pictures = new Set(), fonts = new Set();
  const walk = (o) => { if (o.i) pictures.add(o.i.u); if (o.t) fonts.add(css(o.t.face, 40)); for (const k of o.kids ?? []) walk(k); };
  trees.forEach(walk);
  await Promise.all([...[...fonts].map((f) => document.fonts.load(f, "Aa0")), ...[...pictures].map(async (name) => { const p = new Image(); p.src = `devflow/library/ui-kit/textures/${name}.png`; await p.decode(); PICTURES[name] = p; })]);
}
