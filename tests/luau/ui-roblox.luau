-- The interface side of Roblox for UiKit: instances that know their properties and types from
-- the API dump (`api`), a clock that the test moves, and a count of open connections.
local G = {}
local types = {}
local function kind(name, index, more)
	local m = more or {}
	m.__index = function(self, key) return if index and index[key] then index[key] else error(`{name} has no {key}`) end
	types[m] = name
	return m
end

local UDimM = kind("UDim")
G.UDim = { new = function(s, o) return setmetatable({ Scale = s or 0, Offset = o or 0 }, UDimM) end }
local V2F = {}
local V2 = kind("Vector2", V2F)
local function v2(x, y) return setmetatable({ X = x or 0, Y = y or 0 }, V2) end
V2.__add = function(a, b) return v2(a.X + b.X, a.Y + b.Y) end
V2.__sub = function(a, b) return v2(a.X - b.X, a.Y - b.Y) end
V2.__mul = function(a, b) return if type(b) == "number" then v2(a.X * b, a.Y * b) else v2(a.X * b.X, a.Y * b.Y) end
V2.__div = function(a, b) return if type(b) == "number" then v2(a.X / b, a.Y / b) else v2(a.X / b.X, a.Y / b.Y) end
G.Vector2 = { new = v2, zero = v2(), one = v2(1, 1) }
local U2 = kind("UDim2")
local function u2(a, b, c, d) return setmetatable({ X = G.UDim.new(a, b), Y = G.UDim.new(c, d) }, U2) end
U2.__add = function(a, b) return u2(a.X.Scale + b.X.Scale, a.X.Offset + b.X.Offset, a.Y.Scale + b.Y.Scale, a.Y.Offset + b.Y.Offset) end
G.UDim2 = { new = u2, fromScale = function(x, y) return u2(x, 0, y, 0) end, fromOffset = function(x, y) return u2(0, x, 0, y) end }
local RectM = kind("Rect")
G.Rect = { new = function(a, b, c, d) return setmetatable({ Min = v2(a, b), Max = v2(c, d) }, RectM) end }
local FontM = kind("Font")
G.Font = { new = function(family, weight, style)
	assert(family:match("^rbxasset://fonts/families/%w+%.json$"), family)
	return setmetatable({ Family = family, Weight = weight or G.Enum.FontWeight.Regular, Style = style or G.Enum.FontStyle.Normal }, FontM)
end }
local NS, CS, NK, CK = kind("NumberSequence"), kind("ColorSequence"), kind("NumberSequenceKeypoint"), kind("ColorSequenceKeypoint")
G.NumberSequenceKeypoint = { new = function(t, v) return setmetatable({ Time = t, Value = v }, NK) end }
G.ColorSequenceKeypoint = { new = function(t, v) return setmetatable({ Time = t, Value = v }, CK) end }
local function row(m, point) return { new = function(a, b)
	local keys = if typeof(a) == "table" and #a > 0 then a else { point.new(0, a), point.new(1, if b == nil then a else b) }
	assert(#keys >= 2 and #keys <= 20 and keys[1].Time == 0 and keys[#keys].Time == 1, "a sequence has 2 to 20 keys from 0 to 1")
	for i = 2, #keys do assert(keys[i].Time >= keys[i - 1].Time, "keys in order") end
	return setmetatable({ Keypoints = keys }, m)
end } end
G.NumberSequence, G.ColorSequence = row(NS, G.NumberSequenceKeypoint), row(CS, G.ColorSequenceKeypoint)
getmetatable(base.Color3.new(0, 0, 0)).ToHex = function(c)
	local function h(v) return string.format("%02x", math.floor(math.clamp(v, 0, 1) * 255 + 0.5)) end
	return h(c.R) .. h(c.G) .. h(c.B)
end

G.Enum = setmetatable({}, { __index = function(_, name) return error(`no Enum.{name}`) end })
for name, items in api.enums do
	local list = setmetatable({}, { __index = function(_, key) return error(`Enum.{name} has no {key}`) end })
	for item, value in items do list[item] = setmetatable({ Name = item, Value = value, Of = name }, { __tostring = function() return `Enum.{name}.{item}` end }) end
	G.Enum[name] = list
end

local Inst
G.typeof = function(v)
	if type(v) ~= "table" then return type(v) end
	local m = getmetatable(v)
	return if m == Inst then "Instance" elseif types[m] then types[m] elseif rawget(v, "Of") then "EnumItem" else base.typeof(v)
end

-- signals; `open` counts what is still connected
G.open = { count = 0 }
local function signal()
	local s = { calls = {} }
	local function join(once) return function(self, f)
		local c = setmetatable({ Connected = true }, { __index = function() return nil end })
		function c.Disconnect(me) if me.Connected then me.Connected = false s.calls[me] = nil G.open.count -= 1 end end
		s.calls[c] = if once then function(...) c:Disconnect() f(...) end else f
		G.open.count += 1
		return c
	end end
	s.Connect, s.Once = join(false), join(true)
	function s.Fire(_, ...) for _, f in table.clone(s.calls) do f(...) end end
	function s.Clear() for c in table.clone(s.calls) do c:Disconnect() end end
	return s
end

local function find(class, group, name)
	while class and api.classes[class] do
		local own = api.classes[class][group]
		if group == "props" then
			if own[name] then return own[name] end
		elseif table.find(own, name) then return true end
		class = api.classes[class].super
	end
	return nil
end
local numbers = { float = true, int = true, double = true, int64 = true }
local function fits(want, value)
	local t = G.typeof(value)
	if numbers[want] then return t == "number" and value == value
	elseif want == "bool" then return t == "boolean"
	elseif want == "string" or want == "ContentId" then return t == "string"
	elseif want == "CoordinateFrame" then return t == "CFrame"
	elseif want:sub(1, 5) == "Enum." then return t == "EnumItem" and value.Of == want:sub(6)
	elseif t == "Instance" then return value:IsA(want) end
	return t == want
end
local START = {
	GuiObject = { Position = u2(0, 0, 0, 0), Size = u2(0, 0, 0, 0), AnchorPoint = v2(), Rotation = 0, ZIndex = 1, LayoutOrder = 0, Visible = true, Active = false, Selectable = false, BackgroundTransparency = 0, ClipsDescendants = false },
	TextButton = { Active = true, Selectable = true, TextTransparency = 0 }, TextLabel = { TextTransparency = 0 }, ImageLabel = { ImageTransparency = 0 },
	UIScale = { Scale = 1 }, UIStroke = { Transparency = 0 }, UIGradient = { Rotation = 0, Offset = v2() }, ScreenGui = { Enabled = true }, Camera = { FieldOfView = 70, ViewportSize = v2(1280, 720) },
	SurfaceGui = { AlwaysOnTop = false }, BasePart = { Size = base.Vector3.new(4, 1, 2), CFrame = base.CFrame.new(), Color = base.Color3.new(0.64, 0.64, 0.65) },
}
local M = {}
local function new(class)
	assert(api.classes[class], `no class {class}`)
	local self = setmetatable({}, Inst)
	rawset(self, "_p", { ClassName = class, Name = class })
	rawset(self, "_c", {}) rawset(self, "_a", {}) rawset(self, "_s", {})
	local at = class
	while at and api.classes[at] do
		for k, v in START[at] or {} do if self._p[k] == nil then self._p[k] = v end end
		at = api.classes[at].super
	end
	return self
end
function M.IsA(self, class)
	local at = self._p.ClassName
	while at do if at == class then return true end at = api.classes[at] and api.classes[at].super end
	return false
end
function M.GetChildren(self) return table.clone(self._c) end
function M.GetDescendants(self) local out = {} for _, c in self._c do table.insert(out, c) for _, d in c:GetDescendants() do table.insert(out, d) end end return out end
function M.FindFirstChild(self, name) for _, c in self._c do if c._p.Name == name then return c end end return nil end
function M.IsDescendantOf(self, other) local at = self._p.Parent while at do if at == other then return true end at = at._p.Parent end return false end
function M.SetAttribute(self, k, v) self._a[k] = v end
function M.GetAttribute(self, k) return self._a[k] end
function M.GetPropertyChangedSignal(self, name)
	assert(find(self._p.ClassName, "props", name), `{self._p.ClassName} has no {name}`)
	self._s["~" .. name] = self._s["~" .. name] or signal()
	return self._s["~" .. name]
end
function M.Destroy(self)
	if self._p.Gone then return end
	local s = self._s.Destroying
	if s then s:Fire() end
	for _, c in table.clone(self._c) do c:Destroy() end
	self.Parent = nil
	for _, one in self._s do one.Clear() end
	self._p.Gone = true
end
function M.Clone(self)
	local copy = new(self._p.ClassName)
	for k, v in self._p do if k ~= "Parent" then copy._p[k] = v end end
	for k, v in self._a do copy._a[k] = v end
	for _, c in self._c do c:Clone().Parent = copy end
	return copy
end
function M.GetPivot(self) return if self._p.PrimaryPart then self._p.PrimaryPart.CFrame else self._p.CFrame or base.CFrame.new() end
function M.PivotTo(self, to)
	local by = to * self:GetPivot():Inverse()
	for _, p in self:GetDescendants() do if p:IsA("BasePart") then p.CFrame = by * p.CFrame end end
	if self:IsA("BasePart") then self.CFrame = to end
end
function M.GetBoundingBox(self) return self:GetPivot(), base.Vector3.new(4, 4, 4) end
function M.GetMouseLocation(_) return G.mouse end
G.played = {} -- names of the sounds, in order
function M.Play(self) assert(self._p.SoundId ~= "" and self._p.Parent) table.insert(G.played, self._p.Name) end
local function zoom(self) for _, c in self._c do if c._p.ClassName == "UIScale" then return c._p.Scale end end return 1 end
local function whole(self) -- size and scale on the screen, without layouts
	if self:IsA("LayerCollector") then return if self._p.ClassName == "ScreenGui" then G.screen else v2(500, 400), 1 end
	local up = self._p.Parent
	if not up or not up:IsA("GuiBase2d") then return v2(), 1 end
	local size, s = whole(up)
	s *= zoom(self)
	return v2((size.X * self._p.Size.X.Scale) + self._p.Size.X.Offset * s, size.Y * self._p.Size.Y.Scale + self._p.Size.Y.Offset * s), s
end
Inst = { __index = function(self, key)
	local p = rawget(self, "_p")
	if M[key] and (find(p.ClassName, "functions", key) or key == "Clone" or key == "Destroy") then return M[key] end
	if p.Gone and key ~= "Parent" and key ~= "Name" then error(`{p.Name} was destroyed, {key} read`) end
	if key == "AbsoluteSize" then return (whole(self)) elseif key == "AbsolutePosition" then return v2() end
	if key == "ClassName" or p[key] ~= nil then return p[key] end
	if find(p.ClassName, "events", key) then
		rawget(self, "_s")[key] = rawget(self, "_s")[key] or signal()
		return rawget(self, "_s")[key]
	end
	if find(p.ClassName, "props", key) then return nil end
	return error(`{p.ClassName} has no {key}`)
end, __newindex = function(self, key, value)
	local p = rawget(self, "_p")
	if key == "Parent" then
		assert(not p.Gone or value == nil, `the parent of {p.Name} is locked`)
		local old = p.Parent
		if old then table.remove(old._c, table.find(old._c, self)) end
		p.Parent = value
		if value then table.insert(value._c, self) end
		return
	end
	if p.Gone then error(`{p.Name} was destroyed, {key} written`) end
	local slot = find(p.ClassName, "props", key) or error(`{p.ClassName} has no property {key}`)
	assert(slot[2] == 1, `{p.ClassName}.{key} cannot be written`)
	if value == nil then assert(api.classes[slot[1]] or slot[1] == "GuiObject", `{key} = nil`)
	else assert(fits(slot[1], value), `{p.ClassName}.{key} takes {slot[1]}, not {G.typeof(value)}`) end
	p[key] = value
	local s = rawget(self, "_s")["~" .. key]
	if s then s:Fire() end
end, __tostring = function(self) return rawget(self, "_p").Name end }
types[Inst] = "Instance"
G.Instance = { new = function(class, parent)
	assert(api.classes[class] and api.classes[class].make == 1, `cannot create {class}`)
	local i = new(class)
	if parent then i.Parent = parent end
	return i
end }

G.screen, G.mouse = v2(1280, 720), v2(900, 300)
local services = { Workspace = new("Workspace"), GuiService = new("GuiService"), UserInputService = new("UserInputService"), RunService = new("RunService"), PlayerGui = new("PlayerGui") }
services.GuiService._p.ReducedMotionEnabled, services.GuiService._p.PreferredTextSize = false, G.Enum.PreferredTextSize.Medium
services.UserInputService._p.PreferredInput = G.Enum.PreferredInput.KeyboardAndMouse
services.Workspace._p.CurrentCamera = new("Camera")
services.Workspace._p.CurrentCamera._p.CFrame = base.CFrame.new()
G.services = services
G.game = { GetService = function(_, name) return services[name] or error(`no service {name}`) end }
G.workspace = services.Workspace
local now = 0
G.os = { clock = function() return now end }
-- lets time pass in frames of 1/60 s
function G.pass(seconds)
	for _ = 1, math.ceil(seconds * 60) do
		now += 1 / 60
		services.RunService.PreRender:Fire(1 / 60)
	end
end
function G.set(object, name, value) object._p[name] = value local s = object._s["~" .. name] if s then s:Fire() end end
return G
