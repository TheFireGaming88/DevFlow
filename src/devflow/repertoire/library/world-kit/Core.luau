--!strict
-- Core: what every builder of WorldKit stands on. A pen (one model, one row of random numbers,
-- a budget), blocks, ramps of tints, curves, light presets and air (particles).

local Lighting = game:GetService("Lighting")

local Core = {}

export type Ramp = { Color3 }

-- solid: carries players and casts a shadow. shape: casts a shadow. detail: neither; it is
-- also what a piece leaves out once its budget is used up.
export type Kind = "solid" | "shape" | "detail"

export type Pen = {
	model: Model,
	random: Random,
	budget: number,
	count: number,
}

export type Common = {
	name: string?,
	seed: number?,
	budget: number?, -- parts; the large forms are always built, details stop here
}

local SMOOTH = Enum.Material.SmoothPlastic
local NEON = Enum.Material.Neon

-- Pens and blocks --------------------------------------------------------------------------

function Core.open(name: string, options: Common, budget: number): Pen
	local model = Instance.new("Model")
	model.Name = options.name or name
	return {
		model = model,
		random = Random.new(options.seed or 1),
		budget = options.budget or budget,
		count = 0,
	}
end

-- The model gets its parent last: the engine then takes all parts in at once.
function Core.close(pen: Pen, parent: Instance, at: CFrame): Model
	pen.model.WorldPivot = at
	pen.model:SetAttribute("Parts", pen.count)
	pen.model.Parent = parent
	return pen.model
end

function Core.block(
	pen: Pen,
	kind: Kind,
	size: Vector3,
	frame: CFrame,
	colour: Color3,
	material: Enum.Material?,
	transparency: number?
): Part?
	if kind == "detail" and pen.count >= pen.budget then
		return nil
	end
	local part = Instance.new("Part")
	part.Anchored = true
	part.CanTouch = false
	part.CanCollide = kind == "solid"
	part.CanQuery = kind == "solid"
	part.CastShadow = kind ~= "detail" and material ~= NEON
	part.Material = material or SMOOTH
	part.Color = colour
	part.Transparency = transparency or 0
	part.Size = size
	part.CFrame = frame
	part.Parent = pen.model
	pen.count += 1
	return part
end

function Core.between(pen: Pen, low: number, high: number): number
	return pen.random:NextNumber(low, high)
end

function Core.chance(pen: Pen, share: number): boolean
	return pen.random:NextNumber() < share
end

-- A small turn in every direction, in degrees: nothing built by hand stands quite straight.
function Core.loose(pen: Pen, degrees: number): CFrame
	local d = math.rad(degrees)
	local r = pen.random
	return CFrame.Angles(r:NextNumber(-d, d), r:NextNumber(-d, d), r:NextNumber(-d, d))
end

function Core.anyTurn(pen: Pen): CFrame
	local r = pen.random
	return CFrame.Angles(r:NextNumber(0, 6.28), r:NextNumber(0, 6.28), r:NextNumber(0, 6.28))
end

function Core.turn(x: number, y: number, z: number): CFrame
	return CFrame.Angles(math.rad(x), math.rad(y), math.rad(z))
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
		h = (h + (if i % 2 == 0 then 0.008 else -0.008)) % 1
		table.insert(ramp, Color3.fromHSV(h, s, math.clamp(v * (if i % 2 == 0 then 1.03 else 0.97), 0, 1)))
	end
	return ramp
end

-- A tint of the ramp: t 0 is the dark end, 1 the light one, spread how far it may stray.
function Core.tint(pen: Pen, ramp: Ramp, t: number, spread: number?): Color3
	local s = spread or 0.2
	local place = math.clamp(t + pen.random:NextNumber(-s, s), 0, 0.999)
	return ramp[math.floor(place * #ramp) + 1]
end

Core.ramps = {
	stone = Core.palette({ "#3b4048", "#6d7480", "#a3aab4" }, 6),
	sand = Core.palette({ "#a8875a", "#dcc08c" }, 5),
	soil = Core.palette({ "#3d2b20", "#6e4d35" }, 4),
	grass = Core.palette({ "#33522c", "#587f3a", "#8ca84c" }, 6),
	wood = Core.palette({ "#3a2417", "#6b4529", "#946640" }, 5),
	leaf = Core.palette({ "#1c4029", "#3a7034", "#7fa844" }, 6),
	basalt = Core.palette({ "#15141a", "#2c2a33", "#4a4651" }, 6),
	iron = Core.palette({ "#17181d", "#34363f" }, 4),
	plaster = Core.palette({ "#d8c8a8", "#f4e9d0" }, 4),
	warm = Core.palette({ "#ff9a3c", "#ffd98a" }, 4),
	lava = Core.palette({ "#ff3a0c", "#ff7a14", "#ffc23c" }, 5),
}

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

export type LimbOptions = {
	kind: Kind?,
	material: Enum.Material?,
	round: boolean?, -- two boxes for each piece, an eighth of a turn apart
	loose: number?, -- degrees
	dark: number?, -- the tint at the start and at the end, 0 to 1
	light: number?,
	flat: number?, -- depth against width, 1 by default
}

-- A row of boxes along the points, from one radius to another: trunks, roots, arms, ropes.
function Core.limb(
	pen: Pen,
	at: CFrame,
	points: { Vector3 },
	first: number,
	last: number,
	ramp: Ramp,
	options: LimbOptions?
)
	local o: LimbOptions = options or {}
	local count = #points - 1
	local dark, light = o.dark or 0.35, o.light or 0.65
	for i = 1, count do
		local t = (i - 0.5) / count
		local frame, long = Core.along(points[i], points[i + 1])
		local wide = 2 * (first + (last - first) * t)
		local size = Vector3.new(wide, long * 1.12 + wide * 0.18, wide * (o.flat or 1))
		local place = at * frame * Core.loose(pen, o.loose or 4)
		local tone = dark + (light - dark) * t
		Core.block(pen, o.kind or "shape", size, place, Core.tint(pen, ramp, tone, 0.14), o.material)
		if o.round then
			local inner = Vector3.new(size.X * 0.94, size.Y * 0.96, size.Z * 0.94)
			local turned = place * CFrame.Angles(0, math.pi / 4, 0)
			Core.block(pen, "shape", inner, turned, Core.tint(pen, ramp, tone, 0.14), o.material)
		end
	end
end

-- Lights and air ---------------------------------------------------------------------------

function Core.lamp(part: Part?, colour: Color3, range: number, brightness: number, shadows: boolean?)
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
	latitude: number?,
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
	focus: { distance: number, radius: number, near: number, far: number }?,
}

-- Written small on purpose: change a copy of one of these and give it to `light`.
Core.lights = {
	["block-ravine"] = {
		clock = 13, brightness = 1.6, exposure = 0.1, ambient = "#1c3a5e", outdoor = "#3f7f9c", top = "#7fe8f0", bottom = "#123a6a",
		air = { density = 0.42, offset = 0.05, colour = "#4fb6cf", decay = "#0c2c5a", glare = 0, haze = 2.2 },
		bloom = { intensity = 0.9, size = 36, threshold = 0.95 },
		grade = { brightness = 0.01, contrast = 0.16, saturation = 0.18, tint = "#e6fbff" },
		rays = { intensity = 0.12, spread = 0.9 },
		focus = { distance = 70, radius = 60, near = 0.1, far = 0.25 },
	},
	["floating-islands"] = {
		clock = 16.6, latitude = 30, brightness = 3, ambient = "#6a7a9c", outdoor = "#8fa6c8", top = "#ffe2b0", bottom = "#8a9ad0",
		air = { density = 0.32, offset = 0.2, colour = "#cfe4f7", decay = "#7f9fce", glare = 0.3, haze = 1.6 },
		bloom = { intensity = 0.45, size = 28, threshold = 1.1 },
		grade = { brightness = 0.02, contrast = 0.1, saturation = 0.14, tint = "#fff8ec" },
		rays = { intensity = 0.1, spread = 0.8 },
	},
	["ancient-ruins"] = {
		clock = 17.3, latitude = 24, brightness = 3.2, ambient = "#4c4a3e", outdoor = "#7c7a5c", top = "#ffca7a", bottom = "#5a6a4a",
		air = { density = 0.38, offset = 0.12, colour = "#e8cf98", decay = "#8a7440", glare = 0.6, haze = 2.1 },
		bloom = { intensity = 0.6, size = 32, threshold = 1.05 },
		grade = { brightness = 0, contrast = 0.14, saturation = 0.1, tint = "#fff0d2" },
		rays = { intensity = 0.22, spread = 0.75 },
		focus = { distance = 60, radius = 55, near = 0.15, far = 0.2 },
	},
	["neon-city"] = {
		clock = 0, brightness = 0.6, exposure = 0.2, ambient = "#2a2148", outdoor = "#2c2a55", top = "#5a6cff", bottom = "#b02a8a",
		air = { density = 0.36, offset = 0, colour = "#3a2a66", decay = "#120c2a", glare = 0, haze = 1.8 },
		bloom = { intensity = 1.1, size = 40, threshold = 0.9 },
		grade = { brightness = -0.01, contrast = 0.2, saturation = 0.22, tint = "#f0ecff" },
		focus = { distance = 55, radius = 45, near = 0.1, far = 0.3 },
	},
	["cute-village"] = {
		clock = 15.4, latitude = 32, brightness = 2.8, ambient = "#8a7f98", outdoor = "#a59cb8", top = "#ffe6c0", bottom = "#d9b8e0", softness = 0.35,
		air = { density = 0.28, offset = 0.25, colour = "#ffe4ea", decay = "#c7a8d8", glare = 0.2, haze = 1.3 },
		bloom = { intensity = 0.5, size = 30, threshold = 1.05 },
		grade = { brightness = 0.03, contrast = 0.05, saturation = 0.12, tint = "#fff6ee" },
		rays = { intensity = 0.06, spread = 0.7 },
	},
	["haunted-forest"] = {
		clock = 0.6, brightness = 1.1, ambient = "#1c2740", outdoor = "#2f4266", top = "#7fa4ff", bottom = "#16203c",
		air = { density = 0.48, offset = 0, colour = "#4a6690", decay = "#141c34", glare = 0, haze = 2.6 },
		bloom = { intensity = 0.8, size = 34, threshold = 0.95 },
		grade = { brightness = -0.02, contrast = 0.18, saturation = -0.08, tint = "#dfe8ff" },
		focus = { distance = 45, radius = 38, near = 0.2, far = 0.3 },
	},
	["volcanic-arena"] = {
		clock = 18.2, latitude = 20, brightness = 1.2, ambient = "#3a1f22", outdoor = "#54303a", top = "#ff9a5c", bottom = "#c8340c",
		air = { density = 0.4, offset = 0, colour = "#6a2c22", decay = "#1c0a0c", glare = 0.2, haze = 2.4 },
		bloom = { intensity = 1, size = 38, threshold = 0.92 },
		grade = { brightness = 0, contrast = 0.2, saturation = 0.12, tint = "#ffe9dc" },
	},
} :: { [string]: Light }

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

-- Sets Lighting, Atmosphere and the post effects from a preset's name or from numbers.
function Core.light(preset: string | Light)
	local p = if typeof(preset) == "string" then Core.lights[preset] else preset :: Light
	if p == nil then
		error(`WorldKit has no light called {preset}`, 2)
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
	Lighting.EnvironmentDiffuseScale = 0.35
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

	local focus: DepthOfFieldEffect = effect("DepthOfFieldEffect")
	focus.Enabled = p.focus ~= nil
	if p.focus then
		focus.FocusDistance = p.focus.distance
		focus.InFocusRadius = p.focus.radius
		focus.NearIntensity = p.focus.near
		focus.FarIntensity = p.focus.far
	end
end

return Core
