// node ui.mjs LUAU_WEB MODULE... SCRIPT < text: runs a script with the UiKit modules beside a
// strict stand-in of Roblox's interface classes. ui-api.json is cut out of Roblox's own API dump:
// a class, property, enum or type the engine does not have is an error here.
import { readFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const [, , runtime, ...files] = process.argv;
const { LuauState } = await import(pathToFileURL(runtime).href);
const here = dirname(fileURLToPath(import.meta.url));
const text = (path) => readFileSync(path, "utf8");
const own = (name) => `(function() ${text(join(here, name))} end)()`;
const quote = (source) => `[====[\n${source}]====]`;
const script = files.pop();
const chunk = `
local base = ${own("roblox.luau")}
local json = ${own("json.luau")}
local roblox = (function(base, api) ${text(join(here, "ui-roblox.luau"))} end)(base, json.decode(${quote(text(join(here, "ui-api.json")))}))
local Instance, Enum, UDim, UDim2, Vector2, Vector3, CFrame, Color3, Rect, Font, Random = roblox.Instance, roblox.Enum, roblox.UDim, roblox.UDim2, roblox.Vector2, base.Vector3, base.CFrame, base.Color3, roblox.Rect, roblox.Font, base.Random
local NumberSequence, NumberSequenceKeypoint, ColorSequence, ColorSequenceKeypoint = roblox.NumberSequence, roblox.NumberSequenceKeypoint, roblox.ColorSequence, roblox.ColorSequenceKeypoint
local warned = roblox.warned
local warn = function(...) table.insert(warned, tostring((...))) end
local game, workspace, typeof, os = roblox.game, roblox.workspace, roblox.typeof, roblox.os
local modules = {}
local here = setmetatable({}, { __index = function(self, key)
	if key == "Parent" then return self end
	if key == "FindFirstChild" then return function(_, name) return if modules[name] then name else nil end end
	return key
end })
local script = here
local function require(name) return modules[name] or error("no module " .. tostring(name)) end
${files.map((f) => `modules[${JSON.stringify(basename(f, ".luau"))}] = (function() ${text(f).replace(/^--!strict/, "")} end)()`).join("\n")}
local input = ${quote(process.stdin.isTTY ? "" : readFileSync(0, "utf8"))}
local ok, out = xpcall(function() ${text(script)} end, function(e) return tostring(e) .. "\\n" .. debug.traceback() end)
if not ok then error(out, 0) end
return out`;
const state = await LuauState.createAsync({});
try {
  const [out] = [await state.loadstring(chunk, "check", true)()].flat();
  process.stdout.write(String(out));
} catch (error) {
  const lines = chunk.split("\n"), at = [...error.message.matchAll(/\]:(\d+)/g)].slice(0, 7).map((m) => `  ${lines[m[1] - 1]?.trim()}`);
  console.error(`${error.message}\n${at.join("\n")}`);
  process.exitCode = 1;
}
