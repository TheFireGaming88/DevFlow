// A game world of blocks to stand behind an interface, drawn with df.stage. Blocks:
// [x, y, z, width, height, depth, colour, turn?], y is the bottom. Studs are on every face.
const worldOf = async (canvas, blocks, options = {}, stud = 1) => {
  const urls = (text) => URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const paints = [...new Set(blocks.map((b) => b[6]))];
  const mtl = urls(paints.map((c, i) => { const n = parseInt(c.slice(1), 16); return `newmtl m${i}\nKd ${[n >> 16, (n >> 8) & 255, n & 255].map((v) => (v / 255).toFixed(4)).join(" ")}`; }).join("\n"));
  const lines = [`mtllib ${mtl}`]; let v = 1, u = 1;
  const FACES = [[[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], [[1, 0, 0], [0, 0, 0], [0, 1, 0], [1, 1, 0]], [[1, 0, 1], [1, 0, 0], [1, 1, 0], [1, 1, 1]], [[0, 0, 0], [0, 0, 1], [0, 1, 1], [0, 1, 0]], [[0, 1, 1], [1, 1, 1], [1, 1, 0], [0, 1, 0]], [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]]];
  paints.forEach((c, i) => {
    lines.push(`o p${i}`, `usemtl m${i}`);
    for (const [x, y, z, w, h, d, own, turn = 0] of blocks) {
      if (own !== c) continue;
      const [co, si] = [Math.cos((turn * Math.PI) / 180), Math.sin((turn * Math.PI) / 180)];
      FACES.forEach((face, k) => {
        for (const [a, b, e] of face) {
          const [px, pz] = [(a - 0.5) * w, (e - 0.5) * d], flat = k > 3 ? [px, pz] : k < 2 ? [px, b * h] : [pz, b * h];
          lines.push(`v ${(x + px * co + pz * si).toFixed(3)} ${(y + b * h).toFixed(3)} ${(z - px * si + pz * co).toFixed(3)}`, `vt ${(flat[0] / stud).toFixed(3)} ${(flat[1] / stud).toFixed(3)}`);
        }
        lines.push(`f ${[0, 1, 2, 3].map((j) => `${v + j}/${u + j}`).join(" ")}`); v += 4; u += 4;
      });
    }
  });
  const stage = await df.stage(canvas, { floor: false, ...options }), file = urls(lines.join("\n"));
  for (const [i, c] of paints.entries()) { // one picture for each colour: the stage takes the picture instead of the colour
    const map = Object.assign(document.createElement("canvas"), { width: 128, height: 128 }), g = map.getContext("2d");
    g.fillStyle = c; g.fillRect(0, 0, 128, 128);
    if (options.studs !== false) {
      g.lineWidth = 7; g.fillStyle = "#ffffff14"; g.fillRect(34, 34, 60, 60);
      g.strokeStyle = "#ffffff66"; g.beginPath(); g.moveTo(34, 94); g.lineTo(34, 34); g.lineTo(94, 34); g.stroke();
      g.strokeStyle = "#00001844"; g.beginPath(); g.moveTo(94, 36); g.lineTo(94, 94); g.lineTo(36, 94); g.stroke();
    }
    await stage.load(file, { map, only: `^p${i}$`, gloss: 0.12, soft: 0 });
  }
  return stage;
};
