// node run.mjs LUAU_WEB MODULE... SCRIPT < json: runs a script with the modules beside the
// stand-in of Roblox. The script gets `need(name)`, `input` (text) and gives back a text.
import { readFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [, , runtime, ...files] = process.argv;
const { LuauState } = await import(pathToFileURL(runtime).href);
const text = (path) => readFileSync(path, "utf8");
const here = dirname(fileURLToPath(import.meta.url));
const script = files.pop();
const quote = (source) => `[====[\n${source}]====]`;
// One chunk: every module is a function of its own, with Roblox's names as locals around it.
const chunk = `
local roblox = (function() ${text(join(here, "roblox.luau"))} end)()
local json = (function() ${text(join(here, "json.luau"))} end)()
local Vector3, Vector2, CFrame, Color3, Enum, Instance, Random = roblox.Vector3, roblox.Vector2, roblox.CFrame, roblox.Color3, roblox.Enum, roblox.Instance, roblox.Random
local NumberRange, NumberSequence, NumberSequenceKeypoint, ColorSequence, ColorSequenceKeypoint, UDim2 = roblox.NumberRange, roblox.NumberSequence, roblox.NumberSequenceKeypoint, roblox.ColorSequence, roblox.ColorSequenceKeypoint, roblox.UDim2
local game, workspace, task, typeof = roblox.game, roblox.workspace, roblox.task, roblox.typeof
rawset(game:GetService("HttpService"), "JSONDecode", function(_, s) return json.decode(s) end)
rawset(game:GetService("HttpService"), "JSONEncode", function(_, s) return json.encode(s) end)
local modules = {}
local script, require = { Parent = modules }, function(module) return module end
local function need(name) return modules[name] end
${files.map((f) => `modules[${JSON.stringify(basename(f, ".luau"))}] = (function() ${text(f).replace(/^--!strict/, "")} end)()`).join("\n")}
local input = ${quote(process.stdin.isTTY ? "" : readFileSync(0, "utf8"))}
return (function() ${text(script)} end)()`;
const state = await LuauState.createAsync({});
try {
  const [out] = [await state.loadstring(chunk, "check", true)()].flat();
  process.stdout.write(String(out));
} catch (error) {
  const line = Number(/\]:(\d+):/.exec(error.message)?.[1]);
  console.error(`${error.message}\n  ${chunk.split("\n")[line - 1] ?? ""}`);
  process.exitCode = 1;
}
