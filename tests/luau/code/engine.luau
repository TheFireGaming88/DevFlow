-- A small stand-in for Roblox with a clock of its own, for the tests of the code modules:
-- minutes pass at once. It behaves like the engine where the modules rely on it: threads,
-- signals, remotes, players who come and go, a server that closes.
local luau = require("@lune/luau")
local roblox = require("@lune/roblox")
local fs = require("@lune/fs")

local World = {}

-- Reads the modules, once and before the tests: reading a file waits in Lune's own way, which
-- the threads of a world do not know.
local sources: { [string]: string } = {}
function World.read(library: string)
	for _, folder in fs.readDir(library) do
		if fs.isDir(`{library}/{folder}`) then
			for _, file in fs.readDir(`{library}/{folder}`) do
				local name = string.match(file, "^(.+)%.luau$")
				if name then
					sources[`{folder}/{name}`] = fs.readFile(`{library}/{folder}/{file}`)
				end
			end
		end
	end
end

function World.new()
	local world = { now = 0, warnings = {}, errors = {}, isServer = true }
	local waiting = {} -- { at, order, thread, arguments }
	local order = 0

	-- --- threads and time --------------------------------------------------------------

	local task = {}
	local function resume(thread, ...)
		local ok, problem = coroutine.resume(thread, ...)
		if not ok then
			table.insert(world.errors, debug.traceback(thread, tostring(problem)))
		end
	end
	local function threadOf(work)
		return if type(work) == "function" then coroutine.create(work) else work
	end
	function task.spawn(work, ...)
		local thread = threadOf(work)
		assert(coroutine.status(thread) == "suspended", "cannot spawn non-suspended coroutine")
		resume(thread, ...)
		return thread
	end
	function task.delay(seconds, work, ...)
		local thread = threadOf(work)
		order += 1
		table.insert(waiting, {
			at = world.now + math.max(seconds or 0, 1 / 60),
			order = order,
			thread = thread,
			arguments = table.pack(...),
		})
		return thread
	end
	function task.defer(work, ...)
		return task.delay(0, work, ...)
	end
	function task.wait(seconds)
		local began = world.now
		task.delay(seconds or 0, coroutine.running())
		coroutine.yield()
		return world.now - began
	end
	function task.cancel(thread)
		coroutine.close(thread) -- an error for a thread that runs, as in the engine
		for index = #waiting, 1, -1 do
			if waiting[index].thread == thread then
				table.remove(waiting, index)
			end
		end
	end

	-- Lets time pass; whoever waits is woken in the right order.
	function world.pass(seconds: number)
		local goal = world.now + seconds
		while true do
			local nextOne
			for _, one in waiting do
				if one.at <= goal then
					if
						not nextOne
						or one.at < nextOne.at
						or (one.at == nextOne.at and one.order < nextOne.order)
					then
						nextOne = one
					end
				end
			end
			if not nextOne then
				break
			end
			table.remove(waiting, table.find(waiting, nextOne))
			world.now = math.max(world.now, nextOne.at)
			resume(nextOne.thread, table.unpack(nextOne.arguments, 1, nextOne.arguments.n))
		end
		world.now = goal
	end

	-- --- signals and instances ----------------------------------------------------------

	local function signal()
		local self = { count = 0 }
		local handlers = {}
		function self:Connect(handler)
			local connection = { _kind = "RBXScriptConnection", Connected = true }
			self.count += 1
			function connection.Disconnect()
				if connection.Connected then
					connection.Connected = false
					self.count -= 1
					table.remove(handlers, table.find(handlers, connection))
				end
			end
			connection._handler = handler
			table.insert(handlers, connection)
			return connection
		end
		function self:Once(handler)
			local connection
			connection = self:Connect(function(...)
				connection.Disconnect()
				handler(...)
			end)
			return connection
		end
		function self:Fire(...)
			for _, connection in table.clone(handlers) do
				task.spawn(connection._handler, ...)
			end
		end
		return self
	end
	world.signal = signal

	local methods = {}
	local function instance(class: string, more: { [string]: any }?)
		local values = {
			_kind = "Instance",
			ClassName = class,
			Name = class,
			_children = {},
			_attributes = {},
			Destroying = signal(),
		}
		for key, value in more or {} do
			values[key] = value
		end
		return setmetatable({}, {
			__index = function(_, key)
				local value = values[key]
				if value ~= nil then
					return value
				elseif methods[key] then
					return methods[key]
				end
				for _, child in values._children do
					if child.Name == key then
						return child
					end
				end
				return nil
			end,
			__newindex = function(self, key, value)
				if key == "Parent" then
					assert(not values._gone, "The Parent property is locked")
					if values.Parent then
						local siblings = values.Parent._children
						table.remove(siblings, table.find(siblings, self))
					end
					if value then
						table.insert(value._children, self)
					end
				end
				values[key] = value
			end,
			__tostring = function()
				return values.Name
			end,
		})
	end
	world.instance = instance
	function methods:IsA(class)
		return class == self.ClassName or class == "Instance"
	end
	function methods:GetChildren()
		return table.clone(self._children)
	end
	function methods:GetDescendants()
		local all = {}
		for _, child in self._children do
			table.insert(all, child)
			table.move(child:GetDescendants(), 1, 1e4, #all + 1, all)
		end
		return all
	end
	function methods:FindFirstChild(name)
		for _, child in self._children do
			if child.Name == name then
				return child
			end
		end
		return nil
	end
	function methods:WaitForChild(name, patience)
		local began = world.now
		while not self:FindFirstChild(name) and world.now - began < (patience or 1e9) do
			task.wait()
		end
		return self:FindFirstChild(name)
	end
	function methods:IsDescendantOf(other)
		local parent = self.Parent
		while parent and parent ~= other do
			parent = parent.Parent
		end
		return parent ~= nil
	end
	function methods:GetAttribute(name)
		return self._attributes[name]
	end
	function methods:SetAttribute(name, value)
		self._attributes[name] = value
	end
	function methods:Clone()
		local more = {}
		for _, key in { "Name", "Lifetime", "TimeScale" } do
			more[key] = self[key]
		end
		local new = instance(self.ClassName, more)
		for name, value in self._attributes do
			new:SetAttribute(name, value)
		end
		for _, child in self._children do
			child:Clone().Parent = new
		end
		return new
	end
	function methods:PivotTo(at)
		self.Pivot = at
	end
	function methods:Emit(count)
		self.Emitted = (self.Emitted or 0) + count
	end
	function methods:Clear()
		self.Emitted = 0
	end
	function methods:Destroy()
		if self._gone then
			return
		end
		self.Destroying:Fire()
		self.Parent = nil
		self._gone = true
	end

	-- --- services -----------------------------------------------------------------------

	local Players = instance("Players", { PlayerAdded = signal(), PlayerRemoving = signal() })
	function methods:GetPlayers()
		return self:GetChildren()
	end
	function methods:Kick(message)
		self.Kicked = message
		world.leave(self)
	end
	function world.join(userId: number)
		local player = instance("Player", { UserId = userId, Name = `P{userId}` })
		player.Parent = Players
		Players.PlayerAdded:Fire(player)
		return player
	end
	function world.leave(player)
		if player.Parent then
			Players.PlayerRemoving:Fire(player)
			player.Parent = nil
		end
	end

	local closing = {}
	local runService = instance("RunService", { Heartbeat = signal() })
	function methods:IsServer()
		return world.isServer
	end
	local http = instance("HttpService")
	local ids = 0
	function methods:GenerateGUID()
		ids += 1
		return `visit-{ids}-{tostring(http)}-{tostring(world)}`
	end
	local dataStores = instance("DataStoreService")
	function methods:GetDataStore()
		return world.dataStore
	end
	local game = instance("DataModel")
	for _, service in
		{
			Players,
			runService,
			http,
			dataStores,
			instance("ReplicatedStorage"),
			instance("Workspace"),
		}
	do
		service.Name = service.ClassName
		service.Parent = game
	end
	function methods:GetService(name)
		return assert(self:FindFirstChild(name), name)
	end
	function methods:BindToClose(work)
		table.insert(closing, work)
	end
	world.game = game
	world.players = Players
	world.heartbeat = runService.Heartbeat
	-- All functions at once, everybody leaves, 30 seconds and not one more.
	function world.close()
		local open = #closing
		for _, work in closing do
			task.spawn(function()
				work()
				open -= 1
			end)
		end
		for _, player in Players:GetChildren() do
			world.leave(player)
		end
		local began = world.now
		while open > 0 and world.now - began < 30 do
			world.pass(0.1)
		end
		world.closedAfter = world.now - began
		table.clear(waiting)
	end

	-- --- remotes: a client is a player who sends ------------------------------------------

	local function made(class)
		local new = instance(class)
		if class == "RemoteEvent" or class == "UnreliableRemoteEvent" then
			new.OnServerEvent = signal()
			new.OnClientEvent = signal()
		end
		return new
	end
	function methods:FireServer(...)
		self.OnServerEvent:Fire(world.localPlayer, ...)
	end
	function methods:FireClient(_, ...)
		self.OnClientEvent:Fire(...)
	end
	function methods:FireAllClients(...)
		self.OnClientEvent:Fire(...)
	end
	function methods:InvokeServer(...)
		return self.OnServerInvoke(world.localPlayer, ...)
	end

	-- --- what a module sees ----------------------------------------------------------------

	local generator = {}
	function generator.new(seed: number?)
		local state = (seed or 1) % 2147483647
		return {
			NextNumber = function()
				state = (state * 48271) % 2147483647 -- Lehmer: plain and even enough
				return state / 2147483647
			end,
		}
	end
	local environment
	environment = {
		task = task,
		game = game,
		Instance = { new = made },
		Random = generator,
		Vector3 = roblox.Vector3,
		CFrame = roblox.CFrame,
		os = setmetatable({
			clock = function()
				return world.now
			end,
			time = function()
				return 1_700_000_000 + math.floor(world.now)
			end,
		}, { __index = os }),
		typeof = function(value)
			local ok, kind = pcall(function()
				return value._kind
			end)
			return if ok and type(kind) == "string" then kind else typeof(value)
		end,
		warn = function(...)
			table.insert(world.warnings, table.concat({ ... }, " "))
		end,
		require = function(module)
			return module.Source()
		end,
	}
	world.task = task
	world.Random = generator

	-- A fresh copy of a module from the library, living in this world.
	function world.load(path: string)
		return luau.load(assert(sources[path], path), {
			debugName = path,
			environment = environment,
			injectGlobals = true,
		})()
	end
	return world
end

return World
