--!strict
--[[
	Signal: an event of your own, for code that must not know who listens.

	local changed: Signal.Signal<string, number> = Signal.new()
	local connection = changed:Connect(function(name, value) ... end)
	changed:Fire("coins", 5)
	connection:Disconnect()

	- Handlers run in the order they were connected, each in a thread of its own: one that
	  waits or fails does not hold up the others.
	- A handler that connects or disconnects while the signal fires is safe. One that was
	  disconnected is not called any more, one that is new waits for the next Fire.
	- Values are passed as they are: a table is the same table for every handler.
	- A thread in Wait goes on at the next Fire; after DisconnectAll it never does.
	- For one sender and one listener a plain function is simpler. Between server and client
	  use a RemoteEvent (see Net).
]]

export type Connection = {
	Connected: boolean,
	Disconnect: (self: Connection) -> (),
	Destroy: (self: Connection) -> (), -- the same, for whoever cleans up
}

export type Signal<T...> = {
	Connect: (self: Signal<T...>, handler: (T...) -> ()) -> Connection,
	Once: (self: Signal<T...>, handler: (T...) -> ()) -> Connection,
	Wait: (self: Signal<T...>) -> T...,
	Fire: (self: Signal<T...>, T...) -> (),
	DisconnectAll: (self: Signal<T...>) -> (),
	Destroy: (self: Signal<T...>) -> (), -- the same, for whoever cleans up
}

type Entry = Connection & { _signal: any, _handler: (...any) -> () }

local ConnectionClass = {}
ConnectionClass.__index = ConnectionClass

function ConnectionClass.Disconnect(self: any)
	if not self.Connected then
		return
	end
	self.Connected = false
	-- A new list instead of a changed one: a Fire that is running keeps its own.
	local others = {}
	for _, entry in self._signal._entries do
		if entry ~= self then
			table.insert(others, entry)
		end
	end
	self._signal._entries = others
end

ConnectionClass.Destroy = ConnectionClass.Disconnect

local SignalClass = {}
SignalClass.__index = SignalClass

function SignalClass.Connect(self: any, handler: (...any) -> ()): Connection
	assert(type(handler) == "function", "Connect needs a function")
	local entry: Entry = setmetatable({
		Connected = true,
		_signal = self,
		_handler = handler,
	}, ConnectionClass) :: any
	local entries = table.clone(self._entries)
	table.insert(entries, entry)
	self._entries = entries
	return entry
end

function SignalClass.Once(self: any, handler: (...any) -> ()): Connection
	local connection: Connection
	connection = self:Connect(function(...)
		connection:Disconnect() -- first, so that a Fire inside the handler does not call it again
		handler(...)
	end)
	return connection
end

function SignalClass.Wait(self: any): ...any
	local thread = coroutine.running()
	self:Once(function(...)
		task.spawn(thread, ...)
	end)
	return coroutine.yield()
end

function SignalClass.Fire(self: any, ...: any)
	for _, entry in self._entries do
		if entry.Connected then
			task.spawn(entry._handler, ...)
		end
	end
end

function SignalClass.DisconnectAll(self: any)
	for _, entry in self._entries do
		entry.Connected = false
	end
	self._entries = {}
end

SignalClass.Destroy = SignalClass.DisconnectAll

local Signal = {}

function Signal.new<T...>(): Signal<T...>
	return setmetatable({ _entries = {} }, SignalClass) :: any
end

return Signal
