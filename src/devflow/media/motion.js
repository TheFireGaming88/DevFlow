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

  // The joints of a Roblox R15 figure, 5.4 studs tall: parent, and where the joint lies at rest.
  const R15 = {
    LowerTorso: [null, [0, 2.2, 0]], UpperTorso: ["LowerTorso", [0, 2.45, 0]], Head: ["UpperTorso", [0, 4.05, 0]],
    ...Object.fromEntries([["Left", -1], ["Right", 1]].flatMap(([s, x]) => [
      [`${s}UpperArm`, ["UpperTorso", [x * 1.12, 3.72, 0]]], [`${s}LowerArm`, [`${s}UpperArm`, [x * 1.42, 2.95, 0]]], [`${s}Hand`, [`${s}LowerArm`, [x * 1.42, 2.18, 0]]],
      [`${s}UpperLeg`, ["LowerTorso", [x * 0.5, 2.1, 0]]], [`${s}LowerLeg`, [`${s}UpperLeg`, [x * 0.5, 1.18, 0]]], [`${s}Foot`, [`${s}LowerLeg`, [x * 0.5, 0.28, 0]]],
    ])),
  };

  // The clip at a time: for every joint its turn (degrees), shift and scale against its parent.
  const clip = (data, joints = R15) => {
    const { length, loop = false, tracks = {}, feet = {}, lag = {}, stops = [] } = data;
    for (const name of [...Object.keys(tracks), ...Object.keys(lag)]) if (!joints[name] && name !== "Root") throw new Error(`df.clip: the rig has no "${name}"`);
    const total = length + stops.reduce((s, x) => s + x[1], 0);
    const clock = (t) => { // real time to clip time, with the hit stops taken out
      for (const [at, long] of stops) { if (t <= at) break; t = t < at + long ? at : t - long; }
      return t;
    };
    const at = (time) => {
      let real = loop ? ((time % total) + total) % total : Math.max(0, Math.min(total, time));
      const now = clock(real), out = {};
      const when = (name) => { const t = now - (lag[name] ?? 0); return loop ? ((t % length) + length) % length : Math.max(0, t); };
      for (const [name, kinds] of Object.entries(tracks)) {
        out[name] = { turn: [0, 0, 0], at: [0, 0, 0], scale: [1, 1, 1] };
        for (const [kind, keys] of Object.entries(kinds)) out[name][kind] = track(keys, when(name), length, loop);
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
  const rig = (things, joints = R15) => {
    const all = {};
    for (const [name, [parent, pivot]] of Object.entries(joints)) all[name] = things[name] ?? { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, pivot, parent: null };
    const root = { at: [0, 0, 0], turn: [0, 0, 0], scale: 1, parent: null };
    for (const [name, [parent, pivot]] of Object.entries(joints)) Object.assign(all[name], { pivot, parent: parent ? all[parent] : root });
    const pose = (state) => {
      for (const name of Object.keys(joints)) Object.assign(all[name], state[name] ?? { turn: [0, 0, 0], at: [0, 0, 0], scale: 1 });
      if (state.Root) Object.assign(root, state.Root);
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

  // A figure to try a clip on: a hero with the joints of R15, 5.4 studs tall, looking along -z.
  const figure = async (stage, given = {}) => rig(await stage.parts(`/${location.pathname.split("/")[1]}/devflow/figure/figure.obj`, { flat: 0.55, ...given }));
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
  Object.assign(df, { clip, rig, figure, trail, R15 });
})();
