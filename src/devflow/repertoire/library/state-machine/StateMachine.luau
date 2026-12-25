--!strict
--[[
	StateMachine: what something is doing now, what may come next, and nothing else.

	local door = StateMachine.new("Closed", {
		Closed = { on = { open = "Open", lock = "Locked" } },
		Locked = {
			on = {
				unlock = function(key) -- a function decides, or says no with nil
					return if key == "gold" then "Closed" else nil
				end,
			},
		},
		Open = {
			enter = function(from, ...) swing(90) end,
			leave = function(to) swing(0) end,
			update = function(dt) end, -- called by machine:Update(dt)
			on = { close = "Closed" },
		},
	})
	door:Send("open", player) --> true; false when the state does not know the event

	- Every name is checked when the machine is made: a wrong one fails at once and by name.
	- A Send from inside enter or leave waits until the change that is running is complete.
	- What the states share belongs to the code around them, not into the machine.
	- For two states a boolean is enough. It pays from three on, or when you catch yourself
	  writing `if isOpen and not isLocked and not isMoving`.
]]

export type Target = string | (...any) -> string?
export type State = {
	on: { [string]: Target }?,
	enter: ((from: string?, ...any) -> ())?,
	leave: ((to: string) -> ())?,
	update: ((dt: number) -> ())?,
}
export type Machine = {
	Current: string,
	Since: number, -- os.clock() of the last change
	OnChange: ((to: string, from: string) -> ())?,
	Can: (self: Machine, event: string) -> boolean,
	Send: (self: Machine, event: string, ...any) -> boolean,
	Update: (self: Machine, dt: number) -> (),
}

local MachineClass = {}
MachineClass.__index = MachineClass

-- Whether the state knows the event. A function behind it may still say no.
function MachineClass.Can(self: any, event: string): boolean
	local on = self._states[self.Current].on
	return on ~= nil and on[event] ~= nil
end

local function change(self: any, event: string, ...: any): boolean
	local from = self.Current
	local on = self._states[from].on
	local target = on and on[event]
	if type(target) == "function" then
		target = target(...)
	end
	if target == nil then
		return false
	end
	local state = self._states[target]
	assert(state, `{from}.{event} leads to {target}, which is no state`)
	local leave: ((to: string) -> ())? = self._states[from].leave
	if leave then
		leave(target)
	end
	self.Current = target
	self.Since = os.clock()
	local enter: ((from: string?, ...any) -> ())? = state.enter
	if enter then
		enter(from, ...)
	end
	local onChange: ((to: string, from: string) -> ())? = self.OnChange
	if onChange then
		onChange(target, from)
	end
	return true
end

-- True when the machine changed, or when the event waits for the change that is running.
function MachineClass.Send(self: any, event: string, ...: any): boolean
	if self._busy then
		table.insert(self._waiting, table.pack(event, ...))
		return true
	end
	self._busy = true
	local ok, result = pcall(change, self, event, ...)
	while ok and #self._waiting > 0 do
		local nextOne: any = table.remove(self._waiting, 1)
		local fine, problem = pcall(change, self, table.unpack(nextOne, 1, nextOne.n))
		if not fine then
			ok, result = false, problem
		end
	end
	table.clear(self._waiting)
	self._busy = false -- also after an error, or the machine would never move again
	if not ok then
		error(result, 0)
	end
	return result
end

function MachineClass.Update(self: any, dt: number)
	local update: ((dt: number) -> ())? = self._states[self.Current].update
	if update then
		update(dt)
	end
end

local StateMachine = {}

function StateMachine.new(start: string, states: { [string]: State }): Machine
	assert(states[start], `{start} is no state`)
	for name, state in states do
		for event, target in state.on or {} do
			assert(
				type(target) == "function" or states[target :: string],
				`{name}.{event} leads to {target}, which is no state`
			)
		end
	end
	local machine = setmetatable({
		Current = start,
		Since = os.clock(),
		OnChange = nil,
		_states = states,
		_waiting = {},
		_busy = false,
	}, MachineClass) :: any
	local enter = states[start].enter
	if enter then
		enter(nil)
	end
	return machine
end

return StateMachine
