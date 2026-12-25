--!strict
--[[
	Pool: uses parts, models and effects again instead of making and destroying them.

	local sparks = Pool.new(ReplicatedStorage.Effects.Spark, { parent = workspace.Effects, size = 10 })
	sparks:Burst(CFrame.new(hit.Position)) -- fires its particles and comes back by itself
	local coin = coins:Take(CFrame.new(0, 5, 0))
	coins:Give(coin)

	- For things that come and go often: hits, bullets, coins, enemies. Something that appears
	  once in a while needs no pool.
	- A resting thing has no parent: nothing touches, draws or replicates it.
	- What you changed while you had it, you put right in `reset`: colour, size, attributes,
	  velocity. Connections belong into a Cleaner that you clean before Give.
	- Effects belong on the client. A pool on the server sends every change to everybody.
	- Burst emits as many particles as the attribute EmitCount of each ParticleEmitter says,
	  16 without one. Switch the emitters off (Enabled) in the original.
]]

export type Options<T> = {
	parent: Instance, -- where things are while they are used
	size: number?, -- how many to make at once, before the first is needed
	keep: number?, -- how many may rest at most; more are destroyed when they come back
	reset: ((item: T) -> ())?, -- called when a thing comes back
}
export type Pool<T> = {
	Take: (self: Pool<T>, at: CFrame?) -> T,
	Give: (self: Pool<T>, item: T) -> (),
	GiveIn: (self: Pool<T>, item: T, seconds: number) -> (),
	Burst: (self: Pool<T>, at: CFrame) -> T,
	Counts: (self: Pool<T>) -> (number, number), -- used, resting
	Destroy: (self: Pool<T>) -> (),
}

local DEFAULT_KEEP = 200
local DEFAULT_EMIT = 16

local PoolClass = {}
PoolClass.__index = PoolClass

local function make(self: any): Instance
	local item: Instance = self._original:Clone()
	assert(item, `{self._original.Name} cannot be cloned: Archivable is off`)
	local emitters = {}
	for _, inside in item:GetDescendants() do
		if inside:IsA("ParticleEmitter") then
			table.insert(emitters, inside)
		end
	end
	self._emitters[item] = emitters
	-- Something else may destroy it, for example by falling out of the world.
	item.Destroying:Once(function()
		self._used[item] = nil
		self._rounds[item] = nil
		self._emitters[item] = nil
		local index = table.find(self._resting, item)
		if index then
			table.remove(self._resting, index)
		end
	end)
	return item
end

function PoolClass.Take(self: any, at: CFrame?): any
	assert(not self._over, "this pool is destroyed")
	local item: any = table.remove(self._resting) or make(self)
	self._used[item] = true
	if at then
		item:PivotTo(at) -- before it is visible, so that it does not flash at its old place
	end
	item.Parent = self._parent
	return item
end

function PoolClass.Give(self: any, item: any)
	if not self._used[item] then
		return -- it came back already, or it is gone
	end
	self._used[item] = nil
	self._rounds[item] = nil
	if self._over or #self._resting >= self._keep then
		item:Destroy()
		return
	end
	for _, emitter in self._emitters[item] do
		emitter:Clear()
	end
	local reset: ((item: any) -> ())? = self._reset
	if reset then
		reset(item)
	end
	item.Parent = nil
	table.insert(self._resting, item)
end

function PoolClass.GiveIn(self: any, item: any, seconds: number)
	local round = {}
	self._rounds[item] = round
	task.delay(seconds, function()
		-- Not when it came back in the meantime and somebody else has it now.
		if self._rounds[item] == round then
			self:Give(item)
		end
	end)
end

function PoolClass.Burst(self: any, at: CFrame): any
	local item = self:Take(at)
	local longest = 0
	for _, emitter in self._emitters[item] do
		emitter:Emit(emitter:GetAttribute("EmitCount") or DEFAULT_EMIT)
		longest = math.max(longest, emitter.Lifetime.Max / math.max(emitter.TimeScale, 0.05))
	end
	self:GiveIn(item, longest)
	return item
end

function PoolClass.Counts(self: any): (number, number)
	local used = 0
	for _ in self._used do
		used += 1
	end
	return used, #self._resting
end

function PoolClass.Destroy(self: any)
	self._over = true
	for _, item in table.clone(self._resting) do
		item:Destroy()
	end
	table.clear(self._resting)
	-- What is still used goes when it is given back.
end

local Pool = {}

function Pool.new<T>(original: T & PVInstance, options: Options<T>): Pool<T>
	local pool = setmetatable({
		_original = original,
		_parent = options.parent,
		_keep = options.keep or DEFAULT_KEEP,
		_reset = options.reset,
		_resting = {},
		_used = {},
		_emitters = {},
		_rounds = {},
		_over = false,
	}, PoolClass) :: any
	for _ = 1, options.size or 0 do
		table.insert(pool._resting, make(pool))
	end
	return pool
end

return Pool
