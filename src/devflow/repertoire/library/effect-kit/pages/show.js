// What the pages of this folder share. `show(options, build)`: build gets the stage and gives
// back what to do in every frame.
const { span, clamp, ease } = df;
const sheet = (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h });
const tex = (kind, w = 512, h = 256, o = {}) => df.effect(sheet(w, h), kind, { repeat: 6, ...o });
// The same picture a quarter turned: what ran along the mesh now runs across it.
const across = (from) => {
  const to = sheet(from.height, from.width), g = to.getContext("2d");
  g.translate(to.width, 0); g.rotate(Math.PI / 2); g.drawImage(from, 0, 0);
  return to;
};
const FX = "../fx/";
const mesh = (stage, name, given) => stage.effect(`${FX}${name}.obj`, { visible: false, ...given });
const dice = (seed) => () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const mix = (a, b, p) => a.map((v, i) => v + (b[i] - v) * p);
// Pieces of one file (Rocks, Shards), each thrown by itself: `throws(i, next)` says how.
const pieces = async (stage, name, given, throws) => {
  const next = dice(7), all = Object.values(await stage.parts(`${FX}${name}.obj`, given)).map((thing, i) => ({ thing, ...throws(i, next) }));
  return (since) => all.forEach(({ thing, from, move = [0, 0, 0], spin = [0, 0, 0], size = 1, fall = 0, drag = 0, life = 9, late = 0, low = -99 }) => {
    const age = Math.max(0, since - late), slow = drag ? (1 - Math.exp(-drag * age)) / drag : age, end = clamp((age - life) / 0.35);
    thing.visible = since >= late && end < 1;
    thing.at = from.map((v, k) => v + move[k] * slow - (k === 1 ? 0.5 * fall * age * age : 0));
    if (thing.at[1] < low) thing.at[1] = low;
    thing.turn = spin.map((v) => v * (thing.at[1] === low ? 1 : slow));
    thing.scale = (Array.isArray(size) ? size : [size, size, size]).map((v) => v * (1 - end) + 1e-4);
  });
};
const pose = (tracks, feet) => df.clip({ length: 1, tracks: Object.fromEntries(Object.entries(tracks).map(([k, turn]) => [k, { turn: [[0, turn]] }])), feet }).at(0);
const show = (options, build) => {
  window.ready = (async () => {
    const stage = await df.stage(document.getElementById("c"), options);
    const bits = [];
    const add = (o) => { const b = stage.particles({ seed: bits.length + 1, ...o }); bits.push(b); return b; };
    const frame = await build(stage, add);
    df.play((t) => { for (const b of bits) b.time = t; frame(t); });
  })();
};
