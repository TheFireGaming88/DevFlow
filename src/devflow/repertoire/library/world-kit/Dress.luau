--!strict
-- Dress: fills an area by rules (`dress`), closes the edge of the world (`border`, `far`), makes room
-- for a new build (`zone`) and measures a map (`audit`). Call `dress` last: it keeps away from
-- everything that already stands in the same parent, and from water and paths.

local Core = require(script.Parent.Core)
local Nature = require(script.Parent.Nature)
local Props = require(script.Parent.Props)

type Pen = Core.Pen
type Options = Core.Options

local block, tint, between, chance = Core.block, Core.tint, Core.between, Core.chance
local tones, loose, wave, body = Core.ramp, Core.loose, Core.wave, Core.body
local v3 = Vector3.new

local Dress = {}

-- Where nothing may stand --------------------------------------------------------------------

-- An area or a zone to keep clear: { at, radius }, { at, size = Vector2 } or { points, width }.
export type Zone = { at: any, radius: number?, size: Vector2?, points: { Vector3 }?, width: number? }

-- How far a spot lies outside of a zone; negative inside.
local function outside(zone: Zone, x: number, z: number): number
	if zone.points then
		return (Nature.farFrom(zone.points, x, z)) - (zone.width or 8) / 2
	end
	local at = if typeof(zone.at) == "CFrame" then zone.at.Position else zone.at :: Vector3
	if zone.size then
		return math.max(math.abs(x - at.X) - zone.size.X / 2, math.abs(z - at.Z) - zone.size.Y / 2)
	end
	return math.sqrt((x - at.X) ^ 2 + (z - at.Z) ^ 2) - (zone.radius or 10)
end

local CELL = 4
local function key(x: number, z: number): number
	return math.floor(x / CELL) * 100003 + math.floor(z / CELL)
end

-- The cells of a part seen from above.
local function cells(part: BasePart, each: (number, number) -> ())
	local f, s = part.CFrame, part.Size / 2
	local x, y, z = f.XVector, f.YVector, f.ZVector
	local w = math.abs(x.X) * s.X + math.abs(y.X) * s.Y + math.abs(z.X) * s.Z
	local d = math.abs(x.Z) * s.X + math.abs(y.Z) * s.Y + math.abs(z.Z) * s.Z
	for a = math.floor((f.X - w) / CELL), math.floor((f.X + w) / CELL) do
		for b = math.floor((f.Z - d) / CELL), math.floor((f.Z + d) / CELL) do
			each(a, b)
		end
	end
end

-- Dressing -----------------------------------------------------------------------------------

-- What loses its effect when it is everywhere: at most so many in one area.
local SPECIAL: { [string]: number } = { bones = 1, nest = 2, skull = 1, chest = 1, signpost = 2, cart = 1, torch = 6 }
local WAYS: { [string]: boolean } = { path = true, deck = true, trim = true }

-- Fills `area` ({ at, size = Vector2 } or { at, radius }) with the plants, stones and things of the
-- style and the theme: trees in groups, shrubs around them, litter at their feet, things beside the
-- ways. Options: style, theme, seed, density (1 is the style's own), keepClear (zones), trees, fill,
-- things (kinds to use instead), thick (0 to 1: how much denser the rim is), fine (leaves), budget.
-- Gives the model back and how much of each it placed.
function Dress.dress(parent: Instance, area: Zone, options: Options?): (Model, { [string]: number })
	local o: Options = options or {}
	local pen = Core.open("Dressing", o, o.budget or 9000)
	local style = pen.style
	local density = (o.density or 1) * style.density.props
	local seed, thick = o.seed or 1, o.thick or 0.6
	local at = if typeof(area.at) == "CFrame" then area.at.Position else area.at :: Vector3
	local half = if area.size then Vector2.new(area.size.X / 2, area.size.Y / 2) else Vector2.new(area.radius or 40, area.radius or 40)
	local ground = if area.size then half.X * half.Y * 4 else math.pi * half.X * half.X
	local keep: { Zone } = o.keepClear or {}

	-- what already stands here
	local taken: { [number]: boolean } = {}
	for _, piece in parent:GetChildren() do
		if piece.Name ~= "Ground" and piece.Name ~= "Water" and not piece:GetAttribute("Ground") then
			for _, part in piece:GetDescendants() do
				if part:IsA("BasePart") and (part :: BasePart).CanCollide then
					local solid = part :: BasePart
					local floor = Core.floor(solid.Position.X, solid.Position.Z)
					if solid.Position.Y - solid.Size.Y / 2 < (floor or 0) + 7 then
						cells(solid, function(a, b)
							taken[a * 100003 + b] = true
						end)
					end
				end
			end
		end
	end

	local spots: { [number]: { { number } } } = {}
	local function free(x: number, z: number, r: number, gap: number): boolean
		if outside(area, x, z) > -r * 0.5 or taken[key(x, z)] then
			return false
		end
		for _, zone in keep do
			if outside(zone, x, z) < r then
				return false
			end
		end
		for side = 0, 3 do
			local a = side * math.pi / 2
			if taken[key(x + math.cos(a) * r, z + math.sin(a) * r)] then
				return false
			end
		end
		local reach = math.ceil((r + 6) / CELL)
		for a = -reach, reach do
			for b = -reach, reach do
				for _, spot in spots[key(x + a * CELL, z + b * CELL)] or {} do
					if (x - spot[1]) ^ 2 + (z - spot[2]) ^ 2 < (r + spot[3] + gap) ^ 2 then
						return false
					end
				end
			end
		end
		return true
	end
	local function take(x: number, z: number, r: number)
		local k = key(x, z)
		spots[k] = spots[k] or {}
		table.insert(spots[k], { x, z, r })
	end

	-- the lowest ground below a piece, or nil where it may not stand
	local function foot(x: number, z: number, r: number): number?
		local y, role = Core.floor(x, z)
		if y == nil or not (role == "ground" or role == "ground2" or (role == "sand" and o.theme == "beach")) then
			return nil
		end
		local low = y
		for side = 0, 3 do
			local a = side * math.pi / 2
			local other, kind = Core.floor(x + math.cos(a) * r, z + math.sin(a) * r)
			if other == nil or WAYS[kind] or kind == "none" or math.abs(other - y) > 3.2 then
				return nil
			end
			low = math.min(low, other)
		end
		return low
	end

	-- one pattern of each kind and size, copied from then on
	local store = Instance.new("Folder")
	local patterns: { [string]: Model } = {}
	local count = { large = 0, middle = 0, small = 0, things = 0 }
	local function place(kind: string, variant: number, frame: CFrame, make: (number) -> Model)
		local name = `{kind}_{variant}`
		local pattern = patterns[name]
		if pattern == nil then
			pattern = make(variant)
			pattern.Name = name
			patterns[name] = pattern
		end
		local copy = Core.copy(pattern, pen.model, frame)
		copy.Name = name
		pen.count += (pattern:GetAttribute("Parts") :: any) or 0
	end
	local function turned(x: number, y: number, z: number): CFrame
		local a = if style.snap >= 1 then pen.random:NextInteger(0, 3) * math.pi / 2 else between(pen, 0, 6.283)
		return CFrame.new(x, y, z) * CFrame.Angles(0, a, 0)
	end

	local LITTER = { "tuft", "tuft", "flower", "pebbles", "shrooms", "tuft" }
	local function litter(x: number, z: number, n: number, far: number)
		for i = 1, n do
			local a = i * 2.4 + between(pen, -0.5, 0.5)
			local r = far * between(pen, 0.7, 1.4)
			local sx, sz = x + math.cos(a) * r, z + math.sin(a) * r
			local y = foot(sx, sz, 0.4)
			if y and free(sx, sz, 0.3, 0) and pen.count < pen.budget then
				local kind = Core.pick(pen, LITTER)
				if kind == "flower" and not chance(pen, style.bloom) then
					kind = "tuft"
				end
				place(kind, pen.random:NextInteger(1, 3), turned(sx, y, sz), function(v)
					return Nature.plant(store, CFrame.new(), kind, { size = (1.2 + v * 0.5) * (if kind == "shrooms" then 0.6 else 1), seed = seed + v, style = style })
				end)
				count.small += 1
			end
		end
	end
	local fills: { string } = o.fill or style.fill
	local function shrub(x: number, z: number): boolean
		local v = pen.random:NextInteger(1, 3)
		local size = 2 + v * 1.1
		local y = foot(x, z, size * 0.3)
		if y == nil or not free(x, z, size * 0.42, 0.2) or pen.count >= pen.budget then
			return false
		end
		local kind = if chance(pen, 0.22) then "stone" else Core.pick(pen, fills)
		place(kind, v, turned(x, y, z), function(n)
			return Nature.plant(store, CFrame.new(), kind, { size = 2 + n * 1.1, seed = seed * 3 + n, style = style })
		end)
		take(x, z, size * 0.42)
		count.middle += 1
		litter(x, z, pen.random:NextInteger(1, 2), size * 0.6)
		return true
	end

	-- candidates come thick in some places and thin in others, thicker towards the rim
	local function scatter(wanted: number, tries: number, spread: number, try: (number, number) -> boolean)
		local done = 0
		for _ = 1, math.ceil(wanted * tries) do
			if done >= wanted or pen.count >= pen.budget then
				break
			end
			local x, z = at.X + between(pen, -half.X, half.X), at.Z + between(pen, -half.Y, half.Y)
			local rim = math.max(math.abs(x - at.X) / half.X, math.abs(z - at.Z) / half.Y)
			local here = 0.45 + 0.7 * wave(x / spread, z / spread, seed + 7) + thick * rim ^ 3
			if chance(pen, here) and try(x, z) then
				done += 1
			end
		end
	end

	-- things first, they need a way beside them; then trees, shrubs, litter
	local things: { string } = o.things or style.things
	local used: { [string]: number } = {}
	scatter(ground / 100 * density * 0.05, 40, 40, function(x, z)
		local y = foot(x, z, 2)
		if y == nil or not free(x, z, 3.4, 4) then
			return false
		end
		local face: number?
		for i = 0, 7 do
			local a = i * math.pi / 4
			for _, r in { 5, 8 } do
				local _, role = Core.floor(x + math.cos(a) * r, z + math.sin(a) * r)
				if face == nil and WAYS[role] then
					face = a
				end
			end
		end
		if face == nil and chance(pen, 0.7) then
			return false
		end
		local kind = Core.pick(pen, things)
		if SPECIAL[kind] and (used[kind] or 0) >= SPECIAL[kind] then
			kind = "rocks"
		end
		used[kind] = (used[kind] or 0) + 1
		local frame = if face
			then CFrame.lookAt(v3(x, y, z), v3(x + math.cos(face), y, z + math.sin(face)))
			else turned(x, y, z)
		if style.snap >= 1 then
			frame = turned(x, y, z)
		end
		place(kind, pen.random:NextInteger(1, 2), frame, function(v)
			if kind == "rocks" then
				return Nature.rocks(store, CFrame.new(), { size = 2.4 + v * 1.4, seed = seed + v, style = style })
			elseif kind == "log" then
				return Nature.plant(store, CFrame.new(), "log", { size = 5 + v * 2, seed = seed + v, style = style })
			end
			return Props.prop(store, CFrame.new(), kind, { seed = seed + v, style = style, size = if kind == "bones" then 9 elseif kind == "skull" then 4 else nil })
		end)
		take(x, z, 3)
		count.things += 1
		litter(x, z, 3, 3.6)
		return true
	end)

	local woods: { string } = o.trees or style.trees
	scatter(ground / 100 * density * 0.13 * style.wood, 26, 34, function(x, z)
		local v = pen.random:NextInteger(1, 4)
		local high = ({ 13, 17, 21, 27 })[v] * (o.scale or 1)
		local r = high * 0.13
		local y = foot(x, z, 1.6)
		if y == nil or not free(x, z, r, high * 0.1) then
			return false
		end
		local kind = Core.pick(pen, woods)
		place(kind, v, turned(x, y - 0.3, z), function(n)
			return Nature.tree(store, CFrame.new(), { kind = kind, height = high, seed = seed * 7 + n, style = style, fine = o.fine or 0.5 })
		end)
		take(x, z, r * 0.7)
		count.large += 1
		for i = 1, pen.random:NextInteger(1, 3) do
			local a, d = i * 2.3 + between(pen, -0.6, 0.6), r + between(pen, 1, 3.4)
			shrub(x + math.cos(a) * d, z + math.sin(a) * d)
		end
		litter(x, z, 4, r + 1)
		return true
	end)
	scatter(ground / 100 * density * 0.3, 12, 18, shrub)
	scatter(ground / 100 * density * 0.35, 8, 12, function(x, z)
		if foot(x, z, 0.4) == nil then
			return false
		end
		litter(x, z, 3, 1.2)
		return true
	end)
	store:Destroy()
	for name, n in count do
		pen.model:SetAttribute(name, n)
	end
	return Core.close(pen, parent, CFrame.new(at)), count
end

-- The edge of the world ------------------------------------------------------------------------

-- Mountains far behind everything: large, plain, few parts, no collision, lighter with distance.
-- Options: radius, height, count, from and to (degrees; 0 is behind (+Z), 90 to the left of who looks
-- there), role.
function Dress.far(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Far", o, 400)
	pen.model:SetAttribute("Floats", true)
	local radius, high, count = o.radius or 240, o.height or 90, o.count or 11
	local role = o.role or "rock"
	local first, last = o.from or -110, o.to or 110
	for ring = 0, 1 do
		for i = 0, count - 1 do
			local a = first + (last - first) * (i + 0.5 + ring * 0.5 + between(pen, -0.2, 0.2)) / count
			local far = radius * (1.35 - ring * 0.35)
			local tall = high * (1.25 - ring * 0.5) * (0.7 + 0.5 * wave(i * 1.3, ring * 4, o.seed or 1))
			local set = at * CFrame.Angles(0, math.rad(a), 0) * CFrame.new(0, -4, far)
			local wide = radius * (last - first) / count * 0.0175 * 1.5
			if pen.style.roof == "flat" then -- a skyline
				for k = 0, 2 do
					local w = wide * between(pen, 0.2, 0.34)
					local h = tall * between(pen, 0.5, 1.15)
					local x = (k - 1) * wide * 0.32
					block(pen, "shape", v3(w, h, w), set * CFrame.new(x, h / 2, k * 4), tint(pen, tones(pen, "wall2"), 0.3 + 0.2 * k, 0.1), "wall2")
					block(pen, "shape", v3(w * 0.6, h * 0.3, w * 0.6), set * CFrame.new(x, h * 1.12, k * 4), tint(pen, tones(pen, "wall2"), 0.6), "wall2")
					block(pen, "detail", v3(w * 0.12, h * 0.9, 0.6), set * CFrame.new(x + w * 0.2, h / 2, k * 4 - w / 2), tones(pen, "glow2")[4], "glow2")
				end
			else
				local way = pen.style.rock
				for k = 0, 2 do -- a main peak and two shoulders
					local h = tall * (if k == 0 then 1 else between(pen, 0.45, 0.72))
					local w = wide * (if k == 0 then 1 else between(pen, 0.6, 0.85))
					local foot = set * CFrame.new((if k == 0 then 0 elseif k == 1 then 0.5 else -0.5) * wide, 0, (if k == 0 then 0 else -0.24) * wide)
					if way == "soft" then
						Core.shape(pen, "shape", "Puff", v3(w * 1.1, h * 2, w), foot, tint(pen, tones(pen, if ring == 1 then "leaf" else role), 0.5 + 0.12 * k, 0.05), role)
					elseif way == "block" or way == "brick" then
						for n = 0, 4 do
							local share = 1 - n * 0.19
							block(pen, "shape", v3(w * share, h * 0.24, w * share * 0.8), foot * CFrame.new(between(pen, -0.05, 0.05) * w, h * (0.1 + n * 0.2), 0), tint(pen, tones(pen, if n == 0 then "leaf" else role), 0.3 + n * 0.12, 0.05), role)
						end
					else -- four slopes that meet in a point, steeper on one side
						local spike = if way == "spike" then 1.5 else 1
						local x, z = w * between(pen, 0.4, 0.6), w * between(pen, 0.4, 0.6)
						foot *= Core.turn(0, between(pen, -30, 30), 0)
						for n = 0, 3 do
							local a, b = if n % 3 == 0 then x else w - x, if n < 2 then z else w - z
							-- the point of a corner wedge lies at its +X, -Z edge
							local size = if n % 2 == 0 then v3(a, h * spike, b) else v3(b, h * spike, a)
							local spot = v3((if n % 3 == 0 then -1 else 1) * a / 2, h * spike / 2, (if n < 2 then 1 else -1) * b / 2)
							Core.shape(pen, "shape", "Corner", size, foot * CFrame.new(spot) * Core.turn(0, n * 90, 0), tint(pen, tones(pen, role), 0.3 + 0.13 * n, 0.05), role)
						end
					end
				end
				if ring == 1 and way ~= "soft" and way ~= "spike" then -- woods at the foot
					for k = 0, 3 do
						local w = wide * between(pen, 0.3, 0.5)
						body(pen, "shape", v3(w, tall * between(pen, 0.14, 0.24), w * 0.6), set * CFrame.new((k - 1.5) * wide * 0.32, tall * 0.07, -wide * 0.42) * Core.turn(0, between(pen, -30, 30), 0), "leaf", 0.3 + 0.1 * k, w * 0.16)
					end
				end
			end
		end
	end
	return Core.close(pen, parent, at)
end

-- Closes a rectangle of land with something natural. The open side is where the player looks out.
-- Options: size (Vector2), kind ("cliff", "wood", "sea"), height, open ("front" by default, "none"),
-- far (false for no mountains), seed.
function Dress.border(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Border", o, 40)
	local size, kind, seed = o.size or Vector2.new(120, 120), o.kind or "cliff", o.seed or 1
	local high = o.height or 26
	local w, d = size.X / 2, size.Y / 2
	if kind == "sea" then
		Nature.water(pen.model, at * CFrame.new(0, o.level or -2.4, 0), { size = Vector2.new(size.X * 5, size.Y * 5), cell = size.X * 0.42, style = pen.style, seed = seed })
	else
		-- seen from the inside, left to right: the left side, the back, the right side
		local open = o.open or "front"
		local points = { v3(w + 2, 0, -d), v3(w + 1, 0, -d * 0.3), v3(w - 1, 0, d * 0.5), v3(w * 0.7, 0, d), v3(w * 0.1, 0, d + 3), v3(-w * 0.6, 0, d + 1), v3(-w + 1, 0, d * 0.6), v3(-w - 1, 0, -d * 0.2), v3(-w - 2, 0, -d) }
		if open == "none" then
			table.insert(points, v3(-w * 0.3, 0, -d - 2))
			table.insert(points, v3(w * 0.4, 0, -d - 1))
			table.insert(points, points[1])
		end
		if kind == "cliff" then
			Nature.cliff(pen.model, at, { path = Core.curve(points, 40), height = high, seed = seed, style = pen.style, budget = o.budget or 2600, slab = math.clamp(high * 0.24, 5, 9), ledges = 0.35 })
		else
			local line = Core.curve(points, 60)
			local long = Core.lengthOf(line)
			local store, patterns = Instance.new("Folder"), {} :: { [number]: Model }
			local budget = o.budget or 4500
			-- in front trees of five patterns, as many as the budget allows, behind them plain crowns
			local step, spent = 13, 0
			for n = 0, 4 do
				local kinds = pen.style.trees
				local tree = Nature.tree(store, CFrame.new(), { kind = kinds[n % #kinds + 1], height = high * (0.85 + 0.07 * n), seed = seed * 10 + n, style = pen.style, fine = 0.3 })
				tree.Name = `Rim_{n}`
				patterns[n] = tree
				spent += (tree:GetAttribute("Parts") :: any) / 5
			end
			step = math.max(step, long * spent / math.max(1, budget - long / 9 * 5))
			local function spotAt(far: number, out: number): Vector3
				local p = Core.walk(line, far)
				return at * (p + v3(p.X, 0, p.Z).Unit * out + v3(between(pen, -2, 2), 0, between(pen, -2, 2)))
			end
			for i = 0, math.floor(long / step) do
				local spot = spotAt(i * step, 3)
				local quarter = if pen.style.snap >= 1 then pen.random:NextInteger(0, 3) * 90 else between(pen, 0, 360)
				Core.copy(patterns[i % 5], pen.model, CFrame.new(spot.X, (Core.floor(spot.X, spot.Z) or at.Y) - 0.5, spot.Z) * Core.turn(0, quarter, 0))
			end
			for i = 0, math.floor(long / 9) do
				local spot = spotAt(i * 9 + 4, 10)
				local tall, wide = high * between(pen, 0.75, 1.15), between(pen, 11, 16)
				local foot = CFrame.new(spot.X, (Core.floor(spot.X, spot.Z) or at.Y) - 0.5, spot.Z) * Core.turn(0, if pen.style.snap >= 1 then 0 else between(pen, 0, 360), 0)
				block(pen, "shape", v3(wide * 0.14, tall * 0.7, wide * 0.14), foot * CFrame.new(0, tall * 0.35, 0), tint(pen, tones(pen, "trunk"), 0.3, 0.2), "trunk")
				for k = 0, 3 do
					local w = wide * (1 - k * 0.2)
					Core.shape(pen, "shape", if pen.style.edge == "soft" then "Puff" else "Block", v3(w, tall * 0.21, w * 0.9), foot * CFrame.new(between(pen, -0.1, 0.1) * w, tall * (0.24 + k * 0.2), 0) * (if pen.style.snap >= 1 then CFrame.identity else loose(pen, 8)), tint(pen, tones(pen, "leaf"), 0.1 + 0.2 * k, 0.15), "leaf")
				end
			end
		end
	end
	if o.far ~= false then
		Dress.far(pen.model, at, { radius = math.max(size.X, size.Y) * 1.7, height = high * 2.8, seed = seed, style = pen.style })
	end
	return Core.close(pen, parent, at)
end

-- An empty folder of this name, in place of the old one; the kit forgets the land of before.
function Dress.zone(name: string, parent: Instance?): Folder
	local home = parent or workspace
	local old = home:FindFirstChild(name)
	while old do
		old:Destroy()
		old = home:FindFirstChild(name)
	end
	Core.forget()
	local folder = Instance.new("Folder")
	folder.Name = name
	folder.Parent = home
	return folder
end

-- Measuring ------------------------------------------------------------------------------------

export type Finding = { measure: string, value: number, wanted: string, ok: boolean, fix: string }
export type Report = { ok: boolean, findings: { Finding }, text: string, parts: number, ground: number }

local GREY = Color3.fromRGB(163, 162, 165)

-- Measures a finished map: what is bare, flat, grey, floating, fake or of one colour, and what to do.
-- Options: style (for its density), sample (parts looked at for floating, 12000).
function Dress.audit(root: Instance, options: Options?): Report
	local o: Options = options or {}
	local pen = Core.open("Audit", o, 0)
	local want = pen.style.density
	local parts: { BasePart } = {}
	local lights, loosePart, grey, small, discs = 0, 0, 0, 0, 0
	local pieces: { [Instance]: boolean } = {}
	for _, item in root:GetDescendants() do
		if item:IsA("BasePart") and (item :: BasePart).Transparency < 0.95 then
			table.insert(parts, item :: BasePart)
		elseif item:IsA("Light") or item.ClassName == "PointLight" or item.ClassName == "SpotLight" then
			lights += 1
		end
	end

	-- the ground: the highest large level part of each cell, up to what a player can stand on
	type Cell = { y: number, colour: string, things: number, top: number, a: number, b: number }
	local map: { [number]: Cell } = {}
	local others: { BasePart } = {}
	local same: { [string]: number } = {}
	local function shade(c: Color3): string
		return `{math.floor(c.R * 16 + 0.5)},{math.floor(c.G * 16 + 0.5)},{math.floor(c.B * 16 + 0.5)}`
	end
	for _, part in parts do
		local s = part.Size
		local level = math.abs(part.CFrame.YVector.Y) > 0.96
		local named = part.Parent and (part.Parent :: Instance).Name or ""
		if part.Anchored ~= true then
			loosePart += 1
		end
		if not part:IsA("MeshPart") and math.abs(part.Color.R - GREY.R) + math.abs(part.Color.G - GREY.G) + math.abs(part.Color.B - GREY.B) < 0.02 then
			grey += 1
		end
		local round = part:IsA("Part") and (part :: Part).Shape == Enum.PartType.Cylinder
		if round and part.Name ~= "Corner" and s.X <= 0.7 and s.Y <= 1.8 and s.Y >= s.X and math.abs(part.CFrame.XVector.Y) > 0.9 then
			local kind = `{named}{s.X // 0.05},{s.Y // 0.05},{shade(part.Color)}`
			same[kind] = (same[kind] or 0) + 1
		end
		if named == "Ground" and part:IsA("WedgePart") then -- land of triangles: their normal is X
			local n = part.CFrame.XVector.Y
			if math.abs(n) > 0.6 then
				local colour, top = shade(part.Color), part.Position.Y + s.X / 2 * math.abs(n)
				cells(part, function(a, b)
					map[a * 100003 + b] = map[a * 100003 + b] or { y = top, colour = colour, things = 0, top = top, a = a, b = b }
				end)
			end
		elseif level and math.min(s.X, s.Z) >= 2.9 and named ~= "Far" and named ~= "Cloud" and part.CanCollide then
			local top = part.Position.Y + s.Y / 2
			local colour = shade(part.Color)
			cells(part, function(a, b)
				local k = a * 100003 + b
				local found = map[k]
				-- roofs and ledges do not count: only what lies within reach of the land around
				if found == nil then
					map[k] = { y = top, colour = colour, things = 0, top = top, a = a, b = b }
				elseif top > found.y and top - found.y < 6 then
					found.y, found.colour = top, colour
				elseif top > found.top then
					found.top = top
				end
			end)
		else
			table.insert(others, part)
			small += 1
		end
	end
	for _, part in others do
		local owner = part.Parent
		if owner and owner ~= root and owner:IsA("Model") and not pieces[owner] and owner:GetAttribute("Ground") == nil then
			pieces[owner] = true
		end
		local top = part.Position.Y + part.Size.Y / 2
		cells(part, function(a, b)
			local found = map[a * 100003 + b]
			if found and top > found.y - 1 then
				if part.Position.Y < found.y + 14 then
					found.things += 1
				end
				found.top = math.max(found.top, top)
			end
		end)
	end

	for _, n in same do -- many equal little discs in one piece are studs, a few are flowers
		discs += if n >= 9 then n else 0
	end
	local ground, bare, heights, colours = 0, 0, {} :: { [number]: number }, {} :: { [string]: number }
	local tiers = { 0, 0, 0, 0 } -- cells with something low, up to 10, up to 25, above
	for _, cell in map do
		ground += 1
		local h = math.floor(cell.y * 2 + 0.5) / 2
		heights[h] = (heights[h] or 0) + 1
		colours[cell.colour] = (colours[cell.colour] or 0) + 1
		local up = cell.top - cell.y
		if cell.things > 0 then
			tiers[if up < 3 then 1 elseif up < 10 then 2 elseif up < 25 then 3 else 4] += 1
		else
			-- bare: nothing here, and the same height and tint on all four sides
			local same = true
			for _, side in { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } } do
				local next = map[(cell.a + side[1]) * 100003 + cell.b + side[2]]
				same = same and (next == nil or (next.things == 0 and next.y == cell.y and next.colour == cell.colour))
			end
			bare += if same then 1 else 0
		end
	end
	ground = math.max(ground, 1)
	local steps, most = 0, 0
	for _, n in heights do
		steps += if n / ground >= 0.02 then 1 else 0
	end
	for _, n in colours do
		most = math.max(most, n)
	end
	local props = 0
	for _ in pieces do
		props += 1
	end

	-- floating: groups of touching parts that never reach the ground
	local floating, example = 0, ""
	local limit = o.sample or 12000
	local buckets: { [number]: { number } } = {}
	local boxes: { { number } } = {}
	local chain: { number } = {}
	local function find(i: number): number
		while chain[i] ~= i do
			chain[i] = chain[chain[i]]
			i = chain[i]
		end
		return i
	end
	for i, part in parts do
		if i > limit then
			break
		end
		local f, s = part.CFrame, part.Size / 2
		local x, y, z = f.XVector, f.YVector, f.ZVector
		local w = math.abs(x.X) * s.X + math.abs(y.X) * s.Y + math.abs(z.X) * s.Z + 0.28
		local h = math.abs(x.Y) * s.X + math.abs(y.Y) * s.Y + math.abs(z.Y) * s.Z + 0.28
		local d = math.abs(x.Z) * s.X + math.abs(y.Z) * s.Y + math.abs(z.Z) * s.Z + 0.28
		boxes[i] = { f.X - w, f.X + w, f.Y - h, f.Y + h, f.Z - d, f.Z + d }
		chain[i] = i
		local seen: { [number]: boolean } = {}
		for a = math.floor((f.X - w) / 8), math.floor((f.X + w) / 8) do
			for b = math.floor((f.Z - d) / 8), math.floor((f.Z + d) / 8) do
				local k = a * 100003 + b
				local bucket = buckets[k]
				if bucket == nil then
					bucket = {}
					buckets[k] = bucket
				end
				for _, j in bucket do
					if not seen[j] then
						seen[j] = true
						local p, q = boxes[i], boxes[j]
						if p[1] < q[2] and q[1] < p[2] and p[3] < q[4] and q[3] < p[4] and p[5] < q[6] and q[5] < p[6] then
							chain[find(i)] = find(j)
						end
					end
				end
				table.insert(bucket, i)
			end
		end
	end
	local groups: { [number]: { low: number, part: BasePart, x: number, z: number, n: number } } = {}
	for i, box in boxes do
		local r = find(i)
		local group = groups[r]
		if group == nil then
			groups[r] = { low = box[3], part = parts[i], x = parts[i].Position.X, z = parts[i].Position.Z, n = 1 }
		else
			group.n += 1
			if box[3] < group.low then
				group.low, group.part, group.x, group.z = box[3], parts[i], parts[i].Position.X, parts[i].Position.Z
			end
		end
	end
	for _, group in groups do
		local below = map[key(group.x, group.z)]
		local meant = false
		local owner: Instance? = group.part
		while owner and owner ~= root do
			meant = meant or owner:GetAttribute("Floats") == true or owner.Name == "Cloud" or owner.Name == "Island"
			owner = owner.Parent
		end
		if below and group.low > below.y + 0.6 and not meant then
			floating += 1
			example = if example == "" then ` (such as {group.part:GetFullName()} at {math.floor(group.x)}, {math.floor(group.low)}, {math.floor(group.z)})` else example
		end
	end

	local area = ground * CELL * CELL / 100
	local layers = 0
	for i, n in tiers do
		layers += if n / ground > ({ 0.1, 0.06, 0.04, 0.02 })[i] then 1 else 0
	end
	local findings: { Finding } = {}
	local function check(measure: string, value: number, ok: boolean, wanted: string, fix: string)
		table.insert(findings, { measure = measure, value = math.floor(value * 100 + 0.5) / 100, wanted = wanted, ok = ok, fix = fix })
	end
	check("bare ground share", bare / ground, bare / ground <= want.bare, `at most {want.bare}`, "kit.dress the area again with density 1.3, or a smaller area with its own seed; patches and steps through kit.ground")
	check("pieces on 100 square studs", props / area, props / area >= want.props * 0.24, `at least {want.props * 0.24 // 0.01 / 100}`, "more props and plants: kit.dress, then kit.prop along the paths")
	check("small parts on 100 square studs", small / area, small / area >= want.dressing, `at least {want.dressing}`, "raise cover in kit.ground (1 to 2) and dress the feet of walls, trees and rocks")
	check("levels of the ground", steps, steps >= want.steps, `at least {want.steps}`, "hills and rim in kit.ground, terraces, a raised plaza, a sunken pond")
	check("layers of size", layers, layers >= 3, "at least 3 of: under 3, 3 to 10, 10 to 25, over 25 studs", "add the missing size: large landmark or cliff, trees, shrubs, litter")
	check("largest one-colour share", most / ground, most / ground <= 0.42, "at most 0.42", "more tints: patches in kit.ground, a second role, another path")
	check("default grey parts", grey, grey == 0, "0", "give them a tint of the style: kit.tint(pen, kit.ramp(pen, role), 0.5)")
	check("floating groups", floating, floating <= 4, "at most 4", `put them on the ground with kit.on(x, z), or set the attribute Floats{example}`)
	check("round studs", discs, discs == 0, "0", "delete the little cylinders; studs are Enum.SurfaceType.Studs on Plastic blocks (kit.style studs or modern-studs)")
	check("parts not anchored", loosePart, loosePart == 0, "0", "anchor them")
	check("parts", #parts, #parts <= (o.most or 25000), `at most {o.most or 25000}`, "turn copies into MeshParts with kit.swap, or lower the budget of far pieces")
	check("lights", lights, lights <= 60, "at most 60", "keep the lights near the paths; neon needs no light of its own")
	local good, lines = true, {}
	for _, f in findings do
		good = good and f.ok
		table.insert(lines, `{if f.ok then "ok  " else "FIX "} {f.measure}: {f.value} (wanted {f.wanted}){if f.ok then "" else " -> " .. f.fix}`)
	end
	table.insert(lines, 1, if good then "FINISHED by the numbers: now judge it by eye from five cameras" else "NOT FINISHED")
	return { ok = good, findings = findings, text = table.concat(lines, "\n"), parts = #parts, ground = ground * CELL * CELL }
end

return Dress
