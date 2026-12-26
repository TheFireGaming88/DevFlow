--!strict
-- Nature: the land with steps, paths and ponds, walls of rock, mountains, trees and plants, stones,
-- water, lava, clouds. Every piece takes its shapes from the style's `rock` and `crown`.
-- The front of a piece looks along the LookVector (-Z) of the frame it is given.

local Core = require(script.Parent.Core)

type Pen = Core.Pen
type Ramp = Core.Ramp
type Kind = Core.Kind
type Options = Core.Options

local block, shape, tint, between, chance = Core.block, Core.shape, Core.tint, Core.between, Core.chance
local wave, tones, loose, turn = Core.wave, Core.ramp, Core.loose, Core.turn
local v3 = Vector3.new
local NEON = Enum.Material.Neon

local Nature = {}

-- Leaves -----------------------------------------------------------------------------------

-- One side of a pointed leaf: a wedge laid flat, its long leg on the midrib.
local HALF = {
	[-1] = CFrame.fromMatrix(Vector3.zero, v3(0, 1, 0), v3(-1, 0, 0), v3(0, 0, 1)),
	[1] = CFrame.fromMatrix(Vector3.zero, v3(0, -1, 0), v3(1, 0, 0), v3(0, 0, 1)),
}

-- A leaf from `frame` along its -Z, folded like a roof along the midrib. `belly` (0 to 0.6) is where
-- it is widest; at 0 the leaf is a triangle of two parts, else a kite of four.
local function leaf(pen: Pen, frame: CFrame, long: number, wide: number, colour: Color3, role: string, fold: number?, belly: number?)
	local b, thick = belly or 0, math.clamp(wide * 0.12, 0.1, 0.35)
	for side = -1, 1, 2 do
		local half = frame * turn(0, 0, side * (fold or 14))
		local tip = long * (1 - b)
		local place = half * CFrame.new(side * wide / 4, 0, -long * b - tip / 2) * HALF[side]
		shape(pen, "detail", "Wedge", v3(thick, wide / 2, tip), place, colour, role)
		if b > 0 then
			local back = half * CFrame.new(side * wide / 4, 0, -long * b / 2) * turn(180, 0, 0) * HALF[side]
			shape(pen, "detail", "Wedge", v3(thick, wide / 2, long * b), back, colour, role)
		end
	end
end
Nature.leaf = leaf

-- An arching frond: `teeth` pairs of wedges along a curve, longest in the middle, that droop.
local function frond(pen: Pen, frame: CFrame, long: number, wide: number, lift: number, role: string, tone: number, teeth: number, fold: number)
	local y, z, pitch, piece = 0, 0, math.rad(lift), long / teeth
	for i = 1, teeth do
		local t = (i - 0.5) / teeth
		local w = wide * (math.sin(math.pi * math.clamp(t * 0.86 + 0.16, 0, 1)) * 0.75 + 0.25)
		local seg = frame * CFrame.new(0, y, z) * CFrame.Angles(pitch, 0, 0)
		if pen.style.snap >= 1 then
			block(pen, "shape", v3(math.max(1, wide * 0.7), 1, piece + 1), seg * CFrame.new(0, 0, -piece / 2), tint(pen, tones(pen, role), tone + t * 0.3, 0.1), role)
		else
			leaf(pen, seg, piece * (if i == teeth then 1.5 else 1.75), w, tint(pen, tones(pen, role), tone + t * 0.35, 0.08), role, fold)
		end
		y += math.sin(pitch) * piece
		z -= math.cos(pitch) * piece
		pitch -= math.rad((lift + 58) / teeth) * (0.6 + t)
	end
end

-- Crowns: the green mass of a tree or bush ---------------------------------------------------

-- A stone or a clump of flat triangles: `sides` corners below, as many above, one point on top.
local function facets(pen: Pen, at: CFrame, size: Vector3, colours: Ramp, role: string, tone: number, sides: number)
	local low, high, foot = {}, {}, {}
	for i = 0, sides - 1 do
		local a = (i + between(pen, -0.18, 0.18)) / sides * 6.283
		local b = (i + 0.5 + between(pen, -0.18, 0.18)) / sides * 6.283
		local r, q = between(pen, 0.42, 0.55), between(pen, 0.32, 0.44)
		foot[i] = v3(math.cos(a) * r * 0.7 * size.X, -size.Y * 0.42, math.sin(a) * r * 0.7 * size.Z)
		low[i] = v3(math.cos(a) * r * size.X, -size.Y * between(pen, 0.02, 0.16), math.sin(a) * r * size.Z)
		high[i] = v3(math.cos(b) * q * size.X, size.Y * between(pen, 0.2, 0.36), math.sin(b) * q * size.Z)
	end
	local top = v3(between(pen, -0.1, 0.1) * size.X, size.Y * 0.5, between(pen, -0.1, 0.1) * size.Z)
	local thick = math.min(size.X, size.Y, size.Z) * 0.24
	local function face(a: Vector3, b: Vector3, c: Vector3)
		local normal = (b - a):Cross(c - a)
		if normal:Dot(a + b + c) < 0 then
			a, b, normal = b, a, -normal
		end
		local up = normal.Unit.Y
		local colour = tint(pen, colours, tone + up * 0.34 + normal.Unit.X * 0.08, 0.05)
		Core.triangle(pen, "solid", at * a, at * b, at * c, thick, colour, role, at:VectorToWorldSpace(normal))
	end
	for i = 0, sides - 1 do
		local n = (i + 1) % sides
		face(foot[i], low[i], low[n])
		face(foot[i], low[n], foot[n])
		face(low[i], high[i], low[n])
		face(high[i], high[n], low[n])
		face(high[i], top, high[n])
	end
end

-- Blocks on an egg, dark below and light on top: the crown of the block-built style.
local function bricks(pen: Pen, at: CFrame, radius: number, colours: Ramp, role: string, count: number, squash: number)
	block(pen, "shape", v3(radius * 1.15, radius * 1.05 * squash, radius * 1.15), at * CFrame.Angles(0, between(pen, 0, 1.5), 0), colours[1], role)
	local fine = math.sqrt(46 / count) -- more blocks are smaller blocks
	for i = 1, count do
		local y = 1 - (i - 0.5) / count * 1.85
		local flat = math.sqrt(math.max(0, 1 - y * y))
		local round = i * 2.399963 + between(pen, -0.3, 0.3)
		local way = v3(math.cos(round) * flat, y * squash, math.sin(round) * flat)
		local big = i % 5 < 2
		local size = radius * fine * (if big then between(pen, 0.44, 0.7) else between(pen, 0.2, 0.42))
		local place = at * CFrame.new(way * radius * (if big then between(pen, 0.62, 0.82) else between(pen, 0.8, 1.16)))
		local turned = place * CFrame.Angles(0, -round, 0) * loose(pen, 20)
		block(pen, if big then "shape" else "detail", v3(size, size * between(pen, 0.35, 0.7), size * between(pen, 0.75, 1.2)), turned, tint(pen, colours, 0.46 + 0.42 * y, 0.2), role)
	end
end

-- A clump of leaves in the way of the style. `fine` (0.3 to 1.5) is how many small leaves it gets.
local function crown(pen: Pen, at: CFrame, radius: number, squash: number, role: string, tone: number?, fine: number?)
	local colours, way = tones(pen, role), pen.style.crown
	local base, small = tone or 0.45, fine or 1
	if way == "brick" then
		bricks(pen, at, radius, colours, role, math.floor(44 * small), squash)
	elseif way == "facet" then
		facets(pen, at, v3(radius * 2.1, radius * 2 * squash, radius * 2.1), colours, role, base, 6)
	elseif way == "soft" then
		shape(pen, "shape", "Puff", v3(radius * 1.7, radius * 1.6 * squash, radius * 1.7), at, tint(pen, colours, base - 0.12, 0.05), role)
		local count = math.floor(5 + 3 * small)
		for i = 1, count do
			local round = i * 2.4 + between(pen, -0.3, 0.3)
			local up = (i / count - 0.42) * 1.2
			local far = radius * math.sqrt(math.max(0.12, 1 - up * up)) * 0.72
			local r = radius * between(pen, 0.72, 1.05)
			local place = at * CFrame.new(math.cos(round) * far, up * radius * squash * 0.8, math.sin(round) * far)
			shape(pen, "shape", "Puff", v3(r, r * between(pen, 0.72, 0.9), r), place, tint(pen, colours, base + up * 0.55, 0.07), role)
		end
	elseif way == "block" then
		-- crossed blocks in uneven storeys, never the same square twice
		local storeys = math.max(3, math.floor(radius * squash * 0.9))
		local tall = math.max(1, math.floor(radius * 2 * squash / storeys + 0.5))
		for i = 0, storeys - 1 do
			local t = i / (storeys - 1)
			local r = math.max(2, math.floor(radius * (0.62 + 0.52 * math.sin(math.pi * (0.16 + 0.68 * t))) + 0.5))
			local shift = v3(math.floor(between(pen, -1, 1.99)), (i - storeys / 2 + 0.5) * tall, math.floor(between(pen, -1, 1.99)))
			local colour = tint(pen, colours, base - 0.2 + 0.5 * t, 0.08)
			block(pen, "shape", v3(2 * r, tall, 2 * r - 2), at * CFrame.new(shift), colour, role)
			block(pen, "shape", v3(2 * r - 2, tall, 2 * r), at * CFrame.new(shift), colour, role)
			for _ = 1, math.floor(3 * small + 0.5) do
				local side = pen.random:NextInteger(0, 3)
				local w = pen.random:NextInteger(1, math.max(2, math.floor(r * 0.8)))
				local place = at * CFrame.new(shift) * CFrame.Angles(0, side * math.pi / 2, 0) * CFrame.new(math.floor(between(pen, -r * 0.6, r * 0.6)), if chance(pen, 0.5) then -tall / 2 else 0, -r)
				block(pen, "detail", v3(w, 1, 2), place, tint(pen, colours, base + 0.4 * t, 0.2), role)
			end
		end
	else -- "slab": a dark heart under rings of large pointed leaves that overlap like feathers
		local heart = v3(radius * 1.06, radius * 1.2 * squash, radius * 1.06)
		for n = 0, 1 do
			block(pen, "shape", heart, at * CFrame.Angles(0, n * 0.785 + 0.2, 0), tint(pen, colours, base - 0.34 + n * 0.08, 0.05), role)
		end
		-- rings from the foot to the crest: angle from the top, pitch, length, leaves; every leaf lies
		-- on the round of the crown and lifts its tip a little
		for i, ring in { { 96, -74, 0.74, 9 }, { 66, -56, 0.92, 8 }, { 38, -34, 0.9, 7 }, { 9, -10, 0.72, 4 } } do
			local count = math.max(3, math.floor(ring[4] * math.clamp(small, 0.4, 1.3) + 0.5))
			local a = math.rad(ring[1])
			for k = 1, count do
				local round = (k + i * 0.5) / count * 360 + between(pen, -8, 8)
				local start = CFrame.new(0, math.cos(a) * radius * 0.86 * squash, 0) * turn(0, round, 0) * CFrame.new(0, 0, -math.sin(a) * radius * 0.8)
				local lies = at * start * turn((ring[2] + between(pen, -7, 7)) * (0.35 + 0.65 * squash), 0, between(pen, -7, 7))
				local wide = math.max(radius * 0.55, 6.283 * radius * math.sin(math.rad(math.min(ring[1] + 26, 90))) * 0.86 / count * 1.4)
				local tone = base - 0.3 + 0.17 * i + between(pen, -0.1, 0.1)
				leaf(pen, lies, radius * ring[3] * between(pen, 0.92, 1.14), wide, tint(pen, colours, tone, 0.04), role, -15, if small < 0.8 then 0 else 0.38)
			end
		end
	end
end
Nature.crown = crown

-- Trees ------------------------------------------------------------------------------------

-- A trunk through the points with roots that spread; it gives back the points of its curve.
local function trunk(pen: Pen, at: CFrame, points: { Vector3 }, thick: number, last: number, roots: number, role: string?): { Vector3 }
	local wood = role or "trunk"
	local line = Core.curve(points, math.max(4, math.floor((points[#points] - points[1]).Magnitude / (thick * 2.6) + 2)))
	Core.limb(pen, at, line, thick, last, tones(pen, wood), { kind = "solid", round = thick > 0.5, loose = 3, dark = 0.25, light = 0.65, role = wood })
	for i = 1, roots do
		local round = i / roots * 360 + between(pen, -18, 18)
		local foot = at * turn(0, round, 0)
		if pen.style.snap >= 1 then
			block(pen, "shape", v3(1, 2, 2), foot * CFrame.new(0, 0.6, -thick - 0.5), tint(pen, tones(pen, wood), 0.3), wood)
		else
			local long, high = thick * between(pen, 1.5, 2.4), thick * between(pen, 1.3, 2.6)
			-- the tall side of the wedge leans on the trunk, its slope runs out into the ground
			shape(pen, "shape", "Wedge", v3(thick * between(pen, 0.5, 0.8), high, long), foot * CFrame.new(0, high / 2 - 0.5, -thick * 0.55 - long / 2) * loose(pen, 4), tint(pen, tones(pen, wood), 0.3, 0.15), wood)
		end
	end
	return line
end

type Grow = (Pen, CFrame, number, Options) -> ()
local trees: { [string]: Grow } = {}

function trees.round(pen, at, high, o)
	local bend, thick = high * 0.07, high * 0.032 + 0.3
	local line = trunk(pen, at, { v3(0, -1.5, 0), v3(between(pen, -bend, bend), high * 0.3, between(pen, -bend, bend)), v3(between(pen, -bend, bend), high * 0.66, between(pen, -bend, bend)) }, thick, thick * 0.6, 5)
	local top, role = line[#line], o.leaf or "leaf"
	crown(pen, at * CFrame.new(top + v3(0, high * 0.13, 0)), high * 0.25, 0.86, role, 0.52, o.fine)
	for i = 1, if (o.fine or 1) < 0.45 then 1 else 3 do
		local round = i * 2.1 + between(pen, -0.4, 0.4)
		local tip = top + v3(math.cos(round) * high * 0.2, high * between(pen, -0.1, 0.03), math.sin(round) * high * 0.2)
		Core.limb(pen, at, { line[#line - 1], tip }, thick * 0.4, thick * 0.25, tones(pen, "trunk"), { role = "trunk" })
		crown(pen, at * CFrame.new(tip), high * between(pen, 0.15, 0.19), 0.8, role, 0.4, (o.fine or 1) * 0.7)
	end
end

function trees.broad(pen, at, high, o)
	local bend, thick, role = high * 0.09, high * 0.04 + 0.35, o.leaf or "leaf"
	local line = trunk(pen, at, { v3(0, -1.5, 0), v3(between(pen, -bend, bend), high * 0.26, between(pen, -bend, bend)), v3(between(pen, -bend, bend), high * 0.56, 0) }, thick, thick * 0.7, 6)
	local top = line[#line]
	crown(pen, at * CFrame.new(top + v3(0, high * 0.24, 0)), high * 0.2, 0.7, role, 0.6, o.fine)
	local arms = if (o.fine or 1) < 0.45 then 3 else 5
	for i = 1, arms do
		local round = i * 6.283 / arms + between(pen, -0.3, 0.3)
		local far = high * between(pen, 0.26, 0.36)
		local tip = top + v3(math.cos(round) * far, high * between(pen, 0.06, 0.16), math.sin(round) * far)
		local elbow = top + v3(math.cos(round) * far * 0.5, high * 0.02, math.sin(round) * far * 0.5)
		Core.limb(pen, at, Core.curve({ top - v3(0, high * 0.06, 0), elbow, tip }, 4), thick * 0.5, thick * 0.22, tones(pen, "trunk"), { role = "trunk", loose = 5 })
		crown(pen, at * CFrame.new(tip), high * between(pen, 0.13, 0.18), 0.6, role, 0.42, (o.fine or 1) * 0.7)
	end
end

function trees.birch(pen, at, high, o)
	local thick, lean = high * 0.022 + 0.3, high * 0.06
	for stem = 1, if (o.fine or 1) < 0.45 then 1 else 2 do
		local foot = v3(if stem == 1 then 0 else high * 0.09, 0, if stem == 1 then 0 else high * 0.05)
		local tall = high * (if stem == 1 then 1 else 0.72)
		local line = trunk(pen, at * CFrame.new(foot), { v3(0, -1.5, 0), v3(between(pen, -lean, lean), tall * 0.4, 0), v3(between(pen, -lean, lean), tall * 0.8, between(pen, -lean, lean)) }, thick, thick * 0.6, 3, "bone")
		for i = 2, #line - 1 do -- dark bark marks
			block(pen, "detail", v3(thick * 1.3, thick * 0.35, thick * 2.1), at * CFrame.new(foot + line[i]) * Core.spin(pen), tones(pen, "dark")[2], "trunk")
		end
		for i = 0, 2 do
			local spot = line[#line] + v3(between(pen, -0.06, 0.06) * high, (i - 1.2) * tall * 0.17, between(pen, -0.06, 0.06) * high)
			crown(pen, at * CFrame.new(foot + spot), tall * (0.15 - 0.022 * i), 0.95, o.leaf or "leaf2", 0.45 + 0.1 * i, (o.fine or 1) * 0.5)
		end
	end
end

-- A giant of the rain forest: buttress roots, a tall trunk with vines, flat storeys of leaves.
function trees.jungle(pen, at, high, o)
	local thick, lean, role = high * 0.034 + 0.5, high * 0.06, o.leaf or "leaf"
	local line = trunk(pen, at, { v3(0, -2, 0), v3(between(pen, -lean, lean), high * 0.35, between(pen, -lean, lean)), v3(between(pen, -lean, lean), high * 0.82, between(pen, -lean, lean)) }, thick, thick * 0.55, 0)
	for i = 1, 6 do
		local fin = at * turn(0, i * 60 + between(pen, -14, 14), 0)
		local tall, long = high * between(pen, 0.14, 0.26), high * between(pen, 0.08, 0.13)
		shape(pen, "solid", "Wedge", v3(math.max(1, thick * 0.4), tall, long), fin * CFrame.new(0, tall / 2 - 1, -thick * 0.7 - long / 2), tint(pen, tones(pen, "trunk"), 0.3, 0.14), "trunk")
	end
	local top = line[#line]
	crown(pen, at * CFrame.new(top + v3(0, high * 0.05, 0)), high * 0.2, 0.5, role, 0.6, o.fine)
	for i = if (o.fine or 1) < 0.45 then 3 else 1, 5 do
		local round = i * 2.4 + between(pen, -0.3, 0.3)
		local y = high * (0.46 + 0.075 * i)
		local far = high * between(pen, 0.17, 0.27)
		local from = v3(top.X * y / top.Y, y - high * 0.04, top.Z * y / top.Y)
		local tip = v3(math.cos(round) * far, y + high * 0.05, math.sin(round) * far)
		Core.limb(pen, at, { from, tip }, thick * 0.36, thick * 0.2, tones(pen, "trunk"), { role = "trunk" })
		crown(pen, at * CFrame.new(tip), high * between(pen, 0.1, 0.14), 0.48, role, 0.34 + 0.05 * i, (o.fine or 1) * 0.6)
		if pen.style.snap == 0 then
			for _ = 1, 2 do -- hanging vines
				local start = tip + v3(between(pen, -0.07, 0.07) * high, -high * 0.02, between(pen, -0.07, 0.07) * high)
				local long = high * between(pen, 0.12, 0.34)
				Core.limb(pen, at, { start, start + v3(between(pen, -0.6, 0.6), -long * 0.5, 0), start + v3(0, -long, 0) }, 0.16, 0.12, tones(pen, "moss"), { kind = "detail", role = "moss" })
			end
		end
	end
	for _ = 1, 4 do -- moss and small plants on the bark
		local y = high * between(pen, 0.1, 0.55)
		local spot = at * turn(0, between(pen, 0, 360), 0) * CFrame.new(0, y, -thick * 0.95)
		block(pen, "detail", v3(thick * between(pen, 0.6, 1), high * between(pen, 0.02, 0.06), 0.4), spot, tint(pen, tones(pen, "moss"), 0.5), "moss")
	end
end

function trees.palm(pen, at, high, o)
	local lean, thick, round = high * between(pen, 0.14, 0.3), high * 0.024 + 0.4, between(pen, 0, 6.28)
	local way = v3(math.cos(round), 0, math.sin(round))
	local points = Core.curve({ v3(0, -1.5, 0), way * lean * 0.25 + v3(0, high * 0.35, 0), way * lean + v3(0, high * 0.94, 0) }, math.max(5, math.floor(high / 2.2)))
	for i = 1, #points - 1 do -- rings that flare at the top
		local frame, long = Core.along(points[i], points[i + 1])
		local wide = 2 * thick * (1.25 - 0.45 * i / #points)
		local tone = if i % 2 == 0 then 0.42 else 0.66
		block(pen, "solid", v3(wide, long * 1.06, wide), at * frame, tint(pen, tones(pen, "trunk"), tone, 0.06), "trunk")
		if pen.style.snap == 0 then
			block(pen, "detail", v3(wide * 1.22, long * 0.3, wide * 1.22), at * frame * CFrame.new(0, long * 0.42, 0) * CFrame.Angles(0, 0.785, 0), tint(pen, tones(pen, "trunk"), tone + 0.14, 0.06), "trunk")
		end
	end
	local top = at * CFrame.new(points[#points])
	local count = o.fronds or 9
	for i = 1, count do
		local set = top * turn(0, i / count * 360 + between(pen, -9, 9), 0) * CFrame.new(0, 0.2, -thick * 0.5)
		frond(pen, set, high * between(pen, 0.4, 0.5), high * 0.13, if i % 2 == 0 then 34 else 12, o.leaf or "leaf", 0.32 + 0.12 * (i % 2), 5, 24)
	end
	for i = 1, 4 do
		local nut = top * turn(0, i * 90 + 20, 0) * CFrame.new(0, -0.6, -thick * 1.1)
		shape(pen, "detail", if pen.style.edge == "soft" then "Ball" else "Block", v3(1, 1, 1) * math.max(0.9, high * 0.045), nut * loose(pen, 20), tint(pen, tones(pen, "trunk"), 0.2), "trunk")
	end
end

-- Tree fern and cycad: what stood between the feet of the dinosaurs.
function trees.treefern(pen, at, high, o)
	local thick, lean = high * 0.05 + 0.3, high * 0.08
	local line = trunk(pen, at, { v3(0, -1, 0), v3(between(pen, -lean, lean), high * 0.4, 0), v3(between(pen, -lean, lean), high * 0.78, between(pen, -lean, lean)) }, thick, thick * 1.1, 0)
	for i = 2, #line - 1 do -- scars of old leaves
		for k = 0, 3 do
			local scale = at * CFrame.new(line[i]) * turn(0, k * 90 + i * 45, 0) * CFrame.new(0, 0, -thick * 0.95) * turn(-24, 0, 0)
			block(pen, "detail", v3(thick * 0.8, thick * 0.9, 0.3), scale, tint(pen, tones(pen, "trunk"), 0.6, 0.2), "trunk")
		end
	end
	for ring = 0, 1 do
		local count = 8 - ring * 2
		for i = 1, count do
			local set = at * CFrame.new(line[#line]) * turn(0, (i + ring * 0.5) / count * 360 + between(pen, -7, 7), 0)
			frond(pen, set, high * (0.62 - ring * 0.2), high * 0.2, 22 + ring * 34, o.leaf or "leaf", 0.4 + ring * 0.24, 5, 20)
		end
	end
end

function trees.banana(pen, at, high, o)
	local thick = high * 0.045 + 0.2
	trunk(pen, at, { v3(0, -1, 0), v3(0, high * 0.2, 0), v3(0, high * 0.42, 0) }, thick, thick * 0.7, 0, o.leaf or "leaf2")
	for i = 1, 7 do
		local steep = 66 - i * 5
		local set = at * CFrame.new(0, high * 0.38, 0) * turn(0, i * 137.5, 0) * turn(steep, 0, 0)
		local long, tone = high * between(pen, 0.5, 0.66), 0.4 + between(pen, -0.1, 0.24)
		if pen.style.snap >= 1 then
			frond(pen, at * CFrame.new(0, high * 0.4, 0) * turn(0, i * 90, 0), long, 3, 50, "leaf2", tone, 4, 0)
		else
			local colours = tones(pen, o.leaf or "leaf2")
			leaf(pen, set, long * 0.62, high * 0.19, tint(pen, colours, tone, 0.06), "leaf2", 18, 0.4)
			leaf(pen, set * CFrame.new(0, 0, -long * 0.42) * turn(-38, 0, 0), long * 0.6, high * 0.17, tint(pen, colours, tone + 0.14, 0.06), "leaf2", 18, 0.25)
			block(pen, "detail", v3(0.22, 0.22, long * 0.7), set * CFrame.new(0, 0.12, -long * 0.34), tint(pen, colours, 0.95, 0.05), "leaf2")
		end
	end
end

function trees.pine(pen, at, high, o)
	local wide, role = high * 0.44, o.leaf or "leaf"
	local colours = tones(pen, role)
	local tips = if pen.style.ramps.tip ~= pen.style.ramps.leaf then "tip" else nil
	trunk(pen, at, { v3(0, -1.5, 0), v3(0, high * 0.5, 0), v3(0, high * 0.86, 0) }, high * 0.028 + 0.3, 0.2, 4)
	local tiers = if pen.style.snap >= 1 then math.clamp(math.floor(high / 3.1), 4, 9) else math.clamp(math.floor(high / 2.3), 6, 10)
	for i = 0, tiers - 1 do
		local t = i / (tiers - 1)
		local y, r = high * (0.17 + 0.72 * t), wide * 0.5 * (1 - t) ^ 0.9 + high * 0.05
		local tall = high * 0.86 / tiers
		if pen.style.snap >= 1 then
			local side = math.max(2, math.floor(r * 2))
			local place = at * CFrame.new(0, math.floor(y + 0.5), 0)
			block(pen, "shape", v3(side, 1, math.max(1, side - 2)), place, tint(pen, colours, 0.3 + 0.4 * t, 0.08), role)
			block(pen, "shape", v3(math.max(1, side - 2), 1, side), place, tint(pen, colours, 0.3 + 0.4 * t, 0.08), role)
			block(pen, "shape", v3(math.max(1, side - 3), 2, math.max(1, side - 3)), place * CFrame.new(0, 1.5, 0), tint(pen, colours, 0.45 + 0.4 * t, 0.08), role)
		else
			-- boughs that hang like shingles; every second one longer
			local boughs = if t > 0.75 then 5 elseif t > 0.4 then 6 else 8
			for k = 1, boughs do
				local long = r * (if k % 2 == 0 then 1.46 else 1.24) * between(pen, 0.95, 1.06) + high * 0.02
				local set = at * CFrame.new(0, y + tall * 1.1, 0) * turn(0, (k + (i % 2) * 0.5) / boughs * 360 + between(pen, -4, 4), 0) * turn(-between(pen, 33, 39), 0, 0)
				local w = 6.283 * r / boughs * 1.45
				leaf(pen, set, long, w, tint(pen, colours, 0.24 + 0.4 * t + (k % 2) * 0.1, 0.07), role, -16, 0.66)
				if tips then
					leaf(pen, set * CFrame.new(0, 0.2, -long * 0.3), long * 0.68, w * 0.8, tint(pen, tones(pen, tips), 0.7, 0.2), tips, -16, 0.5)
				end
			end
			block(pen, "shape", v3(r * 0.6, tall, r * 0.6), at * CFrame.new(0, y + tall * 0.05, 0) * turn(0, 45 * i, 0), tint(pen, colours, 0.04, 0.03), role)
		end
	end
	leaf(pen, at * CFrame.new(0, high * 0.93, 0) * turn(90, 0, 0), high * 0.1, high * 0.045, tint(pen, colours, 0.8), role, 0, 0.3)
end

function trees.bamboo(pen, at, high, o)
	for _ = 1, o.stems or 7 do
		local foot = Core.spin(pen) * CFrame.new(high * 0.13 * math.sqrt(between(pen, 0, 1)), 0, 0)
		local tall, lean = high * between(pen, 0.6, 1.05), between(pen, -5, 5)
		local stem = at * foot * turn(lean, 0, between(pen, -5, 5))
		local joints = math.max(4, math.floor(tall / 2.4))
		for i = 0, joints - 1 do
			local piece = tall / joints
			block(pen, "shape", v3(0.5, piece * 0.94, 0.5), stem * CFrame.new(0, (i + 0.5) * piece, 0), tint(pen, tones(pen, "moss"), 0.35 + 0.4 * i / joints, 0.08), "moss")
			block(pen, "detail", v3(0.68, 0.16, 0.68), stem * CFrame.new(0, (i + 1) * piece, 0), tint(pen, tones(pen, "moss"), 0.9), "moss")
			if i > joints * 0.4 then
				for _ = 1, 2 do
					leaf(pen, stem * CFrame.new(0, (i + 1) * piece, 0) * turn(0, between(pen, 0, 360), 0) * turn(between(pen, -40, 10), 0, 0), between(pen, 1.6, 2.6), 0.5, tint(pen, tones(pen, "moss"), 0.7, 0.2), "moss", 10, 0.3)
				end
			end
		end
	end
end

function trees.acacia(pen, at, high, o)
	local thick = high * 0.035 + 0.3
	local line = trunk(pen, at, { v3(0, -1.5, 0), v3(between(pen, -1, 1) * high * 0.08, high * 0.4, 0), v3(between(pen, -1, 1) * high * 0.14, high * 0.7, 0) }, thick, thick * 0.6, 4)
	for i = 0, 4 do
		local round, far = i * 2.4, if i == 0 then 0 else high * between(pen, 0.24, 0.34)
		local tip = line[#line] + v3(math.cos(round) * far, high * between(pen, 0.1, 0.18), math.sin(round) * far)
		Core.limb(pen, at, { line[#line - 1], tip }, thick * 0.4, thick * 0.2, tones(pen, "trunk"), { role = "trunk" })
		crown(pen, at * CFrame.new(tip), high * between(pen, 0.15, 0.2), 0.32, o.leaf or "leaf", 0.5, 0.5)
	end
end

-- Branches without leaves: dead, haunted or in winter. `crooked` wears small crowns at the ends.
function trees.bare(pen, at, high, o)
	local bend, thick = high * 0.16, high * 0.045 + 0.3
	local line = trunk(pen, at, { v3(0, -2, 0), v3(between(pen, -bend, bend), high * 0.26, between(pen, -bend, bend) * 0.6), v3(between(pen, -bend, bend), high * 0.52, between(pen, -bend, bend)), v3(between(pen, -bend, bend) * 1.3, high * 0.8, between(pen, -bend, bend)) }, thick, thick * 0.4, 5)
	for i = 1, o.branches or 7 do
		local round, t = i * 2.4 + between(pen, -0.4, 0.4), 0.42 + 0.56 * i / 7
		local from = line[math.clamp(math.floor(t * #line + 0.5), 2, #line)]
		local out = v3(math.cos(round), 0, math.sin(round)) * high * between(pen, 0.2, 0.36)
		local tip = from + out + v3(0, high * between(pen, 0.04, 0.2), 0)
		local elbow = from + out * 0.5 + v3(between(pen, -1, 1), high * between(pen, -0.03, 0.12), between(pen, -1, 1))
		Core.limb(pen, at, Core.curve({ from, elbow, tip }, 4), thick * 0.4, thick * 0.12, tones(pen, "trunk"), { loose = 7, role = "trunk" })
		if o.crowns then
			crown(pen, at * CFrame.new(tip), high * between(pen, 0.09, 0.13), 0.55, o.leaf or "leaf", 0.45, 0.6)
		else
			for _ = 1, 3 do
				local twig = tip + v3(between(pen, -1, 1), between(pen, -0.4, 0.9), between(pen, -1, 1)) * high * 0.13
				Core.limb(pen, at, { tip, (tip + twig) / 2 + v3(0, between(pen, -0.4, 0.4), 0), twig }, thick * 0.14, thick * 0.05, tones(pen, "trunk"), { kind = "detail", loose = 7, role = "trunk" })
			end
		end
	end
end

function trees.crooked(pen, at, high, o)
	local with = table.clone(o)
	with.crowns = true
	trees.bare(pen, at, high, with)
end

function trees.blossom(pen, at, high, o)
	local with = table.clone(o)
	with.leaf = o.leaf or "leaf2"
	trees.broad(pen, at, high, with)
	for _ = 1, 10 do -- petals on the ground
		local spot = at * Core.spin(pen) * CFrame.new(high * between(pen, 0.05, 0.4), 0.12, 0)
		block(pen, "detail", v3(between(pen, 0.4, 1), 0.1, between(pen, 0.4, 0.9)), spot * Core.spin(pen), tint(pen, tones(pen, with.leaf), 0.8), with.leaf)
	end
end

function trees.willow(pen, at, high, o)
	local with = table.clone(o)
	trees.broad(pen, at, high, with)
	for i = 1, 26 do
		local round, far = i * 0.7, high * between(pen, 0.24, 0.44)
		local start = v3(math.cos(round) * far, high * between(pen, 0.56, 0.74), math.sin(round) * far)
		local long = high * between(pen, 0.2, 0.42)
		Core.limb(pen, at, { start, start + v3(between(pen, -0.4, 0.4), -long * 0.5, 0), start + v3(between(pen, -0.8, 0.8), -long, 0) }, 0.34, 0.16, tones(pen, o.leaf or "leaf"), { kind = "detail", dark = 0.7, light = 0.4, flat = 0.4, role = "leaf" })
	end
end

function trees.cactus(pen, at, high)
	local thick, tall = high * 0.07 + 0.2, high * 0.62
	local function arm(points: { Vector3 }, r: number)
		for i = 1, #points - 1 do
			local frame, long = Core.along(points[i], points[i + 1])
			for n = 0, 1 do -- ribs: two boxes an eighth of a turn apart
				block(pen, if n == 0 then "solid" else "shape", v3(2 * r, long + r * 1.4, 2 * r) * (1 - n * 0.03), at * frame * turn(0, n * 45, 0), tint(pen, tones(pen, "leaf"), 0.42 + n * 0.24, 0.06), "leaf")
			end
		end
	end
	arm({ v3(0, -1, 0), v3(0, tall * 0.5, 0), v3(0, tall, 0) }, thick)
	for i = 1, pen.random:NextInteger(1, 3) do
		local side, y = if i % 2 == 0 then 1 else -1, tall * between(pen, 0.28, 0.55)
		local far = thick * between(pen, 2.4, 3.4)
		arm({ v3(0, y, 0), v3(side * far, y, 0) }, thick * 0.62)
		arm({ v3(side * far, y, 0), v3(side * far, y + tall * between(pen, 0.24, 0.42), 0) }, thick * 0.62)
	end
	block(pen, "detail", v3(1, 0.7, 1) * thick, at * CFrame.new(0, tall + thick * 0.9, 0) * turn(0, 30, 0), tint(pen, tones(pen, "flower"), 0.6), "flower")
end

-- Sweets for the bright styles: balls on a stick, and a spiral on a pole.
function trees.ball(pen, at, high, o)
	local thick, role = high * 0.05 + 0.3, o.leaf or (if chance(pen, 0.3) then "leaf2" else "leaf")
	trunk(pen, at, { v3(0, -1, 0), v3(0, high * 0.3, 0), v3(between(pen, -0.5, 0.5), high * 0.55, 0) }, thick, thick * 0.8, 4)
	crown(pen, at * CFrame.new(0, high * 0.7, 0), high * 0.27, 0.92, role, 0.5, 1)
	for i = 1, 5 do
		local spot = at * CFrame.new(0, high * 0.7, 0) * turn(between(pen, -30, 40), i * 72, 0) * CFrame.new(0, 0, -high * 0.3)
		shape(pen, "detail", "Ball", v3(1, 1, 1) * high * 0.055, spot, tint(pen, tones(pen, "flower2"), 0.6), "flower2")
	end
end

function trees.lolly(pen, at, high)
	trunk(pen, at, { v3(0, -1, 0), v3(0, high * 0.4, 0), v3(0, high * 0.6, 0) }, high * 0.03 + 0.2, high * 0.03 + 0.2, 0, "trim")
	local face = at * CFrame.new(0, high * 0.74, 0) * CFrame.Angles(0, between(pen, -0.6, 0.6), 0) * turn(90, 0, 0)
	for i, ring in { { 0.52, "flower" }, { 0.4, "trim" }, { 0.28, "flower" }, { 0.15, "flower2" } } do
		shape(pen, "shape", "Tube", v3(high * ring[1] :: number, high * (0.07 + 0.012 * i), high * ring[1] :: number), face, tint(pen, tones(pen, ring[2] :: string), 0.5, 0.05), ring[2] :: string)
	end
end

-- A tree of light: a metal stem, floating plates and a glowing core.
function trees.holo(pen, at, high)
	local put = Core.put(pen, at)
	put("metal", v3(3, 0.8, 3), v3(0, 0.2, 0), 0.3)
	put("dark", v3(1, high * 0.5, 1), v3(0, high * 0.25, 0), 0.4, nil, "solid")
	put("glow2", v3(0.3, high * 0.5, 0.3), v3(0, high * 0.26, -0.45), 0.5, nil, "detail")
	for i = 0, 5 do
		local r = high * (0.3 - math.abs(i - 2) * 0.055)
		local role = if i % 2 == 0 then "leaf" else "leaf2"
		local plate = at * CFrame.new(0, high * (0.44 + i * 0.09), 0) * turn(0, i * 28, 0)
		for k = 0, 1 do
			block(pen, "shape", v3(r * 1.7, 0.5, r * 0.75), plate * turn(0, k * 60, 0), tint(pen, tones(pen, role), 0.5 + i * 0.06, 0.05), role)
		end
		block(pen, "detail", v3(r * 1.1, 0.16, 0.2), plate * CFrame.new(0, 0.32, 0), tones(pen, "glow2")[6], "glow2")
	end
end

function trees.mushroom(pen, at, high, o)
	Nature.mushroom(pen.model, at, { height = high * 0.7, seed = pen.random:NextInteger(1, 9999), style = pen.style, light = o.light })
end

function trees.crystal(pen, at, high, o)
	Nature.crystals(pen.model, at, { size = high * 0.55, seed = pen.random:NextInteger(1, 9999), style = pen.style, light = o.light or 0 })
end

-- kinds: round broad birch jungle palm treefern banana pine bamboo acacia bare crooked blossom
-- willow cactus ball lolly holo mushroom crystal. Options: kind, height, leaf (a role), fine.
function Nature.tree(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Tree", o, 900)
	local kind = o.kind or Core.pick(pen, pen.style.trees)
	local grow = trees[kind]
	if grow == nil then
		error(`WorldKit has no tree called {kind}`, 2)
	end
	pen.model.Name = o.name or `Tree_{kind}`
	grow(pen, at, o.height or 20, o)
	return Core.close(pen, parent, at)
end

-- Small plants and litter --------------------------------------------------------------------

local plants: { [string]: Grow } = {}

-- Blades of grass: pointed wedges that lean out of one spot.
function plants.tuft(pen, at, size)
	local colours = tones(pen, "ground")
	local count = if size > 1.6 then 6 else 4
	for i = 1, count do
		local tall = size * between(pen, 0.55, 1.1)
		if pen.style.snap >= 1 then
			block(pen, "detail", v3(0.4, tall, 0.4), at * CFrame.new(math.cos(i * 2) * 0.6, tall / 2, math.sin(i * 2) * 0.6), tint(pen, colours, 0.75, 0.2), "ground")
		else
			local set = at * turn(0, i / count * 360 + between(pen, -30, 30), 0) * CFrame.new(0, 0, -size * 0.14) * turn(-between(pen, 6, 30), 0, 0)
			shape(pen, "detail", "Wedge", v3(size * 0.16, tall, size * 0.2), set * CFrame.new(0, tall * 0.45, 0), tint(pen, colours, 0.55 + 0.4 * i / count, 0.14), "leaf")
		end
	end
end

function plants.flower(pen, at, size)
	local role = if chance(pen, 0.5) then "flower" else "flower2"
	for _ = 1, 3 do
		local tall = size * between(pen, 0.6, 1.1)
		local stem = at * Core.spin(pen) * CFrame.new(size * between(pen, 0.1, 0.5), 0, 0) * loose(pen, 10)
		block(pen, "detail", v3(0.14, tall, 0.14), stem * CFrame.new(0, tall / 2, 0), tint(pen, tones(pen, "leaf"), 0.6), "leaf")
		local head, colour, w = stem * CFrame.new(0, tall, 0) * loose(pen, 16), tint(pen, tones(pen, role), 0.6, 0.3), size * 0.34
		block(pen, "detail", v3(w * 1.5, 0.18, w * 0.62), head, colour, role)
		block(pen, "detail", v3(w * 0.62, 0.18, w * 1.5), head * CFrame.new(0, 0.03, 0), colour, role)
		block(pen, "detail", v3(w * 0.5, 0.26, w * 0.5), head * CFrame.new(0, 0.06, 0), tones(pen, "gold")[5], "gold")
	end
end

function plants.pebbles(pen, at, size)
	for i = 1, 3 do
		local s = size * between(pen, 0.28, 0.62) / math.sqrt(i)
		local place = at * CFrame.new(math.cos(i * 2.3) * size * 0.45 * (i - 1), s * 0.2, math.sin(i * 2.3) * size * 0.45 * (i - 1)) * Core.spin(pen) * loose(pen, 12)
		shape(pen, "detail", if pen.style.edge == "soft" then "Puff" else "Block", v3(s * 1.2, s * 0.7, s), place, tint(pen, tones(pen, "rock"), 0.5, 0.3), "rock")
	end
end

-- Flat patches of another tint, thin enough to walk over; on the grid where there are studs.
function plants.patch(pen, at, size)
	local role = if chance(pen, 0.6) then "ground2" elseif chance(pen, 0.5) then "soil" else "ground"
	for i = 1, 3 do
		local w, d = size * between(pen, 0.7, 1.7) / i, size * between(pen, 0.7, 1.5) / i
		local spot = v3(between(pen, -0.6, 0.6) * size, 0.02 + i * 0.05, between(pen, -0.6, 0.6) * size)
		if pen.style.studs then
			w, d = math.max(1, math.floor(w)), math.max(1, math.floor(d))
			spot = v3(math.floor(spot.X), spot.Y, math.floor(spot.Z))
		end
		block(pen, "detail", v3(w, 0.16, d), at * CFrame.new(spot) * (if pen.style.studs then CFrame.identity else Core.spin(pen)), tint(pen, tones(pen, role), 0.45, 0.3), role)
	end
end

function plants.fern(pen, at, size)
	local count = if size > 4 then 8 else 6
	for i = 1, count do
		local set = at * turn(0, i / count * 360 + between(pen, -12, 12), 0) * CFrame.new(0, 0.1, -size * 0.04)
		frond(pen, set, size * between(pen, 0.8, 1.05), size * 0.26, between(pen, 40, 58), "leaf", 0.36 + 0.12 * (i % 2), if size > 4 then 4 else 3, 18)
	end
end

function plants.monstera(pen, at, size)
	for i = 1, 6 do
		local round, up = i * 137.5, between(pen, 0.4, 0.95) * size
		local stem = at * turn(0, round, 0)
		local head = v3(0, up, -size * between(pen, 0.2, 0.55))
		Core.limb(pen, stem, { v3(0, 0, 0), head }, 0.12, 0.1, tones(pen, "leaf"), { kind = "detail", role = "leaf" })
		local set = stem * CFrame.new(head) * turn(-between(pen, 8, 34), between(pen, -20, 20), 0) * CFrame.new(0, 0, size * 0.16)
		leaf(pen, set, size * 0.72, size * 0.62, tint(pen, tones(pen, "leaf"), 0.35 + up / size * 0.4, 0.1), "leaf", 12, 0.32)
		block(pen, "detail", v3(0.12, 0.12, size * 0.56), set * CFrame.new(0, 0.08, -size * 0.3), tint(pen, tones(pen, "leaf"), 0.95, 0.04), "leaf")
	end
end

function plants.bush(pen, at, size)
	local role = if chance(pen, 0.3) then "leaf2" else "leaf"
	crown(pen, at * CFrame.new(0, size * 0.32, 0), size * 0.5, 0.78, role, 0.45, 0.7)
	if chance(pen, 0.45) then
		crown(pen, at * Core.spin(pen) * CFrame.new(size * 0.55, size * 0.2, 0), size * 0.32, 0.8, role, 0.55, 0.4)
	end
	if chance(pen, 0.5) then
		for i = 1, 5 do -- berries or blossom
			local spot = at * CFrame.new(0, size * 0.45, 0) * turn(between(pen, -10, 50), i * 72, 0) * CFrame.new(0, 0, -size * 0.52)
			block(pen, "detail", v3(1, 1, 1) * size * 0.1, spot * loose(pen, 30), tint(pen, tones(pen, "flower"), 0.6, 0.3), "flower")
		end
	end
end

function plants.reeds(pen, at, size)
	for i = 1, 7 do
		local tall = size * between(pen, 0.6, 1.1)
		local stem = at * turn(0, i * 51, 0) * CFrame.new(0, 0, -size * between(pen, 0.05, 0.3)) * loose(pen, 6)
		block(pen, "detail", v3(0.18, tall, 0.18), stem * CFrame.new(0, tall / 2, 0), tint(pen, tones(pen, "leaf"), 0.55), "leaf")
		if i % 2 == 0 then
			block(pen, "detail", v3(0.42, size * 0.2, 0.42), stem * CFrame.new(0, tall, 0), tint(pen, tones(pen, "trunk"), 0.4), "trunk")
		end
	end
end

function plants.log(pen, at, size)
	local r, long = size * 0.16, size * between(pen, 1, 1.5)
	local lie = at * CFrame.new(0, r * 0.8, 0) * turn(0, 0, 90)
	for n = 0, 1 do
		block(pen, if n == 0 then "solid" else "shape", v3(2 * r, long, 2 * r) * (1 - n * 0.03), lie * turn(0, n * 45, 0), tint(pen, tones(pen, "trunk"), 0.4 + n * 0.15), "trunk")
	end
	for side = -1, 1, 2 do -- the cut: light wood with a ring
		block(pen, "detail", v3(1.56 * r, 0.2, 1.56 * r), lie * CFrame.new(0, side * long * 0.5, 0) * turn(0, 22, 0), tint(pen, tones(pen, "plank"), 0.7), "plank")
		block(pen, "detail", v3(0.8 * r, 0.24, 0.8 * r), lie * CFrame.new(0, side * long * 0.5, 0) * turn(0, 22, 0), tint(pen, tones(pen, "plank"), 0.2), "plank")
	end
	block(pen, "detail", v3(long * 0.5, 0.3, r * 1.5), at * CFrame.new(long * 0.1, r * 1.8, 0) * loose(pen, 6), tint(pen, tones(pen, "moss"), 0.6), "moss")
	Core.limb(pen, at, { v3(long * 0.2, r, 0), v3(long * 0.26, r * 2.6, r) }, r * 0.35, r * 0.22, tones(pen, "trunk"), { kind = "detail", role = "trunk" })
end

function plants.stump(pen, at, size)
	local r = size * 0.3
	trunk(pen, at, { v3(0, -0.6, 0), v3(0, size * 0.25, 0), v3(0, size * 0.5, 0) }, r, r * 0.86, 5)
	block(pen, "detail", v3(r * 1.4, 0.2, r * 1.4), at * CFrame.new(0, size * 0.58, 0) * turn(0, 30, 0), tint(pen, tones(pen, "plank"), 0.7), "plank")
	block(pen, "detail", v3(r * 0.7, 0.26, r * 0.7), at * CFrame.new(0, size * 0.58, 0) * turn(0, 30, 0), tint(pen, tones(pen, "plank"), 0.25), "plank")
end

-- Small mushrooms in a group.
function plants.shrooms(pen, at, size)
	for i = 1, 4 do
		local tall = size * between(pen, 0.4, 1) / math.sqrt(i)
		local stem = at * turn(0, i * 100, 0) * CFrame.new(0, 0, -size * 0.3 * (i - 1) * 0.7) * loose(pen, 8)
		block(pen, "detail", v3(tall * 0.24, tall, tall * 0.24), stem * CFrame.new(0, tall / 2, 0), tint(pen, tones(pen, "bone"), 0.7), "bone")
		for n = 0, 1 do
			block(pen, "detail", v3(tall * 0.9, tall * 0.26, tall * 0.9), stem * CFrame.new(0, tall, 0) * turn(0, n * 45, 0), tint(pen, tones(pen, "cloth"), 0.5 + n * 0.1), "cloth")
		end
		block(pen, "detail", v3(tall * 0.56, tall * 0.2, tall * 0.56), stem * CFrame.new(0, tall * 1.18, 0), tint(pen, tones(pen, "cloth"), 0.8), "cloth")
	end
end

function plants.lilies(pen, at, size)
	for i = 1, 5 do
		local w = size * between(pen, 0.3, 0.6)
		local pad = at * turn(0, i * 77, 0) * CFrame.new(0, 0.06 + i * 0.01, -size * 0.32 * math.sqrt(i - 1))
		for n = 0, 1 do
			block(pen, "detail", v3(w, 0.14, w * 0.8), pad * turn(0, n * 60, 0), tint(pen, tones(pen, "leaf"), 0.6), "leaf")
		end
		if i == 2 then
			block(pen, "detail", v3(w * 0.4, 0.4, w * 0.4), pad * CFrame.new(0, 0.2, 0) * turn(0, 45, 0), tint(pen, tones(pen, "flower"), 0.8), "flower")
		end
	end
end

function plants.stone(pen, at, size)
	Nature.boulder(pen, at, size)
end

function plants.banana(pen, at, size, o)
	trees.banana(pen, at, size * 1.7, o)
end

function plants.bamboo(pen, at, size)
	trees.bamboo(pen, at, size * 2.6, { stems = 5 })
end

function plants.cactus(pen, at, size, o)
	trees.cactus(pen, at, size * 1.5, o)
end

function plants.mushroom(pen, at, size, o)
	trees.mushroom(pen, at, size * 1.3, o)
end

function plants.crystal(pen, at, size, o)
	trees.crystal(pen, at, size * 1.3, o)
end

-- kinds: tuft flower pebbles patch fern monstera bush reeds log stump shrooms lilies stone banana
-- bamboo cactus mushroom crystal. `size` is about the width in studs.
function Nature.plant(parent: Instance, at: CFrame, kind: string, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open(`Plant_{kind}`, o, 160)
	local grow = plants[kind]
	if grow == nil then
		error(`WorldKit has no plant called {kind}`, 2)
	end
	grow(pen, at, o.size or 3, o)
	return Core.close(pen, parent, at)
end

-- Several plants straight into the model of a pen: for ground cover, where a model each is a waste.
function Nature.grow(pen: Pen, at: CFrame, kind: string, size: number)
	plants[kind](pen, at, size, {})
end

-- Rock -------------------------------------------------------------------------------------

-- One boulder in the style's kind of rock.
function Nature.boulder(pen: Pen, at: CFrame, s: number, role: string?, mossy: boolean?)
	local kind, way = role or "rock", pen.style.rock
	local colours = tones(pen, kind)
	local stone = at * CFrame.new(0, s * 0.24, 0) * Core.spin(pen) * loose(pen, 9)
	if way == "facet" then
		facets(pen, stone, v3(s * 1.15, s * 0.95, s), colours, kind, 0.45, 6)
	elseif way == "soft" then
		shape(pen, "solid", "Puff", v3(s * 1.2, s * 0.9, s), stone, tint(pen, colours, 0.4, 0.08), kind)
		shape(pen, "shape", "Puff", v3(s * 0.7, s * 0.6, s * 0.66), stone * CFrame.new(s * 0.45, -s * 0.12, -s * 0.2), tint(pen, colours, 0.6, 0.08), kind)
	elseif way == "block" then
		block(pen, "solid", v3(s, s * 0.7, s * 0.9), stone, tint(pen, colours, 0.35, 0.1), kind)
		block(pen, "solid", v3(s * 0.6, s * 0.5, s * 0.7), stone * CFrame.new(s * 0.12, s * 0.5, 0), tint(pen, colours, 0.65, 0.1), kind)
		block(pen, "shape", v3(s * 0.5, s * 0.4, s * 0.4), stone * CFrame.new(-s * 0.55, -s * 0.1, -s * 0.4), tint(pen, colours, 0.5, 0.15), kind)
	elseif way == "spike" then
		for i = 1, 4 do
			local tall = s * between(pen, 0.7, 1.7) / (1 + i * 0.16)
			local slab = stone * turn(between(pen, 4, 20), i * 95, 0) * CFrame.new(0, tall * 0.2, -s * 0.2)
			block(pen, "solid", v3(s * 0.5, tall * 0.7, s * 0.36), slab, tint(pen, colours, 0.3, 0.14), kind)
			shape(pen, "shape", "Wedge", v3(s * 0.5, tall * 0.5, s * 0.36), slab * CFrame.new(0, tall * 0.59, 0), tint(pen, colours, 0.55, 0.14), kind)
		end
	elseif way == "brick" then
		block(pen, "solid", v3(s, s * 0.8, s * 0.85), stone, tint(pen, colours, 0.4), kind)
		for n = 1, 5 do
			local side = stone * CFrame.Angles(0, n * 1.26 + between(pen, -0.3, 0.3), 0) * CFrame.new(0, s * between(pen, -0.2, 0.22), -s * 0.36)
			local slab = v3(between(pen, 0.4, 0.75), between(pen, 0.4, 0.75), between(pen, 0.2, 0.4)) * s
			block(pen, "shape", slab, side * loose(pen, 12), tint(pen, colours, 0.35 + n * 0.1, 0.2), kind)
		end
	else
		Core.cut(pen, "solid", v3(s * 1.1, s * 0.82, s * 0.9), stone, s * 0.24, colours, 0.36, kind)
		local second = stone * turn(0, between(pen, 30, 70), 0) * CFrame.new(s * 0.48, -s * 0.12, s * 0.06) * loose(pen, 9)
		Core.cut(pen, "shape", v3(s * 0.6, s * 0.56, s * 0.66), second, s * 0.15, colours, 0.5, kind)
	end
	if mossy or (mossy == nil and chance(pen, 0.4)) then
		local lid = stone * CFrame.new(0, s * (if way == "block" then 0.78 else 0.41), 0)
		block(pen, "detail", v3(s * 0.62, 0.22 + s * 0.03, s * 0.5), lid * loose(pen, 4), tint(pen, tones(pen, "moss"), 0.6), "moss")
		block(pen, "detail", v3(s * 0.3, 0.3 + s * 0.03, s * 0.34), lid * CFrame.new(s * 0.2, 0.05, -s * 0.12), tint(pen, tones(pen, "moss"), 0.85), "moss")
	end
end

-- A group of boulders with pebbles at their feet. Options: size, count, role, moss.
function Nature.rocks(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Rocks", o, 220)
	local size = o.size or 5
	for i = 1, o.count or 3 do
		local s = size * (if i == 1 then 1 else between(pen, 0.3, 0.6))
		local round, far = i * 2.4 + between(pen, -0.4, 0.4), if i == 1 then 0 else size * between(pen, 0.7, 1.1)
		Nature.boulder(pen, at * CFrame.new(math.cos(round) * far, 0, math.sin(round) * far), s, o.role, o.moss)
	end
	for i = 1, 3 do
		plants.pebbles(pen, at * turn(0, i * 120, 0) * CFrame.new(0, 0, -size * 0.95), size * 0.22 + 0.4, o)
	end
	return Core.close(pen, parent, at)
end

-- What hangs over the edge of rock: a lid of moss or grass, tongues of it, a few plants.
local function lid(pen: Pen, frame: CFrame, wide: number, deep: number, cover: string, own: Ramp?)
	local colours = own or tones(pen, cover)
	block(pen, "solid", v3(wide * 1.08, 0.9, deep * 1.06), frame * CFrame.new(0, 0.2, 0), tint(pen, colours, 0.55, 0.12), cover)
	block(pen, "detail", v3(wide * between(pen, 0.4, 0.8), 0.5, deep * 0.6), frame * CFrame.new(wide * between(pen, -0.14, 0.14), 0.7, 0), tint(pen, colours, 0.8, 0.12), cover)
	local count = math.clamp(math.floor(wide / 1.9), 2, 5)
	for i = 1, count do
		local long = between(pen, 0.5, 2.4)
		local x = ((i - 0.5) / count - 0.5) * wide * 1.04
		block(pen, "detail", v3(wide / count * between(pen, 0.5, 0.95), long, 0.5), frame * CFrame.new(x, -long / 2 + 0.3, -deep * 0.53 - 0.1), tint(pen, colours, 0.5, 0.2), cover)
	end
	if chance(pen, 0.6) then
		plants.tuft(pen, frame * CFrame.new(between(pen, -0.4, 0.4) * wide, 0.7, -deep * 0.3), 1.8, {})
	end
end

-- A wall of rock along points (left to right as seen from its front), in the style's kind of rock.
-- o: height, slab (mean width), depth, relief, ledges, rubble, role, ramp, cover (role, ramp, false).
local function wall(pen: Pen, at: CFrame, path: { Vector3 }, o: Options)
	local high, long, seed = o.height or 40, Core.lengthOf(path), o.seed or 1
	local way = pen.style.rock
	local depth = o.depth or high * 0.22
	local slab = o.slab or (if way == "brick" then 3.6 else math.clamp(high * 0.2, 4, 9))
	local relief, role = o.relief or depth * 0.5, o.role or "rock"
	local grown: Ramp? = if typeof(o.cover) == "table" then o.cover else nil
	local cover = if o.cover == nil or grown then "moss" else o.cover
	local colours: Ramp = o.ramp or tones(pen, role)

	local function place(x: number, out: number, y: number): CFrame
		local point, along = Core.walk(path, math.clamp(x, 0, long))
		local side = along:Cross(Vector3.yAxis).Unit
		local spot = point + v3(0, y, 0) + side * out
		if pen.style.snap >= 1 then
			-- on the grid, turned by quarters towards the front
			local quarter = math.floor(math.atan2(side.X, side.Z) / 1.5708 + 0.5) * 1.5708
			return at * CFrame.new(math.floor(spot.X + 0.5), spot.Y, math.floor(spot.Z + 0.5)) * CFrame.Angles(0, quarter + math.pi, 0)
		end
		return at * CFrame.fromMatrix(spot, -along, Vector3.yAxis)
	end

	if way == "facet" then
		local columns, rows = math.max(2, math.floor(long / slab)), math.max(3, math.floor(high / slab))
		local net: { { Vector3 } } = {}
		for i = 0, columns do
			net[i] = {}
			local top = high * (1 + 0.24 * wave(i * 0.45, 2, seed) + between(pen, -0.06, 0.06))
			for k = 0, rows do
				local t = k / rows
				local out = relief * wave(i * 0.5, k * 0.6, seed) + (1 - t) * depth + between(pen, -0.14, 0.14) * slab
				net[i][k] = place(i / columns * long, out, top * t - 1).Position + v3(0, between(pen, -0.15, 0.15) * slab, 0)
			end
			net[i][rows + 1] = place(i / columns * long, -depth * 1.4, top).Position
		end
		for i = 0, columns - 1 do
			local front = place((i + 0.5) / columns * long, 0, 0)
			for k = 0, rows do
				local a, b, c, d = net[i][k], net[i + 1][k], net[i][k + 1], net[i + 1][k + 1]
				local lies = if k == rows then Vector3.yAxis else front.LookVector + v3(0, 0.3, 0)
				for _, face in if (i + k) % 2 == 0 then { { a, b, c }, { b, d, c } } else { { a, b, d }, { a, d, c } } do
					local normal = (face[2] - face[1]):Cross(face[3] - face[1]).Unit
					if normal:Dot(lies) < 0 then
						normal = -normal
					end
					local flat = normal.Y > 0.72 and cover
					local tone = 0.25 + 0.3 * k / rows + normal.Y * 0.3 + between(pen, -0.06, 0.06)
					Core.triangle(pen, "solid", face[1], face[2], face[3], slab * 0.4, tint(pen, if flat then tones(pen, cover) else colours, tone, 0.04), if flat then cover else role, normal)
				end
			end
		end
	else
		for layer = 0, if way == "brick" then 2 else 1 do
			local x = -slab * 0.4
			while x < long + slab * 0.4 do
				local wide = slab * between(pen, 0.7, 1.45)
				local mid = x + wide / 2
				local swing = wave(mid / (slab * 5), layer * 5, seed)
				local top = if layer == 0
					then high * (1 + 0.2 * swing + between(pen, -0.05, 0.05))
					elseif layer == 1 then high * (0.5 + 0.32 * swing + between(pen, -0.1, 0.1))
					else high * (0.24 + 0.2 * swing)
				local out = depth * layer * 0.55 + relief * wave(mid / (slab * 4), 40, seed)
				local thick = slab * between(pen, 1, 1.6)
				if way == "soft" then
					-- pillars with a round lid; the grass is a cushion on top
					local foot = place(mid, out, -1)
					shape(pen, "solid", "Tube", v3(wide * 1.3, top + 1, wide * 1.3), foot * CFrame.new(0, (top + 1) / 2, 0), tint(pen, colours, 0.3 + 0.2 * layer, 0.12), role)
					for ring = 1, 2 do
						local y = top * (0.3 * ring + between(pen, -0.06, 0.06))
						shape(pen, "shape", "Tube", v3(wide * 1.42, slab * 0.22, wide * 1.42), foot * CFrame.new(0, y, 0), tint(pen, colours, 0.55 + 0.12 * ring, 0.08), role)
					end
					if cover then
						shape(pen, "solid", "Tube", v3(wide * 1.5, 1.3, wide * 1.5), foot * CFrame.new(0, top + 1.4, 0), tint(pen, tones(pen, cover), 0.45, 0.1), cover)
						shape(pen, "shape", "Tube", v3(wide * 1.3, 0.7, wide * 1.3), foot * CFrame.new(0, top + 2.2, 0), tint(pen, tones(pen, cover), 0.75, 0.1), cover)
					end
				else
					local y = -between(pen, 1, 2)
					local lean = 0
					while y < top - 0.5 do
						local tall = math.min(math.max(slab * between(pen, 0.8, 1.7), high * 0.16), top - y)
						if top - y - tall < slab * 0.6 then
							tall = top - y
						end
						local t = math.clamp((y + tall / 2) / high, 0, 1)
						local tone = 0.14 + 0.52 * t + (if layer > 0 then 0.08 else 0)
						local frame = place(mid, out + lean, y + tall / 2) * turn(between(pen, -2, 2) * pen.style.tilt, between(pen, -6, 6) * pen.style.tilt, between(pen, -2, 2) * pen.style.tilt)
						block(pen, "solid", v3(wide * 1.06, tall * 1.02, thick), frame, tint(pen, colours, tone, 0.12), role)
						local fins = if way == "brick" then 2 else 1 + (if chance(pen, 0.6) then 1 else 0)
						for _ = 1, fins do -- a plank that stands before the slab
							local size = v3(wide * between(pen, 0.24, 0.5), tall * between(pen, 0.36, 0.84), between(pen, 0.5, 1.2))
							local fin = frame * CFrame.new(wide * between(pen, -0.4, 0.4), tall * between(pen, -0.12, 0.2), -thick / 2 - size.Z * 0.2)
							block(pen, "detail", size, fin * loose(pen, 3), tint(pen, colours, tone + 0.14, 0.18), role)
						end
						y += tall
						if y < top - 0.5 then
							if chance(pen, o.ledges or 0.5) then -- a ledge with something growing on it
								local shelf = place(mid, out + lean + slab * 0.16, y)
								block(pen, "solid", v3(wide * 1.16, slab * 0.18, thick * 1.12), shelf, tint(pen, colours, tone + 0.24, 0.1), role)
								if cover and chance(pen, 0.55) then
									lid(pen, shelf * CFrame.new(0, slab * 0.1, -thick * 0.18), wide * 0.9, thick * 0.8, cover, grown)
								end
							end
							lean += slab * between(pen, -0.22, 0.12)
						end
					end
					local crest = place(mid, out + lean, top)
					if way == "spike" then
						local tall = slab * between(pen, 0.9, 2.4)
						for n = 0, 1 do
							shape(pen, "shape", "Wedge", v3(wide * (0.98 - n * 0.4), tall * (1 - n * 0.3), thick * 0.9), crest * CFrame.new(n * wide * 0.3, tall / 2 * (1 - n * 0.3) - 0.2, 0) * turn(0, (if chance(pen, 0.5) then 180 else 0) + n * 90, between(pen, -5, 5)), tint(pen, colours, 0.62, 0.14), role)
						end
					elseif way == "slab" then
						local tall = slab * between(pen, 0.4, 0.9)
						Core.cut(pen, "solid", v3(wide * 1.12, tall, thick * 1.08), crest * CFrame.new(0, tall / 2 - 0.2, 0) * loose(pen, 2), tall * 0.55, colours, 0.62, role)
						if cover then
							lid(pen, crest * CFrame.new(0, tall - 0.1, 0), wide * 0.82, thick * 0.8, cover, grown)
						end
					elseif cover then
						lid(pen, crest, wide, thick, cover, grown)
					end
				end
				x += wide * 0.94
			end
		end
	end

	for _ = 1, math.floor(long / slab * 0.7 * (o.rubble or 1)) do
		local s = slab * between(pen, 0.24, 0.72)
		Nature.boulder(pen, place(between(pen, 0, long), depth * between(pen, 0.9, 1.5) + slab * 0.7, 0), s, role)
	end
end

function Nature.cliff(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Cliff", o, 1600)
	wall(pen, at, o.path or { v3(30, 0, 0), v3(-30, 0, 0) }, o)
	return Core.close(pen, parent, at)
end

-- A mountain: walls in rings, each set back on the last, crooked in outline, with a crest.
-- Options: radius, height, tiers, squash (depth against width), cover, role, ramp, rubble.
function Nature.mountain(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Mountain", o, 2200)
	local radius, high, seed = o.radius or 34, o.height or 48, o.seed or 1
	local tiers = o.tiers or math.clamp(math.floor(high / 13), 2, 5)
	local y, r = 0, radius
	for tier = 1, tiers do
		local tall = high / tiers * (1.24 - 0.44 * (tier - 1) / math.max(1, tiers - 1))
		local ring: { Vector3 } = {}
		local count = math.max(8, math.floor(r / 3))
		local shift = v3(wave(tier * 1.7, 1, seed), 0, wave(tier * 1.3, 9, seed)) * radius * 0.12 * (tier - 1)
		for i = 0, count do
			local a = -i / count * 6.283
			local far = r * (1 + 0.2 * wave(math.cos(a) * 1.3 + tier, math.sin(a) * 1.3, seed))
			table.insert(ring, shift + v3(math.cos(a) * far, 0, math.sin(a) * far * (o.squash or 0.9)))
		end
		ring[#ring] = ring[1]
		wall(pen, at * CFrame.new(0, y, 0), ring, {
			height = tall, seed = seed + tier, slab = o.slab or math.clamp(r * 0.24, 4, 9), depth = r * 0.12, relief = r * 0.06, role = o.role, ramp = o.ramp,
			cover = o.cover, rubble = if tier == 1 then o.rubble or 0.8 else 0, ledges = 0.35,
		})
		local core = v3(r * 1.5, tall, r * 1.35 * (o.squash or 0.9))
		block(pen, "solid", core, at * CFrame.new(shift + v3(0, y + tall / 2 - 0.6, 0)), (o.ramp or tones(pen, o.role or "rock"))[2], o.role or "rock")
		local top = if o.cover == false then o.role or "rock" elseif typeof(o.cover) == "string" then o.cover else "moss"
		block(pen, "solid", v3(core.X, 0.8, core.Z), at * CFrame.new(shift + v3(0, y + tall - 0.2, 0)), if o.cover == false and o.ramp then tint(pen, o.ramp, 0.6) else tint(pen, tones(pen, top), 0.5), top)
		y += tall * 0.94
		r *= 0.74
	end
	for i = 1, 4 do
		local far = if i == 1 then 0 else r * 0.7
		Nature.boulder(pen, at * CFrame.new(math.cos(i * 2) * far, y, math.sin(i * 2) * far), r * between(pen, 0.7, 1.1), o.role, false)
	end
	return Core.close(pen, parent, at)
end

-- The land ---------------------------------------------------------------------------------

local function lineOf(points: { Vector3 }): { Vector3 }
	return if #points < 3 then points else Core.curve(points, #points * 5)
end

-- How far a spot is from a line of points, and the height of the line there.
local function far(line: { Vector3 }, x: number, z: number): (number, number)
	local best, y = 1e9, 0
	for i = 1, #line - 1 do
		local a, b = line[i], line[i + 1]
		local wx, wz = b.X - a.X, b.Z - a.Z
		local long = wx * wx + wz * wz
		local t = if long < 1e-6 then 0 else math.clamp(((x - a.X) * wx + (z - a.Z) * wz) / long, 0, 1)
		local dx, dz = x - a.X - wx * t, z - a.Z - wz * t
		local d = dx * dx + dz * dz
		if d < best then
			best, y = d, a.Y + (b.Y - a.Y) * t
		end
	end
	return math.sqrt(best), y
end
Nature.farFrom = far

type Cell = { y: number, role: string, tone: number, used: boolean }

-- The land of a place. Never one flat plane: it rises in steps, wears patches, has edges of soil with
-- grass hanging over them, paths with kerbs, ponds, and a cover of tufts, flowers and pebbles.
-- Options: size (Vector2), cell (studs of one step), hills (height), rim (how far the border rises),
-- paths = { { points, width, role } } (points in the frame's space; their Y is the height),
-- flat = { { at, radius, y } }, ponds = { { at, radius, depth } or { points, width } },
-- shape = function(x, z) -> height added, round (an island), mask = function(x, z) -> is there land,
-- cover (0 to 2), kerbs (false for none), deep (outer edge).
function Nature.ground(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Ground", o, 5200)
	local style = pen.style
	local size: Vector2, seed = o.size or Vector2.new(96, 96), o.seed or 1
	local facet = style.rock == "facet"
	local cell = o.cell or (if facet then 7 elseif style.rock == "brick" then 3.2 else 4)
	local hills, step = o.hills or 4, if facet then 0 else o.step or 1
	local nx, nz = math.max(2, math.floor(size.X / cell + 0.5)), math.max(2, math.floor(size.Y / cell + 0.5))
	local cx, cz = size.X / nx, size.Y / nz
	local paths, ponds = {}, {}
	for _, path in o.paths or {} do
		table.insert(paths, { line = lineOf(path.points), half = (path.width or 9) / 2, role = path.role or "path" })
	end
	for _, pond in o.ponds or {} do
		local line = if pond.points then lineOf(pond.points) else { pond.at, pond.at + v3(0.01, 0, 0) }
		table.insert(ponds, { line = line, half = if pond.points then (pond.width or 10) / 2 else pond.radius or 10, deep = pond.depth or 3 })
	end

	local function level(x: number, z: number): (number, string)
		local wide = wave(x / 40, z / 40, seed) * 0.62 + wave(x / 15, z / 15, seed + 3) * 0.45
		local y = math.max(0, wide + 0.2) * hills * 1.15
		local edge = math.max(math.abs(x) / size.X, math.abs(z) / size.Y) * 2
		y += (o.rim or 0) * math.clamp((edge - 0.72) / 0.28, 0, 1) ^ 1.4 * (0.8 + 0.3 * wave(x / 13, z / 13, seed + 8))
		if o.shape then
			y += o.shape(x, z)
		end
		for _, zone in o.flat or {} do
			local d = math.sqrt((x - zone.at.X) ^ 2 + (z - zone.at.Z) ^ 2) - zone.radius * (1 + 0.1 * wave(x / 9, z / 9, seed + 2))
			local w = math.clamp(1 - d / 12, 0, 1)
			y += ((zone.y or 0) - y) * w
		end
		local role = if wave(x / 15, z / 15, seed + 11) > 0.42 then "ground2" else "ground"
		for _, path in paths do
			local d, up = far(path.line, x, z)
			d -= path.half * (1 + 0.14 * wave(x / 8, z / 8, seed + 4))
			y += (up - y) * math.clamp(1 - d / 9, 0, 1)
			if d <= 0 then
				role = path.role
			end
		end
		for _, pond in ponds do
			local d, up = far(pond.line, x, z)
			d -= pond.half * (1 + 0.2 * wave(x / 7, z / 7, seed + 6))
			if d <= 0 then
				y, role = up - pond.deep * math.clamp(-d / 4 + 0.4, 0, 1), "sand"
			else
				y += (math.max(up, 0) - y) * math.clamp(1 - d / 8, 0, 1)
			end
		end
		return if step > 0 then math.floor(y / step + 0.5) * step else y, role
	end

	local half = Vector2.new(size.X / 2, size.Y / 2)
	local function lies(x: number, z: number): boolean
		if o.round then
			local a, b = x / half.X, z / half.Y
			return a * a + b * b < 0.9 + 0.16 * wave(x / 10, z / 10, seed + 5)
		end
		return o.mask == nil or o.mask(x, z)
	end
	local grid: { { Cell } } = {}
	for i = 0, nx - 1 do
		grid[i] = {}
		for k = 0, nz - 1 do
			local x, z = (i + 0.5) * cx - half.X, (k + 0.5) * cz - half.Y
			if not lies(x, z) then
				continue
			end
			local y, role = level(x, z)
			-- three tints in wide patches; the block styles add the chessboard of a base plate
			local tone = math.floor(1.5 + 1.4 * wave(x / 12, z / 12, seed + 20)) / 3
			if style.snap >= 1 then
				tone = ((math.floor(i / 2) + math.floor(k / 2)) % 2) * 0.5 + 0.1
			end
			grid[i][k] = { y = y, role = role, tone = tone, used = false }
		end
	end
	local function cellAt(i: number, k: number): Cell?
		return grid[i] and grid[i][k]
	end
	local function spot(x: number, z: number): Cell?
		return cellAt(math.clamp(math.floor((x + half.X) / cx), 0, nx - 1), math.clamp(math.floor((z + half.Y) / cz), 0, nz - 1))
	end
	Core.field(at, half, function(x, z)
		if facet and spot(x, z) then
			return level(x, z)
		end
		local found = spot(x, z)
		if found then
			return found.y, found.role
		end
		return -1e6, "none"
	end)

	local deep = o.deep or 6
	if facet then
		local function corner(i: number, k: number): Vector3
			local x, z = i * cx - half.X, k * cz - half.Y
			local inside = i > 0 and k > 0 and i < nx and k < nz
			local dx, dz = if inside then between(pen, -0.2, 0.2) * cx else 0, if inside then between(pen, -0.2, 0.2) * cz else 0
			local y = level(x + dx, z + dz)
			return v3(x + dx, y + between(pen, -0.25, 0.25), z + dz)
		end
		local net = {}
		for i = 0, nx do
			net[i] = {}
			for k = 0, nz do
				net[i][k] = corner(i, k)
			end
		end
		for i = 0, nx - 1 do
			for k = 0, nz - 1 do
				local a, b, c, d = net[i][k], net[i + 1][k], net[i][k + 1], net[i + 1][k + 1]
				local here = cellAt(i, k)
				if here == nil then
					continue
				end
				local role = here.role
				for _, face in if (i + k) % 2 == 0 then { { a, b, c }, { b, d, c } } else { { a, b, d }, { a, d, c } } do
					local normal = (face[2] - face[1]):Cross(face[3] - face[1]).Unit
					normal *= math.sign(normal.Y)
					local steep = if normal.Y < 0.62 and role ~= "sand" then "rock" else role
					Core.triangle(pen, "solid", at * face[1], at * face[2], at * face[3], 1.6, tint(pen, tones(pen, steep), 0.3 + here.tone * 0.6 + normal.X * 0.4, 0.12), steep, at:VectorToWorldSpace(normal))
				end
			end
		end
	else
		local longest = if style.rock == "brick" then 1 elseif style.snap >= 1 then 2 else 5
		for i = 0, nx - 1 do
			for k = 0, nz - 1 do
				local first = grid[i][k]
				if first and not first.used then
					local function same(a: number, b: number): boolean
						local c = cellAt(a, b)
						return c ~= nil and not c.used and c.y == first.y and c.role == first.role and c.tone == first.tone
					end
					local w, d = 1, 1
					while w < longest and same(i + w, k) do
						w += 1
					end
					local open = true
					while open and d < longest do
						for a = i, i + w - 1 do
							open = open and same(a, k + d)
						end
						d += if open then 1 else 0
					end
					for a = i, i + w - 1 do
						for b = k, k + d - 1 do
							grid[a][b].used = true
						end
					end
					-- how deep the sides can be seen, and on which of them
					local low = first.y
					local cut = { 1, 1, 1, 1 }
					local function look(a: number, b: number, side: number)
						local c = cellAt(a, b)
						local y = if c then c.y else first.y - deep
						if y < first.y then
							cut[side] = if c then math.min(cut[side], 0.02) else 0.3
							low = math.min(low, y)
						end
					end
					for a = i, i + w - 1 do
						look(a, k - 1, 1)
						look(a, k + d, 2)
					end
					for b = k, k + d - 1 do
						look(i - 1, b, 3)
						look(i + w, b, 4)
					end
					local x0, z0 = i * cx - half.X, k * cz - half.Y
					local wide, long = w * cx, d * cz
					local middle = v3(x0 + wide / 2, first.y - 0.5, z0 + long / 2)
					local colour = tint(pen, tones(pen, first.role), 0.32 + first.tone * 0.42, 0.07)
					if style.rock == "brick" then
						local lies = at * CFrame.new(middle + v3(between(pen, -0.4, 0.4), between(pen, -0.16, 0.16), between(pen, -0.4, 0.4))) * turn(between(pen, -1.4, 1.4), between(pen, -13, 13), between(pen, -1.4, 1.4))
						block(pen, "solid", v3(wide * between(pen, 1.1, 1.45), 1, long * between(pen, 1.1, 1.45)), lies, colour, first.role)
					else
						block(pen, "solid", v3(wide, 1, long), at * CFrame.new(middle), colour, first.role)
					end
					for side = 1, 4 do
						cut[side] = if cut[side] == 1 then 0 else cut[side]
					end
					if low < first.y then
						local tall = first.y - low + 0.6
						local x1, x2, z1, z2 = x0 + cut[3], x0 + wide - cut[4], z0 + cut[1], z0 + long - cut[2]
						local layers = if tall > 4 then 2 else 1
						for n = 0, layers - 1 do
							local role = if first.role == "sand" then "sand" elseif n == 1 then "rock" else "soil"
							local y = first.y - 1 - tall * (n + 0.5) / layers
							block(pen, "solid", v3(x2 - x1 - n * 0.4, tall / layers, z2 - z1 - n * 0.4), at * CFrame.new((x1 + x2) / 2, y, (z1 + z2) / 2), tint(pen, tones(pen, role), 0.5 - n * 0.2, 0.16), role)
						end
					end
				end
			end
		end

		-- edges: grass that hangs over, stones in the soil, kerbs beside the paths
		local kerbs = o.kerbs ~= false
		for i = 0, nx - 1 do
			for k = 0, nz - 1 do
				local here = grid[i][k]
				if here == nil then
					continue
				end
				local x, z = (i + 0.5) * cx - half.X, (k + 0.5) * cz - half.Y
				for side = 0, 3 do
					local dx, dz = if side == 1 then -1 elseif side == 3 then 1 else 0, if side == 0 then -1 elseif side == 2 then 1 else 0
					local next = cellAt(i + dx, k + dz)
					local drop = here.y - (if next then next.y else here.y - deep)
					local edge = at * CFrame.new(x, here.y, z) * CFrame.Angles(0, side * math.pi / 2, 0) * CFrame.new(0, 0, -(if side % 2 == 0 then cz else cx) / 2)
					local natural = here.role == "ground" or here.role == "ground2"
					if drop >= 1 and natural then
						for n = 1, 2 do
							if chance(pen, 0.72) then
								local long = math.min(between(pen, 0.5, 1.7), drop)
								local w = cell * between(pen, 0.2, 0.46)
								block(pen, "detail", v3(w, long, 0.36), edge * CFrame.new((n - 1.5) * cell * 0.5 + between(pen, -0.4, 0.4), -0.6 - long / 2, 0.06), tint(pen, tones(pen, here.role), 0.42, 0.2), here.role)
							end
						end
						if drop >= 2 and chance(pen, 0.4) then
							block(pen, "detail", v3(between(pen, 0.8, 1.8), between(pen, 0.5, 1.1), 0.6), edge * CFrame.new(between(pen, -0.3, 0.3) * cell, -between(pen, 1.6, drop + 0.4), 0.1), tint(pen, tones(pen, "rock"), 0.6, 0.2), "rock")
						end
					end
					local walked = here.role ~= "ground" and here.role ~= "ground2" and here.role ~= "sand"
					if kerbs and walked and next and (next.role == "ground" or next.role == "ground2") and math.abs(drop) < 2 then
						local up = math.max(here.y, next.y) - here.y
						if style.snap >= 1 then
							block(pen, "solid", v3(cell, 1, 1), edge * CFrame.new(0, up - 0.1, 0), tint(pen, tones(pen, "kerb"), 0.3 + (i + k) % 2 * 0.4, 0.05), "kerb")
						elseif style.roof == "flat" then
							block(pen, "solid", v3(cell * 1.02, 0.9, 0.7), edge * CFrame.new(0, up, 0), tint(pen, tones(pen, "kerb"), 0.4, 0.05), "kerb")
							block(pen, "detail", v3(cell * 0.8, 0.12, 0.2), edge * CFrame.new(0, up + 0.46, 0), tones(pen, "glow2")[4], "glow2")
						else
							local w = 0
							while w < cell - 0.3 do
								local s = math.min(between(pen, 1.1, 2.3), cell - w + 0.2)
								if chance(pen, 0.92) then
									block(pen, "solid", v3(s * 0.94, between(pen, 0.8, 1.3), between(pen, 0.8, 1.2)), edge * CFrame.new(w + s / 2 - cell / 2, up + 0.05, between(pen, -0.15, 0.15)) * loose(pen, 4), tint(pen, tones(pen, "kerb"), 0.5, 0.36), "kerb")
								end
								w += s
							end
						end
					end
				end
				-- worn plates on the path
				if here.role ~= "ground" and here.role ~= "ground2" and here.role ~= "sand" and style.snap < 1 and chance(pen, 0.75) then
					local w, d = between(pen, 1.2, 2.8), between(pen, 1.1, 2.4)
					block(pen, "detail", v3(w, 0.22, d), at * CFrame.new(x + between(pen, -1, 1), here.y + 0.02, z + between(pen, -1, 1)) * CFrame.Angles(0, between(pen, -0.3, 0.3) * style.tilt, 0), tint(pen, tones(pen, here.role), 0.7, 0.3), here.role)
				end
			end
		end
	end

	for _, pond in ponds do
		-- a sheet of water just under the banks, with bright strokes on it
		local long = math.max(Core.lengthOf(pond.line), pond.half * 2)
		local round = #pond.line == 2 and (pond.line[2] - pond.line[1]).Magnitude < 1
		local tile = if round then pond.half * 2.5 else math.max(4, pond.half * 1.6)
		local s = 0
		while s < long do
			local point, way = Core.walk(pond.line, if round then 0 else s + tile / 2)
			local frame = at * CFrame.fromMatrix(point - v3(0, 0.9, 0), way:Cross(Vector3.yAxis).Unit, Vector3.yAxis)
			local across, deepness = pond.half * 2.6, if round then pond.half * 2.6 else tile * 1.25
			block(pen, "solid", v3(across, 0.6, deepness), frame, tint(pen, tones(pen, "water"), 0.5, 0.08), "water")
			for _ = 1, 5 do
				local spot = frame * CFrame.new(between(pen, -0.36, 0.36) * across, 0.34, between(pen, -0.36, 0.36) * deepness)
				block(pen, "detail", v3(between(pen, 0.8, 3.2), 0.08, between(pen, 0.15, 0.4)), spot * Core.spin(pen), tint(pen, tones(pen, "foam"), 0.6), "foam")
			end
			s += if round then 1e9 else tile
		end
	end

	-- cover: small things in clumps, thick at edges and thin in the open
	local share = (if o.cover == nil then 1 else o.cover) * style.density.dressing
	local wanted = math.min(size.X * size.Y / 100 * share, math.max(0, pen.budget - pen.count))
	local land = style.bloom
	local start, tries = pen.count, 0
	while pen.count - start < wanted and tries < wanted do
		tries += 1
		local x, z = between(pen, -half.X, half.X) * 0.98, between(pen, -half.Y, half.Y) * 0.98
		local thick = 0.4 + 0.9 * wave(x / 11, z / 11, seed + 30)
		if chance(pen, thick) then
			local place = at * v3(x, 0, z)
			local y, role = Core.floor(place.X, place.Z)
			if role == "ground" or role == "ground2" then
				for _ = 1, pen.random:NextInteger(1, 3) do
					local beside = at * v3(x + between(pen, -2, 2), 0, z + between(pen, -2, 2))
					local up, ok = Core.floor(beside.X, beside.Z)
					if up and (ok == "ground" or ok == "ground2") then
						local dice = pen.random:NextNumber()
						local kind = if dice < 0.52 then "tuft" elseif dice < 0.52 + 0.16 * land then "flower" elseif dice < 0.84 then "pebbles" else "patch"
						Nature.grow(pen, CFrame.new(beside.X, up, beside.Z), kind, if kind == "patch" then between(pen, 1.6, 3.6) else between(pen, 0.9, 2))
					end
				end
			elseif y and role ~= "sand" and role ~= "none" and chance(pen, 0.16) then
				Nature.grow(pen, CFrame.new(place.X, y, place.Z), "pebbles", between(pen, 0.5, 1))
			end
		end
	end
	return Core.close(pen, parent, at)
end

-- Glowing things, sea life, lava ---------------------------------------------------------------

-- Six-sided columns side by side: three boxes, 60 degrees apart, make an exact hexagon.
function Nature.basalt(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Basalt", o, 1500)
	local radius, wide = o.radius or 16, o.column or 4
	local low, high, hollow = o.low or 3, o.high or 18, o.hollow or 0
	local ramp, seed = o.ramp or tones(pen, "rock"), o.seed or 1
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
					block(pen, if n == 0 then "solid" else "shape", size, foot * CFrame.new(0, tall / 2 - 1, 0) * Core.turn(0, n * 60, 0), tint(pen, ramp, tone, 0.08), o.material or "rock")
				end
				-- a lighter, broken lid, and joints around the column
				block(pen, "detail", v3(wide * 0.62, 0.3, wide * 0.55), foot * CFrame.new(0, tall + 0.1, 0) * Core.turn(0, between(pen, 0, 60), 0), tint(pen, ramp, 0.85, 0.15), o.material or "rock")
				if o.hot and chance(pen, 0.3) then
					for n = 0, 2 do
						local ring = foot * CFrame.new(0, tall * between(pen, 0.05, 0.3), 0) * Core.turn(0, n * 60, 0)
						block(pen, "detail", v3(wide * 0.99, 0.22, side * 0.99), ring, tint(pen, o.hot, 0.4), NEON)
					end
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

local function strands(name: string, up: number, parent: Instance, at: CFrame, o: Options): Model
	local pen = Core.open(name, o, 500)
	local high, spread, wide = o.height or 16, o.spread or 4, o.width or 0.7
	local ramp = o.ramp or tones(pen, "leaf")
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

function Nature.kelp(parent: Instance, at: CFrame, options: Options?): Model
	return strands("Kelp", 1, parent, at, options or {})
end

-- The same, hanging down from the frame.
function Nature.vines(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = table.clone(options or {} :: Options)
	o.width = o.width or 0.35
	return strands("Vines", -1, parent, at, o)
end

function Nature.coral(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Coral", o, 220)
	local size, kind = o.size or 6, o.kind or "branch"
	local ramp = o.ramp or Core.palette({ "#5a2a8a", "#c04fc8", "#ff9ad8" }, 6)
	local tip = o.tip or Core.palette({ "#ffc2ee", "#fff0fb" }, 3)
	local glow = if o.glow then NEON else nil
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

-- A mushroom with a stepped eight-sided cap, glowing gills, spots and a skirt on the stem.
function Nature.mushroom(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Mushroom", o, 160)
	local high = o.height or 9
	local wide = o.width or high * 0.85
	local cap = o.cap or tones(pen, "cloth")
	local stem = o.stem or tones(pen, "bone")
	local glow = o.glow or tones(pen, "glow2")[5]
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
		block(pen, "detail", v3(wide * 0.045, wide * 0.07, wide * 0.33), gill * CFrame.new(0, 0, -wide * 0.24), glow, NEON)
	end
	for _ = 1, 9 do -- spots
		local level = pen.random:NextInteger(2, 4)
		local ring, side = rings[level], pen.random:NextInteger(0, 7) * 45
		local spot = top * CFrame.new(0, wide * ring[2], 0) * Core.turn(0, side, 0) * CFrame.new(between(pen, -0.24, 0.24) * wide * ring[1], between(pen, 0, 0.04) * wide, -wide * ring[1] * 0.435)
		block(pen, "detail", v3(wide * between(pen, 0.05, 0.11), wide * 0.07, 0.16), spot, glow, NEON)
	end
	if o.light ~= 0 then
		local lamp = block(pen, "shape", v3(wide * 0.2, 0.2, wide * 0.2), top * CFrame.new(0, -wide * 0.07, 0), glow, NEON)
		Core.lamp(lamp, glow, o.light or high * 2.4, 1.6)
	end
	return Core.close(pen, parent, at)
end

-- Crystals that burst from one point; a light core shines through darker edges.
function Nature.crystals(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Crystals", o, 200)
	local size, count = o.size or 8, o.count or 9
	local ramp = o.ramp or tones(pen, "glow2")
	for i = 1, count do
		local far = (i - 1) / count
		local round = i * 137.5 + between(pen, -15, 15)
		local tall = size * (1 - 0.68 * far) * between(pen, 0.8, 1.1)
		local wide = size * between(pen, 0.09, 0.15) * (1.2 - 0.4 * far)
		local shaft = at * Core.turn(0, round, 0) * CFrame.new(0, 0, -size * 0.2 * far) * Core.turn(-between(pen, 34, 52) * far, between(pen, 0, 90), 0)
		block(pen, "shape", v3(wide, tall, wide), shaft * CFrame.new(0, tall / 2 - 0.4, 0), tint(pen, ramp, 0.3, 0.2))
		block(pen, "detail", v3(wide * 0.72, tall * 0.94, wide * 1.06), shaft * CFrame.new(0, tall / 2 - 0.3, 0), tint(pen, ramp, 0.7, 0.2), NEON)
		for n = 1, 2 do -- the point, in steps
			local w = wide * (1 - n * 0.33)
			block(pen, "detail", v3(w, wide * 0.7, w), shaft * CFrame.new(0, tall - 0.4 + wide * (n * 0.62 - 0.3), 0), tint(pen, ramp, 0.75 + n * 0.1, 0.1), if n == 2 then NEON else nil)
		end
	end
	for i = 1, 7 do
		local stone = at * Core.turn(0, i * 51, 0) * CFrame.new(0, 0, -size * 0.27) * Core.loose(pen, 25)
		block(pen, "shape", v3(between(pen, 0.14, 0.26), between(pen, 0.1, 0.2), 0.16) * size, stone, tint(pen, o.foot or tones(pen, "rock"), 0.3, 0.3))
	end
	if o.light ~= 0 then
		local heart = block(pen, "shape", v3(0.4, 0.4, 0.4), at * CFrame.new(0, size * 0.35, 0), ramp[#ramp], NEON)
		Core.lamp(heart, ramp[math.max(1, #ramp - 1)], o.light or size * 2.6, 1.8)
	end
	return Core.close(pen, parent, at)
end

-- A fall of narrow strips in three layers, foam at the lip and at the foot. With `glow` and the
-- lava ramp it is a fall of lava. The frame is at the foot; `throw` is how far it leaps out.
function Nature.waterfall(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Waterfall", o, 420)
	local high, wide, throw = o.height or 24, o.width or 8, o.throw or 2.5
	local ramp = o.ramp or (if o.glow then tones(pen, "glow") else tones(pen, "water"))
	local foam = o.foam or tones(pen, if o.glow then "glow" else "foam")
	local material = if o.glow then NEON else nil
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

-- Lava under slabs of dark crust: the glow shows in the cracks, hotter where plates are few.
function Nature.lavaPool(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("LavaPool", o, 700)
	local size = o.size or Vector2.new(40, 30)
	local plate = math.max(o.plate or 4, math.sqrt(size.X * size.Y * 2.2 / pen.budget))
	local ramp, rock, crust = o.ramp or tones(pen, "glow"), o.rock or tones(pen, "rock"), o.crust or 0.6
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
				local pool = block(pen, "shape", v3(bed * 1.15, 1, bed * 1.15), at * CFrame.new(x, -0.5 + between(pen, -0.08, 0.08), z) * Core.turn(0, between(pen, -8, 8), 0), tint(pen, ramp, tone, 0.12), NEON)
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
		local lamp = block(pen, "shape", v3(1, 0.2, 1), at * CFrame.new(x, 0.1, (i % 2 - 0.5) * size.Y * 0.4), ramp[#ramp], NEON)
		Core.lamp(lamp, ramp[math.ceil(#ramp / 2)], math.clamp(math.max(size.X, size.Y) * 0.7, 12, 60), 2.2)
	end
	if o.air ~= false then
		Core.air(pen.model, at * CFrame.new(0, 1, 0), v3(size.X * 0.8, 1, size.Y * 0.8), "embers")
	end
	return Core.close(pen, parent, at)
end

-- Shafts of light: long, thin, almost clear neon planks. The frame is where they come from.
function Nature.shafts(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Shafts", o, 40)
	local long, wide, spread = o.length or 50, o.width or 3, o.spread or 30
	for _ = 1, o.count or 6 do
		local l = long * between(pen, 0.6, 1.1)
		local frame = at * CFrame.new(between(pen, -0.5, 0.5) * spread, 0, between(pen, -0.3, 0.3) * spread) * Core.turn(between(pen, -5, 5), between(pen, -30, 30), between(pen, -5, 5))
		block(pen, "detail", v3(wide * between(pen, 0.4, 1.5), l, 0.1), frame * CFrame.new(0, -l / 2, 0), o.colour or Color3.fromHex("#bff6ff"), NEON, o.transparency or 0.93)
	end
	return Core.close(pen, parent, at)
end

-- The skin of a body: overlapping scales along Z, from the head (-Z) to the tail. For giant
-- creatures, wrecks, domes and boulders. Give it a profile, and `cover` for mouth or windows.
function Nature.hull(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Hull", o, 1200)
	local long, rings, around = o.length or 24, o.rings or 12, o.around or 14
	local profile = o.profile or function(t: number): (number, number, number)
		local r = math.sin(math.pi * math.clamp(t, 0.02, 0.98)) ^ 0.6 * long * 0.3
		return r, r, 0
	end
	local ramp, thick = o.ramp or tones(pen, "rock"), o.thick or long * 0.035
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
				block(pen, "shape", size, frame, tint(pen, ramp, 0.5 + 0.42 * math.cos(a), 0.14), o.material or "rock")
			end
		end
	end
	return Core.close(pen, parent, at)
end

-- Water, sky -------------------------------------------------------------------------------

-- A sheet of water for a lake or the sea: wide plates of a few tints with strokes of foam.
-- Options: size (Vector2), round, cell, foam (0 to 1). Its surface lies in the frame.
function Nature.water(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Water", o, 700)
	local size = o.size or Vector2.new(60, 60)
	local cell = o.cell or math.max(12, math.max(size.X, size.Y) / 14)
	for x = -size.X / 2 + cell / 2, size.X / 2, cell do
		for z = -size.Y / 2 + cell / 2, size.Y / 2, cell do
			local a, b = x / size.X * 2, z / size.Y * 2
			if not o.round or a * a + b * b < 1 then
				local tone = 0.5 + 0.35 * wave(x / 50, z / 50, o.seed or 1)
				block(pen, "solid", v3(cell, 1, cell), at * CFrame.new(x, -0.5, z), tint(pen, tones(pen, "water"), tone, 0.05), "water")
				for _ = 1, math.floor(3 * (o.foam or 0.7) + between(pen, 0, 1)) do
					local stroke = v3(between(pen, 1.5, 6), 0.1, between(pen, 0.2, 0.5))
					block(pen, "detail", stroke, at * CFrame.new(x + between(pen, -0.5, 0.5) * cell, 0.05, z + between(pen, -0.5, 0.5) * cell) * turn(0, between(pen, -14, 14), 0), tint(pen, tones(pen, "foam"), 0.6), "foam")
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

-- A cloud along X: puffs where the style is soft, else flat blocks. It carries nobody.
function Nature.cloud(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Cloud", o, 120)
	local size, count = o.size or v3(36, 8, 16), o.puffs or 9
	local colours = o.ramp or tones(pen, "foam")
	local soft = pen.style.crown == "soft"
	for i = 1, count * (if soft then 1 else 3) do
		local x = ((i % count + 0.5) / count - 0.5) * 2
		local swell = math.sqrt(1 - x * x * 0.85)
		local y = between(pen, -0.2, 0.5) * swell
		local s = size.X / count * between(pen, 1.6, 2.6) * swell
		local place = at * CFrame.new(x * size.X * 0.5, y * size.Y, between(pen, -0.4, 0.4) * size.Z)
		shape(pen, "detail", if soft then "Puff" else "Block", v3(s * 1.2, s * (if soft then 0.8 else 0.42), s), place, tint(pen, colours, 0.55 + y * 0.6, 0.1), "foam")
	end
	return Core.close(pen, parent, at)
end

-- A floating island: land with an uneven rim and a broken cone of hanging rock below it.
-- Options: radius, depth (of the rock), slab, and all of `ground`.
function Nature.island(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local radius, seed = o.radius or 26, o.seed or 1
	local pen = Core.open("Island", o, 900)
	local depth, slab = o.depth or radius * 1.2, o.slab or math.max(4, radius / 6)
	local land = table.clone(o)
	land.size, land.round, land.name, land.deep = Vector2.new(radius * 2, radius * 2), true, nil, 2
	land.budget = o.landBudget or 2600
	Nature.ground(pen.model, at, land)
	local colours = tones(pen, "rock")
	local n = math.ceil(radius / slab)
	for i = -n, n do
		for k = -n, n do
			local x, z = i * slab, k * slab
			local far = math.sqrt(x * x + z * z) / (radius * (1 + 0.1 * wave(x / 10, z / 10, seed + 5)))
			if far < 0.92 then
				local long = depth * (1 - far ^ 1.4) * (0.75 + 0.5 * wave(x / 9, z / 9, seed + 2)) + slab * between(pen, 0.6, 1.4)
				local y = -1.6
				while long > 0.8 do
					local tall = math.min(long, slab * between(pen, 1.2, 2.6))
					local t = 1 - math.clamp(-y / depth, 0, 1)
					local wide = slab * between(pen, 1, 1.35) * (0.7 + 0.4 * t)
					local frame = at * CFrame.new(x + between(pen, -0.5, 0.5), y - tall / 2, z + between(pen, -0.5, 0.5)) * Core.loose(pen, 4) * CFrame.Angles(0, between(pen, -0.3, 0.3) * pen.style.tilt, 0)
					block(pen, "shape", v3(wide, tall * 1.06, wide * between(pen, 0.85, 1.15)), frame, tint(pen, colours, t * 0.8, 0.14), "rock")
					if long - tall <= 0.8 and pen.style.snap == 0 then
						shape(pen, "shape", "Wedge", v3(wide * 0.9, tall * 0.6, wide * 0.9), frame * CFrame.new(0, -tall * 0.78, 0) * turn(180, between(pen, 0, 3) // 1 * 90, 0), tint(pen, colours, t * 0.6, 0.1), "rock")
					end
					y -= tall
					long -= tall
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

return Nature
