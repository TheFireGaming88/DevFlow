--!strict
--[[
	Net: messages between server and client with types, checks and a limit for each player.

	-- ReplicatedStorage/Shared/Remotes.luau, the one list, required by both sides
	local Net = require(script.Parent.Net)
	return {
		Buy = Net.toServer("Buy", function(item, count)
			return Net.string(item, 40), Net.integer(count, 1, 99)
		end),
		Coins = Net.toClient("Coins") :: Net.ToClient<number>,
		Trade = Net.request("Trade", function(with)
			return Net.player(with)
		end) :: Net.Request<(Player), (string)>,
	}

	-- server
	Remotes.Buy:Handle(function(player, item, count) ... end)
	Remotes.Coins:Fire(player, 250)
	Remotes.Trade:Handle(function(player, with) return "asked" end)
	-- client
	Remotes.Buy:Fire("Sword", 1)
	Remotes.Coins:Connect(function(coins) ... end)
	local ok, answer = Remotes.Trade:Call(friend)

	- A client can send anything, at any rate. The function next to the name turns what came
	  into values that are checked, and only those reach the handler. It also gives the types.
	- It checks the form. Whether the player has the coins, stands near enough and owns the
	  item is for the handler to decide, with what the server knows.
	- What fails a check or comes too often is dropped. Net.OnReject, if you set it, is told.
	- The server makes the remotes, so it has to require the list when it starts.
	- There is no question from the server to a client: a client that never answers would hold
	  the server up. Send a message, and let the client send one back.
	- For what is out of date a moment later, such as aim: { unreliable = true } as limits, or
	  Net.toClient(name, true). It may get lost and must stay under 1,000 bytes.
]]

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

export type Limits = {
	rate: number?, -- how many a second in the long run, 10 if not given
	burst: number?, -- how many at once, twice the rate if not given
	unreliable: boolean?,
}
export type ToServer<T...> = {
	Fire: (self: ToServer<T...>, T...) -> (), -- client
	Handle: (self: ToServer<T...>, handler: (player: Player, T...) -> ()) -> (), -- server
}
export type ToClient<T...> = {
	Fire: (self: ToClient<T...>, player: Player, T...) -> (), -- server
	FireAll: (self: ToClient<T...>, T...) -> (), -- server
	Connect: (self: ToClient<T...>, handler: (T...) -> ()) -> RBXScriptConnection, -- client
}
export type Request<T..., R...> = {
	-- Client. The answer counts only when the first value is true.
	Call: (self: Request<T..., R...>, T...) -> (boolean, R...),
	Handle: (self: Request<T..., R...>, handler: (player: Player, T...) -> R...) -> (), -- server
}

local FOLDER = "NetRemotes" -- in ReplicatedStorage
local PATIENCE = 30 -- seconds a client waits for the server to make a remote

local Net = {
	-- (player, name of the remote, why) for every message that was dropped.
	OnReject = nil :: ((player: Player, name: string, why: string) -> ())?,
}

-- --- checks: each gives the value back with its type, or stops with the reason -----------

function Net.number(value: unknown, least: number, most: number): number
	assert(type(value) == "number", "not a number")
	assert(value >= least and value <= most, "number out of range") -- also false for NaN
	return value
end

function Net.integer(value: unknown, least: number, most: number): number
	local number = Net.number(value, least, most)
	assert(number % 1 == 0, "not a whole number")
	return number
end

function Net.boolean(value: unknown): boolean
	assert(type(value) == "boolean", "not a boolean")
	return value
end

function Net.string(value: unknown, longest: number): string
	assert(type(value) == "string", "not a string")
	assert(#value <= longest, "string too long") -- in bytes
	assert(utf8.len(value), "string is not UTF-8") -- a DataStore would refuse it
	return value
end

function Net.oneOf<T>(value: unknown, allowed: { T }): T
	for _, one in allowed do
		if one == value then
			return one
		end
	end
	error("not one of the allowed values", 0)
end

-- A place or a direction, no longer than `farthest`.
function Net.vector(value: unknown, farthest: number): Vector3
	assert(typeof(value) == "Vector3", "not a Vector3")
	assert(value.Magnitude <= farthest, "vector too long") -- also false for NaN
	return value
end

-- An instance of this class. Name `inside` when it must be in one place, such as a map.
function Net.instance(value: unknown, class: string, inside: Instance?): Instance
	assert(typeof(value) == "Instance", "not an instance")
	assert(value:IsA(class), "an instance of another class")
	assert(inside == nil or value:IsDescendantOf(inside), "an instance from another place")
	return value
end

function Net.player(value: unknown): Player
	return Net.instance(value, "Player", Players) :: Player
end

-- A list with at most `most` entries, each checked; what else is in the table stays out.
function Net.list<T>(value: unknown, most: number, check: (entry: unknown) -> T): { T }
	assert(type(value) == "table", "not a list")
	local given = value :: { unknown }
	assert(#given <= most, "list too long")
	local checked = {}
	for index = 1, #given do
		checked[index] = check(given[index])
	end
	return checked
end

function Net.optional<T>(value: unknown, check: (value: unknown) -> T): T?
	return if value == nil then nil else check(value)
end

-- --- the way there -------------------------------------------------------------------------

local names: { [string]: boolean } = {}

local function remote(class: string, name: string): any
	assert(not names[name], `there are two remotes called {name}`)
	names[name] = true
	if RunService:IsServer() then
		local folder = ReplicatedStorage:FindFirstChild(FOLDER)
		if not folder then
			folder = Instance.new("Folder")
			folder.Name = FOLDER
			folder.Parent = ReplicatedStorage
		end
		local made = Instance.new(class :: any)
		made.Name = name
		made.Parent = folder
		return made
	end
	local folder = ReplicatedStorage:WaitForChild(FOLDER, PATIENCE)
	local found = folder and folder:WaitForChild(name, PATIENCE)
	assert(found, `the server has not made the remote {name}: does it require the same list?`)
	return found
end

local function reject(player: Player, name: string, why: string)
	if Net.OnReject then
		task.spawn(Net.OnReject, player, name, why)
	end
end

-- A bucket for each player that fills with `rate` a second: who sends more finds it empty.
local function limiter(limits: Limits?): (player: Player) -> boolean
	local rate = limits and limits.rate or 10
	local burst = limits and limits.burst or math.max(1, rate * 2)
	local buckets: { [Player]: { left: number, at: number } } = {}
	Players.PlayerRemoving:Connect(function(player)
		buckets[player] = nil
	end)
	return function(player)
		local now = os.clock()
		local bucket = buckets[player]
		if not bucket then
			bucket = { left = burst, at = now }
			buckets[player] = bucket
		end
		bucket.left = math.min(burst, bucket.left + (now - bucket.at) * rate)
		bucket.at = now
		if bucket.left < 1 then
			return false
		end
		bucket.left -= 1
		return true
	end
end

local function begin(self: any)
	assert(RunService:IsServer(), "Handle belongs on the server")
	assert(not self._handled, `{self._name} has a handler already`)
	self._handled = true
	self._allowed = limiter(self._limits)
end

-- What the message really holds: true and the checked values, or false and the reason.
local function received(self: any, player: Player, ...: any): (boolean, ...any)
	if player.Parent == nil then
		return false, "gone" -- a new bucket for somebody who left would stay for ever
	end
	if not self._allowed(player) then
		reject(player, self._name, "too often")
		return false, "too often"
	end
	local result = table.pack(pcall(self._check, ...))
	if not result[1] then
		reject(player, self._name, tostring(result[2]))
		return false, "refused"
	end
	return table.unpack(result, 1, result.n)
end

local ToServerClass = {}
ToServerClass.__index = ToServerClass

function ToServerClass.Fire(self: any, ...: any)
	self._remote:FireServer(...)
end

function ToServerClass.Handle(self: any, handler: (player: Player, ...any) -> ())
	begin(self)
	local function pass(player: Player, ok: boolean, ...: any)
		if ok then
			handler(player, ...)
		end
	end
	self._remote.OnServerEvent:Connect(function(player: Player, ...: any)
		pass(player, received(self, player, ...))
	end)
end

local ToClientClass = {}
ToClientClass.__index = ToClientClass

function ToClientClass.Fire(self: any, player: Player, ...: any)
	self._remote:FireClient(player, ...)
end

function ToClientClass.FireAll(self: any, ...: any)
	self._remote:FireAllClients(...)
end

function ToClientClass.Connect(self: any, handler: (...any) -> ()): RBXScriptConnection
	return self._remote.OnClientEvent:Connect(handler)
end

local RequestClass = {}
RequestClass.__index = RequestClass

function RequestClass.Call(self: any, ...: any): (boolean, ...any)
	-- One pcall gives whether the server was reached, the first value whether it agreed.
	local answer = table.pack(pcall(self._remote.InvokeServer, self._remote, ...))
	if not answer[1] then
		return false, "no answer"
	end
	return table.unpack(answer, 2, answer.n)
end

function RequestClass.Handle(self: any, handler: (player: Player, ...any) -> ...any)
	begin(self)
	local function answer(player: Player, ok: boolean, ...: any): (boolean, ...any)
		if ok then
			return true, handler(player, ...)
		end
		return false, ...
	end
	self._remote.OnServerInvoke = function(player: Player, ...: any)
		return answer(player, received(self, player, ...))
	end
end

function Net.toServer<T...>(name: string, check: (...unknown) -> T..., limits: Limits?): ToServer<T...>
	local class = if limits and limits.unreliable then "UnreliableRemoteEvent" else "RemoteEvent"
	return setmetatable({
		_name = name,
		_remote = remote(class, name),
		_check = check,
		_limits = limits,
		_handled = false,
	}, ToServerClass) :: any
end

function Net.toClient(name: string, unreliable: boolean?): ToClient<...any>
	local class = if unreliable then "UnreliableRemoteEvent" else "RemoteEvent"
	return setmetatable({ _remote = remote(class, name) }, ToClientClass) :: any
end

function Net.request<T...>(
	name: string,
	check: (...unknown) -> T...,
	limits: Limits?
): Request<T..., ...any>
	return setmetatable({
		_name = name,
		_remote = remote("RemoteFunction", name),
		_check = check,
		_limits = limits,
		_handled = false,
	}, RequestClass) :: any
end

return Net
