--!strict
-- Buildings: ways, lights, ruins, houses, towers, city blocks and wrecks, all made of blocks.
-- The front of a piece (door, sign, steps) looks along the LookVector (-Z) of its frame.

local Core = require(script.Parent.Core)

type Pen = Core.Pen
type Ramp = Core.Ramp

local block, tint, between, chance = Core.block, Core.tint, Core.between, Core.chance
local ramps = Core.ramps
local v3 = Vector3.new
local NEON = Enum.Material.Neon

local Buildings = {}

-- A smooth wave between -1 and 1 for what is broken off or missing.
local function wave(a: number, b: number, seed: number): number
	return math.clamp(math.noise(a + 0.37, b, seed * 1.7) * 1.9, -1, 1)
end

-- Ways -------------------------------------------------------------------------------------

export type StairOptions = Core.Common & { width: number?, rise: number?, run: number?, steps: number?, ramp: Ramp?, rail: Ramp?, open: boolean?, material: Enum.Material? }

-- Steps that climb away from the front. Each is laid of two or three uneven blocks.
function Buildings.stairs(parent: Instance, at: CFrame, options: StairOptions?): Model
	local o: StairOptions = options or {}
	local pen = Core.open("Stairs", o, 300)
	local wide, rise, run, steps = o.width or 8, o.rise or 0.8, o.run or 1.6, o.steps or 10
	local ramp = o.ramp or ramps.stone
	for i = 0, steps - 1 do
		local x, pieces = -wide / 2, pen.random:NextInteger(2, 3)
		for n = 1, pieces do
			local w = if n == pieces then wide / 2 - x else wide / pieces * between(pen, 0.75, 1.2)
			local tall = if o.open then rise * 0.7 else rise * between(pen, 1.3, 1.9)
			local frame = at * CFrame.new(x + w / 2, (i + 1) * rise - tall / 2 + between(pen, -0.05, 0.05), (i + 0.5) * run + between(pen, -0.08, 0.08))
			block(pen, "solid", v3(w * 0.98, tall, run * 1.22), frame * Core.loose(pen, 1), tint(pen, ramp, 0.55, 0.35), o.material)
			x += w
		end
		if not o.open then
			for side = -1, 1, 2 do -- cheeks that step up beside it
				local tall = rise * between(pen, 1.7, 2.6)
				block(pen, "solid", v3(1, tall, run * 1.05), at * CFrame.new(side * (wide / 2 + 0.4), (i + 1) * rise - tall / 2 + 0.5, (i + 0.5) * run), tint(pen, ramp, 0.35, 0.25), o.material)
			end
		end
	end
	if o.rail then
		for side = -1, 1, 2 do
			local x, high = side * (wide / 2 + (if o.open then -0.2 else 0.4)), 3.4
			for i = 0, steps, 3 do
				local foot = v3(x, i * rise, (i + 0.5) * run)
				Core.limb(pen, at, { foot, foot + v3(0, high, 0) }, 0.2, 0.16, o.rail, { loose = 2 })
			end
			Core.limb(pen, at, { v3(x, high, 0), v3(x, steps * rise + high, (steps + 0.5) * run) }, 0.18, 0.18, o.rail, { loose = 0 })
		end
	end
	return Core.close(pen, parent, at)
end

export type BridgeOptions = Core.Common & { width: number?, sag: number?, plank: number?, ramp: Ramp?, rope: Ramp?, post: Ramp?, missing: number?, lanterns: Color3? }

-- A rope bridge between two points of the world: planks of uneven length, ropes, ties, posts.
function Buildings.bridge(parent: Instance, from: Vector3, to: Vector3, options: BridgeOptions?): Model
	local o: BridgeOptions = options or {}
	local pen = Core.open("Bridge", o, 700)
	local wide, plank = o.width or 6, o.plank or 1.1
	local ramp, rope, post = o.ramp or ramps.wood, o.rope or ramps.sand, o.post or o.ramp or ramps.wood
	local way = to - from
	local long = way.Magnitude
	local sag = o.sag or long * 0.1
	local level = Vector3.new(way.X, 0, way.Z).Unit
	local side = level:Cross(Vector3.yAxis)
	local function deck(t: number): Vector3
		return from + way * t - v3(0, 4 * sag * t * (1 - t), 0)
	end
	local count = math.floor(long / plank)
	for i = 0, count - 1 do
		if not chance(pen, o.missing or 0.04) then
			local a, b = deck(i / count), deck((i + 1) / count)
			local x = (side + v3(0, between(pen, -0.03, 0.03), 0)).Unit
			local z = -(b - a).Unit
			local frame = CFrame.fromMatrix((a + b) / 2, x, z:Cross(x).Unit) * Core.loose(pen, 2.4)
			local size = v3(wide * between(pen, 0.9, 1.12), between(pen, 0.26, 0.42), plank * between(pen, 0.72, 0.9))
			block(pen, "solid", size, frame * CFrame.new(between(pen, -0.25, 0.25), 0, 0), tint(pen, ramp, 0.6, 0.4), Enum.Material.WoodPlanks)
		end
	end
	local pieces = math.max(8, math.floor(long / 2.6))
	for edge = -1, 1, 2 do
		local out = side * (edge * wide * 0.5)
		local low, top = {}, {}
		for i = 0, pieces do
			local t = i / pieces
			table.insert(low, deck(t) + out - v3(0, 0.25, 0))
			table.insert(top, deck(t) + out * 1.06 + v3(0, 3.1 + 0.9 * (2 * t - 1) ^ 2, 0))
		end
		Core.limb(pen, CFrame.identity, low, 0.16, 0.16, rope, { kind = "detail", loose = 1 })
		Core.limb(pen, CFrame.identity, top, 0.17, 0.17, rope, { kind = "detail", loose = 1 })
		for i = 1, pieces - 1 do
			Core.limb(pen, CFrame.identity, { low[i + 1], top[i + 1] }, 0.09, 0.09, rope, { kind = "detail", loose = 3 })
			if o.lanterns and i % 4 == 2 then
				local lamp = block(pen, "detail", v3(0.6, 0.8, 0.6), CFrame.new(top[i + 1] - v3(0, 0.8, 0)) * Core.loose(pen, 8), o.lanterns, NEON)
				block(pen, "detail", v3(0.8, 0.2, 0.8), CFrame.new(top[i + 1] - v3(0, 0.3, 0)), post[1])
				if i % 8 == 2 then
					Core.lamp(lamp, o.lanterns, 14, 1.2)
				end
			end
		end
		for _, foot in { from, to } do
			local base = foot + out * 1.1
			Core.limb(pen, CFrame.identity, { base - v3(0, 2, 0), base + v3(0, 4.7, 0) }, 0.5, 0.42, post, { kind = "solid", loose = 3 })
			block(pen, "detail", v3(1.3, 0.35, 1.3), CFrame.new(base + v3(0, 4.7, 0)) * Core.loose(pen, 8), tint(pen, post, 0.8))
			block(pen, "detail", v3(1.12, 0.5, 1.12), CFrame.new(base + v3(0, 3.7, 0)) * Core.loose(pen, 5), tint(pen, rope, 0.5))
		end
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

export type PathOptions = Core.Common & { width: number?, stone: number?, ramp: Ramp?, edge: Ramp?, material: Enum.Material? }

-- Flagstones along the points (in the space of the frame), wider or narrower, with an edge.
function Buildings.path(parent: Instance, at: CFrame, points: { Vector3 }, options: PathOptions?): Model
	local o: PathOptions = options or {}
	local pen = Core.open("Path", o, 500)
	local wide, stone, ramp = o.width or 6, o.stone or 2.2, o.ramp or ramps.sand
	local line = Core.curve(points, 24)
	local long, x = Core.lengthOf(line), 0
	while x < long do
		local deep = stone * between(pen, 0.7, 1.2)
		local point, way = Core.walk(line, x + deep / 2)
		local base = at * CFrame.fromMatrix(point, Vector3.yAxis:Cross(way).Unit * -1, Vector3.yAxis)
		local side = -wide / 2 * between(pen, 0.85, 1.1)
		while side < wide / 2 do
			local w = stone * between(pen, 0.6, 1.4)
			local frame = base * CFrame.new(side + w / 2, between(pen, -0.02, 0.14), between(pen, -0.2, 0.2)) * Core.turn(between(pen, -1.5, 1.5), between(pen, -9, 9), between(pen, -1.5, 1.5))
			block(pen, "solid", v3(w * 0.93, 0.5, deep * 0.94), frame, tint(pen, ramp, 0.6, 0.35), o.material)
			side += w
		end
		if o.edge then
			for edge = -1, 1, 2 do
				if chance(pen, 0.6) then
					local s = between(pen, 0.6, 1.3)
					block(pen, "shape", v3(s, s * 0.8, s * 1.2), base * CFrame.new(edge * (wide / 2 + 0.5), 0.2, 0) * Core.loose(pen, 16), tint(pen, o.edge, 0.5, 0.4))
				end
			end
		end
		x += deep
	end
	return Core.close(pen, parent, at)
end

export type FenceOptions = Core.Common & { height: number?, kind: ("picket" | "rail" | "iron")?, ramp: Ramp?, gap: number? }

function Buildings.fence(parent: Instance, at: CFrame, points: { Vector3 }, options: FenceOptions?): Model
	local o: FenceOptions = options or {}
	local pen = Core.open("Fence", o, 400)
	local kind = o.kind or "picket"
	local high = o.height or (if kind == "iron" then 5 else 3.2)
	local ramp = o.ramp or (if kind == "iron" then ramps.iron else ramps.wood)
	local gap = o.gap or (if kind == "picket" then 0.95 elseif kind == "iron" then 1.1 else 5)
	local long, x, n = Core.lengthOf(points), 0, 0
	while x <= long do
		local foot, way = Core.walk(points, x)
		local base = CFrame.fromMatrix(foot, way, Vector3.yAxis)
		local post = kind == "rail" or n % 6 == 0
		local tall = high * (if post then 1.12 else between(pen, 0.84, 1))
		local size = if post then v3(0.62, tall, 0.62) elseif kind == "iron" then v3(0.18, tall, 0.18) else v3(gap * 0.7, tall, 0.22)
		local stake = at * base * Core.loose(pen, if kind == "iron" then 1.5 else 3) * CFrame.new(0, tall / 2 - 0.2, 0)
		block(pen, if post then "solid" else "shape", size, stake, tint(pen, ramp, 0.6, 0.35))
		block(pen, "detail", if kind == "iron" then v3(0.34, 0.5, 0.34) else v3(size.X * 0.66, 0.3, size.Z * 1.05), stake * CFrame.new(0, tall / 2 + 0.1, 0) * Core.turn(0, 45 * (if kind == "iron" then 1 else 0), 0), tint(pen, ramp, 0.85))
		local step = if kind == "rail" then gap else gap * between(pen, 0.94, 1.06)
		if x + step <= long + 0.01 then
			local nextFoot = Core.walk(points, x + step)
			for _, y in { 0.34, 0.74 } do
				local up = v3(0, high * y, 0)
				Core.limb(pen, at, { foot + up, nextFoot + up }, if kind == "iron" then 0.09 else 0.17, if kind == "iron" then 0.09 else 0.15, ramp, { loose = if kind == "rail" then 3 else 1 })
			end
		end
		x += step
		n += 1
	end
	return Core.close(pen, parent, at)
end

export type ChainOptions = Core.Common & { sag: number?, size: number?, ramp: Ramp? }

-- A chain between two points of the world: links of four bars, every second one turned.
function Buildings.chain(parent: Instance, from: Vector3, to: Vector3, options: ChainOptions?): Model
	local o: ChainOptions = options or {}
	local pen = Core.open("Chain", o, 600)
	local size, ramp = o.size or 1.6, o.ramp or ramps.iron
	local sag = o.sag or (to - from).Magnitude * 0.12
	local line = {}
	for i = 0, 24 do
		local t = i / 24
		table.insert(line, from + (to - from) * t - v3(0, 4 * sag * t * (1 - t), 0))
	end
	local long, x, n = Core.lengthOf(line), 0, 0
	while x < long do
		local a, b = Core.walk(line, x), Core.walk(line, math.min(x + size * 1.4, long))
		if (b - a).Magnitude < 0.05 then
			break
		end
		local link = Core.along(a, b) * Core.turn(0, (n % 2) * 90 + between(pen, -12, 12), 0)
		local bar = size * 0.24
		for side = -1, 1, 2 do
			block(pen, "shape", v3(bar, size * 1.5, bar), link * CFrame.new(side * size * 0.38, 0, 0), tint(pen, ramp, 0.5, 0.4))
			block(pen, "detail", v3(size * 0.98, bar, bar * 1.05), link * CFrame.new(0, side * size * 0.72, 0), tint(pen, ramp, 0.7, 0.3))
		end
		x += size * 1.16
		n += 1
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

export type CableOptions = Core.Common & { sag: number?, thick: number?, bulbs: Ramp?, ramp: Ramp? }

-- A dark cable that hangs through; with `bulbs` small lights along it.
function Buildings.cable(parent: Instance, from: Vector3, to: Vector3, options: CableOptions?): Model
	local o: CableOptions = options or {}
	local pen = Core.open("Cable", o, 120)
	local sag, line = o.sag or (to - from).Magnitude * 0.1, {}
	for i = 0, 14 do
		local t = i / 14
		table.insert(line, from + (to - from) * t - v3(0, 4 * sag * t * (1 - t), 0))
	end
	Core.limb(pen, CFrame.identity, line, o.thick or 0.1, o.thick or 0.1, o.ramp or ramps.iron, { kind = "detail", loose = 0 })
	if o.bulbs then
		for i = 2, #line - 1 do
			block(pen, "detail", v3(0.42, 0.55, 0.42), CFrame.new(line[i] - v3(0, 0.4, 0)) * Core.loose(pen, 12), tint(pen, o.bulbs, 0.5, 0.5), NEON)
		end
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

-- Lights -----------------------------------------------------------------------------------

export type LanternOptions = Core.Common & {
	style: ("post" | "stone" | "hanging" | "street")?,
	height: number?,
	glow: Color3?,
	range: number?,
	brightness: number?,
	ramp: Ramp?,
	chain: number?, -- length above a hanging lantern
}

-- The glowing core sits in a frame of four bars under a stepped roof, so the light has a source.
local function lanternBox(pen: Pen, at: CFrame, size: number, ramp: Ramp, glow: Color3): Part?
	local core = block(pen, "shape", v3(size * 0.62, size * 0.86, size * 0.62), at, glow, NEON)
	for i = 0, 3 do
		local corner = at * Core.turn(0, i * 90, 0) * CFrame.new(size * 0.4, 0, size * 0.4)
		block(pen, "detail", v3(size * 0.15, size * 1.05, size * 0.15), corner, tint(pen, ramp, 0.4))
		block(pen, "detail", v3(size * 0.66, size * 0.08, size * 0.08), at * Core.turn(0, i * 90, 0) * CFrame.new(0, 0, size * 0.36), tint(pen, ramp, 0.6))
	end
	for n, lid in { { 1.06, -0.56, 0.16 }, { 1.4, 0.58, 0.16 }, { 1, 0.72, 0.16 }, { 0.5, 0.86, 0.16 } } do
		block(pen, "detail", v3(size * lid[1], size * lid[3], size * lid[1]), at * CFrame.new(0, size * lid[2], 0) * Core.turn(0, between(pen, -3, 3), 0), tint(pen, ramp, 0.25 + n * 0.15, 0.1))
	end
	return core
end

function Buildings.lantern(parent: Instance, at: CFrame, options: LanternOptions?): Model
	local o: LanternOptions = options or {}
	local pen = Core.open("Lantern", o, 80)
	local style = o.style or "post"
	local glow, ramp = o.glow or Color3.fromHex("#ffb45a"), o.ramp or (if style == "stone" then ramps.stone elseif style == "street" then ramps.iron else ramps.wood)
	local high = o.height or (if style == "stone" then 5 elseif style == "street" then 13 else 9)
	local core: Part?
	if style == "hanging" then
		local long = o.chain or 3
		Core.limb(pen, at, { v3(0, long, 0), v3(0, 0.6, 0) }, 0.1, 0.1, ramps.iron, { kind = "detail" })
		core = lanternBox(pen, at * CFrame.new(0, -0.4, 0), high * 0.18, ramp, glow)
	elseif style == "stone" then
		for n, ring in { { 0.52, 0.06, 0.12 }, { 0.4, 0.16, 0.1 }, { 0.2, 0.38, 0.36 }, { 0.42, 0.59, 0.1 } } do
			block(pen, "solid", v3(high * ring[1], high * ring[3], high * ring[1]), at * CFrame.new(0, high * ring[2], 0) * Core.loose(pen, 2), tint(pen, ramp, 0.3 + n * 0.12))
		end
		core = lanternBox(pen, at * CFrame.new(0, high * 0.76, 0), high * 0.25, ramp, glow)
		block(pen, "shape", v3(high * 0.56, high * 0.07, high * 0.56), at * CFrame.new(0, high * 0.91, 0) * Core.loose(pen, 3), tint(pen, ramp, 0.6))
	else
		local thin = if style == "street" then 0.24 else 0.34
		Core.limb(pen, at, { v3(0, -1.6, 0), v3(0, high * 0.5, 0), v3(0, high, 0) }, thin * 1.3, thin, ramp, { kind = "solid", loose = if style == "street" then 0 else 3 })
		block(pen, "solid", v3(1.5, 2, 1.5), at * CFrame.new(0, -0.35, 0) * Core.loose(pen, 3), tint(pen, ramps.stone, 0.4))
		local arm = high * 0.2
		Core.limb(pen, at, { v3(0, high * 0.93, 0.4), v3(0, high * 0.97, -arm) }, thin * 0.7, thin * 0.55, ramp, { loose = 1 })
		Core.limb(pen, at, { v3(0, high * 0.76, 0), v3(0, high * 0.94, -arm * 0.6) }, thin * 0.45, thin * 0.45, ramp, { kind = "detail", loose = 1 })
		if style == "street" then
			block(pen, "shape", v3(1, 0.4, 2.4), at * CFrame.new(0, high * 0.96, -arm), tint(pen, ramp, 0.6))
			core = block(pen, "shape", v3(0.7, 0.16, 2), at * CFrame.new(0, high * 0.96 - 0.26, -arm), glow, NEON)
		else
			core = lanternBox(pen, at * CFrame.new(0, high * 0.97 - 1.5, -arm) * Core.loose(pen, 4), 1.5, ramp, glow)
			block(pen, "detail", v3(0.12, 0.5, 0.12), at * CFrame.new(0, high * 0.95, -arm), ramps.iron[1])
		end
	end
	Core.lamp(core, glow, o.range or 18, o.brightness or 1.6)
	return Core.close(pen, parent, at)
end

-- Ruins ------------------------------------------------------------------------------------

export type ColumnOptions = Core.Common & { height: number?, width: number?, broken: number?, ramp: Ramp?, moss: Ramp?, material: Enum.Material? }

-- A fluted column of drums; `broken` (0 to 1) takes off its top and leaves the pieces beside it.
function Buildings.column(parent: Instance, at: CFrame, options: ColumnOptions?): Model
	local o: ColumnOptions = options or {}
	local pen = Core.open("Column", o, 260)
	local high, wide, broken = o.height or 20, o.width or 3.4, o.broken or 0
	local ramp = o.ramp or ramps.sand
	for n, size in { 1.7, 1.42, 1.2 } do
		block(pen, "solid", v3(wide * size, 0.7, wide * size), at * CFrame.new(0, n * 0.66 - 0.35, 0) * Core.loose(pen, 1), tint(pen, ramp, 0.4, 0.25), o.material)
	end
	local function drum(frame: CFrame, tall: number)
		local r = wide * 0.5
		block(pen, "solid", v3(r * 1.62, tall, r * 1.62), frame, tint(pen, ramp, 0.3, 0.12), o.material)
		block(pen, "shape", v3(r * 1.62, tall * 0.99, r * 1.62), frame * Core.turn(0, 45, 0), tint(pen, ramp, 0.35, 0.12), o.material)
		for i = 0, 7 do -- flutes
			local rib = frame * Core.turn(0, i * 45 + 22.5, 0) * CFrame.new(0, between(pen, -0.06, 0.06), -r * 0.86)
			block(pen, "shape", v3(r * 0.38, tall * between(pen, 0.94, 1), r * 0.3), rib, tint(pen, ramp, 0.7, 0.25), o.material)
		end
	end
	local y, stop = 2, high * (1 - broken * 0.7)
	while y < stop do
		local tall = math.min(between(pen, 2.4, 4.4), stop - y + 0.4)
		drum(at * CFrame.new(between(pen, -0.14, 0.14), y + tall / 2, between(pen, -0.14, 0.14)) * Core.turn(between(pen, -1, 1), between(pen, 0, 12), between(pen, -1, 1)), tall)
		y += tall
	end
	if broken == 0 then
		for n, size in { 1.15, 1.4, 1.72 } do
			block(pen, "solid", v3(wide * size, 0.75, wide * size), at * CFrame.new(0, y + n * 0.7 - 0.35, 0) * Core.loose(pen, 0.8), tint(pen, ramp, 0.55, 0.3), o.material)
		end
	else
		for i = 1, 3 do -- a jagged end
			block(pen, "shape", v3(wide * 0.4, between(pen, 0.8, 2.2), wide * 0.4), at * CFrame.new(math.cos(i * 2.1) * wide * 0.24, y + 0.2, math.sin(i * 2.1) * wide * 0.24) * Core.loose(pen, 7), tint(pen, ramp, 0.6, 0.3), o.material)
		end
		local round = between(pen, 0, 360)
		drum(at * Core.turn(0, round, 0) * CFrame.new(0, wide * 0.42, -wide * 1.9) * Core.turn(6, 30, 90), wide * 1.1)
		for _ = 1, 8 do
			local s = wide * between(pen, 0.12, 0.34)
			block(pen, "detail", v3(s, s * 0.8, s), at * Core.turn(0, between(pen, 0, 360), 0) * CFrame.new(0, s * 0.3, -wide * between(pen, 1, 2.2)) * Core.anyTurn(pen), tint(pen, ramp, 0.5, 0.4), o.material)
		end
	end
	if o.moss then
		for _ = 1, 9 do
			local rise = between(pen, 0, 1) ^ 2 * stop
			local spot = at * Core.turn(0, between(pen, 0, 360), 0) * CFrame.new(0, 1 + rise, -wide * 0.54)
			block(pen, "detail", v3(wide * between(pen, 0.2, 0.5), between(pen, 0.5, 2.2), 0.25), spot, tint(pen, o.moss, 0.5, 0.4))
		end
	end
	return Core.close(pen, parent, at)
end

export type ArchOptions = Core.Common & { span: number?, height: number?, depth: number?, thick: number?, missing: number?, ramp: Ramp?, moss: Ramp?, material: Enum.Material? }

-- An arch: two piers of courses, wedge stones around a half circle, a keystone, a stepped top.
function Buildings.arch(parent: Instance, at: CFrame, options: ArchOptions?): Model
	local o: ArchOptions = options or {}
	local pen = Core.open("Arch", o, 360)
	local span, high, deep, thick = o.span or 12, o.height or 18, o.depth or 4, o.thick or 3
	local ramp, missing = o.ramp or ramps.sand, o.missing or 0
	local radius = span / 2
	local spring = math.max(high - radius - thick, 2)
	for side = -1, 1, 2 do
		local y = -0.4
		while y < spring do
			local tall = math.min(between(pen, 1.2, 2.2), spring - y + 0.05)
			local wide = thick * (if y < 1 then 1.35 else between(pen, 0.96, 1.1))
			local split = between(pen, 0.35, 0.65)
			local mid = at * CFrame.new(side * (radius + thick / 2), y + tall / 2, 0) * Core.loose(pen, 1)
			block(pen, "solid", v3(wide, tall * 0.97, deep * split), mid * CFrame.new(0, 0, -deep * (1 - split) / 2), tint(pen, ramp, 0.5, 0.35), o.material)
			block(pen, "solid", v3(wide * between(pen, 0.94, 1.06), tall * 0.97, deep * (1 - split)), mid * CFrame.new(0, 0, deep * split / 2), tint(pen, ramp, 0.5, 0.35), o.material)
			y += tall
		end
		block(pen, "solid", v3(thick * 1.4, 0.8, deep * 1.22), at * CFrame.new(side * (radius + thick / 2), spring + 0.1, 0), tint(pen, ramp, 0.8), o.material)
	end
	local stones = math.max(9, math.floor(radius * 1.6))
	stones += 1 - stones % 2
	for i = 0, stones - 1 do
		local key = i == (stones - 1) / 2
		if key or not chance(pen, missing) then
			local turn = (i + 0.5) / stones * 180 - 90
			local wedge = at * CFrame.new(0, spring, 0) * Core.turn(0, 0, turn) * CFrame.new(0, radius + thick / 2, 0) * Core.loose(pen, 1)
			local size = v3((radius + thick * 0.7) * math.pi / stones * 1.02, thick * (if key then 1.3 else between(pen, 0.94, 1.08)), deep * (if key then 1.16 else between(pen, 0.96, 1.08)))
			block(pen, "solid", size, wedge, tint(pen, ramp, 0.55, 0.35), o.material)
		end
	end
	local x = -radius - thick
	while x < radius + thick - 0.2 do -- a cornice, gone where the arch has lost its stones
		local w = math.min(between(pen, 1.6, 3.4), radius + thick - x)
		if not chance(pen, missing * 1.6) then
			block(pen, "solid", v3(w * 0.98, between(pen, 0.9, 1.5), deep * 1.2), at * CFrame.new(x + w / 2, high + 0.5, 0) * Core.loose(pen, 1), tint(pen, ramp, 0.75, 0.25), o.material)
			for face = -1, 1, 2 do -- the stones between the round and the straight
				local far = math.abs(x + w / 2)
				local low = if far < radius + thick then math.sqrt((radius + thick) ^ 2 - far * far) + spring else spring
				if high - low > 0.6 then
					block(pen, "shape", v3(w * 0.96, high - low + 0.4, deep * 0.44), at * CFrame.new(x + w / 2, (high + low) / 2, face * deep * 0.2), tint(pen, ramp, 0.4, 0.3), o.material)
				end
			end
		end
		x += w
	end
	if o.moss then
		for _ = 1, 16 do
			local spot = at * CFrame.new(between(pen, -1, 1) * (radius + thick), high + 1.1, between(pen, -0.5, 0.5) * deep)
			block(pen, "detail", v3(between(pen, 0.8, 2.4), 0.35, between(pen, 0.8, 1.8)), spot * Core.loose(pen, 5), tint(pen, o.moss, 0.7, 0.3))
			local drop = between(pen, 0.8, 3)
			block(pen, "detail", v3(between(pen, 0.4, 1), drop, 0.25), spot * CFrame.new(0, -drop * 0.4, 0) + at.LookVector * deep * 0.3, tint(pen, o.moss, 0.45, 0.35))
		end
	end
	return Core.close(pen, parent, at)
end

export type WallOptions = Core.Common & { length: number?, height: number?, thick: number?, course: number?, broken: number?, ramp: Ramp?, moss: Ramp?, window: number?, material: Enum.Material? }

-- A wall of stones in running bond whose top is broken off in a wave; `window` puts gaps in it.
function Buildings.wall(parent: Instance, at: CFrame, options: WallOptions?): Model
	local o: WallOptions = options or {}
	local pen = Core.open("Wall", o, 500)
	local long, high, thick, broken = o.length or 24, o.height or 10, o.thick or 2, o.broken or 0.5
	local course = math.max(o.course or 1.5, math.sqrt(long * high / pen.budget / 1.8))
	local ramp, seed = o.ramp or ramps.sand, o.seed or 1
	local y, row = 0, 0
	while y < high do
		local x = -long / 2 - (row % 2) * course * 0.8
		while x < long / 2 do
			local w = course * between(pen, 1.3, 2.4)
			local mid = x + w / 2
			local top = high * (1 - broken * (0.45 + 0.6 * wave(mid / (long * 0.3), 0.4, seed)))
			local gap = o.window and math.abs((mid / o.window) % 1 - 0.5) < 0.17 and y > high * 0.3 and y < high * 0.66
			if y < top and not gap and math.abs(mid) < long / 2 + 0.3 then
				local frame = at * CFrame.new(mid, y + course / 2, between(pen, -0.12, 0.12)) * Core.loose(pen, 1.2)
				block(pen, "solid", v3(w * 0.97, course * 0.97, thick * between(pen, 0.92, 1.14)), frame, tint(pen, ramp, 0.5, 0.38), o.material)
				if o.moss and y + course >= top and chance(pen, 0.75) then
					block(pen, "detail", v3(w * 0.9, 0.35, thick * 1.12), frame * CFrame.new(0, course / 2 + 0.1, 0), tint(pen, o.moss, 0.7, 0.3))
				end
			end
			x += w
		end
		y += course
		row += 1
	end
	for _ = 1, math.floor(long * 0.5 * broken) do
		local s = course * between(pen, 0.4, 1)
		block(pen, "shape", v3(s * 1.5, s, s), at * CFrame.new(between(pen, -0.5, 0.5) * long, s * 0.3, -thick * between(pen, 0.8, 2.6)) * Core.loose(pen, 40), tint(pen, ramp, 0.4, 0.35), o.material)
	end
	return Core.close(pen, parent, at)
end

export type GraveOptions = Core.Common & { size: number?, cross: boolean?, ramp: Ramp?, moss: Ramp? }

-- A gravestone, leaning, with a mound and moss.
function Buildings.grave(parent: Instance, at: CFrame, options: GraveOptions?): Model
	local o: GraveOptions = options or {}
	local pen = Core.open("Grave", o, 40)
	local s, ramp = o.size or 4, o.ramp or ramps.stone
	block(pen, "solid", v3(s * 0.95, s * 0.6, s * 0.5), at * CFrame.new(0, -s * 0.17, 0) * Core.loose(pen, 3), tint(pen, ramp, 0.3))
	local stone = at * CFrame.new(0, s * 0.1, 0) * Core.turn(between(pen, -9, 6), between(pen, -6, 6), between(pen, -8, 8))
	if o.cross then
		block(pen, "solid", v3(s * 0.2, s * 1.2, s * 0.18), stone * CFrame.new(0, s * 0.6, 0), tint(pen, ramp, 0.6))
		block(pen, "shape", v3(s * 0.76, s * 0.2, s * 0.17), stone * CFrame.new(0, s * 0.82, 0), tint(pen, ramp, 0.7))
	else
		block(pen, "solid", v3(s * 0.7, s * 0.78, s * 0.2), stone * CFrame.new(0, s * 0.39, 0), tint(pen, ramp, 0.55))
		block(pen, "shape", v3(s * 0.52, s * 0.14, s * 0.2), stone * CFrame.new(0, s * 0.84, 0), tint(pen, ramp, 0.65))
		block(pen, "shape", v3(s * 0.3, s * 0.1, s * 0.19), stone * CFrame.new(0, s * 0.94, 0), tint(pen, ramp, 0.75))
		for n = 1, 3 do -- worn lines of writing
			block(pen, "detail", v3(s * between(pen, 0.24, 0.42), s * 0.045, 0.1), stone * CFrame.new(0, s * (0.74 - n * 0.13), -s * 0.1), ramp[1])
		end
	end
	for _ = 1, 6 do
		block(pen, "detail", v3(between(pen, 0.2, 0.5) * s, s * 0.07, between(pen, 0.2, 0.4) * s), at * CFrame.new(between(pen, -0.4, 0.4) * s, s * 0.06, -s * between(pen, 0.2, 0.9)) * Core.loose(pen, 12), tint(pen, o.moss or ramps.soil, 0.5, 0.4))
	end
	return Core.close(pen, parent, at)
end

-- Houses -----------------------------------------------------------------------------------

-- A window: a glowing pane, frame, bars and a sill. The frame's -Z looks out.
local function window(pen: Pen, at: CFrame, wide: number, high: number, frame: Ramp, glow: Color3, shutters: Ramp?)
	block(pen, "detail", v3(wide, high, 0.16), at, glow, NEON)
	for side = -1, 1, 2 do
		block(pen, "detail", v3(0.3, high + 0.5, 0.42), at * CFrame.new(side * wide / 2, 0, -0.06), tint(pen, frame, 0.6))
		block(pen, "detail", v3(wide + 0.5, 0.3, 0.42), at * CFrame.new(0, side * high / 2, -0.06), tint(pen, frame, 0.6))
		if shutters then
			local leafOf = at * CFrame.new(side * (wide * 0.5 + wide * 0.3), 0, -0.16) * Core.turn(0, side * 14, 0)
			block(pen, "detail", v3(wide * 0.46, high * 1.04, 0.2), leafOf, tint(pen, shutters, 0.4))
			for n = -1, 1 do
				block(pen, "detail", v3(wide * 0.36, high * 0.2, 0.26), leafOf * CFrame.new(0, n * high * 0.3, -0.02), tint(pen, shutters, 0.8))
			end
		end
	end
	block(pen, "detail", v3(0.16, high, 0.26), at * CFrame.new(0, 0, -0.06), tint(pen, frame, 0.8))
	block(pen, "detail", v3(wide, 0.16, 0.26), at * CFrame.new(0, high * 0.08, -0.06), tint(pen, frame, 0.8))
	block(pen, "detail", v3(wide + 1, 0.26, 0.8), at * CFrame.new(0, -high / 2 - 0.2, -0.24), tint(pen, frame, 0.9))
end

export type HouseOptions = Core.Common & {
	size: Vector3?, -- walls: X wide, Y high for one floor, Z deep
	floors: number?,
	pitch: number?, -- degrees of the roof
	wall: Ramp?,
	timber: Ramp?,
	roof: Ramp?,
	stone: Ramp?,
	shutters: Ramp?,
	flowers: Ramp?,
	glow: Color3?,
	board: number?, -- width of one roof board
	chimney: boolean?,
	light: boolean?,
}

-- A timber-framed house: stone foot, floors that step out, beams, windows, a boarded roof.
-- The gables look to the front and to the back.
function Buildings.house(parent: Instance, at: CFrame, options: HouseOptions?): Model
	local o: HouseOptions = options or {}
	local pen = Core.open("House", o, 900)
	local size, floors = o.size or v3(14, 9, 16), o.floors or 2
	local wall, timber, roof = o.wall or ramps.plaster, o.timber or ramps.wood, o.roof or Core.palette({ "#5a2a22", "#a8503a" }, 5)
	local stone, glow = o.stone or ramps.stone, o.glow or Color3.fromHex("#ffcf7a")
	local w, h, d = size.X, size.Y, size.Z

	-- foot: a ring of field stones
	for side = 0, 3 do
		local long, off = if side % 2 == 0 then w else d, if side % 2 == 0 then d / 2 else w / 2
		local x = -long / 2 - 0.4
		while x < long / 2 do
			local s = between(pen, 1.2, 2.4)
			block(pen, "shape", v3(s * 0.97, between(pen, 1.4, 2.1), 1.3), at * Core.turn(0, side * 90, 0) * CFrame.new(x + s / 2, 0.7, -off - 0.15) * Core.loose(pen, 3), tint(pen, stone, 0.5, 0.35))
			x += s
		end
	end

	local y, out = 0.6, 0
	for floor = 1, floors do
		local fw, fd = w + out * 2, d + out * 2
		block(pen, "solid", v3(fw - 0.5, h, fd - 0.5), at * CFrame.new(0, y + h / 2, 0), tint(pen, wall, 0.55, 0.1))
		for side = 0, 3 do
			local long, off = if side % 2 == 0 then fw else fd, if side % 2 == 0 then fd / 2 else fw / 2
			local face = at * CFrame.new(0, y, 0) * Core.turn(0, side * 90, 0) * CFrame.new(0, 0, -off)
			local bays = math.max(2, math.floor(long / 4.6 + 0.5))
			local bay = long / bays
			for _, beam in { { 0.3, 0.7 }, { h * 0.98, 0.8 } } do
				block(pen, "shape", v3(long + 0.7, beam[2], 0.7), face * CFrame.new(0, beam[1], 0) * Core.turn(0, 0, between(pen, -0.4, 0.4)), tint(pen, timber, 0.45, 0.2))
			end
			for i = 0, bays do
				block(pen, "shape", v3(0.72, h, 0.62), face * CFrame.new(-long / 2 + i * bay, h / 2, 0) * Core.turn(0, 0, between(pen, -0.7, 0.7)), tint(pen, timber, 0.5, 0.25))
			end
			for i = 1, bays do
				local mid = -long / 2 + (i - 0.5) * bay
				-- plaster in two uneven panels, so that the wall is no single plane
				for n = 0, 1 do
					block(pen, "detail", v3(bay * 0.92, h * 0.47, 0.3), face * CFrame.new(mid, h * (0.27 + n * 0.46), 0.1 + between(pen, -0.05, 0.05)), tint(pen, wall, 0.5, 0.4))
				end
				local door = side == 0 and floor == 1 and i == math.ceil(bays / 2)
				if door then
					block(pen, "detail", v3(3.2, 6.4, 0.3), face * CFrame.new(mid, 3.2, -0.3), tint(pen, timber, 0.15))
					for n = -1, 1 do
						block(pen, "detail", v3(0.86, 5.9, 0.36), face * CFrame.new(mid + n * 0.95, 3, -0.36), tint(pen, o.shutters or timber, 0.6, 0.3))
					end
					block(pen, "shape", v3(4.2, 0.6, 1), face * CFrame.new(mid, 6.6, -0.4), tint(pen, timber, 0.7))
					block(pen, "detail", v3(0.3, 0.3, 0.3), face * CFrame.new(mid + 1, 3, -0.62), Color3.fromHex("#e8c060"))
					for n = 0, 1 do
						block(pen, "solid", v3(4.6 - n * 0.8, 0.5, 1.5), face * CFrame.new(mid, -0.35 + n * 0.45, -1.7 + n * 0.8) * Core.loose(pen, 1), tint(pen, stone, 0.7))
					end
				elseif (i + side + floor) % 2 == 0 or floor > 1 then
					local place = face * CFrame.new(mid, h * 0.55, -0.1)
					window(pen, place, math.min(bay * 0.42, 2.3), h * 0.34, timber, glow, o.shutters)
					if o.flowers and side ~= 2 then
						block(pen, "detail", v3(bay * 0.6, 0.6, 0.8), place * CFrame.new(0, -h * 0.25, -0.6), tint(pen, timber, 0.6))
						for n = -2, 2 do
							block(pen, "detail", v3(0.55, between(pen, 0.4, 0.8), 0.6), place * CFrame.new(n * bay * 0.12, -h * 0.19, -0.65) * Core.loose(pen, 18), tint(pen, if n % 2 == 0 then o.flowers else ramps.leaf, 0.7, 0.3))
						end
					end
				else
					for n = -1, 1, 2 do -- a cross of braces
						block(pen, "detail", v3(0.5, math.sqrt(bay * bay + h * h) * 0.86, 0.4), face * CFrame.new(mid, h / 2, -0.04) * Core.turn(0, 0, n * math.deg(math.atan2(bay, h))), tint(pen, timber, 0.6, 0.2))
					end
				end
			end
		end
		y += h
		if floor < floors then
			out += 0.8
			for i = -2, 2 do -- the ends of the beams that carry the next floor
				for face = -1, 1, 2 do
					block(pen, "detail", v3(0.6, 0.7, 1.2), at * CFrame.new(i * w / 5, y - 0.2, face * (d / 2 + out)), tint(pen, timber, 0.3))
				end
			end
		end
	end

	-- the roof: rows of short boards that overlap, eaves that hang over, gables of upright boards
	local rw, rd = w / 2 + out + 1.7, d + out * 2 + 3
	local pitch = math.rad(o.pitch or 50)
	local rise, slope = math.tan(pitch) * rw, rw / math.cos(pitch)
	local eave = y - math.tan(pitch) * 1.7 + 0.3
	local steps = math.ceil(rise / 0.9)
	for i = 0, steps - 1 do
		local t = (i + 0.5) / steps
		for face = -1, 1, 2 do
			local wide = (rw - 1.7) * 2 * (1 - (i * 0.9) / (rise - math.tan(pitch) * 1.7))
			if wide > 0.6 then
				block(pen, "detail", v3(wide, 0.86, 0.5), at * CFrame.new(0, y + (i + 0.5) * 0.9, face * (d / 2 + out - 0.1 + (i % 2) * 0.12)), tint(pen, if t > 0.4 then timber else wall, 0.6, 0.35))
			end
		end
	end
	block(pen, "solid", v3(rw * 0.9, rise * 0.55, rd - 3.6), at * CFrame.new(0, y + rise * 0.18, 0), wall[1])
	if rise > 7 then
		for face = 0, 1 do
			window(pen, at * Core.turn(0, face * 180, 0) * CFrame.new(0, y + rise * 0.22, -(d / 2 + out + 0.3)), 1.9, 2.4, timber, glow, nil)
		end
	end
	local board = math.max(o.board or 1.5, rd * slope * 2 / 1.35 / (pen.budget * 0.5))
	local rows = math.ceil(slope / 1.35)
	for side = -1, 1, 2 do
		for row = 0, rows - 1 do
			local up = (row + 0.5) * slope / rows
			local z = -rd / 2 - (row % 2) * board * 0.4
			while z < rd / 2 do
				local b = board * between(pen, 0.72, 1.3)
				local place = CFrame.new(side * (rw - up * math.cos(pitch)), eave + up * math.sin(pitch), z + b / 2)
				local lie = Core.turn(0, 0, -side * math.deg(pitch)) * Core.turn(0, 0, side * 5) * Core.loose(pen, 1.8)
				local dip = -0.35 * math.cos(z / rd * math.pi) -- an old ridge sinks a little
				block(pen, "shape", v3(slope / rows * 1.42, 0.34, b * 0.96), at * CFrame.new(0, dip, 0) * place * lie * CFrame.new(0, between(pen, 0, 0.14), 0), tint(pen, roof, 0.35 + 0.35 * row / rows, 0.32))
				z += b
			end
		end
		for face = -1, 1, 2 do -- barge boards along the gable
			local from = v3(side * (rw + 0.2), eave - 0.3, face * rd / 2)
			Core.limb(pen, at, { from, v3(0, eave + rise + 0.35, face * rd / 2) }, 0.34, 0.34, timber, { loose = 0, dark = 0.6, light = 0.8 })
		end
	end
	local z = -rd / 2 - 0.3
	while z < rd / 2 do
		local b = between(pen, 1.2, 2.2)
		block(pen, "shape", v3(1.5, 0.5, b), at * CFrame.new(0, eave + rise + 0.3 - 0.35 * math.cos(z / rd * math.pi), z + b / 2) * Core.loose(pen, 3), tint(pen, roof, 0.8, 0.2))
		z += b
	end
	if o.chimney ~= false then
		local cx, cz = rw * 0.42, d * 0.22
		local base = y + rise * 0.3
		for n = 0, math.ceil((rise * 0.85) / 0.95) do
			block(pen, "shape", v3(2.3, 0.92, 2.3) * between(pen, 0.94, 1.06), at * CFrame.new(cx, base + n * 0.95, cz) * Core.loose(pen, 2), tint(pen, stone, 0.5, 0.4))
		end
		local top = base + math.ceil((rise * 0.85) / 0.95) * 0.95
		block(pen, "shape", v3(3, 0.6, 3), at * CFrame.new(cx, top + 0.7, cz), tint(pen, stone, 0.8))
		block(pen, "detail", v3(1.4, 0.8, 1.4), at * CFrame.new(cx, top + 1.2, cz), stone[1])
		Core.air(pen.model, at * CFrame.new(cx, top + 2, cz), v3(1, 1, 1), "mist", { scale = 0.25, rate = 2 })
	end
	if o.light ~= false then
		local lamp = block(pen, "detail", v3(0.7, 0.9, 0.7), at * CFrame.new(3, 7, -(d / 2 + 0.9)), glow, NEON)
		block(pen, "detail", v3(1, 0.25, 1), at * CFrame.new(3, 7.55, -(d / 2 + 0.9)), timber[1])
		Core.lamp(lamp, glow, 20, 1.4)
	end
	return Core.close(pen, parent, at)
end

export type TowerOptions = Core.Common & { height: number?, radius: number?, sides: number?, course: number?, ramp: Ramp?, roof: Ramp?, timber: Ramp?, glow: Color3?, banner: Ramp?, moss: Ramp?, ruined: number? }

-- A tower of stone courses with a slight taper, slit windows, a head on corbels, a stepped roof.
function Buildings.tower(parent: Instance, at: CFrame, options: TowerOptions?): Model
	local o: TowerOptions = options or {}
	local pen = Core.open("Tower", o, 1100)
	local high, radius, sides = o.height or 36, o.radius or 7, o.sides or 12
	local ramp, timber, glow = o.ramp or ramps.stone, o.timber or ramps.wood, o.glow or Color3.fromHex("#ffc46a")
	local roof = o.roof or Core.palette({ "#22304f", "#46608f" }, 5)
	local ruined, seed = o.ruined or 0, o.seed or 1
	local course = math.max(o.course or 1.9, high * sides / (pen.budget * 0.55))
	local function ring(y: number, r: number, tall: number, tone: number, shift: number, skip: boolean?)
		for i = 0, sides - 1 do
			local turn = (i + shift) / sides * 360
			local gone = skip and y > high * (1 - ruined * (0.5 + 0.6 * wave(i / sides * 4, 0.4, seed)))
			if not gone then
				local w = 2 * r * math.tan(math.pi / sides)
				local frame = at * Core.turn(0, turn, 0) * CFrame.new(0, y + tall / 2, -r + 0.8 + between(pen, -0.14, 0.14)) * Core.loose(pen, 1.4)
				block(pen, "solid", v3(w * between(pen, 1, 1.12), tall * 0.97, 2.2), frame, tint(pen, ramp, tone, 0.3))
			end
		end
	end
	block(pen, "solid", v3(radius * 1.25, high * (1 - ruined * 0.8), radius * 1.25), at * CFrame.new(0, high * (1 - ruined * 0.8) / 2, 0), ramp[1])
	local y, row = -0.5, 0
	while y < high do
		local t = y / high
		ring(y, radius * (1.16 - 0.18 * t + (if row < 2 then 0.1 else 0)), course, 0.32 + 0.3 * t, (row % 2) * 0.5, true)
		y += course
		row += 1
	end
	for i = 0, 5 do -- windows that climb with the stairs inside
		local up = high * (0.16 + i * 0.14)
		if up < high * (1 - ruined) - 3 then
			local slit = at * Core.turn(0, i * 74 - 20, 0) * CFrame.new(0, up, -radius * (1.17 - 0.18 * up / high) - 0.35)
			window(pen, slit, 1.1, 2.9, ramp, glow, nil)
		end
	end
	if ruined == 0 then
		for i = 0, sides - 1 do -- corbels
			block(pen, "shape", v3(1, 1.6, 2), at * Core.turn(0, i / sides * 360, 0) * CFrame.new(0, high - 1, -radius * 1.12) * Core.turn(-18, 0, 0), tint(pen, ramp, 0.3))
		end
		ring(high, radius * 1.3, 1.1, 0.75, 0)
		ring(high + 1, radius * 1.24, 3, 0.5, 0.5)
		for i = 0, sides - 1, 2 do
			window(pen, at * Core.turn(0, (i + 0.5) / sides * 360, 0) * CFrame.new(0, high + 2.6, -radius * 1.24 - 0.4), 1.5, 2, timber, glow, nil)
		end
		local rows, tall = 11, radius * 2.7
		for i = 0, rows - 1 do
			local t = i / rows
			local r = radius * 1.72 * (1 - t) ^ 1.12 + 0.25
			local boards = math.max(5, math.floor(sides * 1.5 * (1 - t * 0.6)))
			for k = 0, boards - 1 do
				local w = 2 * r * math.tan(math.pi / boards) * between(pen, 1, 1.2)
				local lie = at * Core.turn(0, (k + (i % 2) * 0.5) / boards * 360, 0) * CFrame.new(0, high + 3.6 + t * tall, -r + 0.7) * Core.turn(-(48 + 14 * t), 0, between(pen, -3, 3))
				block(pen, "shape", v3(w, 0.4, tall / rows * 1.62), lie * CFrame.new(0, between(pen, 0, 0.16), 0), tint(pen, roof, 0.25 + 0.6 * t, 0.3))
			end
		end
		Core.limb(pen, at, { v3(0, high + 3 + tall * 0.9, 0), v3(0, high + tall * 1.32, 0) }, 0.3, 0.1, timber)
	end
	if o.banner then
		for n = 0, 4 do
			block(pen, "detail", v3(3 - n * 0.2, high * 0.07, 0.2), at * CFrame.new(0, high * (0.86 - n * 0.066), -radius * 1.12 - 0.7) * Core.turn(between(pen, -4, 4), 0, 0), tint(pen, o.banner, 0.7 - n * 0.12, 0.1))
		end
	end
	if o.moss then
		for _ = 1, 40 do
			local up = between(pen, 0, 1) ^ 2.4 * high * 0.7
			local spot = at * Core.turn(0, between(pen, 0, 360), 0) * CFrame.new(0, up, -radius * (1.17 - 0.18 * up / high) - 0.25)
			block(pen, "detail", v3(between(pen, 0.7, 2.2), between(pen, 0.7, 3), 0.4), spot * Core.loose(pen, 4), tint(pen, o.moss, 0.5, 0.4))
		end
	end
	return Core.close(pen, parent, at)
end

-- City -------------------------------------------------------------------------------------

export type SignOptions = Core.Common & { width: number?, height: number?, colour: Color3?, second: Color3?, upright: boolean?, light: number?, text: string? }

-- A neon sign: a dark board, a glowing frame and glyphs of bars. `text` writes real letters
-- on it with a SurfaceGui instead of the glyphs.
function Buildings.sign(parent: Instance, at: CFrame, options: SignOptions?): Model
	local o: SignOptions = options or {}
	local pen = Core.open("Sign", o, 90)
	local wide, high = o.width or 8, o.height or 3
	local colour, second = o.colour or Color3.fromHex("#ff3fa8"), o.second or Color3.fromHex("#4fe8ff")
	local board = block(pen, "shape", v3(wide, high, 0.6), at, Color3.fromHex("#0f0d18"))
	block(pen, "detail", v3(wide * 0.94, high * 0.94, 0.7), at, Color3.fromHex("#1a1628"))
	for side = -1, 1, 2 do
		block(pen, "detail", v3(wide * 0.98, 0.16, 0.2), at * CFrame.new(0, side * high * 0.45, -0.42), colour, NEON)
		block(pen, "detail", v3(0.16, high * 0.9, 0.2), at * CFrame.new(side * wide * 0.485, 0, -0.42), colour, NEON)
	end
	if o.text and board then
		local gui = Instance.new("SurfaceGui")
		gui.Face = Enum.NormalId.Front
		gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
		gui.PixelsPerStud = 40
		gui.LightInfluence = 0
		local label = Instance.new("TextLabel")
		label.Size = UDim2.fromScale(1, 1)
		label.BackgroundTransparency = 1
		label.TextColor3 = second
		label.TextScaled = true
		label.Text = o.text
		label.Parent = gui
		gui.Parent = board
	else
		local along, across = if o.upright then high else wide, if o.upright then wide else high
		local cell = across * 0.62
		local count = math.max(1, math.floor(along * 0.86 / (cell * 1.12)))
		for i = 0, count - 1 do
			local off = (i - (count - 1) / 2) * cell * 1.12
			local mid = at * (if o.upright then CFrame.new(0, -off, -0.44) else CFrame.new(-off, 0, -0.44))
			local bar = cell * 0.13
			for line = -1, 1 do -- a made-up letter: some of three bars across and three upright
				if line == 0 or chance(pen, 0.66) then
					block(pen, "detail", v3(cell * between(pen, 0.55, 0.86), bar, 0.18), mid * CFrame.new(0, line * cell * 0.36, 0), second, NEON)
				end
				if chance(pen, 0.62) then
					block(pen, "detail", v3(bar, cell * between(pen, 0.4, 0.86), 0.18), mid * CFrame.new(line * cell * 0.34, 0, 0), second, NEON)
				end
			end
		end
	end
	if o.light ~= 0 then
		local lamp = block(pen, "detail", v3(0.2, 0.2, 0.2), at * CFrame.new(0, 0, -0.9), colour, NEON)
		Core.lamp(lamp, colour, o.light or 18, 1.7)
	end
	return Core.close(pen, parent, at)
end

export type NeonOptions = Core.Common & {
	size: Vector3?,
	ramp: Ramp?,
	windows: Ramp?, -- colours of the lit ones
	lit: number?, -- 0 to 1
	trim: Color3?,
	signs: { Color3 }?,
	shop: Color3?, -- glow of the ground floor
	setbacks: number?,
}

-- A city block: stepped mass, floors with ledges, window bands, fins, pipes, machines, signs.
function Buildings.neonBuilding(parent: Instance, at: CFrame, options: NeonOptions?): Model
	local o: NeonOptions = options or {}
	local pen = Core.open("NeonBuilding", o, 700)
	local size = o.size or v3(18, 44, 18)
	local ramp = o.ramp or Core.palette({ "#151524", "#262840", "#3b3f5c" }, 6)
	local windows = o.windows or Core.palette({ "#ffb45a", "#ffe2a8", "#7fe8ff" }, 5)
	local trim, lit = o.trim or Color3.fromHex("#ff3fa8"), o.lit or 0.4
	local steps = o.setbacks or 2
	local storey = 4.4
	local faces = size.Y / storey * (size.X + size.Z) * 2 / 3.2
	local bay = 3.2 * math.max(1, faces * 1.7 / pen.budget)
	local y = 0
	for step = 0, steps do
		local share = 1 - step * 0.17
		local w, d = size.X * share, size.Z * share
		local tall = math.floor(size.Y / (steps + 1) * (if step == 0 then 1.25 else 0.87) / storey) * storey
		block(pen, "solid", v3(w, tall, d), at * CFrame.new(0, y + tall / 2, 0), tint(pen, ramp, 0.2, 0.1))
		for floor = 0, tall / storey - 1 do
			local base = y + floor * storey
			local ground = step == 0 and floor == 0
			block(pen, "shape", v3(w + between(pen, 0.5, 1.1), 0.5, d + between(pen, 0.5, 1.1)), at * CFrame.new(0, base + storey, 0), tint(pen, ramp, 0.6, 0.3))
			for side = 0, 3 do
				local long, off = if side % 2 == 0 then w else d, if side % 2 == 0 then d / 2 else w / 2
				local face = at * Core.turn(0, side * 90, 0) * CFrame.new(0, base, -off)
				local bays = math.max(2, math.floor(long / bay))
				local dark = chance(pen, 0.18)
				for i = 1, bays do
					local mid = ((i - 0.5) / bays - 0.5) * long
					local on = not dark and chance(pen, lit)
					if ground and o.shop then
						local pane = v3(long / bays * 0.86, storey * 0.74, 0.3)
						block(pen, "detail", pane, face * CFrame.new(mid, storey * 0.45, -0.1), if side == 0 or on then o.shop:Lerp(Color3.new(1, 1, 1), between(pen, 0, 0.35)) else ramp[1], if side == 0 or on then NEON else nil)
						block(pen, "detail", v3(0.34, storey, 0.7), face * CFrame.new(mid - long / bays / 2, storey / 2, -0.2), tint(pen, ramp, 0.4))
						block(pen, "detail", v3(long / bays * 0.84, 0.2, 0.44), face * CFrame.new(mid, storey * between(pen, 0.22, 0.6), -0.14), ramp[1])
					else
						local pane = v3(long / bays * between(pen, 0.52, 0.78), storey * 0.48, 0.3)
						block(pen, "detail", pane, face * CFrame.new(mid, storey * 0.5, -0.08), if on then tint(pen, windows, 0.4, 0.5) else tint(pen, ramp, 0.05, 0.05), if on then NEON else nil)
						block(pen, "detail", v3(pane.X + 0.5, 0.24, 0.55), face * CFrame.new(mid, storey * 0.24, -0.15), tint(pen, ramp, 0.7, 0.2))
					end
				end
				if side ~= 2 then
					for i = 0, 1 do -- machines and pipes
						if not ground and chance(pen, 0.3) then
							local box = face * CFrame.new(between(pen, -0.42, 0.42) * long, storey * 0.2, -0.8)
							block(pen, "detail", v3(1.7, 1.2, 1.1), box, tint(pen, ramp, 0.85, 0.15))
							block(pen, "detail", v3(1.1, 0.8, 0.2), box * CFrame.new(0.1, 0, -0.52), ramp[1 + i])
						end
					end
				end
			end
		end
		for corner = 0, 3 do -- fins up the corners, one of them a line of light
			local a = at * Core.turn(0, corner * 90, 0)
			local cw, cd = if corner % 2 == 0 then w else d, if corner % 2 == 0 then d else w
			block(pen, "shape", v3(1, tall + between(pen, 0.6, 2), 1), a * CFrame.new(cw / 2, y + tall / 2, -cd / 2), tint(pen, ramp, 0.5, 0.3))
			if corner < 2 then
				block(pen, "detail", v3(0.24, tall * between(pen, 0.6, 0.95), 0.24), a * CFrame.new(cw / 2 + 0.35, y + tall * 0.5, -cd / 2 - 0.45), trim, NEON)
			end
			local pipe = cw * between(pen, -0.36, 0.36)
			block(pen, "detail", v3(0.4, tall, 0.4), a * CFrame.new(pipe, y + tall / 2, -cd / 2 - 0.4), tint(pen, ramp, 0.75, 0.2))
		end
		block(pen, "detail", v3(w + 0.9, 0.2, d + 0.9), at * CFrame.new(0, y + tall + 0.35, 0), trim, NEON)
		y += tall
	end
	local top = size.X * (1 - steps * 0.17)
	for _ = 1, 7 do -- what stands on the roof
		local s = v3(between(pen, 1.2, 4), between(pen, 1, 3.4), between(pen, 1.2, 4))
		block(pen, "shape", s, at * CFrame.new(between(pen, -0.3, 0.3) * top, y + s.Y / 2, between(pen, -0.3, 0.3) * top), tint(pen, ramp, 0.6, 0.35))
	end
	Core.limb(pen, at, { v3(top * 0.2, y, 0), v3(top * 0.2, y + size.Y * 0.2, 0) }, 0.3, 0.08, ramp)
	block(pen, "detail", v3(0.5, 0.5, 0.5), at * CFrame.new(top * 0.2, y + size.Y * 0.2, 0), Color3.fromHex("#ff3030"), NEON)
	local signs: { Color3 } = o.signs or {}
	for i, colour in signs do
		local second = signs[i % #signs + 1]
		local seed = (o.seed or 1) * 10 + i
		if i % 2 == 1 then -- upright, out from the wall, to be read from both sides
			local x, up = size.X * (if i % 4 == 1 then 0.36 else -0.36), size.Y * (0.24 + 0.09 * i)
			for _, level in { up - size.Y * 0.09, up + size.Y * 0.09 } do -- brackets
				block(pen, "shape", v3(0.24, 0.4, 2.4), at * CFrame.new(x, level, -size.Z / 2 - 1), ramp[#ramp])
			end
			for face = -1, 1, 2 do
				local place = at * CFrame.new(x - face * 0.31, up, -size.Z / 2 - 1.9) * Core.turn(0, face * 90, 0)
				Buildings.sign(pen.model, place, { width = 3, height = size.Y * 0.26, upright = true, colour = colour, second = second, seed = seed, light = if face == 1 then 18 else 0 })
			end
		else
			local place = at * CFrame.new(0, storey * (1.4 + i * 0.9), -size.Z / 2 - 0.9)
			Buildings.sign(pen.model, place, { width = size.X * 0.66, height = 3, colour = colour, second = second, seed = seed })
		end
	end
	return Core.close(pen, parent, at)
end

-- Wrecks -----------------------------------------------------------------------------------

export type WreckOptions = Core.Common & { length: number?, ramp: Ramp?, sail: Ramp?, broken: number?, glow: Color3? }

-- A wooden ship that lies broken: ribs, planks with holes, decks, masts, torn sails.
-- It lies along Z with the bow at -Z.
function Buildings.wreck(parent: Instance, at: CFrame, options: WreckOptions?): Model
	local o: WreckOptions = options or {}
	local pen = Core.open("Wreck", o, 900)
	local long, broken, seed = o.length or 40, o.broken or 0.35, o.seed or 1
	local ramp = o.ramp or Core.palette({ "#3a2015", "#7a4a2a", "#b8793f" }, 6)
	local wide, deep = long * 0.14, long * 0.17
	local function half(t: number): number -- the outline seen from above: sharp bow, broad stern
		return wide * math.clamp((t * 2.1) ^ 0.7, 0.05, 1) * (1 - 0.22 * math.max(0, t - 0.7) / 0.3)
	end
	local function rail(t: number): number
		return deep * (0.85 + 0.55 * (2 * t - 0.95) ^ 2)
	end
	local ribs = 13
	for i = 0, ribs do
		local t = 0.04 + 0.92 * i / ribs
		for side = -1, 1, 2 do
			local w, h, z = half(t), rail(t), (t - 0.5) * long
			local line = Core.curve({ v3(0, 0, z), v3(side * w * 0.72, h * 0.16, z), v3(side * w, h * 0.6, z), v3(side * w * 0.96, h * (if chance(pen, broken) then between(pen, 0.62, 0.9) else 1.14), z) }, 6)
			Core.limb(pen, at, line, long * 0.011, long * 0.008, ramp, { dark = 0.05, light = 0.4, loose = 2 })
		end
	end
	Core.limb(pen, at, Core.curve({ v3(0, rail(0) * 1.25, -long * 0.515), v3(0, deep * 0.5, -long * 0.485), v3(0, -0.2, -long * 0.42), v3(0, -0.4, long * 0.48), v3(0, deep * 0.8, long * 0.51) }, 16), long * 0.014, long * 0.014, ramp, { kind = "solid", dark = 0.05, light = 0.2, loose = 1 })
	local strakes, pieces = 8, 14
	for side = -1, 1, 2 do
		for s = 0, strakes - 1 do
			for i = 0, pieces - 1 do
				local t = 0.02 + 0.96 * (i + 0.5) / pieces
				local hole = wave(t * 5 + side * 9, s * 0.42, seed) > 1 - broken * 1.5
				if not hole then
					local function skin(at_t: number, up: number): Vector3
						local round = up * math.pi * 0.5
						return v3(side * half(at_t) * math.sin(round) ^ 0.62, rail(at_t) * (1 - math.cos(round)) ^ 0.9, (at_t - 0.5) * long)
					end
					local up = (s + 0.6) / strakes
					local a, b = skin(t - 0.52 / pieces, up), skin(t + 0.52 / pieces, up)
					local higher = skin(t, math.min(up + 0.06, 1)) - skin(t, up - 0.06)
					local z = (b - a).Unit
					local x = higher:Cross(z).Unit
					local frame = at * CFrame.fromMatrix((a + b) / 2, x, z:Cross(x)) * Core.loose(pen, 2)
					block(pen, "solid", v3(0.45, higher.Magnitude * between(pen, 0.95, 1.12), (b - a).Magnitude * between(pen, 0.98, 1.12)), frame, tint(pen, ramp, 0.3 + 0.35 * up, 0.3), Enum.Material.WoodPlanks)
				end
			end
		end
	end
	for i = 0, 22 do -- deck
		local t = 0.16 + 0.8 * i / 22
		if not chance(pen, broken * 0.8) then
			local w = half(t) * 1.86
			block(pen, "solid", v3(w * between(pen, 0.7, 1), 0.4, long * 0.032), at * CFrame.new(between(pen, -0.1, 0.1) * w, rail(t) * 0.82, (t - 0.5) * long) * Core.loose(pen, 2), tint(pen, ramp, 0.65, 0.3), Enum.Material.WoodPlanks)
		end
	end
	local stern = at * CFrame.new(0, rail(1) * 0.95, long * 0.41)
	block(pen, "solid", v3(wide * 1.6, deep * 0.6, long * 0.15), stern, tint(pen, ramp, 0.3))
	for n = -1, 1 do
		window(pen, stern * Core.turn(0, 180, 0) * CFrame.new(n * wide * 0.48, 0, -long * 0.08), wide * 0.26, deep * 0.3, ramp, o.glow or Color3.fromHex("#ffb050"), nil)
	end
	for i, mast in { { 0.32, 0.72, 8 }, { 0.62, 0.95, -5 } } do
		local foot = at * CFrame.new(0, deep * 0.3, (mast[1] - 0.5) * long) * Core.turn(mast[3], 0, mast[3] * 1.4)
		local tall = long * mast[2] * 0.62
		Core.limb(pen, foot, { v3(0, 0, 0), v3(0, tall * 0.5, 0), v3(0, tall, 0) }, long * 0.014, long * 0.008, ramp, { kind = "solid", loose = 1, round = true })
		for yard = 1, 2 do
			local y, w = tall * (0.45 + yard * 0.22), wide * (2.5 - yard * 0.6)
			Core.limb(pen, foot, { v3(-w / 2, y - 0.4, -0.5), v3(w / 2, y + 0.4, -0.5) }, 0.3, 0.24, ramp, { loose = 1 })
			for n = 0, 6 do -- rags of the sail, each with its own length
				local rag = tall * 0.2 * between(pen, 0.15, 1.1) * (if chance(pen, 0.2) then 0 else 1)
				if rag > 0.5 then
					block(pen, "detail", v3(w / 7.4, rag, 0.14), foot * CFrame.new((n / 6 - 0.5) * w * 0.9, y - rag / 2, -0.7) * Core.turn(between(pen, -16, 4), 0, between(pen, -4, 4)), tint(pen, o.sail or ramps.sand, 0.55, 0.4))
				end
			end
		end
		if i == 2 then
			block(pen, "shape", v3(wide * 0.6, 0.5, wide * 0.6), foot * CFrame.new(0, tall * 0.8, 0), tint(pen, ramp, 0.5))
		end
	end
	return Core.close(pen, parent, at)
end

return Buildings
