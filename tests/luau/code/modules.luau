-- What the code modules of the library do, also when things go wrong.
-- lune run tests/luau/code/modules.luau src/devflow/repertoire/library
local process = require("@lune/process")
local roblox = require("@lune/roblox")
local serde = require("@lune/serde")
local World = require("./engine")

local Vector3, CFrame = roblox.Vector3, roblox.CFrame
World.read(process.args[1])
local failed, ran = 0, 0

local function test(name: string, check: (world: any) -> ())
	local world = World.new()
	local ok, problem = false, "the test itself never came back from a wait"
	coroutine.wrap(function()
		ok, problem = xpcall(check, debug.traceback, world)
	end)()
	if ok and #world.errors > 0 then
		ok, problem = false, table.concat(world.errors, "\n")
	end
	ran += 1
	if not ok then
		failed += 1
		print(`FAILED {name}\n{problem}`)
	end
end

local function same(got: any, wanted: any)
	local a, b = serde.encode("json", { got }), serde.encode("json", { wanted })
	if a ~= b then
		error(`got {a}, wanted {b}`, 2)
	end
end

local function near(got: any, wanted: any, tolerance: number?)
	local off = got - wanted
	local size = if type(off) == "number" then math.abs(off) else off.Magnitude
	if not (size <= (tolerance or 1e-4)) then
		error(`got {got}, wanted {wanted}`, 2)
	end
end

local function fails(word: string, work: (...any) -> ...any, ...)
	local ok, problem = pcall(work, ...)
	if ok or not string.find(tostring(problem), word, 1, true) then
		error(`wanted an error with "{word}", got {ok} {problem}`, 2)
	end
end

-- --- Signal ----------------------------------------------------------------------------------

test("signal: order, values, once, disconnect", function(world)
	local signal = world.load("signal/Signal").new()
	local log = {}
	local first = signal:Connect(function(...)
		table.insert(log, { "a", ... })
	end)
	signal:Once(function(value)
		table.insert(log, { "once", value })
		signal:Fire("again") -- must not call this handler a second time
	end)
	signal:Fire("x", 2)
	same(log, { { "a", "x", 2 }, { "once", "x" }, { "a", "again" } })
	first:Disconnect()
	first:Disconnect()
	same(first.Connected, false)
	signal:Fire("nobody")
	same(#log, 3)
end)

test("signal: changes while it fires", function(world)
	local signal = world.load("signal/Signal").new()
	local log = {}
	local second
	signal:Connect(function()
		table.insert(log, 1)
		if second.Connected then
			second:Disconnect()
			signal:Connect(function()
				table.insert(log, 3)
			end)
		end
	end)
	second = signal:Connect(function()
		table.insert(log, 2)
	end)
	signal:Fire()
	same(log, { 1 })
	signal:Fire()
	same(log, { 1, 1, 3 })
	signal:Connect(function()
		signal:Destroy()
	end)
	signal:Connect(function()
		table.insert(log, "never")
	end)
	signal:Fire()
	signal:Fire()
	same(log, { 1, 1, 3, 1, 3 })
end)

test(
	"signal: a handler that fails or waits holds nobody up, and Wait gives the values",
	function(world)
		local signal = world.load("signal/Signal").new()
		local log = {}
		signal:Connect(function()
			error("broken")
		end)
		signal:Connect(function()
			world.task.wait(5)
			table.insert(log, "late")
		end)
		signal:Connect(function()
			table.insert(log, "now")
		end)
		world.task.spawn(function()
			table.insert(log, { signal:Wait() })
		end)
		signal:Fire(1, 2)
		same(log, { "now", { 1, 2 } } :: any)
		world.pass(6)
		same(#log, 3)
		same(#world.errors, 1)
		table.clear(world.errors)
	end
)

-- --- Cleaner ---------------------------------------------------------------------------------

test("cleaner: every kind of thing, last first, a failure keeps nobody", function(world)
	local cleaner = world.load("cleaner/Cleaner").new()
	local log = {}
	local event, part = world.signal(), world.instance("Part")
	cleaner:Add(event:Connect(print))
	same(cleaner:Add(part), part)
	cleaner:Add(function()
		table.insert(log, "function")
	end)
	cleaner:Add(function()
		error("broken")
	end)
	cleaner:Add(world.task.delay(5, function()
		table.insert(log, "never")
	end))
	cleaner:Add({
		Destroy = function()
			table.insert(log, "table")
		end,
	})
	cleaner:Add({
		Stop = function()
			table.insert(log, "named")
		end,
	}, "Stop")
	fails("name a method", cleaner.Add, cleaner, 5)
	cleaner:Clean()
	world.pass(10)
	same(log, { "named", "table", "function" })
	same({ event.count, part._gone, #world.warnings }, { 0, true, 1 } :: any)
	cleaner:Clean()
	same(#log, 3)
end)

test("cleaner: during a signal's fire, inside itself, and after its end", function(world)
	local cleaner = world.load("cleaner/Cleaner").new()
	local signal = world.load("signal/Signal").new()
	local log = {}
	cleaner:Add(signal:Connect(function()
		table.insert(log, 1)
		cleaner:Destroy() -- also takes the handler after this one, before its turn
	end))
	cleaner:Add(signal:Connect(function()
		table.insert(log, 2)
	end))
	cleaner:Add(function()
		cleaner:Clean()
		cleaner:Add(function()
			table.insert(log, "late")
		end)
	end)
	signal:Fire()
	same(log, { 1, "late" } :: any)
	same(cleaner:Add(world.instance("Part"))._gone, true)
	-- A thread that cleans itself away goes on; one below it does too.
	local other = world.load("cleaner/Cleaner").new()
	world.task.spawn(function()
		other:Add(coroutine.running())
		other:Clean()
		table.insert(log, "alive")
	end)
	same({ log[3], #world.warnings }, { "alive", 0 } :: any)
end)

test("cleaner: remove, forget, link to an instance", function(world)
	local cleaner = world.load("cleaner/Cleaner").new()
	local a, b, c = world.instance("Part"), world.instance("Part"), world.instance("Part")
	cleaner:Add(a)
	cleaner:Add(b)
	cleaner:Add(c)
	same({ cleaner:Remove(a), cleaner:Remove(a), cleaner:Forget(b) }, { true, false, true })
	local tool = world.instance("Tool")
	cleaner:LinkTo(tool)
	tool:Destroy()
	same({ a._gone, b._gone or false, c._gone }, { true, false, true })
end)

-- --- StateMachine ----------------------------------------------------------------------------

test("state machine: moves, guards, order of the calls", function(world)
	local StateMachine = world.load("state-machine/StateMachine")
	local log = {}
	local function note(word)
		return function(...)
			table.insert(log, { word, ... })
		end
	end
	local door
	door = StateMachine.new("Closed", {
		Closed = { leave = note("leave"), on = { open = "Open", lock = "Locked" } },
		Locked = {
			on = {
				unlock = function(key)
					return if key == "gold" then "Closed" else nil
				end,
			},
		},
		Open = { enter = note("enter"), update = note("update"), on = { close = "Closed" } },
	})
	door.OnChange = note("change")
	same({ door:Send("close"), door:Can("open"), door:Send("open", "me") }, { false, true, true })
	same(log, { { "leave", "Open" }, { "enter", "Closed", "me" }, { "change", "Open", "Closed" } })
	door:Update(0.5)
	same(log[4], { "update", 0.5 } :: any)
	door:Send("close")
	door:Send("lock")
	same({ door:Send("unlock", "wood"), door.Current }, { false, "Locked" } :: any)
	same({ door:Send("unlock", "gold"), door.Current }, { true, "Closed" } :: any)
end)

test(
	"state machine: a Send inside a change waits, an error frees it, wrong names fail",
	function(world)
		local StateMachine = world.load("state-machine/StateMachine")
		local seen = {}
		local machine
		machine = StateMachine.new("A", {
			A = { on = { go = "B" } },
			B = {
				enter = function()
					machine:Send("go")
					table.insert(seen, machine.Current)
				end,
				on = { go = "C" },
			},
			C = {
				enter = function()
					error("broken")
				end,
				on = { go = "A" },
			},
		})
		fails("broken", machine.Send, machine, "go")
		same({ seen, machine.Current }, { { "B" }, "C" } :: any)
		same({ machine:Send("go"), machine.Current }, { true, "A" } :: any)
		fails("A.go leads to Z", StateMachine.new, "A", { A = { on = { go = "Z" } } })
		fails("Q is no state", StateMachine.new, "Q", { A = {} })
	end
)

-- --- Weighted --------------------------------------------------------------------------------

test("weighted: the picks follow the chances, with and without luck", function(world)
	local Weighted = world.load("weighted/Weighted")
	local weights = { Dog = 60, Cat = 39, Dragon = 1, Never = 0 }
	local egg = Weighted.new(weights, world.Random.new(7))
	same(egg:Chances(), { Dog = 0.6, Cat = 0.39, Dragon = 0.01, Never = 0 })
	for _, luck in { 1, 5 } do
		local counts, picks = { Dog = 0, Cat = 0, Dragon = 0, Never = 0 }, 200_000
		for _ = 1, picks do
			counts[egg:Pick(luck)] += 1
		end
		for name, chance in egg:Chances(luck) do
			near(counts[name] / picks, chance, 0.005)
		end
		same(counts.Never, 0)
	end
	near(egg:Chances(5).Dragon, 5 / 104)
	local a, b =
		Weighted.new(weights, world.Random.new(3)), Weighted.new(weights, world.Random.new(3))
	for _ = 1, 50 do
		same(a:Pick(), b:Pick())
	end
	fails("above 0", Weighted.new, { A = 0 })
	fails("must be 0 or more", Weighted.new, { A = -1, B = 2 })
	fails("must be 0 or more", Weighted.new, { A = 0 / 0 })
end)

-- --- Spring ----------------------------------------------------------------------------------

test("spring: the same at every frame rate, and the solution of the equation", function(world)
	local Spring = world.load("spring/Spring")
	for _, damping in { 0, 0.3, 1, 1.0001, 2.5 } do
		local values = {}
		for _, frames in { 30, 60, 240 } do
			local spring = Spring.new(1, { frequency = 2, damping = damping })
			spring:Aim(5)
			spring:Push(3)
			for _ = 1, frames // 2 do
				spring:Step(1 / frames)
			end
			table.insert(values, spring.Value)
		end
		near(values[1], values[3])
		near(values[2], values[3])
		-- Against small steps of the plain equation.
		local x, v, w, dt = 1, 3, 4 * math.pi, 1e-6
		for _ = 1, 500_000 do
			v += (-2 * damping * w * v - w * w * (x - 5)) * dt
			x += v * dt
		end
		near(values[3], x, 1e-3)
	end
end)

test("spring: settles, never explodes, vectors", function(world)
	local Spring = world.load("spring/Spring")
	local spring = Spring.new(Vector3.zero)
	spring:Aim(Vector3.new(1, 2, 3))
	same(spring:Settled(), false)
	near(spring:Step(1000), Vector3.new(1, 2, 3))
	same(spring:Settled(), true)
	spring:Jump(Vector3.new(9, 0, 0))
	near(spring:Step(1 / 60), Vector3.new(9, 0, 0))
	fails("frequency", Spring.new, 0, { frequency = 0 })
end)

test("spring: a place that turns goes the short way and arrives", function(world)
	local Spring = world.load("spring/Spring")
	local start = CFrame.fromAxisAngle(Vector3.yAxis, math.rad(170))
	local goal = CFrame.fromAxisAngle(Vector3.yAxis, math.rad(-170)) + Vector3.new(0, 5, 0)
	local spring = Spring.forCFrame(start, { frequency = 2, damping = 1 })
	spring:Aim(goal)
	local widest = 0
	for _ = 1, 60 do
		local now = spring:Step(1 / 60)
		local _, angle = (start:Inverse() * now).Rotation:ToAxisAngle()
		widest = math.max(widest, angle)
	end
	near(widest, math.rad(20), 0.01)
	spring:Step(5)
	near(spring.Value.Position, goal.Position)
	near(spring.Value.LookVector, goal.LookVector)
	same(spring:Settled(), true)
	-- A new goal on the way changes neither the place nor, as long as it is near, the turning.
	spring:Push(Vector3.zero, Vector3.new(0, 4, 0))
	spring:Step(1 / 60)
	local function turning()
		local before = spring.Value
		local axis, angle = (spring:Step(1e-4).Rotation * before.Rotation:Inverse()):ToAxisAngle()
		return axis * angle * 1e4
	end
	local speed, before = turning(), spring.Value
	spring:Aim(goal * CFrame.fromAxisAngle(Vector3.xAxis, 0.3))
	near(spring:Step(0).LookVector, before.LookVector)
	near(turning(), speed, 0.1)
end)

-- --- Loader ----------------------------------------------------------------------------------

local function services(world, given: { [string]: any })
	local folder = world.instance("Folder")
	for name, source in given do
		local module = world.instance("ModuleScript", { Name = name, Source = source })
		module.Parent = folder
	end
	world.instance("Folder").Parent = folder -- not a module: left alone
	return folder
end

test("loader: needs first, all Init before any Start", function(world)
	local Loader = world.load("loader/Loader")
	local log = {}
	local function service(name, needs)
		return function()
			return {
				Needs = needs,
				Init = function()
					world.task.wait(1)
					table.insert(log, `{name} init`)
				end,
				Start = function()
					world.task.wait(1)
					table.insert(log, `{name} start`)
				end,
			}
		end
	end
	local folder = services(world, {
		A = service("A", { "C" }),
		B = service("B"),
		C = service("C", { "D" }),
		D = service("D"),
		Plain = function()
			return {}
		end,
	})
	local got
	world.task.spawn(function()
		got = Loader.start(folder)
	end)
	world.pass(60)
	same(table.concat(log, ", ", 1, 4), "D init, C init, A init, B init")
	same(#log, 8)
	same(type(got.Plain), "table")
	same(#world.warnings, 0)
end)

test("loader: names what is wrong", function(world)
	local Loader = world.load("loader/Loader")
	local function needing(...)
		local needs = { ... }
		return function()
			return { Needs = needs }
		end
	end
	local circle = services(world, { A = needing("B"), B = needing("A") })
	fails("circle: A > B > A", Loader.start, circle)
	fails("A needs Q", Loader.start, services(world, { A = needing("Q") }))
	local broken = services(world, {
		Shop = function()
			error("no stock")
		end,
	})
	fails("requiring Shop failed", Loader.start, broken)
	local one = services(world, {
		Bad = function()
			return {
				Start = function()
					error("late trouble")
				end,
			}
		end,
		Good = function()
			return {
				Init = function()
					world.task.wait(15)
				end,
				Start = function()
					table.insert(world.warnings, "good")
				end,
			}
		end,
	})
	world.task.spawn(Loader.start, one)
	world.pass(20)
	same(#world.warnings, 3)
	assert(string.find(world.warnings[1], "Good.Init has not come back", 1, true))
	assert(string.find(world.warnings[2], "Bad.Start failed", 1, true))
end)

-- --- Scheduler -------------------------------------------------------------------------------

test("scheduler: keeps the budget, takes turns, stops listening when idle", function(world)
	local scheduler = world.load("scheduler/Scheduler").new(0.002)
	local done, finished = { a = 0, b = 0 }, 0
	local function work(name)
		return function(pause)
			for _ = 1, 10 do
				world.now += 0.0005 -- what a piece costs
				done[name] += 1
				pause()
			end
		end
	end
	scheduler:Run(work("a"), function()
		finished += 1
	end)
	scheduler:Run(work("b"), function()
		finished += 1
	end)
	same({ world.heartbeat.count, scheduler:Count() }, { 1, 2 })
	world.heartbeat:Fire()
	same(done, { a = 4, b = 0 })
	world.heartbeat:Fire()
	same(done, { a = 4, b = 4 })
	for _ = 1, 4 do
		world.heartbeat:Fire()
	end
	same({ done.a, done.b, finished, world.heartbeat.count }, { 10, 10, 2, 0 })
end)

test("scheduler: failure, cancel, wrong waiting, end", function(world)
	local scheduler = world.load("scheduler/Scheduler").new(0.002)
	local count = 0
	local bad = scheduler:Run(function()
		error("broken")
	end)
	local waits = scheduler:Run(function()
		world.task.wait(1)
	end)
	local job = scheduler:Each({ 1, 2, 3, 4 }, function()
		world.now += 0.01
		count += 1
	end)
	world.heartbeat:Fire()
	same({ bad.Done, waits.Done, count }, { true, true, 1 } :: any)
	assert(string.find(bad.Problem, "broken", 1, true))
	assert(string.find(waits.Problem, "something else", 1, true))
	job:Cancel()
	world.heartbeat:Fire()
	same({ count, scheduler:Count(), world.heartbeat.count }, { 1, 0, 0 })
	scheduler:Run(function() end)
	scheduler:Destroy()
	same(world.heartbeat.count, 0)
end)

-- --- Pool ------------------------------------------------------------------------------------

local function spark(world)
	local part = world.instance("Part", { Name = "Spark" })
	local emitter = world.instance("ParticleEmitter", { Lifetime = { Max = 2 }, TimeScale = 0.5 })
	emitter:SetAttribute("EmitCount", 30)
	emitter.Parent = part
	return part
end

test("pool: uses again, keeps not too many, resets, forgets what was destroyed", function(world)
	local folder = world.instance("Folder")
	local resets = 0
	local pool = world.load("pool/Pool").new(spark(world), {
		parent = folder,
		size = 1,
		keep = 2,
		reset = function()
			resets += 1
		end,
	})
	same({ pool:Counts() }, { 0, 1 })
	local a, b, c = pool:Take("here"), pool:Take(), pool:Take()
	same({ a.Pivot, #folder:GetChildren(), pool:Counts() }, { "here", 3, 3, 0 } :: any)
	pool:Give(a)
	pool:Give(a) -- twice: once counts
	pool:Give(b)
	pool:Give(c)
	same({ resets, c._gone, a.Parent == nil, pool:Counts() }, { 2, true, true, 0, 2 } :: any)
	b:Destroy() -- by somebody else
	same({ pool:Counts() }, { 0, 1 })
	assert(pool:Take() == a)
	pool:Destroy()
	pool:Give(a)
	same(a._gone, true)
	fails("destroyed", pool.Take, pool)
end)

test(
	"pool: a burst comes back by itself, an old timer does not take it from its new user",
	function(world)
		local pool =
			world.load("pool/Pool").new(spark(world), { parent = world.instance("Folder") })
		local item = pool:Burst("there")
		same(item.ParticleEmitter.Emitted, 30)
		world.pass(3.9)
		same({ pool:Counts() }, { 1, 0 })
		world.pass(0.2)
		same({ pool:Counts() }, { 0, 1 })
		pool:Burst("one")
		world.pass(1)
		pool:Give(item)
		assert(pool:Take() == item)
		world.pass(10)
		same({ pool:Counts() }, { 1, 0 })
	end
)

-- --- Net -------------------------------------------------------------------------------------

test("net: only checked values reach the handler", function(world)
	local Net = world.load("net/Net")
	local got, rejected = {}, {}
	Net.OnReject = function(player, name, why)
		table.insert(rejected, `{player.Name} {name} {why}`)
	end
	local buy = Net.toServer("Buy", function(item, count)
		return Net.string(item, 10), Net.integer(count, 1, 99)
	end, { rate = 100 })
	buy:Handle(function(player, ...)
		table.insert(got, { player.Name, ... })
	end)
	fails("handler already", buy.Handle, buy, print)
	fails("two remotes", Net.toServer, "Buy", print)
	world.localPlayer = world.join(1)
	buy:Fire("Sword", 2, "too much")
	for _, bad in
		{
			{ "Sword", 0 },
			{ "Sword", 1.5 },
			{ "Sword", 0 / 0 },
			{ "Sword", math.huge },
			{ "Sword" },
			{ 5, 1 },
			{ "a very long name", 1 },
			{ "\255", 1 },
			{ {}, {} },
		}
	do
		buy:Fire(table.unpack(bad, 1, 2))
	end
	same(got, { { "P1", "Sword", 2 } } :: any)
	same(#rejected, 9)
	assert(string.match(rejected[1], "^P1 Buy .*number out of range$"))
end)

test("net: each player has a limit of their own, and leaves nothing behind", function(world)
	local Net = world.load("net/Net")
	local count = {}
	local jump = Net.toServer("Jump", function() end, { rate = 2, burst = 5 })
	jump:Handle(function(player)
		count[player.Name] = (count[player.Name] or 0) + 1
	end)
	local a, b = world.join(1), world.join(2)
	local function send(player, times)
		world.localPlayer = player
		for _ = 1, times do
			jump:Fire()
		end
	end
	send(a, 100)
	send(b, 1)
	same(count, { P1 = 5, P2 = 1 })
	world.pass(1.1)
	send(a, 100)
	same(count.P1, 7)
	world.leave(a)
	send(a, 5) -- still on its way when they left
	same(count.P1, 7)
end)

test("net: a request answers, refuses, and survives a handler that fails", function(world)
	local Net = world.load("net/Net")
	local price = Net.request("Price", function(name)
		return Net.oneOf(name, { "Sword", "Bow" })
	end)
	price:Handle(function(_, name)
		assert(name ~= "Bow", "no price")
		return 10, nil, "gold"
	end)
	world.localPlayer = world.join(1)
	same(table.pack(price:Call("Sword")), table.pack(true, 10, nil, "gold"))
	same({ price:Call("Cow") }, { false, "refused" } :: any)
	same({ price:Call("Bow") }, { false, "no answer" } :: any)
end)

test("net: the checks for lists, places and instances; to the client", function(world)
	local Net = world.load("net/Net")
	local function name(value)
		return Net.string(value, 5)
	end
	same(Net.list({ "a", "b", extra = 1 }, 3, name), { "a", "b" })
	fails("too long", Net.list, { "a", "b" }, 1, name)
	fails("not a string", Net.list, { 1 }, 1, name)
	same(Net.optional(nil, name), nil)
	fails("out of range", Net.number, 0 / 0, 0, 1)
	near(Net.vector(Vector3.new(1, 0, 0), 2), Vector3.new(1, 0, 0))
	fails("too long", Net.vector, Vector3.new(3, 0, 0), 2)
	fails("too long", Net.vector, Vector3.new(0 / 0, 0, 0), 2)
	local map, part = world.instance("Folder"), world.instance("Part")
	fails("another place", Net.instance, part, "Part", map)
	part.Parent = map
	assert(Net.instance(part, "Part", map) == part)
	fails("another class", Net.player, part)
	local coins, got = Net.toClient("Coins"), {}
	coins:Connect(function(...)
		table.insert(got, { ... })
	end)
	coins:Fire(world.join(1), 5)
	coins:FireAll(6)
	same(got, { { 5 }, { 6 } })
	Net.toServer("Buy", print)
	-- A client finds what the server made, and says it when there is nothing.
	world.isServer = false
	local client = world.load("net/Net")
	assert(client.toClient("Coins")._remote == coins._remote)
	local buy = client.toServer("Buy", print)
	fails("on the server", buy.Handle, buy, print)
	local problem
	world.task.spawn(function()
		problem = select(2, pcall(client.toClient, "Nothing"))
	end)
	world.pass(40)
	assert(string.find(problem, "has not made the remote Nothing", 1, true))
end)

-- --- PlayerStore -----------------------------------------------------------------------------

-- A DataStore that can fail, be slow, write and then report a failure, and ask twice.
local function dataStore(world, shared: any?)
	local store = shared or { records = {}, calls = 0 }
	store.UpdateAsync = function(self, key, transform)
		store.calls += 1
		world.task.wait(store.slow or 0.05)
		local problem = store.problem and store.problem(store.calls)
		if problem and problem ~= "502: written, but the answer is lost" then
			error(problem, 0)
		end
		local text = store.records[key]
		if store.twice then
			transform(text and serde.decode("json", text)) -- another server was faster
		end
		local new, users = transform(text and serde.decode("json", text))
		if new ~= nil then
			store.records[key] = serde.encode("json", new)
			store.users = users
		end
		if problem then
			error(problem, 0)
		end
		return new
	end
	store.read = function(id)
		return serde.decode("json", store.records[`Player_{id}`])
	end
	return store
end

local function start(world, options: any?)
	local PlayerStore = world.load("player-store/PlayerStore")
	local given = { name = "Players", template = { coins = 0, bag = { size = 5 }, items = {} } }
	for key, value in options or {} do
		given[key] = value
	end
	local store = PlayerStore.new(given)
	local loaded = {}
	store:Start(function(player, profile)
		loaded[player.UserId] = profile
	end)
	return store, loaded
end

test("player store: new player, saves on leaving, comes back, template grows", function(world)
	world.dataStore = dataStore(world)
	local store, loaded = start(world)
	local player = world.join(1)
	same(store:Get(player) == nil, true)
	world.pass(1)
	assert(loaded[1] == store:Get(player))
	loaded[1].Data.coins = 7
	table.insert(loaded[1].Data.items, "Sword")
	world.leave(player)
	world.pass(1)
	same({ store:Get(player) == nil, loaded[1].Active }, { true, false })
	local record = world.dataStore.read(1)
	same({ record.data.coins, record.session == nil, record.version }, { 7, true, 1 } :: any)
	same(world.dataStore.users, { 1 })

	local other = World.new()
	other.dataStore = dataStore(other, world.dataStore)
	local _, again =
		start(other, { template = { coins = 0, bag = { size = 5, gold = 1 }, items = { "none" } } })
	other.join(1)
	other.pass(1)
	same(again[1].Data, { coins = 7, bag = { size = 5, gold = 1 }, items = { "Sword" } })
end)

test("player store: tries again, and gives new data to nobody when reading fails", function(world)
	world.dataStore = dataStore(world)
	world.dataStore.problem = function(call)
		return if call <= 3 then "502: busy" else nil
	end
	local store, loaded = start(world)
	world.join(1)
	world.pass(30)
	assert(loaded[1])
	world.dataStore.problem = function()
		return "502: down"
	end
	local calls = world.dataStore.calls
	local player = world.join(2)
	world.pass(60)
	same({ loaded[2] == nil, player.Kicked ~= nil }, { true, true })
	same(world.dataStore.calls - calls, 5)
	same(world.dataStore.records.Player_2, nil)
	-- What cannot get better is not tried again.
	world.dataStore.problem = function()
		return "104: Cannot store"
	end
	calls = world.dataStore.calls
	same(store:Get(world.players:FindFirstChild("P1")) ~= nil, true)
	world.task.spawn(function()
		same(loaded[1]:Save(), false)
	end)
	world.pass(5)
	same({ world.dataStore.calls - calls, loaded[1].Active }, { 1, true } :: any)
end)

test("player store: one server at a time", function(world)
	local shared = dataStore(world)
	world.dataStore = shared
	local lost = {}
	local _, first = start(world, {
		onLost = function(_, reason)
			table.insert(lost, reason)
		end,
	})
	world.join(1)
	world.pass(1)
	first[1].Data.coins = 100
	-- The player is on a second server while the first still has the record.
	local second = World.new()
	second.now = world.now
	second.dataStore = dataStore(second, shared)
	local _, there = start(second)
	second.join(1)
	second.pass(20)
	same(there[1] == nil, true)
	second.pass(30) -- the first one seems to have crashed
	assert(there[1])
	there[1].Data.coins = 1
	-- It had not: what it writes now must not arrive.
	shared.UpdateAsync = dataStore(world, shared).UpdateAsync
	local saved
	world.task.spawn(function()
		saved = first[1]:Save()
	end)
	world.pass(1)
	same({ saved, first[1].Active, lost }, { false, false, { "lost" } } :: any)
	same(shared.read(1).data.coins, 0)
end)

test("player store: leaves the record to the next server at once", function(world)
	local shared = dataStore(world)
	world.dataStore = shared
	local _, first = start(world)
	local player = world.join(1)
	world.pass(1)
	first[1].Data.coins = 3
	world.leave(player)
	world.pass(1)
	local second = World.new()
	second.now = world.now
	second.dataStore = dataStore(second, shared)
	local _, there = start(second)
	second.join(1)
	second.pass(0.2)
	same(there[1].Data.coins, 3)
end)

test("player store: a write whose answer was lost, and a transform that runs twice", function(world)
	world.dataStore = dataStore(world)
	local lost = {}
	local _, loaded = start(world, {
		onLost = function(_, reason)
			table.insert(lost, reason)
		end,
	})
	world.dataStore.twice = true
	local answers = 0
	world.dataStore.problem = function()
		answers += 1
		return if answers % 2 == 1 then "502: written, but the answer is lost" else nil
	end
	local player = world.join(1)
	world.pass(5)
	loaded[1].Data.coins = 4
	world.leave(player)
	world.pass(5)
	same({ lost, #world.warnings }, { {}, 0 } :: any)
	same(world.dataStore.read(1).data.coins, 4)
end)

test("player store: leaving while it loads frees the record", function(world)
	world.dataStore = dataStore(world)
	world.dataStore.slow = 3
	local _, loaded = start(world)
	local player = world.join(1)
	world.pass(1)
	world.leave(player)
	world.pass(10)
	same({ loaded[1] == nil, world.dataStore.read(1).session == nil }, { true, true })
end)

test("player store: closing saves everybody in time, also while the store is ill", function(world)
	world.dataStore = dataStore(world)
	local calls = 0
	local _, loaded = start(world)
	for id = 1, 20 do
		world.join(id)
	end
	world.pass(1)
	for id = 1, 20 do
		loaded[id].Data.coins = id
	end
	world.dataStore.slow = 1
	world.dataStore.problem = function()
		calls += 1
		return if calls <= 80 then "502: busy" else nil
	end
	world.close()
	assert(world.closedAfter < 26, `took {world.closedAfter}`)
	for id = 1, 20 do
		local record = world.dataStore.read(id)
		same({ record.data.coins, record.session == nil }, { id, true } :: any)
	end
end)

test("player store: saves now and then, in order, also when a caller is cancelled", function(world)
	world.dataStore = dataStore(world)
	local kept = 0
	local _, loaded = start(world, {
		onSave = function(_, profile)
			kept += 1
			profile.Data.kept = kept
		end,
	})
	local player = world.join(1)
	world.pass(1)
	loaded[1].Data.coins = 1
	world.pass(200)
	same(world.dataStore.read(1).data.coins, 1)
	world.dataStore.slow = 2
	local caller = world.task.spawn(function()
		loaded[1]:Save()
	end)
	local results = {}
	world.task.spawn(function()
		table.insert(results, loaded[1]:Save())
	end)
	world.pass(1)
	world.task.cancel(caller)
	loaded[1].Data.coins = 2
	world.pass(5)
	same(results, { true })
	world.dataStore.slow = 0.05
	loaded[1].Data.coins = 3
	world.leave(player)
	world.pass(1)
	local record = world.dataStore.read(1)
	same({ record.data.coins, record.data.kept == kept }, { 3, true } :: any)
	local calls = world.dataStore.calls
	world.pass(1000)
	same(world.dataStore.calls, calls)
end)

test("player store: old versions move up, newer and broken ones stay as they are", function(world)
	world.dataStore = dataStore(world)
	local records = world.dataStore.records
	records.Player_1 = serde.encode("json", { version = 1, time = 0, data = { money = 9 } })
	records.Player_2 = serde.encode("json", { version = 9, time = 0, data = { coins = 9 } })
	records.Player_3 = serde.encode("json", { version = 1, time = 0, data = { money = "?" } })
	records.Player_4 = serde.encode("json", { money = 4 })
	local newer = records.Player_2
	local lost = {}
	local _, loaded = start(world, {
		migrations = {
			function(data)
				data.coins = data.money + 0
				data.money = nil
				return data
			end,
			function(data)
				data.coins *= 10
				return data
			end,
		},
		onLost = function(player, reason)
			lost[player.Name] = reason
		end,
	})
	for id = 1, 5 do
		world.join(id)
	end
	world.pass(1)
	same({ loaded[1].Data.coins, loaded[1].Data.bag.size }, { 90, 5 })
	same({ loaded[4].Data.coins, loaded[5].Data.coins }, { 40, 0 })
	same(lost, { P2 = "newer", P3 = "broken" })
	same(records.Player_2, newer)
	local broken = world.dataStore.read(3)
	same({ broken.data.money, broken.session == nil }, { "?", true } :: any)
	world.leave(world.players:FindFirstChild("P1"))
	world.pass(1)
	same(world.dataStore.read(1).version, 3)
end)

test("player store: the memory source keeps copies", function(world)
	local PlayerStore = world.load("player-store/PlayerStore")
	local memory = PlayerStore.memory()
	local _, loaded = start(world, { source = memory })
	local player = world.join(1)
	loaded[1].Data.coins = 5
	same(
		select(
			"#",
			memory:UpdateAsync("Player_1", function(stored)
				same(stored.data.coins, 0)
				return nil
			end)
		),
		1
	)
	world.leave(player)
	world.join(1)
	same(loaded[1].Data.coins, 5)
end)

print(`{ran} tests, {failed} failed`)
process.exit(if failed == 0 then 0 else 1)
