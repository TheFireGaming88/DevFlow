--!strict
--[[
	UiKit: whole interfaces in ten styles from one set of components.

	local UiKit = require(script.Parent.UiKit)
	local ui = UiKit.new({ theme = "glossy-simulator", parent = player.PlayerGui })
	local shop = ui:window({ title = "Shop", icon = "cart", size = Vector2.new(620, 500) })
	shop:open()

	The board is 1280 x 720 units on every screen: `ui` scales it, keeps it inside the safe area,
	and gives phones larger targets. Every call returns a table with `frame` (the instance) and its
	own methods; destroying the instance ends its springs and connections, `ui:destroy()` ends all.
	Icons, studs and shapes the engine does not have come from Assets: upload them first, or
	UiKit.new stops and names the files. `draft = true` builds without them, under a red banner.
]]

local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local Assets = require(script.Parent.Assets)
local Motion = require(script.Parent.Motion)
local Themes = require(script.Parent.Themes)

export type Options = {
	parent: Instance,
	theme: (string | Themes.Theme)?,
	textures: { [string]: string }?, -- file in Assets -> "rbxassetid://...", when there is no ImageIds
	draft: boolean?, -- to judge a layout before the pictures are uploaded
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
	for i = 1, #list do -- a paint has named keys as well
		keys[i] = ColorSequenceKeypoint.new((i - 1) / (#list - 1), Color3.fromHex(list[i]))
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

-- The files of textures/ a style cannot do without.
function UiKit.needs(theme: Themes.Theme): { string }
	local files, layers = { "icons-1", "icons-2", "icons-3", "icons-big", "rays", "shapes" }, theme.layers
	for _, one in { "studs", "stars", "halftone" } do
		if layers[one] then
			table.insert(files, one)
		end
	end
	if theme.icons then
		table.insert(files, `icons-{theme.icons}`)
	end
	if theme.shape == "torn" then
		table.insert(files, "ink")
	end
	return files
end

function UiKit.new(options: Options): Ui
	local self: any = setmetatable({}, UiKit)
	self.theme = if type(options.theme) == "table" then options.theme else Themes[options.theme or "glossy-simulator"]
	assert(self.theme, `no theme {options.theme}`)
	self.motion = self.theme.motion
	self.name = if type(options.theme) == "string" then options.theme else self.theme.name
	self.sound = voice(self, options)
	self.ids = options.textures or {}
	local missing = Assets.missing(UiKit.needs(self.theme), self.ids)
	self.draft = options.draft == true
	if #missing > 0 and not self.draft then
		error(Assets.report(missing), 2)
	end
	self.links = {}
	self.toasts = {}
	self.windows = {}
	self.rooms = {} -- what every window does when the screen changes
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
	if #missing > 0 and self.owned then
		warn(Assets.report(missing))
		local banner = make("TextLabel", { Name = "Draft", Size = UDim2.new(1, 0, 0, 30), BackgroundColor3 = Color3.fromRGB(200, 0, 40), BorderSizePixel = 0, Text = `DRAFT: {#missing} pictures are not uploaded, see the output`, TextColor3 = Color3.new(1, 1, 1), TextSize = 20, FontFace = Font.new("rbxasset://fonts/families/Montserrat.json", Enum.FontWeight.Bold), ZIndex = 99 }, self.root)
		banner.Active = false
	end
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
	for _, image in self.root:GetDescendants() do -- strokes follow a UIScale, the ends of a slice do not
		if image:IsA("ImageLabel") and image:GetAttribute("Slice") then
			image.SliceScale = image:GetAttribute("Slice") * self.scale
		end
	end
	for _, room in self.rooms do
		room()
	end
end

-- The size of the screen in units of the board.
function UiKit:space(): Vector2
	return if self.owned then (self.gui.AbsoluteSize :: Vector2) / self.scale else self.board
end

function UiKit:id(name: string): string?
	local from = Assets.textures[name]
	return Assets.id(from and from.sheet or name, self.ids)
end

-- Units per pixel of the ends of a stretched picture.
function UiKit:slice(image: any, units: number): ()
	image:SetAttribute("Slice", units)
	image.SliceScale = units * self.scale
end

-- How large one unit is on the screen here, with every UIScale above.
function UiKit:unit(object: any): number
	local scale, at = 1, object
	while at and at ~= self.gui do
		local zoom = at:FindFirstChildOfClass("UIScale")
		scale *= if zoom then math.max(zoom.Scale, 0.001) else 1
		at = at.Parent
	end
	return scale
end

-- Repeats a picture every `wide` units; `tall` for one that is not square. The tiles are whole
-- from top to bottom, so that a button never ends in half a stud.
function UiKit:tile(image: any, wide: number, tall: number?): ()
	image.ScaleType = Enum.ScaleType.Tile
	local function lay(): ()
		local size: Vector2 = image.AbsoluteSize
		if size.X > 0 and size.Y > 0 then
			local shape = (tall or wide) / wide
			local rows = math.max(1, math.round(size.Y / self:unit(image) / (tall or wide)))
			local high = size.Y / rows
			image.TileSize = UDim2.fromScale(high / shape / size.X, 1 / rows)
		end
	end
	image:GetPropertyChangedSignal("AbsoluteSize"):Connect(lay)
	lay()
end

-- A paint: colours from light to dark, and with `line` the bright line inside the ink, with `foot`
-- the dark band below. The names a theme has in `paints` come ready made.
function UiKit:paint(name: any): any
	if type(name) == "table" then
		return name
	end
	local own = self.theme.paints and self.theme.paints[name or "accent"]
	if own then
		return own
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
		Thickness = units,
		ApplyStrokeMode = if o and o.text then Enum.ApplyStrokeMode.Contextual else Enum.ApplyStrokeMode.Border,
		BorderStrokePosition = if o and o.inside then Enum.BorderStrokePosition.Inner else Enum.BorderStrokePosition.Outer,
		LineJoinMode = if self.theme.corner > 0 or (o and o.text) then Enum.LineJoinMode.Round else Enum.LineJoinMode.Miter,
	})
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
		self:slice(made, 1)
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
			TextColor3 = Color3.fromHex(tint), TextSize = size, TextWrapped = true, TextScaled = not o.wrap,
			TextXAlignment = (Enum.TextXAlignment :: any)[o.align or "Left"], TextYAlignment = (Enum.TextYAlignment :: any)[o.level or "Center"],
		}), holder)
		if not o.wrap then -- the label is one line high, so TextScaled gives `size`, or less when the words are too wide
			local at = if o.level == "Top" then 0 elseif o.level == "Bottom" then 1 else 0.5
			label.Size, label.AnchorPoint, label.Position = UDim2.new(1, 0, 0, size * 1.04), Vector2.new(0, at), UDim2.new(0, 0, at, down)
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

-- How wide words are in units, from the widths of the letters in Themes.widths.
function UiKit:wide(words: string, size: number, style: string?): number
	local fonts = self.theme.fonts
	local face = fonts[style or "text"] or fonts.text
	local list, sum = Themes.widths[face.family .. (Enum.FontWeight :: any)[face.weight].Value], 0
	for i = 1, #words do
		local code = words:byte(i)
		if code < 128 or code >= 192 then -- the later bytes of a letter such as e with an accent count nothing
			local at = (code - 32) * 2 + 1
			sum += if list and code >= 32 and code < 127 then tonumber(list:sub(at, at + 1)) :: number else 64
		end
	end
	return sum / 100 * size * self:reading()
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

-- The look of things that are objects, not signs, such as money and what lies in the hotbar.
function UiKit:own(): string
	return if self.theme.icons == "pixel" then "pixel" else "colour"
end

-- look: "colour", "flat" (a white sign that takes `tint`) or "pixel"; from 96 units on the larger drawing.
function UiKit:icon(parent: Instance, name: string, o: { [string]: any }): GuiObject
	local size: UDim2 = o.size or UDim2.fromOffset(40, 40)
	local look = o.look or self.theme.icons or "colour"
	local cell = assert(Assets.icon(name, look, o.big or size.Y.Offset >= 96), `UiKit has no icon {name}: see icons.json`)
	local id = Assets.id(cell.sheet, self.ids)
	local made = make("ImageLabel", clear({ Name = name, Size = size, Position = o.position or UDim2.fromScale(0.5, 0.5), AnchorPoint = o.anchor or MIDDLE, ZIndex = o.z or 6, Rotation = o.turn, ImageTransparency = o.see }), parent)
	made.ImageRectOffset, made.ImageRectSize = cell.at, cell.size
	if look == "pixel" then
		made.ResampleMode = Enum.ResamplerMode.Pixelated
	end
	if id then
		made.Image = id
		made.ImageColor3 = if o.shade then Color3.fromHex(o.shade) elseif cell.sheet == "icons-flat" and o.tint then Color3.fromHex(o.tint) else Color3.new(1, 1, 1)
	else -- only in a draft
		made.BackgroundTransparency, made.BackgroundColor3 = 0.2, Color3.fromRGB(255, 0, 170)
	end
	return made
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
	local paint: { string } = o.paint or (if role == "panel" then theme.paper elseif role == "slot" then { theme.colours.dark } elseif role == "well" then theme.well or { tone(theme.paper[1], -0.45), tone(theme.paper[#theme.paper], -0.25) } else theme.card)
	local holder = make("Frame", clear({ Name = o.name or role, Size = o.size or UDim2.fromScale(1, 1), Position = o.position, AnchorPoint = o.anchor, LayoutOrder = o.order, ZIndex = o.z or 1 }), parent)
	local inner = make(if o.tap then "TextButton" else "Frame", clear({ Name = "Plate", Size = UDim2.fromScale(1, 1), Position = UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE, Rotation = o.turn }), holder)
	if o.tap then
		inner.Text, inner.AutoButtonColor = "", false
	end
	local zoom = make("UIScale", {}, inner)
	local texture = o.texture or (TEXTURES[theme.shape] and TEXTURES[theme.shape][role])
	local see = o.see or (if role == "panel" then theme.paperSee else nil) or (if role == "slot" then 0.35 else 0)
	local ink, corner = if o.ink == false then 0 else theme.ink[2] * (o.thin or 1), UDim.new(0, o.corner or theme.corner)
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

	local foot = if own or role == "panel" or role == "slot" or role == "well" or o.foot == false then 0 else theme.lip * math.min(1, (o.tall or 60) / 52)
	local base: any -- the outline of the whole; the colour ends above the foot
	if own then
		if ink > 0 and not coloured then
			local under = self:picture(inner, texture, { Name = "Ink", Size = UDim2.new(1, ink * 2, 1, ink * 2), Position = UDim2.fromOffset(-ink, -ink), ImageColor3 = Color3.fromHex(theme.ink[1]), ImageTransparency = see / 2, ZIndex = 1 })
			self:slice(under, slice)
		end
		local over = if texture == "torn-panel" then 0.24 elseif brush then 0.2 else 0 -- a brush reaches beyond
		fill = self:picture(inner, texture, { Name = "Fill", Size = UDim2.fromScale(1 + over, 1 + over * 1.4), Position = UDim2.fromScale(-over / 2, -over * 0.7), ImageTransparency = see, ZIndex = 2 })
		self:slice(fill, slice)
		base = fill
	else
		local round = (o.corner or theme.corner) > 0
		fill = make("Frame", { Name = "Fill", Size = UDim2.new(1, 0, 1, -foot), BackgroundColor3 = Color3.new(1, 1, 1), BackgroundTransparency = see, BorderSizePixel = 0, ZIndex = 2 }, inner)
		base = fill
		if foot > 0 then
			local dark = Color3.fromHex(paint.foot or tone(paint[#paint], -0.45))
			base = make("Frame", clear({ Name = "Base", Size = whole, ZIndex = 1 }), inner)
			if round then
				base.BackgroundColor3, base.BackgroundTransparency = dark, see
			else
				make("Frame", { Name = "Foot", Size = UDim2.new(1, 0, 0, foot), Position = UDim2.fromScale(0, 1), AnchorPoint = Vector2.new(0, 1), BackgroundColor3 = dark, BackgroundTransparency = see, BorderSizePixel = 0 }, base)
			end
		end
		if round then
			make("UICorner", { CornerRadius = corner }, fill)
			if base ~= fill then
				make("UICorner", { CornerRadius = corner }, base)
			end
		end
		if ink > 0 then
			self:stroke(base, theme.ink[1], ink).Transparency = o.inkSee or 0
		end
	end
	local fall = if coloured and own then nil else gradient(fill, paint, o.lean or (paint :: any).lean)

	-- what lies in the colour
	local layers, wanted = theme.layers, if o.layers == false or role == "slot" or role == "well" then {} else theme.layers
	local side = if own and Assets.textures[texture].lean then (Assets.textures[texture].lean + 1) * slice else ink * 0.5 -- clear of leaning ends
	local inset = UDim2.fromOffset(side, ink * 0.5)
	local inside = UDim2.new(1, -2 * side, 1, -ink - foot)
	if theme.corner == 0 and not own then
		inset, inside = UDim2.new(), UDim2.new(1, 0, 1, -foot)
	end
	-- the whole shape again in one colour: washes and veils that end where the plate ends
	local function sheet(name: string, colour: string, transparency: number, z: number): (any, string)
		if own and not coloured then
			local made = self:picture(inner, texture, { Name = name, ImageColor3 = Color3.fromHex(colour), ImageTransparency = transparency, ZIndex = z })
			self:slice(made, slice)
			return made, "ImageTransparency"
		end
		local made = make("Frame", { Name = name, Size = whole, BackgroundColor3 = Color3.fromHex(colour), BackgroundTransparency = transparency, BorderSizePixel = 0, ZIndex = z }, inner)
		if theme.corner > 0 then
			make("UICorner", { CornerRadius = corner }, made)
		end
		return made, "BackgroundTransparency"
	end
	if wanted.studs then
		local pitch = (o.pitch or (if role == "button" then theme.pitch[2] else theme.pitch[1])) * (o.grain or 1)
		local relief = self:picture(inner, "studs", { Size = inside, Position = inset, ImageTransparency = if role == "panel" then layers.floor or 0.6 else layers.studs, ZIndex = 3 })
		if relief then
			self:tile(relief, pitch)
		end
	end
	if wanted.stars and role == "panel" then
		local stars = self:picture(inner, "stars", { Size = inside, Position = inset, ImageColor3 = Color3.fromHex(theme.colours.second), ImageTransparency = layers.stars, ZIndex = 3 })
		if stars then
			self:tile(stars, 128, 104)
		end
	end
	if wanted.halftone and role ~= "button" and (role == "panel" or theme.shape ~= "slant" and theme.shape ~= "cut") then
		self:picture(inner, "halftone", { Size = inside, Position = inset, ImageColor3 = Color3.fromHex(if theme.shape == "sheet" then (if light(paint[1]) > 0.8 then theme.colours.dark else "#ffffff") else tone(paint[math.ceil(#paint / 2)], -0.45)), ImageTransparency = layers.halftone, ZIndex = 3 })
	end
	if wanted.bevel and role ~= "panel" then
		self:picture(inner, "bevel", { ImageTransparency = layers.bevel, ZIndex = 4 })
	end
	if wanted.gloss and (role ~= "panel" or theme.gloss == "back") then
		if theme.gloss == "bubble" then
			fx.bubble(inner, layers.gloss, corner, foot, (o.tall or 60))
		else
			fx.gloss(inner, if role == "panel" then layers.gloss + (1 - layers.gloss) * 0.6 else layers.gloss, inset, inside, corner, theme.gloss or (if theme.shape == "cut" or theme.shape == "slant" then "middle" else nil))
		end
	end
	-- the edge that catches the light
	local edge, lit = theme.edge, nil :: any
	if edge[1] > 0 and (not own or texture == "cut" or texture:sub(1, 5) == "slant") and theme.shape ~= "pixel" then
		local mid = paint[math.ceil(#paint / 2)]
		local own2 = o.line or (if role == "panel" then theme.rim else nil) or paint.line
		local shine = if type(own2) == "table" then own2 else { tone(own2 or mid, if own2 then 0.25 else edge[2]), tone(own2 or mid, if own2 then -0.1 else edge[3]) }
		if own then
			local rim = self:picture(inner, `{texture}-line`, { Name = "Edge", ZIndex = 4 })
			if rim then
				self:slice(rim, slice)
				lit = gradient(rim, shine)
			end
		else
			local rim = make("Frame", clear({ Name = "Edge", Size = UDim2.new(1, 0, 1, -foot), ZIndex = 4 }), inner)
			if corner.Offset > 0 then
				make("UICorner", { CornerRadius = corner }, rim)
			end
			local thread = self:stroke(rim, "#ffffff", edge[1] * (o.thin or 1), { inside = true })
			thread.Transparency = o.lineSee or 0
			lit = gradient(thread, shine)
		end
	elseif theme.shape == "pixel" and not own then
		self:stroke(make("Frame", clear({ Name = "Edge", Size = UDim2.new(1, -pixels, 1, -pixels), Position = UDim2.fromOffset(pixels / 2, pixels / 2), ZIndex = 4 }), inner), o.line or theme.bronze[2], pixels * 0.7)
	end
	if o.glow and own and texture:sub(1, 5) == "slant" then -- a shadow is a rectangle: leaning shapes bring their own light
		local out = 32 * (if texture == "slant" then slice else (o.tall or 400) / 400)
		local halo = self:picture(inner, if texture == "slant" then "slant-glow" else "slant-panel-glow", { Name = "Glow", Size = UDim2.new(1, out * 2, 1, out * 2), Position = UDim2.fromOffset(-out, -out), ImageColor3 = Color3.fromHex(o.glow), ImageTransparency = theme.glow and theme.glow[3] or 0.4, ZIndex = 0 })
		if halo then
			self:slice(halo, out / 32)
		end
	elseif o.glow and not (own and brush) then
		fx.glow(base, o.glow, theme.glow and theme.glow[2] or 16, theme.glow and theme.glow[3] or 0.4)
	elseif theme.shadow and role ~= "slot" then
		make("UIShadow", { Color = Color3.fromHex(theme.shadow[1]), BlurRadius = UDim.new(0, theme.shadow[2]), Transparency = theme.shadow[3], Offset = UDim2.fromOffset(theme.shadow[4] / 2, theme.shadow[4]) }, base)
	end
	local wash, washed = sheet("Wash", "#ffffff", 1, 5) -- for hover and flashes
	local body = make("Frame", clear({ Name = "Body", Size = UDim2.new(1, 0, 1, -foot), ZIndex = 6 }), inner)
	local plate = { frame = holder, plate = inner, body = body, zoom = zoom, fill = fill, paint = paint, foot = foot, inside = inside, inset = inset }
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
			fall.Color, fall.Rotation = sequence(list), o.lean or (list :: any).lean or 90
		end
		if lit and role ~= "panel" then
			local mid, line = list[math.ceil(#list / 2)], (list :: any).line
			lit.Color = sequence(if type(line) == "table" then line elseif line then { tone(line, 0.25), tone(line, -0.1) } else { tone(mid, edge[2]), tone(mid, edge[3]) })
		end
		local dark = Color3.fromHex((list :: any).foot or tone(list[#list], -0.45))
		if base ~= fill then
			(base:FindFirstChild("Foot") or base).BackgroundColor3 = dark
		end
	end
	return plate
end

-- --- effects ---------------------------------------------------------------------------------

-- A soft light around a shape. One a window and one a main button; more of it says nothing.
function fx.glow(object: GuiObject, colour: string, radius: number?, see: number?): UIShadow
	return make("UIShadow", { Name = "Glow", Color = Color3.fromHex(colour), BlurRadius = UDim.new(0, radius or 18), Transparency = see or 0.35, ZIndex = -1 }, object)
end

-- Slanted bands of light, drawn by one gradient. "back" leans to the left and is broad.
function fx.gloss(object: Instance, see: number, position: UDim2?, size: UDim2?, corner: UDim?, kind: string?): Frame
	local alpha = 1 - see
	local made = make("Frame", { Name = "Gloss", Size = size or UDim2.fromScale(1, 1), Position = position, BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = 3 }, object)
	local back, middle = kind == "back", kind == "middle" -- in the middle: clear of cut and leaning sides
	make("UIGradient", {
		Transparency = bands(if back then { { 0.08, 0.1, alpha }, { 0.24, 0.04, alpha * 0.8 }, { 0.5, 0.16, alpha }, { 0.72, 0.05, alpha * 0.7 } } elseif middle then { { 0.36, 0.09, alpha }, { 0.47, 0.025, alpha * 0.8 }, { 0.57, 0.06, alpha * 0.7 } } else { { 0.14, 0.1, alpha }, { 0.27, 0.03, alpha * 0.8 }, { 0.64, 0.17, alpha * 0.75 } }),
		Rotation = if back then -36 else 24,
	}, made)
	if corner and corner.Offset > 0 then
		make("UICorner", { CornerRadius = corner }, made)
	end
	return made
end

-- The light on something round and wet: the upper half is lighter, two drops of light in the corner.
function fx.bubble(object: Instance, see: number, corner: UDim, foot: number, tall: number): ()
	local gap = 4
	local top = make("Frame", { Name = "Gloss", Size = UDim2.new(1, -gap * 2, 0.5, -foot / 2 - gap), Position = UDim2.fromOffset(gap, gap), BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = 3 }, object)
	make("UICorner", { CornerRadius = UDim.new(0, math.max(2, corner.Offset - gap)) }, top)
	make("UIGradient", { Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, see), NumberSequenceKeypoint.new(0.86, see + (1 - see) * 0.62), NumberSequenceKeypoint.new(1, see + (1 - see) * 0.72) }), Rotation = 90 }, top)
	local drop = math.clamp(tall * 0.09, 4, 9)
	for i, at in { 0, drop * 3.1 } do
		local spot = make("Frame", { Name = "Drop", Size = UDim2.fromOffset(if i == 1 then drop * 2.4 else drop, drop), Position = UDim2.fromOffset(corner.Offset * 0.62 + 3 + at, gap + drop * 0.75), BackgroundColor3 = Color3.new(1, 1, 1), BackgroundTransparency = 0.12, BorderSizePixel = 0, ZIndex = 4 }, object)
		make("UICorner", { CornerRadius = UDim.new(0.5, 0) }, spot)
	end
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
	local row = make("Frame", clear({ Name = "Row", Size = UDim2.new(1, -20, 1, 0), Position = UDim2.fromScale(0.5, 0), AnchorPoint = Vector2.new(0.5, 0) }), plate.body)
	local side = if o.icon then math.min(tall * (o.iconSize or 0.66), 84) else 0
	local gap = if o.icon and o.text then math.max(6, tall * 0.12) else 0
	local letters = o.words or math.min(tall * 0.52, theme.words.head)
	if o.icon then
		self:icon(row, o.icon, { size = UDim2.fromOffset(side, side), position = if o.text then UDim2.new(0, side / 2, 0.5, 0) else UDim2.fromScale(0.5, 0.5), tint = words, look = o.look })
	end
	local label = self:text(row, { style = "number", size = letters, text = o.text or "", box = UDim2.new(1, -side - gap, 1, 0), position = UDim2.fromOffset(side + gap, 0), align = "Center", on = paint })
	-- icon and words stand in the middle as one
	local function arrange(): ()
		if o.icon and o.text then
			local room = plate.frame.AbsoluteSize.X / self:unit(plate.frame) - 16
			local need = side + gap + self:wide(label.text, letters, "number") * 1.03 + 2
			row.Size = UDim2.new(0, if room > 0 then math.min(need, room) else need, 1, 0)
		end
	end
	arrange()
	if size.X.Scale ~= 0 then
		plate.frame:GetPropertyChangedSignal("AbsoluteSize"):Connect(arrange)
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
		arrange()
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

-- Light behind a picture, so that it stands off the plate: { position, size (units), colour, see }.
-- `rays` draws beams as well; they end at the edge of the plate.
function UiKit:shine(plate: any, o: { [string]: any }): ()
	local field = make("Frame", clear({ Name = "Shine", Size = UDim2.new(1, -4, 1, -4), Position = UDim2.fromOffset(2, 2), ClipsDescendants = self.theme.lean == nil, ZIndex = 3 }), plate.body)
	self:picture(field, if o.rays then "rays" else "light", { Size = o.size, SizeConstraint = o.by, Position = o.position or UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE, ImageColor3 = Color3.fromHex(o.colour or "#ffffff"), ImageTransparency = o.see or 0.4 })
end

-- A small red sign on a corner: "!", a number. Square or round as the style has it.
function UiKit:badge(parent: Instance, words: any, side: number?): GuiObject
	local theme, size = self.theme, side or 26
	local made = make("Frame", { Name = "Badge", Size = UDim2.fromOffset(math.max(size, self:wide(tostring(words), size * 0.68, "number") + size * 0.5), size), Position = UDim2.new(1, -4, 0, 4), AnchorPoint = MIDDLE, BackgroundColor3 = Color3.new(1, 1, 1), BorderSizePixel = 0, ZIndex = 12 }, parent)
	gradient(made, { tone(theme.colours.bad, 0.18), theme.colours.bad, tone(theme.colours.bad, -0.2) })
	local square = theme.badge == "square" or theme.shape == "pixel" or theme.shape == "sheet"
	if not square then
		make("UICorner", { CornerRadius = UDim.new(0.5, 0) }, made)
	end
	self:stroke(made, theme.ink[1], math.max(2, theme.ink[2] * 0.7))
	self:text(made, { text = words, style = "number", size = size * 0.72, align = "Center", box = UDim2.fromScale(1, 1), colour = "#ffffff", z = 2 })
	return made
end

-- Words that lean over a corner, such as SALE!: { text, paint, size, turn, position, anchor }.
function UiKit:tag(parent: Instance, o: { [string]: any }): any
	local size = o.size or self.theme.words.text
	return self:text(parent, { name = "Tag", text = o.text, style = "number", size = size, align = "Center", box = o.box or UDim2.fromOffset(self:wide(o.text, size, "number") + 12, size * 1.3), position = o.position or UDim2.new(1, -6, 0, 4), anchor = o.anchor or MIDDLE, turn = o.turn or 8, paint = o.paint or { "#fff27a", "#ffa51e" }, z = o.z or 11 })
end

-- A square with an icon, a word below, a badge and a tag: { icon, text, paint, side, badge, tag, onClick }.
-- With a text it belongs to the edge of the screen; styles with `tile` let the world shine through.
function UiKit:iconButton(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local side = math.max(o.side or 84, if self.touch then 44 / self.scale else 0)
	local paint = self:paint(o.paint or "accent")
	local dim = if o.text and o.solid ~= true then theme.tile else nil
	local plate = self:plate(parent, {
		role = "button", tap = true, name = o.name or o.icon, paint = paint, size = UDim2.fromOffset(side, side), position = o.position, anchor = o.anchor, order = o.order, tall = side, z = o.z, turn = o.turn, corner = o.corner,
		see = dim and dim.see, lineSee = dim and dim.line, inkSee = dim and dim.ink, thin = if dim then 0.8 elseif side < 40 then 0.75 else nil, foot = if dim then false else nil,
	})
	local tall = if o.text then 0.78 else o.iconSize or 0.72
	local pic = self:icon(plate.body, o.icon, { size = UDim2.fromScale(tall, tall), position = UDim2.fromScale(0.5, if o.text then 0.42 else 0.5), turn = if o.turn then -o.turn else nil, tint = self:wordsOn(paint), big = side * tall >= 96 })
	if o.text then
		local size = math.min(theme.words.text, side * 0.25)
		local over = if theme.pixel then -10 else 10
		self:text(plate.body, { text = o.text, style = "number", size = size, align = "Center", box = UDim2.new(1, over, 0, size * 1.3), position = UDim2.new(0, -over / 2, 1, -size * 1.38), z = 8, on = paint })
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
			plate.frame.ZIndex = math.max(plate.frame.ZIndex, (o.z or 1) + 1)
			badge = self:badge(plate.plate, words)
			local zoom = make("UIScale", { Scale = 0.001 }, badge)
			Motion.to(zoom, { Scale = 1 }, { f = 3.4, z = 0.4 })
		end
	end
	handle:badge(o.badge)
	if o.tag then
		plate.frame.ZIndex += 2 -- over the tiles beside it, those with a badge too
		self:tag(plate.plate, { text = o.tag, size = side * 0.2, position = UDim2.new(1, 5, 0, 3), anchor = Vector2.new(1, 0.5), turn = 6 })
	end
	return handle
end

-- A column (or `across`, a row) of wide buttons of which one is chosen:
-- { list = { { "Gold", "gold" }, ... }, size = Vector2, gap, position, anchor, onPick }; pick(i).
function UiKit:tabs(parent: Instance, o: { [string]: any }): any
	local size, gap, count = o.size or Vector2.new(150, 58), o.gap or 14, #o.list
	local frame = make("Frame", clear({ Name = "Tabs", Size = if o.across then UDim2.fromOffset(count * (size.X + gap) - gap, size.Y) else UDim2.fromOffset(size.X, count * (size.Y + gap) - gap), Position = o.position, AnchorPoint = o.anchor, ZIndex = o.z or 6 }), parent)
	local tabs: any = { frame = frame, picked = 0, list = {} }
	for i, entry in o.list do
		local at = if o.across then UDim2.fromOffset((i - 1) * (size.X + gap), 0) else UDim2.fromOffset(0, (i - 1) * (size.Y + gap))
		tabs.list[i] = self:button(frame, { text = entry[1], paint = entry[2], icon = entry[3], size = UDim2.fromOffset(size.X, size.Y), position = at, words = o.words, onClick = function()
			tabs:pick(i)
		end })
	end
	function tabs.pick(_: any, at: number): ()
		tabs.picked = at
		for i, one in tabs.list do -- the chosen one steps out of the row
			local by = if i == at then o.step or 10 else 0
			Motion.to(one.plate.plate, { Position = if o.across then UDim2.new(0.5, 0, 0.5, -by) else UDim2.new(0.5, by, 0.5, 0) }, { f = 3.2, z = 0.55, steps = self.motion.steps })
		end
		if o.onPick then
			o.onPick(at)
		end
	end
	if o.picked then
		tabs:pick(o.picked)
	end
	return tabs
end

-- What is running, in a corner: { list = { { "clover", "x2" }, ... }, side, position, anchor }.
function UiKit:boosts(parent: Instance, o: { [string]: any }): any
	local side, gap = o.side or 56, 8
	local frame = make("Frame", clear({ Name = "Boosts", Size = UDim2.fromOffset(#o.list * (side + gap) - gap, side), Position = o.position, AnchorPoint = o.anchor, ZIndex = o.z or 6 }), parent)
	local labels = {}
	for i, one in o.list do
		local x = (i - 1) * (side + gap)
		self:icon(frame, one[1], { size = UDim2.fromOffset(side, side), position = UDim2.fromOffset(x + side / 2, side * 0.46) })
		labels[i] = self:text(frame, { text = one[2], style = "number", size = side * 0.36, align = "Center", box = UDim2.fromOffset(side + gap, side * 0.46), position = UDim2.fromOffset(x + side * 0.12, side * 0.66), z = 8 })
	end
	return { frame = frame, labels = labels }
end

-- --- windows ---------------------------------------------------------------------------------

local function header(self: Ui, window: any, plate: any, o: any): ()
	local theme, h = self.theme, self.theme.header
	local width, tall = o.size.X, h.height
	if h.style == "pill" then -- a pill in the middle of the upper edge
		local size = theme.words.title
		local wide = math.min(width - 150, self:wide(o.title, size, "title") + (if o.icon then tall * 1.5 else tall) + 24)
		local pill = self:plate(plate.body, { role = "header", name = "Header", paint = h.paint, size = UDim2.fromOffset(wide, tall), position = UDim2.new(0.5, 0, 0, 8), anchor = MIDDLE, tall = tall, z = 9 })
		if o.icon then
			self:icon(pill.body, o.icon, { size = UDim2.fromOffset(tall * 1.34, tall * 1.34), position = UDim2.new(0, tall * 0.36, 0.44, 0), turn = -10, z = 9 })
		end
		self:text(pill.body, { text = o.title, style = "title", align = "Center", box = UDim2.new(1, -(if o.icon then tall * 1.15 else 30) - 18, 1, 0), position = UDim2.fromOffset(if o.icon then tall * 1.05 else 18, 0) })
		window.header = pill
	elseif h.style == "bar" or h.style == "banner" then
		local over = h.over or 0
		local bar = self:plate(plate.body, { role = "header", name = "Header", paint = h.paint, size = UDim2.new(1, over, 0, tall), position = UDim2.new(0, -over / 2, 0, -over), tall = tall, z = 3 })
		if h.style == "banner" then
			self:picture(bar.body, "pixel-crown", { Size = UDim2.fromOffset(17 * theme.pixel, 5 * theme.pixel), Position = UDim2.new(0.5, 0, 0, theme.pixel), AnchorPoint = Vector2.new(0.5, 1), ZIndex = 9 })
			self:text(bar.body, { text = o.title, style = "title", align = "Center", box = UDim2.new(1, -140, 1, 0), position = UDim2.fromOffset(70, 0), colour = theme.colours.bright })
		else
			if o.icon then
				self:icon(bar.body, o.icon, { size = UDim2.fromOffset(tall * 1.24, tall * 1.24), position = UDim2.new(0, tall * 0.62, 0.4, 0), z = 9 })
			end
			local left = if o.icon then tall * 1.3 else 20
			self:text(bar.body, { text = o.title, style = "title", box = UDim2.new(1, -left - tall - (if o.count then 150 else 0), 1, 0), position = UDim2.fromOffset(left, 0) })
			if o.count then
				window.count = self:text(bar.body, { text = o.count, style = "title", align = "Right", box = UDim2.new(0, 150, 1, 0), position = UDim2.new(1, -tall * 1.06 - 150, 0, 0) })
			end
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
	local top = if h.style == "ribbon" then h.height * 0.62 elseif h.style == "bare" and h.turn then h.height * 0.5 elseif h.rule then h.height + 34 elseif h.style == "pill" then h.height * 0.72 else h.height + 6 - (h.over or 0)
	local pad = if theme.shape == "torn" then 60 elseif theme.lean then 18 + theme.lean elseif theme.shape == "block" then 15 else 18
	local low = if theme.shape == "block" then 3 else 16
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
		Name = "Scroll", Position = UDim2.fromOffset(pad - 8, top), Size = UDim2.new(1, -pad * 2 + 20, 1, -top - low), ZIndex = 7,
		CanvasSize = UDim2.new(), AutomaticCanvasSize = Enum.AutomaticSize.Y, ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 6, ScrollBarImageColor3 = Color3.fromHex(theme.bar or tone(theme.colours.accent, 0.2)), ElasticBehavior = Enum.ElasticBehavior.WhenScrollable,
	}), plate.body)
	make("UIPadding", { PaddingLeft = UDim.new(0, 8), PaddingRight = UDim.new(0, 12), PaddingTop = UDim.new(0, 8), PaddingBottom = UDim.new(0, 10) }, window.body)
	window.inside = size.X - pad * 2

	local cross = self:iconButton(plate.body, { icon = theme.close.icon or (if theme.icons then "close" else "close-white"), name = "Close", side = theme.close.side or 54, paint = theme.close.paint, turn = theme.close.turn, corner = theme.close.corner, position = UDim2.new(1, if theme.lean then -10 elseif h.style == "bar" then (h.over - h.height) / 2 - 1 elseif h.style == "pill" then -6 else -16, 0, if h.style == "bar" then h.height / 2 - h.over - 2 elseif h.style == "pill" then 8 else 12), anchor = MIDDLE, z = 30, onClick = function()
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
	-- A phone shows fewer units than the window may ask for: it gives way, and its body scrolls.
	local wish: UDim2 = place
	function window.room(): ()
		local space, above = self:space(), math.max(theme.header.over or 0, 20) + (if theme.header.style == "pill" then 34 elseif theme.header.style == "ribbon" then 30 else 0)
		local w, h = math.min(o.size.X, space.X - 28), math.min(o.size.Y, space.Y - above - 14)
		size = Vector2.new(w, h)
		local x, y = wish.X.Scale * space.X + wish.X.Offset, wish.Y.Scale * space.Y + wish.Y.Offset
		x, y = math.clamp(x, w / 2 + 8, math.max(w / 2 + 8, space.X - w / 2 - 14)), math.clamp(y, h / 2 + above + 4, math.max(h / 2 + above + 4, space.Y - h / 2 - 8))
		place = UDim2.fromOffset(x, y)
		plate.frame.Size = if flat and not window.shown then flat else UDim2.fromOffset(w, h)
		if window.shown then
			plate.frame.Position = place
		else
			plate.frame.Position = if motion.open == "drop" or motion.open == "slide" then place + far else place
		end
	end
	table.insert(self.rooms, window.room)
	window.room()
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

-- One thing in a grid: { name, icon or image, rarity, price, currency, top (a word above), rate (a
-- word below on the right), locked = true or words, unknown (only the outline), onClick }.
function UiKit:card(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local tones = theme.rarity[o.rarity or "common"] or theme.rarity.common
	local flat, dark, glass = theme.shape == "pixel" or theme.shape == "torn" or theme.shape == "sheet", theme.cards == "dark", theme.cards == "glass"
	local paint: any = if flat then theme.card
		elseif glass then { tone(tones[2], -0.12), tone(tones[2], -0.62), tone(tones[2], -0.86), line = { tone(tones[1], 0.25), tones[2] }, lean = 68 }
		elseif dark then { tone(tones[2], -0.62), tone(tones[2], -0.84), tone(tones[2], -0.72), line = { tones[1], tones[2] }, foot = "#05060d" }
		else { tones[1], tones[2], tone(tones[2], -0.4), line = { tone(tones[1], 0.55), tone(tones[1], 0.1) }, foot = tone(tones[2], -0.62) }
	local plate = self:plate(parent, { role = "card", tap = true, name = o.name, paint = paint, line = if flat then tones[1] else nil, size = o.size, order = o.order, position = o.position, anchor = o.anchor, tall = o.tall or 170, foot = if dark then false else nil, glow = if o.glow then tones[1] else nil })
	local body, words = plate.body, self:wordsOn(paint)
	if flat then -- rarity as a line below
		make("Frame", { Name = "Rarity", Size = UDim2.new(1, if theme.pixel then -4 * theme.pixel else 0, 0, theme.pixel or 4), Position = UDim2.new(0.5, 0, 1, if theme.pixel then -2 * theme.pixel else 0), AnchorPoint = Vector2.new(0.5, 1), BackgroundColor3 = Color3.fromHex(tones[1]), BorderSizePixel = 0, ZIndex = 7 }, body)
	end
	local below = if o.price or o.rate then 56 else 32
	local middle = UDim2.new(0.5, 0, 0.5, ((if o.top then 22 else 6) - below) / 2)
	if not flat and not o.locked then
		if o.unknown then -- the outline stands before a faint light
			self:shine(plate, { size = UDim2.fromScale(1.3, 1.3), by = Enum.SizeConstraint.RelativeXX, position = middle, colour = tones[2], see = 0.15 })
		elseif theme.rays then
			self:shine(plate, { rays = true, size = UDim2.fromScale(1.75, 1.75), by = Enum.SizeConstraint.RelativeXX, position = middle, colour = tone(tones[1], 0.35), see = if dark then 0.62 else 0.42 })
		else
			self:shine(plate, { size = UDim2.fromScale(1.1, 1.1), by = Enum.SizeConstraint.RelativeXX, position = middle, colour = tones[1], see = if glass then 0.25 else 0.4 })
		end
	end
	local art: any
	if o.image then
		art = make("ImageLabel", clear({ Name = "Art", Image = o.image, ScaleType = Enum.ScaleType.Fit, Size = UDim2.new(1, -20, 1, -below - 12), Position = middle, AnchorPoint = MIDDLE, ZIndex = 6 }), body)
	else
		art = self:icon(body, o.icon or "star", { size = UDim2.new(0.94, 0, 1, -below - (if o.top then 24 else 10)), position = middle, tint = words, look = o.look, shade = if o.unknown then "#04050a" else nil })
		make("UIAspectRatioConstraint", { AspectRatio = 1 }, art)
	end
	local size = theme.words.text
	if o.top then
		self:text(body, { text = o.top, style = "number", size = size * 0.82, align = "Center", box = UDim2.new(1, -10, 0, size), position = UDim2.fromOffset(5, 6), paint = if flat then nil else { tone(tones[1], 0.4), tones[1] }, on = paint, z = 8 })
	end
	if theme.sparks and not o.locked and not o.unknown and (o.rarity == "legendary" or o.rarity == "mythic") then
		self:spark(body, UDim2.fromScale(0.07, 0.15), 26, 9, tone(tones[1], 0.6)) -- still: there are many cards
		self:spark(body, UDim2.fromScale(0.93, 0.52), 34, 9, tone(tones[1], 0.6))
	end
	if type(o.locked) ~= "string" then
		self:text(body, { text = if o.unknown then "???" else o.name or "", style = "number", size = size, align = "Center", box = UDim2.new(1, -12, 0, 26), position = UDim2.new(0, 6, 1, if o.price or o.rate then -52 else -30), on = paint, z = 8 })
	end
	if o.rate then
		self:text(body, { text = o.rate, style = "number", size = size * 0.9, align = "Center", box = UDim2.new(1, -12, 0, 24), position = UDim2.new(0, 6, 1, -30), paint = theme.paints and { theme.paints.good[1], theme.paints.good[2] }, colour = theme.colours.good, z = 8 })
	end
	if o.price then
		self:price(body, o.price, { currency = o.currency, position = UDim2.new(0.5, 0, 1, -17), on = paint })
	end
	if o.locked then
		plate:veil(theme.colours.dark, 0.25)
		body.ZIndex = 6
		local shut = make("Frame", clear({ Name = "Locked", Size = UDim2.fromScale(1, 1), ZIndex = 8 }), plate.plate)
		self:icon(shut, "lock", { size = UDim2.fromOffset(52, 52), position = UDim2.fromScale(0.5, 0.42), tint = "#ffffff" })
		if type(o.locked) == "string" then
			self:text(shut, { text = o.locked, style = "number", size = theme.words.small, align = "Center", box = UDim2.new(1, -12, 0, 24), position = UDim2.new(0, 6, 1, -40 - plate.foot), colour = "#ffffff" })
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
	local tall = o.tall or 26
	local words = if type(amount) == "number" then UiKit.commas(amount) else tostring(amount)
	local size = tall * (if self.theme.shape == "pixel" then 0.62 else 0.9)
	local wide = tall * 1.14 + self:wide(words, size, "number") + 4
	local row = make("Frame", clear({ Name = "Price", Size = UDim2.fromOffset(wide, tall), Position = o.position, AnchorPoint = MIDDLE, ZIndex = 8 }), parent)
	self:icon(row, o.currency or "gem", { size = UDim2.fromOffset(tall, tall), position = UDim2.new(0, tall / 2, 0.5, 0), look = self:own() })
	return self:text(row, { text = words, style = "number", size = size, box = UDim2.new(1, -tall * 1.14, 1, 0), position = UDim2.fromOffset(tall * 1.14, 0), on = o.on })
end

-- What an offer costs on a button: a number gets the icon of the currency, words stand alone
-- (`utf8.char(0xE002) .. "149"` is the Robux sign and a price).
function UiKit:priceButton(parent: Instance, price: any, o: { [string]: any }): any
	o.text = if type(price) == "number" then UiKit.commas(price) else tostring(price)
	o.icon = if type(price) == "number" then o.currency or "gem" else nil
	o.look, o.paint = self:own(), o.paint or "good"
	return self:button(parent, o)
end

--[[
	An offer with its own colour, art in rays of light on the left and the price on the right:
	{ title, note, icon, paint, price, was, best, tag, time, size, half, onBuy, onGift }.
	`half`: for two beside each other. `items`: { { icon, rarity, top, chance }, ... } small windows
	under the title. `prices`: { { price, paint, label, onBuy }, ... } several buttons.
]]
function UiKit:offer(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local paint: any = if o.paint then self:paint(o.paint) else theme.card
	local size: UDim2 = o.size or UDim2.new(1, 0, 0, 150)
	local tall, lean = size.Y.Offset, theme.lean or 0
	-- a finger needs 44 pixels: the button grows, and the card with it, so that nothing is covered
	local buy = if o.prices then math.clamp(tall * 0.205, 34, 52) else math.clamp(tall * 0.3, 36, 52)
	if self.touch and (o.price or o.prices) then
		local more = math.max(0, 44 / self.scale - buy)
		buy += more
		size += UDim2.fromOffset(0, more)
	end
	local plate = self:plate(parent, { role = "card", name = o.title, paint = paint, size = size, position = o.position, order = o.order, tall = tall, foot = if theme.badge == "square" then false else nil, glow = if o.glow then paint[1] else nil })
	local body = plate.body
	tall -= plate.foot
	local art = math.min(tall * (if o.half then 0.8 else 0.94), 190)
	local x = art * (if o.half then 0.46 else 0.56) + lean
	local at = UDim2.new(0, x, if o.half then 0.56 else 0.5, 0)
	local lit = tone(if type(paint.line) == "string" then paint.line else paint[1], 0.5)
	if theme.rays then
		self:shine(plate, { rays = true, size = UDim2.fromOffset(tall * 2.6, tall * 2.6), position = at, colour = lit, see = 0.5 })
	elseif theme.shape == "cut" or theme.shape == "round" or theme.shape == "slant" then
		self:shine(plate, { size = UDim2.fromOffset(tall * 1.5, tall * 1.5), position = at, colour = lit, see = 0.3 })
	end
	plate.art = self:icon(body, o.icon or "gift", { size = UDim2.fromOffset(art, art), position = at, z = 8, turn = o.turn or -4 })
	local left = x + art * 0.52
	local wide = if o.half then math.clamp(tall * 0.86, 104, 150) else math.clamp(tall * 0.98, 120, 184)
	local column = if o.prices or o.half or not (o.price or o.tag) then 0 else wide + 18 -- what stands on the right
	local centred = theme.rays and not o.half and theme.align ~= "Left"
	local head = math.min(theme.words.head * (if o.half then 1 else 1.3), tall * (if o.half then 0.2 elseif o.items then 0.18 else 0.25))
	self:text(body, { text = o.title, style = "number", size = head, align = if o.half then "Right" elseif centred then "Center" else "Left", box = UDim2.new(1, -(if o.half then art * 0.5 else left) - column - 14, 0, head * 1.2), position = UDim2.fromOffset(if o.half then art * 0.5 else left, tall * (if o.items then 0.04 elseif o.half or o.note then 0.06 else 0.14)), on = paint, z = 9 })
	if o.note then
		local words = theme.words.text * (if o.half then 0.84 else 1)
		self:text(body, { text = o.note, size = words, wrap = true, level = "Top", align = if o.half then "Right" elseif centred then "Center" else "Left", box = UDim2.new(1, -left - column - 14, 0, tall * (if o.half then 0.4 else 0.5)), position = UDim2.fromOffset(left, tall * 0.06 + head * 1.22), on = paint, z = 9 })
	end
	if o.items then
		local count = #o.items
		local side = tall * 0.262
		local row = make("Frame", clear({ Name = "Items", Size = UDim2.new(1, -left - 16, 0, side), Position = UDim2.fromOffset(left, tall * 0.36), ZIndex = 9 }), body)
		for i, item in o.items do
			local tones = theme.rarity[item[2] or "common"]
			local cell = self:plate(row, { role = "card", name = item[1], paint = { tone(tones[2], -0.6), tone(tones[2], -0.86), line = { tones[1], tones[2] } }, layers = false, foot = false, thin = 0.8, corner = theme.corner * 0.5, size = UDim2.fromOffset(side, side), position = UDim2.new((i - 0.5) / count, 0, 0, 0), anchor = Vector2.new(0.5, 0), tall = side })
			self:icon(cell.body, item[1], { size = UDim2.fromScale(0.84, 0.84), position = UDim2.fromScale(0.5, 0.48) })
			if item[3] then
				self:text(cell.body, { name = "Above", text = item[3], style = "number", size = side * 0.28, align = "Center", box = UDim2.new(1, 20, 0, side * 0.32), position = UDim2.fromOffset(-10, -side * 0.4), paint = { tone(tones[1], 0.45), tones[1] }, z = 9 })
			end
			if item[4] then
				self:text(cell.body, { text = item[4], style = "number", size = side * 0.25, align = "Right", box = UDim2.new(1, -3, 0, side * 0.28), position = UDim2.new(0, 0, 1, -side * 0.29), z = 9 })
			end
		end
	end
	if o.prices then
		local count = #o.prices
		local row = make("Frame", clear({ Name = "Prices", Size = UDim2.new(1, -left - 16, 0, buy), Position = UDim2.new(0, left, 1, -buy - tall * 0.05), ZIndex = 9 }), body)
		plate.buttons = {}
		for i, one in o.prices do
			local place = UDim2.new((i - 0.5) / count, 0, 0, 0)
			plate.buttons[i] = self:priceButton(row, one[1], { paint = one[2], currency = o.currency, size = UDim2.new(1 / count, -12, 0, buy), position = place, anchor = Vector2.new(0.5, 0), onClick = one[4] })
			if one[3] then
				self:text(row, { text = one[3], style = "number", size = tall * 0.078, align = "Center", box = UDim2.new(1 / count, 0, 0, tall * 0.09), position = place - UDim2.new(0.5 / count, 0, 0, tall * 0.106), z = 9 })
			end
		end
	elseif o.price then
		local edge = if theme.badge == "square" then 10 else 14
		plate.buy = self:priceButton(body, o.price, { currency = o.currency, main = o.main, size = UDim2.fromOffset(wide, buy), position = UDim2.new(1, -edge - lean * 0.4, 1, -edge), anchor = Vector2.new(1, 1), z = 9, onClick = o.onBuy })
		if o.onGift then
			self:iconButton(body, { name = "Gift", icon = "gift", paint = "info", side = buy, position = UDim2.new(1, -edge - wide - 10 - lean * 0.4, 1, -edge), anchor = Vector2.new(1, 1), z = 9, onClick = o.onGift })
		end
		local small = math.max(theme.words.small * 0.86, tall * 0.095)
		if o.was then
			local old = tostring(if type(o.was) == "number" then UiKit.commas(o.was) else o.was)
			local long = self:wide(old, small, "number") + 6
			local worn = self:text(body, { name = "Was", text = old, style = "number", size = small, align = "Center", box = UDim2.fromOffset(long, small * 1.2), position = UDim2.new(1, -edge - wide + 4 - lean * 0.4, 1, -edge - buy - small * 1.36), colour = "#c9cfdb", turn = -5, z = 10 })
			make("Frame", { Name = "Cross", Size = UDim2.new(1, 8, 0, math.max(2, small * 0.16)), Position = UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE, Rotation = -6, BackgroundColor3 = Color3.fromHex(theme.colours.bad), BorderSizePixel = 0, ZIndex = 5 }, worn.frame)
		end
		if o.best then
			self:text(body, { name = "Best", text = o.best, style = "number", size = small, align = "Right", box = UDim2.fromOffset(wide - 30, small * 1.2), position = UDim2.new(1, -edge - 4 - lean * 0.4, 1, -edge - buy - small * 1.36), anchor = Vector2.new(1, 0), paint = { "#fff27a", "#ffb81e" }, z = 10 })
		end
	end
	if o.tag then
		local high = tall * (if o.half then 0.12 elseif o.items then 0.17 else 0.2)
		self:text(body, { name = "Tag", text = o.tag, style = "number", size = high, wrap = true, align = "Center", level = "Top", box = if o.items or o.half then UDim2.fromOffset(art * 0.9, high * 1.3) else UDim2.fromOffset(wide, high * 2.3), position = if o.items or o.half then UDim2.fromOffset(12 + lean, tall * 0.05) else UDim2.new(1, -12 - lean * 0.4, 0, tall * 0.08), anchor = if o.items or o.half then nil else Vector2.new(1, 0), paint = { "#ffe94a", "#ff8a1e" }, turn = if o.items or o.half then -4 else nil, z = 10 })
	end
	if o.time then
		local clock = tall * 0.17
		local y = UDim2.new(0, left, 1, -clock * 1.5)
		self:icon(body, "clock", { size = UDim2.fromOffset(clock, clock), position = y + UDim2.fromOffset(clock / 2, clock / 2), look = if self:own() == "pixel" then "pixel" else nil, tint = self:wordsOn(paint), z = 9 })
		plate.time = self:text(body, { text = o.time, style = "number", size = math.max(theme.words.small, clock * 0.8), box = UDim2.new(1, -left - clock * 1.3 - column - 10, 0, clock), position = y + UDim2.fromOffset(clock * 1.25, 0), on = paint, z = 9 })
	end
	return plate
end

-- A tall offer, for three or four in a row: { title, icon, with = { icon, icon } in front, paint,
-- price, was, note, time, size, main, onBuy }. The title sits on the upper edge, the price on the lower.
function UiKit:pack(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local paint = self:paint(o.paint or "accent")
	local size: UDim2 = o.size or UDim2.fromOffset(230, 330)
	local wide, tall, lean = size.X.Offset, size.Y.Offset, theme.lean or 0
	local plate = self:plate(parent, { role = "card", name = o.title, paint = paint, size = size, position = o.position, anchor = o.anchor, order = o.order, tall = tall, z = o.z, glow = if o.main or theme.glow then tone(paint[1], 0.15) else nil })
	local body = plate.body
	local lit = tone(if type(paint.line) == "string" then paint.line else paint[1], 0.55)
	self:shine(plate, { rays = true, size = if theme.lean then UDim2.fromScale(1.2, 1.2) else UDim2.fromScale(1.7, 1.7), by = Enum.SizeConstraint.RelativeXX, position = UDim2.fromScale(0.5, 0.44), colour = lit, see = 0.25 })
	local art = wide * 0.72
	plate.art = self:icon(body, o.icon or "gift", { size = UDim2.fromOffset(art, art), position = UDim2.new(0.52, 0, 0.43, 0), z = 7 })
	for i, name in o.with or {} do -- smaller things in front, left and right
		self:icon(body, name, { size = UDim2.fromOffset(wide * 0.38, wide * 0.38), position = UDim2.new(if i == 1 then 0.24 else 0.77, 0, 0.43, art * (if i == 1 then 0.36 else 0.4)), z = 8, turn = if i == 1 then -6 else 8 })
	end
	local small = math.max(theme.words.small, wide * 0.082)
	local head = math.min(theme.words.head, wide * 0.115)
	local long = self:wide(o.title, head, "number") + head * 1.6 + lean
	if theme.shape == "slant" then
		local sign = self:plate(plate.plate, { role = "button", name = "Sign", paint = { "#ffffff", tone(paint[1], 0.72) }, size = UDim2.fromOffset(long, head * 1.55), position = UDim2.new(0.5, lean * 0.5, 0, -head * 0.35), anchor = MIDDLE, tall = head * 1.55, z = 12, layers = false })
		self:text(sign.body, { text = o.title, style = "number", size = head, align = "Center", box = UDim2.fromScale(1, 1), colour = tone(paint[2], -0.1), inkColour = "#ffffff" })
	else
		self:text(body, { text = o.title, style = "number", size = head * 1.1, align = "Center", box = UDim2.new(1, -16, 0, head * 1.4), position = UDim2.fromOffset(8, 10), on = paint, z = 9 })
	end
	if o.note then
		self:text(body, { text = o.note, size = small, align = "Center", wrap = true, box = UDim2.new(1, -24 - lean, 0, small * 2.7), position = UDim2.new(0, 12, 1, -small * 2.7 - 40), on = paint, z = 9 })
	end
	if o.time then
		local span = self:wide(o.time, small * 1.15, "number") + small * 1.7
		local row = make("Frame", clear({ Name = "Time", Size = UDim2.fromOffset(span, small * 1.5), Position = UDim2.new(0.5, -lean * 0.4, 1, -34), AnchorPoint = Vector2.new(0.5, 1), ZIndex = 9 }), body)
		self:icon(row, "clock", { size = UDim2.fromOffset(small * 1.5, small * 1.5), position = UDim2.new(0, small * 0.75, 0.5, 0), tint = self:wordsOn(paint) })
		plate.time = self:text(row, { text = o.time, style = "number", size = small * 1.15, box = UDim2.new(1, -small * 1.7, 1, 0), position = UDim2.fromOffset(small * 1.7, 0), on = paint })
	end
	if o.price then
		local buy = math.clamp(wide * 0.23, 44, 60)
		plate.buy = self:priceButton(plate.plate, o.price, { currency = o.currency, main = o.main, size = UDim2.new(0.8, 0, 0, buy), position = UDim2.new(0.5, -lean * 0.5, 1, 2), anchor = MIDDLE, z = 12, onClick = o.onBuy })
		if o.was then
			local worn = self:text(plate.plate, { name = "Was", text = tostring(o.was), style = "number", size = small, align = "Center", box = UDim2.fromOffset(self:wide(tostring(o.was), small, "number") + 8, small * 1.2), position = UDim2.new(0.82, 0, 1, -buy * 0.72), anchor = MIDDLE, colour = "#d8d2e6", turn = -6, z = 13 })
			make("Frame", { Name = "Cross", Size = UDim2.new(1, 8, 0, math.max(2, small * 0.16)), Position = UDim2.fromScale(0.5, 0.5), AnchorPoint = MIDDLE, Rotation = -4, BackgroundColor3 = Color3.fromHex(theme.colours.bad), BorderSizePixel = 0, ZIndex = 5 }, worn.frame)
		end
	end
	return plate
end

-- A field of a menu: a large word, a small line, a great pale sign in the corner behind them:
-- { text, note, icon, paint, size, position, words, rule = true or "top", tag = { words, icon, paint }, onClick }.
function UiKit:field(parent: Instance, o: { [string]: any }): any
	local theme = self.theme
	local paint = if o.paint then self:paint(o.paint) else theme.card
	local size: UDim2 = o.size or UDim2.fromOffset(240, 120)
	local tall = size.Y.Offset
	local plate = self:plate(parent, { role = "card", tap = true, name = o.name or o.text, paint = paint, size = size, position = o.position, anchor = o.anchor, order = o.order, tall = tall, z = o.z })
	local words = self:wordsOn(paint)
	local head = o.words or math.min(theme.words.head * 1.2, tall * 0.4)
	if o.icon then
		local back = make("Frame", clear({ Name = "Back", Size = UDim2.fromScale(1, 1), ClipsDescendants = true, ZIndex = 4 }), plate.body)
		self:icon(back, o.icon, { size = UDim2.fromOffset(tall * 0.92, tall * 0.92), position = UDim2.new(1, -tall * 0.46, 0.58, 0), tint = words, see = if self.theme.icons == "flat" then 0.82 else 0 })
	end
	self:text(plate.body, { text = o.text, style = "number", size = head, box = UDim2.new(1, -28, 0, head * 1.3), position = if o.note then UDim2.fromOffset(16, tall * 0.1) else UDim2.new(0, 16, if o.level == "Center" then 0.5 else 0, if o.level == "Center" then -head * 0.65 else tall * 0.1), on = paint, z = 8 })
	if o.note then
		self:text(plate.body, { text = o.note, size = head * 0.46, box = UDim2.new(1, -28, 0, head * 0.6), position = UDim2.fromOffset(17, tall * 0.1 + head * 1.26), on = paint, z = 8 })
	end
	if o.rule then
		make("Frame", { Name = "Rule", Size = UDim2.new(1, 0, 0, 5), Position = UDim2.fromScale(0, if o.rule == "top" then 0 else 1), AnchorPoint = Vector2.new(0, 1), BackgroundColor3 = Color3.fromHex(theme.header.rule or theme.colours.bad), BorderSizePixel = 0, ZIndex = 9 }, plate.plate)
	end
	if o.tag then
		local letters = theme.words.small
		local wide = self:wide(o.tag[1], letters, "text") + (if o.tag[2] then letters * 2.2 else letters)
		local tag = self:plate(plate.plate, { role = "button", name = "Tag", paint = self:paint(o.tag[3] or "gold"), size = UDim2.fromOffset(wide, letters * 1.6), position = o.tag[4] or UDim2.new(1, 12, 0, -letters * 0.5), anchor = if o.tag[4] then nil else Vector2.new(1, 0), tall = letters * 1.6, z = 12 })
		if o.tag[2] then
			self:icon(tag.body, o.tag[2], { size = UDim2.fromOffset(letters * 1.2, letters * 1.2), position = UDim2.new(0, letters * 0.95, 0.5, 0), tint = self:wordsOn(tag.paint) })
		end
		self:text(tag.body, { text = o.tag[1], size = letters, align = if o.tag[2] then "Left" else "Center", box = UDim2.new(1, if o.tag[2] then -letters * 1.7 else 0, 1, 0), position = UDim2.fromOffset(if o.tag[2] then letters * 1.7 else 0, 0), on = tag.paint })
	end
	self:lively(plate, o.onClick)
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
	local round = UDim.new(if theme.gloss == "bubble" then 0.5 elseif theme.shape == "round" or theme.shape == "slant" then 0.3 else 0, if theme.shape == "cut" then theme.corner else 0)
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
		local shine = make("Frame", { Name = "Shine", Size = UDim2.new(1, -thick, 0.42, 0), Position = UDim2.new(0.5, 0, 0, 1), AnchorPoint = Vector2.new(0.5, 0), BackgroundColor3 = Color3.new(1, 1, 1), BackgroundTransparency = if theme.gloss == "bubble" then 0.5 else 0.72, BorderSizePixel = 0, ZIndex = 3 }, front)
		make("UICorner", { CornerRadius = round }, shine)
	end
	if theme.layers.studs then
		local relief = self:picture(front, "studs", { ImageTransparency = theme.layers.studs, ZIndex = 2 })
		if relief then
			self:tile(relief, size.Y.Offset / 2)
		end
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
		self:icon(tile.body, o.icon, { size = UDim2.fromScale(0.74, 0.74), position = UDim2.fromScale(0.5, 0.5), look = self:own() })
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
	local theme = self.theme
	local size = theme.words.money or theme.words.head * 0.94
	local big = theme.badge == "square" -- large figures on the bare world, as in the studs style
	local tall = math.max(46, size * 1.2)
	local width = o.width or (if big then 330 else 210)
	local frame = make("Frame", clear({ Name = o.icon, Size = UDim2.fromOffset(width, tall), Position = o.position, AnchorPoint = o.anchor, LayoutOrder = o.order, ZIndex = o.z or 6 }), parent)
	if not big then
		local back = make("Frame", { Name = "Back", Size = UDim2.new(1, -20, 0, tall * 0.76), Position = UDim2.new(0, 20, 0.5, 0), AnchorPoint = Vector2.new(0, 0.5), BackgroundColor3 = Color3.fromHex(theme.colours.dark), BackgroundTransparency = 0.4, BorderSizePixel = 0 }, frame)
		if theme.gloss == "bubble" then
			make("UICorner", { CornerRadius = UDim.new(0.5, 0) }, back)
			self:stroke(back, theme.ink[1], 3)
		else
			make("UIGradient", { Transparency = NumberSequence.new(0, if o.onAdd then 0.2 else 1) }, back)
		end
	end
	local pic = self:icon(frame, o.icon, { size = UDim2.fromOffset(tall * 1.04, tall * 1.04), position = UDim2.new(0, tall / 2, 0.5, 0), z = 7, look = self:own() })
	local tint = if theme.shape == "sheet" then "#ffffff" else theme.colours.gold
	local label = self:text(frame, { style = "number", size = size, box = UDim2.new(1, -tall * (if o.onAdd and not big then 2.1 else 1.24), 1, 0), position = UDim2.fromOffset(tall * 1.16, 0), colour = tint, paint = o.paint and { self:paint(o.paint)[1], self:paint(o.paint)[2] } or (if big then { "#ffe04a", "#ffa21a" } else nil) })
	local add: any = nil
	local function show(value: number): string
		local text = (o.prefix or "") .. (if o.short then UiKit.short(value) else UiKit.commas(value))
		if add and big then -- the plus follows the figures
			add.frame.Position = UDim2.new(0, math.min(width, tall * 1.16 + self:wide(text, size, "number") + add.frame.Size.X.Offset / 2 + 9), 0.5, 0)
		end
		return text
	end
	local roll = self:counter(label, o.value or 0, show)
	if o.onAdd then
		add = self:iconButton(frame, { icon = if theme.badge == "square" or theme.gloss == "bubble" then "plus-white" else "plus", paint = "good", side = tall * 0.7, position = UDim2.new(1, -tall * 0.4, 0.5, 0), anchor = MIDDLE, onClick = o.onAdd })
		label:set(show(o.value or 0))
	end
	local money = { frame = frame, icon = pic }
	function money.set(_: any, value: number): ()
		local gain = value - roll:value()
		roll:set(value)
		if gain > 0 then
			self.sound("coin")
		end
		if gain > 0 and not Motion.reduced() then -- "+120" rises beside the number, never over the money above it
			local aside = add and (big or theme.gloss == "bubble") -- there one stands above the other
			local x = if aside then add.frame.Position.X.Scale * width + add.frame.Position.X.Offset + tall * 0.35 + 12 else 60
			local y = if aside then tall / 2 - 5 else -8
			local plus = self:text(frame, { text = "+" .. (if o.short then UiKit.short(gain) else UiKit.commas(gain)), style = "number", size = self.theme.words.text, box = UDim2.fromOffset(120, 26), position = UDim2.fromOffset(x, y), colour = self.theme.colours.good, z = 12 })
			Motion.run(0.9, function(p)
				plus.frame.Position = UDim2.fromOffset(x, y - (if aside then 16 else 34) * Motion.out(p))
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
			local pic = self:icon(body, item.icon, { size = UDim2.fromScale(0.72, 0.72), position = UDim2.fromScale(0.5, 0.52), look = self:own() })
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
	self:text(plate.body, { text = text, box = UDim2.new(1, -left - 16, 1, 0), position = UDim2.fromOffset(left, 0), align = if o.icon then "Left" else "Center", on = plate.paint })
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
