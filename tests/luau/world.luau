-- Builds one world of the kit and gives everything a picture needs back as JSON: parts, lights,
-- particles, the Lighting service. The input is the world's id; a second word is its style.
-- Give run.mjs a file with
--   script = setmetatable({}, { __index = function(self, key) return if key == "Parent" then self else key end }) require = need
-- then the modules of the kit, each after the ones it needs, the world, and this script last.
local words = string.split(input:gsub("%s+$", ""), " ")
local kit = need("WorldKit")
local terrain = Instance.new("Terrain")
terrain.Name = "Terrain"
terrain.Parent = workspace
local root = Instance.new("Folder")
root.Name = "World"
root.Parent = workspace
need(words[1])(kit, root, words[2])

local round = function(n) return string.format("%.3f", n):gsub("%.?0+$", "") end
local function row(...)
	local out = {}
	for _, n in { ... } do table.insert(out, (round(n))) end
	return "[" .. table.concat(out, ",") .. "]"
end
local function hex(c)
	local function byte(n) return math.clamp(math.floor(n * 255 + 0.5), 0, 255) end
	return string.format('"%02x%02x%02x"', byte(c.R), byte(c.G), byte(c.B))
end
local FACES = { RightSurface = 1, LeftSurface = 2, TopSurface = 4, BottomSurface = 8, BackSurface = 16, FrontSurface = 32 }
local FORMS = { WedgePart = 1, CornerWedgePart = 2 }
local SHAPES = { Cylinder = 3, Ball = 4 }

local parts, lights, air = {}, {}, {}
for _, item in root:GetDescendants() do
	if item:IsA("BasePart") then
		local f, p, s = item.CFrame, item.CFrame.Position, item.Size
		local x, y, z = f.XVector, f.YVector, f.ZVector
		local emitter = item:FindFirstChildOfClass("ParticleEmitter")
		for _, class in { "PointLight", "SpotLight" } do
			local light = item:FindFirstChildOfClass(class)
			if light then
				local way = if class == "SpotLight" then f.LookVector else y
				table.insert(lights, `\{"at":{row(p.X, p.Y, p.Z)},"colour":{hex(light.Color)},"range":{light.Range},"brightness":{light.Brightness},"way":{row(way.X, way.Y, way.Z)},"angle":{light.Angle or 0},"shadows":{light.Shadows == true}}`)
			end
		end
		if emitter then
			local first, last = emitter.Color.Keypoints[1].Value, emitter.Color.Keypoints[#emitter.Color.Keypoints].Value
			local sizes, clear = emitter.Size.Keypoints, 1
			for _, point in emitter.Transparency.Keypoints do clear = math.min(clear, point.Value) end
			table.insert(air, `\{"at":{row(p.X, p.Y, p.Z)},"size":{row(s.X, s.Y, s.Z)},"name":"{item.Name}","rate":{emitter.Rate},"life":{row(emitter.Lifetime.Min, emitter.Lifetime.Max)},"speed":{row(emitter.Speed.Min, emitter.Speed.Max)},"width":{row(sizes[1].Value, sizes[#sizes].Value)},"colours":[{hex(first)},{hex(last)}],"clear":{round(clear)},"glow":{round(emitter.LightEmission)},"down":{emitter.EmissionDirection.Name == "Bottom"}}`)
		end
		local form = FORMS[item.ClassName] or (item.Shape and SHAPES[item.Shape.Name]) or 0
		if item:FindFirstChildOfClass("SpecialMesh") then form = 5 end
		local studs = 0
		for side, bit in FACES do
			if item[side] and item[side].Name == "Studs" then studs += bit end
		end
		local owner = item.Parent
		table.insert(parts, `\{"form":{form},"at":{row(p.X, p.Y, p.Z)},"axes":{row(x.X, x.Y, x.Z, y.X, y.Y, y.Z, z.X, z.Y, z.Z)},"size":{row(s.X, s.Y, s.Z)},"colour":{if emitter then '"000000"' else hex(item.Color)},"material":"{if item.Material then item.Material.Name else "Plastic"}","transparency":{round(item.Transparency or 0)},"studs":{studs},"anchored":{item.Anchored == true},"solid":{item.CanCollide == true},"shadow":{item.CastShadow == true},"piece":"{owner.Name}"}`)
	end
end

local L = game:GetService("Lighting")
local function plain(item)
	local out = {}
	for key, value in item._p do
		local kind = typeof(value)
		if kind == "Color3" then table.insert(out, `"{key}":{hex(value)}`)
		elseif kind == "number" then table.insert(out, `"{key}":{round(value)}`)
		elseif kind == "boolean" then table.insert(out, `"{key}":{value}`) end
	end
	table.sort(out)
	return "{" .. table.concat(out, ",") .. "}"
end
local sky = { `"Lighting":{plain(L)}` }
for _, item in L:GetChildren() do table.insert(sky, `"{item.ClassName}":{plain(item)}`) end
local clouds = terrain:FindFirstChildOfClass("Clouds")
if clouds and clouds.Enabled then table.insert(sky, `"Clouds":{plain(clouds)}`) end
return `\{"parts":[{table.concat(parts, ",\n")}],"lights":[{table.concat(lights, ",\n")}],"air":[{table.concat(air, ",\n")}],"sky":\{{table.concat(sky, ",")}}}`
