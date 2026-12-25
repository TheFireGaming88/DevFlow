// node scene.mjs LUAU_WEB: the example cutscene, played by Director.luau.
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const kit = `${root}src/devflow/repertoire/library/clip-player/`;
globalThis.window = { df: {} };
(0, eval)(readFileSync(`${root}src/devflow/media/motion.js`, "utf8"));
const joints = Object.fromEntries(Object.entries(globalThis.window.df.R15).map(([k, [p, v]]) => [k, [p ?? "HumanoidRootPart", v]]));
const clips = Object.fromEntries(readdirSync(`${kit}clips`).map((f) => [f.replace(".json", ""), readFileSync(`${kit}clips/${f}`, "utf8")]));
const scene = readFileSync(`${kit}scenes/clash.json`, "utf8");
const run = [`${root}tests/luau/run.mjs`, process.argv[2], `${kit}ClipPlayer.luau`, `${kit}Director.luau`, `${root}tests/luau/director.luau`];
process.stdout.write(execFileSync("node", run, { input: JSON.stringify({ joints, clips, scene }), maxBuffer: 1e9 }));
