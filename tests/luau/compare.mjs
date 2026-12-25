// node compare.mjs LUAU_WEB: every clip of the library, played by ClipPlayer.luau and by
// motion.js, at twelve moments. Both must put every part at the same place.
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const kit = `${root}src/devflow/repertoire/library/clip-player/`;
globalThis.window = { df: {} };
(0, eval)(readFileSync(`${root}src/devflow/media/motion.js`, "utf8"));
const df = globalThis.window.df;
const clips = Object.fromEntries(readdirSync(`${kit}clips`).map((f) => [f.replace(".json", ""), readFileSync(`${kit}clips/${f}`, "utf8")]));
const joints = Object.fromEntries(Object.entries(df.R15).map(([k, [p, v]]) => [k, [p ?? "HumanoidRootPart", v]]));
const run = [`${root}tests/luau/run.mjs`, process.argv[2], `${kit}ClipPlayer.luau`, `${root}tests/luau/clips.luau`];
const played = JSON.parse(execFileSync("node", run, { input: JSON.stringify({ clips, joints }), maxBuffer: 1e9 }).toString());
const axes = (turn) => {
  const [ca, sa, cb, sb, cc, sc] = turn.flatMap((d) => [Math.cos((d * Math.PI) / 180), Math.sin((d * Math.PI) / 180)]);
  return [cb * cc, cb * sc, -sb, sa * sb * cc - ca * sc, sa * sb * sc + ca * cc, sa * cb];
};
let worst = 0, values = 0;
for (const [name, rows] of Object.entries(played)) {
  const clip = df.clip(JSON.parse(clips[name]));
  rows.forEach((row, i) => {
    const pose = clip.at(((clip.length * i) / 11) * (1 - 1e-9));
    for (const [part, given] of Object.entries(row))
      [...pose[part].at, ...axes(pose[part].turn)].forEach((v, k) => { values += 1; worst = Math.max(worst, Math.abs(v - given[k])); });
  });
}
process.stdout.write(JSON.stringify({ clips: Object.keys(played).length, values, worst }));
