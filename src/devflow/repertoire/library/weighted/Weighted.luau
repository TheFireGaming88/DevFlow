--!strict
--[[
	Weighted: pick by chance from a table of weights, for loot, eggs, spawns and dialogue.

	local egg = Weighted.new({ Dog = 60, Cat = 39, Dragon = 1 })
	egg:Pick() --> "Dog", in 60 of 100 cases
	egg:Pick(2) --> luck 2: what is rarer than an even share weighs twice as much
	egg:Chances() --> { Dog = 0.6, Cat = 0.39, Dragon = 0.01 }

	- Weights need no sum of 1 or 100. Zero means never.
	- Pick on the server, never on a client.
	- If players pay for it, also with a currency they bought, Roblox's rules for paid random
	  items want the chance of every outcome shown in percent before they pay, and a paid luck
	  explained in numbers. Chances(luck) gives the very numbers Pick uses. Who may not buy
	  such items: PolicyService, ArePaidRandomItemsRestricted.
	- A generator with a seed, Weighted.new(weights, Random.new(7)), gives the same picks
	  again: for tests and for a day's shop that is the same on every server.
]]

export type Generator = { NextNumber: (self: any) -> number }
export type Weighted = {
	Pick: (self: Weighted, luck: number?) -> string,
	Chances: (self: Weighted, luck: number?) -> { [string]: number },
}

type Entry = { name: string, weight: number }

local WeightedClass = {}
WeightedClass.__index = WeightedClass

-- With luck only the rare entries grow, so that the common ones make room for them.
local function weightOf(entry: Entry, luck: number, even: number): number
	return if entry.weight < even then entry.weight * luck else entry.weight
end

local function total(self: any, luck: number): number
	local sum = 0
	for _, entry in self._entries do
		sum += weightOf(entry, luck, self._even)
	end
	return sum
end

local function checkedLuck(luck: number?): number
	local value = luck or 1
	assert(value >= 0 and value < math.huge, "luck must be a number from 0 up")
	return value
end

function WeightedClass.Pick(self: any, luck: number?): string
	local lucky = checkedLuck(luck)
	local left = self._random:NextNumber() * total(self, lucky)
	local last = ""
	for _, entry in self._entries do
		local weight = weightOf(entry, lucky, self._even)
		if weight > 0 then
			last = entry.name
			left -= weight
			if left < 0 then
				break
			end
		end
	end
	return last -- the last one when rounding left a crumb
end

function WeightedClass.Chances(self: any, luck: number?): { [string]: number }
	local lucky = checkedLuck(luck)
	local sum = total(self, lucky)
	local chances = {}
	for _, entry in self._entries do
		chances[entry.name] = weightOf(entry, lucky, self._even) / sum
	end
	return chances
end

local Weighted = {}

function Weighted.new(weights: { [string]: number }, random: (Random | Generator)?): Weighted
	local entries: { Entry } = {}
	local sum = 0
	for name, weight in weights do
		assert(weight >= 0 and weight < math.huge, `the weight of {name} must be 0 or more`)
		table.insert(entries, { name = name, weight = weight })
		sum += weight
	end
	assert(sum > 0, "at least one weight must be above 0")
	-- Tables with names have no order of their own; without one a seed would mean nothing.
	table.sort(entries, function(a: Entry, b: Entry)
		if a.weight ~= b.weight then
			return a.weight > b.weight
		end
		return a.name < b.name
	end)
	return setmetatable({
		_entries = entries,
		_even = sum / #entries,
		_random = random or Random.new(),
	}, WeightedClass) :: any
end

return Weighted
