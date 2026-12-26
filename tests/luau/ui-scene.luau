-- What a scene of Scenes.luau looks like, as trees for ui-draw.js. The input is JSON:
-- { theme, screen = { w, h }, input, times = { seconds, ... }, scene }.
local UiKit = require("UiKit")
local Scenes = if (json.decode(input)).scene == "gallery" then { gallery = require("Gallery").show } else require("Scenes")
local Assets = UiKit.Assets
local how = json.decode(input)
local places = roblox.services.PlayerGui
if how.screen then roblox.screen = Vector2.new(how.screen[1], how.screen[2]) end
if how.input then roblox.services.UserInputService._p.PreferredInput = Enum.PreferredInput[how.input] end
local ids = {}
for name, texture in Assets.textures do ids[texture.sheet or name] = texture.sheet or name end

local function n(x) return math.floor(x * 100 + 0.5) / 100 end
local function hex(c) return if c then c:ToHex() else "a3a2a5" end
local function colours(sequence) local out = {} for i, k in sequence.Keypoints do out[i] = { n(k.Time), hex(k.Value) } end return out end
local function numbers(sequence) local out = {} for i, k in sequence.Keypoints do out[i] = { math.floor(k.Time * 1000 + 0.5) / 1000, n(k.Value) } end return out end
local function gradient(object)
	local g = object:FindFirstChildOfClass("UIGradient")
	if not g or g._p.Enabled == false then return nil end
	local p = g._p
	return { r = n(p.Rotation), o = { n(p.Offset.X * 10) / 10, n(p.Offset.Y * 10) / 10 }, c = p.Color and colours(p.Color), a = p.Transparency and numbers(p.Transparency) }
end
local function look(object, up)
	local p, at = object._p, roblox.place(object)
	local s = at.s
	local out = { n = p.Name, b = { n(at.x - up.x), n(at.y - up.y), n(at.w), n(at.h) }, z = if p.ZIndex ~= 1 then p.ZIndex else nil, r = if p.Rotation ~= 0 then n(p.Rotation) else nil, clip = p.ClipsDescendants or p.ClassName == "ScrollingFrame" or nil }
	if p.BackgroundTransparency < 1 then out.f = { hex(p.BackgroundColor3), n(p.BackgroundTransparency) } end
	out.g = gradient(object)
	local function units(u, side) return n(u.Scale * side + u.Offset * s) end
	local small = math.min(at.w, at.h)
	for _, c in object._c do
		local q = c._p
		if q.ClassName == "UICorner" then out.c = math.min(units(q.CornerRadius, small), small / 2)
		elseif q.ClassName == "UIStroke" and q.Enabled ~= false and q.Transparency < 1 then
			out.k = out.k or {}
			table.insert(out.k, { w = n(q.Thickness * s), f = hex(q.Color), a = n(q.Transparency), t = if q.ApplyStrokeMode and q.ApplyStrokeMode.Name == "Border" then nil else true, j = q.LineJoinMode and q.LineJoinMode.Name, p = q.BorderStrokePosition and q.BorderStrokePosition.Name, o = if q.BorderOffset then units(q.BorderOffset, small) else nil, g = gradient(c), z = q.ZIndex })
		elseif q.ClassName == "UIShadow" then
			out.s = out.s or {}
			table.insert(out.s, { f = hex(q.Color), a = n(q.Transparency or 0), b = units(q.BlurRadius, small), x = if q.Offset then units(q.Offset.X, at.w) else 0, y = if q.Offset then units(q.Offset.Y, at.h) else 0, e = if q.Spread then units(q.Spread.X, at.w) else 0, i = q.Inset })
		end
	end
	if object:IsA("ImageLabel") and p.Image and p.Image ~= "" then
		out.i = { u = p.Image, f = p.ImageColor3 and hex(p.ImageColor3), a = n(p.ImageTransparency), px = p.ResampleMode and p.ResampleMode.Name == "Pixelated" or nil }
		if p.ImageRectSize and p.ImageRectSize.X > 0 then out.i.r = { p.ImageRectOffset.X, p.ImageRectOffset.Y, p.ImageRectSize.X, p.ImageRectSize.Y } end
		local kind = p.ScaleType and p.ScaleType.Name
		if kind == "Slice" then local r = p.SliceCenter out.i.s = { r.Min.X, r.Min.Y, r.Max.X, r.Max.Y, n(p.SliceScale or 1) }
		elseif kind == "Tile" then out.i.t = { n(units(p.TileSize.X, at.w)), n(units(p.TileSize.Y, at.h)) }
		elseif kind == "Fit" then out.i.fit = true end
	elseif (object:IsA("TextLabel") or object:IsA("TextButton")) and p.Text and p.Text ~= "" and p.TextTransparency < 1 then
		local face = p.FontFace
		out.t = { s = p.Text, f = hex(p.TextColor3), a = n(p.TextTransparency), z = if p.TextScaled then nil else n(p.TextSize * s), w = p.TextWrapped or nil, x = p.TextXAlignment and p.TextXAlignment.Name, y = p.TextYAlignment and p.TextYAlignment.Name, l = p.LineHeight, face = face and { face.Family:match("([%w]+)%.json"), face.Weight.Value, face.Style and face.Style.Name == "Italic" or nil } }
	end
	if p.ClassName == "ScrollingFrame" and p.ScrollBarThickness and p.ScrollBarThickness > 0 then
		local high = 0
		for _, c in object._c do if c:IsA("GuiObject") and c._p.Visible then local r = roblox.place(c) high = math.max(high, r.y + r.h - at.y) end end
		if high > at.h + 1 then out.bar = { p.ScrollBarThickness * s, n(at.h / high), hex(p.ScrollBarImageColor3) } end
	end
	local kids = {}
	for _, c in object._c do if c:IsA("GuiObject") and c._p.Visible and c._p.ClassName ~= "ViewportFrame" then table.insert(kids, look(c, at)) end end
	if #kids > 0 then out.kids = kids end
	return out
end

local ui = UiKit.new({ parent = places, theme = how.theme, textures = ids })
ui.flat = true -- the drawing hangs the page itself
local scene = Scenes[how.scene or "show"](ui)
local shots, now = {}, 0
for i, at in how.times do
	while now < at - 0.001 do roblox.pass(1 / 60) now += 1 / 60 if scene and scene.step then scene.step(now) end end
	local r = roblox.place(ui.root)
	shots[i] = look(ui.root, r)
end
-- a thing in the world: its parts with what is drawn on their fronts, seen without the camera
local parts = nil
if scene and scene.model then
	parts = {}
	for _, part in scene.model:GetDescendants() do
		if part:IsA("BasePart") then
			local at, size, tree = part.CFrame.Position, part.Size, nil
			for _, face in scene.shop.faces do
				if face.gui.Adornee == part then tree = look(face.root, roblox.place(face.root)) end
			end
			table.insert(parts, { n = part.Name, at = { n(-at.X), n(-at.Y), n(-at.Z) }, size = { n(size.X), n(size.Y), n(size.Z) }, f = hex(part.Color), tree = tree })
		end
	end
end
return json.encode({ parts = parts, screen = { roblox.screen.X, roblox.screen.Y }, scale = ui.scale, theme = how.theme, world = scene and scene.world, shots = shots })
