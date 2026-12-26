// `df`: what pages made for DevFlow need again and again, so that a scene spends its lines on
// the idea. Movement and textures first, then sounds built with Web Audio nodes.
(() => {
  const clamp = (v, low = 0, high = 1) => Math.min(Math.max(v, low), high);
  const mix = (a, b, p) => a + (b - a) * p;
  const ease = {
    linear: (p) => p,
    in: (p) => p ** 3,
    out: (p) => 1 - (1 - p) ** 3,
    inOut: (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2),
    snap: (p) => (p >= 1 ? 1 : 1 - 2 ** (-10 * p)),
    back: (p) => 1 + 2.70158 * (p - 1) ** 3 + 1.70158 * (p - 1) ** 2,
    bounce: (p) => (p >= 1 ? 1 : 1 - 2 ** (-8 * p) * Math.cos(p * 9.5)),
  };
  // The address of a file of the library that came with DevFlow, for fetch, load and img:
  // df.library("clip-player/clips/run.json"). Nothing has to be copied for a page.
  const library = (file) => `devflow/library/${file}`;
  // How far a move from `start` to `end` seconds is at time t: 0 before, 1 after.
  const span = (t, start, end, by = ease.out) => (by || ease.linear)(clamp((t - start) / (end - start)));

  const cell = (x, y, seed) => {
    let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(seed + 1, 974711);
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
  };
  // Smooth noise from 0 to 1; with `period` (one number, or [across, down]) it repeats after
  // that many cells, without a seam.
  const both = (period) => (Array.isArray(period) ? period : [period, period]);
  const noise = (x, y = 0, seed = 0, period = 0) => {
    const [across, down] = both(period);
    const wrap = (n, size) => (size ? ((n % size) + size) % size : n);
    const [ix, iy] = [Math.floor(x), Math.floor(y)];
    const [fx, fy] = [x - ix, y - iy].map((f) => f * f * (3 - 2 * f));
    const at = (a, b) => cell(wrap(ix + a, across), wrap(iy + b, down), seed);
    return mix(mix(at(0, 0), at(1, 0), fx), mix(at(0, 1), at(1, 1), fx), fy);
  };
  const clouds = (x, y = 0, seed = 0, period = 0, layers = 4) => {
    let [sum, weight, size] = [0, 0, 1];
    for (let i = 0; i < layers; i++, size *= 2) {
      sum += noise(x * size, y * size, seed + i, both(period).map((p) => p * size)) / size;
      weight += 1 / size;
    }
    return sum / weight;
  };
  // A hand that holds the camera: {x, y} in pixels and `turn` in degrees.
  const shake = (t, strength = 8, speed = 3, seed = 0) => ({
    x: (clouds(t * speed, 0, seed) - 0.5) * 2 * strength,
    y: (clouds(t * speed, 9, seed) - 0.5) * 2 * strength,
    turn: (clouds(t * speed, 18, seed) - 0.5) * strength * 0.1,
  });
  // Calls draw(seconds) for every frame.
  const play = (draw) => {
    const step = (now) => { draw(now / 1000); requestAnimationFrame(step); };
    draw(0);
    requestAnimationFrame(step);
  };
  // Cuts a text into letters (or words) that can move on their own.
  const split = (element, by = "letters") => {
    const words = element.textContent.trim().split(/\s+/);
    element.setAttribute("aria-label", words.join(" "));
    element.textContent = "";
    const pieces = [];
    const piece = (text, parent) => {
      const span = document.createElement("span");
      span.style.cssText = "display:inline-block;white-space:pre";
      span.textContent = text;
      parent.append(span);
      pieces.push(span);
      return span;
    };
    words.forEach((word, i) => {
      if (i) element.append(" ");
      if (by === "words") return piece(word, element);
      const whole = document.createElement("span");
      whole.style.cssText = "display:inline-block;white-space:nowrap";
      element.append(whole);
      for (const letter of word) piece(letter, whole);
    });
    return pieces;
  };
  // Shrinks a text until it is no wider than `width` pixels: fonts differ between computers.
  const fit = (element, width) => {
    const range = document.createRange();
    range.selectNodeContents(element);
    const wide = Math.max(...[...range.getClientRects()].map((r) => r.width), element.scrollWidth > element.clientWidth ? element.scrollWidth : 0);
    if (wide > width) element.style.fontSize = `${(parseFloat(getComputedStyle(element).fontSize) * width) / wide}px`;
    return element;
  };
  // Paints each pixel: shade(u, v) gives [r, g, b] or a grey, from 0 to 1.
  const paint = (canvas, shade) => {
    const g = canvas.getContext("2d");
    const { width, height } = canvas;
    const image = g.createImageData(width, height);
    for (let y = 0, i = 0; y < height; y++) {
      for (let x = 0; x < width; x++, i += 4) {
        const c = shade(x / width, y / height);
        const [r, gr, b, a] = typeof c === "number" ? [c, c, c] : c;
        image.data[i] = r * 255; image.data[i + 1] = gr * 255; image.data[i + 2] = b * 255;
        image.data[i + 3] = (a ?? 1) * 255;
      }
    }
    g.putImageData(image, 0, 0);
    return canvas;
  };
  // An OpenGL normal map from the brightness of `source`, tiling as it does.
  const normals = (source, target, strength = 2) => {
    const { width: w, height: h } = source;
    const from = source.getContext("2d").getImageData(0, 0, w, h).data;
    const high = (x, y) => from[(((y + h) % h) * w + ((x + w) % w)) * 4] / 255;
    target.width = w; target.height = h;
    return paint(target, (u, v) => {
      const [x, y] = [Math.round(u * w), Math.round(v * h)];
      const nx = (high(x - 1, y) - high(x + 1, y)) * strength;
      const ny = (high(x, y + 1) - high(x, y - 1)) * strength;
      const long = Math.hypot(nx, ny, 1);
      return [nx / long / 2 + 0.5, ny / long / 2 + 0.5, 1 / long / 2 + 0.5];
    });
  };

  // Textures for effects, white on nothing, to be coloured later. On an effect mesh u runs along
  // the movement and repeats without a seam, v runs across it. Kinds: slash, streaks, energy,
  // flame, trail (for meshes), glow, spark, smoke, shock (for particles, seen from the front).
  const effect = (canvas, kind, { seed = 1, repeat = 4, density = 1, sharp = 1 } = {}) => {
    const wall = (v, soft = 0.18) => clamp(v / soft) * clamp((1 - v) / soft);
    const lines = (u, v, fine) => clouds(u * repeat, v * fine * density, seed, [repeat, 0], 3);
    const vein = (u, v, s) => (1 - Math.abs(2 * clouds(u * repeat, v * 3 * density, s, [repeat, 0], 4) - 1)) ** (14 * sharp);
    const kinds = {
      slash: (u, v) => v ** (2.4 * sharp) * (0.25 + 0.95 * lines(u * 0.5, v, 22) ** 1.6) * clamp((1 - v) / 0.015) + Math.exp(-(((v - 0.955) / 0.018) ** 2)),
      streaks: (u, v) => clamp((lines(u * 0.4, v, 26) - 0.5) * 5 * sharp) * wall(v),
      energy: (u, v) => (vein(u, v, seed) + 0.7 * vein(u, v + 0.37, seed + 9) + 0.25 * lines(u, v, 4) ** 2) * wall(v),
      flame: (u, v) => {
        const bend = clouds(u * repeat, v * 2.5, seed + 5, [repeat, 0], 3) - 0.5;
        const tongue = clouds(u * repeat + bend * 1.4, v * 2.2 * density, seed, [repeat, 0], 4);
        const inside = clouds(u * repeat * 2 + bend, v * 5 * density, seed + 11, [repeat * 2, 0], 3);
        const body = clamp((tongue * 1.75 - 0.15 - v * 1.05) * 2.6 * sharp);
        return body * (0.25 + 0.75 * clamp(inside * 2.4 - 0.75)) * clamp(v / 0.05);
      },
      trail: (u, v) => Math.exp(-(((v - 0.5) / 0.16) ** 2)) * (0.6 + 0.6 * lines(u * 0.5, v, 18)) * wall(v),
      glow: (u, v, r) => clamp(1 - r) ** (2.2 * sharp),
      spark: (u, v, r, x, y) => clamp(0.022 / (Math.abs(x * y) * 9 * sharp + 0.016) - 0.25) * clamp(1 - r) ** 1.3 + clamp(1 - r * 3.2) ** 2,
      smoke: (u, v, r) => clamp(1.15 - r * 1.25) ** 1.2 * clamp(clouds(u * 5, v * 5, seed) * 1.9 - 0.45),
      shock: (u, v, r) => Math.exp(-(((r - 0.78) / 0.07) ** 2)) + 0.35 * clamp((r - 0.35) / 0.43) ** 3 * clamp((0.82 - r) / 0.05),
    };
    if (!kinds[kind]) throw new Error(`df.effect: ${kind} is none of ${Object.keys(kinds).join(", ")}`);
    return paint(canvas, (u, v) => {
      const [x, y] = [u * 2 - 1, v * 2 - 1];
      // The top of a picture is v = 1 on a mesh.
      return [1, 1, 1, clamp(kinds[kind](u, 1 - v, Math.hypot(x, y), x, y))];
    });
  };
  // A sheet of frames for particles: draw(g, p, size, number) paints one frame, p runs from 0 to
  // 1, with the origin in its middle. `grid` 2, 4 or 8; nothing spills into the next frame.
  const sheet = (canvas, grid, draw) => {
    const g = canvas.getContext("2d");
    const size = canvas.width / grid;
    for (let i = 0; i < grid * grid; i++) {
      g.save();
      g.beginPath(); g.rect((i % grid) * size + 2, Math.floor(i / grid) * size + 2, size - 4, size - 4); g.clip();
      g.translate((i % grid + 0.5) * size, (Math.floor(i / grid) + 0.5) * size);
      draw(g, i / (grid * grid - 1), size, i);
      g.restore();
    }
    return canvas;
  };

  // --- Sounds: every one starts at `at` seconds and goes to `out`, or to the speakers ---
  const hiss = new WeakMap();
  const noiseOf = (ctx) => {
    if (!hiss.has(ctx)) {
      const buffer = ctx.createBuffer(1, ctx.sampleRate * 4, ctx.sampleRate);
      const data = buffer.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
      hiss.set(ctx, buffer);
    }
    return hiss.get(ctx);
  };
  const level = (ctx, at, { attack = 0.003, hold = 0, fall = 0.3, volume = 0.5 }, out) => {
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.linearRampToValueAtTime(volume, at + attack);
    gain.gain.setValueAtTime(volume, at + attack + hold);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + attack + hold + fall);
    gain.connect(out || ctx.destination);
    return { gain, end: at + attack + hold + fall + 0.02 };
  };
  // One oscillator: `from` and `to` in hertz over `glide` seconds.
  const tone = (ctx, at, { from = 440, to = from, glide = 0.1, wave = "sine", detune = 0, pan = 0, ...shape } = {}, out) => {
    const { gain, end } = level(ctx, at, shape, out);
    const source = ctx.createOscillator();
    const side = ctx.createStereoPanner();
    side.pan.value = pan;
    source.type = wave;
    source.detune.value = detune;
    source.frequency.setValueAtTime(from, at);
    if (to !== from) source.frequency.exponentialRampToValueAtTime(to, at + glide);
    source.connect(side).connect(gain);
    source.start(at); source.stop(end);
  };
  // Filtered noise: `from` and `to` are the filter's frequency.
  const air = (ctx, at, { from = 1000, to = from, glide = 0.3, kind = "bandpass", q = 1, pan = 0, panTo = pan, ...shape } = {}, out) => {
    const { gain, end } = level(ctx, at, shape, out);
    const source = ctx.createBufferSource();
    source.buffer = noiseOf(ctx); source.loop = true;
    const filter = ctx.createBiquadFilter();
    filter.type = kind; filter.Q.value = q;
    filter.frequency.setValueAtTime(from, at);
    filter.frequency.exponentialRampToValueAtTime(to, at + glide);
    const side = ctx.createStereoPanner();
    side.pan.setValueAtTime(pan, at);
    side.pan.linearRampToValueAtTime(panTo, at + glide);
    source.connect(filter).connect(side).connect(gain);
    source.start(at, Math.random() * 3); source.stop(end);
  };
  // A room: connect sounds to what it returns. `wet` is how much of the room is heard.
  const room = (ctx, { seconds = 1.8, wet = 0.3 } = {}, out) => {
    const enter = ctx.createGain();
    const echo = ctx.createConvolver();
    const heard = ctx.createGain();
    const rate = ctx.sampleRate, buffer = once(`room ${rate} ${seconds}`, () => {
      const made = ctx.createBuffer(2, Math.ceil(rate * seconds), rate);
      for (let c = 0; c < 2; c++) {
        const data = made.getChannelData(c);
        let dull = 0;
        for (let i = 0; i < data.length; i++) { // the highs die first, as in a real hall
          const p = i / data.length, soft = 0.25 + 0.7 * p;
          dull += (Math.random() * 2 - 1 - dull) * (1 - soft);
          data[i] = dull * 10 ** (-3 * p) * Math.min(1, i / (rate * 0.03)) * (1 + 2 * p);
        }
        for (let n = 1; n < 9; n++) data[Math.floor(rate * (0.004 + 0.0052 * n * (1 + 0.13 * c) + Math.random() * 0.003))] += (n % 2 ? 1 : -1) * 0.9 * 0.78 ** n;
      }
      return made;
    });
    echo.buffer = buffer;
    heard.gain.value = wet;
    enter.connect(out || ctx.destination);
    enter.connect(echo).connect(heard).connect(out || ctx.destination);
    return enter;
  };
  const say = (volume, times) => volume * times;
  // Warmth and weight: soft clipping, as tape or an amplifier does it.
  const drive = (ctx, amount = 2, out) => {
    const shaper = ctx.createWaveShaper(), enter = ctx.createGain(), leave = ctx.createGain();
    const curve = new Float32Array(1025);
    for (let i = 0; i <= 1024; i++) curve[i] = Math.tanh((i / 512 - 1) * amount) / Math.tanh(amount);
    shaper.curve = curve; shaper.oversample = "2x";
    enter.connect(shaper).connect(leave).connect(out || ctx.destination);
    return enter;
  };
  // The last thing before the speakers: glues the layers a little and rounds only the peaks.
  const master = (ctx, { volume = 0.9 } = {}) => {
    const glue = ctx.createDynamicsCompressor(), gain = ctx.createGain(), limit = ctx.createWaveShaper();
    glue.threshold.value = -14; glue.ratio.value = 2.2; glue.knee.value = 12; glue.attack.value = 0.012; glue.release.value = 0.18;
    gain.gain.value = volume;
    const curve = new Float32Array(4097), free = 0.7;
    for (let i = 0; i <= 4096; i++) {
      const x = i / 2048 - 1, over = Math.abs(x) - free;
      curve[i] = over <= 0 ? x : Math.sign(x) * (free + (1 - free) * Math.tanh(over / (1 - free)));
    }
    limit.curve = curve; limit.oversample = "4x";
    glue.connect(gain).connect(limit).connect(ctx.destination);
    return glue;
  };
  // A filter that moves through [seconds, hertz] points.
  const moving = (ctx, at, kind, points, q = 1) => {
    const filter = ctx.createBiquadFilter();
    filter.type = kind; filter.Q.value = q;
    filter.frequency.setValueAtTime(points[0][1], at);
    for (const [after, hertz] of points.slice(1)) filter.frequency.exponentialRampToValueAtTime(hertz, at + after);
    return filter;
  };
  // Loudness that follows [seconds, volume] points.
  const shaped = (ctx, at, points, out) => {
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(points[0][1], at);
    for (const [after, v] of points.slice(1)) gain.gain.linearRampToValueAtTime(v, at + after);
    gain.connect(out || ctx.destination);
    return gain;
  };
  const hissing = (ctx, at, seconds) => {
    const source = ctx.createBufferSource();
    source.buffer = noiseOf(ctx); source.loop = true;
    source.start(at, Math.random() * 3); source.stop(at + seconds);
    return source;
  };
  // --- Recordings: the shipped kits by name, or a file of the project by its path ---
  const KITS = ["sound-kit/sounds.json", "sound-kit-music/music.json"];
  const asked = new Map(), turned = new WeakMap(), turns = new WeakMap();
  const once = (key, make) => {
    if (!asked.has(key)) asked.set(key, make());
    return asked.get(key);
  };
  const reach = async (url, what) => {
    const answer = await fetch(url);
    if (!answer.ok) throw new Error(`there is no sound ${what}`);
    return answer;
  };
  const index = () => once("index", async () => {
    const lists = await Promise.all(KITS.map(async (kit) => {
      const list = await (await reach(library(kit), kit)).json();
      for (const one of Object.values(list)) one.files = one.files.map((f) => library(`${kit.split("/")[0]}/${f}`));
      return list;
    }));
    return Object.assign({}, ...lists);
  });
  const ready = new Map(); // name -> what the index says, with its decoded takes
  // await S.load(ctx, "impact-heavy", "sounds/own.ogg"): before anything of it can play.
  const load = async (ctx, ...names) => {
    const all = await index();
    const got = await Promise.all(names.flat().map(async (name) => {
      const known = all[name] || (/\.\w{3,4}$/.test(name) && { files: [name], hit: [0] });
      if (!known) {
        const near = Object.keys(all).filter((k) => name.split("-").some((w) => k.includes(w)));
        throw new Error(`there is no sound ${name}; near it: ${near.join(", ") || Object.keys(all).join(", ")}`);
      }
      const takes = await Promise.all(known.files.map((url) => once(`${ctx.sampleRate} ${url}`, async () =>
        ctx.decodeAudioData(await (await reach(url, url)).arrayBuffer()))));
      ready.set(`${ctx.sampleRate} ${name}`, { ...known, takes });
      return { name, ...known, takes };
    }));
    return got.length === 1 ? got[0] : got;
  };
  const loaded = (ctx, name) => {
    const one = ready.get(`${ctx.sampleRate} ${name}`);
    if (!one) throw new Error(`first: await df.sound.load(ctx, "${name}")`);
    return one;
  };
  const backwards = (ctx, buffer) => {
    if (!turned.has(buffer)) {
      const back = ctx.createBuffer(buffer.numberOfChannels, buffer.length, buffer.sampleRate);
      for (let c = 0; c < buffer.numberOfChannels; c++) back.getChannelData(c).set(buffer.getChannelData(c).slice().reverse());
      turned.set(buffer, back);
    }
    return turned.get(buffer);
  };
  const decibel = (d) => 10 ** (d / 20);
  // One recording. `land`: its loudest moment (of a riser: its end) falls on `at`, else its start.
  // `until`: cut off there, and `before`: at most so many seconds are heard ahead of the loudest
  // moment. Both keep a breath of silence in front of a blow.
  // Takes change by themselves and differ a little in pitch and level, as real ones do.
  const playing = (ctx, at, name, {
    volume = 1, db = 0, rate = 1, pitch = 0, pan = 0, panTo = pan, from = 0, seconds, fade = 0.01, fadeIn = 0,
    reverse = false, until = Infinity, before, low, high, room: wet = 0, hall = 2, land = false, take, spread = 1, loop = false,
  } = {}, out) => {
    const one = loaded(ctx, name);
    if (!turns.has(ctx)) turns.set(ctx, new Map());
    const count = turns.get(ctx).get(name) || 0;
    turns.get(ctx).set(name, count + 1);
    const n = take === undefined ? count % one.takes.length : (take - 1) % one.takes.length;
    const loose = loop || !count ? 0 : spread * (Math.random() * 2 - 1);
    const speed = rate * 2 ** ((pitch + loose * 0.5) / 12);
    const buffer = reverse ? backwards(ctx, one.takes[n]) : one.takes[n];
    const peak = one.hit ? (reverse ? buffer.duration - one.hit[n] : one.hit[n]) : 0;
    if (land && before !== undefined) from = Math.max(from, peak - before * speed);
    let start = at - (land ? Math.max(peak - from, 0) / speed : 0);
    if (start < 0) { from -= start * speed; start = 0; }
    const lasts = Math.min(seconds ?? Infinity, until - start, loop ? Infinity : (buffer.duration - from) / speed);
    if (!(lasts > 0) || (loop && seconds === undefined)) { if (loop) throw new Error("a loop needs seconds"); return null; }
    const source = ctx.createBufferSource(), gain = ctx.createGain(), side = ctx.createStereoPanner();
    source.buffer = buffer; source.playbackRate.value = speed; source.loop = loop;
    const loud = volume * decibel(db + loose);
    const rise = Math.min(fadeIn, lasts / 2), fall = Math.min(fade, lasts / 2), end = start + lasts;
    gain.gain.setValueAtTime(rise ? 0 : loud, start);
    if (rise) gain.gain.linearRampToValueAtTime(loud, start + rise);
    gain.gain.setValueAtTime(loud, end - fall);
    gain.gain.linearRampToValueAtTime(0, end);
    side.pan.setValueAtTime(pan, start); side.pan.linearRampToValueAtTime(panTo, end);
    let last = source;
    for (const [kind, hertz] of [["lowpass", low], ["highpass", high]]) if (hertz) {
      const filter = ctx.createBiquadFilter();
      filter.type = kind; filter.frequency.value = hertz;
      last = last.connect(filter);
    }
    last.connect(side).connect(gain);
    gain.connect(wet ? room(ctx, { seconds: hall, wet }, out) : out || ctx.destination);
    source.start(start, loop ? from % buffer.duration : from, loop ? undefined : lasts * speed);
    source.stop(end);
    return { gain, start, end, hit: start + (peak - from) / speed };
  };
  // Music and beds that go round without a seam: in bars, from `bar` on, cut on a bar.
  // Returns its fader (for duck) and the seconds of every beat and bar, to cut on.
  const song = (ctx, name, { start = 0, seconds, bar = 0, volume = 1, db = 0, fade = 0.4, fadeIn = 0.005, ...rest } = {}, out) => {
    const one = loaded(ctx, name), beat = one.bpm ? 60 / one.bpm : 0, bars = beat * (one.bar || 4);
    const fader = ctx.createGain();
    fader.connect(out || ctx.destination);
    playing(ctx, start, name, { ...rest, seconds, volume, db, fade, fadeIn, from: bar * bars, loop: true, take: rest.take || 1 }, fader);
    const every = (gap) => (gap ? Array.from({ length: Math.ceil(seconds / gap - 0.001) }, (_, i) => start + i * gap) : []);
    return { gain: fader, bpm: one.bpm, beats: every(beat), bars: every(bars) };
  };
  // A whole list at once: S.cues(ctx, [[0.8, "impact-heavy", { db: -2 }], ...]). It loads what
  // it needs, and the loudest moment of every recording falls on its second.
  const cues = async (ctx, list, out = master(ctx)) => {
    await load(ctx, [...new Set(list.map(([, name]) => name))]);
    for (const [at, name, given] of list) playing(ctx, at, name, { land: true, ...given }, out);
    return out;
  };
  // The music steps back under every hit: S.duck(tune, [2, 4.1], { db: -7 }).
  const duck = (what, times, { db = -6, attack = 0.03, hold = 0.12, release = 0.45 } = {}) => {
    const gain = (what.gain?.gain || what.gain || what), full = gain.value, down = full * decibel(db);
    let last = -1;
    for (const at of [...times].sort((a, b) => a - b)) {
      const go = Math.max(at - attack, 0);
      if (go < last) gain.cancelScheduledValues(last - release - hold + 0.001); // it is still down: stay there
      else gain.setValueAtTime(full, go);
      gain.linearRampToValueAtTime(down, at);
      gain.setValueAtTime(down, at + hold);
      gain.linearRampToValueAtTime(full, at + hold + release);
      last = at + hold + release;
    }
  };
  const sound = {
    load, play: playing, cues, song, duck, tone, air, room, drive, master,
    click: (ctx, at, { volume = 0.4, pitch = 1800 } = {}, out) => {
      tone(ctx, at, { from: pitch, to: pitch * 0.6, glide: 0.02, wave: "triangle", attack: 0.001, fall: 0.04, volume }, out);
      air(ctx, at, { from: 5000, kind: "highpass", attack: 0.001, fall: 0.015, volume: say(volume, 0.4) }, out);
    },
    pop: (ctx, at, { volume = 0.5, pitch = 320 } = {}, out) =>
      tone(ctx, at, { from: pitch, to: pitch * 2.4, glide: 0.06, attack: 0.002, fall: 0.09, volume }, out),
    coin: (ctx, at, { volume = 0.35, pitch = 988 } = {}, out) => {
      tone(ctx, at, { from: pitch, wave: "square", fall: 0.08, volume: say(volume, 0.5) }, out);
      tone(ctx, at + 0.08, { from: pitch * 1.335, wave: "square", fall: 0.4, volume: say(volume, 0.5) }, out);
      tone(ctx, at + 0.08, { from: pitch * 2.67, fall: 0.5, volume: say(volume, 0.4) }, out);
    },
    whoosh: (ctx, at, { volume = 0.6, seconds = 0.5, low = 300, high = 3200, left = -0.7, right = 0.7 } = {}, out) => {
      const half = seconds / 2;
      air(ctx, at, { from: low, to: high, glide: half, q: 1.2, attack: half, fall: half, volume, pan: left, panTo: right }, out);
      air(ctx, at + half * 0.4, { from: low * 0.5, to: high * 0.4, glide: seconds, q: 0.8, attack: half * 0.6, fall: half, volume: say(volume, 0.5) }, out);
    },
    // A blow in five layers: crack, body, sub, debris and the room it happens in.
    impact: (ctx, at, { volume = 0.9, size = 1, debris = 0.6 } = {}, out) => {
      const hot = drive(ctx, 2.6, out), hall = room(ctx, { seconds: 1.2 + size, wet: 0.35 }, out);
      air(ctx, at, { from: 6500, kind: "highpass", attack: 0.0005, fall: 0.03, volume: say(volume, 0.5) }, out);
      air(ctx, at, { from: 2600, to: 500, glide: 0.09, q: 0.7, attack: 0.001, fall: 0.13 * size, volume: say(volume, 0.8) }, hot);
      tone(ctx, at, { from: 210 / size, to: 44 / size ** 0.5, glide: 0.11 * size, attack: 0.001, fall: 0.5 * size, volume: say(volume, 0.75) }, hot);
      tone(ctx, at + 0.01, { from: 62, to: 31, glide: 0.9 * size, attack: 0.01, hold: 0.1 * size, fall: 1.1 * size, volume: say(volume, 0.8) }, out);
      air(ctx, at + 0.02, { from: 900, to: 90, glide: 0.8 * size, kind: "lowpass", attack: 0.01, fall: 1.1 * size, volume: say(volume, 0.7) }, hall);
      for (let i = 0; i < 26 * size * debris; i++) {
        const p = Math.random(), late = at + 0.06 + p * p * 1.3 * size;
        air(ctx, late, { from: 500 + Math.random() * 3800, q: 3 + Math.random() * 6, attack: 0.001, fall: 0.02 + Math.random() * 0.07, volume: say(volume, 0.34 * (1 - p) * Math.random()), pan: Math.random() * 1.6 - 0.8 }, hall);
      }
    },
    // The crack of a near stroke, torn into splinters, then the rumble that rolls away.
    thunder: (ctx, at, { volume = 0.9, seconds = 3.5, near = 1 } = {}, out) => {
      const hot = drive(ctx, 3, out), hall = room(ctx, { seconds: 3, wet: 0.5 }, out);
      let late = 0;
      for (let i = 0; i < 16; i++) {
        const loud = (1 - i / 16) ** 1.4 * near;
        air(ctx, at + late, { from: 5200 - i * 240, to: 700, glide: 0.05, q: 0.5, attack: 0.0005, fall: 0.035 + Math.random() * 0.06, volume: say(volume, loud), pan: Math.random() * 1.2 - 0.6 }, i % 2 ? hall : hot);
        late += 0.006 + Math.random() * 0.035;
      }
      const points = [[0, 0.0001], [0.05, volume]];
      for (let t = 0.2; t < seconds; t += 0.12 + Math.random() * 0.2) points.push([t, volume * (1 - t / seconds) ** 1.3 * (0.35 + 0.65 * Math.random())]);
      points.push([seconds, 0.0001]);
      const low = moving(ctx, at, "lowpass", [[0, 420], [seconds * 0.3, 150], [seconds, 60]], 0.8);
      hissing(ctx, at, seconds).connect(low).connect(shaped(ctx, at, points, drive(ctx, 5, hall)));
      tone(ctx, at, { from: 95, to: 33, glide: 0.5, attack: 0.002, hold: 0.2, fall: 1.2, volume: say(volume, 0.7) }, hot);
    },
    // Live current: a buzzing arc with sparks that jump at random.
    electric: (ctx, at, { volume = 0.4, seconds = 1, pitch = 58 } = {}, out) => {
      const band = moving(ctx, at, "bandpass", [[0, 1800], [seconds * 0.5, 3600], [seconds, 1500]], 0.8), hot = drive(ctx, 6, band);
      const points = [[0, 0]];
      for (let t = 0.01; t < seconds; t += 0.012 + Math.random() * 0.05) points.push([t, Math.random() < 0.3 ? 0 : volume * (0.3 + 0.7 * Math.random())]);
      points.push([seconds, 0]);
      band.connect(shaped(ctx, at, points, out));
      for (const [times, detune] of [[1, 0], [2.01, 13], [3.98, -21]]) tone(ctx, at, { from: pitch * times, detune, wave: "sawtooth", attack: 0.005, hold: seconds, fall: 0.03, volume: 0.3 }, hot);
      hissing(ctx, at, seconds).connect(shaped(ctx, at, [[0, 0.25], [seconds, 0.25]], hot));
      for (let t = 0; t < seconds; t += 0.02 + Math.random() * 0.11) air(ctx, at + t, { from: 4000 + Math.random() * 5000, q: 1.5, attack: 0.0004, fall: 0.006 + Math.random() * 0.02, volume: volume * (0.4 + Math.random()), pan: Math.random() * 1.6 - 0.8 }, out);
    },
    // A throat: a rough voice and breath through the resonances of a mouth that opens and shuts.
    // size 1 is a wolf, 2 a bear, 3 and more a monster.
    roar: (ctx, at, { volume = 0.8, seconds = 1.6, size = 2, open = 1 } = {}, out) => {
      const base = 118 / size ** 0.7, mouth = 1 / size ** 0.28, hot = drive(ctx, 3.5, room(ctx, { seconds: 1.6, wet: 0.25 }, out));
      const swell = shaped(ctx, at, [[0, 0], [seconds * 0.12, 0.75], [seconds * 0.35, 1], [seconds * 0.7, 0.7], [seconds, 0]].map(([t, v]) => [t, v * volume]), hot);
      const throat = ctx.createGain();
      const ways = [[320, 720, 380], [800, 1250, 820], [2100, 2700, 2200], [3300, 3800, 3300]];
      ways.forEach(([a, b, c], i) => {
        const mix_ = ctx.createGain(); mix_.gain.value = [1.5, 1.1, 0.5, 0.25][i];
        throat.connect(moving(ctx, at, "bandpass", [[0, a * mouth], [seconds * 0.35, mix(a, b, open) * mouth], [seconds, c * mouth]], 3.2)).connect(mix_).connect(swell);
      });
      const wobble = ctx.createGain(); wobble.gain.value = base * 0.55; // a voice that breaks
      hissing(ctx, at, seconds).connect(moving(ctx, at, "lowpass", [[0, 60], [seconds, 45]], 0.7)).connect(wobble);
      const beat = ctx.createOscillator(), depth = ctx.createGain(), rough = ctx.createGain();
      beat.type = "sawtooth"; beat.frequency.setValueAtTime(27, at); beat.frequency.linearRampToValueAtTime(19, at + seconds); depth.gain.value = 0.45; rough.gain.value = 0.6;
      beat.connect(depth).connect(rough.gain); beat.start(at); beat.stop(at + seconds); rough.connect(throat);
      for (const [times, detune, loud] of [[1, 0, 0.5], [0.5, 9, 0.6], [1.5, -14, 0.25], [2, 7, 0.2]]) {
        const voice = ctx.createOscillator(), gain = ctx.createGain();
        voice.type = "sawtooth"; voice.detune.value = detune; gain.gain.value = loud;
        for (const [after, up] of [[0, 0.8], [seconds * 0.3, 1.25], [seconds, 0.62]]) after ? voice.frequency.exponentialRampToValueAtTime(base * times * up, at + after) : voice.frequency.setValueAtTime(base * times * up, at);
        wobble.connect(voice.frequency); voice.connect(gain).connect(rough); voice.start(at); voice.stop(at + seconds);
      }
      hissing(ctx, at, seconds).connect(shaped(ctx, at, [[0, 0.35], [seconds * 0.4, 0.22], [seconds, 0.4]], throat));
    },
    // A blade: air torn in two bands, and the steel that sings after it.
    slash: (ctx, at, { volume = 0.6, seconds = 0.28, metal = 0.5, left = -0.6, right = 0.6 } = {}, out) => {
      air(ctx, at, { from: 900, to: 5200, glide: seconds * 0.55, q: 1.6, attack: seconds * 0.45, fall: seconds * 0.4, volume, pan: left, panTo: right }, out);
      air(ctx, at + seconds * 0.1, { from: 300, to: 1300, glide: seconds * 0.6, q: 0.9, attack: seconds * 0.4, fall: seconds * 0.6, volume: say(volume, 0.8), pan: left, panTo: right }, out);
      for (const [n, f] of [1, 1.51, 2.27, 2.93, 4.1, 5.43].entries()) tone(ctx, at + seconds * 0.45, { from: 1480 * f, detune: Math.random() * 30, attack: 0.002, fall: 0.55 / (1 + n * 0.4), volume: say(volume, (0.12 * metal) / (1 + n * 0.5)), pan: right * 0.6 }, out);
    },
    // Air drawn in before something happens: a tail played backwards, cut off at its loudest.
    suck: (ctx, at, { volume = 0.6, seconds = 0.8 } = {}, out) => {
      const swell = (loud) => shaped(ctx, at, [0, 0.4, 0.7, 0.88, 0.97, 1].map((p, i) => [p * seconds, i === 5 ? 0 : loud * p ** 4]), out);
      hissing(ctx, at, seconds).connect(moving(ctx, at, "bandpass", [[0, 300], [seconds, 4200]], 0.8)).connect(swell(volume));
      for (const from of [82, 123.5]) tone(ctx, at, { from: from * 0.5, to: from * 2, glide: seconds, wave: "sawtooth", attack: seconds * 0.98, fall: 0.02, volume: say(volume, 0.16) }, out);
    },
    riser: (ctx, at, { volume = 0.4, seconds = 2 } = {}, out) => {
      const beat = shaped(ctx, at, [[0, 0]], out);
      for (let t = 0, gap = 0.24; t < seconds; gap = Math.max(0.045, gap * 0.9), t += gap) { // faster and faster
        const loud = (0.15 + 0.85 * (t / seconds) ** 1.6) * volume;
        beat.gain.linearRampToValueAtTime(loud, at + t + gap * 0.25); beat.gain.linearRampToValueAtTime(loud * 0.35, at + Math.min(t + gap * 0.95, seconds - 0.01));
      }
      beat.gain.linearRampToValueAtTime(0, at + seconds);
      hissing(ctx, at, seconds).connect(moving(ctx, at, "bandpass", [[0, 250], [seconds, 7500]], 1.4)).connect(beat);
      const low = moving(ctx, at, "lowpass", [[0, 300], [seconds, 6000]], 2);
      low.connect(beat);
      for (const [from, detune] of [[55, 0], [55, 12], [82.4, -9], [110, 6]]) tone(ctx, at, { from, to: from * 4, glide: seconds, detune, wave: "sawtooth", attack: 0.05, hold: Math.max(seconds - 0.1, 0.01), fall: 0.04, volume: 0.22, pan: detune / 14 }, low);
    },
    // The low brass of a trailer.
    braam: (ctx, at, { volume = 0.7, seconds = 2.4, pitch = 41.2 } = {}, out) => {
      const hall = room(ctx, { seconds: 3, wet: 0.35 }, out), hot = drive(ctx, 3, shaped(ctx, at, [[0, 0], [0.03, 1], [0.25, 0.75], [seconds * 0.6, 0.5], [seconds, 0]].map(([t, v]) => [t, v * volume]), hall));
      const low = moving(ctx, at, "lowpass", [[0, 180], [0.09, 1900], [seconds * 0.5, 620], [seconds, 140]], 1.2);
      low.connect(hot);
      for (const times of [0.5, 1, 1.498, 2, 3]) for (const detune of [-13, 0, 11]) tone(ctx, at, { from: pitch * times * 0.985, to: pitch * times, glide: 0.12, detune, wave: "sawtooth", attack: 0.01, hold: seconds, fall: 0.05, volume: 0.2 / times ** 0.6, pan: detune / 20 }, low);
      air(ctx, at, { from: 3000, to: 200, glide: 0.4, kind: "lowpass", attack: 0.002, fall: 0.5, volume: say(volume, 0.35) }, hall);
    },
    // A cloud of glass and light, without a tune.
    magic: (ctx, at, { volume = 0.3, pitch = 1046, notes = 28, seconds = 1.4 } = {}, out) => {
      const hall = room(ctx, { seconds: 2.6, wet: 0.7 }, out), scale = [0, 7, 12, 14, 19, 24, 26, 31];
      for (let i = 0; i < notes; i++) {
        const p = Math.random() ** 1.5, from = pitch * 2 ** (scale[Math.floor(Math.random() * scale.length)] / 12) * (1 + Math.random() * 0.006);
        for (const [times, loud] of [[1, 0.24], [2.76, 0.1], [5.4, 0.04]]) if (from * times < 16000) tone(ctx, at + p * seconds, { from: from * times, attack: 0.002, fall: (0.25 + Math.random() * 0.9) / times ** 0.5, volume: volume * loud * (1 - p * 0.7), pan: Math.random() * 1.8 - 0.9 }, hall);
      }
      air(ctx, at, { from: 2500, to: 10000, glide: seconds, q: 0.7, attack: seconds * 0.2, fall: seconds, volume: say(volume, 0.22), pan: -0.6, panTo: 0.6 }, hall);
      tone(ctx, at, { from: pitch / 8, to: pitch / 4, glide: seconds * 0.6, attack: seconds * 0.3, fall: seconds, volume: say(volume, 0.5) }, hall);
    },
    // A big drum, as in a film score.
    taiko: (ctx, at, { volume = 0.8, pitch = 68 } = {}, out) => {
      tone(ctx, at, { from: pitch * 2.1, to: pitch, glide: 0.05, attack: 0.001, fall: 0.55, volume }, out);
      tone(ctx, at, { from: pitch * 1.59, fall: 0.22, volume: say(volume, 0.35) }, out);
      air(ctx, at, { from: 1900, to: 260, glide: 0.06, kind: "lowpass", attack: 0.0008, fall: 0.09, volume: say(volume, 0.9) }, out);
    },
    kick: (ctx, at, { volume = 0.9 } = {}, out) => {
      tone(ctx, at, { from: 160, to: 46, glide: 0.09, attack: 0.001, fall: 0.32, volume }, out);
      air(ctx, at, { from: 4000, kind: "highpass", attack: 0.001, fall: 0.012, volume: say(volume, 0.25) }, out);
    },
    snare: (ctx, at, { volume = 0.5 } = {}, out) => {
      tone(ctx, at, { from: 230, to: 160, glide: 0.06, wave: "triangle", attack: 0.001, fall: 0.12, volume: say(volume, 0.8) }, out);
      air(ctx, at, { from: 1700, kind: "highpass", attack: 0.001, fall: 0.17, volume }, out);
    },
    hat: (ctx, at, { volume = 0.18, open = false } = {}, out) =>
      air(ctx, at, { from: 8000, kind: "highpass", attack: 0.001, fall: open ? 0.25 : 0.045, volume }, out),
    pluck: (ctx, at, { volume = 0.3, pitch = 440, fall = 0.4, pan = 0 } = {}, out) => {
      tone(ctx, at, { from: pitch, wave: "triangle", fall, volume, pan }, out);
      tone(ctx, at, { from: pitch * 2, fall: fall * 0.5, volume: say(volume, 0.4), pan: -pan }, out);
    },
    pad: (ctx, at, { volume = 0.2, notes = [220, 277, 330], seconds = 4, bright = 1200 } = {}, out) => {
      const filter = ctx.createBiquadFilter();
      filter.type = "lowpass"; filter.frequency.value = bright;
      filter.connect(out || ctx.destination);
      const edge = Math.min(seconds * 0.25, 1);
      for (const from of notes) {
        for (const detune of [-7, 6]) {
          tone(ctx, at, { from, detune, wave: "sawtooth", attack: edge, hold: Math.max(seconds - 2 * edge, 0), fall: edge, volume: volume / notes.length, pan: detune / 14 }, filter);
        }
      }
    },
    // Background music without a tune of its own: chords, bass, drums from `drop` on.
    // moods: epic, happy, calm, dark. Returns the seconds of every beat, to cut on.
    music: (ctx, seconds, { mood = "epic", bpm, root, drop = 0, volume = 1, start = 0 } = {}, out) => {
      const kinds = {
        epic: { bpm: 100, root: 38, chords: [[0, 3, 7], [-4, 0, 3], [3, 7, 10], [-2, 2, 5]], bright: 1300, score: true },
        happy: { bpm: 124, root: 48, chords: [[0, 4, 7], [7, 11, 14], [9, 12, 16], [5, 9, 12]], bright: 2600 },
        calm: { bpm: 76, root: 45, chords: [[0, 4, 7, 11], [5, 9, 12, 16], [9, 12, 16, 19], [7, 11, 14]], bright: 900 },
        dark: { bpm: 84, root: 36, chords: [[0, 3, 7], [1, 5, 8], [0, 3, 7], [-2, 1, 5]], bright: 800, score: true },
      };
      const kind = kinds[mood];
      if (!kind) throw new Error(`mood must be one of ${Object.keys(kinds)}`);
      const main = ctx.createGain();
      main.gain.value = volume * 0.55;
      main.connect(out || ctx.destination);
      const hall = room(ctx, { seconds: 2.2, wet: 0.35 }, main);
      const beat = 60 / (bpm || kind.bpm);
      const hertz = (note) => 440 * 2 ** (((root || kind.root) + note - 69) / 12);
      const beats = [];
      for (let n = 0; start + n * beat < seconds; n++) {
        const at = start + n * beat;
        const chord = kind.chords[Math.floor(n / 4) % 4];
        const left = seconds - at;
        beats.push(at);
        if (kind.score) { // strings that drive, big drums, brass on the first beat of the drop
          const full = at >= drop - 0.01, low = moving(ctx, at, "lowpass", [[0, full ? kind.bright * 1.6 : kind.bright * 0.5], [beat, full ? kind.bright : kind.bright * 0.6]], 1);
          low.connect(hall);
          const deep = moving(ctx, at, "lowpass", [[0, 700], [beat, 180]], 1), bass = drive(ctx, 3, deep);
          deep.connect(main);
          if (n % 4 === 0) sound.pad(ctx, at, { notes: chord.flatMap((c) => [hertz(c + 12), hertz(c + 24)]), seconds: Math.min(beat * 4.2, left), bright: kind.bright, volume: full ? 0.5 : 0.35 }, hall);
          for (let k = 0; k < 4; k++) {
            const when = at + (k * beat) / 4, note = chord[[0, 0, 2, 1][k]] + (k === 3 ? 12 : 0);
            if (when > seconds - 0.05) break;
            for (const detune of [-9, 8]) tone(ctx, when, { from: hertz(note + 12), detune, wave: "sawtooth", attack: 0.006, fall: beat * 0.2, volume: (k ? 0.1 : 0.17) * (full ? 1 : 0.7), pan: detune / 16 }, low);
            if (full && (k === 0 || (n % 4 === 1 && k === 2) || (n % 4 === 3 && k > 0))) sound.taiko(ctx, when, { volume: k ? 0.32 : n % 2 ? 0.55 : 0.85, pitch: k ? 92 : 62 }, hall);
          }
          if (full) for (const detune of [-6, 6]) tone(ctx, at, { from: hertz(chord[0]), detune, wave: "sawtooth", attack: 0.01, hold: beat * 0.55, fall: beat * 0.3, volume: 0.2 }, bass);
          if (full && n % 4 === 2) sound.snare(ctx, at, { volume: 0.4 }, hall);
          if (full && Math.abs(at - drop) < beat * 0.51) sound.braam(ctx, at, { pitch: hertz(chord[0]), seconds: beat * 3.5, volume: 0.5 }, main);
          continue;
        }
        if (n % 4 === 0) {
          sound.pad(ctx, at, { notes: chord.map((c) => hertz(c + 12)), seconds: Math.min(beat * 4.2, left), bright: kind.bright, volume: 0.35 }, hall);
        }
        const plucked = chord[n % chord.length] + 24;
        for (const half of mood === "calm" ? [0] : [0, 0.5]) {
          if (half * beat < left) sound.pluck(ctx, at + half * beat, { pitch: hertz(plucked + (half ? 12 : 0)), volume: 0.16, pan: half ? 0.4 : -0.4 }, hall);
        }
        if (at < drop - 0.01) continue;
        tone(ctx, at, { from: hertz(chord[0]), wave: "triangle", hold: beat * 0.5, fall: beat * 0.3, volume: 0.5 }, main);
        if (mood === "calm") continue;
        if (mood === "happy" || n % 2 === 0) sound.kick(ctx, at, {}, main);
        if (n % 4 === 2 || (mood === "happy" && n % 2 === 1)) sound.snare(ctx, at, {}, hall);
        for (const part of [0, 0.5]) sound.hat(ctx, at + part * beat, { open: part > 0 && n % 4 === 3 }, main);
      }
      return beats;
    },
  };
  window.df = { clamp, mix, ease, span, library, noise, clouds, shake, play, split, fit, paint, normals, effect, sheet, sound };
})();
