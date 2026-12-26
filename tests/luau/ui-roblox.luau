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
U2.__sub = function(a, b) return u2(a.X.Scale - b.X.Scale, a.X.Offset - b.X.Offset, a.Y.Scale - b.Y.Scale, a.Y.Offset - b.Y.Offset) end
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
local place -- where a thing stands, see below
local sized = {} -- who listens to AbsoluteSize, and its last size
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
	if name == "AbsoluteSize" and self:IsA("GuiObject") then local r = place(self) sized[self] = v2(r.w, r.h) end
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
local rests = setmetatable({}, { __mode = "k" }) -- where the parts are in the pivot: no rounding adds up
function M.PivotTo(self, to)
	local rest = rests[self]
	if not rest or rest.at ~= self:GetPivot() then
		rest = { parts = {} }
		local back = self:GetPivot():Inverse()
		for _, p in self:GetDescendants() do if p:IsA("BasePart") then rest.parts[p] = back * p.CFrame end end
		rests[self] = rest
	end
	for p, at in rest.parts do p.CFrame = to * at end
	rest.at = self:GetPivot()
	if self:IsA("BasePart") then self.CFrame = to end
end
function M.GetBoundingBox(self) return self:GetPivot(), base.Vector3.new(4, 4, 4) end
function M.GetMouseLocation(_) return G.mouse end
G.played = {} -- names of the sounds, in order
G.warned = {}
function M.Play(self) assert(self._p.SoundId ~= "" and self._p.Parent) table.insert(G.played, self._p.Name) end
function M.FindFirstChildOfClass(self, class) for _, c in self._c do if c._p.ClassName == class then return c end end return nil end

-- Where everything stands on the screen, before rotation: { x, y, w, h, s }, `s` being every
-- UIScale above and its own. Lists, grids, padding, aspect and scrolled canvases included.
local LAYS = { Size = true, Position = true, AnchorPoint = true, Scale = true, Visible = true, LayoutOrder = true, CellSize = true, CellPadding = true, Padding = true, PaddingLeft = true, PaddingRight = true, PaddingTop = true, PaddingBottom = true, CanvasSize = true, CanvasPosition = true, AspectRatio = true, HorizontalAlignment = true, VerticalAlignment = true, FillDirection = true }
local version, known = 0, setmetatable({}, { __mode = "k" })
local function room(self) -- what is there for the children
	local r = place(self)
	local x, y, w, h = r.x, r.y, r.w, r.h
	if self._p.ClassName == "ScrollingFrame" then
		local size, at = self._p.CanvasSize, self._p.CanvasPosition
		if size then
			w, h = math.max(w, w * size.X.Scale + size.X.Offset * r.s), math.max(h, h * size.Y.Scale + size.Y.Offset * r.s)
		end
		if at then x, y = x - at.X, y - at.Y end
	end
	local pad = self:FindFirstChildOfClass("UIPadding")
	if pad then
		local function by(name, side) local p = pad._p[name] return if p then side * p.Scale + p.Offset * r.s else 0 end
		local left, top = by("PaddingLeft", r.w), by("PaddingTop", r.h)
		x, y, w, h = x + left, y + top, w - left - by("PaddingRight", r.w), h - top - by("PaddingBottom", r.h)
	end
	return { x = x, y = y, w = w, h = h, s = r.s }
end
local function own(self, box) -- its size when nothing arranges it
	local size, zoom = self._p.Size, self:FindFirstChildOfClass("UIScale")
	local z = if zoom then zoom._p.Scale else 1
	local by = self._p.SizeConstraint and self._p.SizeConstraint.Name
	local bw, bh = if by == "RelativeYY" then box.h else box.w, if by == "RelativeXX" then box.w else box.h
	local w, h = (bw * size.X.Scale + size.X.Offset * box.s) * z, (bh * size.Y.Scale + size.Y.Offset * box.s) * z
	local shape = self:FindFirstChildOfClass("UIAspectRatioConstraint")
	if shape then
		local ratio = shape._p.AspectRatio or 1
		w, h = math.min(w, h * ratio), math.min(h, w / ratio)
	end
	local grows = self._p.AutomaticSize
	if grows and grows.Name:find("Y") then
		known[self] = { v = version, x = 0, y = 0, w = w, h = h, s = box.s * z }
		for _, c in self._c do if c:IsA("GuiObject") and c._p.Visible then local r = place(c) h = math.max(h, r.y + r.h) end end
		known[self] = nil
		for _, c in self:GetDescendants() do known[c] = nil end
	end
	return w, h, box.s * z
end
local function name(item, otherwise) return if item then item.Name else otherwise end
local function flow(up, layout, box) -- { child -> { x, y, w, h } }
	local list, out = {}, {}
	for i, c in up._c do if c:IsA("GuiObject") and c._p.Visible then table.insert(list, { c = c, i = i }) end end
	table.sort(list, function(a, b) return if a.c._p.LayoutOrder == b.c._p.LayoutOrder then a.i < b.i else a.c._p.LayoutOrder < b.c._p.LayoutOrder end)
	local p = layout._p
	local ax, ay = ({ Left = 0, Center = 0.5, Right = 1 })[name(p.HorizontalAlignment, "Left")], ({ Top = 0, Center = 0.5, Bottom = 1 })[name(p.VerticalAlignment, "Top")]
	if p.ClassName == "UIGridLayout" then
		local cell, gap = p.CellSize, p.CellPadding
		local w, h = box.w * cell.X.Scale + cell.X.Offset * box.s, box.h * cell.Y.Scale + cell.Y.Offset * box.s
		local gx, gy = box.w * gap.X.Scale + gap.X.Offset * box.s, box.h * gap.Y.Scale + gap.Y.Offset * box.s
		local per = math.max(1, math.floor((box.w + gx + 0.01) / (w + gx)))
		local rows = math.ceil(#list / per)
		for i, one in list do
			local col, row = (i - 1) % per, (i - 1) // per
			local wide = math.min(per, #list) * (w + gx) - gx
			out[one.c] = { x = box.x + (box.w - wide) * ax + col * (w + gx), y = box.y + (box.h - rows * (h + gy) + gy) * ay + row * (h + gy), w = w, h = h }
		end
		return out
	end
	local across, gap = name(p.FillDirection, "Vertical") == "Horizontal", p.Padding
	local by = if gap then (if across then box.w else box.h) * gap.Scale + gap.Offset * box.s else 0
	local total = -by
	for _, one in list do one.w, one.h = own(one.c, box) total += (if across then one.w else one.h) + by end
	local at = if across then box.x + (box.w - total) * ax else box.y + (box.h - total) * ay
	for _, one in list do
		out[one.c] = if across then { x = at, y = box.y + (box.h - one.h) * ay, w = one.w, h = one.h } else { x = box.x + (box.w - one.w) * ax, y = at, w = one.w, h = one.h }
		at += (if across then one.w else one.h) + by
	end
	return out
end
function place(self)
	local old = known[self]
	if old and old.v == version then return old end
	local r
	local up = self._p.Parent
	if self:IsA("LayerCollector") then
		local size, on = if self._p.ClassName == "ScreenGui" then G.screen else self._p.CanvasSize or v2(500, 400), self._p.Adornee
		if on and self._p.PixelsPerStud then size = v2(on.Size.X * self._p.PixelsPerStud, on.Size.Y * self._p.PixelsPerStud) end
		r = { x = 0, y = 0, w = size.X, h = size.Y, s = 1 }
	elseif not up or not up:IsA("GuiBase2d") then
		r = { x = 0, y = 0, w = 0, h = 0, s = 1 }
	else
		local parent = place(up)
		local box = parent.room or room(up)
		parent.room = box
		local w, h, s = own(self, box)
		local layout = up:FindFirstChildOfClass("UIListLayout") or up:FindFirstChildOfClass("UIGridLayout")
		if layout then
			parent.flow = parent.flow or flow(up, layout, box)
			local spot = parent.flow[self] or { x = box.x, y = box.y, w = w, h = h }
			r = { x = spot.x, y = spot.y, w = spot.w, h = spot.h, s = s }
		else
			local at, anchor = self._p.Position, self._p.AnchorPoint
			r = { x = box.x + box.w * at.X.Scale + at.X.Offset * box.s - anchor.X * w, y = box.y + box.h * at.Y.Scale + at.Y.Offset * box.s - anchor.Y * h, w = w, h = h, s = s }
		end
	end
	r.v = version
	known[self] = r
	return r
end
G.place = place
local function resized() -- tells who listens to AbsoluteSize, as the engine does once a frame
	for object, last in sized do
		if object._p.Gone then sized[object] = nil else
			local r = place(object)
			if math.abs(r.w - last.X) + math.abs(r.h - last.Y) > 0.01 then
				sized[object] = v2(r.w, r.h)
				object._s["~AbsoluteSize"]:Fire()
			end
		end
	end
end
Inst = { __index = function(self, key)
	local p = rawget(self, "_p")
	if M[key] and (find(p.ClassName, "functions", key) or key == "Clone" or key == "Destroy") then return M[key] end
	if p.Gone and key ~= "Parent" and key ~= "Name" then error(`{p.Name} was destroyed, {key} read`) end
	if key == "AbsoluteSize" then local r = place(self) return v2(r.w, r.h) elseif key == "AbsolutePosition" then local r = place(self) return v2(r.x, r.y) end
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
		version += 1
		return
	end
	if p.Gone then error(`{p.Name} was destroyed, {key} written`) end
	local slot = find(p.ClassName, "props", key) or error(`{p.ClassName} has no property {key}`)
	assert(slot[2] == 1, `{p.ClassName}.{key} cannot be written`)
	if value == nil then assert(api.classes[slot[1]] or slot[1] == "GuiObject", `{key} = nil`)
	else assert(fits(slot[1], value), `{p.ClassName}.{key} takes {slot[1]}, not {G.typeof(value)}`) end
	p[key] = value
	if LAYS[key] then version += 1 end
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
		resized()
	end
end
function G.set(object, name, value) object._p[name] = value version += 1 local s = object._s["~" .. name] if s then s:Fire() end end
return G
