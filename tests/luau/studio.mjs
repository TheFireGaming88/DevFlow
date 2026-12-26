// node studio.mjs LUAU_WEB: a stand-in for Roblox Studio's MCP server on stdio. Its
// execute_luau really runs the code, in one Luau state that lives as long as the server.
// STUDIO_LONGEST: code with more letters is refused. STUDIO_OPEN=0: no place is open.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";

const { LuauState } = await import(pathToFileURL(process.argv[2]).href);
const here = dirname(fileURLToPath(import.meta.url));
const text = (name) => readFileSync(join(here, name), "utf8");
const longest = Number(process.env.STUDIO_LONGEST || Infinity);
const state = await LuauState.createAsync({});
const [kept] = [await state.loadstring(`
local roblox = (function() ${text("roblox.luau")} end)()
local json = (function() ${text("json.luau")} end)()
rawset(roblox.game:GetService("HttpService"), "JSONEncode", function(_, v) return json.encode(v) end)
return { roblox = roblox, studio = (function() ${text("assets.luau")} end)()(roblox) }`, "studio", true)()].flat();
const names = ["Vector3", "Vector2", "CFrame", "Color3", "Enum", "Instance", "game", "workspace", "task", "typeof", "OverlapParams"];
const run = async (code) => {
  const chunk = `local kept = ...
local ${names.join(", ")} = ${names.map((n) => `kept.roblox.${n}`).join(", ")}
local Content, studio = kept.studio.Content, kept.studio
return (function() ${code} end)()`;
  return String([await state.loadstring(chunk, "=execute_luau", true)(kept)].flat()[0]);
};
const tools = ["list_roblox_studios", "execute_luau", "get_studio_state"].map((name) => ({ name, inputSchema: { type: "object" } }));
const say = (value, isError = false) => ({ content: [{ type: "text", text: value }], isError });
const answer = async (method, params) => {
  if (method === "initialize") return { protocolVersion: params.protocolVersion, capabilities: { tools: {} }, serverInfo: { name: "stand-in", version: "1" } };
  if (method === "tools/list") return { tools };
  if (method !== "tools/call") return {};
  const { name, arguments: given } = params;
  if (name === "list_roblox_studios") return say(JSON.stringify(process.env.STUDIO_OPEN === "0" ? [] : [{ studio_id: "s-1", name: "Dino Mine" }]));
  if (given.studio_id !== "s-1" || given.datamodel_type !== "Edit") return say("Studio not found", true);
  if (given.code.length > longest) return say("the request is too large", true);
  try { return say(`Result:\n${await run(given.code)}`); } catch (error) { return say(String(error.message), true); }
};
createInterface({ input: process.stdin }).on("line", async (line) => {
  const { id, method, params } = JSON.parse(line);
  if (id !== undefined) process.stdout.write(`${JSON.stringify({ jsonrpc: "2.0", id, result: await answer(method, params || {}) })}\n`);
});
