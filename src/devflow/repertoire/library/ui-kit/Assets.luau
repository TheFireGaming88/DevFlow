--!strict
--[[
	Assets: the pictures of the kit by name. Upload a file of textures/ once and
	write its id here, or give the ids to `UiKit.new({ textures = { shapes = "rbxassetid://1" } })`.
	A name without an id is no error: UiKit draws a plain native shape instead.
]]

export type Texture = {
	size: Vector2,
	sheet: string?, -- the file it lies in, when that is not one of its own
	at: Vector2?,
	slice: Rect?, -- the part that stretches; the borders keep their shape
	tile: Vector2?, -- repeated at this size
	pixel: boolean?, -- hard pixels
	lean: number?, -- how far its ends lean, in its own pixels
	id: string,
}

local function whole(w: number, h: number): Texture
	return { size = Vector2.new(w, h), id = "" }
end
local function piece(x: number, y: number, w: number, h: number, more: { [string]: any }?): Texture
	local made: any = { size = Vector2.new(w, h), sheet = "shapes", at = Vector2.new(x, y), id = "" }
	for key, value in more or {} :: { [string]: any } do
		made[key] = value
	end
	return made
end
-- Borders of `edge` pixels keep their shape, the rest stretches.
local function framed(x: number, y: number, side: number, edge: number, pixel: boolean?): Texture
	return piece(x, y, side, side, { slice = Rect.new(edge, edge, side - edge, side - edge), pixel = pixel })
end
-- Ends that lean by `by`: only the width stretches. `around` is the room for a glow.
local function leaning(x: number, y: number, w: number, h: number, by: number, around: number?): Texture
	local left = (around or 0) + by + 12
	return piece(x, y, w, h, { slice = Rect.new(left, 0, w - left, h), lean = by })
end

local Assets = {}

-- Nine files. A style needs the icons and one or two more: see item.json.
Assets.textures = {
	["icons-sticker"] = whole(1024, 1024), -- colours, ink, highlights
	["icons-flat"] = whole(1024, 1024), -- white, takes ImageColor3
	["icons-ghost"] = whole(1024, 1024), -- faint, for the back of a panel
	studs = { size = Vector2.new(64, 64), tile = Vector2.new(32, 32), id = "" } :: Texture,
	stars = { size = Vector2.new(256, 208), tile = Vector2.new(128, 104), id = "" } :: Texture,
	halftone = whole(512, 512), -- grows towards the lower right corner
	rays = whole(512, 512),
	shapes = whole(1024, 1024),
	ink = whole(1024, 1024),

	["slant-panel-glow"] = leaning(0, 0, 324, 464, 43, 32),
	["slant-panel"] = leaning(328, 0, 260, 400, 43),
	["slant-panel-line"] = leaning(592, 0, 260, 400, 43),
	bolt = piece(856, 0, 112, 450),
	["torn-small"] = piece(0, 468, 512, 200),
	cloud = piece(516, 468, 368, 207),
	spark = piece(890, 468, 128, 128),
	["slant-card"] = leaning(0, 688, 200, 192, 21),
	["slant-card-line"] = leaning(204, 688, 200, 192, 21),
	["slant-glow"] = leaning(408, 688, 224, 160, 26, 32),
	ribbon = piece(636, 688, 384, 128, { slice = Rect.new(60, 0, 300, 128), lean = 36 }),
	["pixel-rule"] = piece(636, 824, 256, 16, { pixel = true }),
	["pixel-crown"] = piece(896, 824, 68, 20, { pixel = true }),
	["pixel-frame"] = framed(0, 884, 128, 24, true),
	slant = leaning(132, 884, 160, 96, 26), -- buttons
	["slant-line"] = leaning(296, 884, 160, 96, 26),
	cut = framed(460, 884, 96, 26),
	["cut-line"] = framed(560, 884, 96, 26),
	bevel = framed(660, 884, 96, 16),
	["pixel-slot"] = framed(760, 884, 32, 6, true),
	torn = piece(0, 0, 1024, 340, { sheet = "ink" }),
	["torn-panel"] = piece(0, 344, 864, 672, { sheet = "ink" }),
} :: { [string]: Texture }

-- The order of the pictures in the three icon sheets: eight in a row, 128 pixels each.
Assets.icons = {
	"cart", "basket", "bag", "coin", "coins", "gem", "bolt", "star",
	"trophy", "heart", "sword", "shield", "book", "gear", "gift", "lock",
	"key", "arrow", "back", "upgrade", "potion", "paw", "rebirth", "portal",
	"close", "check", "plus", "minus", "info", "eye", "clock", "flame",
	"skull", "crown", "map", "chat", "friends", "speed", "clover", "bell",
	"warning", "calendar", "ticket", "bow", "staff", "hammer", "moon", "target",
	"home", "sound", "cash", "egg", "spark", "snow", "leaf", "play",
	"scroll", "helm", "dice", "search", "menu",
}

local CELL = 128
-- Where an icon lies in its sheet, or nil when the kit has none of that name.
function Assets.cell(name: string): Vector2?
	local at = table.find(Assets.icons, name)
	if not at then
		return nil
	end
	return Vector2.new(((at - 1) % 8) * CELL, ((at - 1) // 8) * CELL)
end
Assets.cellSize = Vector2.new(CELL, CELL)

-- What is heard at an event: names of recordings in the library item sound-kit (folder ui). A theme
-- may choose others in its `sounds`. Upload the .ogg and write the id here, or give them to
-- `UiKit.new({ sounds = { ["ui-click"] = "rbxassetid://1" } })`. Without an id it stays silent.
Assets.sounds = {
	hover = "ui-hover", press = "ui-click", open = "ui-open", close = "ui-close",
	confirm = "ui-confirm", notify = "ui-notify", coin = "ui-coin", tick = "ui-tick", reward = "ui-reward",
	-- when your code says so: ui.sound("buy"), after the server has agreed
	buy = "ui-buy", error = "ui-error", equip = "ui-equip", levelup = "ui-levelup", rare = "ui-rare", pop = "ui-pop",
} :: { [string]: string }
Assets.soundIds = {} :: { [string]: string }

return Assets
