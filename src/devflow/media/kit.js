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
    const buffer = ctx.createBuffer(2, Math.ceil(ctx.sampleRate * seconds), ctx.sampleRate);
    for (let c = 0; c < 2; c++) {
      const data = buffer.getChannelData(c);
      for (let i = 0; i < data.length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / data.length) ** 3;
    }
    echo.buffer = buffer;
    heard.gain.value = wet;
    enter.connect(out || ctx.destination);
    enter.connect(echo).connect(heard).connect(out || ctx.destination);
    return enter;
  };
  const say = (volume, times) => volume * times;
  const sound = {
    tone, air, room,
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
    impact: (ctx, at, { volume = 0.9, size = 1 } = {}, out) => {
      tone(ctx, at, { from: 150 / size, to: 38 / size, glide: 0.18 * size, attack: 0.002, fall: 0.9 * size, volume }, out);
      air(ctx, at, { from: 2600, to: 180, glide: 0.25 * size, kind: "lowpass", attack: 0.001, fall: 0.45 * size, volume: say(volume, 0.7) }, out);
      air(ctx, at, { from: 5000, kind: "highpass", attack: 0.001, fall: 0.05, volume: say(volume, 0.35) }, out);
    },
    riser: (ctx, at, { volume = 0.4, seconds = 2 } = {}, out) => {
      air(ctx, at, { from: 200, to: 7000, glide: seconds, q: 2, attack: seconds * 0.95, fall: 0.06, volume }, out);
      tone(ctx, at, { from: 110, to: 880, glide: seconds, wave: "sawtooth", attack: seconds * 0.95, fall: 0.05, volume: say(volume, 0.22) }, out);
    },
    magic: (ctx, at, { volume = 0.3, pitch = 1046, notes = 9 } = {}, out) => {
      const steps = [0, 4, 7, 11, 12, 16, 19, 23, 24, 28];
      for (let i = 0; i < notes; i++) {
        const from = pitch * 2 ** (steps[i % steps.length] / 12);
        tone(ctx, at + i * 0.055, { from, fall: 0.7, volume: say(volume, 0.45), pan: (i % 3 - 1) * 0.6 }, out);
        tone(ctx, at + i * 0.055, { from: from * 2.005, fall: 0.35, volume: say(volume, 0.15) }, out);
      }
      air(ctx, at, { from: 3000, to: 9000, glide: 0.6, attack: 0.1, fall: 0.8, volume: say(volume, 0.25) }, out);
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
        epic: { bpm: 100, root: 45, chords: [[0, 3, 7], [-4, 0, 3], [3, 7, 10], [-2, 2, 5]], bright: 1500 },
        happy: { bpm: 124, root: 48, chords: [[0, 4, 7], [7, 11, 14], [9, 12, 16], [5, 9, 12]], bright: 2600 },
        calm: { bpm: 76, root: 45, chords: [[0, 4, 7, 11], [5, 9, 12, 16], [9, 12, 16, 19], [7, 11, 14]], bright: 900 },
        dark: { bpm: 84, root: 40, chords: [[0, 3, 7], [1, 5, 8], [0, 3, 7], [-2, 1, 5]], bright: 700 },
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
  window.df = { clamp, mix, ease, span, noise, clouds, shake, play, split, fit, paint, normals, effect, sheet, sound };
})();
