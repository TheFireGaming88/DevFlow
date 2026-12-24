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

  // OBJ (with its MTL): one drawn piece for each object and material.
  const parse = async (url) => {
    const [points, corners, parts, paints] = [[], [], [], {}];
    let [name, paint, part] = ["", "", null];
    const near = (file) => new URL(file, new URL(url, location.href)).href;
    for (const line of (await text(url)).split(/\r?\n/)) {
      const [kind, ...rest] = line.trim().split(/\s+/);
      if (kind === "v") points.push(rest.slice(0, 3).map(Number));
      else if (kind === "vt") corners.push(rest.slice(0, 2).map(Number));
      else if (kind === "o" || kind === "g") { name = rest.join(" "); part = null; }
      else if (kind === "usemtl") { paint = rest.join(" "); part = null; }
      else if (kind === "mtllib") {
        let now = null;
        for (const row of (await text(near(rest.join(" ")))).split(/\r?\n/)) {
          const [key, ...value] = row.trim().split(/\s+/);
          if (key === "newmtl") paints[value.join(" ")] = now = {};
          else if (now && key === "Kd") now.colour = value.map(Number);
          else if (now && key === "Ke") now.glow = Math.max(...value.map(Number));
          else if (now && key === "Ns") now.gloss = Math.min(1, Number(value[0]) / 250);
          else if (now && key === "map_Kd") now.map = near(value.join(" "));
        }
      } else if (kind === "f") {
        if (!part) parts.push((part = { name, paint, faces: [] }));
        part.faces.push(rest.map((c) => {
          const [v, t] = c.split("/").map(Number);
          return [v < 0 ? points.length + v : v - 1, t ? (t < 0 ? corners.length + t : t - 1) : -1];
        }));
      }
    }
    return parts.map((p) => ({ name: p.name, ...(paints[p.paint] || {}), points, corners, faces: p.faces }));
  };
  // Triangles with normals that are soft up to `soft` degrees.
  const triangles = ({ points, corners, faces }, soft = 45) => {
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
    const out = [];
    faces.forEach((f, i) => {
      const full = f.map(([v, t]) => {
        const n = [0, 0, 0];
        for (const j of around.get(v)) if (V.dot(units[i], units[j]) >= limit) for (let k = 0; k < 3; k++) n[k] += own[j][k];
        return [...points[v], ...V.unit(n), ...(t >= 0 ? corners[t] : [0, 0])];
      });
      for (let k = 1; k < full.length - 1; k++) out.push(...full[0], ...full[k], ...full[k + 1]);
    });
    return new Float32Array(out);
  };

  const VERTEX = `#version 300 es
in vec3 p; in vec3 n; in vec2 t; uniform mat4 model, view, sun; uniform mat3 turn;
out vec3 world, normal; out vec2 uv; out vec4 shade;
void main() { vec4 w = model * vec4(p, 1.); world = w.xyz; normal = turn * n; uv = t; shade = sun * w; gl_Position = view * w; }`;
  const NOISE = `
float h(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float cloud(vec2 p) { float s = 0., a = .5; for (int i = 0; i < 4; i++) { vec2 c = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  s += a * mix(mix(h(c), h(c + vec2(1, 0)), f.x), mix(h(c + vec2(0, 1)), h(c + 1.), f.x), f.y); p *= 2.; a *= .5; } return s / .9375; }`;
  const SOLID = `#version 300 es
precision highp float; precision highp sampler2D;
in vec3 world, normal; in vec2 uv; in vec4 shade; out vec4 colour;
uniform vec3 eye, light, tint, rim, up, down; uniform sampler2D map, depth; uniform float mapped, glow, gloss, lit, ground, dark;
void main() {
  vec3 q = shade.xyz / shade.w * .5 + .5; vec3 n = normalize(normal); float face = dot(n, light), seen = 0.;
  float slack = .0012 + .004 * (1. - clamp(face, 0., 1.));
  for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++)
    seen += (q.z - slack > texture(depth, q.xy + vec2(i, j) / 1400.).r) ? 0. : 1.;
  seen = (any(lessThan(q, vec3(0))) || any(greaterThan(q, vec3(1)))) ? 1. : seen / 25.;
  if (ground > .5) { float r = smoothstep(1., .35, length(uv)); colour = vec4(0, 0, 0, (1. - seen) * dark * r); colour.rgb *= colour.a; return; }
  vec4 paint = mapped > .5 ? texture(map, uv) : vec4(1); vec3 base = pow(paint.rgb, vec3(2.2)) * pow(tint, vec3(2.2));
  vec3 v = normalize(eye - world); if (dot(n, v) < 0.) n = -n;
  float day = smoothstep(-.25, 1., face) * mix(.35, 1., seen); float edge = pow(1. - max(dot(n, v), 0.), 3.);
  vec3 around = mix(pow(down, vec3(2.2)), pow(up, vec3(2.2)), n.y * .5 + .5);
  vec3 c = base * (around * .75 + vec3(1.5, 1.42, 1.3) * day * lit);
  float shine = pow(max(dot(n, normalize(light + v)), 0.), mix(8., 220., gloss)) * mix(.05, 1.6, gloss * gloss) * seen;
  c += shine * lit + pow(rim, vec3(2.2)) * edge * (.35 + .65 * max(n.y, 0.)) + base * glow * 2.2;
  c = c * (1. + c * .12) / (1. + c * .55); colour = vec4(pow(c, vec3(1. / 2.2)), 1);
}`;
  const EFFECT = `#version 300 es
precision highp float; in vec3 world, normal; in vec2 uv; out vec4 colour; ${NOISE}
uniform vec3 eye, hot, cold; uniform sampler2D map; uniform vec2 scroll, tile, ends; uniform float mapped, alpha, gone, edge, rough, power, added;
void main() {
  vec2 q = uv * tile + scroll; vec4 paint = mapped > .5 ? texture(map, q) : vec4(1);
  float a = paint.a * (mapped > .5 ? max(paint.r, max(paint.g, paint.b)) : 1.);
  float eaten = smoothstep(gone - .001, gone + .12, cloud(uv * rough + 7.) * .85 + a * .15 + .001);
  float facing = abs(dot(normalize(normal), normalize(eye - world)));
  a *= (gone > 0. ? eaten : 1.) * mix(1., edge > 0. ? pow(1. - facing, 1.5) : pow(facing, 1.5), abs(edge)) * alpha;
  a *= smoothstep(0., max(ends.x, .0001), uv.y) * smoothstep(0., max(ends.y, .0001), 1. - uv.y);
  float core = smoothstep(.5, 1.05, a); vec3 c = mix(cold, hot, core * core) * (mapped > .5 ? mix(vec3(1), paint.rgb / max(max(paint.r, max(paint.g, paint.b)), .001), .6) : vec3(1));
  c *= power; colour = vec4(c * a, a * (1. - added));
}`;

  window.df.stage = async (canvas, options = {}) => {
    const { width, height } = canvas;
    const out = canvas.getContext("2d");
    const drawn = Object.assign(document.createElement("canvas"), { width, height });
    const gl = drawn.getContext("webgl2", { antialias: true, alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true });
    if (!gl) throw new Error("df.stage: this browser has no WebGL 2");
    const program = (fragment) => {
      const made = gl.createProgram();
      for (const [kind, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, fragment]]) {
        const shader = gl.createShader(kind);
        gl.shaderSource(shader, source); gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
        gl.attachShader(made, shader);
      }
      ["p", "n", "t"].forEach((name, i) => gl.bindAttribLocation(made, i, name));
      gl.linkProgram(made);
      const places = {};
      return { made, at: (name) => (places[name] ??= gl.getUniformLocation(made, name)) };
    };
    const [solid, effect] = [program(SOLID), program(EFFECT)];
    const SIZE = 2048;
    const depth = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, depth);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, SIZE, SIZE, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    const far = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, far);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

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
      pictures.set(from, made);
      return made;
    };
    const buffer = (data) => {
      const array = gl.createVertexArray();
      gl.bindVertexArray(array);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      [[3, 0], [3, 12], [2, 24]].forEach(([size, start], i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, 32, start); });
      return { array, count: data.length / 8 };
    };
    const things = [];
    const add = async (parts, given) => {
      const low = [1e9, 1e9, 1e9], high = [-1e9, -1e9, -1e9];
      const pieces = [];
      for (const part of parts) {
        const data = triangles(part, given.soft);
        for (let i = 0; i < data.length; i += 8) for (let k = 0; k < 3; k++) { low[k] = Math.min(low[k], data[i + k]); high[k] = Math.max(high[k], data[i + k]); }
        const map = given.map ?? part.map;
        pieces.push({ ...part, ...buffer(data), points: null, corners: null, faces: null, map: map ? await picture(map) : null });
      }
      const thing = { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, visible: true, ...given, pieces, low, high };
      things.push(thing);
      return thing;
    };
    // A model. Options: at, turn, scale, map, colour, glow, gloss, soft, visible.
    const load = async (url, given = {}) => add(await parse(url), given);
    // An effect mesh, drawn light on light. Change its fields from frame to frame:
    // scroll [u, v], tile, alpha, gone (0 to 1: eaten away), edge (1: glows at the rim, -1: in the
    // middle), ends [first, last] (how much of v fades out there), hot and cold (colours), power,
    // added (1: adds light, 0: covers).
    const loadEffect = async (url, given = {}) =>
      add(await parse(url), { effect: true, scroll: [0, 0], tile: [1, 1], ends: [0, 0], alpha: 1, gone: 0, edge: 0, rough: 6, hot: "#ffffff", cold: "#4aa8ff", power: 1.4, added: 1, ...given });
    const plane = buffer(triangles({
      points: [[-1, 0, -1], [-1, 0, 1], [1, 0, 1], [1, 0, -1]], corners: [[-1, -1], [-1, 1], [1, 1], [1, -1]], faces: [[[0, 0], [1, 1], [2, 2], [3, 3]]],
    }));

    const set = (p, values) => {
      for (const [name, v] of Object.entries(values)) {
        const at = p.at(name);
        if (typeof v === "number") gl.uniform1f(at, v);
        else gl[`uniform${v.length > 4 ? `Matrix${v.length === 9 ? 3 : 4}` : v.length}fv`](at, ...(v.length > 4 ? [false, v] : [v]));
      }
    };
    // Draws one frame. yaw and pitch in degrees about the middle; zoom: 1 fills the picture.
    const draw = (given = {}) => {
      const o = { yaw: 30, pitch: 12, zoom: 1, angle: 28, light: [-0.45, 0.8, 0.55], lit: 1, rim: "#9fd0ff", up: "#c8dcff", down: "#6a5a78", floor: true, dark: 0.55, bloom: 0.3, middle: null, size: null, ...options, ...given };
      const [low, high] = [[1e9, 1e9, 1e9], [-1e9, -1e9, -1e9]];
      for (const t of things.filter((x) => !x.effect || things.every((y) => y.effect))) {
        const m = placed({ at: t.at, turn: [0, 0, 0], scale: t.scale });
        for (let k = 0; k < 3; k++) { low[k] = Math.min(low[k], t.low[k] * m[k * 5] + m[12 + k]); high[k] = Math.max(high[k], t.high[k] * m[k * 5] + m[12 + k]); }
      }
      stage.low ??= low; stage.high ??= high; // the frame stays still while things move
      const middle = o.middle || stage.low.map((v, i) => (v + stage.high[i]) / 2);
      const size = o.size || Math.hypot(...V.sub(stage.high, stage.low)) / 2;
      const [yaw, pitch] = [o.yaw, o.pitch].map((d) => (d * Math.PI) / 180);
      const away = (size * Math.max(1, height / width)) / Math.sin((o.angle * Math.PI) / 360) / 1.12 / o.zoom;
      const eye = [middle[0] + away * Math.sin(yaw) * Math.cos(pitch), middle[1] + away * Math.sin(pitch), middle[2] + away * Math.cos(yaw) * Math.cos(pitch)];
      const view = times(lens(o.angle, width / height, away / 50, away * 8), lookAt(eye, middle));
      const light = V.unit(o.light);
      const sun = times(flat(size * 1.7, size * 8), lookAt(middle.map((v, i) => v + light[i] * size * 4), middle));
      const shown = things.filter((t) => t.visible).map((t) => {
        const model = placed(t);
        const s = Array.isArray(t.scale) ? t.scale : [t.scale, t.scale, t.scale];
        return { t, model, turn: [0, 1, 2].flatMap((c) => [0, 1, 2].map((r) => model[c * 4 + r] / (s[c] * s[c] || 1e-9))) };
      });
      gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
      gl.useProgram(solid.made);
      gl.uniform1i(solid.at("map"), 0); gl.uniform1i(solid.at("depth"), 1);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, far); gl.viewport(0, 0, SIZE, SIZE); gl.clear(gl.DEPTH_BUFFER_BIT);
      set(solid, { view: sun, sun, ground: 0, mapped: 0 });
      for (const { t, model, turn } of shown) if (!t.effect) for (const p of t.pieces) { set(solid, { model, turn }); gl.bindVertexArray(p.array); gl.drawArrays(gl.TRIANGLES, 0, p.count); }
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, width, height);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.bindTexture(gl.TEXTURE_2D, depth); gl.activeTexture(gl.TEXTURE0);
      set(solid, { view, sun, eye, light, rim: rgb(o.rim), up: rgb(o.up), down: rgb(o.down), lit: o.lit, dark: o.dark });
      if (o.floor && shown.some(({ t }) => !t.effect)) {
        gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
        const wide = size * 3;
        set(solid, { model: placed({ at: [middle[0], stage.low[1] - size * 0.002, middle[2]], scale: wide }), turn: [1, 0, 0, 0, 1, 0, 0, 0, 1], ground: 1 });
        gl.bindVertexArray(plane.array); gl.depthMask(false); gl.drawArrays(gl.TRIANGLES, 0, plane.count); gl.depthMask(true); gl.disable(gl.BLEND);
        set(solid, { ground: 0 });
      }
      for (const { t, model, turn } of shown) if (!t.effect) for (const p of t.pieces) {
        set(solid, { model, turn, tint: rgb(t.colour ?? (p.map ? [1, 1, 1] : p.colour ?? [0.7, 0.7, 0.72])), mapped: p.map ? 1 : 0, glow: t.glow ?? p.glow ?? 0, gloss: t.gloss ?? p.gloss ?? 0.25 });
        gl.bindTexture(gl.TEXTURE_2D, p.map); gl.bindVertexArray(p.array); gl.drawArrays(gl.TRIANGLES, 0, p.count);
      }
      gl.useProgram(effect.made); gl.uniform1i(effect.at("map"), 0);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      set(effect, { view, eye, sun });
      for (const { t, model, turn } of shown) if (t.effect) for (const p of t.pieces) {
        set(effect, { model, turn, scroll: t.scroll, tile: t.tile, ends: t.ends, alpha: t.alpha, gone: t.gone, edge: t.edge, rough: t.rough, hot: rgb(t.hot), cold: rgb(t.cold), power: t.power, added: t.added, mapped: p.map ? 1 : 0 });
        gl.bindTexture(gl.TEXTURE_2D, p.map); gl.bindVertexArray(p.array); gl.drawArrays(gl.TRIANGLES, 0, p.count);
      }
      gl.depthMask(true);
      if (!o.keep) out.clearRect(0, 0, width, height);
      if (o.sky && !o.keep) {
        const g = out.createRadialGradient(width / 2, height * 0.45, 0, width / 2, height * 0.45, Math.hypot(width, height) * 0.6);
        o.sky.forEach((c, i) => g.addColorStop(i / Math.max(o.sky.length - 1, 1), c));
        out.fillStyle = g; out.fillRect(0, 0, width, height);
      }
      out.drawImage(drawn, 0, 0);
      if (o.bloom) {
        out.save();
        out.globalCompositeOperation = "lighter"; out.globalAlpha = o.bloom;
        out.filter = `brightness(0.72) contrast(2.6) blur(${height / 60}px)`;
        out.drawImage(drawn, 0, 0);
        out.restore();
      }
    };
    const stage = { load, effect: loadEffect, draw, things };
    return stage;
  };
})();
