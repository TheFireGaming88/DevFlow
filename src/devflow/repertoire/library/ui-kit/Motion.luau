--!strict
--[[
	Motion: springs and timelines for interfaces, from one connection that ends when nothing moves.

	Motion.to(frame, { Position = UDim2.new(...) }, { f = 2.4, z = 0.55 })
	A spring takes over from wherever the property is and keeps its speed, so a hover that is
	interrupted never jumps. f: swings a second (how fast), z: damping (1: no overshoot, 0.5: lively).
	Players who asked for less motion get short fades: nothing travels, grows or shakes.
]]

local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")

export type Feel = { f: number?, z: number?, delay: number?, steps: number?, done: (() -> ())? }
type Task = { start: number, step: (now: number) -> boolean, done: (() -> ())? }

local Motion = {}

local running: { [any]: Task } = {}
local springs: { [Instance]: { [string]: any } } = {}
local link: RBXScriptConnection? = nil

-- What the preview pages use too: how far a spring is after `t` seconds, from 0 to 1.
function Motion.spring(t: number, f: number?, z: number?): number
	if t <= 0 then
		return 0
	end
	local w, damp = 2 * math.pi * (f or 2.4), z or 0.55
	if damp >= 1 then
		return 1 - math.exp(-w * t) * (1 + w * t)
	end
	local d = w * math.sqrt(1 - damp * damp)
	return 1 - math.exp(-damp * w * t) * (math.cos(d * t) + damp * w / d * math.sin(d * t))
end

function Motion.reduced(): boolean
	local ok, wanted = pcall(function()
		return (GuiService :: any).ReducedMotionEnabled
	end)
	return ok and wanted == true
end

local function tick(): ()
	local now = os.clock()
	for key, job in table.clone(running) do
		if now >= job.start and running[key] == job and job.step(now - job.start) then
			running[key] = nil
			if job.done then
				job.done()
			end
		end
	end
	if link and next(running) == nil then
		link:Disconnect()
		link = nil
	end
end

local function add(key: any, delay: number?, step: (number) -> boolean, done: (() -> ())?): ()
	running[key] = { start = os.clock() + (delay or 0), step = step, done = done }
	if not link then
		link = RunService.PreRender:Connect(tick)
	end
end

local function open(value: any): { number }
	local kind = typeof(value)
	if kind == "number" then
		return { value }
	elseif kind == "UDim2" then
		return { value.X.Scale, value.X.Offset, value.Y.Scale, value.Y.Offset }
	elseif kind == "Vector2" then
		return { value.X, value.Y }
	elseif kind == "Color3" then
		return { value.R, value.G, value.B }
	end
	error(`Motion cannot move a {kind}`)
end
local function close(kind: string, n: { number }): any
	if kind == "number" then
		return n[1]
	elseif kind == "UDim2" then
		return UDim2.new(n[1], n[2], n[3], n[4])
	elseif kind == "Vector2" then
		return Vector2.new(n[1], n[2])
	end
	return Color3.new(math.clamp(n[1], 0, 1), math.clamp(n[2], 0, 1), math.clamp(n[3], 0, 1))
end

local STILL = { Position = true, Size = true, Rotation = true, Scale = true, Offset = true }

function Motion.stop(object: Instance): ()
	for _, state in springs[object] or {} do
		running[state] = nil
	end
	springs[object] = nil
end

-- Springs every property of `goals` from where it is now.
function Motion.to(object: Instance, goals: { [string]: any }, feel: Feel?): ()
	local how: Feel = feel or {}
	local mine = springs[object]
	if not mine then
		mine = {}
		springs[object] = mine
		object.Destroying:Once(function()
			Motion.stop(object)
		end)
	end
	local w, z = 2 * math.pi * (how.f or 2.4), math.min(how.z or 0.55, 0.999)
	local d, reduced, left = w * math.sqrt(1 - z * z), Motion.reduced(), 0
	for name, goal in goals do
		local kind, to = typeof(goal), open(goal)
		local old = mine[name]
		local state = { speed = if old then old.speed else table.create(#to, 0) }
		if old then
			running[old] = nil
		end
		mine[name] = state
		left += 1
		local from: { number }?, last = nil, 0
		local swift = table.clone(state.speed)
		add(state, how.delay, function(t)
			local start = from or open((object :: any)[name])
			from = start
			if reduced then
				local p = if STILL[name] then 1 else math.min(1, t / 0.12)
				local now = table.create(#to, 0)
				for i, b in to do
					now[i] = start[i] + (b - start[i]) * p
				end
				(object :: any)[name] = close(kind, now)
				return p >= 1
			end
			if how.steps then
				t = math.floor(t * how.steps) / how.steps
			end
			local fall, c, s = math.exp(-z * w * t), math.cos(d * t), math.sin(d * t)
			local now, rest = table.create(#to, 0), 0
			for i, b in to do
				local gap = start[i] - b
				local k = (swift[i] + z * w * gap) / d
				now[i] = b + fall * (gap * c + k * s)
				state.speed[i] = fall * ((k * d - z * w * gap) * c - (gap * d + z * w * k) * s)
				rest = math.max(rest, fall * (math.abs(gap) + math.abs(k)))
			end
			last = t
			local over = rest < 0.0008 or last > 4
			(object :: any)[name] = if over then goal else close(kind, now)
			return over
		end, function()
			if mine[name] == state then
				mine[name] = nil
			end
			left -= 1
			if left == 0 and how.done then
				how.done()
			end
		end)
	end
end

-- fn(p) from 0 to 1 over `seconds`; returns a function that ends it early.
function Motion.run(seconds: number, fn: (p: number) -> (), delay: number?, done: (() -> ())?): () -> ()
	local key = {}
	add(key, delay, function(t)
		local p = if seconds <= 0 then 1 else math.min(1, t / seconds)
		fn(p)
		return p >= 1
	end, done)
	return function()
		running[key] = nil
	end
end

-- fn(t) in every frame until the returned function is called; still when motion is reduced.
function Motion.loop(fn: (t: number) -> ()): () -> ()
	local key = {}
	if Motion.reduced() then
		fn(0)
		return function() end
	end
	add(key, 0, function(t)
		fn(t)
		return false
	end)
	return function()
		running[key] = nil
	end
end

function Motion.out(p: number): number
	return 1 - (1 - p) ^ 3
end

-- 0.35 s of a trembling that dies away, for a purchase that failed.
local shaking: { [GuiObject]: boolean } = {}
function Motion.shake(object: GuiObject, strength: number?): ()
	if Motion.reduced() or shaking[object] then
		return
	end
	shaking[object] = true
	local home, by = object.Position, strength or 10
	Motion.run(0.35, function(p)
		object.Position = if p >= 1 then home else home + UDim2.fromOffset(math.sin(p * 38) * by * (1 - p) ^ 2, 0)
	end, 0, function()
		shaking[object] = nil
	end)
end

-- How many things move now: 0 means that no connection is open either.
function Motion.busy(): number
	local n = 0
	for _ in running do
		n += 1
	end
	return n
end

return Motion
