--!strict
-- Moods of light for any map: fifteen looks, soft changes between them, zones, a day that
-- passes, lamps that live, flashes. Values are the same shape as WorldKit's lights, so
-- `WorldKit.light(Light.moods["storm"])` works too.
--
-- set() is for Studio (the look is saved with the place) or the server. blend, zones, day and
-- flash change what ONE player sees: call them from a LocalScript, never from the server.
local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

export type Mood = {
	clock: number, latitude: number?, brightness: number, exposure: number?, ambient: string, outdoor: string,
	top: string?, bottom: string?, softness: number?, diffuse: number?, specular: number?,
	air: { density: number, offset: number, colour: string, decay: string, glare: number, haze: number },
	bloom: { intensity: number, size: number, threshold: number },
	grade: { brightness: number, contrast: number, saturation: number, tint: string },
	rays: { intensity: number, spread: number }?,
	clouds: { cover: number, density: number, colour: string }?,
	focus: { far: number, distance: number, radius: number }?, -- blurs what is far
	sky: { stars: number, sun: number, moon: number }?,
	lamp: string?, -- the colour lamps should have in this mood
}

local Light = {}

-- Judge every mood on a grey wall, a face and the path: all three must be readable.
local MOODS: { [string]: Mood } = {
	["golden-hour"] = {
		clock = 17.2, latitude = 34, brightness = 3.6, exposure = -0.05, ambient = "#4a4468", outdoor = "#7c6484", top = "#6a3a08", softness = 0.2,
		air = { density = 0.32, offset = 0.1, colour = "#ffc27c", decay = "#8c6a94", glare = 0.6, haze = 1.7 },
		bloom = { intensity = 0.5, size = 30, threshold = 1.2 }, grade = { brightness = 0, contrast = 0.16, saturation = 0.16, tint = "#ffe8cc" },
		rays = { intensity = 0.15, spread = 0.75 }, clouds = { cover = 0.48, density = 0.5, colour = "#ffe0c4" }, lamp = "#ffc27a",
	},
	["clear-day"] = {
		clock = 14.9, latitude = 16, brightness = 3, exposure = 0, ambient = "#6c7ca4", outdoor = "#8094bc", softness = 0.12,
		air = { density = 0.2, offset = 0.25, colour = "#c4e4ff", decay = "#8cb8f0", glare = 0, haze = 0.5 },
		bloom = { intensity = 0.25, size = 22, threshold = 1.7 }, grade = { brightness = 0.01, contrast = 0.1, saturation = 0.18, tint = "#ffffff" },
		clouds = { cover = 0.52, density = 0.65, colour = "#ffffff" }, lamp = "#fff2d8",
	},
	["overcast"] = {
		clock = 12.4, latitude = -30, brightness = 0.9, exposure = 0.05, ambient = "#78828e", outdoor = "#909ca8", softness = 0.9, diffuse = 1,
		air = { density = 0.36, offset = 0.05, colour = "#c8d0d6", decay = "#8c969e", glare = 0, haze = 2 },
		bloom = { intensity = 0.2, size = 24, threshold = 1.7 }, grade = { brightness = 0, contrast = 0.1, saturation = -0.1, tint = "#f4f8fa" },
		clouds = { cover = 0.92, density = 0.7, colour = "#c4ccd2" }, lamp = "#ffe2b8",
	},
	["misty-dawn"] = {
		clock = 6.9, latitude = 38, brightness = 2.8, exposure = 0, ambient = "#4c6088", outdoor = "#6c84ac", top = "#5a3418", softness = 0.4,
		air = { density = 0.46, offset = 0.02, colour = "#c4d2e4", decay = "#7488b4", glare = 0.35, haze = 2.4 },
		bloom = { intensity = 0.5, size = 34, threshold = 1.2 }, grade = { brightness = 0.01, contrast = 0.08, saturation = 0, tint = "#f4f8ff" },
		rays = { intensity = 0.12, spread = 0.9 }, clouds = { cover = 0.4, density = 0.4, colour = "#ffe4d8" }, lamp = "#ffcf94",
	},
	["violet-dusk"] = {
		clock = 17.6, latitude = 40, brightness = 2.8, exposure = 0.1, ambient = "#483c80", outdoor = "#66549c", top = "#7a3040", bottom = "#241c50", softness = 0.3,
		air = { density = 0.32, offset = 0.05, colour = "#c490cc", decay = "#5a4ca4", glare = 0.3, haze = 1.9 },
		bloom = { intensity = 0.8, size = 34, threshold = 1.05 }, grade = { brightness = 0, contrast = 0.14, saturation = 0.12, tint = "#fbeeff" },
		clouds = { cover = 0.5, density = 0.5, colour = "#e8a4c8" }, sky = { stars = 1500, sun = 24, moon = 14 }, lamp = "#ffb35c",
	},
	["moonlight"] = {
		clock = 23.2, latitude = 20, brightness = 2, exposure = 0.15, ambient = "#2c3c64", outdoor = "#465c90", top = "#202c44", softness = 0.25,
		air = { density = 0.32, offset = 0, colour = "#5c78a8", decay = "#24304c", glare = 0, haze = 1.5 },
		bloom = { intensity = 0.8, size = 34, threshold = 1.05 }, grade = { brightness = 0, contrast = 0.14, saturation = 0.02, tint = "#eaf1ff" },
		clouds = { cover = 0.35, density = 0.4, colour = "#6478a0" }, sky = { stars = 4000, sun = 21, moon = 18 }, lamp = "#ffb964",
	},
	["neon-night"] = {
		clock = 0, latitude = -10, brightness = 1.2, exposure = 0.4, ambient = "#2c2658", outdoor = "#443c84", top = "#1c1840", softness = 0.3, specular = 1,
		air = { density = 0.38, offset = 0, colour = "#54409c", decay = "#1c1848", glare = 0, haze = 2 },
		bloom = { intensity = 1, size = 40, threshold = 0.95 }, grade = { brightness = 0, contrast = 0.18, saturation = 0.2, tint = "#f4eaff" },
		clouds = { cover = 0.5, density = 0.5, colour = "#5c3c88" }, lamp = "#3ce0ff",
	},
	["storm"] = {
		clock = 15.4, latitude = -26, brightness = 0.7, exposure = 0.1, ambient = "#445260", outdoor = "#5c6c7c", bottom = "#141c26", softness = 0.8,
		air = { density = 0.46, offset = 0, colour = "#70808e", decay = "#34404c", glare = 0, haze = 2.6 },
		bloom = { intensity = 0.5, size = 32, threshold = 1.2 }, grade = { brightness = -0.01, contrast = 0.2, saturation = -0.16, tint = "#e8f2fa" },
		clouds = { cover = 1, density = 0.95, colour = "#4c5862" }, lamp = "#ffd69a",
	},
	["dread"] = {
		clock = 22.6, latitude = 20, brightness = 1.8, exposure = 0.25, ambient = "#304040", outdoor = "#485c58", top = "#243430", softness = 0.6,
		air = { density = 0.56, offset = 0, colour = "#64786c", decay = "#26322c", glare = 0, haze = 3 },
		bloom = { intensity = 0.6, size = 34, threshold = 1.05 }, grade = { brightness = 0, contrast = 0.2, saturation = -0.3, tint = "#e4f0e6" },
		clouds = { cover = 0.9, density = 0.8, colour = "#36423c" }, sky = { stars = 0, sun = 21, moon = 9 }, lamp = "#ffab4c",
	},
	["torchlight"] = {
		clock = 0, latitude = 0, brightness = 0, exposure = 0.6, ambient = "#443c60", outdoor = "#50466c", softness = 0.3, diffuse = 0.2,
		air = { density = 0.3, offset = 0, colour = "#3c3450", decay = "#100c18", glare = 0, haze = 1.2 },
		bloom = { intensity = 1, size = 34, threshold = 0.95 }, grade = { brightness = 0, contrast = 0.18, saturation = 0.1, tint = "#fff0e0" },
		sky = { stars = 0, sun = 0, moon = 0 }, lamp = "#ff9440",
	},
	["ember"] = {
		clock = 17.3, latitude = 36, brightness = 2.6, exposure = 0.15, ambient = "#4c3c50", outdoor = "#685464", top = "#7a3010", bottom = "#3c1810", softness = 0.35,
		air = { density = 0.36, offset = 0, colour = "#b4644c", decay = "#4c2838", glare = 0.3, haze = 2.4 },
		bloom = { intensity = 0.9, size = 36, threshold = 1 }, grade = { brightness = 0, contrast = 0.2, saturation = 0.1, tint = "#fff0e4" },
		clouds = { cover = 0.8, density = 0.8, colour = "#5c4040" }, lamp = "#ff7a2c",
	},
	["deep-water"] = {
		clock = 12.8, latitude = -8, brightness = 1.7, exposure = 0, ambient = "#1c3c68", outdoor = "#34709c", top = "#1c4848", bottom = "#103460", softness = 0.5,
		air = { density = 0.5, offset = 0.02, colour = "#2c86ac", decay = "#0c2c58", glare = 0, haze = 2.8 },
		bloom = { intensity = 0.8, size = 38, threshold = 1.05 }, grade = { brightness = 0.01, contrast = 0.14, saturation = 0.1, tint = "#dcf8ff" },
		rays = { intensity = 0.2, spread = 1 }, sky = { stars = 0, sun = 40, moon = 0 }, focus = { far = 0.35, distance = 40, radius = 60 }, lamp = "#7cf4e0",
	},
	["toxic"] = {
		clock = 17.7, latitude = 36, brightness = 2.2, exposure = 0.15, ambient = "#3c4a58", outdoor = "#54686c", top = "#3c5010", bottom = "#1c2418", softness = 0.5,
		air = { density = 0.48, offset = 0, colour = "#7c9c54", decay = "#2c3c34", glare = 0, haze = 2.6 },
		bloom = { intensity = 0.9, size = 36, threshold = 1 }, grade = { brightness = 0, contrast = 0.16, saturation = 0.04, tint = "#f8ffec" },
		clouds = { cover = 0.8, density = 0.7, colour = "#5c7440" }, lamp = "#b4ff3c",
	},
	["dream"] = {
		clock = 7.4, latitude = 36, brightness = 2.6, exposure = -0.05, ambient = "#8c80c0", outdoor = "#a094d0", top = "#402430", softness = 0.6,
		air = { density = 0.32, offset = 0.12, colour = "#fcd4ec", decay = "#b0a4f0", glare = 0.25, haze = 1.6 },
		bloom = { intensity = 0.8, size = 44, threshold = 1.15 }, grade = { brightness = 0.02, contrast = 0.02, saturation = 0.1, tint = "#fff2fc" },
		rays = { intensity = 0.08, spread = 1 }, clouds = { cover = 0.6, density = 0.8, colour = "#ffe0f0" }, focus = { far = 0.2, distance = 50, radius = 70 }, lamp = "#ffd8f4",
	},
	["anime-sky"] = {
		clock = 15.6, latitude = 12, brightness = 3.3, exposure = -0.05, ambient = "#5668a8", outdoor = "#7488c8", top = "#2c2008", softness = 0.04,
		air = { density = 0.22, offset = 0.2, colour = "#b0d8ff", decay = "#649cf4", glare = 0.15, haze = 0.7 },
		bloom = { intensity = 0.45, size = 34, threshold = 1.35 }, grade = { brightness = 0, contrast = 0.16, saturation = 0.24, tint = "#fffcf6" },
		rays = { intensity = 0.08, spread = 0.8 }, clouds = { cover = 0.62, density = 1, colour = "#ffffff" }, lamp = "#fff0c8",
	},
}
Light.moods = MOODS

-- Setting a mood ---------------------------------------------------------------------------

-- One effect of each class, named LightKit...: calling again changes it, never adds another.
local function effect(class: string): any
	local name = `LightKit{class}`
	local found = Lighting:FindFirstChild(name)
	if found == nil then
		found = Instance.new(class :: any)
		found.Name = name
		found.Parent = Lighting
	end
	return found
end

local function only(class: string, parent: Instance): any
	local found = parent:FindFirstChildOfClass(class :: any)
	if found == nil then
		found = Instance.new(class :: any)
		found.Parent = parent
	end
	return found
end

-- Every value of a mood, as (thing, property, value): what set writes and blend moves.
local function values(mood: Mood): { { any } }
	local hex = Color3.fromHex
	local air = only("Atmosphere", Lighting)
	local bloom, grade, rays = effect("BloomEffect"), effect("ColorCorrectionEffect"), effect("SunRaysEffect")
	local focus = effect("DepthOfFieldEffect")
	local ray = mood.rays or { intensity = 0, spread = 1 }
	local far = mood.focus or { far = 0, distance = 60, radius = 80 }
	focus.NearIntensity = 0
	local out: { { any } } = {
		{ Lighting, "ClockTime", mood.clock },
		{ Lighting, "GeographicLatitude", mood.latitude or 0 },
		{ Lighting, "Brightness", mood.brightness },
		{ Lighting, "ExposureCompensation", mood.exposure or 0 },
		{ Lighting, "Ambient", hex(mood.ambient) },
		{ Lighting, "OutdoorAmbient", hex(mood.outdoor) },
		{ Lighting, "ColorShift_Top", hex(mood.top or "#000000") },
		{ Lighting, "ColorShift_Bottom", hex(mood.bottom or "#000000") },
		{ Lighting, "ShadowSoftness", mood.softness or 0.2 },
		{ Lighting, "EnvironmentDiffuseScale", mood.diffuse or 0.6 },
		{ Lighting, "EnvironmentSpecularScale", mood.specular or 0.6 },
		{ air, "Density", mood.air.density },
		{ air, "Offset", mood.air.offset },
		{ air, "Color", hex(mood.air.colour) },
		{ air, "Decay", hex(mood.air.decay) },
		{ air, "Glare", mood.air.glare },
		{ air, "Haze", mood.air.haze },
		{ bloom, "Intensity", mood.bloom.intensity },
		{ bloom, "Size", mood.bloom.size },
		{ bloom, "Threshold", mood.bloom.threshold },
		{ grade, "Brightness", mood.grade.brightness },
		{ grade, "Contrast", mood.grade.contrast },
		{ grade, "Saturation", mood.grade.saturation },
		{ grade, "TintColor", hex(mood.grade.tint) },
		{ rays, "Intensity", ray.intensity },
		{ rays, "Spread", ray.spread },
		{ focus, "FarIntensity", far.far },
		{ focus, "FocusDistance", far.distance },
		{ focus, "InFocusRadius", far.radius },
	}
	local terrain = workspace:FindFirstChildOfClass("Terrain")
	if terrain then
		local cloud = mood.clouds or { cover = 0, density = 0, colour = "#ffffff" }
		local clouds = only("Clouds", terrain)
		table.insert(out, { clouds, "Cover", cloud.cover })
		table.insert(out, { clouds, "Density", cloud.density })
		table.insert(out, { clouds, "Color", hex(cloud.colour) })
	end
	return out
end

-- Values that cannot move softly. A Sky the game has already keeps its pictures.
local function rest(mood: Mood)
	Lighting.GlobalShadows = true
	local sky = mood.sky or { stars = 3000, sun = 21, moon = 11 }
	local there = only("Sky", Lighting)
	there.StarCount, there.SunAngularSize, there.MoonAngularSize = sky.stars, sky.sun, sky.moon
	there.CelestialBodiesShown = sky.stars + sky.sun + sky.moon > 0
end

-- The mood of this name with single values replaced; tables are merged:
-- Light.mood("storm", { exposure = 0.5, air = { haze = 3 } })
function Light.mood(name: string | Mood, changes: { [string]: any }?): Mood
	local base: any = if type(name) == "string" then MOODS[name] else name
	if base == nil then
		error(`LightKit has no mood called {name}`, 2)
	end
	local out = table.clone(base)
	for key, value in changes or {} do
		if type(value) == "table" and type(out[key]) == "table" then
			local inner = table.clone(out[key])
			for k, v in value do
				inner[k] = v
			end
			out[key] = inner
		else
			out[key] = value
		end
	end
	return out
end

-- Puts the mood on the place at once.
function Light.set(name: string | Mood, changes: { [string]: any }?)
	local mood = Light.mood(name, changes)
	rest(mood)
	for _, v in values(mood) do
		v[1][v[2]] = v[3]
	end
end

local moving: { Tween } = {}

-- The player's light becomes another mood in some seconds. The clock takes the short way
-- round midnight. A new blend takes over from where the last one is.
function Light.blend(name: string | Mood, seconds: number?, changes: { [string]: any }?)
	local mood = Light.mood(name, changes)
	for _, tween in moving do
		tween:Cancel()
	end
	table.clear(moving)
	local info = TweenInfo.new(seconds or 3, Enum.EasingStyle.Sine, Enum.EasingDirection.InOut)
	for _, v in values(mood) do
		local thing, property, value = v[1], v[2], v[3]
		if property == "ClockTime" and math.abs(value - thing.ClockTime) > 12 then
			-- Over midnight a tween would run the whole day backwards: change it in the dark.
			thing.ClockTime = value
			continue
		end
		local tween = TweenService:Create(thing, info, { [property] = value })
		table.insert(moving, tween)
		tween:Play()
	end
	rest(mood)
end

-- Where the player is, decides ---------------------------------------------------------------

export type Zone = { box: BasePart, mood: string, seconds: number?, changes: { [string]: any }? }

-- Each zone is an invisible anchored part (CanCollide, CanQuery, CanTouch off). The first one
-- that holds the camera wins, outside all of them it is `outside`. Gives a function that ends it.
function Light.zones(zones: { Zone }, outside: string, seconds: number?): () -> ()
	local now: any, waited = nil, 0
	local link = RunService.Heartbeat:Connect(function(dt)
		waited += dt
		if waited < 0.25 then
			return
		end
		waited = 0
		local at = workspace.CurrentCamera.CFrame.Position
		local found: Zone? = nil
		for _, zone in zones do
			local p, half = zone.box.CFrame:PointToObjectSpace(at), zone.box.Size / 2
			if math.abs(p.X) <= half.X and math.abs(p.Y) <= half.Y and math.abs(p.Z) <= half.Z then
				found = zone
				break
			end
		end
		local key: any = found or outside
		if key ~= now then
			now = key
			if found then
				Light.blend(found.mood, found.seconds or seconds or 2, found.changes)
			else
				Light.blend(outside, seconds or 2)
			end
		end
	end)
	return function()
		link:Disconnect()
	end
end

-- A day that passes -------------------------------------------------------------------------

local DAY = {
	{ 5.4, "moonlight" }, { 6.6, "misty-dawn" }, { 9, "clear-day" }, { 15.5, "clear-day" },
	{ 17.2, "golden-hour" }, { 18.3, "violet-dusk" }, { 20.5, "moonlight" },
}

-- The whole day in `minutes`, the same for every player without any message: it follows the
-- server's clock. `stops` are { hour, mood } from early to late. Gives a function that ends it.
function Light.day(minutes: number, stops: { { any } }?): () -> ()
	local list = stops or DAY
	local waited = 1
	local link = RunService.Heartbeat:Connect(function(dt)
		waited += dt
		if waited < 0.1 then
			return
		end
		waited = 0
		local hour = (workspace:GetServerTimeNow() / (minutes * 60) % 1) * 24
		local before, after = list[#list], list[1]
		for i, stop in list do
			if hour >= stop[1] then
				before, after = stop, list[i % #list + 1]
			end
		end
		local long = (after[1] - before[1]) % 24
		local t = if long == 0 then 0 else ((hour - before[1]) % 24) / long
		t = t * t * (3 - 2 * t)
		local from, to = values(Light.mood(before[2])), values(Light.mood(after[2]))
		for i, v in from do
			local a, b = v[3], to[i][3]
			if v[2] == "ClockTime" then
				Lighting.ClockTime = hour
			elseif type(a) == "number" then
				v[1][v[2]] = a + (b - a) * t
			else
				v[1][v[2]] = a:Lerp(b, t)
			end
		end
	end)
	rest(Light.mood("moonlight"))
	return function()
		link:Disconnect()
	end
end

-- Lamps ---------------------------------------------------------------------------------------

-- kind: class, brightness, range, angle, shadows, how much it flickers
local LAMPS: { [string]: { any } } = {
	torch = { "PointLight", 2.2, 22, nil, true, 0.35 },
	campfire = { "PointLight", 2.8, 30, nil, true, 0.45 },
	lantern = { "PointLight", 1.6, 18, nil, false, 0.08 },
	neon = { "PointLight", 1.8, 16, nil, false, 0 },
	broken = { "PointLight", 2, 20, nil, true, 1 }, -- goes out for moments
	street = { "SpotLight", 3, 36, 100, true, 0 },
	stage = { "SpotLight", 5, 60, 40, true, 0 },
	window = { "SurfaceLight", 1.6, 18, 110, false, 0 },
	screen = { "SurfaceLight", 1.4, 14, 120, false, 0.12 },
}
local living: { { light: any, strength: number, how: number, seed: number } } = {}
local beating: RBXScriptConnection? = nil

-- A light on a part or attachment. Options: colour, brightness, range, angle, face, shadows.
-- Shadows cost most: keep them for the few lamps a player walks past.
function Light.lamp(parent: Instance, kind: string, options: { [string]: any }?): any
	local known, o = LAMPS[kind], options or {}
	if known == nil then
		error(`LightKit has no lamp called {kind}`, 2)
	end
	local light: any = Instance.new(known[1])
	light.Name = `Lamp_{kind}`
	light.Color = Color3.fromHex(o.colour or "#ffb35c")
	light.Brightness = o.brightness or known[2]
	light.Range = o.range or known[3]
	if known[4] then
		light.Angle = o.angle or known[4]
		light.Face = o.face or (if kind == "street" or kind == "stage" then Enum.NormalId.Bottom else Enum.NormalId.Front)
	end
	light.Shadows = if o.shadows ~= nil then o.shadows else known[5]
	light:SetAttribute("Flicker", known[6])
	light.Parent = parent
	return light
end

-- On the client: every lamp under `root` with a Flicker attribute lives; far ones rest.
function Light.live(root: Instance): () -> ()
	for i, light: any in root:GetDescendants() do
		local how = light:GetAttribute("Flicker")
		if light:IsA("Light") and how and how > 0 then
			table.insert(living, { light = light, strength = light.Brightness, how = how, seed = i * 7.31 })
		end
	end
	if beating == nil then
		beating = RunService.Heartbeat:Connect(function()
			local now, eye = os.clock(), workspace.CurrentCamera.CFrame.Position
			for _, l in living do
				local holder: any = l.light.Parent
				local at = if holder == nil then nil elseif holder:IsA("Attachment") then holder.WorldPosition elseif holder:IsA("BasePart") then holder.Position else nil
				if at and (at - eye).Magnitude < 120 then
					local wave = math.noise(now * 6, l.seed) + 0.5 * math.noise(now * 17, l.seed)
					local value = if l.how >= 1 then (if math.noise(now * 3, l.seed) > 0.12 then 0.06 else 1) else 1 + wave * l.how
					l.light.Brightness = l.strength * math.max(0, value)
				end
			end
		end)
	end
	return function()
		if beating then
			beating:Disconnect()
			beating = nil
		end
		for _, l in living do
			l.light.Brightness = l.strength
		end
		table.clear(living)
	end
end

-- Moments --------------------------------------------------------------------------------------

-- The whole picture jumps to a colour and comes back: an explosion, a hit, a rare find.
-- Keep it to strength 0.6 and never several in a second: flicker can hurt people.
function Light.flash(colour: string?, strength: number?, seconds: number?)
	local grade: any = Instance.new("ColorCorrectionEffect")
	grade.Name = "LightKitFlash"
	grade.TintColor = Color3.fromHex(colour or "#ffffff")
	grade.Brightness = math.min(strength or 0.4, 0.6)
	grade.Parent = Lighting
	local time = seconds or 0.45
	local info = TweenInfo.new(time, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
	TweenService:Create(grade, info, { Brightness = 0, TintColor = Color3.new(1, 1, 1) }):Play()
	task.delay(time + 0.1, function()
		grade:Destroy()
	end)
end

-- What usually spoils the light of a place: lines to fix, or an empty list.
function Light.check(): { string }
	local found, count, shadows = {}, {}, 0
	for _, thing in Lighting:GetChildren() do
		if thing:IsA("PostEffect") and (thing :: any).Enabled then
			count[thing.ClassName] = (count[thing.ClassName] or 0) + 1
		end
	end
	for class, n in count do
		if n > 1 then
			table.insert(found, `{n} {class} add up in Lighting: keep one`)
		end
	end
	if Lighting:FindFirstChildOfClass("Atmosphere") == nil then
		table.insert(found, "no Atmosphere: far things do not fade, the map looks flat")
	end
	local dark = Lighting.OutdoorAmbient
	if Lighting.Brightness * 0.3 + math.max(dark.R, dark.G, dark.B) + Lighting.ExposureCompensation * 0.3 < 0.35 then
		table.insert(found, "away from the lamps nothing is readable: raise OutdoorAmbient or exposure")
	end
	for _, thing: any in workspace:GetDescendants() do
		if thing:IsA("Light") and thing.Enabled and thing.Shadows then
			shadows += 1
		end
	end
	if shadows > 24 then
		table.insert(found, `{shadows} lamps cast shadows: keep them on the 24 nearest to the paths`)
	end
	return found
end

return Light
