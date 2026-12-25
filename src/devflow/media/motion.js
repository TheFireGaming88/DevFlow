// Movement for df.stage: animation clips as data, a rig of joints that follows them, and a
// figure with the joints of a Roblox R15 character to try them on. The same clip plays in
// Roblox through the ClipPlayer module of DevFlow's library.
//
// const clip = {
//   length: 1.2, loop: false,
//   tracks: {                                   // by the name of the part, as in Roblox
//     LowerTorso: { turn: [[0, [0, 0, 0]], [.3, [0, 40, 0], "in"]], at: [[0, [0, -.2, 0]]] },
//     RightUpperArm: { turn: [...] } },
//   feet: { Left: [[0, [-.7, 0, .3], [0, 20, 0]], ...] },   // where each foot stands: place on
//                                                           // the floor, turn; the leg follows
//   style: "anime",                             // how it moves between the keys: see STYLES
//   lag: { RightHand: .05, Head: .03 },         // seconds a part comes after its keys
//   stops: [[.42, .08]],                        // hit stop: at this time it freezes so long
//   events: [[.42, "hit"]] };
// Turns are degrees about x, then y, then z; +x turns an arm forward and up, the figure looks
// along -z, its right is +x. A word on a key says how the movement to the next key runs: smooth
// (default), linear, in, out, inout, back (runs over and returns), snap (at once, then settles),
// hold. Loops repeat their first key at the end by themselves.
(() => {
  const df = window.df;
  const RAD = Math.PI / 180;
  const EASE = {
    linear: (t) => t, in: (t) => t * t * t, out: (t) => 1 - (1 - t) ** 3, inout: (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2),
    back: (t) => 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2, snap: (t) => 1 - (1 - t) ** 6, hold: () => 0,
  };
  // One track at a time; keys without a word run in one curve that never overshoots.
  const track = (keys, t, length, loop) => {
    if (loop && keys[keys.length - 1][0] < length - 1e-6) keys = [...keys, [length + keys[0][0], keys[0][1], keys[0][2]]];
    if (loop && t < keys[0][0]) t += length;
    if (t <= keys[0][0]) return keys[0][1];
    const last = keys.length - 1;
    if (t >= keys[last][0]) return keys[last][1];
    let i = 0;
    while (keys[i + 1][0] <= t) i += 1;
    const [t0, a, word] = keys[i], [t1, b] = keys[i + 1], span = t1 - t0, s = (t - t0) / span;
    if (word && word !== "smooth") { const e = EASE[word]; if (!e) throw new Error(`df.clip: there is no movement "${word}"`); const w = e(s); return a.map((v, k) => v + (b[k] - v) * w); }
    const before = i ? keys[i - 1] : loop && last > 1 ? [keys[last - 1][0] - length, keys[last - 1][1]] : null;
    const after = i + 2 <= last ? keys[i + 2] : loop && last > 1 ? [keys[1][0] + length, keys[1][1]] : null;
    const slope = (p, q, r, k) => { // monotone: flat where the movement turns round
      if (!p || !r) return 0;
      const u = (q[1][k] - p[1][k]) / (q[0] - p[0]), v = (r[1][k] - q[1][k]) / (r[0] - q[0]);
      return u * v <= 0 ? 0 : (2 * u * v) / (u + v);
    };
    return a.map((v, k) => {
      const m0 = slope(before, keys[i], keys[i + 1], k) * span, m1 = slope(keys[i], keys[i + 1], after, k) * span;
      return (2 * s ** 3 - 3 * s * s + 1) * v + (s ** 3 - 2 * s * s + s) * m0 + (3 * s * s - 2 * s ** 3) * b[k] + (s ** 3 - s * s) * m1;
    });
  };

  // 3x3 turns, as columns: what x, y and z become.
  const mul = (a, v) => [0, 1, 2].map((r) => a[0][r] * v[0] + a[1][r] * v[1] + a[2][r] * v[2]);
  const times = (a, b) => b.map((c) => mul(a, c));
  const back = (a) => [0, 1, 2].map((r) => [a[0][r], a[1][r], a[2][r]]);
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); };
  const add = (a, b, s = 1) => a.map((v, i) => v + b[i] * s);
  const turned = ([x, y, z]) => {
    const [ca, sa, cb, sb, cc, sc] = [x, y, z].flatMap((d) => [Math.cos(d * RAD), Math.sin(d * RAD)]);
    return [[cb * cc, cb * sc, -sb], [sa * sb * cc - ca * sc, sa * sb * sc + ca * cc, sa * cb], [ca * sb * cc + sa * sc, ca * sb * sc - sa * cc, ca * cb]];
  };
  const angles = (m) => [Math.atan2(m[1][2], m[2][2]), Math.asin(Math.max(-1, Math.min(1, -m[0][2]))), Math.atan2(m[0][1], m[0][0])].map((v) => v / RAD);

  // The joints of df.figure, named as in a Roblox R15 character: parent, where it lies at rest.
  const R15 = {
    LowerTorso: [null, [0, 2.72, 0]], UpperTorso: ["LowerTorso", [0, 3.02, 0.02]], Head: ["UpperTorso", [0, 4.5, 0.03]],
    ...Object.fromEntries([["Left", -1], ["Right", 1]].flatMap(([s, x]) => [
      [`${s}UpperArm`, ["UpperTorso", [x * 0.6, 4.1, 0.03]]], [`${s}LowerArm`, [`${s}UpperArm`, [x * 0.93, 3.2, 0.03]]], [`${s}Hand`, [`${s}LowerArm`, [x * 1.06, 2.42, -0.03]]],
      [`${s}UpperLeg`, ["LowerTorso", [x * 0.27, 2.62, 0]]], [`${s}LowerLeg`, [`${s}UpperLeg`, [x * 0.4, 1.46, -0.02]]], [`${s}Foot`, [`${s}LowerLeg`, [x * 0.42, 0.28, 0.05]]],
    ])),
  };

  // How a clip moves, whatever its keys are. `flow`: seconds by which every joint follows the one
  // it hangs on (hips lead, hands arrive on the key); `follow`: how fast it swings into a pose,
  // how much it settles (1: never runs over), how much it winds up; `push`: how far extremes go
  // beyond the keys; `stretch`: squash and stretch of the whole figure; `alive`: breath in poses
  // that are held; `step`: pictures a second, for the look of drawings held on twos (12).
  const STYLES = {
    realistic: { flow: 0.03, follow: [6.5, 0.95, 0.4], push: 1, stretch: 0, alive: 1 },
    anime: { flow: 0.02, follow: [9, 0.6, 1.3], push: 1.15, stretch: 0.25, alive: 0.8 },
    cartoon: { flow: 0.04, follow: [4.6, 0.4, 1.1], push: 1.2, stretch: 1, alive: 1.3 },
    exaggerated: { flow: 0.032, follow: [5.6, 0.5, 1.4], push: 1.3, stretch: 0.7, alive: 1.2 },
    heavy: { flow: 0.05, follow: [3.6, 0.8, 0.3], push: 1.1, stretch: 0, alive: 1.6 },
  };
  // Turns as quaternions [x, y, z, w].
  const spin = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
  const quat = ([x, y, z]) => { const [a, b, c] = [x, y, z].map((d) => (d * RAD) / 2); return spin(spin([0, 0, Math.sin(c), Math.cos(c)], [0, Math.sin(b), 0, Math.cos(b)]), [Math.sin(a), 0, 0, Math.cos(a)]); };
  const near = (q, to) => (q[0] * to[0] + q[1] * to[1] + q[2] * to[2] + q[3] * to[3] < 0 ? q.map((v) => -v) : q);
  const matrix = ([x, y, z, w]) => [[1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)], [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)], [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)]];
  const BREATH = { UpperTorso: [2.2, 0, 0], Head: [-1.4, 0, 0], LeftUpperArm: [1, 0, -1.6], RightUpperArm: [1, 0, 1.6], LeftLowerArm: [1.4, 0, 0], RightLowerArm: [1.4, 0, 0] };
  // The clip worked out once at 120 pictures a second: keys, then breath, push, and the follow
  // of a second-order system that arrives on time.
  const worked = (raw, names, joints, style, length, loop) => {
    const { flow = 0, follow: [fast, settle, wind] = [8, 1, 0], push = 1, stretch = 0, alive = 0 } = style, n = Math.max(2, Math.round(length * 120)), dt = length / n;
    const deep = (name) => { let d = 0; for (let p = joints[name]?.[0]; p; p = joints[p][0]) d += 1; return d; };
    const wrap = (t) => (loop ? ((t % length) + length) % length : Math.max(0, Math.min(length, t))), row = (i) => (loop ? ((i % n) + n) % n : Math.max(0, Math.min(n, i)));
    const out = {}, turns = Math.max(1, Math.round(length / 3));
    for (const name of names) {
      const d = deep(name), f = fast / (1 + 0.1 * d), k1 = settle / (Math.PI * f), k3 = (wind * settle) / (2 * Math.PI * f), k2 = Math.max((2 * Math.PI * f) ** -2, dt * dt / 2 + (dt * k1) / 2, dt * k1);
      const early = flow * (2 - d) + k1 - k3, seen = Array.from({ length: n + 1 }, (_, i) => raw(name, wrap(i * dt + early)));
      let q = [];
      seen.forEach((s, i) => q.push(i ? near(quat(s.turn), q[i - 1]) : quat(s.turn)));
      if (alive && BREATH[name]) {
        q = q.map((v, i) => {
          const a = q[row(i - 6)], b = near(q[row(i + 6)], a), speed = (2 * Math.hypot(...a.map((c, k) => c - b[k]))) / (12 * dt) / RAD, calm = alive / (1 + (speed / 20) ** 2);
          const w = Math.sin((2 * Math.PI * turns * i) / n - d * 0.5) * calm;
          return spin(v, quat(BREATH[name].map((c) => c * w)));
        });
      }
      if (push !== 1) {
        const wide = Math.round(0.28 / dt);
        q = q.map((v, i) => {
          const sum = [0, 0, 0, 0];
          for (let k = -wide; k <= wide; k += 3) near(q[row(i + k)], v).forEach((c, j) => { sum[j] += c; });
          const mean = unit(sum), away = spin([-mean[0], -mean[1], -mean[2], mean[3]], v), sine = Math.hypot(away[0], away[1], away[2]);
          if (sine < 1e-5) return v;
          const half = Math.atan2(sine, away[3]), more = half * (1 + (push - 1) * Math.max(0, 1 - half / 1.2));
          return spin(mean, [...away.slice(0, 3).map((c) => (c / sine) * Math.sin(more)), Math.cos(more)]);
        });
      }
      const x = seen.map((s, i) => [...q[i], ...s.at]), ways = [];
      let y = [...x[0]], v = y.map(() => 0), last = x[0];
      for (let turn = loop ? 0 : 1; turn < 2; turn++) {
        for (let i = 0; i < n + (loop ? 0 : 1); i++) {
          const now = [...near(x[i].slice(0, 4), y), ...x[i].slice(4)], was = [...near(last.slice(0, 4), now), ...last.slice(4)];
          y = y.map((c, k) => c + dt * v[k]);
          v = v.map((c, k) => c + (dt * (now[k] + (k3 * (now[k] - was[k])) / dt - y[k] - k1 * c)) / k2);
          last = now;
          if (turn) ways.push([...y, ...v.slice(4)]);
        }
      }
      if (loop) ways.push(ways[0]);
      out[name] = { ways, scale: seen.map((s) => s.scale) };
    }
    const at = (name, t) => {
      const { ways, scale } = out[name], i = Math.min(n - 1, Math.floor(t / dt)), w = t / dt - i, a = ways[i], b = [...near(ways[i + 1].slice(0, 4), a), ...ways[i + 1].slice(4)], m = a.map((c, k) => c + (b[k] - c) * w);
      return { turn: angles(matrix(unit(m.slice(0, 4)))), at: m.slice(4, 7), scale: scale[i], rise: m[8] };
    };
    // Long in flight, flat where it lands: worked out from how the hips move up and down.
    const shape = (t) => {
      if (!stretch || !out.LowerTorso) return 1;
      const rise = at("LowerTorso", t).rise, before = at("LowerTorso", wrap(t - 0.05)).rise, brake = Math.max(0, rise - before);
      return Math.max(0.78, Math.min(1.24, 1 + stretch * (Math.min(0.2, Math.abs(rise) * 0.014) - Math.min(0.24, brake * 0.022))));
    };
    return { at, shape };
  };

  // The clip at a time: for every joint its turn (degrees), shift and scale against its parent.
  const clip = (data, joints = R15) => {
    const { length, loop = false, tracks = {}, feet = {}, lag = {}, stops = [] } = data;
    const style = typeof data.style === "string" ? STYLES[data.style] : data.style;
    if (data.style && !style) throw new Error(`df.clip: there is no style "${data.style}": ${Object.keys(STYLES).join(", ")}`);
    for (const name of [...Object.keys(tracks), ...Object.keys(lag)]) if (!joints[name] && name !== "Root") throw new Error(`df.clip: the rig has no "${name}"`);
    const total = length + stops.reduce((s, x) => s + x[1], 0);
    const clock = (t) => { // real time to clip time, with the hit stops taken out
      for (const [at, long] of stops) { if (t <= at) break; t = t < at + long ? at : t - long; }
      return t;
    };
    const raw = (name, t) => {
      const one = { turn: [0, 0, 0], at: [0, 0, 0], scale: [1, 1, 1] };
      for (const [kind, keys] of Object.entries(tracks[name] ?? {})) one[kind] = track(keys, t, length, loop);
      return one;
    };
    const names = Object.keys(tracks).filter((n) => n !== "Root"), full = style?.alive ? [...new Set([...names, ...Object.keys(BREATH).filter((n) => joints[n])])] : names;
    const done = style ? worked(raw, full, joints, style, length, loop) : null;
    const at = (time) => {
      let real = loop ? ((time % total) + total) % total : Math.max(0, Math.min(total, time));
      const now = style?.step ? Math.floor(clock(real) * style.step + 1e-6) / style.step : clock(real), out = {};
      const when = (name) => { const t = now - (lag[name] ?? 0); return loop ? ((t % length) + length) % length : Math.max(0, t); };
      for (const name of done ? full : names) out[name] = done ? done.at(name, Math.min(length, when(name))) : raw(name, when(name));
      if (tracks.Root) out.Root = raw("Root", now);
      if (style?.stretch) { // about the floor under the hips
        const s = done.shape(Math.min(length, now)), hips = out.LowerTorso?.at ?? [0, 0, 0];
        out.Root = { turn: [0, 0, 0], at: [0, 0, 0], ...out.Root, scale: [s ** -0.5, s, s ** -0.5], pivot: [hips[0], Math.max(0, hips[1]), hips[2]] };
      }
      const waist = out.LowerTorso ?? { turn: [0, 0, 0], at: [0, 0, 0] }, body = turned(waist.turn);
      for (const [side, keys] of Object.entries(feet)) { // two bones that reach for a place
        const [hip, knee, ankle] = ["UpperLeg", "LowerLeg", "Foot"].map((n) => joints[side + n][1]), rest = joints.LowerTorso[1];
        const [place, spin] = [track(keys.map((k) => [k[0], k[1], k[3]]), when(side + "Foot"), length, loop), track(keys.map((k) => [k[0], k[2] ?? [0, 0, 0], k[3]]), when(side + "Foot"), length, loop)];
        const foot = turned(spin), start = add(add(rest, waist.at), mul(body, add(hip, rest, -1)));
        const goal = add(place, mul(foot, [0, ankle[1], 0]));
        const l1 = Math.hypot(...add(hip, knee, -1)), l2 = Math.hypot(...add(knee, ankle, -1));
        let way = mul(back(body), add(goal, start, -1)), far = Math.hypot(...way);
        far = Math.min(far, (l1 + l2) * 0.9995); way = unit(way);
        const pole = mul(back(body), mul(foot, [side === "Left" ? -0.12 : 0.12, 0, -1])), axis = unit(cross(way, pole)), bend = cross(axis, way);
        const lean = Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + far * far - l2 * l2) / (2 * l1 * far))));
        const thigh = add(way.map((v) => v * Math.cos(lean)), bend, Math.sin(lean)), shin = unit(add(way.map((v) => v * far), thigh, -l1));
        const frame = (down) => { const y = down.map((v) => -v); return [axis, y, cross(axis, y)]; };
        const [upper, lower] = [frame(thigh), frame(shin)];
        for (const [name, m] of [["UpperLeg", upper], ["LowerLeg", times(back(upper), lower)], ["Foot", times(back(times(body, lower)), foot)]]) out[side + name] = { turn: angles(m), at: [0, 0, 0], scale: [1, 1, 1] };
      }
      return out;
    };
    return { length: total, loop, at, events: (data.events ?? []).map(([t, name]) => [t + stops.filter((s) => s[0] < t).reduce((sum, s) => sum + s[1], 0), name]) };
  };

  // Things of a stage as a rig: joints {name: [parent, place of the joint]}, things {name: thing}.
  const rig = (things, joints = R15, loose = {}) => {
    const all = {}, weights = {};
    for (const [name, [parent, pivot]] of Object.entries(joints)) all[name] = things[name] ?? { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, pivot, parent: null };
    // root: where the scene puts it; `whole`: what a clip does with all of it (track Root)
    const root = { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, parent: null }, whole = { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, parent: root };
    for (const [name, [parent, pivot]] of Object.entries(joints)) Object.assign(all[name], { pivot, parent: parent ? all[parent] : whole });
    // With the time as well, loose joints (hair, cloth, a tail) swing behind what they hang on.
    const pose = (state, time = null) => {
      for (const name of Object.keys(joints)) Object.assign(all[name], state[name] ?? { turn: [0, 0, 0], at: [0, 0, 0], scale: 1 });
      Object.assign(whole, { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, pivot: [0, 0, 0] }, state.Root);
      if (time !== null) swing(time);
    };
    const facing = (name) => { let m = turned([0, 0, 0]); for (let t = name ? all[name] : whole; t; t = t.parent) m = times(turned(t.turn), m); return m; };
    // A loose joint is a weight on a spring at the end of its bone: `stiff` pulls it back to its
    // place, `drag` stops it, `fall` pulls it down. Frames may come in any order; a jump or a
    // step back starts from rest.
    let before = null;
    const swing = (time) => {
      const long = before === null ? 0 : time - before, fresh = long <= 0 || long > 0.25, steps = Math.max(1, Math.ceil(long * 240));
      for (const [name, { stiff = 120, drag = 9, fall = 0, long: reach = 0.6 }] of Object.entries(loose)) {
        const [parent, pivot, way] = joints[name], hang = facing(parent);
        const from = point(parent, pivot), goal = add(from, mul(hang, unit(way)), reach);
        const w = (weights[name] ??= { at: goal, fast: [0, 0, 0], goal });
        if (fresh) Object.assign(w, { at: goal, fast: [0, 0, 0] });
        else for (let i = 1, dt = long / steps; i <= steps; i++) {
          const now = add(w.goal, add(goal, w.goal, -1), i / steps);
          w.fast = w.fast.map((v, k) => (v + ((now[k] - w.at[k]) * stiff - (k === 1 ? fall : 0)) * dt) / (1 + drag * dt));
          w.at = add(w.at, w.fast, dt);
        }
        w.goal = goal;
        const a = unit(way), b = unit(mul(back(hang), add(w.at, from, -1))), axis = cross(a, b), cos = a.reduce((sum, v, i) => sum + v * b[i], 0), k = 1 / Math.max(1 + cos, 0.05);
        const [x, y, z] = axis, over = [[0, z, -y], [-z, 0, x], [y, -x, 0]]; // the turn that takes a to b
        const m = over.map((column, c) => column.map((v, r) => v + axis[r] * axis[c] * k + (r === c ? cos : 0)));
        all[name].turn = angles(m);
      }
      before = time;
    };
    // Where a point given at rest (the tip of a sword in the hand) is now: for trails.
    const point = (name, p) => {
      for (let t = all[name]; t; t = t.parent) {
        const pivot = t.pivot ?? [0, 0, 0], s = Array.isArray(t.scale) ? t.scale : [t.scale, t.scale, t.scale];
        p = add(add(mul(turned(t.turn), add(p, pivot, -1).map((v, i) => v * s[i])), pivot), t.at);
      }
      return p;
    };
    return { root, joints: all, pose, point };
  };

  // A figure to try a clip on: a fighter in the anime ink style with the joints of R15, 5.6 studs
  // tall, looking along -z; its skin bends, hair and coat swing (give `pose` the time), and
  // `face("shout")` changes its face: calm, shout, hurt, blink. `folder`: another model that was saved
  // with shapes.save (figure.obj) and shapes.rig (figure.json).
  // `tone`: a filter over its colours, for a rival: "hue-rotate(200deg) brightness(.7)".
  const figure = async (stage, { folder = `/${location.pathname.split("/")[1]}/devflow/figure/`, tone, ...given } = {}) => {
    const toned = async (file) => {
      const from = new Image(); from.src = file; await from.decode();
      const to = Object.assign(document.createElement("canvas"), { width: from.width, height: from.height }), g = to.getContext("2d"); g.filter = tone; g.drawImage(from, 0, 0); return to;
    };
    if (tone) given = { map: await toned(`${folder}figure.png`), ...given };
    const data = await (await fetch(`${folder}figure.json`)).json();
    const one = rig({}, data.joints, data.loose), bones = Object.keys(data.joints).map((n) => one.joints[n]);
    one.skin = await stage.load(`${folder}figure.obj`, { flat: 0.6, skin: data.skin, bones, ...given });
    const faces = Object.fromEntries(await Promise.all((data.faces ?? []).map(async (n) => [n, await stage.picture(tone ? await toned(`${folder}${n}.png`) : `${folder}${n}.png`)])));
    const heads = one.skin.pieces.filter((p) => p.name === "Head");
    one.face = (name) => { if (!faces[name]) throw new Error(`df.figure: there is no face "${name}"`); for (const p of heads) p.map = faces[name]; };
    return one;
  };
  // The trail of a swing: the band that a line on a joint (base to tip, places at rest) sweeps
  // from one moment to another. Gives back what to call in every frame with the time.
  const trail = async (stage, one, moves, { joint, base, tip, from, to, keep = 0.12, steps = 18, ...look }) => {
    const rows = Array.from({ length: steps + 1 }, (_, i) => { one.pose(moves.at(from + ((to - from) * i) / steps)); return [one.point(joint, base), one.point(joint, tip)]; });
    const bits = [];
    for (let i = 0; i < steps; i++) {
      const lines = [...rows[i], ...rows[i + 1]].map((p) => `v ${p.join(" ")}`).concat([i, i + 1].flatMap((k) => [`vt ${k / steps} 0`, `vt ${k / steps} 1`]), "f 1/1 2/2 4/4 3/3");
      const url = URL.createObjectURL(new Blob([lines.join("\n")]));
      bits.push(await stage.effect(url, { power: 2.4, ends: [0.3, 0], visible: false, ...look }));
      URL.revokeObjectURL(url);
    }
    return (t) => bits.forEach((bit, i) => { const age = t - (from + ((to - from) * (i + 1)) / steps); bit.visible = age >= 0 && age < keep; bit.alpha = (1 - age / keep) ** 1.4; });
  };
  // A cut as anime draws it: not the way of the wrist, but one clean arc about the fighter, painted
  // by df.band. The arc lies flat about `at` and is laid over with `turn`; it runs from right to
  // left (`back`: the other way). from: the second it starts, long: how fast it is drawn, keep: how
  // long it stays. Gives back show(time).
  const arc = async (stage, { from = 0, long = 0.12, keep = 0.3, radius = 3.4, wide = 1.7, sweep = 230, lift = 0.6, bow = 0.22, back = false, style = "water", seed = 3, power = 1, ...look }) => {
    const n = 48, lines = [], canvas = Object.assign(document.createElement("canvas"), { width: 2048, height: Math.round(Math.min(640, (2048 * wide) / (radius * sweep * (Math.PI / 180)))) });
    for (let i = 0; i <= n; i++) for (const [v, r, y] of [[0, radius - wide, 0], [0.5, radius - wide / 2, bow * wide], [1, radius, 0]]) {
      const a = (sweep * (i / n - 0.5) * Math.PI) / 180 * (back ? -1 : 1);
      lines.push(`v ${Math.sin(a) * r} ${y + lift * (i / n - 0.5)} ${-Math.cos(a) * r}`, `vt ${i / n} ${v}`);
    }
    for (let i = 0; i < n; i++) for (const k of [1, 2]) { const q = [3 * i + k, 3 * i + k + 1, 3 * i + k + 4, 3 * i + k + 3]; lines.push(`f ${q.map((c) => `${c}/${c}`).join(" ")}`); }
    df.band(canvas, 0, { style }); const url = URL.createObjectURL(new Blob([lines.join("\n")])), part = await stage.effect(url, { map: canvas, drawn: true, added: 0, power, visible: false, ...look }); URL.revokeObjectURL(url);
    return (t) => {
      const age = t - from, end = Math.max(0, (age - long) / keep); part.visible = age > 0 && end < 1; if (!part.visible) return;
      df.band(canvas, Math.floor(t * 24) / 24, { style, seed, from: 0.7 * end ** 1.6, to: 0.12 + 0.88 * Math.min(1, age / long) ** 0.8, thin: end ** 2 }); part.renew();
    };
  };
  // The camera of a scene as a list of shots, one after the other:
  // { long: 1.4, eye, look, angle, roll, shake, sway, ...anything for stage.draw }. eye, look, roll,
  // angle: a value, keys [[time in the shot, value, word], ...], a function of the time of the
  // scene (`late` seconds behind it, for weight), or a place on an actor: { of: "hero", joint:
  // "Head", off: [x, y, z] }, with actors: {hero: figure}. `sway` is the hand that holds the
  // camera, `shake` a number or keys. Words as in a clip: in, out, inout, linear, snap.
  // Gives back at(time): what to draw with, the number of the shot and the time in it.
  const shots = (list, actors = {}) => {
    let sum = 0;
    const starts = list.map((s) => { if (!(s.long > 0)) throw new Error("df.shots: every shot needs `long` seconds"); return (sum += s.long) - s.long; });
    const list3 = (v) => (Array.isArray(v) ? v : [v, v, v]), keyed = (v) => Array.isArray(v) && Array.isArray(v[0]);
    const value = (v, t, time, late) => {
      if (v?.of) { const who = actors[v.of]; if (!who) throw new Error(`df.shots: there is no actor "${v.of}"`); return add(who.point(v.joint, who.joints[v.joint].pivot), v.off ?? [0, 0, 0]); }
      if (typeof v === "function") { // the mean of where it was: calm, and a little behind
        if (!late) return v(time);
        const some = Array.from({ length: 7 }, (_, i) => list3(v(Math.max(0, time - (late * i) / 3))));
        return some[0].map((_, k) => some.reduce((a, s, i) => a + s[k] * (7 - i), 0) / 28);
      }
      return keyed(v) ? track(v.map(([a, b, c]) => [a, list3(b), c]), t, 1, false) : v;
    };
    const wave = (t, seed) => Math.sin(t * 1.13 + seed) * 0.5 + Math.sin(t * 2.41 + seed * 2.3) * 0.3 + Math.sin(t * 4.7 + seed * 5.1) * 0.12;
    return { length: sum, starts, at: (time) => {
      const now = Math.max(0, Math.min(sum - 1e-6, time)), i = starts.findLastIndex((s) => s <= now), { long, eye, look, angle = 40, roll = 0, shake = 0, sway = 0, late = 0, ...more } = list[i], t = now - starts[i];
      const single = (v) => { const got = value(v, t, now, 0); return Array.isArray(got) ? got[0] : got; };
      const from = list3(value(eye, t, now, late)), to = list3(value(look, t, now, late)), far = Math.hypot(...add(to, from, -1)) * 0.012 * sway;
      return { ...more, eye: from.map((v, k) => v + wave(now, k * 3 + 1) * far), middle: to.map((v, k) => v + wave(now * 0.8, k * 3 + 11) * far), angle: single(angle), roll: single(roll) + wave(now, 21) * sway * 0.5, shake: single(shake), shot: i, t };
    } };
  };
  // A whole scene as data, the format that Director.luau plays in Roblox:
  // { shots: [...], actors: { hero: { at: [keys], turn: [keys], plays: [[time, "clip", speed]],
  //   faces: [[time, "shout"]] } }, cues: [[time, "name"]] }. figures: {hero: df.figure(...)},
  // clips: {name: df.clip(...)}. Gives back at(time): it poses everybody, then says what to draw with.
  const scene = (data, figures, clips) => {
    const camera = shots(data.shots, figures), since = (list = [], t) => list.findLast((one) => one[0] <= t);
    for (const [who, { plays }] of Object.entries(data.actors)) { if (!figures[who]) throw new Error(`df.scene: there is no actor "${who}"`); for (const [, name] of plays) if (!clips[name]) throw new Error(`df.scene: there is no clip "${name}"`); }
    return { length: camera.length, starts: camera.starts, cues: data.cues ?? [], at: (time) => {
      for (const [who, { at = [[0, [0, 0, 0]]], turn = [[0, [0, 0, 0]]], plays, faces }] of Object.entries(data.actors)) {
        const one = figures[who], [from, name, speed = 1] = since(plays, time) ?? plays[0], old = plays[plays.findIndex((p) => p[0] === from) - 1], state = clips[name].at(Math.max(0, time - from) * speed), mixed = (time - from) / 0.14;
        if (old && mixed < 1) { // from the end of the last clip into this one
          const [start, was, pace = 1] = old, w = mixed * mixed * (3 - 2 * mixed), last = clips[was].at((time - start) * pace);
          for (const part of new Set([...Object.keys(last), ...Object.keys(state)])) {
            const a = last[part] ?? { turn: [0, 0, 0], at: [0, 0, 0] }, b = state[part] ?? { turn: [0, 0, 0], at: [0, 0, 0], scale: [1, 1, 1] }, q = quat(a.turn), to = near(quat(b.turn), q);
            state[part] = { ...b, turn: angles(matrix(unit(q.map((v, k) => v + (to[k] - v) * w)))), at: a.at.map((v, k) => v + (b.at[k] - v) * w) };
          }
        }
        one.root.at = track(at, time, 1, false); one.root.turn = track(turn, time, 1, false); one.pose(state, time);
        if (one.face) one.face((since(faces, time) ?? [0, "calm"])[1]);
      }
      return camera.at(time);
    } };
  };
  Object.assign(df, { clip, rig, figure, trail, arc, shots, scene, R15, STYLES });
})();
