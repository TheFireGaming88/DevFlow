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
  // A sine that falls: the weight under a blow, never a sound of its own.
  const sub = (ctx, at, { from = 95, to = 32, seconds = 0.8, volume = 0.5 } = {}, out) =>
    tone(ctx, at, { from, to, glide: seconds * 0.5, attack: 0.004, fall: seconds, volume }, out);
  const sound = { load, play: playing, song, cues, duck, master, room, drive, tone, air, sub };
  // What used to be made of sines and noise: a recording says it better.
  for (const [old, name] of Object.entries({
    click: "ui-click", pop: "ui-pop", coin: "ui-coin", whoosh: "whoosh-heavy", impact: "impact-heavy", thunder: "thunder-near",
    electric: "electric-arc", roar: "roar-monster", slash: "blade-cut", suck: "reverse", riser: "riser", braam: "braam",
    magic: "magic-burst", music: "music-epic",
  })) sound[old] = () => { throw new Error(`df.sound.${old} is now a recording: await df.sound.cues(ctx, [[seconds, "${name}"]], out)`); };
  window.df = { clamp, mix, ease, span, library, noise, clouds, shake, play, split, fit, paint, normals, effect, sheet, sound };
})();
