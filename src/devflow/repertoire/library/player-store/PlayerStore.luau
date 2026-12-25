--!strict
--[[
	PlayerStore: what a player owns, kept safely between visits.

	local store = PlayerStore.new({
		name = "Players",
		template = { coins = 0, items = {} :: { string } },
		migrations = { -- [1] turns version 1 into version 2, and so on; never change an old one
			function(data) data.coins = data.money; data.money = nil; return data end,
		},
	})
	store:Start(function(player, profile) -- the data is there: give the player their things
		profile.Data.coins += 10
	end)
	local profile = store:Get(player) -- nil while it loads and after it is gone
	if profile then profile.Data.coins -= 5 end
	if profile and profile:Save() then ... end -- waits; for a purchase that must be kept

	What it takes care of:
	- One server at a time. The record carries the name of the visit that has it. A server that
	  lost it cannot write any more, so nothing is doubled and nothing new is overwritten.
	- Failures. Every request is tried again with growing pauses, and the requests for one
	  player keep their order. When the data cannot be read the player is asked to come back:
	  new data in its place would one day replace the real one.
	- Leaving, closing, crashing. It saves when a player leaves, when the server closes and
	  every three minutes. After a crash the next server waits 40 seconds and then takes over.
	- Old records. Migrations run when a record is loaded, then what the template has and the
	  record lacks is added. A record of a newer version than this server's is left alone, and
	  one that was saved without this module counts as version 1.

	What you take care of: the data holds only what a DataStore can keep, which is numbers,
	strings (UTF-8), booleans and tables of them, without instances, Vector3 or mixed keys, and
	at most 4 MB. Change Data on the server only.

	Where the place is not published or Studio may not use DataStores, and in tests:
	source = PlayerStore.memory()
]]

local DataStoreService = game:GetService("DataStoreService")
local HttpService = game:GetService("HttpService")
local Players = game:GetService("Players")

export type Source = {
	UpdateAsync: (self: any, key: string, transform: (stored: any, info: any) -> ...any) -> ...any,
}
export type Options<T> = {
	name: string,
	template: T,
	migrations: { (data: any) -> any }?,
	autosave: number?, -- seconds, 180 if not given
	key: ((player: Player) -> string)?, -- "Player_<UserId>" if not given
	source: Source?, -- instead of the DataStore called `name`
	-- Called before every save, for what is kept elsewhere while playing, such as the position.
	-- It must not wait.
	onSave: ((player: Player, profile: Profile<T>) -> ())?,
	-- The data could not be loaded, or another server has it now. Without this the player is
	-- asked to join again. Reasons: "unavailable", "newer", "broken", "lost".
	onLost: ((player: Player, reason: string) -> ())?,
}
export type Profile<T> = {
	Data: T,
	Active: boolean, -- false: changes are not saved any more
	Save: (self: Profile<T>) -> boolean, -- true when it is really stored
}
export type PlayerStore<T> = {
	Start: (self: PlayerStore<T>, onLoad: ((player: Player, profile: Profile<T>) -> ())?) -> (),
	Get: (self: PlayerStore<T>, player: Player) -> Profile<T>?,
}

local AUTOSAVE = 180 -- as in Roblox's own sample for player data
local ATTEMPTS = 5
local LONGEST_PAUSE = 16
local ASK_AGAIN = 5 -- seconds between two looks at a record another server has
local TAKE_OVER = 40 -- seconds after which that server must have crashed: a living one has saved
local CLOSING = 25 -- the engine gives a closing server 30 seconds

-- --- helpers -------------------------------------------------------------------------------

local function copy(value: any): any
	if type(value) ~= "table" then
		return value
	end
	local new = {}
	for key, inside in value do
		new[key] = copy(inside)
	end
	return new
end

-- Adds what the template has and the data lacks. A list is content, not a form: it stays.
local function complete(data: any, template: any)
	for key, value in template do
		if data[key] == nil then
			data[key] = copy(value)
		elseif type(value) == "table" and type(data[key]) == "table" and #value == 0 then
			complete(data[key], value)
		end
	end
end

-- Errors 101 to 105: the key or the value itself is wrong, so another try cannot help. Only at
-- the start of the message, where the code stands: a number inside may be part of a key.
local function hopeless(problem: string): boolean
	return string.find(problem, "^10[1-5]%D") ~= nil
end

local StoreClass = {}
StoreClass.__index = StoreClass

-- One request with its retries. The transform must not wait and may run more than once.
local function update(self: any, key: string, transform: (stored: any) -> ...any): boolean
	self._open += 1
	local reached, message = false, ""
	for attempt = 1, ATTEMPTS do
		local ok, problem: any = pcall(self._source.UpdateAsync, self._source, key, transform)
		reached, message = ok, tostring(problem)
		if ok or attempt == ATTEMPTS or hopeless(message) then
			break
		end
		local pause = math.min(LONGEST_PAUSE, 2 ^ (attempt - 1)) * (1 + math.random())
		task.wait(if self._closing then math.min(pause, 2) else pause)
	end
	self._open -= 1
	if not reached then
		warn(`PlayerStore {self._name}: {key} could not be read or stored: {message}`)
	end
	return reached
end

-- --- a visit -------------------------------------------------------------------------------

local ProfileClass = {}
ProfileClass.__index = ProfileClass

-- The requests of one player one after the other, in the order they were made: an old one
-- that is tried again must not come after a new one. They run in a thread of their own, so
-- that a caller who is cancelled in the middle does not stop those behind.
local function serve(profile: any)
	profile._busy = true
	while #profile._queue > 0 do
		table.remove(profile._queue, 1)()
	end
	profile._busy = false
end

local function inTurn(profile: any, work: () -> boolean): boolean
	local caller = coroutine.running()
	local result: boolean? = nil
	local waiting = false
	table.insert(profile._queue, function()
		local ok, value = pcall(work)
		result = ok and value
		if not ok then
			warn(`PlayerStore: {value}`)
		end
		if waiting and coroutine.status(caller) == "suspended" then
			task.spawn(caller)
		end
	end)
	if not profile._busy then
		task.spawn(serve, profile)
	end
	if result == nil then
		waiting = true
		coroutine.yield()
	end
	return result == true
end

local function lose(self: any, player: Player, reason: string)
	local onLost: ((player: Player, reason: string) -> ())? = self._onLost
	if onLost then
		task.spawn(onLost, player, reason)
	elseif player.Parent then
		player:Kick(
			"Your saved data is not available right now, so nothing was changed. Please join again."
		)
	end
end

-- Writes the data. `last` also gives the record free for the next server.
local function write(profile: any, last: boolean): boolean
	local self, session = profile._store, profile._session
	local outcome = "failed"
	local onSave: ((player: Player, profile: any) -> ())? = self._onSave
	if onSave then
		local ok, problem = pcall(onSave, profile._player, profile)
		if not ok then
			warn(`PlayerStore {self._name}: onSave failed, the data is saved without it: {problem}`)
		end
	end
	local reached = update(self, profile._key, function(stored)
		if type(stored) ~= "table" or stored.session ~= session then
			outcome = "lost"
			return nil
		end
		outcome = "saved"
		stored.data = profile.Data
		stored.version = self._version
		stored.time = os.time()
		if last then
			stored.session = nil
		end
		return stored, { profile._player.UserId }
	end)
	if reached and outcome == "lost" and profile.Active then
		profile.Active = false
		self._profiles[profile._player] = nil
		lose(self, profile._player, "lost")
	end
	return reached and outcome == "saved"
end

function ProfileClass.Save(self: any): boolean
	return inTurn(self, function()
		return self.Active and write(self, false)
	end)
end

local function release(profile: any)
	if not profile.Active then
		return
	end
	profile.Active = false -- at once: whoever still holds it sees that it is over
	profile._store._profiles[profile._player] = nil
	inTurn(profile, function()
		return write(profile, true)
	end)
end

-- Takes the record for this visit: what is stored, or why not.
local function claim(self: any, player: Player, key: string, session: string): (any, string?)
	local began = os.clock()
	while self._here[player] and not self._closing do
		local record: any, outcome = nil, "unavailable"
		local reached = update(self, key, function(stored)
			local now = os.time()
			if stored == nil then
				stored = { version = self._version, data = copy(self._template) }
			elseif
				type(stored) ~= "table"
				or type(stored.version) ~= "number"
				or stored.data == nil
			then
				stored = { version = 1, data = stored } -- saved before this module was used
			end
			if stored.version > self._version then
				outcome = "newer"
				return nil
			elseif
				stored.session
				and stored.session ~= session
				and now - stored.time < self._autosave * 3
				and os.clock() - began < TAKE_OVER
			then
				outcome = "taken"
				return nil
			end
			outcome = "ours"
			stored.session = session
			stored.time = now
			record = stored
			return stored, { player.UserId }
		end)
		if not reached then
			return nil, "unavailable"
		elseif outcome ~= "taken" then
			return if outcome == "ours" then record else nil, outcome
		end
		task.wait(ASK_AGAIN)
	end
	return nil, "gone"
end

local function load(self: any, player: Player)
	if self._here[player] or not player.Parent then
		return -- known already, or gone before their turn came
	end
	self._here[player] = true
	local key = self._key(player)
	local session = HttpService:GenerateGUID(false)
	local record, problem = claim(self, player, key, session)
	if not record then
		if problem ~= "gone" then
			lose(self, player, problem :: string)
		end
		return
	end
	local profile: any = setmetatable({
		Data = copy(record.data),
		Active = true,
		_store = self,
		_player = player,
		_key = key,
		_session = session,
		_busy = false,
		_queue = {},
	}, ProfileClass)
	local ok, wrong = pcall(function()
		for version = record.version, self._version - 1 do
			profile.Data = self._migrations[version](profile.Data)
			assert(type(profile.Data) == "table", `migration {version} gave no table back`)
		end
		complete(profile.Data, self._template)
	end)
	if not ok then
		-- The record stays as it was, for the server that has a better migration.
		warn(`PlayerStore {self._name}: {key} could not be brought up to date: {wrong}`)
		update(self, key, function(stored)
			if type(stored) ~= "table" or stored.session ~= session then
				return nil
			end
			stored.session = nil
			return stored, { player.UserId }
		end)
		lose(self, player, "broken")
		return
	end
	if not self._here[player] or self._closing then
		release(profile) -- they left while it was loading
		return
	end
	self._profiles[player] = profile
	if self._onLoad then
		task.spawn(self._onLoad, player, profile)
	end
	-- Each player at another moment, so that not all requests come at once.
	task.wait(self._autosave * (0.5 + math.random() / 2))
	while profile.Active do
		profile:Save()
		task.wait(self._autosave * (0.9 + math.random() / 5))
	end
end

-- --- the store -----------------------------------------------------------------------------

function StoreClass.Get(self: any, player: Player): any
	local profile = self._profiles[player]
	return if profile and profile.Active then profile else nil
end

function StoreClass.Start(self: any, onLoad: ((player: Player, profile: any) -> ())?)
	assert(not self._started, "this store is started already")
	self._started = true
	self._onLoad = onLoad
	Players.PlayerAdded:Connect(function(player)
		load(self, player)
	end)
	Players.PlayerRemoving:Connect(function(player)
		self._here[player] = nil
		local profile = self._profiles[player]
		if profile then
			release(profile)
		end
	end)
	for _, player in Players:GetPlayers() do
		task.spawn(load, self, player) -- those who were faster than this script
	end
	game:BindToClose(function()
		self._closing = true
		for _, profile in table.clone(self._profiles) do
			task.spawn(release, profile)
		end
		local began = os.clock()
		while self._open > 0 and os.clock() - began < CLOSING do
			task.wait(0.1)
		end
	end)
end

local PlayerStore = {}

function PlayerStore.new<T>(options: Options<T>): PlayerStore<T>
	assert(type(options.template) == "table", "the template must be a table")
	local migrations = options.migrations or {}
	return setmetatable({
		_name = options.name,
		_template = options.template,
		_migrations = migrations,
		_version = #migrations + 1,
		_autosave = options.autosave or AUTOSAVE,
		_onLost = options.onLost,
		_key = options.key or function(player: Player)
			return `Player_{player.UserId}`
		end,
		_source = options.source or DataStoreService:GetDataStore(options.name),
		_onSave = options.onSave,
		_profiles = {},
		_here = {}, -- the players from PlayerAdded to PlayerRemoving
		_open = 0, -- requests that are not finished yet
		_closing = false,
		_started = false,
	}, StoreClass) :: any
end

-- A source that forgets everything when the server stops, for Studio and for tests.
function PlayerStore.memory(): Source
	local records: { [string]: any } = {}
	return {
		UpdateAsync = function(_: any, key: string, transform: (stored: any, info: any) -> ...any)
			local new = transform(copy(records[key]), nil)
			if new ~= nil then
				records[key] = copy(new)
			end
			return copy(records[key])
		end,
	}
end

return PlayerStore
