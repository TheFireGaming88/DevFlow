--!strict
--[[
	UiKit: whole interfaces in nine styles from one set of components.

	local UiKit = require(script.Parent.UiKit)
	local ui = UiKit.new({ theme = "glossy-simulator", parent = player.PlayerGui })
	local shop = ui:window({ title = "Shop", icon = "cart", size = Vector2.new(620, 500) })
	shop:open()

	The board is 1280 x 720 units on every screen: `ui` scales it, keeps it inside the safe area,
	and gives phones larger targets. Every call returns a table with `frame` (the instance) and its
	own methods; destroying the instance ends its springs and connections, `ui:destroy()` ends all.
	Shapes the engine does not have (leaning, torn, pixel) come from Assets; without their ids the
	kit draws plain rectangles in the same colours.
]]

local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local Assets = require(script.Parent.Assets)
local Motion = require(script.Parent.Motion)
local Themes = require(script.Parent.Themes)

export type Options = {
	parent: Instance,
	theme: (string | Themes.Theme)?,
	textures: { [string]: string }?, -- name in Assets -> "rbxassetid://..."
	name: string?,
	order: number?, -- DisplayOrder
	sounds: { [string]: string }?, -- ids of the recordings by name: { ["ui-click"] = "rbxassetid://1" }
	volume: number?,
	sound: ((event: string, name: string) -> ())?, -- to play them yourself: ("press", "ui-click")
	size: Vector2?, -- only for a SurfaceGui: its board
}
export type Ui = any

local BOARD = Vector2.new(1280, 720)
local MIDDLE = Vector2.new(0.5, 0.5)
local CLEAR = { BackgroundTransparency = 1, BorderSizePixel = 0 }

local UiKit = {}
UiKit.__index = UiKit

-- --- small tools ----------------------------------------------------------------------------

local function make(class: string, props: { [string]: any }, parent: Instance?): any
	local made: any = Instance.new(class :: any)
	for name, value in props do
		made[name] = value
	end
	made.Parent = parent
	return made
end

local function clear(props: { [string]: any }): { [string]: any }
	for name, value in CLEAR do
		if props[name] == nil then
			props[name] = value
		end
	end
	return props
end

-- Lighter above 0, darker below; dark tones gain colour, so that they do not turn grey.
local function tone(hex: string, by: number): string
	local c = Color3.fromHex(hex)
	if by >= 0 then
		return "#" .. c:Lerp(Color3.new(1, 1, 1), by):ToHex()
	end
	local h, s, v = c:ToHSV()
	return "#" .. Color3.fromHSV(h, math.min(1, s * (1 - by * 0.35)), v * (1 + by)):ToHex()
end

local function light(hex: string): number
	local c = Color3.fromHex(hex)
	return 0.2126 * c.R + 0.7152 * c.G + 0.0722 * c.B
end

local function sequence(list: { string }): ColorSequence
	if #list == 1 then
		return ColorSequence.new(Color3.fromHex(list[1]))
	end
	local keys = {}
	for i, hex in list do
		keys[i] = ColorSequenceKeypoint.new((i - 1) / (#list - 1), Color3.fromHex(hex))
	end
	return ColorSequence.new(keys)
end

local function gradient(parent: Instance, list: { string }, lean: number?): UIGradient
	return make("UIGradient", { Color = sequence(list), Rotation = lean or 90 }, parent)
end

-- Bands of light with hard edges: { { start, width, alpha }, ... } as one transparency sequence.
local function bands(list: { { number } }): NumberSequence
	local keys, soft = { NumberSequenceKeypoint.new(0, 1) }, 0.003
	for _, band in list do
		local from, to, see = band[1], band[1] + band[2], 1 - band[3]
		table.insert(keys, NumberSequenceKeypoint.new(from, 1))
		table.insert(keys, NumberSequenceKeypoint.new(from + soft, see))
		table.insert(keys, NumberSequenceKeypoint.new(to, see))
		table.insert(keys, NumberSequenceKeypoint.new(to + soft, 1))
	end
	table.insert(keys, NumberSequenceKeypoint.new(1, 1))
	return NumberSequence.new(keys)
end

function UiKit.commas(n: number): string
	local text = tostring(math.floor(math.abs(n) + 0.5))
	local out = text:reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", "")
	return (if n <= -0.5 then "-" else "") .. out
end

-- 1240 -> 1.2K, 25500000 -> 25.5M: for what grows without end.
function UiKit.short(n: number): string
	local names, at = { "", "K", "M", "B", "T", "Qa", "Qi" }, 1
	while math.abs(n) >= 1000 and at < #names do
		n /= 1000
		at += 1
	end
	return if at == 1 then tostring(math.floor(n)) else (string.format("%.1f", math.floor(n * 10) / 10):gsub("%.0$", "")) .. names[at]
end

-- --- the interface ---------------------------------------------------------------------------

-- Plays what belongs to an event: hover press open close confirm notify coin tick reward by the
-- kit itself; buy error equip levelup rare pop when you call ui.sound("buy").
local LOOSE = { hover = true, press = true, coin = true, tick = true, pop = true } -- never twice the same
local function voice(self: any, options: Options): (string) -> ()
	local own, last, made = options.sounds or {}, {} :: { [string]: number }, {} :: { [string]: Sound }
	return function(event)
		local now = os.clock()
		if now - (last[event] or -1) < 0.05 then -- a whole row at once is one sound
			return
		end
		last[event] = now
		local name = (self.theme.sounds and self.theme.sounds[event]) or Assets.sounds[event] or event
		if options.sound then
			options.sound(event, name)
			return
		end
		local id = own[name] or Assets.soundIds[name]
		if not id or id == "" then
			return
		end
		local one = made[name]
		if not one then
			one = make("Sound", { Name = name, SoundId = id, Volume = options.volume or 0.5 }, self.root)
			made[name] = one
		end
		one.PlaybackSpeed = if LOOSE[event] then 0.96 + math.random() * 0.08 else 1
		one:Play()
	end
end

function UiKit.new(options: Options): Ui
	local self: any = setmetatable({}, UiKit)
	self.theme = if type(options.theme) == "table" then options.theme else Themes[options.theme or "glossy-simulator"]
	assert(self.theme, `no theme {options.theme}`)
	self.motion = self.theme.motion
	self.sound = voice(self, options)
	self.ids = options.textures or {}
	self.links = {}
	self.toasts = {}
	self.windows = {}
	self.scale = 1

	local host = options.parent
	if host:IsA("LayerCollector") then -- a SurfaceGui or BillboardGui of the caller
		self.gui, self.owned, self.board = host, false, options.size or BOARD
	else
		self.gui = make("ScreenGui", {
			Name = options.name or "UiKit",
			DisplayOrder = options.order or 0,
			ResetOnSpawn = false,
			ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
			ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets, -- clear of notches and Roblox's own buttons
		}, host)
		self.owned, self.board = true, BOARD
	end
	-- `root` always covers the screen; its size in units is the screen divided by the scale.
	self.root = make("Frame", clear({ Name = "Root", Size = UDim2.fromScale(1, 1) }), self.gui)
	self.zoom = make("UIScale", {}, self.root)
	if self.owned then
		self:hold(self.gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(function()
			self:fit()
		end))
		self:hold(UserInputService:GetPropertyChangedSignal("PreferredInput"):Connect(function()
			self:fit()
		end))
	end
	self:fit()
	return self
end

function UiKit:hold(link: RBXScriptConnection, owner: Instance?): ()
	self.links[link] = true
	if owner then
		owner.Destroying:Once(function()
			link:Disconnect()
			self.links[link] = nil
		end)
	end
end

function UiKit:destroy(): ()
	for link in self.links do
		link:Disconnect()
	end
	table.clear(self.links)
	if self.owned then
		self.gui:Destroy()
	else
		self.root:Destroy()
	end
end

-- The scale of the board: it always fits; phones get it a quarter larger, a TV a little.
function UiKit:fit(): ()
	local screen: Vector2 = self.gui.AbsoluteSize
	if self.owned and screen.X > 0 then
		local scale = math.min(screen.X / BOARD.X, screen.Y / BOARD.Y)
		self.touch = UserInputService.PreferredInput == Enum.PreferredInput.Touch
		if screen.Y < 500 then
			scale *= 1.25
		elseif UserInputService.PreferredInput == Enum.PreferredInput.Gamepad then
			scale *= 1.08
		end
		self.scale = math.clamp(scale, 0.4, 3)
	end
	self.zoom.Scale = self.scale
	self.root.Size = UDim2.fromScale(1 / self.scale, 1 / self.scale)
	for _, stroke in self.root:GetDescendants() do -- a UIStroke does not follow a UIScale
		if stroke:IsA("UIStroke") then
			stroke.Thickness = (stroke:GetAttribute("Units") or 1) * self.scale
		end
	end
end

-- The size of the screen in units of the board.
function UiKit:space(): Vector2
	return if self.owned then (self.gui.AbsoluteSize :: Vector2) / self.scale else self.board
end

function UiKit:id(name: string): string?
	local from = Assets.textures[name]
	local file = from and from.sheet or name
	local id = self.ids[file] or (Assets.textures[file] and Assets.textures[file].id)
	return if id and id ~= "" then id else nil
end

function UiKit:paint(name: any): { string }
	if type(name) == "table" then
		return name
	end
	local colour = self.theme.colours[name] or name or self.theme.colours.accent
	if self.theme.shape == "sheet" then
		return { colour }
	end
	return { tone(colour, 0.22), colour, tone(colour, -0.24) }
end

-- The colour words take on a paint: dark ones on paper, white ones on colour and ink.
function UiKit:wordsOn(paint: { string }?): string
	local c = self.theme.colours
	local framed = self.theme.shape == "pixel" and self:id("pixel-slot") -- its pictures stay dark
	if not paint or framed or self.theme.letters.ink > 0 then
		return c.bright or c.text
	elseif not c.onPaint then
		return if light(paint[math.ceil(#paint / 2)]) > 0.6 then c.dark else c.bright or c.text
	end
	return if light(paint[math.ceil(#paint / 2)]) > 0.8 then c.text else c.onPaint
end

function UiKit:stroke(parent: Instance, colour: string, units: number, o: { [string]: any }?): UIStroke
	local stroke = make("UIStroke", {
		Color = Color3.fromHex(colour),
		Thickness = units * self.scale,
		ApplyStrokeMode = if o and o.text then Enum.ApplyStrokeMode.Contextual else Enum.ApplyStrokeMode.Border,
		LineJoinMode = if self.theme.corner > 0 or (o and o.text) then Enum.LineJoinMode.Round else Enum.LineJoinMode.Miter,
	})
	stroke:SetAttribute("Units", units)
	stroke.Parent = parent
	return stroke
end

-- A picture of Assets; nil when it has no id yet.
function UiKit:picture(parent: Instance, name: string, props: { [string]: any }): ImageLabel?
	local id, from = self:id(name), Assets.textures[name]
	if not id then
		return nil
	end
	props.Name = props.Name or name
	props.Size = props.Size or UDim2.fromScale(1, 1)
	local made = make("ImageLabel", clear(props), parent)
	made.Image = id
	if from and from.at then -- a slice is measured inside of the cut-out
		made.ImageRectOffset, made.ImageRectSize = from.at, from.size
	end
	if from and from.slice then
		made.ScaleType, made.SliceCenter = Enum.ScaleType.Slice, from.slice
	elseif from and from.tile then
		made.ScaleType, made.TileSize = Enum.ScaleType.Tile, UDim2.fromOffset(from.tile.X, from.tile.Y)
	end
	if from and from.pixel then
		made.ResampleMode = Enum.ResamplerMode.Pixelated
	end
	return made
end

-- --- words and icons -------------------------------------------------------------------------

-- A line of text with the ink and the depth of the style. It shrinks when it does not fit.
function UiKit:text(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local style = o.style or "text"
	local face = theme.fonts[if style == "title" then "title" elseif style == "number" then "number" else "text"]
	local size = (o.size or theme.words[style] or theme.words.text) * self:reading()
	local font = Font.new(`rbxasset://fonts/families/{face.family}.json`, (Enum.FontWeight :: any)[face.weight], if face.italic then Enum.FontStyle.Italic else Enum.FontStyle.Normal)
	local colour = o.colour or (if style == "small" then theme.colours.mute else self:wordsOn(o.on))
	local upper = style == "title" and theme.header.upper
	local holder = make("Frame", clear({ Name = o.name or "Text", Size = o.box or UDim2.new(1, 0, 0, size * 1.3), Position = o.position, AnchorPoint = o.anchor, ZIndex = o.z or 6, LayoutOrder = o.order, Rotation = o.turn }), parent)
	local labels = {}
	local function layer(name: string, tint: string, down: number, z: number)
		local label = make("TextLabel", clear({
			Name = name, Size = UDim2.fromScale(1, 1), Position = UDim2.fromOffset(0, down), ZIndex = z, FontFace = font,
			TextColor3 = Color3.fromHex(tint), TextSize = size, TextWrapped = o.wrap or false, TextScaled = not o.wrap,
			TextXAlignment = (Enum.TextXAlignment :: any)[o.align or "Left"], TextYAlignment = (Enum.TextYAlignment :: any)[o.level or "Center"],
		}), holder)
		if not o.wrap then
			make("UITextSizeConstraint", { MaxTextSize = math.max(size, 9), MinTextSize = 8 }, label)
		end
		if o.ink ~= false and theme.letters.ink > 0 then
			self:stroke(label, o.inkColour or theme.colours.dark, math.max(1, size * theme.letters.ink * (if style == "small" then 0.8 else 1)), { text = true })
		end
		table.insert(labels, label)
		return label
	end
	if theme.letters.deep > 0 and style ~= "small" and o.ink ~= false then
		layer("Deep", o.inkColour or theme.colours.dark, size * theme.letters.deep, 1)
	end
	local face2 = layer("Face", if o.paint then "#ffffff" else colour, 0, 2)
	if o.paint then
		gradient(face2, o.paint)
	end
	local handle = { frame = holder, face = face2, text = "" }
	function handle.set(_: any, words: any): ()
		handle.text = if upper then string.upper(tostring(words)) else tostring(words)
		for _, label in labels do
			label.Text = handle.text
		end
	end
	handle:set(o.text or "")
	return handle
end

-- Text the player asked to be larger (the setting of Roblox), since fitted text ignores it.
function UiKit:reading(): number
	local ok, wish = pcall(function()
		return GuiService.PreferredTextSize
	end)
	if not ok then
		return 1
	end
	return if wish == Enum.PreferredTextSize.Largest then 1.3 elseif wish == Enum.PreferredTextSize.Larger then 1.2 elseif wish == Enum.PreferredTextSize.Large then 1.1 else 1
end

-- look: "icons-sticker" (own colours), "icons-flat" (takes `tint`), "icons-ghost".
local SIGNS = { close = "X", plus = "+", minus = "-", back = "<", arrow = ">", play = ">", info = "i", warning = "!" }
function UiKit:icon(parent: Instance, name: string, o: { [string]: any }): GuiObject
	local look = o.look or self.theme.icons or "icons-sticker"
	local props = { Name = name, Size = o.size or UDim2.fromOffset(40, 40), Position = o.position, AnchorPoint = o.anchor or MIDDLE, ZIndex = o.z or 6, Rotation = o.turn, ImageTransparency = o.see }
	local cell = Assets.cell(name)
	local made = if cell then self:picture(parent, look, table.clone(props)) else nil
	if made and cell then
		made.ImageRectOffset, made.ImageRectSize = cell, Assets.cellSize
		made.ImageColor3 = if look == "icons-flat" and o.tint then Color3.fromHex(o.tint) else Color3.new(1, 1, 1)
		return made
	end
	-- No sheet yet: a sign or the first letter on a coin of the accent, so that a layout can be judged.
	props.ImageTransparency = nil
	local coin = make("Frame", props, parent)
	coin.BorderSizePixel, coin.BackgroundColor3, coin.BackgroundTransparency = 0, Color3.fromHex(self.theme.colours.accent), 0.25
	make("UICorner", { CornerRadius = UDim.new(0.5, 0) }, coin)
	make("TextLabel", clear({ Size = UDim2.fromScale(1, 1), Text = SIGNS[name] or name:sub(1, 1):upper(), TextScaled = true, TextColor3 = Color3.new(1, 1, 1), FontFace = Font.new("rbxasset://fonts/families/Montserrat.json", Enum.FontWeight.Bold) }), coin)
	return coin
end

local fx: any = {}
UiKit.fx = fx

-- --- plates: the matter everything is made of ------------------------------------------------

local TEXTURES = { -- which picture a role takes in a shape
	cut = { panel = "cut", card = "cut" },
	slant = { panel = "slant-panel", card = "slant-card", button = "slant", header = "slant" },
	torn = { panel = "torn", header = "torn-small" },
	pixel = { panel = "pixel-frame", card = "pixel-slot", button = "pixel-slot", header = "pixel-slot", slot = "pixel-slot" },
}

--[[
	A surface with everything the style puts on it: ink, colour that falls, studs, halftone, gloss,
	a lit edge, a foot, a glow. role: panel, card, button, header, slot. `tap` makes it a button.
	Returns { frame, body, zoom, fill, wash }: `frame` keeps its place in a layout, what is inside
	of it can grow, turn and sink without moving its neighbours.
]]
function UiKit:plate(parent: Instance, o: { [string]: any }): any
	local theme, role = self.theme, o.role or "card"
	local paint: { string } = o.paint or (if role == "panel" then theme.paper elseif role == "slot" then { theme.colours.dark } else theme.card)
	local holder = make("Frame", clear({ Name = o.name or role, Size = o.size or UDim2.fromScale(1, 1), Position = o.position, AnchorPoint = o.anchor, LayoutOrder = o.order, ZIndex = o.z or 1 }), parent)
	local inner = make(if o.tap then "TextButton" else "Frame", clear({ Name = "Plate", Size = UDim2.fromScale(1, 1), Position = UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE, Rotation = o.turn }), holder)
	if o.tap then
		inner.Text, inner.AutoButtonColor = "", false
	end
	local zoom = make("UIScale", {}, inner)
	local texture = o.texture or (TEXTURES[theme.shape] and TEXTURES[theme.shape][role])
	local see = o.see or (if role == "panel" then theme.paperSee else nil) or (if role == "slot" then 0.35 else 0)
	local ink, corner = if o.ink == false then 0 else theme.ink[2], UDim.new(0, theme.corner)
	if texture == "torn" and o.size and o.size.Y.Offset > o.size.X.Offset / 2 then
		texture = "torn-panel" -- a blot instead of a stroke
	end
	local brush = texture ~= nil and texture:sub(1, 4) == "torn"
	local coloured = brush or (texture ~= nil and texture:sub(1, 5) == "pixel") -- brings its own colours
	local whole = UDim2.fromScale(1, 1)
	local fill: any
	local own = if texture then self:id(texture) else nil
	local pixels = theme.pixel or 1
	local slice = if theme.shape == "pixel" then pixels / 2 elseif not texture or texture == "cut" then 0.8 else (o.tall or 96) / Assets.textures[texture].size.Y

	if own then
		if ink > 0 and not coloured then
			local under = self:picture(inner, texture, { Name = "Ink", Size = UDim2.new(1, ink * 2, 1, ink * 2), Position = UDim2.fromOffset(-ink, -ink), ImageColor3 = Color3.fromHex(theme.ink[1]), ImageTransparency = see / 2, ZIndex = 1 })
			under.SliceScale = slice
		end
		local over = if texture == "torn-panel" then 0.24 elseif brush then 0.2 else 0 -- a brush reaches beyond
		fill = self:picture(inner, texture, { Name = "Fill", Size = UDim2.fromScale(1 + over, 1 + over * 1.4), Position = UDim2.fromScale(-over / 2, -over * 0.7), ImageTransparency = see, ZIndex = 2 })
		fill.SliceScale = slice
	else
		fill = make("Frame", { Name = "Fill", Size = whole, BackgroundColor3 = Color3.new(1, 1, 1), BackgroundTransparency = see, BorderSizePixel = 0, ZIndex = 2 }, inner)
		if theme.corner > 0 then
			make("UICorner", { CornerRadius = corner }, fill)
		end
		if ink > 0 then
			self:stroke(fill, theme.ink[1], ink)
		end
	end
	local fall = if coloured and own then nil else gradient(fill, paint, o.lean)

	-- what lies in the colour
	local layers, wanted = theme.layers, if o.layers == false or role == "slot" then {} else theme.layers
	local side = if own and Assets.textures[texture].lean then (Assets.textures[texture].lean + 1) * slice else ink * 0.5 -- clear of leaning ends
	local inset = UDim2.fromOffset(side, ink * 0.5)
	local inside = UDim2.new(1, -2 * side, 1, -ink)
	-- the whole shape again in one colour: washes and veils that end where the plate ends
	local function sheet(name: string, colour: string, transparency: number, z: number): (any, string)
		if own and not coloured then
			local made = self:picture(inner, texture, { Name = name, ImageColor3 = Color3.fromHex(colour), ImageTransparency = transparency, ZIndex = z })
			made.SliceScale = slice
			return made, "ImageTransparency"
		end
		local made = make("Frame", { Name = name, Size = whole, BackgroundColor3 = Color3.fromHex(colour), BackgroundTransparency = transparency, BorderSizePixel = 0, ZIndex = z }, inner)
		if theme.corner > 0 then
			make("UICorner", { CornerRadius = corner }, made)
		end
		return made, "BackgroundTransparency"
	end
	if wanted.studs then
		local relief = self:picture(inner, "studs", { Size = inside, Position = inset, ImageTransparency = if role == "panel" then 0.92 else layers.studs, ZIndex = 3 })
		if relief and o.grain then -- larger studs for a face in the world
			relief.TileSize = UDim2.fromOffset(32 * o.grain, 32 * o.grain)
		end
	end
	if wanted.stars and role == "panel" then
		self:picture(inner, "stars", { Size = inside, Position = inset, ImageColor3 = Color3.fromHex(theme.colours.second), ImageTransparency = layers.stars, ZIndex = 3 })
	end
	if wanted.halftone and role ~= "button" then
		self:picture(inner, "halftone", { Size = inside, Position = inset, ImageColor3 = Color3.fromHex(if theme.shape == "sheet" then (if light(paint[1]) > 0.8 then theme.colours.dark else "#ffffff") else tone(paint[math.ceil(#paint / 2)], -0.45)), ImageTransparency = layers.halftone, ZIndex = 3 })
	end
	if wanted.bevel and role ~= "panel" then
		self:picture(inner, "bevel", { ImageTransparency = layers.bevel, ZIndex = 4 })
	end
	if wanted.gloss and role ~= "panel" then
		self.fx.gloss(inner, layers.gloss, inset, inside, corner)
	end
	if theme.lip > 0 and role ~= "panel" then
		local foot = make("Frame", { Name = "Lip", Size = UDim2.new(1, 0, 0, theme.lip), Position = UDim2.fromScale(0, 1), AnchorPoint = Vector2.new(0, 1), BackgroundColor3 = Color3.fromHex(tone(paint[#paint], -0.4)), BackgroundTransparency = 0.35, BorderSizePixel = 0, ZIndex = 3 }, inner)
		make("UICorner", { CornerRadius = corner }, foot)
	end
	-- the edge that catches the light
	local edge, lit = theme.edge, nil :: any
	if edge[1] > 0 and (not own or texture == "cut" or texture:sub(1, 5) == "slant") and theme.shape ~= "pixel" then
		local mid = o.line or paint[math.ceil(#paint / 2)]
		local shine = if role == "panel" and theme.rim then theme.rim else { tone(mid, edge[2]), tone(mid, edge[3]) }
		if own then
			local rim = self:picture(inner, `{texture}-line`, { Name = "Edge", ZIndex = 4 })
			if rim then
				rim.SliceScale = slice
				lit = gradient(rim, shine)
			end
		else
			local rim = make("Frame", clear({ Name = "Edge", Size = UDim2.new(1, -edge[1], 1, -edge[1]), Position = UDim2.fromOffset(edge[1] / 2, edge[1] / 2), ZIndex = 4 }), inner)
			make("UICorner", { CornerRadius = corner }, rim)
			lit = gradient(self:stroke(rim, "#ffffff", edge[1] * 0.7), shine)
		end
	elseif theme.shape == "pixel" and not own then
		self:stroke(make("Frame", clear({ Name = "Edge", Size = UDim2.new(1, -pixels, 1, -pixels), Position = UDim2.fromOffset(pixels / 2, pixels / 2), ZIndex = 4 }), inner), o.line or theme.bronze[2], pixels * 0.7)
	end
	if o.glow and own and texture:sub(1, 5) == "slant" then -- a shadow is a rectangle: leaning shapes bring their own light
		local out = 32 * (if texture == "slant" then slice else (o.tall or 400) / 400)
		local halo = self:picture(inner, if texture == "slant" then "slant-glow" else "slant-panel-glow", { Name = "Glow", Size = UDim2.new(1, out * 2, 1, out * 2), Position = UDim2.fromOffset(-out, -out), ImageColor3 = Color3.fromHex(o.glow), ImageTransparency = theme.glow and theme.glow[3] or 0.4, ZIndex = 0 })
		if halo then
			halo.SliceScale = out / 32
		end
	elseif o.glow and not (own and brush) then
		self.fx.glow(fill, o.glow, theme.glow and theme.glow[2] or 16, theme.glow and theme.glow[3] or 0.4)
	elseif theme.shadow and role ~= "slot" then
		make("UIShadow", { Color = Color3.fromHex(theme.shadow[1]), BlurRadius = UDim.new(0, theme.shadow[2]), Transparency = theme.shadow[3], Offset = UDim2.fromOffset(theme.shadow[4] / 2, theme.shadow[4]) }, fill)
	end
	local wash, washed = sheet("Wash", "#ffffff", 1, 5) -- for hover and flashes
	local body = make("Frame", clear({ Name = "Body", Size = whole, ZIndex = 6 }), inner)
	local plate = { frame = holder, plate = inner, body = body, zoom = zoom, fill = fill, paint = paint }
	-- a white shine over the plate: transparency 0 to 1, and how it gets there
	function plate.shine(_: any, see: number, feel: Motion.Feel?): ()
		if feel then
			Motion.to(wash, { [washed] = see }, feel)
		else
			wash[washed] = see
		end
	end
	function plate.veil(_: any, colour: string, see: number): Instance
		return (sheet("Veil", colour, see, 7))
	end
	function plate.sweep(_: any, seconds: number?, delay: number?): ()
		fx.sweep(inner, seconds, delay, inset, inside)
	end
	function plate.recolour(_: any, list: { string }): ()
		plate.paint = list
		if fall then
			fall.Color = sequence(list)
		end
		if lit and role ~= "panel" then
			local mid = list[math.ceil(#list / 2)]
			lit.Color = sequence({ tone(mid, edge[2]), tone(mid, edge[3]) })
		end
	end
	return plate
end

-- --- effects ---------------------------------------------------------------------------------

-- A soft light around a shape. One a window and one a main button; more of it says nothing.
function fx.glow(object: GuiObject, colour: string, radius: number?, see: number?): UIShadow
	return make("UIShadow", { Name = "Glow", Color = Color3.fromHex(colour), BlurRadius = UDim.new(0, radius or 18), Transparency = see or 0.35, ZIndex = -1 }, object)
end

-- Slanted bands of light, drawn by one gradient.
function fx.gloss(object: Instance, see: number, position: UDim2?, size: UDim2?, corner: UDim?): Frame
	local alpha = 1 - see
	local made = make("Frame", { Name = "Gloss", Size = size or UDim2.fromScale(1, 1), Position = position, BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = 3 }, object)
	make("UIGradient", { Transparency = bands({ { 0.14, 0.1, alpha }, { 0.27, 0.03, alpha * 0.8 }, { 0.64, 0.17, alpha * 0.75 } }), Rotation = 24 }, made)
	if corner then
		make("UICorner", { CornerRadius = corner }, made)
	end
	return made
end

-- A band of light that runs once across the object.
function fx.sweep(object: Instance, seconds: number?, delay: number?, position: UDim2?, size: UDim2?): ()
	if Motion.reduced() then
		return
	end
	local made = make("Frame", { Name = "Sweep", Size = size or UDim2.fromScale(1, 1), Position = position, BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = 5 }, object)
	local shine = make("UIGradient", { Transparency = bands({ { 0.4, 0.13, 0.6 }, { 0.57, 0.03, 0.5 } }), Rotation = 24, Offset = Vector2.new(-1, 0) }, made)
	Motion.run(seconds or 0.55, function(p)
		shine.Offset = Vector2.new(-1 + 2 * p, 0)
	end, delay, function()
		made:Destroy()
	end)
end

-- A four-pointed star; two crossed slivers of light when the picture has no id.
function UiKit:spark(parent: Instance, position: UDim2, size: number, z: number?, colour: string?): GuiObject
	local props = { Name = "Spark", Size = UDim2.fromOffset(size, size), Position = position, AnchorPoint = MIDDLE, ZIndex = z or 9 }
	local tint = Color3.fromHex(colour or "#ffffff")
	local made = self:picture(parent, "spark", table.clone(props))
	if made then
		made.ImageColor3 = tint
		return made
	end
	local star = make("Frame", clear(props), parent)
	for _, turn in { 0, 90 } do
		local ray = make("Frame", { Size = UDim2.fromScale(1, 0.12), Position = UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE, Rotation = turn, BackgroundColor3 = tint, BorderSizePixel = 0 }, star)
		make("UIGradient", { Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1), NumberSequenceKeypoint.new(0.5, 0), NumberSequenceKeypoint.new(1, 1) }) }, ray)
	end
	return star
end

-- Stars that breathe on an object: spots are { x, y, size } in shares of it. With `within` they
-- rest while that frame is hidden.
function UiKit:sparkles(object: GuiObject, spots: { { number } }, colour: string?, within: GuiObject?): ()
	local stars = {}
	for i, spot in spots do
		local star = self:spark(object, UDim2.fromScale(spot[1], spot[2]), spot[3], 9, colour)
		stars[i] = make("UIScale", {}, star)
	end
	local stop: (() -> ())? = nil
	local function turn(on: boolean): ()
		if stop then
			stop()
			stop = nil
		end
		if on then
			stop = Motion.loop(function(t)
				for i, zoom in stars do
					zoom.Scale = 0.55 + 0.5 * math.abs(math.sin(t * 2.3 + i * 1.7))
				end
			end)
		end
	end
	if within then
		local shown = within
		self:hold(shown:GetPropertyChangedSignal("Visible"):Connect(function()
			turn(shown.Visible)
		end), object)
	end
	turn(not within or within.Visible)
	object.Destroying:Once(function()
		turn(false)
	end)
end

-- Icons fly out of a point and, with `to`, gather at a place such as the counter of coins.
function UiKit:burst(at: Vector2, o: { [string]: any }): ()
	if Motion.reduced() then
		return
	end
	local dice = Random.new(o.seed or 7)
	for i = 1, math.min(o.count or 14, 24) do
		local size = dice:NextNumber(22, 40)
		local piece = self:icon(self.root, o.icon or "star", { size = UDim2.fromOffset(size, size), position = UDim2.fromOffset(at.X, at.Y), z = 60 })
		local turn, speed, drop = dice:NextNumber(0, math.pi * 2), dice:NextNumber(150, 380), if o.to then 0 else 900
		Motion.run(dice:NextNumber(0.7, 1), function(p)
			local out = Motion.out(math.min(1, p * 2))
			local x, y = at.X + math.cos(turn) * speed * out * 0.6, at.Y + math.sin(turn) * speed * out * 0.6 - 60 * out + drop * p * p
			if o.to then
				local pull = math.max(0, p * 2 - 1) ^ 2
				x, y = x + (o.to.X - x) * pull, y + (o.to.Y - y) * pull
			end
			piece.Position, piece.Rotation = UDim2.fromOffset(x, y), 260 * p * (if i % 2 == 0 then 1 else -1)
		end, i * 0.012, function()
			piece:Destroy()
		end)
	end
end

-- Lets plates come in one after the other.
function UiKit:stagger(plates: { any }, delay: number?): ()
	for i, plate in plates do
		plate.zoom.Scale = 0.001
		Motion.to(plate.zoom, { Scale = 1 }, { f = self.motion.f, z = self.motion.z, steps = self.motion.steps, delay = (delay or 0) + (i - 1) * self.motion.stagger })
	end
end

-- --- buttons ---------------------------------------------------------------------------------

-- Hover, press and focus of a plate that was made with `tap`.
function UiKit:lively(plate: any, onClick: (() -> ())?): ()
	local button, over, down = plate.plate, false, false
	local cursor = make("Frame", clear({ Size = UDim2.new(1, 12, 1, 12), Position = UDim2.fromOffset(-6, -6) }), nil)
	if self.theme.corner > 0 then
		make("UICorner", { CornerRadius = UDim.new(0, self.theme.corner + 5) }, cursor)
	end
	self:stroke(cursor, if self.theme.shape == "sheet" then self.theme.header.rule else self.theme.colours.gold, 3)
	button.SelectionImageObject = cursor
	button.Destroying:Once(function()
		cursor:Destroy()
	end)
	local function show(): ()
		local goal = if down then 0.93 elseif over then 1.045 else 1
		Motion.to(plate.zoom, { Scale = goal }, { f = if down then 5 else 3.2, z = if down then 0.9 else 0.42, steps = self.motion.steps })
		plate:shine(if over and not down then 0.84 else 1, { f = 4, z = 1 })
	end
	local function enter(): ()
		if not over and button.Active then
			over = true
			self.sound("hover")
			show()
		end
	end
	local function leave(): ()
		over, down = false, false
		show()
	end
	button.MouseEnter:Connect(enter)
	button.SelectionGained:Connect(enter)
	button.MouseLeave:Connect(leave)
	button.SelectionLost:Connect(leave)
	button.MouseButton1Down:Connect(function()
		down = button.Active
		show()
	end)
	button.MouseButton1Up:Connect(function()
		down = false
		show()
	end)
	button.Activated:Connect(function()
		if button.Active and onClick then
			self.sound("press")
			onClick()
		end
	end)
end

--[[
	A button: { text, icon, paint = "good" or a list, size, onClick, main }.
	Methods: set(words), enable(boolean), busy(boolean), refuse() for "too poor": it shakes its
	head. `main` gives it the glow of the style: one a window.
]]
function UiKit:button(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local paint = self:paint(o.paint or "accent")
	local size: UDim2 = o.size or UDim2.fromOffset(180, 52)
	local tall = math.max(size.Y.Offset, if self.touch then 44 / self.scale else 0)
	local plate = self:plate(parent, {
		role = "button", tap = true, name = o.name or "Button", paint = paint, position = o.position, anchor = o.anchor, order = o.order, z = o.z, tall = tall,
		size = if size.Y.Scale == 0 then UDim2.new(size.X.Scale, size.X.Offset, 0, tall) else size, glow = if o.main then tone(paint[1], 0.1) else nil,
	})
	local words = self:wordsOn(paint)
	local row = make("Frame", clear({ Name = "Row", Size = UDim2.new(1, -20, 1, -theme.lip) , Position = UDim2.fromOffset(10, 0) }), plate.body)
	local side = if o.icon then math.min(tall * 0.62, math.max(44, (o.words or 0) * 1.2)) else 0
	local gap = if o.icon and o.text then 8 else 0
	if o.icon then
		self:icon(row, o.icon, { size = UDim2.fromOffset(side, side), position = if o.text then UDim2.new(0, side / 2, 0.5, 0) else UDim2.fromScale(0.5, 0.5), tint = words })
	end
	local label = self:text(row, { style = "number", size = o.words or math.min(tall * 0.46, theme.words.head), text = o.text or "", box = UDim2.new(1, -side - gap, 1, 0), position = UDim2.fromOffset(side + gap, 0), align = if o.icon then "Left" else "Center", on = paint })
	if o.icon and o.text then -- icon and words stand together in the middle
		row.AutomaticSize = Enum.AutomaticSize.None
		label.face.TextXAlignment = Enum.TextXAlignment.Center
		for _, other in label.frame:GetChildren() do
			if other:IsA("TextLabel") then
				other.TextXAlignment = Enum.TextXAlignment.Center
			end
		end
	end
	local handle = { frame = plate.frame, plate = plate, label = label }
	local on, spinning = true, nil :: (() -> ())?
	local function state(): ()
		local free = on and spinning == nil
		plate.plate.Active, plate.plate.Selectable = free, free
		plate:recolour(if on then paint else self:paint(if theme.shape == "sheet" then "#c9cad0" else "#6c6a78"))
		label.face.TextTransparency = if on then 0 else 0.35
	end
	function handle.set(_: any, text: string): ()
		label:set(text)
	end
	function handle.enable(_: any, yes: boolean): ()
		on = yes
		state()
	end
	function handle.refuse(_: any): ()
		self.sound("error")
		Motion.shake(plate.plate)
	end
	function handle.busy(_: any, yes: boolean): ()
		if yes == (spinning ~= nil) then
			return
		end
		if spinning then
			spinning()
			spinning = nil
			row.Visible = true
			local old = plate.body:FindFirstChild("Ring")
			if old then
				old:Destroy()
			end
		else
			row.Visible = false
			local ring = make("Frame", clear({ Name = "Ring", Size = UDim2.fromOffset(tall * 0.42, tall * 0.42), Position = UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE }), plate.body)
			make("UICorner", { CornerRadius = UDim.new(0.5, 0) }, ring)
			local stroke = self:stroke(ring, words, 4)
			local turn = make("UIGradient", { Transparency = NumberSequence.new(0, 1) }, stroke)
			local stop = Motion.loop(function(t)
				turn.Rotation = (t * 420) % 360
			end)
			ring.Destroying:Once(stop)
			spinning = stop
		end
		state()
	end
	self:lively(plate, o.onClick)
	if o.enabled == false then
		handle:enable(false)
	end
	return handle
end

-- A square with an icon, a word below and a red badge: { icon, text, paint, side, badge, onClick }.
function UiKit:iconButton(parent: Instance, o: { [string]: any }): any
	local side = math.max(o.side or 84, if self.touch then 44 / self.scale else 0)
	local paint = self:paint(o.paint or "accent")
	local plate = self:plate(parent, { role = "button", tap = true, name = o.name or o.icon, paint = paint, size = UDim2.fromOffset(side, side), position = o.position, anchor = o.anchor, order = o.order, tall = side, z = o.z, turn = o.turn })
	local tall = if o.text then 0.72 else 0.78
	local pic = self:icon(plate.body, o.icon, { size = UDim2.fromScale(tall, tall), position = UDim2.fromScale(0.5, if o.text then 0.4 else 0.5), turn = if o.turn then -o.turn else nil, tint = self:wordsOn(paint) })
	if o.text then
		self:text(plate.body, { text = o.text, style = "number", size = math.min(self.theme.words.text, side * 0.24), align = "Center", box = UDim2.new(1, if self.theme.pixel then -10 else 8, 0, side * 0.32), position = UDim2.new(0, if self.theme.pixel then 5 else -4, 1, -side * 0.35), z = 8, on = paint })
	end
	self:lively(plate, o.onClick)
	local handle = { frame = plate.frame, plate = plate, icon = pic }
	local badge: any = nil
	function handle.badge(_: any, words: any): ()
		if badge then
			badge:Destroy()
			badge = nil
		end
		if words and words ~= 0 and words ~= "" then
			badge = make("Frame", { Name = "Badge", Size = UDim2.fromOffset(26, 26), Position = UDim2.new(1, -4, 0, 4), AnchorPoint = MIDDLE, BackgroundColor3 = Color3.fromHex(self.theme.colours.bad), BorderSizePixel = 0, ZIndex = 12 }, plate.plate)
			make("UICorner", { CornerRadius = UDim.new(if self.theme.shape == "pixel" or self.theme.shape == "sheet" then 0 else 0.5, 0) }, badge)
			self:stroke(badge, self.theme.ink[1], math.max(2, self.theme.ink[2] * 0.6))
			self:text(badge, { text = words, style = "number", size = 15, align = "Center", box = UDim2.fromScale(1, 1), ink = false, colour = "#ffffff" })
			local zoom = make("UIScale", { Scale = 0.001 }, badge)
			Motion.to(zoom, { Scale = 1 }, { f = 3.4, z = 0.4 })
		end
	end
	handle:badge(o.badge)
	return handle
end

-- --- windows ---------------------------------------------------------------------------------

local function header(self: Ui, window: any, plate: any, o: any): ()
	local theme, h = self.theme, self.theme.header
	local width, tall = o.size.X, h.height
	if h.style == "bar" or h.style == "banner" then
		local over = h.over or 0
		local bar = self:plate(plate.body, { role = "header", name = "Header", paint = h.paint, size = UDim2.new(1, over, 0, tall), position = UDim2.new(0, -over / 2, 0, -over), tall = tall, z = 3 })
		if h.style == "banner" then
			self:picture(bar.body, "pixel-crown", { Size = UDim2.fromOffset(17 * theme.pixel, 5 * theme.pixel), Position = UDim2.new(0.5, 0, 0, theme.pixel), AnchorPoint = Vector2.new(0.5, 1), ZIndex = 9 })
			self:text(bar.body, { text = o.title, style = "title", align = "Center", box = UDim2.new(1, -140, 1, 0), position = UDim2.fromOffset(70, 0), colour = theme.colours.bright })
		else
			if o.icon then
				self:icon(bar.body, o.icon, { size = UDim2.fromOffset(tall * 1.15, tall * 1.15), position = UDim2.new(0, tall * 0.42, 0.42, 0), turn = -8, z = 9 })
			end
			self:text(bar.body, { text = o.title, style = "title", box = UDim2.new(1, -tall * 2.4, 1, 0), position = UDim2.fromOffset(if o.icon then tall * 1.12 else 24, 0) })
		end
		window.header = bar
	elseif h.style == "ribbon" then
		local over, wide = h.over, math.min(width * 0.62, 460)
		local ribbon = self:plate(plate.body, { role = "header", name = "Header", texture = "ribbon", paint = h.paint, lean = 0, size = UDim2.fromOffset(wide, tall), position = UDim2.fromOffset(-over, -tall * 0.45), turn = h.turn, tall = tall, z = 3 })
		if o.icon then
			self:icon(ribbon.body, o.icon, { size = UDim2.fromOffset(tall * 0.92, tall * 0.92), position = UDim2.new(0, tall * 0.66, 0.5, 0), z = 9 })
		end
		self:text(ribbon.body, { text = o.title, style = "title", box = UDim2.new(1, -tall * (if o.icon then 2 else 1), 1, 0), position = UDim2.fromOffset(tall * (if o.icon then 1.25 else 0.5), 0) })
		self:sparkles(ribbon.body, if h.stars then { { -0.04, 0.1, tall * 1.8 }, { 0.84, 0.35, tall * 1.1 } } else { { 0.01, 0.12, 46 }, { 0.93, 0.95, 30 } }, nil, plate.frame)
		window.header = ribbon
	else -- bare: only the word
		local word = self:text(plate.body, { text = o.title, style = "title", name = "Header", paint = if #h.paint > 1 then h.paint else nil, colour = h.paint[1], box = UDim2.new(1, -110, 0, tall), position = if h.turn then UDim2.fromOffset(-14, -tall * 0.55) else UDim2.fromOffset(28, 14), turn = h.turn, z = 8 })
		if h.rule then
			make("Frame", { Name = "Rule", Size = UDim2.fromOffset(width * 0.42, 6), Position = UDim2.fromOffset(28, tall + 18), BackgroundColor3 = Color3.fromHex(h.rule), BorderSizePixel = 0, ZIndex = 7 }, plate.body)
		end
		window.header = word
	end
end

--[[
	A window: { title, icon, size = Vector2, tabs = { { "Weapons", "sword" }, ... }, dim, onClose, onTab }.
	`body` is a scroll body for your own things, `inside` its width. Methods: open(), close(), tab(i).
	The theme decides how it comes in: pop, drop, slide, roll or wipe.
]]
function UiKit:window(o: { [string]: any }): any
	local theme, motion = self.theme, self.motion
	o.size = o.size or Vector2.new(620, 480)
	local size: Vector2 = o.size
	local place = o.position or UDim2.new(0.5, 0, 0.5, 14)
	local shade = make("TextButton", { Name = "Shade", Size = UDim2.fromScale(1, 1), BackgroundColor3 = Color3.fromHex(theme.colours.dark), BackgroundTransparency = 1, BorderSizePixel = 0, Text = "", AutoButtonColor = false, Selectable = false, Visible = false, ZIndex = 19 }, self.root)
	local plate = self:plate(self.root, { role = "panel", name = o.title, size = UDim2.fromOffset(size.X, size.Y), position = place, anchor = MIDDLE, z = 20, tall = size.Y, glow = theme.glow and theme.glow[1] })
	plate.frame.Visible = false
	plate.plate.Active = true
	local window: any = { frame = plate.frame, plate = plate, shown = false }
	header(self, window, plate, o)

	local h = theme.header
	local top = if h.style == "ribbon" then h.height * 0.62 elseif h.style == "bare" and h.turn then h.height * 0.5 elseif h.rule then h.height + 34 else h.height + 12 - (h.over or 0)
	local pad = if theme.shape == "torn" then 60 elseif theme.lean then 18 + theme.lean else 18
	if o.tabs then
		local row = make("Frame", clear({ Name = "Tabs", Size = UDim2.new(1, -pad * 2, 0, 44), Position = UDim2.fromOffset(pad, top), ZIndex = 7 }), plate.body)
		make("UIListLayout", { FillDirection = Enum.FillDirection.Horizontal, Padding = UDim.new(0, 10), SortOrder = Enum.SortOrder.LayoutOrder }, row)
		window.tabs = {}
		for i, tab in o.tabs do
			window.tabs[i] = self:button(row, { text = tab[1], icon = tab[2], paint = "second", order = i, size = UDim2.new(1 / #o.tabs, -10 * (#o.tabs - 1) / #o.tabs, 0, 44), words = theme.words.text, onClick = function()
				window:tab(i)
			end })
		end
		top += 54
	end
	-- A ScrollingFrame clips, so its edge leaves room for the ink of what is inside.
	window.body = make("ScrollingFrame", clear({
		Name = "Scroll", Position = UDim2.fromOffset(pad - 8, top), Size = UDim2.new(1, -pad * 2 + 16, 1, -top - 16), ZIndex = 7,
		CanvasSize = UDim2.new(), AutomaticCanvasSize = Enum.AutomaticSize.Y, ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 6, ScrollBarImageColor3 = Color3.fromHex(tone(theme.colours.accent, 0.2)), ElasticBehavior = Enum.ElasticBehavior.WhenScrollable,
	}), plate.body)
	make("UIPadding", { PaddingLeft = UDim.new(0, 8), PaddingRight = UDim.new(0, 8), PaddingTop = UDim.new(0, 8), PaddingBottom = UDim.new(0, 10) }, window.body)
	window.inside = size.X - pad * 2

	local cross = self:iconButton(plate.body, { icon = "close", name = "Close", side = 54, paint = theme.close.paint, turn = theme.close.turn, position = UDim2.new(1, if theme.lean then -10 else -16, 0, if h.style == "bar" then h.height / 2 - h.over else 12), anchor = MIDDLE, z = 30, onClick = function()
		window:close()
	end })
	window.cross = cross

	local far = if motion.open == "drop" then UDim2.fromOffset(0, -720) elseif motion.open == "slide" then UDim2.fromOffset(960, 0) else UDim2.new()
	local feel = { f = motion.f, z = motion.z, steps = motion.steps }
	local flat = if motion.open == "roll" then UDim2.fromOffset(size.X, 6) elseif motion.open == "wipe" then UDim2.fromOffset(20, size.Y) else nil

	function window.open(_: any): ()
		if window.shown then
			return
		end
		window.shown = true
		table.insert(self.windows, window)
		shade.Visible, plate.frame.Visible = o.dim ~= false, true
		Motion.to(shade, { BackgroundTransparency = 0.45 }, { f = 2, z = 1 })
		self.sound("open")
		if flat then
			plate.plate.ClipsDescendants, plate.frame.Size = true, flat
			Motion.to(plate.frame, { Size = UDim2.fromOffset(size.X, size.Y) }, { f = motion.f, z = math.max(motion.z, 0.9), steps = motion.steps, done = function()
				plate.plate.ClipsDescendants = false
			end })
		elseif motion.open == "pop" then
			plate.zoom.Scale = 0.6
			Motion.to(plate.zoom, { Scale = 1 }, feel)
		else
			plate.frame.Position = place + far
			Motion.to(plate.frame, { Position = place }, feel)
		end
		if UserInputService.PreferredInput == Enum.PreferredInput.Gamepad then
			GuiService.SelectedObject = window.first or cross.plate.plate
		end
	end
	function window.close(_: any): ()
		if not window.shown then
			return
		end
		window.shown = false
		local at = table.find(self.windows, window)
		if at then
			table.remove(self.windows, at)
		end
		if GuiService.SelectedObject and GuiService.SelectedObject:IsDescendantOf(plate.frame) then
			GuiService.SelectedObject = nil
		end
		self.sound("close")
		Motion.to(shade, { BackgroundTransparency = 1 }, { f = 4, z = 1, done = function()
			shade.Visible = window.shown and o.dim ~= false
		end })
		local quick = { f = 3.4, z = 1, steps = motion.steps, done = function()
			plate.frame.Visible = window.shown
			plate.zoom.Scale = 1
		end }
		if flat then
			plate.plate.ClipsDescendants = true
			Motion.to(plate.frame, { Size = flat }, quick)
		elseif motion.open == "pop" then
			Motion.to(plate.zoom, { Scale = 0.001 }, quick)
		else
			Motion.to(plate.frame, { Position = place + far }, quick)
		end
		if o.onClose then
			o.onClose()
		end
	end
	function window.tab(_: any, at: number): ()
		for i, tab in window.tabs or {} do
			tab.plate:recolour(self:paint(if i == at then "accent" else "second"))
		end
		if o.onTab then
			o.onTab(at)
		end
	end
	shade.Activated:Connect(function()
		window:close()
	end)
	self:hold(UserInputService.InputBegan:Connect(function(input)
		if input.KeyCode == Enum.KeyCode.ButtonB and self.windows[#self.windows] == window then
			window:close()
		end
	end), plate.frame)
	if window.tabs then
		window:tab(1)
	end
	return window
end

-- A grid for cards in a window or anywhere else: cell in units.
function UiKit:grid(parent: Instance, cell: Vector2, gap: number?): UIGridLayout
	return make("UIGridLayout", { CellSize = UDim2.fromOffset(cell.X, cell.Y), CellPadding = UDim2.fromOffset(gap or 12, gap or 12), SortOrder = Enum.SortOrder.LayoutOrder, HorizontalAlignment = Enum.HorizontalAlignment.Center }, parent)
end

-- { title, text, icon, yes, no, danger, onAnswer = function(yes: boolean) }
function UiKit:dialog(o: { [string]: any }): any
	local answered = false
	local box: any
	local function answer(yes: boolean): ()
		if not answered then
			answered = true
			if yes then
				self.sound("confirm")
			end
			box:close()
			if o.onAnswer then
				o.onAnswer(yes)
			end
		end
	end
	box = self:window({ title = o.title, icon = o.icon, size = Vector2.new(520, 320), onClose = function()
		answer(false)
	end })
	box.body.Visible = false
	local side = if self.theme.shape == "torn" then 70 else 40
	self:text(box.plate.body, { text = o.text or "", wrap = true, align = "Center", box = UDim2.new(1, -side * 2, 1, -190), position = UDim2.fromOffset(side, 96), on = self.theme.paper })
	local yes = self:button(box.plate.body, { text = o.yes or "OK", paint = if o.danger then "bad" else "good", main = true, size = UDim2.fromOffset(200, 58), position = UDim2.new(if o.no then 0.72 else 0.5, 0, 1, -56), anchor = MIDDLE, z = 8, onClick = function()
		answer(true)
	end })
	if o.no then
		self:button(box.plate.body, { text = o.no, paint = "second", size = UDim2.fromOffset(200, 58), position = UDim2.new(0.28, 0, 1, -56), anchor = MIDDLE, z = 8, onClick = function()
			answer(false)
		end })
	end
	box.first = yes.plate.plate
	box:open()
	return box
end

-- --- things on offer -------------------------------------------------------------------------

-- { name, icon or image, rarity, price, currency, note, locked, onClick }: one thing in a grid.
function UiKit:card(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local tones = theme.rarity[o.rarity or "common"] or theme.rarity.common
	local paint = if theme.shape == "pixel" or theme.shape == "torn" or theme.shape == "sheet" then theme.card else { tones[1], tones[2], tone(tones[2], -0.45) }
	local plate = self:plate(parent, { role = "card", tap = true, name = o.name, paint = paint, line = tones[1], size = o.size, order = o.order, lean = 78, tall = 170, glow = if o.glow then tones[1] else nil })
	local body, words = plate.body, self:wordsOn(paint)
	if theme.shape == "sheet" or theme.shape == "pixel" or theme.shape == "torn" then -- rarity as a line below
		make("Frame", { Name = "Rarity", Size = UDim2.new(1, if theme.pixel then -4 * theme.pixel else 0, 0, theme.pixel or 4), Position = UDim2.new(0.5, 0, 1, if theme.pixel then -2 * theme.pixel else 0), AnchorPoint = Vector2.new(0.5, 1), BackgroundColor3 = Color3.fromHex(tones[1]), BorderSizePixel = 0, ZIndex = 7 }, body)
	end
	local art: any
	if o.image then
		art = make("ImageLabel", clear({ Name = "Art", Image = o.image, ScaleType = Enum.ScaleType.Fit, Size = UDim2.new(1, -20, 0.62, 0), Position = UDim2.fromScale(0.5, 0.36), AnchorPoint = MIDDLE, ZIndex = 6 }), body)
	else
		art = self:icon(body, o.icon or "star", { size = UDim2.fromScale(0.62, 0.62), position = UDim2.fromScale(0.5, 0.37), tint = words, look = o.look })
		make("UIAspectRatioConstraint", { AspectRatio = 1 }, art)
	end
	if type(o.locked) ~= "string" then
		self:text(body, { text = o.name or "", style = "number", size = theme.words.text, align = "Center", box = UDim2.new(1, -12, 0, 26), position = UDim2.new(0, 6, 1, if o.price then -56 else -34), on = paint, z = 8 })
	end
	if o.price then
		self:price(body, o.price, { currency = o.currency, position = UDim2.new(0.5, 0, 1, -19), on = paint })
	end
	if o.locked then
		plate:veil(theme.colours.dark, 0.25)
		body.ZIndex = 6
		local shut = make("Frame", clear({ Name = "Locked", Size = UDim2.fromScale(1, 1), ZIndex = 8 }), plate.plate)
		self:icon(shut, "lock", { size = UDim2.fromOffset(44, 44), position = UDim2.fromScale(0.5, 0.42), tint = "#ffffff" })
		if type(o.locked) == "string" then
			self:text(shut, { text = o.locked, style = "small", align = "Center", box = UDim2.new(1, -12, 0, 24), position = UDim2.new(0, 6, 1, -40), colour = "#ffffff" })
		end
	end
	plate.art = art
	plate.pick = function(_: any, yes: boolean): ()
		local old = plate.plate:FindFirstChild("Picked")
		if old then
			old:Destroy()
		end
		if yes then
			local ring = make("Frame", clear({ Name = "Picked", Size = UDim2.fromScale(1, 1), ZIndex = 11 }), plate.plate)
			if theme.corner > 0 then
				make("UICorner", { CornerRadius = UDim.new(0, theme.corner) }, ring)
			end
			self:stroke(ring, if theme.shape == "sheet" then theme.header.rule else theme.colours.bright or "#ffffff", theme.pixel or 4)
			plate:sweep()
		end
	end
	self:lively(plate, o.onClick)
	return plate
end

-- A price: the icon of the currency and the number, side by side.
function UiKit:price(parent: Instance, amount: any, o: { [string]: any }): any
	local tall = o.tall or 24
	local words = if type(amount) == "number" then UiKit.commas(amount) else tostring(amount)
	local wide = tall * (1.2 + #words * (if self.theme.shape == "pixel" then 0.86 else 0.62))
	local row = make("Frame", clear({ Name = "Price", Size = UDim2.fromOffset(wide, tall), Position = o.position, AnchorPoint = MIDDLE, ZIndex = 8 }), parent)
	self:icon(row, o.currency or "gem", { size = UDim2.fromOffset(tall, tall), position = UDim2.new(0, tall / 2, 0.5, 0), look = "icons-sticker" })
	return self:text(row, { text = words, style = "number", size = tall * (if self.theme.shape == "pixel" then 0.66 else 0.84), box = UDim2.new(1, -tall * 1.2, 1, 0), position = UDim2.fromOffset(tall * 1.2, 0), on = o.on })
end

-- A wide offer with its own colour: { title, note, icon, paint, price, was, time, size, onBuy }.
function UiKit:offer(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local paint = if o.paint then self:paint(o.paint) else theme.card
	local size: UDim2 = o.size or UDim2.new(1, 0, 0, 150)
	local tall = size.Y.Offset
	local plate = self:plate(parent, { role = "card", name = o.title, paint = paint, size = size, position = o.position, order = o.order, tall = tall, glow = if o.glow then paint[1] else nil })
	local art = math.min(tall * 0.74, 170)
	self:icon(plate.body, o.icon or "gift", { size = UDim2.fromOffset(art, art), position = UDim2.new(0, art * 0.56 + (theme.lean or 0), 0.5, 0), z = 8 })
	local left = art * 1.1 + (theme.lean or 0)
	self:text(plate.body, { text = o.title, style = "head", size = math.min(theme.words.head * 1.1, tall * 0.28), box = UDim2.new(1, -left - 14, 0, tall * 0.34), position = UDim2.fromOffset(left, tall * 0.08), on = paint })
	if o.note then
		self:text(plate.body, { text = o.note, size = theme.words.text, box = UDim2.new(1, -left - 14, 0, tall * 0.18), position = UDim2.fromOffset(left, tall * 0.41), on = paint })
	end
	if o.time then
		self:icon(plate.body, "clock", { size = UDim2.fromOffset(22, 22), position = UDim2.new(0, left + 11, 1, -tall * 0.2), look = "icons-flat", tint = self:wordsOn(paint) })
		plate.time = self:text(plate.body, { text = o.time, style = "number", size = theme.words.small, box = UDim2.new(1, -left - 28 - math.clamp(tall * 0.8, 110, 170) - 18, 0, 26), position = UDim2.new(0, left + 28, 1, -tall * 0.2 - 13), on = paint })
	end
	local wide = math.clamp(tall * 0.8, 110, 170)
	plate.buy = self:button(plate.body, { text = if type(o.price) == "number" then UiKit.commas(o.price) else o.price, icon = o.currency or "gem", paint = "good", main = o.main, size = UDim2.fromOffset(wide, math.clamp(tall * 0.32, 40, 58)), position = UDim2.new(1, -12, 1, -12 - theme.lip), anchor = Vector2.new(1, 1), z = 9, onClick = o.onBuy })
	return plate
end

-- --- numbers and bars ------------------------------------------------------------------------

-- Rolls a text from its last number to a new one and lets it jump a little.
function UiKit:counter(label: any, start: number?, show: ((number) -> string)?): any
	local now, stop = start or 0, nil :: (() -> ())?
	local format = show or UiKit.commas
	local zoom = make("UIScale", {}, label.frame)
	label:set(format(now))
	local counter = {}
	function counter.set(_: any, value: number, seconds: number?): ()
		local from = now
		if stop then
			stop()
		end
		if value > from and not Motion.reduced() then
			Motion.stop(zoom)
			zoom.Scale = 1.16
			Motion.to(zoom, { Scale = 1 }, { f = 3, z = 0.4 })
		end
		stop = Motion.run(if Motion.reduced() then 0 else seconds or 0.6, function(p)
			now = from + (value - from) * Motion.out(p)
			label:set(format(now))
		end, 0, function()
			now = value
		end)
	end
	function counter.value(_: any): number
		return now
	end
	label.frame.Destroying:Once(function()
		if stop then
			stop()
		end
	end)
	return counter
end

--[[
	A bar: { value, max, paint, size, text, icon, show = function(value, max) }.
	set(value): the colour jumps at once, a white rest behind it follows 0.25 s later.
]]
function UiKit:bar(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local wish = o.paint or "chrome" -- a style may bring bars of its own for these names
	local usual = ({ chrome = "good", health = "bad", mana = "info", stamina = "good" } :: { [any]: string })[wish] or wish
	local paint = if theme.bars and theme.bars[wish] then theme.bars[wish] else self:paint(usual)
	local size: UDim2 = o.size or UDim2.fromOffset(280, 30)
	local thick = math.min(4, size.Y.Offset * 0.16)
	local frame = make("Frame", { Name = o.name or "Bar", Size = size, Position = o.position, AnchorPoint = o.anchor, LayoutOrder = o.order, BackgroundColor3 = Color3.fromHex(if theme.shape == "sheet" then "#c9cad0" else theme.colours.dark), BackgroundTransparency = if theme.shape == "sheet" then 0 else 0.25, BorderSizePixel = 0, ZIndex = o.z or 6 }, parent)
	local round = UDim.new(if theme.shape == "round" and theme.corner > 0 or theme.shape == "slant" then 0.3 else 0, if theme.shape == "cut" then theme.corner else 0)
	make("UICorner", { CornerRadius = round }, frame)
	if theme.ink[2] > 0 then
		self:stroke(frame, theme.ink[1], theme.ink[2] * 0.8)
	elseif theme.shape == "torn" then
		self:stroke(frame, "#3a5a9e", 1.5)
	end
	local track = make("Frame", clear({ Name = "Track", Size = UDim2.new(1, -2 * thick, 1, -2 * thick), Position = UDim2.fromOffset(thick, thick) }), frame)
	local function strip(name: string, z: number): any
		local made = make("Frame", { Name = name, Size = UDim2.fromScale(0, 1), BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = z }, track)
		make("UICorner", { CornerRadius = round }, made)
		return made
	end
	local rest, front = strip("Rest", 1), strip("Front", 2)
	gradient(front, paint)
	if theme.glow then
		fx.glow(front, tone(paint[1], 0.1), 10, 0.45)
	end
	if theme.layers.gloss then
		make("Frame", { Name = "Shine", Size = UDim2.fromScale(1, 0.4), BackgroundColor3 = Color3.new(1, 1, 1), BackgroundTransparency = 0.7, BorderSizePixel = 0, ZIndex = 3 }, front)
	end
	local label = if o.text or o.show then self:text(frame, { style = "number", size = size.Y.Offset * 0.62, align = "Center", box = UDim2.fromScale(1, 1), z = 9, text = o.text, on = paint }) else nil
	local max, value = o.max or 1, 0
	local bar = { frame = frame, label = label, front = front }
	function bar.set(_: any, new: number, still: boolean?): ()
		value = math.clamp(new, 0, max)
		local goal = UDim2.fromScale(value / max, 1)
		if still then
			front.Size, rest.Size = goal, goal
		else
			Motion.to(front, { Size = goal }, { f = 3.4, z = 0.8, steps = self.motion.steps })
			Motion.to(rest, { Size = goal }, { f = 2, z = 1, delay = 0.25, steps = self.motion.steps })
		end
		if label and o.show then
			label:set(o.show(value, max))
		end
	end
	bar:set(o.value or 0, true)
	return bar
end

-- A line of the HUD: icon, name, number and bar: { icon, name, value, max, paint, width }.
function UiKit:meter(parent: Instance, o: { [string]: any }): any
	local width, words = o.width or 320, self.theme.words
	local frame = make("Frame", clear({ Name = o.name or "Meter", Size = UDim2.fromOffset(width, 58), Position = o.position, AnchorPoint = o.anchor, LayoutOrder = o.order, ZIndex = o.z or 6 }), parent)
	local left = 0
	if o.icon then
		local tile = self:plate(frame, { role = "slot", size = UDim2.fromOffset(52, 52), position = UDim2.fromOffset(0, 3), layers = false })
		self:icon(tile.body, o.icon, { size = UDim2.fromScale(0.74, 0.74), position = UDim2.fromScale(0.5, 0.5), look = "icons-sticker" })
		left = 64
	end
	self:text(frame, { text = o.name or "", size = words.text, box = UDim2.new(0.6, -left, 0, 26), position = UDim2.fromOffset(left, 0) })
	local number = self:text(frame, { style = "number", size = words.text, align = "Right", box = UDim2.new(0.4, 0, 0, 26), position = UDim2.fromScale(0.6, 0), colour = self.theme.colours.gold })
	local bar = self:bar(frame, { paint = o.paint, max = o.max, value = o.value, size = UDim2.new(1, -left, 0, 20), position = UDim2.fromOffset(left, 31) })
	local meter = { frame = frame, bar = bar }
	function meter.set(_: any, value: number): ()
		bar:set(value)
		number:set(UiKit.commas(value))
	end
	number:set(UiKit.commas(o.value or 0))
	return meter
end

-- { icon, value, paint, short, onAdd }: money in the corner, with a plus that opens the shop.
function UiKit:currency(parent: Instance, o: { [string]: any }): any
	local width = o.width or 210
	local frame = make("Frame", clear({ Name = o.icon, Size = UDim2.fromOffset(width, 46), Position = o.position, AnchorPoint = o.anchor, LayoutOrder = o.order, ZIndex = o.z or 6 }), parent)
	local back = make("Frame", { Name = "Back", Size = UDim2.new(1, -20, 0, 32), Position = UDim2.new(0, 20, 0.5, 0), AnchorPoint = Vector2.new(0, 0.5), BackgroundColor3 = Color3.fromHex(self.theme.colours.dark), BackgroundTransparency = 0.45, BorderSizePixel = 0 }, frame)
	make("UIGradient", { Transparency = NumberSequence.new(0, if o.onAdd then 0.2 else 1) }, back)
	local pic = self:icon(frame, o.icon, { size = UDim2.fromOffset(46, 46), position = UDim2.new(0, 23, 0.5, 0), z = 7, look = "icons-sticker" })
	local label = self:text(frame, { style = "number", size = self.theme.words.money or self.theme.words.head * 0.94, box = UDim2.new(1, if o.onAdd then -98 else -58, 1, 0), position = UDim2.fromOffset(54, 0), colour = if self.theme.shape == "sheet" then "#ffffff" else self.theme.colours.gold })
	local roll = self:counter(label, o.value or 0, if o.short then UiKit.short else nil)
	if o.onAdd then
		self:iconButton(frame, { icon = "plus", paint = "good", side = 36, position = UDim2.new(1, -18, 0.5, 0), anchor = MIDDLE, onClick = o.onAdd })
	end
	local money = { frame = frame, icon = pic }
	function money.set(_: any, value: number): ()
		local gain = value - roll:value()
		roll:set(value)
		if gain > 0 then
			self.sound("coin")
		end
		if gain > 0 and not Motion.reduced() then -- "+120" rises out of the number
			local plus = self:text(frame, { text = "+" .. (if o.short then UiKit.short(gain) else UiKit.commas(gain)), style = "number", size = self.theme.words.text, box = UDim2.fromOffset(120, 26), position = UDim2.fromOffset(60, -8), colour = self.theme.colours.good, z = 12 })
			Motion.run(0.9, function(p)
				plus.frame.Position = UDim2.fromOffset(60, -8 - 34 * Motion.out(p))
				plus.face.TextTransparency = math.max(0, p * 2 - 1)
			end, 0, function()
				plus.frame:Destroy()
			end)
		end
	end
	return money
end

-- --- hotbar, messages, hints -----------------------------------------------------------------

-- { slots, side, onPick }: keys 1 to 9, bumpers of a gamepad. set(i, { icon, count }), pick(i).
function UiKit:hotbar(parent: Instance, o: { [string]: any }): any
	local count, side, theme = o.slots or 7, o.side or 68, self.theme
	local frame = make("Frame", clear({ Name = "Hotbar", Size = UDim2.fromOffset(count * (side + 8), side), Position = o.position or UDim2.new(0.5, 0, 1, -14), AnchorPoint = o.anchor or Vector2.new(0.5, 1), ZIndex = o.z or 6 }), parent)
	make("UIListLayout", { FillDirection = Enum.FillDirection.Horizontal, Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder, HorizontalAlignment = Enum.HorizontalAlignment.Center }, frame)
	local bar: any = { frame = frame, slots = {}, picked = 0 }
	for i = 1, count do
		local slot = self:plate(frame, { role = "slot", tap = true, name = `Slot{i}`, size = UDim2.fromOffset(side, side), order = i })
		self:text(slot.body, { text = i, style = "small", box = UDim2.fromOffset(20, 20), position = UDim2.fromOffset(6, 3), colour = theme.colours.bright or "#ffffff", z = 9 })
		self:lively(slot, function()
			bar:pick(i)
		end)
		bar.slots[i] = slot
	end
	function bar.set(_: any, i: number, item: any): ()
		local body = bar.slots[i].body
		for _, name in { "Item", "Count" } do
			local old = body:FindFirstChild(name)
			if old then
				old:Destroy()
			end
		end
		if item then
			local pic = self:icon(body, item.icon, { size = UDim2.fromScale(0.72, 0.72), position = UDim2.fromScale(0.5, 0.52), look = "icons-sticker" })
			pic.Name = "Item"
			if item.count and item.count > 1 then
				self:text(body, { name = "Count", text = item.count, style = "number", size = theme.words.small, align = "Right", box = UDim2.new(1, -8, 0, 22), position = UDim2.new(0, 0, 1, -24), z = 9, colour = theme.colours.bright or "#ffffff" })
			end
		end
	end
	function bar.pick(_: any, i: number): ()
		bar.picked = if bar.picked == i then 0 else i
		for n, slot in bar.slots do
			local on = n == bar.picked
			local ring = slot.plate:FindFirstChild("Ring")
			if on and not ring then
				local made = make("Frame", clear({ Name = "Ring", Size = UDim2.fromScale(1, 1), ZIndex = 8 }), slot.plate)
				if theme.corner > 0 then
					make("UICorner", { CornerRadius = UDim.new(0, theme.corner) }, made)
				end
				self:stroke(made, if theme.shape == "sheet" then theme.header.rule else theme.colours.bright or "#ffffff", theme.pixel or 4)
			elseif ring and not on then
				ring:Destroy()
			end
			Motion.to(slot.plate, { Position = UDim2.new(0.5, 0, 0.5, if on then -8 else 0) }, { f = 3.4, z = 0.5, steps = self.motion.steps })
		end
		if o.onPick then
			o.onPick(bar.picked)
		end
	end
	self:hold(UserInputService.InputBegan:Connect(function(input, taken)
		if taken then
			return
		end
		local number = input.KeyCode.Value - Enum.KeyCode.One.Value + 1
		if number >= 1 and number <= math.min(count, 9) then
			self.sound("press")
			bar:pick(number)
		elseif input.KeyCode == Enum.KeyCode.ButtonR1 then
			bar:pick(bar.picked % count + 1)
		elseif input.KeyCode == Enum.KeyCode.ButtonL1 then
			bar:pick((bar.picked - 2) % count + 1)
		end
	end), frame)
	return bar
end

-- A short message below the upper edge: { text, icon, paint, seconds, sound }. Three at most.
function UiKit:toast(o: { [string]: any }): any
	local list: { any } = self.toasts
	local text = tostring(o.text)
	local width = math.clamp(110 + #text * self.theme.words.text * 0.66, 240, 640)
	local plate = self:plate(self.root, { role = "button", name = "Toast", paint = self:paint(o.paint or "second"), size = UDim2.fromOffset(width, 54), position = UDim2.new(0.5, 0, 0, -80), anchor = Vector2.new(0.5, 0), z = 50, tall = 54 })
	local left = 18
	if o.icon then
		self:icon(plate.body, o.icon, { size = UDim2.fromOffset(42, 42), position = UDim2.new(0, 34, 0.5, 0), tint = self:wordsOn(plate.paint) })
		left = 62
	end
	self:text(plate.body, { text = text, box = UDim2.new(1, -left - 16, 1, -self.theme.lip), position = UDim2.fromOffset(left, 0), align = if o.icon then "Left" else "Center", on = plate.paint })
	local function settle(): ()
		for i, other in list do
			Motion.to(other.frame, { Position = UDim2.new(0.5, 0, 0, 16 + (i - 1) * 62) }, { f = 2.8, z = 0.55, steps = self.motion.steps })
		end
	end
	local gone = false
	local function away(): ()
		if gone or not plate.frame.Parent then
			return
		end
		gone = true
		local at = table.find(list, plate)
		if at then
			table.remove(list, at)
		end
		settle()
		Motion.to(plate.frame, { Position = UDim2.new(0.5, 0, 0, -90) }, { f = 3, z = 1, done = function()
			plate.frame:Destroy()
		end })
	end
	plate.away = away
	table.insert(list, 1, plate)
	self.sound(o.sound or "notify")
	if #list > 3 then
		list[#list].away()
	end
	settle()
	plate:sweep(0.6, 0.35)
	local stop = Motion.run(o.seconds or 3, function() end, 0, away)
	plate.frame.Destroying:Once(stop)
	return plate
end

-- A hint above `target` after 0.35 s of hover, at once on selection, on a long press by touch.
function UiKit:tooltip(target: GuiObject, words: string | () -> string): ()
	local tip: any, wait = nil, nil :: (() -> ())?
	local function hide(): ()
		if wait then
			wait()
			wait = nil
		end
		if tip then
			tip.frame:Destroy()
			tip = nil
		end
	end
	local function show(): ()
		hide()
		local text = if type(words) == "function" then words() else words
		local size, space = self.theme.words.text, self:space()
		local wide = math.min(#text * size * 0.62 + 36, 320)
		local lines = math.ceil(#text * size * 0.62 / math.max(1, wide - 36))
		local tall = lines * size * 1.35 + 22
		local at = (target.AbsolutePosition - self.root.AbsolutePosition) / self.scale
		local x = math.clamp(at.X + target.AbsoluteSize.X / self.scale / 2, wide / 2 + 8, math.max(wide / 2 + 8, space.X - wide / 2 - 8))
		local above = at.Y - tall - 12 > 0
		tip = self:plate(self.root, { role = "button", name = "Tooltip", paint = { self.theme.colours.dark }, layers = false, size = UDim2.fromOffset(wide, tall), position = UDim2.fromOffset(x, if above then at.Y - 10 else at.Y + target.AbsoluteSize.Y / self.scale + 10), anchor = Vector2.new(0.5, if above then 1 else 0), z = 55, tall = tall })
		self:text(tip.body, { text = text, wrap = true, align = "Center", box = UDim2.new(1, -24, 1, 0), position = UDim2.fromOffset(12, 0), colour = "#ffffff" })
		tip.zoom.Scale = 0.7
		Motion.to(tip.zoom, { Scale = 1 }, { f = 3.6, z = 0.6 })
	end
	target.MouseEnter:Connect(function()
		hide()
		wait = Motion.run(0.35, function() end, 0, show)
	end)
	target.MouseLeave:Connect(hide)
	target.SelectionGained:Connect(show)
	target.SelectionLost:Connect(hide)
	target.TouchLongPress:Connect(show)
	target.Destroying:Once(hide)
end

-- --- settings --------------------------------------------------------------------------------

function UiKit:toggle(parent: Instance, o: { [string]: any }): any
	local on = o.value == true
	local plate = self:plate(parent, { role = "button", tap = true, name = o.name or "Toggle", layers = false, paint = self:paint(if on then "good" else "second"), size = UDim2.fromOffset(84, 44), position = o.position, anchor = o.anchor, order = o.order, tall = 44, z = o.z })
	local square = self.theme.shape == "pixel" or self.theme.shape == "sheet" or self.theme.shape == "slab"
	local knob = make("Frame", { Name = "Knob", Size = UDim2.fromOffset(32, 32), Position = UDim2.new(0, if on then 60 else 24, 0.5, 0), AnchorPoint = MIDDLE, BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = 8 }, plate.body)
	make("UICorner", { CornerRadius = UDim.new(if square then 0 else 0.5, 0) }, knob)
	local toggle = { frame = plate.frame, plate = plate }
	function toggle.set(_: any, yes: boolean): ()
		on = yes
		plate:recolour(self:paint(if on then "good" else "second"))
		Motion.to(knob, { Position = UDim2.new(0, if on then 60 else 24, 0.5, 0) }, { f = 3.4, z = 0.6, steps = self.motion.steps })
	end
	self:lively(plate, function()
		toggle:set(not on)
		if o.onChange then
			o.onChange(on)
		end
	end)
	return toggle
end

-- { min, max, step, value, width, onChange }: dragged, or left and right while it is selected.
function UiKit:slider(parent: Instance, o: { [string]: any }): any
	local min, max, step = o.min or 0, o.max or 1, o.step or 0.05
	local bar = self:bar(parent, { name = o.name or "Slider", value = 0, max = max - min, paint = o.paint or "accent", size = UDim2.fromOffset(o.width or 280, 26), position = o.position, anchor = o.anchor, order = o.order, z = o.z })
	local knob = self:plate(bar.frame, { role = "button", tap = true, name = "Knob", paint = { "#ffffff", "#dfe3ec" }, layers = false, size = UDim2.fromOffset(34, 42), position = UDim2.fromScale(0, 0.5), anchor = MIDDLE, z = 10, tall = 42 })
	local value, dragging = min, false
	local slider = { frame = bar.frame, knob = knob }
	function slider.set(_: any, new: number, quiet: boolean?): ()
		local snapped = math.clamp(math.round((new - min) / step) * step + min, min, max)
		local changed = snapped ~= value
		value = snapped
		bar:set(value - min, true)
		knob.frame.Position = UDim2.fromScale((value - min) / (max - min), 0.5)
		if changed and not quiet then
			self.sound("tick")
			if o.onChange then
				o.onChange(value)
			end
		end
	end
	function slider.value(_: any): number
		return value
	end
	local function follow(input: InputObject): ()
		local box = bar.frame
		slider:set(min + (max - min) * math.clamp((input.Position.X - box.AbsolutePosition.X) / math.max(1, box.AbsoluteSize.X), 0, 1))
	end
	local function start(input: InputObject): ()
		if input.UserInputType == Enum.UserInputType.MouseButton1 or input.UserInputType == Enum.UserInputType.Touch then
			dragging = true
			follow(input)
		end
	end
	self:lively(knob)
	knob.plate.InputBegan:Connect(start)
	bar.frame.InputBegan:Connect(start)
	self:hold(UserInputService.InputChanged:Connect(function(input)
		if dragging and (input.UserInputType == Enum.UserInputType.MouseMovement or input.UserInputType == Enum.UserInputType.Touch) then
			follow(input)
		end
	end), bar.frame)
	self:hold(UserInputService.InputEnded:Connect(function(input)
		if input.UserInputType == Enum.UserInputType.MouseButton1 or input.UserInputType == Enum.UserInputType.Touch then
			dragging = false
		end
	end), bar.frame)
	self:hold(UserInputService.InputBegan:Connect(function(input)
		if GuiService.SelectedObject == knob.plate then
			if input.KeyCode == Enum.KeyCode.DPadRight then
				slider:set(value + step)
			elseif input.KeyCode == Enum.KeyCode.DPadLeft then
				slider:set(value - step)
			end
		end
	end), bar.frame)
	slider:set(o.value or min, true)
	return slider
end

-- --- the great moment ------------------------------------------------------------------------

--[[
	Shows what was won: { name, icon or image, rarity, title, sound, onDone }. The world goes dark, rays
	turn, the card comes from its back, light runs over it, stars stand on its corners. A click or
	2.6 s end it. Rare things may take longer than common ones; the kit only knows the colours.
]]
function UiKit:reward(o: { [string]: any }): any
	local theme = self.theme
	local tones = theme.rarity[o.rarity or "legendary"]
	local shade = make("TextButton", { Name = "Reward", Size = UDim2.fromScale(1, 1), BackgroundColor3 = Color3.fromHex(tone(tones[2], -0.82)), BackgroundTransparency = 1, BorderSizePixel = 0, Text = "", AutoButtonColor = false, ZIndex = 40 }, self.root)
	Motion.to(shade, { BackgroundTransparency = 0.2 }, { f = 3, z = 1 })
	local rays = self:picture(shade, "rays", { Size = UDim2.fromOffset(1500, 1500), Position = UDim2.fromScale(0.5, 0.46), AnchorPoint = MIDDLE, ImageColor3 = Color3.fromHex(tones[1]), ImageTransparency = 0.55, ZIndex = 1 })
	local stage = make("Frame", clear({ Name = "Stage", Size = UDim2.fromOffset(280, 330), Position = UDim2.fromScale(0.5, 0.45), AnchorPoint = MIDDLE, ZIndex = 3 }), shade)
	local zoom = make("UIScale", { Scale = 0.001 }, stage)
	local card = self:card(stage, { name = o.name, icon = o.icon, image = o.image, rarity = o.rarity or "legendary", glow = true, size = UDim2.fromScale(1, 1) })
	local title = self:text(shade, { text = o.title or "", style = "title", align = "Center", box = UDim2.new(0.8, 0, 0, theme.words.title * 1.5), position = UDim2.fromScale(0.5, 0.82), anchor = MIDDLE, z = 4, paint = if theme.letters.ink > 0 then { "#ffffff", tones[1] } else nil, colour = "#ffffff" })
	local rise = make("UIScale", { Scale = 0.001 }, title.frame)
	self.sound(o.sound or "reward")
	Motion.to(zoom, { Scale = 1 }, { f = 2, z = 0.45, steps = self.motion.steps })
	stage.Rotation = -14
	Motion.to(stage, { Rotation = 0 }, { f = 1.8, z = 0.4 })
	Motion.to(rise, { Scale = 1 }, { f = 2.6, z = 0.45, delay = 0.3 })
	card:shine(0)
	card:shine(1, { f = 1.6, z = 1, delay = 0.06 })
	card:sweep(0.6, 0.45)
	self:sparkles(stage, { { 0.03, 0.04, 90 }, { 0.98, 0.12, 60 }, { 0.95, 0.93, 80 }, { 0.05, 0.9, 50 } })
	local spin = if rays then Motion.loop(function(t)
		rays.Rotation = t * 14
	end) else nil
	local over = false
	local reward = { frame = shade, card = card }
	function reward.close(_: any): ()
		if over then
			return
		end
		over = true
		Motion.to(shade, { BackgroundTransparency = 1 }, { f = 4, z = 1 })
		Motion.to(rise, { Scale = 0.001 }, { f = 5, z = 1 })
		Motion.to(zoom, { Scale = 0.001 }, { f = 4, z = 1, done = function()
			shade:Destroy()
			if o.onDone then
				o.onDone()
			end
		end })
	end
	shade.Activated:Connect(function()
		reward:close()
	end)
	local stop = Motion.run(o.seconds or 2.6, function() end, 0, function()
		reward:close()
	end)
	shade.Destroying:Once(function()
		stop()
		if spin then
			spin()
		end
	end)
	return reward
end

UiKit.Motion = Motion
UiKit.Themes = Themes
UiKit.Assets = Assets

return UiKit
