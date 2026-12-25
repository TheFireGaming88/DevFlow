--!strict
--[[
	Cleaner: remembers what has to go when something ends, and lets all of it go at once.

	local cleaner = Cleaner.new()
	cleaner:Add(part.Touched:Connect(onTouched)) -- a connection
	local glow = cleaner:Add(Instance.new("PointLight")) -- an instance; Add gives it back
	cleaner:Add(function() print("over") end) -- a function
	cleaner:Add(task.delay(5, explode)) -- a thread that waits
	cleaner:LinkTo(tool) -- clean when the tool is destroyed
	cleaner:Clean()

	- Things go in the opposite order, so that what was built on another thing goes first.
	- One that fails is reported and does not keep the rest.
	- Clean may be called again, also from inside something that is being cleaned.
	- After Destroy whatever is added goes at once: a late answer leaves nothing behind.
	- The engine does not destroy a Player object when somebody leaves, unless
	  Workspace.PlayerCharacterDestroyBehavior says so. Keep one Cleaner for each player and
	  clean it in PlayerRemoving.
]]

export type Cleaner = {
	Add: <T>(self: Cleaner, item: T, method: string?) -> T,
	Remove: (self: Cleaner, item: any) -> boolean,
	Forget: (self: Cleaner, item: any) -> boolean,
	LinkTo: (self: Cleaner, instance: Instance) -> (),
	Clean: (self: Cleaner) -> (),
	Destroy: (self: Cleaner) -> (),
}

type Entry = { item: any, method: string }

local CALL, CANCEL = "call", "cancel"

-- How to let go of this item, found when it is added: a mistake shows where it was made.
local function methodFor(item: any): string
	local kind = typeof(item)
	if kind == "function" then
		return CALL
	elseif kind == "thread" then
		return CANCEL
	elseif kind == "RBXScriptConnection" then
		return "Disconnect"
	elseif kind == "Instance" then
		return "Destroy"
	elseif kind == "table" then
		for _, name in { "Destroy", "Disconnect", "Clean" } do
			if type(item[name]) == "function" then
				return name
			end
		end
	end
	error(`Cleaner does not know how to clean a {kind}; name a method`, 3)
end

local function letGo(entry: Entry)
	local item, method = entry.item, entry.method
	if method == CALL then
		item()
	elseif method == CANCEL then
		-- Only a thread that waits can be cancelled: not the one that is cleaning just now, nor
		-- one that is over.
		if coroutine.status(item) == "suspended" then
			task.cancel(item)
		end
	else
		item[method](item)
	end
end

local function safely(entry: Entry)
	local ok, problem = pcall(letGo, entry)
	if not ok then
		warn(`Cleaner: {problem}`)
	end
end

local CleanerClass = {}
CleanerClass.__index = CleanerClass

function CleanerClass.Add(self: any, item: any, method: string?): any
	local entry: Entry = { item = item, method = method or methodFor(item) }
	if self._over then
		safely(entry)
	else
		table.insert(self._entries, entry)
	end
	return item
end

local function take(self: any, item: any): Entry?
	for index, entry in self._entries do
		if entry.item == item then
			return table.remove(self._entries, index)
		end
	end
	return nil
end

-- Let one item go now.
function CleanerClass.Remove(self: any, item: any): boolean
	local entry = take(self, item)
	if entry then
		safely(entry)
	end
	return entry ~= nil
end

-- Keep the item alive: somebody else looks after it now.
function CleanerClass.Forget(self: any, item: any): boolean
	return take(self, item) ~= nil
end

function CleanerClass.LinkTo(self: any, instance: Instance)
	self:Add(instance.Destroying:Once(function()
		self:Clean()
	end))
end

function CleanerClass.Clean(self: any)
	-- One at a time from the end: cleaning an item may add or remove others.
	local entry = table.remove(self._entries)
	while entry do
		safely(entry)
		entry = table.remove(self._entries)
	end
end

function CleanerClass.Destroy(self: any)
	self._over = true
	self:Clean()
end

local Cleaner = {}

function Cleaner.new(): Cleaner
	return setmetatable({ _entries = {}, _over = false }, CleanerClass) :: any
end

return Cleaner
