-- Builds one world of the kit and gives its blocks back as JSON. The input is the world's id.
-- Give run.mjs the modules in this order: a file with
--   script = setmetatable({}, { __index = function(self, key) return if key == "Parent" then self else key end }) require = need
-- then Core, Nature, Buildings, WorldKit, the world, and this script last.
local id = input:gsub("%s", "")
local kit = need("WorldKit")
local root = Instance.new("Folder")
need(id)(kit, root)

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

local parts, lights, air = {}, {}, {}
for _, item in root:GetDescendants() do
	if item:IsA("BasePart") then
		local f, p, s = item.CFrame, item.CFrame.Position, item.Size
		local x, y, z = f.XVector, f.YVector, f.ZVector
		local emitter = item:FindFirstChildOfClass("ParticleEmitter")
		local light = item:FindFirstChildOfClass("PointLight")
		if light then
			table.insert(lights, `\{"at":{row(p.X, p.Y, p.Z)},"colour":{hex(light.Color)},"range":{light.Range},"brightness":{light.Brightness}}`)
		end
		if emitter then
			table.insert(air, `\{"at":{row(p.X, p.Y, p.Z)},"size":{row(s.X, s.Y, s.Z)},"name":"{item.Name}","rate":{emitter.Rate}}`)
		end
		table.insert(parts, `\{"at":{row(p.X, p.Y, p.Z)},"axes":{row(x.X, x.Y, x.Z, y.X, y.Y, y.Z, z.X, z.Y, z.Z)},"size":{row(s.X, s.Y, s.Z)},"colour":{if emitter then '"000000"' else hex(item.Color)},"material":"{if item.Material then item.Material.Name else "Plastic"}","transparency":{round(item.Transparency or 0)},"anchored":{item.Anchored == true},"solid":{item.CanCollide == true},"shadow":{item.CastShadow == true},"piece":"{item.Parent.Name}"}`)
	end
end
return `\{"parts":[{table.concat(parts, ",\n")}],"lights":[{table.concat(lights, ",\n")}],"air":[{table.concat(air, ",\n")}]}`
