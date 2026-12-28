-- Enough of Roblox to run DevFlow's Luau modules outside of Studio: vectors, frames, colours,
-- a tree of instances. It shows that a module's logic holds, not that Studio takes it.
local G = {}

local V = {}
local function vec(x, y, z)
	return setmetatable({ X = x or 0, Y = y or 0, Z = z or 0 }, V)
end
V.__index = function(self, key)
	if key == "Magnitude" then
		return math.sqrt(self.X * self.X + self.Y * self.Y + self.Z * self.Z)
	elseif key == "Unit" then
		return self / self.Magnitude
	end
	return rawget(V, key) or error(`Vector3 has no {key}`)
end
V.__add = function(a, b) return vec(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
V.__sub = function(a, b) return vec(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
V.__unm = function(a) return vec(-a.X, -a.Y, -a.Z) end
V.__eq = function(a, b) return a.X == b.X and a.Y == b.Y and a.Z == b.Z end
V.__mul = function(a, b)
	if type(a) == "number" then return vec(a * b.X, a * b.Y, a * b.Z) end
	if type(b) == "number" then return vec(a.X * b, a.Y * b, a.Z * b) end
	return vec(a.X * b.X, a.Y * b.Y, a.Z * b.Z)
end
V.__div = function(a, b)
	if type(b) == "number" then return vec(a.X / b, a.Y / b, a.Z / b) end
	return vec(a.X / b.X, a.Y / b.Y, a.Z / b.Z)
end
function V.Dot(a, b) return a.X * b.X + a.Y * b.Y + a.Z * b.Z end
function V.Cross(a, b) return vec(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X) end
function V.Lerp(a, b, t) return a + (b - a) * t end
function V.Min(a, b) return vec(math.min(a.X, b.X), math.min(a.Y, b.Y), math.min(a.Z, b.Z)) end
function V.Max(a, b) return vec(math.max(a.X, b.X), math.max(a.Y, b.Y), math.max(a.Z, b.Z)) end
G.Vector3 = { new = vec, zero = vec(), one = vec(1, 1, 1), xAxis = vec(1), yAxis = vec(0, 1), zAxis = vec(0, 0, 1) }

-- A frame holds a place and three columns: what x, y and z become.
local C = {}
local function frame(p, x, y, z)
	return setmetatable({ Position = p, XVector = x, YVector = y, ZVector = z }, C)
end
local function spin(c, v) return c.XVector * v.X + c.YVector * v.Y + c.ZVector * v.Z end
local function back(c, v) return vec(c.XVector:Dot(v), c.YVector:Dot(v), c.ZVector:Dot(v)) end
C.__index = function(self, key)
	if key == "Rotation" then return frame(vec(), self.XVector, self.YVector, self.ZVector)
	elseif key == "LookVector" then return -self.ZVector
	elseif key == "RightVector" then return self.XVector
	elseif key == "UpVector" then return self.YVector
	elseif key == "X" or key == "Y" or key == "Z" then return self.Position[key] end
	return rawget(C, key) or error(`CFrame has no {key}`)
end
C.__mul = function(a, b)
	if getmetatable(b) == V then return spin(a, b) + a.Position end
	return frame(spin(a, b.Position) + a.Position, spin(a, b.XVector), spin(a, b.YVector), spin(a, b.ZVector))
end
C.__add = function(a, v) return frame(a.Position + v, a.XVector, a.YVector, a.ZVector) end
C.__sub = function(a, v) return a + -v end
function C.Inverse(c)
	local x, y, z = vec(c.XVector.X, c.YVector.X, c.ZVector.X), vec(c.XVector.Y, c.YVector.Y, c.ZVector.Y), vec(c.XVector.Z, c.YVector.Z, c.ZVector.Z)
	return frame(-back(c, c.Position), x, y, z)
end
function C.VectorToObjectSpace(c, v) return back(c, v) end
function C.VectorToWorldSpace(c, v) return spin(c, v) end
function C.PointToWorldSpace(c, v) return c * v end
function C.PointToObjectSpace(c, v) return back(c, v - c.Position) end
function C.ToObjectSpace(c, o) return c:Inverse() * o end
function C.ToWorldSpace(c, o) return c * o end
function C.Lerp(a, b, t) return if t >= 0.5 then b else a end -- enough to see which one it takes
G.CFrame = {}
local unitFrame = frame(vec(), vec(1), vec(0, 1), vec(0, 0, 1))
function G.CFrame.new(x, y, z)
	if x == nil then return unitFrame end
	return frame(if type(x) == "number" then vec(x, y, z) else x, vec(1), vec(0, 1), vec(0, 0, 1))
end
function G.CFrame.fromMatrix(p, x, y, z) return frame(p, x, y, z or x:Cross(y).Unit) end
function G.CFrame.Angles(a, b, c)
	local ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
	local x = frame(vec(), vec(1), vec(0, ca, sa), vec(0, -sa, ca))
	local y = frame(vec(), vec(cb, 0, -sb), vec(0, 1), vec(sb, 0, cb))
	local z = frame(vec(), vec(cc, sc), vec(-sc, cc), vec(0, 0, 1))
	return x * y * z
end
G.CFrame.fromEulerAnglesXYZ = G.CFrame.Angles
function G.CFrame.fromOrientation(a, b, c) return G.CFrame.Angles(0, b, 0) * G.CFrame.Angles(a, 0, 0) * G.CFrame.Angles(0, 0, c) end
function G.CFrame.fromAxisAngle(axis, a)
	local u = axis.Unit
	local function turn(v) return v * math.cos(a) + u:Cross(v) * math.sin(a) + u * (u:Dot(v) * (1 - math.cos(a))) end
	return frame(vec(), turn(vec(1)), turn(vec(0, 1)), turn(vec(0, 0, 1)))
end
function G.CFrame.lookAt(from, to, up)
	local z = (from - to).Unit
	up = up or vec(0, 1, 0)
	local x = up:Cross(z)
	x = if x.Magnitude < 1e-6 then vec(1) else x.Unit
	return frame(from, x, z:Cross(x), z)
end
G.CFrame.identity = unitFrame

local K = {}
K.__index = function(self, key) return rawget(K, key) end
local function rgb(r, g, b) return setmetatable({ R = r, G = g, B = b }, K) end
function K.Lerp(a, b, t) return rgb(a.R + (b.R - a.R) * t, a.G + (b.G - a.G) * t, a.B + (b.B - a.B) * t) end
function K.ToHex(c) return string.format("%02x%02x%02x", math.round(c.R * 255), math.round(c.G * 255), math.round(c.B * 255)) end
function K.ToHSV(c)
	local high, low = math.max(c.R, c.G, c.B), math.min(c.R, c.G, c.B)
	local d = high - low
	local h = if d == 0 then 0 elseif high == c.R then ((c.G - c.B) / d) % 6 elseif high == c.G then (c.B - c.R) / d + 2 else (c.R - c.G) / d + 4
	return h / 6, if high == 0 then 0 else d / high, high
end
G.Color3 = { new = rgb }
function G.Color3.fromRGB(r, g, b) return rgb(r / 255, g / 255, b / 255) end
function G.Color3.fromHex(s)
	s = s:gsub("#", "")
	return G.Color3.fromRGB(tonumber(s:sub(1, 2), 16), tonumber(s:sub(3, 4), 16), tonumber(s:sub(5, 6), 16))
end
function G.Color3.fromHSV(h, s, v)
	local function f(n) local k = (n + h * 6) % 6 return v - v * s * math.max(0, math.min(k, 4 - k, 1)) end
	return rgb(f(5), f(3), f(1))
end

local function named(kind) return setmetatable({}, { __index = function(self, key) local item = { Name = key, Kind = kind, Value = 200 } rawset(self, key, item) return item end }) end
G.Enum = setmetatable({}, { __index = function(self, key) local item = named(key) rawset(self, key, item) return item end })

G.NumberRange = { new = function(a, b) return { Min = a, Max = b or a } end }
G.NumberSequenceKeypoint = { new = function(t, v, e) return { Time = t, Value = v, Envelope = e or 0 } end }
G.ColorSequenceKeypoint = { new = function(t, v) return { Time = t, Value = v } end }
G.NumberSequence = { new = function(a, b) return if type(a) == "table" then { Keypoints = a } else { Keypoints = { { Time = 0, Value = a }, { Time = 1, Value = b or a } } } end }
G.ColorSequence = { new = function(a, b) return if a.R then { Keypoints = { { Time = 0, Value = a }, { Time = 1, Value = b or a } } } else { Keypoints = a } end }
G.Vector2 = { new = function(x, y) return { X = x or 0, Y = y or 0 } end }
G.UDim2 = { new = function(...) return { ... } end, fromScale = function(x, y) return { x, 0, y, 0 } end }
local R = {}
R.__index = R
function R.NextNumber(self, a, b)
	self.seed = (self.seed * 16807) % 2147483647
	local t = self.seed / 2147483647
	return if a then a + (b - a) * t else t
end
function R.NextInteger(self, a, b) return math.min(b, math.floor(self:NextNumber(a, b + 1))) end
G.Random = { new = function(seed) local r = setmetatable({ seed = math.floor(seed or 1) * 7919 % 2147483646 + 1 }, R) r:NextNumber() return r end }

local function signal()
	local s = { calls = {} }
	function s.Connect(self, f)
		local c = { Connected = true }
		self.calls[c] = f
		function c.Disconnect(me) me.Connected = false self.calls[me] = nil end
		return c
	end
	function s.Fire(self, ...) for _, f in table.clone(self.calls) do f(...) end end
	return s
end
local parents = { Part = "BasePart", WedgePart = "BasePart", MeshPart = "BasePart", CornerWedgePart = "BasePart", Folder = "Instance", TextLabel = "GuiObject", ImageLabel = "GuiObject", ModuleScript = "LuaSourceContainer", Script = "LuaSourceContainer", LocalScript = "LuaSourceContainer" }
for _, class in { "BloomEffect", "ColorCorrectionEffect", "SunRaysEffect", "DepthOfFieldEffect", "BlurEffect" } do parents[class] = parents[class] or "PostEffect" end
for _, class in { "PointLight", "SpotLight", "SurfaceLight" } do parents[class] = parents[class] or "Light" end
local I = {}
local made = { count = 0 }
local function instance(class)
	made.count += 1
	return setmetatable({ _p = { ClassName = class, Name = class }, _c = {}, _a = {} }, I)
end
local M = {}
function M.IsA(self, class) return self._p.ClassName == class or parents[self._p.ClassName] == class or class == "Instance" end
function M.GetChildren(self) return table.clone(self._c) end
function M.GetDescendants(self) local out = {} for _, c in self._c do table.insert(out, c) for _, d in c:GetDescendants() do table.insert(out, d) end end return out end
function M.FindFirstChild(self, name) for _, c in self._c do if c._p.Name == name then return c end end return nil end
function M.FindFirstChildOfClass(self, class) for _, c in self._c do if c._p.ClassName == class then return c end end return nil end
M.WaitForChild = M.FindFirstChild
function M.FindFirstChildWhichIsA(self, class, deep) for _, c in if deep then self:GetDescendants() else self._c do if c:IsA(class) then return c end end return nil end
function M.FindFirstAncestorWhichIsA(self, class) local up = self._p.Parent while up do if up:IsA(class) then return up end up = up._p.Parent end return nil end
function M.GetJoints(self) return {} end
function M.SetAttribute(self, k, v) self._a[k] = v end
function M.GetAttribute(self, k) return self._a[k] end
function M.AddTag(self, tag) self._a["#" .. tag] = true end
function M.Clone(self)
	local copy = instance(self._p.ClassName)
	for k, v in self._p do if k ~= "Parent" then copy._p[k] = v end end
	for _, c in self._c do c:Clone().Parent = copy end
	return copy
end
function M.Destroy(self) self.Parent = nil self._gone = true end
function M.ClearAllChildren(self) for _, c in table.clone(self._c) do c.Parent = nil end end
function M.PivotTo(self, frame)
	local first = self._p.PrimaryPart
	if first then
		local move = frame * first._p.CFrame:Inverse()
		for _, part in self:GetDescendants() do if part:IsA("BasePart") then part._p.CFrame = move * part._p.CFrame end end
	end
	self._p.CFrame = frame
end
function M.GetPivot(self) return self._p.CFrame or (if self._p.PrimaryPart then self._p.PrimaryPart._p.CFrame * (self._p.PrimaryPart._p.PivotOffset or unitFrame) else unitFrame) end
function M.GetFullName(self) return if self._p.Parent and self._p.Parent._p.ClassName ~= "DataModel" then self._p.Parent:GetFullName() .. "." .. self._p.Name else self._p.Name end
function M.AddPose(self, p) p.Parent = self end
function M.AddSubPose(self, p) p.Parent = self end
function M.AddMarker(self, p) p.Parent = self end
function M.AddKeyframe(self, p) p.Parent = self end
function M.Fire(self, ...) self.Event:Fire(...) end
function M.Clear(self) self._a.Emitted = 0 end
function M.Emit(self, n) self._a.Emitted = (self._a.Emitted or 0) + n end
I.__index = function(self, key)
	if M[key] then return M[key] end
	local value = rawget(self, "_p")[key]
	if value == nil and (key == "Event" or key == "Activated") then value = signal() self._p[key] = value end
	if value ~= nil then return value end
	if key == "Position" and self._p.CFrame then return self._p.CFrame.Position end
	if key == "TransformedWorldCFrame" then local up = self.Parent return (if up.ClassName == "Bone" then up.TransformedWorldCFrame else up.CFrame) * self.CFrame * self.Transform end
	return M.FindFirstChild(self, key)
end
I.__newindex = function(self, key, value)
	if key == "_gone" then rawset(self, key, value) return end
	if key == "Parent" then
		local old = self._p.Parent
		if old then table.remove(old._c, table.find(old._c, self)) end
		if value then table.insert(value._c, self) end
	end
	if key == "Position" then self._p.CFrame = G.CFrame.new(value) return end
	self._p[key] = value
end
G.Instance = { new = function(class, parent) local i = instance(class) if parent then i.Parent = parent end return i end }
G.made = made

local services = {}
G.game = { GetService = function(_, name)
	if not services[name] then services[name] = instance(name) end
	return services[name]
end }
local run = G.game:GetService("RunService")
for _, name in { "PreSimulation", "Heartbeat", "RenderStepped", "PreRender" } do run._p[name] = signal() end
rawset(run, "steps", {})
rawset(run, "BindToRenderStep", function(self, name, _, f) self.steps[name] = f end)
rawset(run, "UnbindFromRenderStep", function(self, name) self.steps[name] = nil end)
rawset(run, "IsRunning", function() return false end)
rawset(run, "IsClient", function() return true end)
rawset(run, "IsServer", function() return true end)
G.workspace = G.game:GetService("Workspace")
-- A tween is at its end as soon as it plays.
rawset(G.game:GetService("TweenService"), "Create", function(_, thing, _, goal)
	return { Cancel = function() end, Play = function() for key, value in goal do thing[key] = value end end }
end)
G.game.GetDescendants = function() local out = {} for _, s in services do table.insert(out, s) for _, d in s:GetDescendants() do table.insert(out, d) end end return out end
G.OverlapParams = { new = function() return {} end }
local CELL = 12
local function cells(at, size, each)
	for x = math.floor((at.X - size.X / 2) / CELL), math.floor((at.X + size.X / 2) / CELL) do
		for z = math.floor((at.Z - size.Z / 2) / CELL), math.floor((at.Z + size.Z / 2) / CELL) do each(x * 100003 + z) end
	end
end
local function spread(at, size) -- of a turned box: the upright box around it
	local x, y, z = at.XVector, at.YVector, at.ZVector
	return G.Vector3.new(
		math.abs(x.X) * size.X + math.abs(y.X) * size.Y + math.abs(z.X) * size.Z,
		math.abs(x.Y) * size.X + math.abs(y.Y) * size.Y + math.abs(z.Y) * size.Z,
		math.abs(x.Z) * size.X + math.abs(y.Z) * size.Y + math.abs(z.Z) * size.Z
	)
end
rawset(G.workspace, "GetPartBoundsInBox", function(self, at, size, look) -- upright boxes around the parts
	look, size = look or {}, spread(at, size)
	if not look.grid then -- the place as it was at the first question with these params, sorted into cells
		look.grid = {}
		for _, part in self:GetDescendants() do
			if part:IsA("BasePart") then
				local one = { part, part.Position, spread(part.CFrame, part.Size) }
				cells(one[2], one[3], function(key) look.grid[key] = look.grid[key] or {} table.insert(look.grid[key], one) end)
			end
		end
	end
	local out, seen = {}, {}
	cells(at.Position, size, function(key)
		for _, one in look.grid[key] or {} do
			if not seen[one] then
				seen[one] = true
				local far, reach = one[2] - at.Position, (one[3] + size) / 2
				if math.abs(far.X) <= reach.X and math.abs(far.Y) <= reach.Y and math.abs(far.Z) <= reach.Z then table.insert(out, one[1]) end
			end
		end
	end)
	return out
end)
G.task = { spawn = function(f, ...) f(...) end, defer = function(f, ...) f(...) end, wait = function() end, delay = function(_, f, ...) f(...) end }
G.typeof = function(v)
	local m = getmetatable(v)
	return if m == V then "Vector3" elseif m == C then "CFrame" elseif m == K then "Color3" elseif m == I then "Instance" else type(v)
end
return G
