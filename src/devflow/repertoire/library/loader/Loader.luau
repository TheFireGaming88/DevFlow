--!strict
--[[
	Loader: starts the parts of a game in order, with one Script for the server and one, with
	RunContext Client, for the clients.

	-- ServerScriptService/Server/Main.server.luau
	local Loader = require(game.ReplicatedStorage.Shared.Loader)
	Loader.start(script.Parent.Services)

	-- ServerScriptService/Server/Services/Shop.luau, one ModuleScript for each service
	local Shop = { Needs = { "Data" } }
	function Shop.Init(self) end -- prepare: make tables, connect to signals of others
	function Shop.Start(self) end -- work: loops, first messages; may wait
	return Shop

	- All modules are required first, then every Init runs, one after the other and a service
	  after those it Needs, then every Start in a thread of its own.
	- A service that needs another one also requires it, as usual, and so keeps its types.
	  Needs only says who has to be ready first.
	- Whatever goes wrong names the service: an error, a name that is not there, two that need
	  each other, an Init that has not come back after ten seconds.
	- Only direct children count, so a service may keep modules of its own inside itself.
]]

export type Service = {
	Needs: { string }?,
	Init: ((self: any) -> ())?,
	Start: ((self: any) -> ())?,
}

local SLOW = 10 -- seconds

-- The names so that everybody comes after those they need; the same order every time.
local function inOrder(services: { [string]: any }): { string }
	local names = {}
	for name in services do
		table.insert(names, name)
	end
	table.sort(names)
	local order: { string } = {}
	local state: { [string]: "open" | "done" } = {}
	local function visit(name: string, path: string)
		if state[name] == "done" then
			return
		end
		assert(state[name] ~= "open", `services need each other in a circle: {path}`)
		state[name] = "open"
		for _, needed in services[name].Needs or {} do
			assert(services[needed], `{name} needs {needed}, which is no service here`)
			visit(needed, `{path} > {needed}`)
		end
		state[name] = "done"
		table.insert(order, name)
	end
	for _, name in names do
		visit(name, name)
	end
	return order
end

local function traced(problem: any): string
	return debug.traceback(tostring(problem))
end

local function timed(what: string, work: () -> ...any)
	local reminder = task.delay(SLOW, function()
		warn(`Loader: {what} has not come back after {SLOW} seconds`)
	end)
	local ok, problem = xpcall(work, traced)
	if coroutine.status(reminder) ~= "dead" then
		task.cancel(reminder)
	end
	if not ok then
		error(`{what} failed: {problem}`, 0)
	end
end

local Loader = {}

-- Starts every ModuleScript in the folder and gives the services back by name.
function Loader.start(folder: Instance): { [string]: Service }
	local services: { [string]: any } = {}
	for _, module in folder:GetChildren() do
		if module:IsA("ModuleScript") then
			assert(services[module.Name] == nil, `two services are called {module.Name}`)
			timed(`requiring {module.Name}`, function()
				local service = (require :: any)(module)
				assert(type(service) == "table", "a service must return a table")
				services[module.Name] = service
			end)
		end
	end
	local order = inOrder(services)
	for _, name in order do
		if services[name].Init then
			timed(`{name}.Init`, function()
				services[name]:Init()
			end)
		end
	end
	for _, name in order do
		if services[name].Start then
			task.spawn(function()
				local ok, problem = xpcall(services[name].Start, traced, services[name])
				if not ok then
					warn(`Loader: {name}.Start failed: {problem}`)
				end
			end)
		end
	end
	return services
end

return Loader
