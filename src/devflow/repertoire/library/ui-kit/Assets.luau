--!strict
--[[
	Assets: the pictures and icons of the kit by name. The tool studio_upload_images(kit = "ui-kit")
	uploads textures/ and writes the ModuleScript `ImageIds` beside this one. By hand: a ModuleScript
	`ImageIds` that returns { ["icons-1"] = "rbxassetid://1", ... }, or
	`UiKit.new({ textures = { ["icons-1"] = "rbxassetid://1" } })`.
	UiKit.new stops with the list of files when a picture of its style has no id.
]]

export type Texture = {
	size: Vector2,
	sheet: string?, -- the file it lies in, when that is not one of its own
	at: Vector2?,
	slice: Rect?, -- the part that stretches; the borders keep their shape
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

Assets.textures = {
	["icons-1"] = whole(1024, 1024), -- 64 icons of 128 pixels each, in colour
	["icons-2"] = whole(1024, 1024),
	["icons-3"] = whole(1024, 1024),
	["icons-big"] = whole(1024, 1024), -- 16 of them at 256 pixels, for offers and rewards
	["icons-flat"] = whole(1024, 1024), -- 64 white signs, take ImageColor3
	["icons-pixel"] = whole(512, 384), -- the 192 in pixels: 32 each, 16 in a row
	studs = whole(128, 128), -- one stud of Roblox; UiKit repeats it
	stars = whole(256, 208), -- repeated
	halftone = whole(512, 512), -- grows towards the lower right corner
	rays = piece(0, 0, 512, 512, { sheet = "rays" }), -- beams that fade, with light in the middle
	light = piece(0, 516, 132, 132, { sheet = "rays" }), -- a soft spot of light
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

-- The icons by sheet, row after row. icons.json has the words to search them by.
Assets.icons = {
	["icons-1"] = {
		"coin", "coins", "cash", "gem", "gems", "currency", "basket", "gift", "crown", "trophy", "star", "heart",
		"egg", "paw", "gear", "rebirth", "book", "index", "bag", "backpack", "ticket", "potion", "clover",
		"bolt", "flame", "sword", "shield", "lock", "key", "clock", "check", "close", "plus", "minus", "arrow",
		"back", "close-white", "plus-white", "info", "warning", "search", "menu", "friends", "invite", "chat",
		"bell", "mail", "home", "shop", "cart", "tag", "vip", "chest", "lucky-block", "daily", "wheel",
		"upgrade", "portal", "speed", "magnet", "aura", "codes", "playtime", "dino",
	},
	["icons-2"] = {
		"cash-gold", "coin-silver", "gold-bar", "gem-pink", "gem-green", "gift-red", "box", "crate", "scroll",
		"map", "calendar", "compass", "hourglass", "dice", "target", "flag", "swords", "axe", "pickaxe",
		"hammer", "staff", "bow", "bomb", "dynamite", "rocket", "helm", "armour", "ring", "shovel",
		"watering-can", "tools", "wrench", "flame-blue", "bolt-blue", "water", "snow", "ice", "leaf",
		"clover-gold", "clover-purple", "clover-blue", "crystal", "ore", "ore-gold", "stone", "wood", "moon",
		"sun", "potion-green", "potion-red", "potion-blue", "potion-gold", "potion-purple", "egg-gold",
		"egg-dino", "egg-rainbow", "dino-foot", "bone", "meat", "skull", "ghost", "wings", "medal", "podium",
	},
	["icons-3"] = {
		"seed", "sprout", "wheat", "apple", "carrot", "strawberry", "mushroom", "burger", "pizza", "donut",
		"candy", "fish", "tree", "sunflower", "volcano", "tornado", "unlock", "refresh", "fast", "confirm", "up",
		"down", "trade", "play", "pause", "player", "music", "sound", "mute", "eye", "shirt", "trash", "dog",
		"cat", "fox", "panda", "lion", "unicorn", "dragon", "shark", "t-rex", "sauropod", "robot", "car", "boat",
		"plane", "ufo", "castle", "camera", "controller", "phone", "globe", "planet", "like", "party", "balloon",
		"palette", "bulb", "teddy", "football", "rainbow", "sparkles", "explosion", "devil",
	},
	["icons-big"] = {
		"coins", "cash", "gems", "gift", "chest", "lucky-block", "crown", "egg", "dino", "potion", "sword",
		"clover", "trophy", "rocket", "crystal", "star",
	},
	["icons-flat"] = {
		"coin", "cash", "gem", "basket", "cart", "bag", "gift", "crown", "trophy", "star", "heart", "egg", "paw",
		"gear", "rebirth", "book", "scroll", "backpack", "ticket", "potion", "clover", "bolt", "flame", "sword",
		"swords", "shield", "lock", "key", "clock", "check", "close", "plus", "minus", "arrow", "back", "info",
		"warning", "search", "menu", "friends", "player", "invite", "chat", "bell", "mail", "home", "chest",
		"calendar", "dice", "upgrade", "portal", "speed", "fast", "target", "map", "flag", "skull", "bow",
		"staff", "helm", "snow", "moon", "eye", "sound",
	},
} :: { [string]: { string } }

-- Other words for the same picture.
Assets.also = {
	sale = "tag", offer = "tag", price = "tag", spin = "wheel", teleport = "portal", world = "globe", pets = "paw", pet = "paw",
	settings = "gear", store = "shop", inventory = "backpack", fire = "flame", lightning = "bolt", energy = "bolt",
	luck = "clover", money = "cash", diamond = "gem", spark = "sparkles", food = "burger",
	help = "info", house = "home", timer = "clock", time = "clock", quest = "scroll", armor = "armour", helmet = "helm",
	dinosaur = "dino", footprint = "dino-foot", soccer = "football", undo = "back", next = "arrow", level = "upgrade",
	leaderboard = "podium", rank = "podium", delete = "trash", clothes = "shirt", skins = "shirt", language = "globe",
	reward = "daily", hatch = "egg", group = "friends", vote = "like", gamepad = "controller",
} :: { [string]: string }

export type Icon = { sheet: string, at: Vector2, size: Vector2 }
local where: { [string]: { [string]: Icon } } = { small = {}, big = {}, flat = {}, pixel = {} }
for sheet, names in Assets.icons do
	local big = sheet == "icons-big"
	local kind, side, row = if big then "big" elseif sheet == "icons-flat" then "flat" else "small", if big then 256 else 128, if big then 4 else 8
	for i, name in names do
		where[kind][name] = { sheet = sheet, at = Vector2.new((i - 1) % row * side, (i - 1) // row * side), size = Vector2.new(side, side) }
		if kind == "small" then
			local at = (tonumber(sheet:sub(-1)) :: number - 1) * 64 + i - 1
			where.pixel[name] = { sheet = "icons-pixel", at = Vector2.new(at % 16 * 32, at // 16 * 32), size = Vector2.new(32, 32) }
		end
	end
end

-- Where an icon lies; nil when the kit has none of that name. look: "flat" for a white sign,
-- "pixel" for pixel art; `big` takes the larger drawing if there is one.
function Assets.icon(name: string, look: string?, big: boolean?): Icon?
	local own = if where.small[name] or where.flat[name] then name else Assets.also[name] or name
	if look == "flat" and where.flat[own] then
		return where.flat[own]
	elseif look == "pixel" then
		return where.pixel[own]
	end
	return (if big then where.big[own] else nil) or where.small[own]
end

-- The ids that studio_upload_images wrote, if it did.
local written: { [string]: string } = {}
local module = (script.Parent :: any):FindFirstChild("ImageIds")
if module then
	local ok, ids = pcall(require, module)
	written = if ok and type(ids) == "table" then ids else {}
end

-- The id of a file of textures/, first from the caller's own list.
function Assets.id(file: string, own: { [string]: string }?): string?
	local id = own and own[file] or written[file] or (Assets.textures[file] and Assets.textures[file].id)
	return if id and id ~= "" then id else nil
end

-- What is to be uploaded before a style can be shown: names of files without an id.
function Assets.missing(files: { string }, own: { [string]: string }?): { string }
	local out = {}
	for _, file in files do
		if not Assets.id(file, own) then
			table.insert(out, file)
		end
	end
	return out
end

function Assets.report(files: { string }): string
	local paths = {}
	for i, file in files do
		paths[i] = `library:ui-kit/textures/{file}.png`
	end
	return `UiKit has no id for {#files} pictures. Run the tool studio_upload_images(kit = "ui-kit", into = the place of the kit): it uploads them and writes the ModuleScript ImageIds beside UiKit. `
		.. `By hand: upload {table.concat(paths, ", ")} and let a ModuleScript ImageIds beside UiKit return \{ ["{files[1]}"] = "rbxassetid://...", ... }.`
end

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
