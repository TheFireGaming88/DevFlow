// `df.stage`: a small 3D stage for models (OBJ files with their texture) and effect meshes.
// Light, shadow, rim and glow are made for showing a model well and for judging an effect;
// a game engine lights things in its own way.
(() => {
  const V = {
    sub: (a, b) => a.map((v, i) => v - b[i]),
    dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
    cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
    unit: (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); },
  };
  const times = (a, b) => {
    const out = new Array(16).fill(0);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) out[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
    return out;
  };
  const lookAt = (eye, at) => {
    const z = V.unit(V.sub(eye, at));
    const x = V.unit(V.cross(Math.abs(z[1]) > 0.999 ? [0, 0, -1] : [0, 1, 0], z));
    const y = V.cross(z, x);
    return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -V.dot(x, eye), -V.dot(y, eye), -V.dot(z, eye), 1];
  };
  const lens = (angle, wide, near, far) => {
    const f = 1 / Math.tan((angle * Math.PI) / 360);
    return [f / wide, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0];
  };
  const flat = (r, far) => [1 / r, 0, 0, 0, 0, 1 / r, 0, 0, 0, 0, -2 / far, 0, 0, 0, -1, 1];
  const placed = ({ at = [0, 0, 0], turn = [0, 0, 0], scale = 1 }) => {
    const [a, b, c] = turn.map((d) => (d * Math.PI) / 180);
    const [sx, sy, sz] = Array.isArray(scale) ? scale : [scale, scale, scale];
    const [ca, sa, cb, sb, cc, sc] = [Math.cos(a), Math.sin(a), Math.cos(b), Math.sin(b), Math.cos(c), Math.sin(c)];
    // about x, then y, then z, as in Maya
    return [
      cb * cc * sx, cb * sc * sx, -sb * sx, 0,
      (sa * sb * cc - ca * sc) * sy, (sa * sb * sc + ca * cc) * sy, sa * cb * sy, 0,
      (ca * sb * cc + sa * sc) * sz, (ca * sb * sc - sa * cc) * sz, ca * cb * sz, 0,
      ...at, 1,
    ];
  };
  const rgb = (value) => {
    if (Array.isArray(value)) return value;
    const n = parseInt(value.replace("#", ""), 16);
    return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  };
  const text = async (url) => {
    const got = await fetch(url);
    if (!got.ok) throw new Error(`df.stage: ${url} cannot be read`);
    return got.text();
  };

  const MAPS = { map_Kd: "map", norm: "normals", map_Pr: "roughs", map_Pm: "metals", map_Ke: "glows" };
  // OBJ (with its MTL): one drawn piece for each object and material.
  const parse = async (url) => {
    const [points, corners, given, parts, paints] = [[], [], [], [], {}]; // given: the file's own normals
    let [name, paint, part, first] = ["", "", null, 0]; // first: the number of the object's first point
    const near = (file) => new URL(file, new URL(url, location.href)).href;
    for (const line of (await text(url)).split(/\r?\n/)) {
      const [kind, ...rest] = line.trim().split(/\s+/);
      if (kind === "v") points.push(rest.slice(0, 3).map(Number));
      else if (kind === "vt") corners.push(rest.slice(0, 2).map(Number));
      else if (kind === "vn") given.push(rest.slice(0, 3).map(Number));
      else if (kind === "o" || kind === "g") { name = rest.join(" "); part = null; first = points.length; }
      else if (kind === "usemtl") { paint = rest.join(" "); part = null; }
      else if (kind === "mtllib") {
        let now = null;
        for (const row of (await text(near(rest.join(" ")))).split(/\r?\n/)) {
          const [key, ...value] = row.trim().split(/\s+/);
          if (key === "newmtl") paints[value.join(" ")] = now = {};
          else if (now && key === "Kd") now.colour = value.map(Number);
          else if (now && key === "Ke") now.glow = Math.max(...value.map(Number));
          else if (now && key === "Ns") now.gloss = Math.min(1, Number(value[0]) / 250);
          else if (now && key === "Pm") now.metal = Number(value[0]);
          else if (now && MAPS[key]) now[MAPS[key]] = near(value.join(" "));
        }
      } else if (kind === "f") {
        if (!part) parts.push((part = { name, paint, first, faces: [] }));
        part.faces.push(rest.map((c) => {
          const [v, t, n] = c.split("/").map(Number), at = (i, list) => (i ? (i < 0 ? list.length + i : i - 1) : -1);
          return [at(v, points), at(t, corners), at(n, given)];
        }));
      }
    }
    return parts.map((p) => ({ name: p.name, ...(paints[p.paint] || {}), points, corners, given, first: p.first, faces: p.faces }));
  };
  // Triangles with the normals of the file (a baked normal map fits only those); without them,
  // or when `soft` is asked for, with normals that are soft up to so many degrees.
  const triangles = ({ points, corners, given = [], faces }, wanted) => {
    const soft = wanted ?? 45;
    const limit = Math.cos((soft * Math.PI) / 180);
    const own = faces.map((f) => {
      const n = [0, 0, 0];
      f.forEach(([v], i) => {
        const [a, b] = [points[v], points[f[(i + 1) % f.length][0]]];
        n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1]);
      });
      return n;
    });
    const units = own.map(V.unit);
    const around = new Map();
    faces.forEach((f, i) => f.forEach(([v]) => { if (!around.has(v)) around.set(v, []); around.get(v).push(i); }));
    const out = [], who = []; // who: the point behind each corner, for a skin
    faces.forEach((f, i) => {
      const full = f.map(([v, t, file]) => {
        const n = [0, 0, 0], kept = wanted == null && given[file];
        if (kept) return [...points[v], ...V.unit(kept), ...(t >= 0 ? corners[t] : [0, 0])];
        for (const j of around.get(v)) if (V.dot(units[i], units[j]) >= limit) for (let k = 0; k < 3; k++) n[k] += own[j][k];
        return [...points[v], ...V.unit(n), ...(t >= 0 ? corners[t] : [0, 0])];
      });
      for (let k = 1; k < full.length - 1; k++) { out.push(...full[0], ...full[k], ...full[k + 1]); who.push(f[0][0], f[k][0], f[k + 1][0]); }
    });
    return Object.assign(new Float32Array(out), { who });
  };

  const VERTEX = `#version 300 es
in vec3 p; in vec3 n; in vec2 t; in vec4 who, how; uniform mat4 model, view, sun, bones[64]; uniform mat3 turn; uniform float skinned;
out vec3 world, normal; out vec2 uv; out vec4 shade;
void main() {
  mat4 m = model; mat3 r = turn;
  if (skinned > .5) { m = bones[int(who.x)] * how.x + bones[int(who.y)] * how.y + bones[int(who.z)] * how.z + bones[int(who.w)] * how.w; r = mat3(m); }
  vec4 w = m * vec4(p, 1.); world = w.xyz; normal = r * n; uv = t; shade = sun * w; gl_Position = view * w;
}`;
  const NOISE = `
uniform sampler2D grain;
float h(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float cloud(vec2 p) { return texture(grain, p / 16.).r; }`;
  const RAMP = `
vec3 fire(float x) { return vec3(smoothstep(.0, .45, x), pow(smoothstep(.15, .8, x), 1.4), pow(smoothstep(.55, 1.1, x), 2.)); }`;
  // Light as in a studio: a warm key with shadows, two edge lights from behind, a sky with soft
  // boxes that metal and wet skin mirror, and up to four lamps that effects bring with them.
  const SOLID = `#version 300 es
precision highp float; precision highp sampler2D; precision highp sampler2DShadow;
in vec3 world, normal; in vec2 uv; in vec4 shade; out vec4 colour; ${NOISE}
uniform vec3 eye, light, warm, tint, rim, rimway, up, down, hot; uniform vec4 has, lampAt[4]; uniform vec3 lampTint[4];
uniform sampler2DShadow depth; uniform sampler2D map, normals, roughs, metals, glows;
uniform vec4 fog, mist; uniform float unlit, shown, tiled;
uniform float glowing, glow, gloss, metal, bump, lit, ground, dark, wet, cracks, heat, reach, scale;
const float PI = 3.14159265;
vec3 lin(vec3 c) { return pow(c, vec3(2.2)); }
vec3 bent(vec3 n, vec3 m) {
  vec3 a = dFdx(world), b = dFdy(world); vec2 c = dFdx(uv), d = dFdy(uv); vec3 s = cross(b, n), q = cross(n, a);
  vec3 t = s * c.x + q * d.x, w = s * c.y + q * d.y; float k = max(dot(t, t), dot(w, w));
  return k > 0. ? normalize(mat3(t / sqrt(k), w / sqrt(k), n) * m) : n;
}
vec3 around(vec3 r, float rough) {
  vec3 c = mix(lin(down) * .5, lin(up), smoothstep(-.5 - rough * .4, .6 + rough * .4, r.y));
  float soft = .06 + rough * .7;
  c += warm * 2.6 * smoothstep(.86 - soft, .9 + soft, dot(r, light)) / (1. + rough * 5.);
  c += lin(rim) * 1.6 * smoothstep(.72 - soft, .8 + soft, dot(r, rimway)) / (1. + rough * 4.);
  return c + .25 * lin(up) * smoothstep(.02 + soft, 0., abs(r.y - .55)) * (1. - rough);
}
vec3 ray(vec3 l, vec3 tone, vec3 n, vec3 v, vec3 base, vec3 f0, float rough, float shut) {
  float nl = max(dot(n, l), 0.); if (nl <= 0.) return vec3(0);
  vec3 q = normalize(l + v); float a = rough * rough, nh = max(dot(n, q), 0.), nv = max(dot(n, v), .02);
  float d = nh * nh * (a * a - 1.) + 1.; float spread = a * a / (PI * d * d + 1e-5);
  float k = (rough + 1.) * (rough + 1.) / 8.; float seen = 1. / (4. * (nl * (1. - k) + k) * (nv * (1. - k) + k));
  vec3 f = f0 + (1. - f0) * pow(1. - max(dot(q, v), 0.), 5.);
  return (base * (1. - f) / PI + min(f * spread * seen, vec3(24.))) * tone * nl * shut;
}
vec2 cells(vec2 p) {
  vec2 c = floor(p), best = vec2(9.); 
  for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) { vec2 o = c + vec2(i, j); vec2 e = o + .5 + .8 * (vec2(h(o), h(o + 31.7)) - .5) - p;
    float d = length(e); if (d < best.x) best = vec2(d, best.x); else best.y = min(best.y, d); } return best;
}
float high(vec2 p) { return cloud(p * 1.3) * .6 + cloud(p * 5.) * .25 + cloud(p * 17.) * .15; }
void main() {
  vec3 q = shade.xyz / shade.w * .5 + .5, n = normalize(normal), v = normalize(eye - world); float seen = 0.;
  float slack = .0012 + .004 * (1. - clamp(dot(n, light), 0., 1.));
  for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) seen += texture(depth, vec3(q.xy + vec2(i, j) / 900., q.z - slack));
  seen = (any(lessThan(q, vec3(0))) || any(greaterThan(q, vec3(1)))) ? 1. : seen / 9.;
  float away = length(uv), alpha = 1.;
  if (ground > .5 && ground < 1.5) { colour = vec4(0, 0, 0, (1. - seen) * dark * smoothstep(1., .35, away)); return; }
  vec3 base = lin(tint), fire = vec3(0); float rough = clamp(1. - gloss, .05, 1.), hard = metal, shut = 1.;
  if (ground > 1.5) {
    vec2 g = world.xz / scale; float e = .02;
    float a = high(g); vec2 slope = vec2(high(g + vec2(e, 0)) - a, high(g + vec2(0, e)) - a) / e;
    vec2 tiles = cells(g * .9 + .35 * vec2(cloud(g * 2.), cloud(g * 2. + 9.))); float gap = tiles.y - tiles.x;
    float split = cracks * smoothstep(.09, .0, gap);
    base *= mix(.45, 1.5, a) * (1. - .85 * split); n = normalize(vec3(-slope.x * .55, 1., -slope.y * .55));
    float pool = wet * smoothstep(.52, .4, cloud(g * .8 + 3.)); rough = mix(mix(.95, .6, a), .06, pool); n = normalize(mix(n, vec3(0, 1, 0), pool)); base *= 1. - .5 * pool;
    if (tiled > 0.) { vec2 w = world.xz / tiled, l = abs(fract(w) - .5), d = fwidth(w); float line = smoothstep(.5 - .012 - max(d.x, d.y), .5, max(l.x, l.y)); base = lin(tint) * mix(.86, 1.08, mod(floor(w.x) + floor(w.y), 2.)) * (1. - .22 * line * smoothstep(.6, .1, max(d.x, d.y))); n = vec3(0, 1, 0); rough = .85; }
    float near = length(world.xz) / max(reach, .001); float burnt = heat * smoothstep(1., .25, near + (cloud(g * 3.) - .5) * .6);
    fire = lin(hot) * burnt * (smoothstep(.16, .0, gap) * 9. + smoothstep(.45, 0., gap) * .5) * step(.001, heat); base *= 1. - .6 * min(burnt, 1.);
    alpha = smoothstep(1., .3, away);
  } else {
    if (has.x > .5) base *= lin(texture(map, uv).rgb);
    if (has.y > .5) { vec3 m = texture(normals, uv).xyz * 2. - 1.; m.xy *= bump; n = bent(n, normalize(m)); }
    if (has.z > .5) rough = clamp(texture(roughs, uv).r, .05, 1.);
    if (has.w > .5) hard = texture(metals, uv).r;
    fire = glowing > .5 ? lin(texture(glows, uv).rgb) * (glow > 0. ? glow : 1.) * 5. : base * glow * 4.;
  }
  if (dot(n, v) < 0.) n = normalize(n - 1.05 * dot(n, v) * v);
  vec3 f0 = mix(vec3(.04), base, hard), flesh = base * (1. - hard);
  vec3 c = ray(light, warm * 4.2 * lit, n, v, flesh, f0, rough, mix(.04, 1., seen));
  c += ray(rimway, lin(rim) * 5., n, v, flesh, f0, rough, 1.);
  c += ray(normalize(vec3(-rimway.x, rimway.y * .4, rimway.z) + .15 * v), lin(rim) * 1.8, n, v, flesh, f0, rough, 1.);
  for (int i = 0; i < 4; i++) if (lampAt[i].w > 0.) { vec3 d = lampAt[i].xyz - world; float r = length(d) / lampAt[i].w; if (r > 1.) continue;
    c += ray(normalize(d), lampTint[i] * 5. * pow(clamp(1. - r * r, 0., 1.), 2.) / (.25 + r * r * 4.), n, v, flesh, f0, rough, 1.); }
  c += flesh * mix(lin(down), lin(up), n.y * .5 + .5) * .42;
  vec3 r = reflect(-v, n); float nv = max(dot(n, v), 0.); vec4 k = rough * vec4(-1., -.0275, -.572, .022) + vec4(1., .0425, 1.04, -.04);
  float g = min(k.x * k.x, exp2(-9.28 * nv)) * k.x + k.y; vec2 share = vec2(-1.04, 1.04) * g + k.zw;
  c += around(r, rough) * (f0 * share.x + share.y) * mix(.55, 1., seen);
  if (unlit > 0.) { vec3 y = min(base * mix(.8, 1., seen), .86), a = 2.51 - 2.43 * y, b = .03 - .59 * y; c = mix(c, (sqrt(b * b + .56 * a * y) - b) / (2. * a) / shown, unlit); } // undoes the film's curve
  c += fire;
  if (ground < .5 || ground > 1.5) { float far = length(eye - world); c = mix(c, lin(fog.rgb), 1. - exp(-pow(far * fog.a, 1.5))); if (mist.a > 0.) c = mix(c, lin(mist.rgb), .85 * exp(-max(world.y, 0.) * mist.a)); }
  colour = vec4(c, 1) * alpha;
}`;
  // What lies behind everything: sky with sun and clouds, or space with stars and nebulas.
  const BEHIND = `#version 300 es
precision highp float; in vec2 uv; out vec4 colour; ${NOISE}
uniform vec3 right, above, ahead, top, horizon, under, sunway, suntint, nebulaA, nebulaB; uniform float wide, tall, sunsize, stars, nebula, clouds, drift, band;
float deep(vec3 d, float s) { vec3 w = pow(abs(d), vec3(4.)); w /= w.x + w.y + w.z; return cloud(d.yz * s + 3.) * w.x + cloud(d.xz * s) * w.y + cloud(d.xy * s + 7.) * w.z; }
float dots(vec3 d, float s, float few) { vec3 a = abs(d); vec2 q = a.x > a.y && a.x > a.z ? d.yz / a.x + 3. : a.y > a.z ? d.xz / a.y + 7. : d.xy / a.z + 11.; q *= s; vec2 c = floor(q); float own = h(c);
  vec2 o = .5 + .7 * (vec2(h(c + 3.1), h(c + 9.7)) - .5); float r = length(fract(q) - o); float big = .02 + .09 * pow(h(c + 5.5), 12.); return step(few, own) * (smoothstep(big, 0., r) * 1.6 + .25 * smoothstep(big * 4., 0., r) * step(.05, big)); }
void main() {
  vec3 d = normalize(ahead + right * (uv.x * 2. - 1.) * wide + above * (uv.y * 2. - 1.) * tall);
  vec3 c = d.y > 0. ? mix(horizon, top, pow(clamp(d.y * 1.15, 0., 1.), .55)) : mix(horizon, under, pow(clamp(-d.y * 3., 0., 1.), .5));
  c += horizon * band * exp(-abs(d.y) * 26.);
  if (nebula > 0.) { float a = deep(d + .12 * deep(d, 3.), 1.7), b = deep(d * 1.1 + 2., 4.1); float m = smoothstep(.45, .85, a * .75 + b * .35); c += nebula * m * mix(nebulaA, nebulaB, smoothstep(.3, .7, deep(d + 5., 1.3))) * (.4 + 1.3 * pow(b, 2.)); }
  if (stars > 0.) { vec3 t = mix(vec3(.6, .75, 1.), vec3(1., .85, .6), deep(d, 9.)); c += stars * t * (dots(d, 34., .75) + dots(d + .01, 70., .7) * .7 + dots(d, 11., .93) * 1.6) * smoothstep(-.02, .1, d.y + .3); }
  if (clouds > 0. && d.y > .01) { vec2 q = d.xz / (d.y + .16) * 1.3 + drift; float a = cloud(q) * .6 + cloud(q * 2.7 + 3.) * .28 + cloud(q * 6.3) * .12; float m = smoothstep(.62 - clouds * .3, .86 - clouds * .22, a) * smoothstep(.01, .16, d.y);
    float lit = clamp(.65 + 2. * (a - (cloud(q + sunway.xz * .12) * .6 + cloud((q + sunway.xz * .12) * 2.7 + 3.) * .28 + .06)), .25, 1.3); c = mix(c, mix(horizon * .8, suntint, .55) * lit, m * .92); }
  if (sunsize > 0.) { float s = dot(d, sunway), r = cos(sunsize * .0175); c += suntint * (smoothstep(r - .0006, r + .0004, s) * 5. + pow(max(s, 0.), 220.) * .9 + pow(max(s, 0.), 18.) * .22); }
  colour = vec4(c, 1);
}`;
  const EFFECT = `#version 300 es
precision highp float; in vec3 world, normal; in vec2 uv; out vec4 colour; ${NOISE}
uniform vec3 eye, hot, cold, deep; uniform sampler2D map; uniform vec2 scroll, tile, ends; uniform float mapped, alpha, gone, edge, rough, power, added, warp, base, drawn;
void main() {
  vec2 q = uv * tile + scroll; if (warp > 0.) q += warp * (vec2(cloud(uv * tile * 3. + scroll * 1.7), cloud(uv * tile * 3. - scroll * 1.3 + 5.)) - .5);
  vec4 paint = mapped > .5 ? texture(map, q) : vec4(1);
  float a = paint.a * (mapped > .5 ? max(paint.r, max(paint.g, paint.b)) : 1.);
  if (warp > 0. && mapped > .5) { vec4 two = texture(map, q * vec2(1., .77) + scroll * .6 + .37); a = a * (.55 + .9 * two.a * max(two.r, max(two.g, two.b))); }
  float n = cloud(uv * rough + 7.) * .85 + a * .15 + .001, eaten = smoothstep(gone - .001, gone + .12, n);
  float burning = gone > 0. ? smoothstep(gone + .2, gone + .06, n) * eaten : 0.;
  float facing = abs(dot(normalize(normal), normalize(eye - world)));
  a *= (gone > 0. ? eaten : 1.) * mix(1., edge > 0. ? pow(1. - facing, 1.5) : pow(facing, 1.5), abs(edge)) * alpha;
  a *= smoothstep(0., max(ends.x, .0001), uv.y) * smoothstep(0., max(ends.y, .0001), 1. - uv.y) * smoothstep(-.02, .06, (world.y - base) + .06);
  float core = smoothstep(.5, 1.05, a); vec3 c = mix(mix(deep, cold, smoothstep(.02, .4, a)), hot, max(core * core, burning * .8)) * (mapped > .5 ? mix(vec3(1), paint.rgb / max(max(paint.r, max(paint.g, paint.b)), .001), .6) : vec3(1));
  c = pow(c, vec3(2.2)) * power * (1. + 2. * core + 1.5 * burning); a = min(a, 1.);
  if (drawn > .5) { a = paint.a * alpha * smoothstep(-.02, .06, (world.y - base) + .06); c = pow(paint.rgb, vec3(2.2)) * power; } colour = vec4(c * a, a * (1. - added));
}`;
  // Particles and lightning: squares that face the camera, painted here. `kind` see KINDS.
  const BITS = `#version 300 es
in vec3 p; in vec2 t; in vec4 hotIn, coldIn, info; uniform mat4 view; out vec2 uv; out vec4 hot, cold; flat out vec4 facts; out float over; uniform float base;
void main() { uv = t; hot = hotIn; cold = coldIn; facts = info; over = p.y - base; gl_Position = view * vec4(p, 1.); }`;
  const BIT = `#version 300 es
precision highp float; in vec2 uv; in vec4 hot, cold; flat in vec4 facts; in float over; out vec4 colour; uniform vec2 sunside; ${NOISE} ${RAMP}
void main() {
  float kind = facts.x, seed = facts.y * 91., age = facts.z, added = facts.w, r = length(uv), a = 0.; vec3 c = hot.rgb;
  if (kind < .5) { float w = exp(-uv.y * uv.y * 9.) - .0001; a = w * smoothstep(-1., .75, uv.x) * smoothstep(1., .8, uv.x) * hot.a; c = mix(cold.rgb, hot.rgb, w * w * smoothstep(-.6, .6, uv.x)) * (1. + 2. * pow(w, 6.)); }
  else if (kind < 1.5) {
    vec2 q = uv * 1.5 + seed; float n = cloud(q + vec2(0, -age * .5)), m = cloud(q * 2.6 - age * .7 + 4.); float thick = smoothstep(.95, .15, r + (n - .5) * 1.1 + (m - .5) * .35);
    float lean = cloud(q + sunside * .22) - n; float day = clamp(.5 + dot(uv, sunside) * .38 - lean * 2.4, 0.06, 1.5);
    a = thick * cold.a * smoothstep(age * 1.1 - .55, age * 1.1 + .15, n * .7 + m * .5); float burn = hot.a * pow(max(1. - age * 1.6, 0.), 1.6) * smoothstep(.35, .8, m * .6 + n * .5 + (1. - r) * .15);
    c = cold.rgb * day + hot.rgb * burn * 3.; }
  else if (kind < 2.5) { a = pow(max(1. - r, 0.), 2.4) * hot.a; c = mix(cold.rgb, hot.rgb, a); }
  else if (kind < 3.5) { // a splinter: the flat sides of a stone, each with a light of its own
    float far = -1., own = 0.; for (int i = 0; i < 6; i++) { float g = (float(i) + .7 * h(vec2(seed, float(i)))) * 1.0472; float d = dot(uv, vec2(cos(g), sin(g))) / (.42 + .45 * h(vec2(float(i), seed))); if (d > far) { far = d; own = g; } }
    a = step(far, 1.) * cold.a; float top = step(far, .45 + .2 * h(vec2(seed, 9.))); vec2 f = vec2(cos(own + age * 4.), sin(own + age * 4.));
    c = cold.rgb * mix(.25 + 1.1 * max(dot(f, sunside), 0.), .8, top) + hot.rgb * hot.a * .3 * pow(max(1. - age * 2.2, 0.), 2.) * (1. - top); }
  else if (kind < 4.5) {
    vec2 q = uv * vec2(1.25, 1.) + seed; float n = cloud(q * 1.7 + vec2(0, -age * 1.6)), m = cloud(q * 4.3 + vec2(3, -age * 2.6)); float body = 1.12 - r * 1.05 + (n - .5) * 1.25 + (m - .5) * .55;
    float x = body - age * age * 1.25 - age * .15; a = smoothstep(.12, .5, x) * hot.a; float hue = clamp(x * .95 - age * .12, 0., 1.); vec3 own = fire(hue); c = mix(own * vec3(1., .82, .7), mix(cold.rgb, hot.rgb, hue) * hue * 1.6, cold.a) * (.35 + 2.2 * hue * hue); }
  else if (kind < 5.5) { float s = max(0., 1. - r); a = (pow(s, 6.) * 1.4 + .05 * s * s * (1. / (abs(uv.y) * 26. + .06) + .6 / (abs(uv.x) * 30. + .06))) * hot.a; c = mix(cold.rgb, hot.rgb, clamp(a, 0., 1.)); }
  else { float d = abs(uv.y); a = (exp(-d * d * 220.) * 1.6 + exp(-d * 7.) * .35 * (1. - d)) * hot.a; c = mix(cold.rgb, hot.rgb, exp(-d * d * 120.)) * (1. + 3. * exp(-d * d * 220.)); }
  a *= smoothstep(-.02, .1, over + .1); a = clamp(a, 0., 1.5); if (a < .003) discard; colour = vec4(c * a, min(a, 1.) * (1. - added));
}`;
  const SCREEN = `#version 300 es
in vec2 p; out vec2 uv; void main() { uv = p * .5 + .5; gl_Position = vec4(p, 0, 1); }`;
  const LESS = `#version 300 es
precision highp float; in vec2 uv; out vec4 colour; uniform sampler2D from; uniform vec2 one; uniform float first;
vec4 g(vec2 o) { vec4 c = texture(from, uv + o * one); if (first > .5) { float l = max(c.r, max(c.g, c.b)); c.rgb *= smoothstep(.75, 2.2, l); c.rgb = min(c.rgb, vec3(30.)); } return c; }
void main() { colour = (g(vec2(0)) * 4. + g(vec2(1, 1)) + g(vec2(-1, 1)) + g(vec2(1, -1)) + g(vec2(-1, -1))) / 8.; }`;
  const MORE = `#version 300 es
precision highp float; in vec2 uv; out vec4 colour; uniform sampler2D from; uniform vec2 one;
void main() { vec4 c = vec4(0); for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) c += texture(from, uv + vec2(i, j) * one) * float((2 - abs(i)) * (2 - abs(j))); colour = c / 16.; }`;
  // What a film camera and a grade add: the glow of bright things, waves that bend the picture,
  // a rush towards one point, colour fringes, a flash, the two-tone frame of a hit.
  const FILM = `#version 300 es
precision highp float; in vec2 uv; out vec4 colour; uniform sampler2D from, halo; uniform vec4 wave[4]; uniform vec2 rushAt; uniform vec4 hole; uniform float wavePower[4], wide, bloom, exposure, flash, hit, rush, fringe, contrast, colourful;
vec3 film(vec3 x) { return clamp(x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14), 0., 1.); }
void main() {
  vec2 q = uv; if (hole.w > 0.) { vec2 d = (uv - hole.xy) * vec2(wide, 1.); float l = max(length(d), hole.z * .7); q -= normalize(d + 1e-5) / vec2(wide, 1.) * hole.w * hole.z * hole.z / l * exp(-l / (hole.z * 5.)); }
  for (int i = 0; i < 4; i++) if (wavePower[i] != 0.) { vec2 d = (uv - wave[i].xy) * vec2(wide, 1.); float l = length(d), x = (l - wave[i].z) / wave[i].w; q -= normalize(d + 1e-5) / vec2(wide, 1.) * wavePower[i] * x * exp(-x * x) * .08; }
  vec4 c = vec4(0); vec2 way = q - rushAt; float side = fringe * .012 + rush * .004;
  if (rush > 0. || side > 0.) { float total = 0.; for (int i = 0; i < 10; i++) { float k = float(i) / 9., w = 1. - .6 * k; vec2 o = q - way * k * rush * .16; vec4 s = texture(from, o); if (side > 0.) { s.r = texture(from, o - way * side).r; s.b = texture(from, o + way * side).b; } c += s * w; total += w; if (rush <= 0.) break; } c /= total; }
  else c = texture(from, q);
  c.rgb += texture(halo, q).rgb * bloom; c.rgb = pow(film(c.rgb * exposure), vec3(1. / 2.2));
  float grey = dot(c.rgb, vec3(.3, .59, .11)); c.rgb = mix(vec3(grey), c.rgb, colourful); c.rgb = clamp(mix(c.rgb, c.rgb * c.rgb * (3. - 2. * c.rgb), contrast), 0., 1.);
  if (hit > 0.) { float two = smoothstep(.42, .5, grey); c = mix(c, vec4(vec3(1. - two), 1), hit); }
  c = mix(c, vec4(1), flash); c.a = max(c.a, max(c.r, max(c.g, c.b))); colour = c;
}`;
  const KINDS = ["spark", "smoke", "glow", "debris", "fire", "flare", "bolt"];
  // The same numbers every time: a clip must look alike whenever it is drawn.
  const chance = (seed) => { let a = (seed * 2654435761) >>> 0; return () => { a = (a + 0x6d2b79f5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

  window.df.stage = async (canvas, options = {}) => {
    const { width, height } = canvas;
    // detail: 0.5 draws with a quarter of the points, for drafts of a clip.
    const [fineW, fineH] = [width, height].map((v) => Math.max(16, Math.round(v * (options.detail || 1))));
    const out = canvas.getContext("2d");
    const drawn = Object.assign(document.createElement("canvas"), { width, height });
    const gl = drawn.getContext("webgl2", { antialias: true, alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true });
    if (!gl) throw new Error("df.stage: this browser has no WebGL 2");
    const program = (fragment, vertex = VERTEX, names = ["p", "n", "t", "who", "how"]) => {
      const made = gl.createProgram();
      for (const [kind, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
        const shader = gl.createShader(kind);
        gl.shaderSource(shader, source); gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
        gl.attachShader(made, shader);
      }
      names.forEach((name, i) => gl.bindAttribLocation(made, i, name));
      gl.linkProgram(made);
      const places = {};
      return { made, at: (name) => (places[name] ??= gl.getUniformLocation(made, name)) };
    };
    const [solid, effect] = [program(SOLID), program(EFFECT)];
    const behindAll = program(BEHIND, SCREEN, ["p"]);
    const bits = program(BIT, BITS, ["p", "t", "hotIn", "coldIn", "info"]);
    const [less, more, film] = [LESS, MORE, FILM].map((code) => program(code, SCREEN, ["p"]));
    // Light is added up in numbers far above white, where the computer can: only so does it glow.
    const deepColour = gl.getExtension("EXT_color_buffer_float") || gl.getExtension("EXT_color_buffer_half_float");
    gl.getExtension("OES_texture_float_linear");
    const finer = gl.getExtension("EXT_texture_filter_anisotropic");
    const [inside, format, kindOf] = deepColour ? [gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT] : [gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE];
    const layer = (w, h) => {
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, inside, w, h, 0, format, kindOf, null);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      const frame = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
      return { texture, frame, w, h };
    };
    const picturePlane = layer(fineW, fineH);
    const halos = [];
    for (let i = 1, [w, h] = [fineW >> 1, fineH >> 1]; i <= 6 && Math.min(w, h) > 8; i++, w >>= 1, h >>= 1) halos.push(layer(w, h));
    const smooth = gl.createFramebuffer(); // several samples a point, for clean edges
    const samples = Math.min(4, gl.getParameter(gl.MAX_SAMPLES));
    gl.bindFramebuffer(gl.FRAMEBUFFER, smooth);
    for (const [place, what] of [[gl.COLOR_ATTACHMENT0, inside], [gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24]]) {
      const store = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, store);
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, what, fineW, fineH);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, place, gl.RENDERBUFFER, store);
    }
    const whole = gl.createVertexArray();
    gl.bindVertexArray(whole);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const cloudArray = gl.createVertexArray(), cloudBuffer = gl.createBuffer();
    gl.bindVertexArray(cloudArray); gl.bindBuffer(gl.ARRAY_BUFFER, cloudBuffer);
    [[3, 0], [2, 12], [4, 20], [4, 36], [4, 52]].forEach(([size, start], i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, 68, start); });
    const SIZE = 2048;
    const depth = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, depth);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, SIZE, SIZE, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    const far = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, far);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    // Clouds that repeat after 16 cells, once worked out and then only looked up.
    const grain = gl.createTexture();
    {
      const side = 512, data = new Float32Array(side * side);
      for (let y = 0, i = 0; y < side; y++) for (let x = 0; x < side; x++) data[i++] = df.clouds(x / 32, y / 32, 7, 16);
      gl.bindTexture(gl.TEXTURE_2D, grain);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, side, side, 0, gl.RED, gl.FLOAT, data);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    }

    const pictures = new Map();
    // A texture from a file, or from a canvas the page painted.
    const picture = async (from) => {
      if (pictures.has(from)) return pictures.get(from);
      let image = from;
      if (typeof from === "string") { image = new Image(); image.src = from;
        await image.decode().catch(() => { throw new Error(`df.stage: the picture ${from} is missing or is none`); });
      }
      const made = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, made);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      if (finer) gl.texParameterf(gl.TEXTURE_2D, finer.TEXTURE_MAX_ANISOTROPY_EXT, 4);
      pictures.set(from, made);
      return made;
    };
    const buffer = (data, shares = null) => {
      const array = gl.createVertexArray();
      gl.bindVertexArray(array);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      [[3, 0], [3, 12], [2, 24]].forEach(([size, start], i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, 32, start); });
      if (shares) { // eight numbers for each corner: four joints and how much each of them pulls
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, shares, gl.STATIC_DRAW);
        [3, 4].forEach((i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 4, gl.FLOAT, false, 32, (i - 3) * 16); });
      }
      return { array, count: data.length / 8, skinned: Boolean(shares) };
    };
    const things = [];
    const add = async (parts, given) => {
      const low = [1e9, 1e9, 1e9], high = [-1e9, -1e9, -1e9];
      const pieces = [];
      for (const part of parts) {
        const data = triangles(part, given.soft);
        for (let i = 0; i < data.length; i += 8) for (let k = 0; k < 3; k++) { low[k] = Math.min(low[k], data[i + k]); high[k] = Math.max(high[k], data[i + k]); }
        const maps = {};
        for (const kind of Object.values(MAPS)) { const from = given[kind] ?? (kind === "map" || !given.map ? part[kind] : null); maps[kind] = from ? await picture(from) : null; }
        if (/outline/i.test(part.name)) Object.assign(part, { line: true });
        let shares = null;
        if (given.skin) { // {object: [[joint, share, joint, share...] for each point]}
          const own = given.skin[part.name] ?? given.skin[part.name.replace(/_outline$/i, "")];
          if (!own) throw new Error(`df.stage: the rig says nothing about ${part.name}`);
          shares = new Float32Array(data.who.length * 8);
          data.who.forEach((v, i) => { const one = own[v - part.first]; for (let k = 0; k < one.length / 2; k++) { shares[i * 8 + k] = one[k * 2]; shares[i * 8 + 4 + k] = one[k * 2 + 1]; } });
        }
        pieces.push({ ...part, ...buffer(data, shares), points: null, corners: null, faces: null, ...maps });
      }
      const thing = { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, visible: true, ...given, pieces, low, high };
      things.push(thing);
      return thing;
    };
    // A model with the pictures of its material (colour, normals, roughs, metals, glows).
    // Options: at, turn, scale, map, colour, glow, gloss (1 - roughness), metal, bump (1: how
    // strongly the normal map shows), soft, visible, flat (1: only its own colours, for paint
    // that holds its light already), parent (a thing it moves with), pivot (the point it turns
    // about), only (a pattern for the names of the objects to take). An object with "outline" in
    // its name is drawn as a line around the rest: from inside, in the colour `ink`. With `skin`
    // and `bones` (things, in the order the shares count them) it bends: see df.figure.
    const files = new Map();
    const load = async (url, given = {}) => {
      if (!files.has(url)) files.set(url, await parse(url));
      const parts = files.get(url).filter((p) => !given.only || new RegExp(given.only).test(p.name));
      if (!parts.length) throw new Error(`df.stage: ${url} has no object named like ${given.only}`);
      return add(parts.map((p) => ({ ...p })), given);
    };
    // The model with every object as a thing of its own, by name: for parts that move.
    const loadParts = async (url, given = {}) => {
      if (!files.has(url)) files.set(url, await parse(url));
      const all = {};
      for (const p of files.get(url)) (all[p.name.replace(/_outline$/i, "")] ??= []).push({ ...p });
      for (const [name, parts] of Object.entries(all)) all[name] = await add(parts, { ...given, ...(given.each?.[name] || {}) });
      return all;
    };
    let camera = [0, 0, 1]; // where it is
    const modelOf = (t) => {
      const [x, y, z] = t.pivot || [0, 0, 0];
      if (t.faces) t.turn = [t.faces === "all" ? Math.atan2(t.at[1] - camera[1], Math.hypot(camera[0] - t.at[0], camera[2] - t.at[2])) * 57.29578 : 0, Math.atan2(camera[0] - t.at[0], camera[2] - t.at[2]) * 57.29578, t.turn[2]];
      let m = placed(t);
      if (t.ahead) { const way = V.unit(V.sub(camera, t.at)); for (let k = 0; k < 3; k++) m[12 + k] += way[k] * t.ahead; }
      if (t.pivot) m = times(times([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1], m), [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -x, -y, -z, 1]);
      return t.parent ? times(modelOf(t.parent), m) : m;
    };
    // An effect mesh, drawn light on light. Change its fields from frame to frame:
    // scroll [u, v], tile, alpha, gone (0 to 1: eaten away), edge (1: glows at the rim, -1: in the
    // middle), ends [first, last] (how much of v fades out there), hot, cold and deep (colours of
    // the core, the body and the faint rim), power, warp (0 to 1: the texture boils), added (1:
    // adds light, 0: covers), drawn (true: the colours of the picture as they are).
    // A canvas as `map` may be painted again at any time: then call `renew()`.
    const loadEffect = async (url, given = {}) => {
      const one = await add(await parse(url), { effect: true, scroll: [0, 0], tile: [1, 1], ends: [0, 0], alpha: 1, gone: 0, edge: 0, rough: 6, hot: "#ffffff", cold: "#4aa8ff", power: 1.4, added: 1, warp: 0, ...given });
      one.renew = () => { gl.bindTexture(gl.TEXTURE_2D, one.pieces[0].map); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, given.map); gl.generateMipmap(gl.TEXTURE_2D); };
      return one;
    };
    // A flat picture in the scene, `size` [wide, high] about its lower middle, that always turns to
    // the camera (`faces`: true about its own axis, "all" up and down too). `from`: a file, or a
    // canvas. `ahead`: how far it stands nearer to
    // the camera than its place. For drawn fire, smoke, signs.
    const sheet = async (from, given = {}) => {
      const [w, h] = given.size ?? [2, 2], low = given.middle ? -h / 2 : 0, code = [`v ${-w / 2} ${low} 0`, `v ${w / 2} ${low} 0`, `v ${w / 2} ${low + h} 0`, `v ${-w / 2} ${low + h} 0`, "vt 0 0", "vt 1 0", "vt 1 1", "vt 0 1", "f 1/1 2/2 3/3 4/4"].join("\n");
      const url = URL.createObjectURL(new Blob([code])), one = await loadEffect(url, { map: from, drawn: true, added: 0, power: 1, faces: true, ...given, size: undefined, middle: undefined });
      URL.revokeObjectURL(url);
      return one;
    };
    // A lamp an effect brings along: at, colour, power, reach. The four strongest are lit.
    const [lamps, clouds] = [[], []];
    const light = (given = {}) => { const lamp = { at: [0, 1, 0], colour: "#ffb060", power: 1, reach: 6, ...given }; lamps.push(lamp); return lamp; };
    // Many small things. Set `time` (seconds) in every frame; each lives from its birth, between
    // born[0] and born[1], for life[0] to life[1] seconds, or again and again with loop: true.
    // Kinds: spark, smoke, glow, debris, fire, flare.
    const particles = (given = {}) => {
      const o = { kind: "spark", count: 60, at: [0, 0, 0], box: 0, way: [0, 1, 0], spread: 180, speed: [2, 6], drag: 2, fall: 0, wander: 0, swirl: 0, born: [0, 0], life: [0.4, 0.9], size: [0.05, 0.12], grow: [1, 1], stretch: 1, hot: "#fff2c8", cold: "#ff7a1c", power: 3, alpha: 1, added: null, loop: false, seed: 1, time: 0, visible: true, ...given };
      if (!KINDS.includes(o.kind)) throw new Error(`df.stage: particles of kind ${o.kind} are none of ${KINDS.slice(0, 6).join(", ")}`);
      const next = chance(o.seed), pair = (v) => (Array.isArray(v) ? v : [v, v]), between = (v) => pair(v)[0] + (pair(v)[1] - pair(v)[0]) * next();
      const way = V.unit(o.way), side = V.unit(V.cross(Math.abs(way[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0], way)), up = V.cross(way, side), box = Array.isArray(o.box) ? o.box : [o.box, o.box, o.box];
      const cone = Math.cos((o.spread * Math.PI) / 180);
      o.each = Array.from({ length: o.count }, () => {
        const c = 1 - next() * (1 - cone), s = Math.sqrt(1 - c * c), g = next() * 2 * Math.PI, fast = between(o.speed);
        const ball = V.unit([next() - 0.5, next() - 0.5, next() - 0.5]), r = Math.cbrt(next());
        return { from: ball.map((v, k) => v * r * box[k]), move: way.map((w, k) => (w * c + (side[k] * Math.cos(g) + up[k] * Math.sin(g)) * s) * fast), born: between(o.born), life: between(o.life), size: between(o.size), own: next(), turn: next() * 6.28, spin: (next() - 0.5) * 6 };
      });
      clouds.push(o);
      return o;
    };
    // Lightning between two points; it strikes anew `rate` times a second.
    const bolt = (given = {}) => {
      const o = { kind: "bolt", from: [0, 3, 0], to: [0, 0, 0], width: 0.12, jag: 0.22, branches: 4, rate: 18, hot: "#ffffff", cold: "#5a8cff", power: 5, alpha: 1, seed: 1, time: 0, visible: true, ...given };
      clouds.push(o);
      return o;
    };
    const strike = (o) => {
      const next = chance(o.seed * 977 + Math.floor(o.time * o.rate));
      const line = (a, b, jag, steps) => {
        let row = [a, b];
        for (let n = 0; n < steps; n++) {
          const far = Math.hypot(...V.sub(b, a)) * jag * 0.55 ** n;
          row = row.flatMap((p, i) => (i ? [row[i - 1].map((v, k) => (v + p[k]) / 2 + (next() - 0.5) * far), p] : [p]));
        }
        return row;
      };
      const main = line(o.from, o.to, o.jag, 6), whole = V.sub(o.to, o.from), long = Math.hypot(...whole), all = [[main, 1]];
      for (let i = 0; i < o.branches; i++) {
        const start = main[Math.floor((0.1 + 0.75 * next()) * main.length)], reach = long * (0.15 + 0.3 * next());
        const end = start.map((v, k) => v + (whole[k] / long) * reach + (next() - 0.5) * reach * 1.6);
        all.push([line(start, end, o.jag * 1.3, 4), 0.45]);
      }
      return all;
    };
    // Every particle of this moment as two triangles, the far ones first.
    const gathered = (eye, right, up) => {
      const list = [];
      const linear = (c, power) => rgb(c).map((v) => v ** 2.2 * power);
      for (const o of clouds) {
        if (!o.visible || o.alpha <= 0) continue;
        const [hot, cold] = [linear(o.hot, o.power), linear(o.cold, o.kind === "smoke" || o.kind === "debris" ? 1 : o.power)];
        const kind = KINDS.indexOf(o.kind);
        if (kind === 6) {
          for (const [row, share] of strike(o)) row.slice(1).forEach((b, i) => {
            const a = row[i], along = V.sub(b, a), out = V.unit(V.cross(along, V.sub(eye, a))).map((v) => v * o.width * share * 2.2), end = V.unit(along).map((v) => v * o.width * share * 0.3);
            list.push([Math.hypot(...V.sub(eye, a)), a.map((v, k) => (v + b[k]) / 2), along.map((v, k) => v / 2 + end[k]), out, [...hot, o.alpha * (0.4 + 0.6 * share)], [...cold, 1], [kind, 0, 0, 1]]);
          });
          continue;
        }
        const flat = o.added ?? { spark: 1, glow: 1, flare: 1, fire: 0.45 }[o.kind] ?? 0;
        for (const e of o.each) {
          let age = o.time - e.born;
          if (o.loop && age > 0) age %= e.life;
          if (age < 0 || age >= e.life) continue;
          const p = age / e.life, slow = o.drag ? (1 - Math.exp(-o.drag * age)) / o.drag : age;
          let place = e.from.map((v, k) => v + e.move[k] * slow + (o.wander ? o.wander * age * Math.sin(age * (2 + e.own * 3) + e.turn + k * 2.1) : 0));
          place[1] -= 0.5 * o.fall * age * age;
          if (o.swirl) { const g = (o.swirl * age * Math.PI) / 180, [c, s] = [Math.cos(g), Math.sin(g)]; place = [place[0] * c + place[2] * s, place[1], -place[0] * s + place[2] * c]; }
          place = place.map((v, k) => v + o.at[k]);
          if (kind === 3) place[1] = Math.max(place[1], stage.low[1] + e.size * 0.4);
          const size = e.size * (o.grow[0] + (o.grow[1] - o.grow[0]) * (1 - (1 - p) ** 2)), fade = Math.min(1, p * 12) * (kind === 3 || kind === 4 ? Math.min(1, (1 - p) * 6) : (1 - p) ** (kind === 1 ? 0.7 : 1.1));
          let [x, y] = [right, up];
          if (kind === 0) {
            const speed = e.move.map((v) => v * (o.drag ? Math.exp(-o.drag * age) : 1)); speed[1] -= o.fall * age;
            const fast = Math.hypot(...speed), along = fast > 1e-4 ? speed.map((v) => v / fast) : up;
            const long = size * (1 + o.stretch * fast * 0.35);
            y = V.unit(V.cross(along, V.sub(eye, place))).map((v) => v * size * 0.5); x = along.map((v) => v * long);
          } else {
            const g = kind === 5 || kind === 4 ? (kind === 4 ? (e.own - 0.5) * 1.2 : 0) : e.turn + e.spin * age * (kind === 3 ? 1.6 : 0.12), [c, s] = [Math.cos(g) * size, Math.sin(g) * size];
            [x, y] = [right.map((v, k) => v * c + up[k] * s), up.map((v, k) => v * c - right[k] * s)];
          }
          list.push([Math.hypot(...V.sub(eye, place)), place, x, y, [...hot, o.alpha * fade], [...cold, kind === 4 ? (o.own ? 1 : 0) : o.alpha * fade], [kind, e.own, p, flat]]);
        }
      }
      list.sort((a, b) => b[0] - a[0]);
      const data = new Float32Array(list.length * 6 * 17);
      let at = 0;
      for (const [, place, x, y, hot, cold, info] of list) {
        for (const [u, v] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) {
          for (let k = 0; k < 3; k++) data[at++] = place[k] + x[k] * u + y[k] * v;
          data[at++] = u; data[at++] = v;
          for (const some of [hot, cold, info]) for (const n of some) data[at++] = n;
        }
      }
      return data;
    };
    const plane = buffer(triangles({
      points: [[-1, 0, -1], [-1, 0, 1], [1, 0, 1], [1, 0, -1]], corners: [[-1, -1], [-1, 1], [1, 1], [1, -1]], faces: [[[0, 0], [1, 1], [2, 2], [3, 3]]],
    }));

    const set = (p, values) => {
      for (const [name, v] of Object.entries(values)) {
        const at = p.at(name);
        if (Array.isArray(v[0])) gl[`uniform${v[0].length}fv`](p.at(name + "[0]"), v.flat());
        else if (typeof v === "number") gl.uniform1f(at, v);
        else gl[`uniform${v.length > 4 ? `Matrix${v.length === 9 ? 3 : 4}` : v.length}fv`](at, ...(v.length > 4 ? [false, v] : [v]));
      }
    };
    // Draws one frame. yaw and pitch in degrees about the middle; zoom: 1 fills the picture.
    const draw = (given = {}) => {
      const clock = window.__devflow;
      if (clock?.hurry) { clock.owed.set(gl, () => draw(given)); return; }
      clock?.owed?.delete(gl);
      const o = {
        yaw: 30, pitch: 12, zoom: 1, angle: 28, light: [-0.55, 0.75, 0.5], warm: "#ffe2c0", lit: 1, rim: "#7fb4ff", rimway: null, up: "#8fa3c8", down: "#3a3038",
        floor: true, ground: null, dark: 0.7, bloom: 0.35, exposure: 1, contrast: 0.25, colourful: 1.05, flash: 0, hit: 0, rush: 0, rushAt: null, fringe: 0, waves: [], hole: null, fog: null, mist: null, eye: null, shake: 0, time: 0, roll: 0,
        middle: null, size: null, ...options, ...given,
      };
      const [low, high] = [[1e9, 1e9, 1e9], [-1e9, -1e9, -1e9]];
      for (const t of things.filter((x) => !x.effect || things.every((y) => y.effect))) {
        const m = placed({ at: t.at, turn: [0, 0, 0], scale: t.scale });
        for (let k = 0; k < 3; k++) { low[k] = Math.min(low[k], t.low[k] * m[k * 5] + m[12 + k]); high[k] = Math.max(high[k], t.high[k] * m[k * 5] + m[12 + k]); }
      }
      if (!things.length) { low.fill(-1); high.fill(1); low[1] = 0; }
      stage.low ??= low; stage.high ??= high; // the frame stays still while things move
      const size = o.size || Math.hypot(...V.sub(stage.high, stage.low)) / 2;
      let middle = o.middle || stage.low.map((v, i) => (v + stage.high[i]) / 2);
      const wobble = (n) => (df.clouds(o.time * 9, n * 7.3, 3) - 0.5) * 2 * o.shake;
      const [yaw, pitch] = [o.yaw + wobble(1) * 12, o.pitch + wobble(2) * 8].map((d) => (d * Math.PI) / 180);
      if (o.shake) middle = middle.map((v, i) => v + wobble(3 + i) * size * 0.25);
      const away = (size * Math.max(1, height / width)) / Math.sin((o.angle * Math.PI) / 360) / 1.12 / o.zoom;
      const eye = o.eye ? o.eye.map((v, i) => v + wobble(3 + i) * size * 0.1) : [middle[0] + away * Math.sin(yaw) * Math.cos(pitch), middle[1] + away * Math.sin(pitch), middle[2] + away * Math.cos(yaw) * Math.cos(pitch)];
      camera = eye;
      const place = lookAt(eye, middle), tilt = ((o.roll + wobble(8) * 10) * Math.PI) / 180;
      const view = times(times(lens(o.angle, width / height, o.eye ? size / 200 : away / 50, o.eye ? size * 12 : away * 8), [Math.cos(tilt), Math.sin(tilt), 0, 0, -Math.sin(tilt), Math.cos(tilt), 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]), place);
      const [right, above] = [[place[0], place[4], place[8]], [place[1], place[5], place[9]]];
      const lightway = V.unit(o.light);
      // The edge light comes from behind, on the side the key does not light.
      const behind = V.unit(V.sub(middle, eye)), across = V.dot(lightway, right) > 0 ? -1 : 1;
      const rimway = o.rimway ? V.unit(o.rimway) : V.unit(behind.map((v, i) => v * 0.75 + right[i] * across * 0.75 + (i === 1 ? 0.55 : 0)));
      const sun = times(flat(size * 1.7, size * 8), lookAt(middle.map((v, i) => v + lightway[i] * size * 4), middle));
      const shown = things.filter((t) => t.visible).map((t) => {
        const model = modelOf(t);
        // Normals want the matrix without its size: each column by its own length, squared.
        return { t, model, bones: t.bones ? t.bones.flatMap(modelOf) : null, turn: [0, 1, 2].flatMap((c) => { const l = model[c * 4] ** 2 + model[c * 4 + 1] ** 2 + model[c * 4 + 2] ** 2 || 1e-9; return [0, 1, 2].map((r) => model[c * 4 + r] / l); }) };
      });
      for (const p of [solid, effect, bits, behindAll]) { gl.useProgram(p.made); gl.uniform1i(p.at("grain"), 6); }
      gl.activeTexture(gl.TEXTURE6); gl.bindTexture(gl.TEXTURE_2D, grain);
      const bind = (unit, texture) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, texture); };
      gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.depthMask(true);
      gl.useProgram(solid.made);
      ["map", "depth", "normals", "roughs", "metals", "glows"].forEach((name, i) => { gl.uniform1i(solid.at(name), i); bind(i, null); });
      gl.bindFramebuffer(gl.FRAMEBUFFER, far); gl.viewport(0, 0, SIZE, SIZE); gl.clear(gl.DEPTH_BUFFER_BIT);
      set(solid, { view: sun, sun, ground: 0, has: [0, 0, 0, 0] });
      const pull = (p, bones) => { gl.uniform1f(solid.at("skinned"), p.skinned ? 1 : 0); if (p.skinned) gl.uniformMatrix4fv(solid.at("bones[0]"), false, bones); };
      for (const { t, model, turn, bones } of shown) if (!t.effect && t.shadow !== false) for (const p of t.pieces) { if (p.line) continue; set(solid, { model, turn }); pull(p, bones); gl.bindVertexArray(p.array); gl.drawArrays(gl.TRIANGLES, 0, p.count); }
      gl.bindFramebuffer(gl.FRAMEBUFFER, smooth); gl.viewport(0, 0, fineW, fineH);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      bind(1, depth);
      const space = o.sky && !Array.isArray(o.sky) ? { top: "#3f7fe0", horizon: "#bfe0ff", under: null, sun: null, stars: 0, nebula: null, clouds: 0, band: 0, drift: 0, ...o.sky } : null;
      if (space) {
        const l = (c) => rgb(c).map((v) => v ** 2.2), tan = Math.tan((o.angle * Math.PI) / 360), c = Math.cos(tilt), n = Math.sin(tilt);
        gl.useProgram(behindAll.made); gl.disable(gl.DEPTH_TEST); gl.depthMask(false);
        set(behindAll, {
          right: right.map((v, i) => v * c + above[i] * -n), above: above.map((v, i) => v * c + right[i] * n), ahead: V.unit(V.sub(middle, eye)), wide: (tan * width) / height, tall: tan,
          top: l(space.top), horizon: l(space.horizon), under: l(space.under ?? space.horizon), sunway: V.unit(space.sun?.way ?? o.light), suntint: l(space.sun?.colour ?? "#fff1d0").map((v) => v * (space.sun?.power ?? 1)), sunsize: space.sun ? space.sun.size ?? 1.4 : 0,
          stars: space.stars, nebula: space.nebula ? space.nebula[2] ?? 1 : 0, nebulaA: l(space.nebula?.[0] ?? "#000000"), nebulaB: l(space.nebula?.[1] ?? "#000000"), clouds: space.clouds, drift: space.drift, band: space.band,
        });
        gl.bindVertexArray(whole); gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.useProgram(solid.made);
      }
      const strong = lamps.filter((l) => l.power > 0).sort((a, b) => b.power * b.reach - a.power * a.reach).slice(0, 4);
      const linear = (c, by = 1) => rgb(c).map((v) => v ** 2.2 * by);
      const four = [0, 1, 2, 3], base = stage.low[1];
      set(solid, {
        view, sun, eye, light: lightway, warm: linear(o.warm), rim: rgb(o.rim), rimway, up: rgb(o.up), down: rgb(o.down), lit: o.lit, dark: o.dark, glowing: 0, unlit: 0, shown: o.exposure, tiled: 0,
        // fog: {colour, far}: at that distance most is gone; mist: {colour, high}: lies on y = 0
        fog: o.fog ? [...rgb(o.fog.colour), 1.2 / o.fog.far] : [0, 0, 0, 0], mist: o.mist ? [...rgb(o.mist.colour), 1 / o.mist.high] : [0, 0, 0, 0],
        lampAt: four.map((i) => (strong[i] ? [...strong[i].at, strong[i].reach] : [0, 0, 0, 0])), lampTint: four.map((i) => (strong[i] ? linear(strong[i].colour, strong[i].power) : [0, 0, 0])),
      });
      gl.uniform1f(solid.at("skinned"), 0);
      if (o.floor && (o.ground || shown.some(({ t }) => !t.effect))) {
        // ground: {colour, tiles (a plain floor of squares this long), cracks 0-1, wet 0-1, heat 0-1 and reach: glowing cracks, hot, scale, wide}
        const g = o.ground && { colour: "#4a4550", cracks: 0.6, wet: 0, heat: 0, reach: size, hot: "#ff6a1c", scale: size * 0.45, wide: 4.5, tiles: 0, ...o.ground };
        gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
        set(solid, { model: placed({ at: [g ? 0 : middle[0], base - size * 0.002, g ? 0 : middle[2]], scale: size * (g ? g.wide : 3) }), turn: [1, 0, 0, 0, 1, 0, 0, 0, 1], ground: g ? 2 : 1, has: [0, 0, 0, 0], gloss: 0, metal: 0, glow: 0 });
        if (g) set(solid, { tint: rgb(g.colour), cracks: g.cracks, wet: g.wet, heat: g.heat, reach: g.reach, hot: rgb(g.hot), scale: g.scale, tiled: g.tiles });
        gl.bindVertexArray(plane.array); gl.depthMask(!!g); gl.drawArrays(gl.TRIANGLES, 0, plane.count); gl.depthMask(true); gl.disable(gl.BLEND);
        set(solid, { ground: 0 });
      }
      for (const { t, model, turn, bones } of shown) if (!t.effect) for (const p of t.pieces) {
        pull(p, bones);
        set(solid, {
          model, turn, tint: rgb(p.line ? t.ink ?? p.colour ?? "#170d16" : t.colour ?? (p.map ? [1, 1, 1] : p.colour ?? [0.7, 0.7, 0.72])), has: [p.map, p.normals, p.roughs, p.metals].map((m) => (m ? 1 : 0)), glowing: p.glows ? 1 : 0,
          glow: t.glow ?? p.glow ?? 0, gloss: t.gloss ?? p.gloss ?? 0.3, metal: t.metal ?? p.metal ?? 0, bump: t.bump ?? 1, unlit: p.line ? 1 : t.flat ?? 0,
        });
        if (p.line) { gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK); } else gl.disable(gl.CULL_FACE);
        [p.map, null, p.normals, p.roughs, p.metals, p.glows].forEach((m, i) => { if (i !== 1) bind(i, m); });
        gl.bindVertexArray(p.array); gl.drawArrays(gl.TRIANGLES, 0, p.count);
      }
      gl.disable(gl.CULL_FACE);
      gl.useProgram(effect.made); gl.uniform1i(effect.at("map"), 0);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      set(effect, { view, eye, sun, base: o.floor && o.ground ? base : -1e6 });
      for (const { t, model, turn } of shown) if (t.effect) for (const p of t.pieces) {
        set(effect, { model, turn, scroll: t.scroll, tile: t.tile, ends: t.ends, alpha: t.alpha, drawn: t.drawn ? 1 : 0, gone: t.gone, edge: t.edge, rough: t.rough, hot: rgb(t.hot), cold: rgb(t.cold), deep: rgb(t.deep ?? t.cold), power: t.power, added: t.added, warp: t.warp, mapped: p.map ? 1 : 0 });
        bind(0, p.map); gl.bindVertexArray(p.array); gl.drawArrays(gl.TRIANGLES, 0, p.count);
      }
      if (clouds.length) {
        const data = gathered(eye, right, above);
        gl.useProgram(bits.made);
        set(bits, { view, base: o.floor && o.ground ? base : -1e6, sunside: V.unit([V.dot(lightway, right), V.dot(lightway, above), 0]).slice(0, 2) });
        gl.bindVertexArray(cloudArray); gl.bindBuffer(gl.ARRAY_BUFFER, cloudBuffer); gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
        gl.drawArrays(gl.TRIANGLES, 0, data.length / 17);
      }
      gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.depthMask(true);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, smooth); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, picturePlane.frame);
      gl.blitFramebuffer(0, 0, fineW, fineH, 0, 0, fineW, fineH, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindVertexArray(whole);
      const pass = (p, from, to, values) => {
        gl.useProgram(p.made); gl.uniform1i(p.at("from"), 0); bind(0, from.texture);
        gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.frame : null); gl.viewport(0, 0, to ? to.w : width, to ? to.h : height);
        set(p, values); gl.drawArrays(gl.TRIANGLES, 0, 3);
      };
      halos.forEach((to, i) => { const from = i ? halos[i - 1] : picturePlane; pass(less, from, to, { one: [1 / from.w, 1 / from.h], first: i ? 0 : 1 }); });
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      for (let i = halos.length - 1; i > 0; i--) pass(more, halos[i], halos[i - 1], { one: [1 / halos[i].w, 1 / halos[i].h] });
      gl.disable(gl.BLEND);
      const seen = (p) => { const q = [0, 1, 2, 3].map((r) => view[r] * p[0] + view[4 + r] * p[1] + view[8 + r] * p[2] + view[12 + r]); return [q[0] / q[3] / 2 + 0.5, q[1] / q[3] / 2 + 0.5]; };
      // waves: [{at: [x, y, z], radius, width, power}], in the units of the scene
      const unit = 1 / (2 * (o.eye ? Math.hypot(...V.sub(middle, eye)) : away) * Math.tan((o.angle * Math.PI) / 360));
      gl.useProgram(film.made); gl.uniform1i(film.at("halo"), 1); bind(1, (halos[0] || picturePlane).texture);
      pass(film, picturePlane, null, {
        wide: width / height, bloom: o.bloom * 0.3, exposure: o.exposure, flash: o.flash, hit: o.hit, rush: o.rush, fringe: o.fringe, contrast: o.contrast, colourful: o.colourful, rushAt: o.rushAt ? seen(o.rushAt) : [0.5, 0.5],
        wave: four.map((i) => (o.waves[i] ? [...seen(o.waves[i].at), o.waves[i].radius * unit, Math.max(o.waves[i].width * unit, 1e-4)] : [0, 0, 0, 1])),
        wavePower: four.map((i) => [o.waves[i]?.power ?? 0]),
        // hole: {at, radius, power}: bends what is seen around it, as a black hole does
        hole: o.hole ? [...seen(o.hole.at), o.hole.radius * unit, o.hole.power ?? 1] : [0, 0, 0, 0],
      });
      if (!o.keep) out.clearRect(0, 0, width, height);
      if (o.sky && !space && !o.keep) {
        const g = out.createRadialGradient(width / 2, height * 0.45, 0, width / 2, height * 0.45, Math.hypot(width, height) * 0.6);
        o.sky.forEach((c, i) => g.addColorStop(i / Math.max(o.sky.length - 1, 1), c));
        out.fillStyle = g; out.fillRect(0, 0, width, height);
      }
      out.drawImage(drawn, 0, 0);
    };
    const stage = { load, parts: loadParts, effect: loadEffect, sheet, picture, particles, bolt, light, draw, things };
    return stage;
  };
})();
