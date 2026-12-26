--!strict
-- Core: what every builder of WorldKit stands on. The current style, a pen (one model, one row of
-- random numbers, a budget), shapes, ramps of tints, curves, the height of the ground, light, air.

local Lighting = game:GetService("Lighting")

local Core = {}

export type Ramp = { Color3 }
export type Options = { [string]: any }

-- solid: carries players and casts a shadow. shape: casts a shadow. detail: neither; it is
-- also what a piece leaves out once its budget is used up.
export type Kind = "solid" | "shape" | "detail"
export type Shape = "Block" | "Wedge" | "Corner" | "Tube" | "Ball" | "Puff"

export type Style = {
	name: string,
	studs: boolean, -- the engine's square studs on every face that has room for one
	snap: number, -- sizes are rounded to this many studs; 0 leaves them
	tilt: number, -- how crooked things stand: 0 straight, 1 natural, 1.6 wild
	edge: "square" | "cut" | "soft", -- what the edges of a body are like
	rock: "block" | "slab" | "brick" | "soft" | "facet" | "spike",
	crown: "block" | "slab" | "brick" | "soft" | "facet",
	roof: "gable" | "flat" | "pagoda" | "spire",
	material: Enum.Material,
	materials: { [string]: Enum.Material },
	ramps: { [string]: Ramp },
	clear: { [string]: number }, -- transparency by role
	trees: { string }, -- kinds of tree for this land
	fill: { string }, -- kinds of plant below them
	bloom: number, -- how many flowers
	wood: number, -- how many trees: 1 is a wood
	things: { string }, -- props that lie about here
	density: { props: number, dressing: number, bare: number, steps: number },
	light: string,
}

export type Pen = {
	model: Model,
	random: Random,
	budget: number,
	count: number,
	style: Style,
}

local SMOOTH = Enum.Material.SmoothPlastic
local PLASTIC = Enum.Material.Plastic
local NEON = Enum.Material.Neon
local v3 = Vector3.new

-- Styles.luau puts its answer here: the style of a piece from its options, or the current one.
Core.styleOf = nil :: ((Options) -> Style)?

-- Pens and shapes --------------------------------------------------------------------------

function Core.open(name: string, options: Options, budget: number): Pen
	local model = Instance.new("Model")
	model.Name = options.name or name
	return {
		model = model,
		random = Random.new(options.seed or 1),
		budget = options.budget or budget,
		count = 0,
		style = (Core.styleOf :: (Options) -> Style)(options),
	}
end

-- The model gets its parent last: the engine then takes all parts in at once.
function Core.close(pen: Pen, parent: Instance, at: CFrame): Model
	pen.model.WorldPivot = at
	pen.model:SetAttribute("Parts", pen.count)
	pen.model.Parent = parent
	return pen.model
end

local SIDES = {
	{ "TopSurface", "X", "Z" },
	{ "BottomSurface", "X", "Z" },
	{ "FrontSurface", "X", "Y" },
	{ "BackSurface", "X", "Y" },
	{ "LeftSurface", "Z", "Y" },
	{ "RightSurface", "Z", "Y" },
}

local function snapped(side: number, snap: number): number
	return if side < snap * 0.75 then side else math.max(snap, math.floor(side / snap + 0.5) * snap)
end

-- One part. `material` is a role of the style ("wood", "rock"...), a Material, or nil.
function Core.shape(
	pen: Pen,
	kind: Kind,
	form: Shape,
	size: Vector3,
	frame: CFrame,
	colour: Color3,
	material: (string | Enum.Material)?,
	transparency: number?
): BasePart?
	if kind == "detail" and pen.count >= pen.budget then
		return nil
	end
	local style = pen.style
	local stuff: Enum.Material
	if material == nil then
		stuff = style.material
	elseif typeof(material) == "string" then
		stuff = style.materials[material] or style.material
		transparency = transparency or style.clear[material]
	else
		stuff = material :: Enum.Material
	end

	local part: BasePart
	if form == "Wedge" then
		part = Instance.new("WedgePart")
	elseif form == "Corner" then
		part = Instance.new("CornerWedgePart")
	else
		local block = Instance.new("Part")
		if form == "Tube" then
			block.Shape = Enum.PartType.Cylinder
			-- a cylinder of the engine lies along X: this one stands along Y
			size = v3(size.Y, size.X, size.Z)
			frame *= CFrame.Angles(0, 0, math.pi / 2)
		elseif form == "Ball" then
			block.Shape = Enum.PartType.Ball
		elseif form == "Puff" then
			local mesh = Instance.new("SpecialMesh")
			mesh.MeshType = Enum.MeshType.Sphere
			mesh.Parent = block
		end
		part = block
	end
	if style.snap > 0 and (form == "Block" or form == "Wedge" or form == "Corner") then
		size = v3(snapped(size.X, style.snap), snapped(size.Y, style.snap), snapped(size.Z, style.snap))
	end
	part.Anchored = true
	part.CanTouch = false
	part.CanCollide = kind == "solid"
	part.CanQuery = kind == "solid"
	part.CastShadow = kind ~= "detail" and stuff ~= NEON
	part.Material = stuff
	part.Color = colour
	part.Transparency = transparency or 0
	part.Size = size
	part.CFrame = frame
	if stuff == PLASTIC and form ~= "Tube" and form ~= "Ball" and form ~= "Puff" then
		-- a face narrower than a stud would show half of one
		for _, side in SIDES do
			local room = math.min((size :: any)[side[2]], (size :: any)[side[3]]) >= 0.95;
			(part :: any)[side[1]] = if style.studs and room
				then Enum.SurfaceType.Studs
				else Enum.SurfaceType.Smooth
		end
	end
	part.Parent = pen.model
	pen.count += 1
	return part
end

function Core.block(
	pen: Pen,
	kind: Kind,
	size: Vector3,
	frame: CFrame,
	colour: Color3,
	material: (string | Enum.Material)?,
	transparency: number?
): BasePart?
	return Core.shape(pen, kind, "Block", size, frame, colour, material, transparency)
end

function Core.between(pen: Pen, low: number, high: number): number
	return pen.random:NextNumber(low, high)
end

function Core.chance(pen: Pen, share: number): boolean
	return pen.random:NextNumber() < share
end

function Core.pick(pen: Pen, list: { any }): any
	return list[pen.random:NextInteger(1, #list)]
end

-- A small turn in every direction, in degrees, as far as the style lets things stand crooked.
function Core.loose(pen: Pen, degrees: number): CFrame
	local d = math.rad(degrees * pen.style.tilt)
	local r = pen.random
	return CFrame.Angles(r:NextNumber(-d, d), r:NextNumber(-d, d), r:NextNumber(-d, d))
end

function Core.anyTurn(pen: Pen): CFrame
	local r = pen.random
	return CFrame.Angles(r:NextNumber(0, 6.28), r:NextNumber(0, 6.28), r:NextNumber(0, 6.28))
end

-- A turn around Y: free, or by quarters where the style keeps to the grid.
function Core.spin(pen: Pen): CFrame
	local turn = pen.random:NextNumber(0, 2 * math.pi)
	return CFrame.Angles(0, if pen.style.snap >= 1 then math.floor(turn / 1.5708) * math.pi / 2 else turn, 0)
end

function Core.turn(x: number, y: number, z: number): CFrame
	return CFrame.Angles(math.rad(x), math.rad(y), math.rad(z))
end

-- A smooth wave between -1 and 1: it decides large shapes, chance only the small ones.
function Core.wave(a: number, b: number, seed: number): number
	return math.clamp(math.noise(a + seed * 3.7, b + 0.31, seed * 1.93) * 1.9, -1, 1)
end

-- Colour -----------------------------------------------------------------------------------

local function colourOf(value: Color3 | string): Color3
	return if typeof(value) == "string" then Color3.fromHex(value) else value :: Color3
end

-- A ramp of tints through two or more colours, dark first. Neighbours lean a little to the
-- warm and to the cold side, so a wall of them looks like material and not like one paint.
function Core.palette(colours: { Color3 | string }, steps: number?): Ramp
	local count = math.max(steps or 5, 2)
	local ramp: Ramp = {}
	for i = 0, count - 1 do
		local place = i / (count - 1) * (#colours - 1)
		local first = math.min(math.floor(place), math.max(#colours - 2, 0))
		local a = colourOf(colours[first + 1])
		local b = colourOf(colours[math.min(first + 2, #colours)])
		local h, s, v = a:Lerp(b, place - first):ToHSV()
		h = (h + (if i % 2 == 0 then 0.006 else -0.006)) % 1
		table.insert(ramp, Color3.fromHSV(h, s, math.clamp(v * (if i % 2 == 0 then 1.02 else 0.98), 0, 1)))
	end
	return ramp
end

-- A tint of the ramp: t 0 is the dark end, 1 the light one, spread how far it may stray.
function Core.tint(pen: Pen, ramp: Ramp, t: number, spread: number?): Color3
	local s = spread or 0.2
	local place = math.clamp(t + pen.random:NextNumber(-s, s), 0, 0.999)
	return ramp[math.floor(place * #ramp) + 1]
end

-- The ramp of a role in the pen's style.
function Core.ramp(pen: Pen, role: string): Ramp
	return pen.style.ramps[role] or pen.style.ramps.rock
end

-- Shorthand for builders: put(role, size, position, tone, turn, kind, shape).
export type Put = (string, Vector3, Vector3, number?, CFrame?, Kind?, Shape?) -> BasePart?
function Core.put(pen: Pen, at: CFrame): Put
	return function(role, size, position, tone, turn, kind, form)
		local frame = at * CFrame.new(position)
		if turn then
			frame *= turn
		end
		local colour = Core.tint(pen, Core.ramp(pen, role), tone or 0.5, 0.1)
		return Core.shape(pen, kind or "shape", form or "Block", size, frame, colour, role)
	end
end

-- Bodies: the same box with the edges of the style -----------------------------------------

-- A box whose upper edges are cut off: ten parts, or two where it is small.
function Core.cut(pen: Pen, kind: Kind, size: Vector3, frame: CFrame, cut: number, ramp: Ramp, tone: number, role: (string | Enum.Material)?)
	local c = math.min(cut, size.Y * 0.7, size.X * 0.4, size.Z * 0.4)
	local function colour(up: number): Color3
		return Core.tint(pen, ramp, tone + up, 0.07)
	end
	local side = colour(0)
	Core.block(pen, kind, v3(size.X, size.Y - c, size.Z), frame * CFrame.new(0, -c / 2, 0), side, role)
	local lid = frame * CFrame.new(0, (size.Y - c) / 2, 0)
	Core.block(pen, kind, v3(size.X - 2 * c, c, size.Z - 2 * c), lid, colour(0.22), role)
	for i = 0, 3 do
		local wide, deep = if i % 2 == 0 then size.X else size.Z, if i % 2 == 0 then size.Z else size.X
		local around = lid * CFrame.Angles(0, i * math.pi / 2, 0)
		local slope = v3(wide - 2 * c, c, c)
		Core.shape(pen, kind, "Wedge", slope, around * CFrame.new(0, 0, -(deep - c) / 2), colour(0.13), role)
		local corner = around * CFrame.new(-(wide - c) / 2, 0, (deep - c) / 2)
		Core.shape(pen, kind, "Corner", v3(c, c, c), corner, colour(0.1), role)
	end
end

-- A box with round corners seen from above, and a smaller lid that softens the upper edge.
function Core.soft(pen: Pen, kind: Kind, size: Vector3, frame: CFrame, round: number, ramp: Ramp, tone: number, role: (string | Enum.Material)?)
	local r = math.min(round, size.X * 0.5, size.Z * 0.5)
	local lip = math.min(r * 0.4, size.Y * 0.3)
	for level = 0, 1 do
		local w, d = size.X - level * lip * 1.4, size.Z - level * lip * 1.4
		local tall = if level == 0 then size.Y - lip else lip
		local base = frame * CFrame.new(0, if level == 0 then -lip / 2 else (size.Y - lip) / 2, 0)
		local colour = Core.tint(pen, ramp, tone + level * 0.2, 0.04)
		if w - 2 * r > 0.05 then
			Core.block(pen, kind, v3(w - 2 * r, tall, d), base, colour, role)
		end
		if d - 2 * r > 0.05 then
			Core.block(pen, kind, v3(w, tall * 0.998, d - 2 * r), base, colour, role)
		end
		for i = 0, 3 do
			local x, z = (w / 2 - r) * (if i < 2 then 1 else -1), (d / 2 - r) * (if i % 2 == 0 then 1 else -1)
			if (i < 2 or w - 2 * r > 0.05) and (i % 2 == 0 or d - 2 * r > 0.05) then
				local corner = Core.shape(pen, kind, "Tube", v3(2 * r, tall * 0.996, 2 * r), base * CFrame.new(x, 0, z), colour, role)
				if corner then
					corner.Name = "Corner" -- so that kit.audit does not take it for a round stud
				end
			end
		end
	end
end

-- An upright prism of 6 or 8 sides: exact, out of crossed boxes; a cylinder where the style is soft,
-- a square on the grid of the block styles. `wide` is the distance of two flat sides.
function Core.prism(pen: Pen, kind: Kind, sides: number, wide: number, tall: number, frame: CFrame, role: string, tone: number?)
	local colour = Core.tint(pen, Core.ramp(pen, role), tone or 0.5, 0.05)
	if pen.style.edge == "soft" then
		Core.shape(pen, kind, "Tube", v3(wide, tall, wide), frame, colour, role)
	elseif pen.style.snap >= 1 then
		Core.block(pen, kind, v3(wide, tall, wide), frame, colour, role)
	else
		local side = wide * math.tan(math.pi / sides)
		for i = 0, sides / 2 - 1 do
			local part = v3(wide, tall * (1 - i * 0.0015), side)
			local place = frame * CFrame.Angles(0, i * 2 * math.pi / sides, 0)
			Core.block(pen, if i > 0 and kind == "solid" then "shape" else kind, part, place, colour, role)
		end
	end
end

-- The main mass of a thing, with the edges its style wants.
function Core.body(pen: Pen, kind: Kind, size: Vector3, frame: CFrame, role: string, tone: number?, edge: number?)
	local ramp, t = Core.ramp(pen, role), tone or 0.5
	local least = math.min(size.X, size.Y, size.Z)
	local style = pen.style.edge
	if style == "cut" and least > 0.7 then
		Core.cut(pen, kind, size, frame, edge or math.clamp(least * 0.16, 0.15, 1.2), ramp, t, role)
	elseif style == "soft" and least > 0.4 then
		Core.soft(pen, kind, size, frame, edge or math.min(size.X, size.Z) * 0.28, ramp, t, role)
	else
		Core.block(pen, kind, size, frame, Core.tint(pen, ramp, t, 0.08), role)
	end
end

-- A flat triangle of two wedges: hills, crystals and rocks of the facet styles. Its thickness goes
-- away from `towards`, the side that is seen.
function Core.triangle(
	pen: Pen,
	kind: Kind,
	a: Vector3,
	b: Vector3,
	c: Vector3,
	thick: number,
	colour: Color3,
	role: (string | Enum.Material)?,
	towards: Vector3?
)
	local ab, bc, ca = (b - a).Magnitude, (c - b).Magnitude, (a - c).Magnitude
	if ab > bc and ab > ca then
		a, b, c = c, a, b
	elseif ca > bc and ca > ab then
		a, b, c = b, c, a
	end
	-- bc is now the longest side; the foot of the height from a cuts the triangle in two
	local along = (c - b).Unit
	local foot = b + along * (a - b):Dot(along)
	local up = a - foot
	local high = up.Magnitude
	if high < 0.02 then
		return
	end
	up /= high
	local out = up:Cross(along)
	if towards and out:Dot(towards) < 0 then
		out = -out
	end
	for i, corner in { b, c } do
		local long = (corner - foot).Magnitude
		if long > 0.02 then
			-- WedgePart: the tall side is +Z, the slope looks to -Z and up
			local z = if i == 1 then along else -along
			local x = up:Cross(z)
			local middle = (corner + a) / 2 - out * (thick / 2)
			Core.shape(pen, kind, "Wedge", v3(thick, high, long), CFrame.fromMatrix(middle, x, up, z), colour, role)
		end
	end
end

-- Lines ------------------------------------------------------------------------------------

-- A frame in the middle between two points whose Y axis runs from the first to the second.
function Core.along(from: Vector3, to: Vector3): (CFrame, number)
	local way = to - from
	local long = way.Magnitude
	local y = if long > 1e-4 then way / long else Vector3.yAxis
	local side = if math.abs(y.Z) > 0.92 then Vector3.xAxis else Vector3.zAxis
	local x = y:Cross(side).Unit
	return CFrame.fromMatrix((from + to) / 2, x, y), long
end

-- Points on a smooth curve through the given ones.
function Core.curve(points: { Vector3 }, steps: number): { Vector3 }
	local out: { Vector3 } = {}
	local count = #points
	if count < 2 then
		return points
	end
	for i = 0, steps do
		local place = i / steps * (count - 1)
		local at = math.min(math.floor(place), count - 2)
		local t = place - at
		local p1, p2 = points[at + 1], points[at + 2]
		local p0 = points[at] or p1 * 2 - p2
		local p3 = points[at + 3] or p2 * 2 - p1
		local way = (p2 - p0) * t
			+ (p0 * 2 - p1 * 5 + p2 * 4 - p3) * (t * t)
			+ (p1 * 3 - p0 - p2 * 3 + p3) * (t * t * t)
		table.insert(out, p1 + way * 0.5)
	end
	return out
end

-- How long a line is, and the point and the direction after `distance` of it.
function Core.lengthOf(points: { Vector3 }): number
	local sum = 0
	for i = 2, #points do
		sum += (points[i] - points[i - 1]).Magnitude
	end
	return sum
end

function Core.walk(points: { Vector3 }, distance: number): (Vector3, Vector3)
	local left = distance
	for i = 2, #points do
		local way = points[i] - points[i - 1]
		local long = way.Magnitude
		if long > 0 and (left <= long or i == #points) then
			return points[i - 1] + way * (left / long), way / long
		end
		left -= long
	end
	return points[1], Vector3.xAxis
end
-- A row of boxes along the points, from one radius to another: trunks, roots, arms, ropes.
-- Options: kind, role, round (two boxes an eighth of a turn apart), loose (degrees), dark and
-- light (the tint at both ends, 0 to 1), flat (depth against width).
function Core.limb(pen: Pen, at: CFrame, points: { Vector3 }, first: number, last: number, ramp: Ramp, options: Options?)
	local o: Options = options or {}
	local count = #points - 1
	local dark, light = o.dark or 0.35, o.light or 0.65
	local kind: Kind = o.kind or "shape"
	for i = 1, count do
		local t = (i - 0.5) / count
		local frame, long = Core.along(points[i], points[i + 1])
		local wide = 2 * (first + (last - first) * t)
		local size = v3(wide, long * 1.1 + wide * 0.16, wide * (o.flat or 1))
		local place = at * frame * Core.loose(pen, o.loose or 4)
		local tone = dark + (light - dark) * t
		if o.round and pen.style.edge == "soft" then
			Core.shape(pen, kind, "Tube", size, place, Core.tint(pen, ramp, tone, 0.06), o.role)
		else
			Core.block(pen, kind, size, place, Core.tint(pen, ramp, tone, 0.14), o.role)
			if o.round and pen.style.snap == 0 then
				local inner = v3(size.X * 0.94, size.Y * 0.96, size.Z * 0.94)
				local turned = place * CFrame.Angles(0, math.pi / 4, 0)
				Core.block(pen, "shape", inner, turned, Core.tint(pen, ramp, tone, 0.14), o.role)
			end
		end
	end
end

-- The height of the ground -----------------------------------------------------------------

type Field = { at: CFrame, half: Vector2, height: (number, number) -> (number, string) }
local fields: { Field } = {}

-- Builders of ground tell where it lies, so that whatever comes next stands on it.
function Core.field(at: CFrame, half: Vector2, height: (number, number) -> (number, string))
	table.insert(fields, 1, { at = at, half = half, height = height })
end

function Core.forget()
	table.clear(fields)
end

-- The highest ground at this place of the world and its role ("ground", "path", "water"); where
-- no kit ground lies, what a ray from above meets, or nil.
function Core.floor(x: number, z: number): (number?, string)
	local best: number?, kind = nil, "none"
	for _, field in fields do
		local spot = field.at:PointToObjectSpace(v3(x, 0, z))
		if math.abs(spot.X) <= field.half.X and math.abs(spot.Z) <= field.half.Y then
			local y, role = field.height(spot.X, spot.Z)
			if best == nil or y + field.at.Y > best then
				best, kind = y + field.at.Y, role
			end
		end
	end
	if best == nil and (workspace :: any).Raycast then
		local hit = workspace:Raycast(v3(x, 1000, z), v3(0, -3000, 0))
		if hit then
			return hit.Position.Y, "ground"
		end
	end
	return best, kind
end

-- A frame on the ground, turned by `turn` degrees around Y.
function Core.on(x: number, z: number, turn: number?, lift: number?): CFrame
	return CFrame.new(x, (Core.floor(x, z) or 0) + (lift or 0), z) * CFrame.Angles(0, math.rad(turn or 0), 0)
end

-- A copy of a finished piece at another place. All copies carry the name of their pattern in the
-- attribute `Copy`, so that `swap` can turn them into meshes later.
function Core.copy(model: Model, parent: Instance, at: CFrame): Model
	local new = model:Clone()
	local move = at * model.WorldPivot:Inverse()
	for _, item in new:GetDescendants() do
		if item:IsA("BasePart") then
			(item :: BasePart).CFrame = move * (item :: BasePart).CFrame
		end
	end
	new.WorldPivot = at
	new:SetAttribute("Copy", model.Name)
	new.Parent = parent
	return new
end

-- Puts a MeshPart (made in Maya from the same piece, its middle at the pivot) in the place of every
-- copy of the pattern called `name`. Gives back how many it changed.
function Core.swap(root: Instance, name: string, mesh: BasePart): number
	local count = 0
	for _, item in root:GetDescendants() do
		if item:IsA("Model") and item:GetAttribute("Copy") == name then
			local new = mesh:Clone()
			new.Anchored = true
			new.CFrame = (item :: Model).WorldPivot
			new.Parent = item.Parent
			item:Destroy()
			count += 1
		end
	end
	return count
end

-- Letters of blocks ------------------------------------------------------------------------

-- Five by seven dots, one row for each number, the highest bit on the left.
local FONT: { [string]: { number } } = {
	A = { 14, 17, 17, 31, 17, 17, 17 }, B = { 30, 17, 17, 30, 17, 17, 30 }, C = { 14, 17, 16, 16, 16, 17, 14 },
	D = { 30, 17, 17, 17, 17, 17, 30 }, E = { 31, 16, 16, 30, 16, 16, 31 }, F = { 31, 16, 16, 30, 16, 16, 16 },
	G = { 15, 16, 16, 19, 17, 17, 15 }, H = { 17, 17, 17, 31, 17, 17, 17 }, I = { 14, 4, 4, 4, 4, 4, 14 },
	J = { 7, 2, 2, 2, 2, 18, 12 }, K = { 17, 18, 20, 24, 20, 18, 17 }, L = { 16, 16, 16, 16, 16, 16, 31 },
	M = { 17, 27, 21, 21, 17, 17, 17 }, N = { 17, 25, 21, 19, 17, 17, 17 }, O = { 14, 17, 17, 17, 17, 17, 14 },
	P = { 30, 17, 17, 30, 16, 16, 16 }, Q = { 14, 17, 17, 17, 21, 18, 13 }, R = { 30, 17, 17, 30, 20, 18, 17 },
	S = { 15, 16, 16, 14, 1, 1, 30 }, T = { 31, 4, 4, 4, 4, 4, 4 }, U = { 17, 17, 17, 17, 17, 17, 14 },
	V = { 17, 17, 17, 17, 17, 10, 4 }, W = { 17, 17, 17, 21, 21, 27, 17 }, X = { 17, 10, 4, 4, 4, 10, 17 },
	Y = { 17, 17, 10, 4, 4, 4, 4 }, Z = { 31, 1, 2, 4, 8, 16, 31 },
	["0"] = { 14, 17, 19, 21, 25, 17, 14 }, ["1"] = { 4, 12, 4, 4, 4, 4, 14 }, ["2"] = { 14, 17, 1, 6, 8, 16, 31 },
	["3"] = { 30, 1, 1, 14, 1, 1, 30 }, ["4"] = { 2, 6, 10, 18, 31, 2, 2 }, ["5"] = { 31, 16, 30, 1, 1, 17, 14 },
	["6"] = { 14, 16, 16, 30, 17, 17, 14 }, ["7"] = { 31, 1, 2, 4, 4, 8, 8 }, ["8"] = { 14, 17, 17, 14, 17, 17, 14 },
	["9"] = { 14, 17, 17, 15, 1, 1, 14 }, ["!"] = { 4, 4, 4, 4, 4, 0, 4 }, ["+"] = { 0, 4, 4, 31, 4, 4, 0 },
	["$"] = { 4, 15, 20, 14, 5, 30, 4 }, ["-"] = { 0, 0, 0, 31, 0, 0, 0 }, ["?"] = { 14, 17, 1, 6, 4, 0, 4 },
}

-- A word of raised letters in the middle of `at`, to be read from the front (-Z). `high` is the
-- height of a letter; it gives back the width of the word.
function Core.letters(pen: Pen, at: CFrame, text: string, high: number, face: Color3, back: Color3?, deep: number?): number
	local dot, thick = high / 7, deep or high * 0.16
	local wide = (#text * 6 - 1) * dot
	for n = 1, #text do
		local rows = FONT[string.upper(string.sub(text, n, n))]
		if rows then
			-- runs of dots, first upright then level, so that a letter takes few blocks
			local used: { [number]: boolean } = {}
			local function on(x: number, y: number): boolean
				return x >= 0 and x < 5 and y >= 1 and y <= 7 and math.floor(rows[y] / 2 ^ (4 - x)) % 2 == 1
			end
			local function run(x: number, y: number, w: number, h: number)
				local place = CFrame.new(wide / 2 - ((n - 1) * 6 + x + w / 2) * dot, high / 2 - (y - 1 + h / 2) * dot, 0)
				local size = v3(w * dot, h * dot, thick)
				Core.block(pen, "detail", size, at * place * CFrame.new(0, 0, -thick / 2), face, SMOOTH)
				if back then
					local rim = v3(size.X + dot * 0.7, size.Y + dot * 0.7, thick * 0.7)
					Core.block(pen, "detail", rim, at * place * CFrame.new(0, 0, -thick * 0.25), back, SMOOTH)
				end
			end
			for x = 0, 4 do
				local y = 1
				while y <= 7 do
					local h = 0
					while on(x, y + h) do
						h += 1
					end
					if h >= 3 then
						run(x, y, 1, h)
						for k = 0, h - 1 do
							used[(y + k) * 10 + x] = true
						end
					end
					y += math.max(h, 1)
				end
			end
			for y = 1, 7 do
				local x = 0
				while x < 5 do
					local w = 0
					while on(x + w, y) and not used[y * 10 + x + w] do
						w += 1
					end
					if w > 0 then
						run(x, y, w, 1)
					end
					x += math.max(w, 1)
				end
			end
		end
	end
	return wide
end

-- Lights and air ---------------------------------------------------------------------------

function Core.lamp(part: BasePart?, colour: Color3, range: number, brightness: number, shadows: boolean?)
	if part == nil then
		return
	end
	local light = Instance.new("PointLight")
	light.Color = colour
	light.Range = range
	light.Brightness = brightness
	light.Shadows = shadows == true
	light.Parent = part
end

type Air = {
	texture: string?,
	colour: { string },
	size: { number },
	see: { number }, -- transparency at birth, in the middle and at the end
	rate: number,
	life: { number },
	speed: { number },
	way: Vector3?,
	spread: number,
	glow: number,
	spin: number?,
	drag: number?,
}

-- A picture inside Roblox that its documentation does not list. If the mist shows hard squares, give
-- your own soft smoke picture here (the guide devflow-vfx draws one).
local SMOKE = "rbxasset://textures/particles/smoke_main.dds"

local AIRS: { [string]: Air } = {
	bubbles = { colour = { "#d8fbff", "#8fe6ff" }, size = { 0.2, 0.5 }, see = { 1, 0.35, 1 }, rate = 14, life = { 5, 9 }, speed = { 2, 4 }, spread = 14, glow = 0.4 },
	motes = { colour = { "#fff4d0", "#ffe6a0" }, size = { 0.1, 0.16 }, see = { 1, 0.3, 1 }, rate = 18, life = { 6, 11 }, speed = { 0.2, 0.8 }, spread = 180, glow = 0.7 },
	fireflies = { colour = { "#e8ff9a", "#9dff6a" }, size = { 0.2, 0.28 }, see = { 1, 0, 1 }, rate = 7, life = { 4, 8 }, speed = { 0.5, 1.6 }, spread = 180, glow = 1 },
	embers = { colour = { "#ffd27a", "#ff4a14" }, size = { 0.24, 0.05 }, see = { 0, 0.1, 1 }, rate = 26, life = { 2, 5 }, speed = { 3, 8 }, spread = 26, glow = 1, drag = 0.6 },
	mist = { texture = SMOKE, colour = { "#c9d6e6", "#c9d6e6" }, size = { 9, 16 }, see = { 1, 0.86, 1 }, rate = 3, life = { 9, 15 }, speed = { 0.4, 1.4 }, spread = 90, glow = 0, spin = 6 },
	leaves = { colour = { "#ffc9dc", "#f58fb4" }, size = { 0.28, 0.24 }, see = { 0, 0, 1 }, rate = 6, life = { 6, 10 }, speed = { 1, 2.4 }, way = Vector3.new(0.6, -0.9, 0.2), spread = 40, glow = 0, spin = 90 },
	rain = { colour = { "#b9d8ff", "#b9d8ff" }, size = { 0.08, 0.08 }, see = { 0.5, 0.5, 0.7 }, rate = 220, life = { 0.8, 1.2 }, speed = { 60, 70 }, way = Vector3.new(0.05, -1, 0), spread = 2, glow = 0.3 },
}

export type AirOptions = { name: string?, rate: number?, colour: Color3?, scale: number? }

-- An unseen box that fills with particles: bubbles, motes, fireflies, embers, mist, leaves, rain.
function Core.air(parent: Instance, at: CFrame, size: Vector3, preset: string, options: AirOptions?): Part
	local o: AirOptions = options or {}
	local a = AIRS[preset] or AIRS.motes
	local part = Instance.new("Part")
	part.Name = o.name or `Air_{preset}`
	part.Anchored = true
	part.CanCollide = false
	part.CanTouch = false
	part.CanQuery = false
	part.CastShadow = false
	part.Transparency = 1
	part.Size = size
	part.CFrame = at

	local first = o.colour or Color3.fromHex(a.colour[1])
	local last = o.colour or Color3.fromHex(a.colour[2])
	local scale = o.scale or 1
	local emitter = Instance.new("ParticleEmitter")
	if a.texture then
		emitter.Texture = a.texture
	end
	emitter.Color = ColorSequence.new(first, last)
	emitter.Size = NumberSequence.new(a.size[1] * scale, a.size[2] * scale)
	emitter.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, a.see[1]),
		NumberSequenceKeypoint.new(0.3, a.see[2]),
		NumberSequenceKeypoint.new(1, a.see[3]),
	})
	emitter.Rate = o.rate or a.rate
	emitter.Lifetime = NumberRange.new(a.life[1], a.life[2])
	emitter.Speed = NumberRange.new(a.speed[1], a.speed[2])
	emitter.SpreadAngle = Vector2.new(a.spread, a.spread)
	emitter.LightEmission = a.glow
	emitter.LightInfluence = 1 - a.glow
	emitter.RotSpeed = NumberRange.new(-(a.spin or 0), a.spin or 0)
	emitter.Drag = a.drag or 0
	emitter.EmissionDirection = if a.way and a.way.Y < 0 then Enum.NormalId.Bottom else Enum.NormalId.Top
	emitter.Shape = Enum.ParticleEmitterShape.Box
	emitter.ShapeStyle = Enum.ParticleEmitterShapeStyle.Volume
	emitter.Parent = part
	part.Parent = parent
	return part
end
export type Light = {
	clock: number, -- hours
	latitude: number?, -- under 23.5 the sun leans to -Z, where the front of every piece looks
	brightness: number,
	exposure: number?,
	ambient: string,
	outdoor: string,
	top: string?, -- ColorShift_Top
	bottom: string?, -- ColorShift_Bottom
	softness: number?,
	air: { density: number, offset: number, colour: string, decay: string, glare: number, haze: number },
	bloom: { intensity: number, size: number, threshold: number },
	grade: { brightness: number, contrast: number, saturation: number, tint: string },
	rays: { intensity: number, spread: number }?,
	clouds: { cover: number, density: number, colour: string }?,
}

-- Filled by Styles.luau: one light for each style and a few for times of the day.
Core.lights = {} :: { [string]: Light }

-- The effect of this class that WorldKit made before, or a new one: calling twice adds nothing.
local function effect(class: string): any
	local name = `WorldKit{class}`
	local found = Lighting:FindFirstChild(name)
	if found == nil then
		found = Instance.new(class :: any)
		found.Name = name
		found.Parent = Lighting
	end
	return found
end

-- Sets Lighting, Atmosphere, clouds and the post effects from a preset's name or from numbers.
-- `changes` replaces single values: kit.light("modern-studs", { clock = 17.2 }).
function Core.light(preset: string | Light, changes: Options?)
	local base = if typeof(preset) == "string" then Core.lights[preset] else preset :: Light
	if base == nil then
		error(`WorldKit has no light called {preset}`, 2)
	end
	local p: Light = table.clone(base)
	for key, value in changes or {} :: Options do
		(p :: any)[key] = value
	end
	Lighting.ClockTime = p.clock
	Lighting.GeographicLatitude = p.latitude or 0
	Lighting.Brightness = p.brightness
	Lighting.ExposureCompensation = p.exposure or 0
	Lighting.Ambient = Color3.fromHex(p.ambient)
	Lighting.OutdoorAmbient = Color3.fromHex(p.outdoor)
	Lighting.ColorShift_Top = Color3.fromHex(p.top or "#000000")
	Lighting.ColorShift_Bottom = Color3.fromHex(p.bottom or "#000000")
	Lighting.GlobalShadows = true
	Lighting.ShadowSoftness = p.softness or 0.2
	Lighting.EnvironmentDiffuseScale = 0.6
	Lighting.EnvironmentSpecularScale = 0.6

	-- Lighting holds one Atmosphere: take the one that is there.
	local air = Lighting:FindFirstChildOfClass("Atmosphere") or Instance.new("Atmosphere")
	air.Density = p.air.density
	air.Offset = p.air.offset
	air.Color = Color3.fromHex(p.air.colour)
	air.Decay = Color3.fromHex(p.air.decay)
	air.Glare = p.air.glare
	air.Haze = p.air.haze
	air.Parent = Lighting

	local terrain = workspace:FindFirstChild("Terrain")
	if terrain then
		local clouds: any = terrain:FindFirstChildOfClass("Clouds")
		if p.clouds and clouds == nil then
			clouds = Instance.new("Clouds")
			clouds.Parent = terrain
		end
		if clouds then
			clouds.Enabled = p.clouds ~= nil
			if p.clouds then
				clouds.Cover = p.clouds.cover
				clouds.Density = p.clouds.density
				clouds.Color = Color3.fromHex(p.clouds.colour)
			end
		end
	end

	local bloom: BloomEffect = effect("BloomEffect")
	bloom.Intensity = p.bloom.intensity
	bloom.Size = p.bloom.size
	bloom.Threshold = p.bloom.threshold

	local grade: ColorCorrectionEffect = effect("ColorCorrectionEffect")
	grade.Brightness = p.grade.brightness
	grade.Contrast = p.grade.contrast
	grade.Saturation = p.grade.saturation
	grade.TintColor = Color3.fromHex(p.grade.tint)

	local rays: SunRaysEffect = effect("SunRaysEffect")
	rays.Enabled = p.rays ~= nil
	if p.rays then
		rays.Intensity = p.rays.intensity
		rays.Spread = p.rays.spread
	end
end

return Core
