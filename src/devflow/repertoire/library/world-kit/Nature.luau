--!strict
-- Nature: walls of rock, ground, islands, trees, sea life, crystals, water and lava, all made
-- of blocks. The front of a piece looks along the LookVector (-Z) of the frame it is given.

local Core = require(script.Parent.Core)

type Pen = Core.Pen
type Ramp = Core.Ramp
type Kind = Core.Kind

local block, tint, between, chance = Core.block, Core.tint, Core.between, Core.chance
local ramps = Core.ramps
local v3 = Vector3.new

local Nature = {}

-- A low, smooth wave between -1 and 1: it decides the large shapes, chance only the small ones.
local function wave(a: number, b: number, seed: number): number
	return math.clamp(math.noise(a + seed * 3.7, b + 0.31, seed * 1.93) * 1.9, -1, 1)
end

-- Walls of rock ----------------------------------------------------------------------------

export type CliffOptions = Core.Common & {
	path: { Vector3 }?, -- left to right as somebody in front of it sees it
	height: number?,
	slab: number?, -- mean width of a slab
	depth: number?, -- how far the wall steps forward from its back layer to its foot
	relief: number?, -- how far buttresses and hollows swing, in studs
	ledges: number?, -- 0 to 1
	overhang: number?, -- 0 to 1: how far the upper slabs lean over
	rubble: number?, -- 0 to 1
	ramp: Ramp?, -- dark foot to light top
	cover: Ramp?, -- moss, sand or coral on the ledges
	material: Enum.Material?,
}

-- Planked slabs in three layers along a path, with ledges, overhangs, fins and rubble.
function Nature.cliff(parent: Instance, at: CFrame, options: CliffOptions?): Model
	local o: CliffOptions = options or {}
	local pen = Core.open("Cliff", o, 1600)
	local path = o.path or { v3(30, 0, 0), v3(-30, 0, 0) }
	local high, depth, seed = o.height or 40, o.depth or 10, o.seed or 1
	local long = Core.lengthOf(path)
	-- A wall of `long` needs about ten parts for each slab's width: keep that in the budget.
	local slab = math.max(o.slab or 4.5, long * 10 / pen.budget)
	local relief, over = o.relief or depth * 0.6, o.overhang or 0.5
	local ramp, cover = o.ramp or ramps.stone, o.cover or ramps.grass

	local function place(x: number, out: number, y: number): CFrame
		local point, way = Core.walk(path, x)
		return at * CFrame.fromMatrix(point + v3(0, y, 0) + way:Cross(Vector3.yAxis).Unit * out, -way, Vector3.yAxis)
	end

	for layer = 0, 2 do
		local x = -slab * 0.5
		while x < long + slab * 0.5 do
			local wide = slab * between(pen, 0.55, 1.5)
			local mid = x + wide / 2
			local swing = wave(mid / (slab * 7), layer * 5, seed)
			local top = if layer == 0
				then high * (1 + 0.16 * swing + between(pen, -0.05, 0.05))
				elseif layer == 1 then high * (0.62 + 0.3 * swing + between(pen, -0.08, 0.08))
				else high * (0.26 + 0.24 * swing + between(pen, -0.07, 0.07))
			local out = depth * layer * 0.45 + relief * wave(mid / (slab * 5), 40, seed)
			local y = -between(pen, 1, 3)
			while y < top - 1 do
				local tall = math.min(math.max(high * between(pen, 0.16, 0.5), slab * 1.4), top - y)
				if top - y - tall < slab then
					tall = top - y
				end
				local t = (y + tall / 2) / high
				local lean = over * slab * (if layer == 0 then 1.3 else 0.7) * math.max(0, t - 0.35) * between(pen, 0, 2)
				local thick = slab * between(pen, 0.9, 1.7)
				local frame = place(mid, out + lean + between(pen, -0.18, 0.28) * slab, y + tall / 2)
					* Core.turn(between(pen, -3, 3), between(pen, -9, 9), between(pen, -2, 2))
				block(pen, "solid", v3(wide * 1.1, tall * 1.04, thick), frame, tint(pen, ramp, 0.08 + 0.78 * t, 0.17), o.material)

				-- a fin in the crack beside it, and a chip that broke loose
				if chance(pen, 0.55) then
					local size = v3(slab * between(pen, 0.12, 0.3), tall * between(pen, 0.3, 0.85), thick * 0.7)
					local fin = frame * CFrame.new(wide * between(pen, -0.55, 0.55), tall * between(pen, -0.2, 0.2), -thick * 0.32)
					block(pen, "detail", size, fin * Core.loose(pen, 4), tint(pen, ramp, 0.2 + 0.75 * t, 0.25), o.material)
				end
				if chance(pen, 0.4) then
					local size = v3(between(pen, 0.25, 0.6), between(pen, 0.2, 0.7), between(pen, 0.2, 0.4)) * slab
					local chip = frame * CFrame.new(wide * between(pen, -0.4, 0.4), tall * between(pen, -0.45, 0.45), -thick * 0.5)
					block(pen, "detail", size, chip * Core.loose(pen, 7), tint(pen, ramp, 0.25 + 0.7 * t, 0.25), o.material)
				end
				y += tall

				-- a ledge between two slabs, with what grows on it
				if y < high * 1.05 and chance(pen, (o.ledges or 0.4) * (if y >= top - 1 then 1.4 else 0.7)) then
					local size = v3(wide * between(pen, 1.1, 1.7), slab * between(pen, 0.16, 0.3), thick * between(pen, 1.1, 1.5))
					local ledge = place(mid, out + lean + slab * between(pen, 0.1, 0.5), y) * Core.turn(0, between(pen, -12, 12), between(pen, -3, 3))
					block(pen, "solid", size, ledge, tint(pen, ramp, 0.3 + 0.6 * t, 0.15), o.material)
					local lid = ledge * CFrame.new(0, size.Y * 0.62, -size.Z * 0.03) * Core.turn(0, between(pen, -6, 6), 0)
					block(pen, "shape", v3(size.X * 1.03, size.Y * 0.5, size.Z * 1.02), lid, tint(pen, cover, 0.7, 0.3))
					for _ = 1, 3 do
						local drip = v3(slab * between(pen, 0.12, 0.3), slab * between(pen, 0.2, 0.7), slab * 0.1)
						local hang = lid * CFrame.new(size.X * between(pen, -0.46, 0.46), -drip.Y * 0.4, -size.Z * 0.51)
						block(pen, "detail", drip, hang, tint(pen, cover, 0.45, 0.3))
					end
				end
			end
			x += wide * 0.92
		end
	end

	local stones = math.floor(long / slab * 3.2 * (o.rubble or 0.6))
	for _ = 1, stones do
		local size = v3(between(pen, 0.4, 1.2), between(pen, 0.3, 0.9), between(pen, 0.4, 1.1)) * slab * between(pen, 0.3, 1)
		local out = depth * between(pen, 0.9, 1.7) + slab * 0.5
		local frame = place(between(pen, 0, long), out, size.Y * 0.25) * Core.loose(pen, 24)
		block(pen, if size.Y > 1.4 then "solid" else "detail", size, frame, tint(pen, ramp, 0.3, 0.3), o.material)
	end
	return Core.close(pen, parent, at)
end

export type RockOptions = Core.Common & { size: number?, count: number?, ramp: Ramp?, cover: Ramp?, material: Enum.Material? }

-- A group of boulders: every stone is a core with three or four slabs broken off it.
function Nature.rocks(parent: Instance, at: CFrame, options: RockOptions?): Model
	local o: RockOptions = options or {}
	local pen = Core.open("Rocks", o, 200)
	local size, ramp = o.size or 5, o.ramp or ramps.stone
	for i = 1, o.count or 4 do
		local s = size * (if i == 1 then 1 else between(pen, 0.25, 0.6))
		local far = if i == 1 then 0 else size * between(pen, 0.5, 1.1)
		local round = i * 2.4 + between(pen, -0.4, 0.4)
		local stone = at * CFrame.new(math.cos(round) * far, s * 0.26, math.sin(round) * far) * CFrame.Angles(0, between(pen, 0, 6), 0) * Core.loose(pen, 10)
		block(pen, "solid", v3(s, s * 0.8, s * 0.85), stone, tint(pen, ramp, 0.4), o.material)
		for n = 1, 5 do
			local side = stone * CFrame.Angles(0, n * 1.26 + between(pen, -0.3, 0.3), 0) * CFrame.new(0, s * between(pen, -0.2, 0.22), -s * 0.36)
			local slab = v3(between(pen, 0.4, 0.75), between(pen, 0.4, 0.75), between(pen, 0.2, 0.4)) * s
			block(pen, "shape", slab, side * Core.loose(pen, 14), tint(pen, ramp, 0.35 + n * 0.1, 0.2), o.material)
		end
		if o.cover then
			block(pen, "shape", v3(s * 0.8, s * 0.12, s * 0.7), stone * CFrame.new(0, s * 0.43, 0) * Core.loose(pen, 5), tint(pen, o.cover, 0.7))
			block(pen, "detail", v3(s * 0.4, s * 0.1, s * 0.45), stone * CFrame.new(s * 0.2, s * 0.5, -s * 0.1) * Core.loose(pen, 9), tint(pen, o.cover, 0.9))
		end
	end
	return Core.close(pen, parent, at)
end

export type BasaltOptions = Core.Common & {
	radius: number?,
	column: number?, -- distance between two flat sides
	low: number?,
	high: number?,
	hollow: number?, -- 0 to 1: how much of the middle stays free
	arc: number?, -- degrees; 360 for a full ring
	ramp: Ramp?,
	hot: Ramp?, -- glowing rings low on some columns
	material: Enum.Material?,
}

-- Six-sided columns side by side: three boxes, 60 degrees apart, make an exact hexagon.
function Nature.basalt(parent: Instance, at: CFrame, options: BasaltOptions?): Model
	local o: BasaltOptions = options or {}
	local pen = Core.open("Basalt", o, 1500)
	local radius, wide = o.radius or 16, o.column or 4
	local low, high, hollow = o.low or 3, o.high or 18, o.hollow or 0
	local ramp, seed = o.ramp or ramps.basalt, o.seed or 1
	local side, half = wide / math.sqrt(3), math.rad(o.arc or 360) / 2
	for row = -math.ceil(radius / wide * 1.2), math.ceil(radius / wide * 1.2) do
		for col = -math.ceil(radius / wide), math.ceil(radius / wide) do
			local x, z = (col + (row % 2) * 0.5) * wide, row * side * 1.5
			local far = math.sqrt(x * x + z * z) / radius
			if far <= 1 and far >= hollow and math.abs(math.atan2(x, z)) <= half then
				local rise = if hollow > 0 then (far - hollow) / (1 - hollow) else 1 - far
				local tall = low + (high - low) * math.clamp(rise + 0.4 * wave(x / 9, z / 9, seed), 0, 1) + between(pen, -0.7, 0.9)
				local foot = at * CFrame.new(x, 0, z) * Core.turn(between(pen, -1.5, 1.5), 0, between(pen, -1.5, 1.5))
				local tone = between(pen, 0.1, 0.7)
				for n = 0, 2 do
					local size = v3(wide * 0.97, tall + 2, side * 0.97)
					block(pen, if n == 0 then "solid" else "shape", size, foot * CFrame.new(0, tall / 2 - 1, 0) * Core.turn(0, n * 60, 0), tint(pen, ramp, tone, 0.08), o.material)
				end
				-- a lighter, broken lid, and joints around the column
				block(pen, "detail", v3(wide * 0.62, 0.3, wide * 0.55), foot * CFrame.new(0, tall + 0.1, 0) * Core.turn(0, between(pen, 0, 60), 0), tint(pen, ramp, 0.85, 0.15), o.material)
				if o.hot and chance(pen, 0.3) then
					for n = 0, 2 do
						local ring = foot * CFrame.new(0, tall * between(pen, 0.05, 0.3), 0) * Core.turn(0, n * 60, 0)
						block(pen, "detail", v3(wide * 0.99, 0.22, side * 0.99), ring, tint(pen, o.hot, 0.4), Enum.Material.Neon)
					end
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

-- Ground -----------------------------------------------------------------------------------

export type GroundOptions = Core.Common & {
	size: Vector2?, -- along X and Z
	cell: number?, -- mean side of a slab
	round: boolean?,
	bumps: number?, -- height of the hills in studs
	thick: number?,
	ramp: Ramp?,
	under: Ramp?, -- the edge below the top
	tufts: number?, -- 0 to 1: blades of grass
	blade: Ramp?,
	flowers: Ramp?,
	material: Enum.Material?,
}

-- One patch: slabs that overlap, each a little higher, lower or turned. No bare flat plane.
local function patch(pen: Pen, at: CFrame, o: GroundOptions)
	local size = o.size or Vector2.new(48, 48)
	local cell = math.max(o.cell or 4, math.sqrt(size.X * size.Y * 1.6 / pen.budget))
	local ramp, under, seed = o.ramp or ramps.grass, o.under or ramps.soil, o.seed or 1
	local thick, bumps = o.thick or 2, o.bumps or 0.6
	local nx, nz = math.ceil(size.X / cell), math.ceil(size.Y / cell)
	-- Spread what the budget leaves for grass over the whole patch, not over its first half.
	local cells = nx * nz * (if o.round then 0.8 else 1)
	local wanted = cells * (0.3 + (o.tufts or 0.35) * (if o.flowers then 13 else 6))
	local tufts = (o.tufts or 0.35) * math.clamp((pen.budget - pen.count - cells * 1.3) / wanted, 0.15, 1)
	for i = 0, nx - 1 do
		for k = 0, nz - 1 do
			local x = (i + 0.5) / nx * size.X - size.X / 2
			local z = (k + 0.5) / nz * size.Y - size.Y / 2
			local a, b = x / size.X * 2, z / size.Y * 2
			local far = if o.round then math.sqrt(a * a + b * b) else math.max(math.abs(a), math.abs(b))
			local rim = 1 + 0.16 * wave(x / 11, z / 11, seed + 5) - (if o.round then 0.06 else 0)
			if far <= rim then
				local y = bumps * wave(x / 17, z / 17, seed) + between(pen, -0.14, 0.14)
				local w, d = cell * between(pen, 1.08, 1.5), cell * between(pen, 1.08, 1.5)
				local frame = at * CFrame.new(x + between(pen, -0.5, 0.5), y - thick / 2, z + between(pen, -0.5, 0.5)) * Core.turn(between(pen, -1, 1), between(pen, -14, 14), between(pen, -1, 1))
				local tone = 0.55 + 0.35 * wave(x / 13, z / 13, seed + 9)
				block(pen, "solid", v3(w, thick, d), frame, tint(pen, ramp, tone, 0.13), o.material)
				if far > rim - 1.3 * cell / math.min(size.X, size.Y) * 2 then
					local drop = thick * between(pen, 0.7, 1.4)
					block(pen, "shape", v3(w * 0.92, drop, d * 0.92), frame * CFrame.new(0, -(thick + drop) / 2 + 0.2, 0) * Core.loose(pen, 4), tint(pen, under, 0.5, 0.4))
				end
				local top = frame * CFrame.new(0, thick / 2, 0)
				if chance(pen, 0.3) then
					block(pen, "detail", v3(cell * between(pen, 0.3, 0.8), 0.24, cell * between(pen, 0.3, 0.8)), top * CFrame.new(between(pen, -0.4, 0.4) * cell, 0.04, between(pen, -0.4, 0.4) * cell) * Core.turn(0, between(pen, 0, 90), 0), tint(pen, ramp, tone + 0.2, 0.2), o.material)
				end
				if chance(pen, tufts) then
					local spot = top * CFrame.new(between(pen, -0.45, 0.45) * cell, 0, between(pen, -0.45, 0.45) * cell)
					for n = 1, 6 do
						local tall = between(pen, 0.5, 2.1)
						local lean = Core.turn(0, n * 60 + between(pen, -25, 25), 0) * CFrame.new(0, 0, -between(pen, 0.05, 0.55)) * Core.turn(-between(pen, 4, 30), 0, 0)
						local blade = v3(between(pen, 0.2, 0.42), tall, 0.14)
						block(pen, "detail", blade, spot * lean * CFrame.new(0, tall * 0.45, 0), tint(pen, o.blade or ramp, tone + 0.05 + tall * 0.12, 0.14))
					end
					if o.flowers and chance(pen, 0.6) then
						local colour = tint(pen, o.flowers, 0.5, 0.5)
						for _ = 1, 4 do
							local bloom = spot * CFrame.new(between(pen, -1.1, 1.1), between(pen, 0.7, 1.9), between(pen, -1.1, 1.1)) * Core.loose(pen, 24)
							block(pen, "detail", v3(0.62, 0.16, 0.3), bloom, colour)
							block(pen, "detail", v3(0.3, 0.16, 0.62), bloom * CFrame.new(0, 0.03, 0), colour)
							block(pen, "detail", v3(0.2, 0.26, 0.2), bloom, Color3.fromHex("#ffe27a"))
						end
					end
				end
			end
		end
	end
end

function Nature.ground(parent: Instance, at: CFrame, options: GroundOptions?): Model
	local o: GroundOptions = options or {}
	local pen = Core.open("Ground", o, 900)
	patch(pen, at, o)
	return Core.close(pen, parent, at)
end

export type TerraceOptions = GroundOptions & { levels: number?, rise: number?, wall: Ramp? }

-- Patches on top of each other, each smaller and set back, held by a wall of upright slabs.
function Nature.terrace(parent: Instance, at: CFrame, options: TerraceOptions?): Model
	local o: TerraceOptions = options or {}
	local pen = Core.open("Terrace", o, 1200)
	local size, rise, levels = o.size or Vector2.new(48, 32), o.rise or 4, o.levels or 3
	local wall = o.wall or ramps.stone
	for level = 0, levels - 1 do
		local share = 1 - level * 0.62 / levels
		local wide, deep = size.X * share, size.Y * share
		local base = at * CFrame.new(between(pen, -0.06, 0.06) * size.X * math.min(level, 1), level * rise, (size.Y - deep) / 2 * 0.8)
		if level > 0 then
			local around = { v3(wide / 2, 0, deep / 2), v3(wide / 2, 0, -deep / 2), v3(-wide / 2, 0, -deep / 2), v3(-wide / 2, 0, deep / 2) }
			local long, x = Core.lengthOf(around), 0
			while x < long do
				local w = between(pen, 1.2, 3)
				local point, way = Core.walk(around, x + w / 2)
				local tall = rise * between(pen, 1, 1.18)
				local frame = base * CFrame.fromMatrix(point + v3(0, -rise + tall / 2 - 0.3, 0), -way, Vector3.yAxis)
				block(pen, "solid", v3(w * 1.05, tall, between(pen, 1, 2)), frame * Core.turn(between(pen, -4, 4), between(pen, -6, 6), 0), tint(pen, wall, 0.45, 0.35))
				x += w
			end
		end
		local floor = table.clone(o)
		floor.size, floor.seed = Vector2.new(wide, deep), (o.seed or 1) + level
		patch(pen, base, floor)
	end
	return Core.close(pen, parent, at)
end

export type IslandOptions = Core.Common & {
	radius: number?,
	depth: number?, -- of the rock below
	slab: number?,
	bumps: number?,
	ramp: Ramp?, -- the rock, dark point to light rim
	top: Ramp?,
	soil: Ramp?,
	blade: Ramp?,
	flowers: Ramp?,
	tufts: number?,
	roots: number?,
	round: boolean?,
}

-- A floating island: a green lid, a band of soil and a stepped cone of hanging slabs.
function Nature.island(parent: Instance, at: CFrame, options: IslandOptions?): Model
	local o: IslandOptions = options or {}
	local pen = Core.open("Island", o, 1400)
	local radius, seed = o.radius or 22, o.seed or 1
	local depth = o.depth or radius * 1.3
	local slab = math.max(o.slab or 3.4, math.sqrt(radius * radius * 3.1 * 4 / pen.budget))
	local ramp, soil = o.ramp or ramps.stone, o.soil or ramps.soil
	patch(pen, at, {
		size = Vector2.new(radius * 2.06, radius * 2.06), round = true, cell = slab * 1.15, bumps = o.bumps or 0.8, thick = 1.6,
		ramp = o.top or ramps.grass, under = o.top or ramps.grass, blade = o.blade, flowers = o.flowers, tufts = o.tufts, seed = seed,
	})
	local n = math.ceil(radius / slab)
	for i = -n, n do
		for k = -n, n do
			local x, z = i * slab + between(pen, -0.4, 0.4), k * slab + between(pen, -0.4, 0.4)
			local far = math.sqrt(x * x + z * z) / (radius * (1 + 0.16 * wave(x / 11, z / 11, seed + 5)))
			if far < 0.98 then
				-- long in the middle, short at the rim, in steps: a broken point, not a smooth cone
				local swell = 0.75 + 0.5 * wave(x / 8, z / 8, seed + 2)
				local long = depth * (1 - far ^ 1.35) * swell + slab * between(pen, 0.8, 1.8)
				local inside = far < 0.55
				local y = -1.2
				if not inside then
					block(pen, "shape", v3(slab * 1.15, 1.7, slab * 1.15), at * CFrame.new(x, -2, z) * Core.loose(pen, 6), tint(pen, soil, 0.5, 0.4))
					y = -2.6
				end
				while long > 0.6 do
					local tall = math.min(long, slab * between(pen, 1.4, 3.4))
					local t = 1 - math.clamp(-y / depth, 0, 1)
					local wide = slab * between(pen, 0.9, 1.35) * (0.72 + 0.4 * t)
					local frame = at * CFrame.new(x + between(pen, -0.5, 0.5), y - tall / 2, z + between(pen, -0.5, 0.5)) * Core.turn(between(pen, -4, 4), between(pen, -16, 16), between(pen, -4, 4))
					block(pen, "solid", v3(wide, tall * 1.08, wide * between(pen, 0.8, 1.2)), frame, tint(pen, ramp, t * 0.85, 0.16))
					if not inside and chance(pen, 0.5) then
						local chip = frame * CFrame.Angles(0, between(pen, 0, 6), 0) * CFrame.new(0, between(pen, -0.4, 0.4) * tall, -wide * 0.5)
						block(pen, "detail", v3(wide * 0.5, tall * between(pen, 0.2, 0.6), wide * 0.35), chip * Core.loose(pen, 8), tint(pen, ramp, t, 0.25))
					end
					y -= tall
					long -= tall
				end
			end
		end
	end
	for _ = 1, math.floor(radius * 0.7 * (o.roots or 1)) do
		local round, far = between(pen, 0, 6.28), radius * between(pen, 0.75, 0.98)
		local from = v3(math.cos(round) * far, -1, math.sin(round) * far)
		local down = between(pen, 0.15, 0.5) * depth
		local line = Core.curve({ from, from + v3(between(pen, -1, 1), -down * 0.5, between(pen, -1, 1)), from + v3(between(pen, -2, 2), -down, between(pen, -2, 2)) }, 5)
		Core.limb(pen, at, line, 0.3, 0.12, o.blade or ramps.leaf, { kind = "detail" })
	end
	return Core.close(pen, parent, at)
end

-- Trees ------------------------------------------------------------------------------------

-- A clump of leaves: blocks on an egg, dark below and light on top, with small ones around.
local function clump(pen: Pen, at: CFrame, radius: number, ramp: Ramp, count: number, squash: number)
	block(pen, "shape", v3(radius * 1.15, radius * 1.05 * squash, radius * 1.15), at * CFrame.Angles(0, between(pen, 0, 1.5), 0), ramp[1])
	local fine = math.sqrt(46 / count) -- more blocks are smaller blocks
	for i = 1, count do
		local y = 1 - (i - 0.5) / count * 1.85
		local flat = math.sqrt(math.max(0, 1 - y * y))
		local round = i * 2.399963 + between(pen, -0.3, 0.3)
		local way = v3(math.cos(round) * flat, y * squash, math.sin(round) * flat)
		local big = i % 5 < 2
		local size = radius * fine * (if big then between(pen, 0.44, 0.7) else between(pen, 0.2, 0.42))
		local place = at * CFrame.new(way * radius * (if big then between(pen, 0.62, 0.82) else between(pen, 0.8, 1.16)))
		local turned = place * CFrame.Angles(0, -round, 0) * Core.loose(pen, 22)
		local shape = v3(size, size * between(pen, 0.35, 0.7), size * between(pen, 0.75, 1.2))
		block(pen, if big then "shape" else "detail", shape, turned, tint(pen, ramp, 0.46 + 0.42 * y, 0.2))
	end
end

export type TreeOptions = Core.Common & {
	height: number?,
	style: ("round" | "broad" | "crooked" | "bare" | "willow")?,
	leaf: Ramp?,
	bark: Ramp?,
	clump: number?, -- blocks in one clump
	branches: number?,
	fruit: Ramp?,
}

-- A tree of clumps on a trunk that bends. "bare" has only branches, "willow" hanging strands.
function Nature.tree(parent: Instance, at: CFrame, options: TreeOptions?): Model
	local o: TreeOptions = options or {}
	local pen = Core.open("Tree", o, 520)
	local high, style = o.height or 18, o.style or "round"
	local leaf, bark = o.leaf or ramps.leaf, o.bark or ramps.wood
	local crooked = style == "crooked" or style == "bare"
	local bend = high * (if crooked then 0.2 else 0.07)
	local reach = high * (if style == "broad" then 0.42 elseif style == "round" then 0.24 else 0.36)
	local thick = high * (if crooked then 0.05 else 0.042) + 0.3

	local spine = Core.curve({
		v3(0, -2, 0), -- feet go deep: ground is never level
		v3(between(pen, -bend, bend), high * 0.24, between(pen, -bend, bend) * 0.6),
		v3(between(pen, -bend, bend), high * 0.48, between(pen, -bend, bend)),
		v3(between(pen, -bend, bend) * 1.3, high * 0.74, between(pen, -bend, bend)),
	}, if crooked then 12 else 8)
	Core.limb(pen, at, spine, thick, thick * 0.5, bark, { kind = "solid", round = true, loose = if crooked then 9 else 4 })
	for i = 1, 5 do -- roots
		local round = i * 1.257 + between(pen, -0.3, 0.3)
		local out = v3(math.cos(round), 0, math.sin(round))
		local line = { out * thick * 0.3 + v3(0, thick * 1.5, 0), out * thick * 1.5 + v3(0, thick * 0.4, 0), out * thick * between(pen, 2.4, 3.4) + v3(0, -0.3, 0) }
		Core.limb(pen, at, line, thick * 0.5, thick * 0.25, bark, { dark = 0.2, light = 0.4 })
	end

	local crown = spine[#spine]
	if style ~= "bare" then
		clump(pen, at * CFrame.new(crown + v3(0, high * 0.1, 0)), high * (if style == "broad" then 0.2 else 0.22), leaf, o.clump or 46, 0.75)
	end
	local count = o.branches or (if style == "round" then 5 else 7)
	for i = 1, count do
		local round = i * 2.4 + between(pen, -0.4, 0.4)
		local t = 0.5 + 0.45 * (i / count)
		local from = spine[math.clamp(math.floor(t * #spine), 1, #spine)]
		local out = v3(math.cos(round), 0, math.sin(round)) * reach * between(pen, 0.75, 1.1)
		local rise = high * (if style == "broad" then between(pen, 0.06, 0.16) else between(pen, 0.02, 0.2))
		local tip = from + out + v3(0, rise, 0)
		local elbow = from + out * 0.5 + v3(between(pen, -1, 1), rise * (if crooked then between(pen, -0.3, 1.4) else 0.3), between(pen, -1, 1))
		Core.limb(pen, at, Core.curve({ from, elbow, tip }, if crooked then 6 else 4), thick * 0.42, thick * 0.16, bark, { loose = if crooked then 10 else 4 })
		if style == "bare" then
			for _ = 1, 3 do -- twigs like fingers
				local twig = tip + v3(between(pen, -1, 1), between(pen, -0.5, 0.9), between(pen, -1, 1)) * high * 0.13
				Core.limb(pen, at, { tip, (tip + twig) / 2 + v3(0, between(pen, -0.4, 0.4), 0), twig }, thick * 0.15, thick * 0.05, bark, { kind = "detail", loose = 8 })
			end
		else
			clump(pen, at * CFrame.new(tip), high * between(pen, 0.12, 0.18), leaf, math.floor((o.clump or 46) * 0.75), if style == "broad" then 0.55 else 0.75)
		end
		if style == "willow" then
			for _ = 1, 5 do
				local start = tip + v3(between(pen, -1, 1), -0.1, between(pen, -1, 1)) * high * 0.14
				local long = high * between(pen, 0.2, 0.42)
				Core.limb(pen, at, { start, start + v3(between(pen, -0.4, 0.4), -long * 0.5, 0), start + v3(between(pen, -0.8, 0.8), -long, 0) }, 0.32, 0.16, leaf, { kind = "detail", dark = 0.7, light = 0.4, flat = 0.4 })
			end
		end
		if o.fruit and chance(pen, 0.7) then
			block(pen, "detail", v3(0.8, 0.8, 0.8), at * CFrame.new(tip + v3(0, -high * 0.12, 0)) * Core.loose(pen, 20), tint(pen, o.fruit, 0.5, 0.5))
		end
	end
	return Core.close(pen, parent, at)
end

export type PineOptions = Core.Common & { height: number?, width: number?, leaf: Ramp?, bark: Ramp?, tip: Ramp?, layers: number? }

-- A pine of hanging boughs in rings, smaller to the top; `tip` lays snow or light on the ends.
function Nature.pine(parent: Instance, at: CFrame, options: PineOptions?): Model
	local o: PineOptions = options or {}
	local pen = Core.open("Pine", o, 260)
	local high = o.height or 24
	local wide, layers = o.width or high * 0.42, o.layers or math.clamp(math.floor(high / 2.6), 6, 13)
	local leaf, bark = o.leaf or ramps.leaf, o.bark or ramps.wood
	Core.limb(pen, at, { v3(0, -2, 0), v3(between(pen, -0.3, 0.3), high * 0.45, 0), v3(0, high * 0.93, 0) }, high * 0.026 + 0.25, 0.16, bark, { kind = "solid" })
	for layer = 0, layers - 1 do
		local t = layer / (layers - 1)
		local y = high * (0.17 + 0.78 * t ^ 0.93)
		local reach = wide * 0.5 * (1 - t) ^ 0.85 + 0.5
		local count = math.max(4, math.floor(9 - 4 * t))
		for i = 1, count do
			local round = (i + (layer % 2) * 0.5) / count * 360 + between(pen, -9, 9)
			local long = reach * between(pen, 0.82, 1.18)
			local bough = at * CFrame.new(0, y + between(pen, -0.3, 0.3), 0) * Core.turn(0, round, 0) * Core.turn(-between(pen, 16, 32), 0, between(pen, -8, 8))
			local size = v3(math.max(reach * 6.28 / count * 0.86, 0.5), high * 0.024 + 0.22, long)
			block(pen, "shape", size, bough * CFrame.new(0, 0, -long * 0.5), tint(pen, leaf, 0.14 + 0.5 * t, 0.16))
			local ends = v3(size.X * 0.66, size.Y * 0.9, long * 0.42)
			block(pen, "detail", ends, bough * CFrame.new(between(pen, -0.2, 0.2), size.Y * 0.4, -long * 0.86) * Core.turn(-7, between(pen, -10, 10), 0), tint(pen, o.tip or leaf, 0.55 + 0.35 * t, 0.2))
		end
	end
	block(pen, "detail", v3(0.4, high * 0.09, 0.4), at * CFrame.new(0, high * 0.97, 0), tint(pen, o.tip or leaf, 0.9))
	return Core.close(pen, parent, at)
end

-- Sea and hanging plants -------------------------------------------------------------------

export type StrandOptions = Core.Common & { height: number?, count: number?, spread: number?, width: number?, ramp: Ramp?, leaves: number? }

local function strands(name: string, up: number, parent: Instance, at: CFrame, o: StrandOptions): Model
	local pen = Core.open(name, o, 500)
	local high, spread, wide = o.height or 16, o.spread or 4, o.width or 0.7
	local ramp = o.ramp or ramps.leaf
	for _ = 1, o.count or 5 do
		local round, far = between(pen, 0, 6.28), spread * math.sqrt(between(pen, 0, 1))
		local foot = v3(math.cos(round) * far, 0, math.sin(round) * far)
		local long, phase = high * between(pen, 0.55, 1.1), between(pen, 0, 6.28)
		local pieces = math.max(4, math.floor(long / 2))
		local line = {}
		for i = 0, pieces do
			local t = i / pieces
			local sway = math.sin(t * 4.4 + phase) * long * 0.06 * t
			table.insert(line, foot + v3(sway + t * long * 0.05, up * long * t, math.cos(t * 3.7 + phase) * long * 0.05 * t))
		end
		Core.limb(pen, at, line, wide * 0.5, wide * 0.22, ramp, { dark = if up > 0 then 0.1 else 0.55, light = if up > 0 then 0.9 else 0.3, flat = 0.35, loose = 7 })
		for i = 2, #line do -- a pair of blades at every joint
			for side = -1, 1, 2 do
				if chance(pen, o.leaves or 0.8) then
					local t = i / #line
					local size = v3(wide * between(pen, 1.6, 3), wide * between(pen, 0.5, 0.9), 0.14)
					local blade = at * CFrame.new(line[i]) * CFrame.Angles(0, phase + i * 0.6, 0) * Core.turn(0, 0, side * between(pen, 18, 48)) * CFrame.new(side * size.X * 0.5, 0, 0)
					block(pen, "detail", size, blade, tint(pen, ramp, (if up > 0 then t else 1 - t) * 0.8 + 0.15, 0.2))
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

function Nature.kelp(parent: Instance, at: CFrame, options: StrandOptions?): Model
	return strands("Kelp", 1, parent, at, options or {})
end

-- The same, hanging down from the frame.
function Nature.vines(parent: Instance, at: CFrame, options: StrandOptions?): Model
	local o: StrandOptions = table.clone(options or {} :: StrandOptions)
	o.width = o.width or 0.35
	return strands("Vines", -1, parent, at, o)
end

export type CoralOptions = Core.Common & { size: number?, kind: ("branch" | "tube" | "table" | "fan")?, ramp: Ramp?, tip: Ramp?, glow: boolean? }

function Nature.coral(parent: Instance, at: CFrame, options: CoralOptions?): Model
	local o: CoralOptions = options or {}
	local pen = Core.open("Coral", o, 220)
	local size, kind = o.size or 6, o.kind or "branch"
	local ramp = o.ramp or Core.palette({ "#5a2a8a", "#c04fc8", "#ff9ad8" }, 6)
	local tip = o.tip or Core.palette({ "#ffc2ee", "#fff0fb" }, 3)
	local glow = if o.glow then Enum.Material.Neon else nil
	if kind == "branch" then
		local function grow(from: Vector3, way: Vector3, long: number, thick: number, level: number)
			local to = from + way * long
			Core.limb(pen, at, { from, to }, thick, thick * 0.8, ramp, { kind = if level == 0 then "solid" else "shape", dark = level * 0.25, light = level * 0.25 + 0.3, loose = 6 })
			if level == 3 then
				block(pen, "detail", v3(thick * 1.9, thick * 2.2, thick * 1.9), at * CFrame.new(to) * Core.loose(pen, 20), tint(pen, tip, 0.5, 0.5), glow)
				return
			end
			for _ = 1, if level == 0 then 4 else 2 do
				local lean = v3(between(pen, -1, 1), between(pen, 0.35, 1), between(pen, -1, 1)).Unit
				grow(to, (way * 0.5 + lean).Unit, long * between(pen, 0.62, 0.85), thick * 0.7, level + 1)
			end
		end
		grow(v3(0, -0.3, 0), Vector3.yAxis, size * 0.3, size * 0.085, 0)
	elseif kind == "tube" then
		for i = 1, 8 do
			local round, far = i * 2.4, size * 0.09 * math.sqrt(i - 1)
			local tall, wide = size * between(pen, 0.4, 1) * (1.15 - i * 0.08), size * between(pen, 0.14, 0.2)
			local tube = at * CFrame.new(math.cos(round) * far * 1.6, 0, math.sin(round) * far * 1.6) * Core.turn(math.sin(round) * 14, 0, -math.cos(round) * 14)
			for n = 0, 1 do
				block(pen, "shape", v3(wide, tall, wide), tube * CFrame.new(0, tall / 2, 0) * Core.turn(0, n * 45, 0), tint(pen, ramp, 0.3 + i * 0.05, 0.15))
				block(pen, "detail", v3(wide * 1.22, wide * 0.4, wide * 1.22), tube * CFrame.new(0, tall, 0) * Core.turn(0, n * 45, 0), tint(pen, tip, 0.4, 0.4))
			end
			block(pen, "detail", v3(wide * 0.8, 0.12, wide * 0.8), tube * CFrame.new(0, tall + wide * 0.2, 0), ramp[1])
		end
	elseif kind == "table" then
		for level = 0, 3 do
			local wide = size * (1 - level * 0.2) * between(pen, 0.8, 1.05)
			local y = size * (0.18 + level * 0.2)
			local plate = at * CFrame.new(between(pen, -0.1, 0.1) * size, y, between(pen, -0.1, 0.1) * size) * Core.loose(pen, 6)
			block(pen, "shape", v3(size * 0.16, size * 0.26, size * 0.16), plate * CFrame.new(0, -size * 0.12, 0), ramp[1])
			for n = 0, 2 do
				local lid = plate * Core.turn(0, n * 30, 0)
				block(pen, if n == 0 then "solid" else "shape", v3(wide, size * 0.06, wide * 0.8), lid, tint(pen, ramp, 0.35 + level * 0.12, 0.15))
				for edge = -1, 1, 2 do
					block(pen, "detail", v3(wide * 0.3, size * 0.05, size * 0.05), lid * CFrame.new(0, size * 0.045, edge * wide * 0.4), tint(pen, tip, 0.5, 0.5))
				end
			end
		end
	else
		local ribs = 9
		for i = 0, ribs - 1 do
			local lean = (i / (ribs - 1) - 0.5) * 116
			local long = size * (1 - 0.3 * math.abs(lean) / 58) * between(pen, 0.9, 1.08)
			local rib = at * Core.turn(0, 0, lean)
			block(pen, "shape", v3(size * 0.045, long, size * 0.05), rib * CFrame.new(0, long / 2, 0), tint(pen, ramp, 0.35, 0.2))
			for n = 1, 4 do
				local y = long * (0.25 + 0.18 * n)
				block(pen, "detail", v3(y * 0.27, size * 0.035, size * 0.03), rib * CFrame.new(between(pen, -0.1, 0.1), y, 0) * Core.turn(0, 0, between(pen, -10, 10)), tint(pen, ramp, 0.4 + n * 0.12, 0.2))
			end
			block(pen, "detail", v3(size * 0.09, size * 0.09, size * 0.07), rib * CFrame.new(0, long, 0), tint(pen, tip, 0.5, 0.5), glow)
		end
	end
	return Core.close(pen, parent, at)
end

export type MushroomOptions = Core.Common & {
	height: number?,
	width: number?,
	cap: Ramp?, -- dark rim to light middle
	stem: Ramp?,
	glow: Color3?,
	light: number?, -- range of the lamp under the cap; 0 for none
}

-- A mushroom with a stepped eight-sided cap, glowing gills, spots and a skirt on the stem.
function Nature.mushroom(parent: Instance, at: CFrame, options: MushroomOptions?): Model
	local o: MushroomOptions = options or {}
	local pen = Core.open("Mushroom", o, 160)
	local high = o.height or 9
	local wide = o.width or high * 0.85
	local cap = o.cap or Core.palette({ "#1b2f8a", "#2f6ad8", "#69c8ff" }, 5)
	local stem = o.stem or Core.palette({ "#6c7fb8", "#c8d8f8" }, 4)
	local glow = o.glow or Color3.fromHex("#6fe9ff")
	local lean = v3(between(pen, -0.1, 0.1), 0, between(pen, -0.1, 0.1)) * high
	local spine = Core.curve({ v3(0, -1.6, 0), v3(0, high * 0.4, 0) + lean * 1.4, v3(0, high * 0.8, 0) + lean }, 5)
	Core.limb(pen, at, spine, wide * 0.1, wide * 0.065, stem, { kind = "solid", round = true, loose = 3 })
	local top = at * CFrame.new(spine[#spine]) * Core.loose(pen, 7)
	for n = 0, 3 do
		block(pen, "detail", v3(wide * 0.28, 0.16, wide * 0.06), top * CFrame.new(0, -high * 0.16, 0) * Core.turn(12, n * 45, 0), tint(pen, stem, 0.8))
	end
	-- the cap: rings that rise and shrink, each of two squares an eighth of a turn apart
	local rings = { { 0.86, 0, 0.09 }, { 1, 0.07, 0.11 }, { 0.88, 0.17, 0.12 }, { 0.66, 0.28, 0.11 }, { 0.38, 0.37, 0.09 } }
	for i, ring in rings do
		for n = 0, 1 do
			local side = wide * ring[1] * 0.86
			local frame = top * CFrame.new(0, wide * ring[2], 0) * Core.turn(0, n * 45, 0) * Core.loose(pen, 1.5)
			block(pen, if n == 0 then "solid" else "shape", v3(side, wide * ring[3], side), frame, tint(pen, cap, i * 0.17, 0.12))
		end
	end
	for n = 0, 7 do -- gills
		local gill = top * CFrame.new(0, -wide * 0.035, 0) * Core.turn(0, n * 45 + 22, 0)
		block(pen, "detail", v3(wide * 0.045, wide * 0.07, wide * 0.33), gill * CFrame.new(0, 0, -wide * 0.24), glow, Enum.Material.Neon)
	end
	for _ = 1, 9 do -- spots
		local level = pen.random:NextInteger(2, 4)
		local ring, side = rings[level], pen.random:NextInteger(0, 7) * 45
		local spot = top * CFrame.new(0, wide * ring[2], 0) * Core.turn(0, side, 0) * CFrame.new(between(pen, -0.24, 0.24) * wide * ring[1], between(pen, 0, 0.04) * wide, -wide * ring[1] * 0.435)
		block(pen, "detail", v3(wide * between(pen, 0.05, 0.11), wide * 0.07, 0.16), spot, glow, Enum.Material.Neon)
	end
	if o.light ~= 0 then
		local lamp = block(pen, "shape", v3(wide * 0.2, 0.2, wide * 0.2), top * CFrame.new(0, -wide * 0.07, 0), glow, Enum.Material.Neon)
		Core.lamp(lamp, glow, o.light or high * 2.4, 1.6)
	end
	return Core.close(pen, parent, at)
end

export type CrystalOptions = Core.Common & { size: number?, count: number?, ramp: Ramp?, foot: Ramp?, light: number? }

-- Crystals that burst from one point; a light core shines through darker edges.
function Nature.crystals(parent: Instance, at: CFrame, options: CrystalOptions?): Model
	local o: CrystalOptions = options or {}
	local pen = Core.open("Crystals", o, 200)
	local size, count = o.size or 8, o.count or 9
	local ramp = o.ramp or Core.palette({ "#3a1a9a", "#7a4aff", "#c8a8ff" }, 5)
	for i = 1, count do
		local far = (i - 1) / count
		local round = i * 137.5 + between(pen, -15, 15)
		local tall = size * (1 - 0.68 * far) * between(pen, 0.8, 1.1)
		local wide = size * between(pen, 0.09, 0.15) * (1.2 - 0.4 * far)
		local shaft = at * Core.turn(0, round, 0) * CFrame.new(0, 0, -size * 0.2 * far) * Core.turn(-between(pen, 34, 52) * far, between(pen, 0, 90), 0)
		block(pen, "shape", v3(wide, tall, wide), shaft * CFrame.new(0, tall / 2 - 0.4, 0), tint(pen, ramp, 0.3, 0.2))
		block(pen, "detail", v3(wide * 0.72, tall * 0.94, wide * 1.06), shaft * CFrame.new(0, tall / 2 - 0.3, 0), tint(pen, ramp, 0.7, 0.2), Enum.Material.Neon)
		for n = 1, 2 do -- the point, in steps
			local w = wide * (1 - n * 0.33)
			block(pen, "detail", v3(w, wide * 0.7, w), shaft * CFrame.new(0, tall - 0.4 + wide * (n * 0.62 - 0.3), 0), tint(pen, ramp, 0.75 + n * 0.1, 0.1), if n == 2 then Enum.Material.Neon else nil)
		end
	end
	for i = 1, 7 do
		local stone = at * Core.turn(0, i * 51, 0) * CFrame.new(0, 0, -size * 0.27) * Core.loose(pen, 25)
		block(pen, "shape", v3(between(pen, 0.14, 0.26), between(pen, 0.1, 0.2), 0.16) * size, stone, tint(pen, o.foot or ramps.stone, 0.3, 0.3))
	end
	if o.light ~= 0 then
		local heart = block(pen, "shape", v3(0.4, 0.4, 0.4), at * CFrame.new(0, size * 0.35, 0), ramp[#ramp], Enum.Material.Neon)
		Core.lamp(heart, ramp[math.max(1, #ramp - 1)], o.light or size * 2.6, 1.8)
	end
	return Core.close(pen, parent, at)
end

-- Water, lava and light --------------------------------------------------------------------

export type WaterOptions = Core.Common & { size: Vector2?, cell: number?, ramp: Ramp?, round: boolean?, transparency: number?, glints: number?, material: Enum.Material? }

-- A sheet of water: wide plates at slightly different heights, with light glints on top.
function Nature.water(parent: Instance, at: CFrame, options: WaterOptions?): Model
	local o: WaterOptions = options or {}
	local pen = Core.open("Water", o, 500)
	local size = o.size or Vector2.new(40, 40)
	local cell = math.max(o.cell or 7, math.sqrt(size.X * size.Y * 1.6 / pen.budget))
	local ramp = o.ramp or Core.palette({ "#1f6f8f", "#3fb0c0", "#8fe6e0" }, 5)
	for x = -size.X / 2 + cell / 2, size.X / 2, cell do
		for z = -size.Y / 2 + cell / 2, size.Y / 2, cell do
			local a, b = x / size.X * 2, z / size.Y * 2
			if not o.round or a * a + b * b < 1 + 0.14 * wave(x / 7, z / 7, o.seed or 1) then
				local tone = 0.42 + 0.4 * wave(x / 19, z / 12, o.seed or 1)
				local frame = at * CFrame.new(x, -0.5 + between(pen, -0.09, 0.09), z) * Core.turn(0, between(pen, -5, 5), 0)
				block(pen, "solid", v3(cell * 1.16, 1, cell * 1.16), frame, tint(pen, ramp, tone, 0.12), o.material, o.transparency)
				if chance(pen, o.glints or 0.35) then
					local glint = v3(cell * between(pen, 0.2, 0.7), 0.08, between(pen, 0.14, 0.4))
					block(pen, "detail", glint, frame * CFrame.new(between(pen, -2, 2), 0.52, between(pen, -2, 2)), tint(pen, ramp, 0.95, 0.06))
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

export type StreamOptions = Core.Common & { width: number?, ramp: Ramp?, bank: Ramp?, cover: Ramp?, glints: number? }

-- A stream along points: narrow plates that follow the bend, between banks of stones that
-- hide the edge of the water.
function Nature.stream(parent: Instance, at: CFrame, points: { Vector3 }, options: StreamOptions?): Model
	local o: StreamOptions = options or {}
	local pen = Core.open("Stream", o, 700)
	local wide = o.width or 9
	local ramp = o.ramp or Core.palette({ "#1f6f8f", "#3fb0c0", "#8fe6e0" }, 5)
	local bank, cover = o.bank or ramps.stone, o.cover or ramps.grass
	local line = Core.curve(points, 30)
	local long, x = Core.lengthOf(line), 0
	while x < long do
		local deep = between(pen, 1.6, 2.6)
		local point, way = Core.walk(line, x + deep / 2)
		local base = at * CFrame.fromMatrix(point, way:Cross(Vector3.yAxis).Unit * -1, Vector3.yAxis)
		local half = wide / 2 * (1 + 0.22 * wave(x / 9, 3, o.seed or 1))
		local side = -half
		while side < half do
			local w = math.min(between(pen, 1.8, 4), half - side + 0.6)
			local frame = base * CFrame.new(side + w / 2, -0.5 + between(pen, -0.05, 0.05), 0) * Core.turn(0, between(pen, -3, 3), 0)
			local shore = 1 - math.min(1, (half - math.abs(side + w / 2)) / half * 1.6)
			block(pen, "solid", v3(w * 1.08, 1, deep * 1.2), frame, tint(pen, ramp, 0.25 + 0.55 * shore, 0.16))
			if chance(pen, o.glints or 0.35) then
				block(pen, "detail", v3(between(pen, 0.12, 0.3), 0.06, between(pen, 0.6, 2.2)), frame * CFrame.new(between(pen, -0.5, 0.5) * w, 0.52, 0), tint(pen, ramp, 0.95, 0.05))
			end
			side += w
		end
		for edge = -1, 1, 2 do
			local s = between(pen, 0.9, 2.2)
			local stone = base * CFrame.new(edge * (half + s * 0.4), -0.1, between(pen, -0.4, 0.4)) * Core.turn(between(pen, -9, 9), between(pen, -30, 30), between(pen, -9, 9))
			block(pen, "solid", v3(s * 1.1, s * 0.95, deep * between(pen, 0.8, 1.2)), stone, tint(pen, bank, 0.5, 0.4))
			block(pen, "shape", v3(between(pen, 1.6, 3), 1.6, deep * 1.3), base * CFrame.new(edge * (half + 2.2), -0.5, 0) * Core.loose(pen, 7), tint(pen, cover, 0.6, 0.3))
			if chance(pen, 0.4) then
				block(pen, "detail", v3(s * 0.8, 0.3, s * 0.8), stone * CFrame.new(0, s * 0.5, 0), tint(pen, cover, 0.8, 0.2))
			end
		end
		x += deep
	end
	return Core.close(pen, parent, at)
end

export type FallOptions = Core.Common & { height: number?, width: number?, ramp: Ramp?, foam: Ramp?, glow: boolean?, throw: number?, air: boolean? }

-- A fall of narrow strips in three layers, foam at the lip and at the foot. With `glow` and the
-- lava ramp it is a fall of lava. The frame is at the foot; `throw` is how far it leaps out.
function Nature.waterfall(parent: Instance, at: CFrame, options: FallOptions?): Model
	local o: FallOptions = options or {}
	local pen = Core.open("Waterfall", o, 420)
	local high, wide, throw = o.height or 24, o.width or 8, o.throw or 2.5
	local ramp = o.ramp or Core.palette({ "#3f9ec8", "#7fd0ea", "#d8f6ff" }, 5)
	local foam = o.foam or Core.palette({ "#cdeef8", "#ffffff" }, 3)
	local material = if o.glow then Enum.Material.Neon else nil
	local x = -wide / 2
	while x < wide / 2 do
		local w = between(pen, 0.5, 1.5)
		for layer = 0, 1 do
			local y = high + between(pen, -0.2, 0.5) - layer * high * between(pen, 0.02, 0.3)
			while y > 0.4 do
				local tall = math.min(y, high * between(pen, 0.14, 0.4))
				local mid = y - tall / 2
				local out = throw * (1 - (mid / high) ^ 2) + layer * 0.45 + between(pen, -0.15, 0.25)
				local lean = math.deg(math.atan2(throw * 2 * mid / high, high))
				local frame = at * CFrame.new(x + w / 2 + between(pen, -0.2, 0.2), mid, -out) * Core.turn(lean, 0, 0)
				block(pen, "shape", v3(w * (1.1 - layer * 0.55), tall * 1.05, 0.5), frame, tint(pen, ramp, 0.35 + layer * 0.35 + 0.2 * mid / high, 0.2), material)
				y -= tall * (1 + layer * between(pen, 0.2, 1.1))
			end
		end
		x += w
	end
	for i = 1, math.floor(wide * 2.4) do
		local s = between(pen, 0.5, 1.7)
		local foot = at * CFrame.new(between(pen, -0.62, 0.62) * wide, between(pen, 0, 0.9), -throw - between(pen, -1.2, 2.2)) * Core.anyTurn(pen)
		block(pen, "detail", v3(s, s * 0.8, s), foot, tint(pen, foam, 0.5, 0.5), material)
		if i % 3 == 0 then
			local lip = at * CFrame.new(between(pen, -0.5, 0.5) * wide, high + 0.2, between(pen, -0.3, 1.4)) * Core.loose(pen, 12)
			block(pen, "detail", v3(s, 0.5, s * 1.3), lip, tint(pen, foam, 0.4, 0.4), material)
		end
	end
	if o.air ~= false then
		Core.air(pen.model, at * CFrame.new(0, 2, -throw), v3(wide, 3, 4), if o.glow then "embers" else "mist", { scale = 0.6 })
	end
	return Core.close(pen, parent, at)
end

export type LavaOptions = Core.Common & {
	size: Vector2?,
	round: boolean?,
	crust: number?, -- 0 to 1: how much is covered
	plate: number?, -- mean side of a crust slab
	ramp: Ramp?,
	rock: Ramp?,
	lights: number?,
	air: boolean?,
}

-- Lava under slabs of dark crust: the glow shows in the cracks, hotter where plates are few.
function Nature.lavaPool(parent: Instance, at: CFrame, options: LavaOptions?): Model
	local o: LavaOptions = options or {}
	local pen = Core.open("LavaPool", o, 700)
	local size = o.size or Vector2.new(40, 30)
	local plate = math.max(o.plate or 4, math.sqrt(size.X * size.Y * 2.2 / pen.budget))
	local ramp, rock, crust = o.ramp or ramps.lava, o.rock or ramps.basalt, o.crust or 0.6
	local seed = o.seed or 1
	local function inside(x: number, z: number, grow: number): boolean
		local a, b = x / size.X * 2, z / size.Y * 2
		return not o.round or a * a + b * b < grow + 0.16 * wave(x / 7, z / 7, seed)
	end
	local bed = plate * 1.7
	for x = -size.X / 2 + bed / 2, size.X / 2, bed do
		for z = -size.Y / 2 + bed / 2, size.Y / 2, bed do
			if inside(x, z, 1) then
				local tone = 0.45 + 0.5 * wave(x / 12, z / 12, seed + 3)
				local pool = block(pen, "shape", v3(bed * 1.15, 1, bed * 1.15), at * CFrame.new(x, -0.5 + between(pen, -0.08, 0.08), z) * Core.turn(0, between(pen, -8, 8), 0), tint(pen, ramp, tone, 0.12), Enum.Material.Neon)
				if pool then
					pool:AddTag("Lava") -- for the script that hurts whoever steps in
				end
			end
		end
	end
	for x = -size.X / 2, size.X / 2, plate do
		for z = -size.Y / 2, size.Y / 2, plate do
			local cover = wave(x / 12, z / 12, seed + 3)
			if inside(x, z, 1.12) and chance(pen, math.clamp(crust - 0.5 * cover, 0, 1)) then
				local w, d = plate * between(pen, 0.5, 1.02), plate * between(pen, 0.5, 1.02)
				local slab = at * CFrame.new(x + between(pen, -0.18, 0.18) * plate, between(pen, 0, 0.22), z + between(pen, -0.18, 0.18) * plate) * Core.turn(between(pen, -5, 5), between(pen, -40, 40), between(pen, -5, 5))
				block(pen, "solid", v3(w, 0.8, d), slab, tint(pen, rock, 0.4, 0.3))
				block(pen, "detail", v3(w * 0.62, 0.5, d * 0.55), slab * CFrame.new(between(pen, -0.1, 0.1) * w, 0.45, 0) * Core.loose(pen, 6), tint(pen, rock, 0.75, 0.25))
			end
		end
	end
	local lamps = o.lights or 3
	for i = 1, lamps do
		local x = if lamps == 1 then 0 else ((i - 0.5) / lamps - 0.5) * size.X * 0.8
		local lamp = block(pen, "shape", v3(1, 0.2, 1), at * CFrame.new(x, 0.1, (i % 2 - 0.5) * size.Y * 0.4), ramp[#ramp], Enum.Material.Neon)
		Core.lamp(lamp, ramp[math.ceil(#ramp / 2)], math.clamp(math.max(size.X, size.Y) * 0.7, 12, 60), 2.2)
	end
	if o.air ~= false then
		Core.air(pen.model, at * CFrame.new(0, 1, 0), v3(size.X * 0.8, 1, size.Y * 0.8), "embers")
	end
	return Core.close(pen, parent, at)
end

export type CloudOptions = Core.Common & { size: Vector3?, puffs: number?, ramp: Ramp? }

-- A cloud: flat puffs of blocks along X, light above and tinted below. It carries nobody.
function Nature.cloud(parent: Instance, at: CFrame, options: CloudOptions?): Model
	local o: CloudOptions = options or {}
	local pen = Core.open("Cloud", o, 260)
	local size, ramp = o.size or v3(36, 8, 16), o.ramp or Core.palette({ "#b9c4e6", "#f2f5fd", "#ffffff" }, 5)
	local puffs = o.puffs or 7
	local count = math.floor(pen.budget / puffs)
	for i = 1, puffs do
		local x = ((i - 0.5) / puffs - 0.5) * 2
		local swell = math.sqrt(1 - x * x * 0.8)
		local mid = at * CFrame.new(x * size.X * 0.42, between(pen, -0.1, 0.16) * size.Y, between(pen, -0.3, 0.3) * size.Z)
		for n = 1, count do
			local y = 1 - (n - 0.5) / count * 1.5 -- flat below
			local flat = math.sqrt(math.max(0, 1 - y * y))
			local round = n * 2.399963 + i
			local reach = v3(size.X / puffs * 0.95, size.Y * 0.5, size.Z * 0.42) * swell
			local s = reach.X * between(pen, 0.4, 0.85)
			local place = mid * CFrame.new(v3(math.cos(round) * flat, y, math.sin(round) * flat) * reach) * Core.turn(between(pen, -5, 5), between(pen, 0, 90), between(pen, -5, 5))
			block(pen, "detail", v3(s, s * between(pen, 0.4, 0.62), s * between(pen, 0.7, 1.1)), place, tint(pen, ramp, 0.55 + 0.4 * y, 0.12))
		end
	end
	return Core.close(pen, parent, at)
end

export type ShaftOptions = Core.Common & { length: number?, width: number?, count: number?, spread: number?, colour: Color3?, transparency: number? }

-- Shafts of light: long, thin, almost clear neon planks. The frame is where they come from.
function Nature.shafts(parent: Instance, at: CFrame, options: ShaftOptions?): Model
	local o: ShaftOptions = options or {}
	local pen = Core.open("Shafts", o, 40)
	local long, wide, spread = o.length or 50, o.width or 3, o.spread or 30
	for _ = 1, o.count or 6 do
		local l = long * between(pen, 0.6, 1.1)
		local frame = at * CFrame.new(between(pen, -0.5, 0.5) * spread, 0, between(pen, -0.3, 0.3) * spread) * Core.turn(between(pen, -5, 5), between(pen, -30, 30), between(pen, -5, 5))
		block(pen, "detail", v3(wide * between(pen, 0.4, 1.5), l, 0.1), frame * CFrame.new(0, -l / 2, 0), o.colour or Color3.fromHex("#bff6ff"), Enum.Material.Neon, o.transparency or 0.93)
	end
	return Core.close(pen, parent, at)
end

export type HullOptions = Core.Common & {
	length: number?,
	profile: ((t: number) -> (number, number, number))?, -- half width, half height, rise at t 0 to 1
	rings: number?,
	around: number?,
	ramp: Ramp?, -- belly to back
	thick: number?,
	cover: ((t: number, turn: number) -> boolean)?, -- false leaves a hole; turn 0 is the back
	material: Enum.Material?,
}

-- The skin of a body: overlapping scales along Z, from the head (-Z) to the tail. For giant
-- creatures, wrecks, domes and boulders. Give it a profile, and `cover` for mouth or windows.
function Nature.hull(parent: Instance, at: CFrame, options: HullOptions?): Model
	local o: HullOptions = options or {}
	local pen = Core.open("Hull", o, 1200)
	local long, rings, around = o.length or 24, o.rings or 12, o.around or 14
	local profile = o.profile or function(t: number): (number, number, number)
		local r = math.sin(math.pi * math.clamp(t, 0.02, 0.98)) ^ 0.6 * long * 0.3
		return r, r, 0
	end
	local ramp, thick = o.ramp or ramps.stone, o.thick or long * 0.035
	for i = 0, rings - 1 do
		local t = (i + 0.5) / rings
		local wide, high, rise = profile(t)
		local w2, h2 = profile(math.min(t + 0.5 / rings, 1))
		local w1, h1 = profile(math.max(t - 0.5 / rings, 0))
		local slope = math.deg(math.atan2((w2 + h2 - w1 - h1) / 2, long / rings))
		for k = 0, around - 1 do
			local turn = (k + (i % 2) * 0.5) / around * 360
			if o.cover == nil or o.cover(t, turn) then
				local a = math.rad(turn)
				local side = (wide + high) * math.pi / around
				local out = CFrame.new(math.sin(a) * wide, rise + math.cos(a) * high, (t - 0.5) * long)
				local frame = at * out * Core.turn(0, 0, -turn) * Core.turn(-slope + between(pen, -4, 4), between(pen, -5, 5), between(pen, -4, 4))
				local size = v3(side * between(pen, 1.02, 1.22), thick * between(pen, 0.8, 1.5), long / rings * between(pen, 1.15, 1.45))
				block(pen, "shape", size, frame, tint(pen, ramp, 0.5 + 0.42 * math.cos(a), 0.14), o.material)
			end
		end
	end
	return Core.close(pen, parent, at)
end

return Nature
