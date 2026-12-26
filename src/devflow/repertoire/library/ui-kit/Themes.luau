--!strict
--[[
	Themes: every style of the kit as plain data. A new style is one more table: copy the nearest
	one with `Themes.like("glossy-simulator", { ... })` and change what differs.

	Colours are hex text. A paint is a list of 1 to 5 colours from light to dark; `lean` turns it
	(90: from top to bottom). Lengths are units of a 1280 x 720 board.
]]

export type Face = { family: string, weight: string, italic: boolean? }
export type Theme = { [string]: any }

local MONT = "Montserrat"
local function face(family: string, weight: string?, italic: boolean?): Face
	return { family = family, weight = weight or "Regular", italic = italic }
end

local RARITY = {
	common = { "#c9d1dc", "#7c8798" },
	uncommon = { "#8df08a", "#1f9e3c" },
	rare = { "#5ab4ff", "#1656d8" },
	epic = { "#d07aff", "#7a1fd8" },
	legendary = { "#ffd84a", "#f07a0a" },
	mythic = { "#ff7a9a", "#c8103f" },
}

local Themes: any = {}

-- 1. Studs: sharp blocks in black ink, a bright line inside, small square studs over everything.
-- A paint may bring `line` (the bright line), `foot` (the dark band below) and `lean`.
Themes.studs = {
	title = "Studs",
	shape = "block",
	corner = 0,
	ink = { "#05060d", 3 },
	edge = { 2.5, 0.5, 0.1 }, -- width, how much lighter above, below
	lip = 6, -- the dark band below a button
	pitch = { 24, 15 }, -- from stud to stud: panels and cards, buttons
	gloss = "back",
	paper = { "#0f3446", "#1a4657", "#2f5b68" },
	paperSee = 0.03,
	rim = { "#2c6a7e", "#4b8796" },
	card = { "#20495a", "#17394a", line = { "#0b2532", "#0b2532" } },
	header = { style = "bar", paint = { "#05d8ff", "#0aa8ff", "#0a80ff", line = { "#7dfaff", "#1fe4ff" }, foot = "#0c4fae" }, height = 64, over = 10 },
	close = { paint = { "#ff2f63", "#f4002f", "#c80024", line = "#ff5f8c", foot = "#6d0016" }, side = 44, icon = "close-white" },
	fonts = { title = face(MONT, "Heavy"), text = face(MONT, "ExtraBold"), number = face(MONT, "Heavy") },
	words = { title = 42, head = 32, text = 19, small = 15, money = 44 },
	letters = { ink = 0.105, deep = 0.05 },
	colours = {
		text = "#ffffff", mute = "#a9c4cf", accent = "#0aa8ff", good = "#62f000", bad = "#f4002f",
		gold = "#ffc21a", info = "#0aa8ff", second = "#1c4a5a", dark = "#0a0c16",
	},
	paints = {
		accent = { "#16deff", "#0a9dff", "#0a66f4", line = "#2cf2ff", foot = "#0b2f8a" },
		info = { "#16deff", "#0a9dff", "#0a66f4", line = "#2cf2ff", foot = "#0b2f8a" },
		good = { "#a8ff30", "#64f000", "#36c800", line = "#caff62", foot = "#1b5a00" },
		gold = { "#ffdc1e", "#ffb200", "#f28c00", line = "#fff06a", foot = "#8a4a00" },
		orange = { "#ffb21a", "#ff8a00", "#f45e00", line = "#ffcf55", foot = "#8a2f00" },
		bad = { "#ff6a3c", "#f2301e", "#b81212", line = "#ff9a62", foot = "#5e0808" },
		pink = { "#ff74e4", "#f224b4", "#b40c88", line = "#ffa4f2", foot = "#5e0648" },
		second = { "#2f6878", "#1d4b5b", line = "#4f93a4", foot = "#0b222c" },
		normal = { "#f4f6fa", "#c6ccd6", "#9ca4b2", line = "#ffffff", foot = "#4c5260" },
		diamond = { "#2ae4ff", "#22a2ff", "#0a5cf2", line = "#8af6ff", foot = "#0a2f8a" },
		rainbow = { "#ff2626", "#ffcf14", "#34ee2a", "#16b2ff", "#8638ff", "#ff26cc", line = { "#ffffff", "#ffe9ff" }, foot = "#3c0a5a", lean = 0 },
	},
	tile = { see = 0.42, line = 0.35, ink = 0.2 }, -- the buttons at the side: how much of the world shows
	badge = "square",
	cards = "dark",
	rays = true,
	bar = "#5fa3b4",
	layers = { studs = 0.6, floor = 0.74, gloss = 0.86 },
	motion = { open = "pop", f = 2.8, z = 0.55, stagger = 0.04 },
	rarity = {
		common = { "#e4e8ef", "#8d96a6" }, uncommon = { "#8dff4a", "#2fae1a" }, rare = { "#35c8ff", "#0a5cf2" },
		epic = { "#d068ff", "#7a1fe0" }, legendary = { "#ffd91e", "#f07a00" }, mythic = { "#ff5a7a", "#c8002f" },
	},
}

-- 2. Glossy simulator: round, wet, bubbly; white panels, candy colours, a pill for the title.
Themes["glossy-simulator"] = {
	title = "Glossy simulator",
	shape = "round",
	corner = 20,
	ink = { "#1b1546", 4 },
	edge = { 2.5, 0.62, 0.3 },
	lip = 9,
	gloss = "bubble",
	paper = { "#ffffff", "#e6f3ff", "#c3e1ff" },
	rim = { "#ffffff", "#9fd0ff" },
	card = { "#ffffff", "#d9ecff", line = { "#ffffff", "#b8dcff" }, foot = "#8fb8e6" },
	header = { style = "pill", paint = { "#ff93dc", "#ff48ae", "#ee1f8c", line = "#ffc2ec", foot = "#a30a5e" }, height = 76 },
	close = { paint = { "#ff8a8a", "#ff3b4f", "#e0152f", line = "#ffb8b8", foot = "#8d0a1f" }, side = 56, icon = "close-white" },
	fonts = { title = face(MONT, "Heavy"), text = face(MONT, "ExtraBold"), number = face(MONT, "Heavy") },
	words = { title = 44, head = 30, text = 19, small = 15, money = 34 },
	letters = { ink = 0.115, deep = 0.06 },
	colours = {
		text = "#ffffff", mute = "#dfe9ff", accent = "#1fa8ff", good = "#4fdc1f", bad = "#ff3b4f",
		gold = "#ffc21a", info = "#1fa8ff", second = "#a56bff", dark = "#1b1546",
	},
	paints = {
		accent = { "#7fe0ff", "#2bb4ff", "#0f8df2", line = "#c6f3ff", foot = "#0a559e" },
		info = { "#7fe0ff", "#2bb4ff", "#0f8df2", line = "#c6f3ff", foot = "#0a559e" },
		good = { "#c2ff6a", "#62e82a", "#30c216", line = "#e4ffb4", foot = "#17750c" },
		gold = { "#fff07a", "#ffcb1f", "#ffa400", line = "#fff9c4", foot = "#b05c00" },
		orange = { "#ffcf70", "#ff9a2b", "#ff7410", line = "#ffe6b4", foot = "#a83c00" },
		bad = { "#ff9a9a", "#ff4a5c", "#e81c3a", line = "#ffcaca", foot = "#8d0a1f" },
		pink = { "#ffaae8", "#ff5cc0", "#f0309c", line = "#ffd8f4", foot = "#980f5c" },
		second = { "#d3b0ff", "#a56bff", "#8142f0", line = "#ead8ff", foot = "#4a1f9e" },
	},
	badge = "round",
	rays = true,
	layers = { gloss = 0.42, stars = 0.93 },
	motion = { open = "pop", f = 2.6, z = 0.42, stagger = 0.05 },
	rarity = {
		common = { "#eef3fb", "#a9b8cf" }, uncommon = { "#b9ff8a", "#35b51f" }, rare = { "#8fdcff", "#1a84ee" },
		epic = { "#e0a8ff", "#9038f0" }, legendary = { "#ffe66a", "#ff9400" }, mythic = { "#ff9ab8", "#f0245c" },
	},
}

-- 3. Neon glass: dark violet glass, a glowing rim, cut corners, a leaning ribbon, one lime button.
Themes["neon-glass"] = {
	title = "Neon glass",
	shape = "cut",
	corner = 3,
	ink = { "#0a0414", 3 },
	edge = { 2, 0.7, 0.35 },
	rim = { "#e0b0ff", "#a43bff" }, -- the edge of a window
	lip = 0,
	paper = { "#1c0f33", "#0f0820" },
	paperSee = 0.12,
	card = { "#7a2be0", "#3a1470", "#170a2c" },
	header = { style = "ribbon", paint = { "#d07aff", "#a02bf0", "#6a14c8" }, height = 76, over = 26, turn = -2, upper = true },
	close = { paint = { "#ff6a7e", "#e0183a" }, turn = 45 },
	fonts = { title = face(MONT, "Heavy"), text = face(MONT, "Bold"), number = face(MONT, "ExtraBold") },
	words = { title = 42, head = 24, text = 17, small = 14 },
	letters = { ink = 0.09, deep = 0.06 },
	colours = {
		text = "#ffffff", mute = "#b7a6d8", accent = "#a02bf0", good = "#8be800", bad = "#e0183a",
		gold = "#ffb84a", info = "#3a8cff", second = "#5a1fb0", dark = "#1a0b2e",
	},
	glow = { "#a43bff", 26, 0.35 },
	cards = "glass", -- dark glass: the colour of the rarity in the edge and in the light behind the art
	well = { "#0b0418", "#170a2c", line = { "#5a2a9c", "#3a1a6c" } },
	layers = { gloss = 0.86, halftone = 0.88 },
	sounds = { press = "ui-click-tech" },
	motion = { open = "drop", f = 2.4, z = 0.55, stagger = 0.04 },
	rarity = RARITY,
}

-- 4. Studded slab: a thick block that stands in the world; bevels, relief studs, cast letters.
Themes["studded-slab"] = {
	title = "Studded slab",
	shape = "slab",
	corner = 0,
	ink = { "#0d0f18", 0 },
	edge = { 0, 0, 0 },
	lip = 0,
	paper = { "#3a3f4c", "#23262f" },
	card = { "#ffc21f", "#e8a800", "#b87a00" },
	header = { style = "bar", paint = { "#4ac8ec", "#12a9d6", "#0a6f9a" }, height = 92, over = 16, upper = true },
	close = { paint = { "#ff5a6a", "#e0162b", "#8a0818" } },
	fonts = { title = face(MONT, "Heavy"), text = face(MONT, "ExtraBold"), number = face(MONT, "Heavy") },
	words = { title = 74, head = 34, text = 22, small = 17 },
	letters = { ink = 0.12, deep = 0.13 },
	colours = {
		text = "#ffffff", mute = "#dfe6f2", accent = "#12a9d6", good = "#1fb34a", bad = "#e0162b",
		gold = "#ffe01f", info = "#12a9d6", second = "#a01df0", dark = "#0d0f18",
	},
	pitch = { 32, 32 },
	layers = { studs = 0.25, bevel = 0 },
	motion = { open = "drop", f = 2.1, z = 0.5, stagger = 0.06 },
	rarity = RARITY,
	depth = { body = 1.2, plate = 0.3, header = 0.45, button = 0.22 }, -- studs, for World.slab
}

-- 5. Editorial slant: flat sheets in white and ink, condensed type, one hot rule, hung in perspective.
Themes["editorial-slant"] = {
	title = "Editorial slant",
	shape = "sheet",
	corner = 1,
	ink = { "#0a0c14", 0 },
	edge = { 0, 0, 0 },
	lip = 0,
	paper = { "#f7f7f8" },
	paperSee = 0.04,
	card = { "#f7f7f8" },
	header = { style = "bare", paint = { "#26262b" }, height = 66, rule = "#ff5a1f" },
	close = { paint = { "#26262b" } },
	fonts = { title = face("Oswald", "SemiBold"), text = face("Oswald"), number = face("Oswald", "SemiBold") },
	words = { title = 56, head = 34, text = 22, small = 18 },
	letters = { ink = 0, deep = 0 },
	colours = {
		text = "#26262b", mute = "#6f7078", accent = "#0a9fe0", good = "#6fbf3a", bad = "#c0183f",
		gold = "#f0a01f", info = "#0a9fe0", second = "#26262b", dark = "#26262b", onPaint = "#ffffff",
	},
	icons = "flat",
	shadow = { "#0a0c14", 9, 0.55, 5 }, -- colour, blur, transparency, how far down
	layers = { halftone = 0.86 },
	sounds = { press = "ui-click-soft" },
	motion = { open = "slide", f = 2.4, z = 0.68, stagger = 0.045 },
	rarity = RARITY,
	tilt = { 15, -4 }, -- degrees, for World.panel
}

-- 6. Torn ink: a dry brush stroke in the air of the game, thin light, faint circles.
Themes["torn-ink"] = {
	title = "Torn ink",
	shape = "torn",
	corner = 2,
	ink = { "#050a18", 0 },
	edge = { 1.5, 0.4, 0.1 },
	lip = 0,
	paper = { "#0a1330", "#050a18" },
	paperSee = 0.06,
	card = { "#0d1836", "#070d1e" },
	header = { style = "bare", paint = { "#ffffff" }, height = 60, upper = true },
	close = { paint = { "#1a2c66", "#0a1330" }, turn = 45 },
	fonts = { title = face("TitilliumWeb", "Heavy"), text = face("TitilliumWeb", "SemiBold"), number = face("TitilliumWeb", "Heavy", true) },
	words = { title = 40, head = 28, text = 19, small = 16 },
	letters = { ink = 0.08, deep = 0 },
	colours = {
		text = "#ffffff", mute = "#a9b8d8", accent = "#2f8cff", good = "#8ff0ff", bad = "#ff3a5c",
		gold = "#ffc85a", info = "#8ff0ff", second = "#1a2c66", dark = "#050a18",
	},
	glow = { "#2f62ff", 14, 0.4 },
	icons = "flat",
	layers = { rings = 0.7 },
	sounds = { press = "ui-click-tech" },
	motion = { open = "wipe", f = 2.8, z = 0.6, stagger = 0.05 },
	rarity = RARITY,
}

-- 7. Pixel fantasy: bronze frames, blackletter, everything in whole pixels and in steps.
Themes["pixel-fantasy"] = {
	title = "Pixel fantasy",
	shape = "pixel",
	corner = 0,
	pixel = 3, -- one pixel of the art in units
	ink = { "#08070a", 3 },
	edge = { 3, 0, 0 },
	bronze = { "#4a3833", "#7d5f51", "#ab8c6e", "#e2d2a4" },
	lip = 0,
	paper = { "#1a181b" },
	card = { "#242022" },
	header = { style = "banner", paint = { "#241f1e" }, height = 64 },
	close = { paint = { "#5a3a2a" } },
	fonts = { title = face("GrenzeGotisch", "SemiBold"), text = face("PressStart2P"), number = face("PressStart2P") },
	words = { title = 46, head = 30, text = 15, small = 12, money = 17 },
	letters = { ink = 0, deep = 0.06 },
	colours = {
		text = "#a98d72", mute = "#86705f", accent = "#4a332a", good = "#4a332a", bad = "#a82a34",
		gold = "#e2d2a4", info = "#2a62a8", second = "#332826", dark = "#08070a", bright = "#e2d2a4",
	},
	bars = { health = { "#e8747a", "#a82a34", "#6a1424" }, mana = { "#6aa8e0", "#2a62a8", "#163a70" }, stamina = { "#6ac890", "#2a8a56", "#125034" } },
	icons = "pixel",
	layers = {},
	sounds = { press = "ui-click-soft", open = "ui-page" },
	motion = { open = "roll", f = 3, z = 1, stagger = 0.03, steps = 20 },
	rarity = {
		common = { "#a98d72", "#7d5f51" }, uncommon = { "#6ac890", "#2a8a56" }, rare = { "#6aa8e0", "#2a62a8" },
		epic = { "#b08ad8", "#5a3a8a" }, legendary = { "#e2d2a4", "#c8602a" }, mythic = { "#e8747a", "#a82a34" },
	},
}

-- 8. Anime store: violet, a bolt of lightning, leaning cards, swirling clouds, lime buttons.
Themes["anime-store"] = {
	title = "Anime store",
	shape = "slant",
	corner = 9,
	lean = 12, -- how far the upper edge stands to the right
	ink = { "#1b0733", 4 },
	edge = { 4, 1, 1 },
	rim = { "#ffe6ff", "#ff6af0" },
	lip = 0,
	paper = { "#7a2bff", "#a464ff", "#8a3dff" },
	card = { "#ff7af2", "#c42bf5", "#7a1fe0" },
	header = { style = "bare", paint = { "#ffc2fb", "#ff6af0", "#d02bff" }, height = 84, turn = -6, upper = true },
	close = { paint = { "#ff6ad8", "#d0208a" } },
	fonts = { title = face(MONT, "Heavy", true), text = face(MONT, "Heavy", true), number = face(MONT, "Heavy") },
	words = { title = 62, head = 28, text = 19, small = 15 },
	letters = { ink = 0.11, deep = 0.09 },
	colours = {
		text = "#ffffff", mute = "#dcc2ff", accent = "#c42bf5", good = "#8be800", bad = "#ff2f6a",
		gold = "#ffd23a", info = "#3a8cff", second = "#6a1ff8", dark = "#1b0733",
	},
	glow = { "#ff5af0", 22, 0.4 },
	layers = { gloss = 0.82, halftone = 0.6, stars = 0.6 },
	motion = { open = "slide", f = 2.4, z = 0.5, stagger = 0.08 },
	rarity = RARITY,
}

-- 9. Anime index: a torn comic header, halftone, cards by rarity in rows, a bar of what is found.
Themes["anime-index"] = {
	title = "Anime index",
	shape = "round",
	corner = 5,
	ink = { "#12060f", 4 },
	edge = { 3, 0.7, 0.2 },
	rim = { "#ff7a9c", "#8a1238" },
	lip = 0,
	paper = { "#3a1026", "#1c0814" },
	paperSee = 0.04,
	card = { "#a83bff", "#5a14a8", "#1f0838" },
	header = { style = "ribbon", paint = { "#ff4a78", "#d81448", "#8a0a30" }, height = 78, over = 22, turn = 3 },
	close = { paint = { "#ff5a86", "#c2143f" } },
	fonts = { title = face(MONT, "Heavy"), text = face(MONT, "ExtraBold"), number = face(MONT, "Heavy") },
	words = { title = 46, head = 22, text = 16, small = 13 },
	letters = { ink = 0.11, deep = 0.08 },
	colours = {
		text = "#ffffff", mute = "#d8b4c4", accent = "#d81448", good = "#5cd81f", bad = "#c2143f",
		gold = "#ffc62e", info = "#3a8cff", second = "#6a1fd8", dark = "#12060f",
	},
	glow = { "#ff2f6a", 18, 0.6 },
	cards = "dark",
	rays = true,
	sparks = true, -- stars on the corners of the best cards
	layers = { halftone = 0.62, gloss = 0.86 },
	motion = { open = "drop", f = 2.4, z = 0.5, stagger = 0.03 },
	rarity = RARITY,
}

-- 10. Cosmic profile: a leaning frame of neon, a broken header with great stars, chrome bars.
Themes["cosmic-profile"] = {
	title = "Cosmic profile",
	shape = "slant",
	corner = 6,
	lean = 26,
	ink = { "#0a0414", 4 },
	edge = { 4, 0.3, 0 },
	rim = { "#e8a0ff", "#8a2bff" },
	lip = 0,
	paper = { "#1a0b30", "#0c0518" },
	card = { "#2a1050", "#12061f" },
	header = { style = "ribbon", paint = { "#c43bff", "#8a1ff0", "#e06aff" }, height = 88, over = 24, turn = 2, stars = true },
	close = { paint = { "#ff5a78", "#d81438" } },
	fonts = { title = face("FredokaOne"), text = face("FredokaOne"), number = face("FredokaOne") },
	words = { title = 50, head = 28, text = 20, small = 16 },
	letters = { ink = 0.1, deep = 0.07 },
	colours = {
		text = "#ffffff", mute = "#c49aff", accent = "#8a2bff", good = "#4ae81f", bad = "#f0204a",
		gold = "#ffd23a", info = "#1f7af0", second = "#5a1fb0", dark = "#0a0414",
	},
	glow = { "#b43bff", 24, 0.3 },
	cards = "glass",
	well = { "#160828", "#0a0414", line = { "#c06aff", "#5a1fb0" } },
	bars = { chrome = { "#ffffff", "#ffd84a", "#e89a0a" } },
	layers = { halftone = 0.75, gloss = 0.84 },
	sounds = { press = "ui-click-tech" },
	motion = { open = "slide", f = 2.2, z = 0.55, stagger = 0.06 },
	rarity = RARITY,
}

-- How wide the letters 32 to 126 are, two digits each, in hundredths of TextSize: for UiKit:wide.
Themes.widths = {
	Montserrat700 = "2324365952726019292936492132213256324849574952515452212149494948856363596855526366274461507866696069605251656195595555303230494149515748575232575725255425865754575735443656497749494532253249",
	Montserrat800 = "2425386053746220303037502332233456334949575053525553232350505049856463606855536366284662507866696069615352646397605756323432504149525749575333585726265626865755575736453757517851514634263450",
	Montserrat900 = "2526406154756421313139512532253657345050585154535654252551515150856663606855536366294763517866706170615454646499635856343634514149525750585435585827275827855856575737463857538053534736263651",
	FredokaOne400 = "2122356239696217323242442036204350345050494446464846202052405242756353565853535958214553497260645269524860606583615753294429436840494943494737485021214427705050484838403750536647504831183154",
	Oswald400 = "1514183333604109201827281320132535263232333234263434131525282533613335353627263638172033274536363237353228373449333228232521302319283028302819303015162915463029303022252130264026262320162230",
	Oswald600 = "1717233533663911222128301522162837263434353436293536181827292733633639373930293940202337294737393739393430393548343329232822322420303331333121333317183318503332333325282333284029292624172532",
	GrenzeGotisch600 = "1119233734613912181822421522142534253027322631293031141439403930584139313936343642252640326041383738413631413549343337172117363214293124312819303116163116483332323123252133294430292721152139",
	TitilliumWeb600 = "1417263737374615191928371628162937373737373737373737161737373729643940364236354044181938315645433943413635433960373635233123374117333529363323353616163317553635353524312436325031323023172337",
	TitilliumWeb900 = "1419363636444617212127361923193636363636363636363636191936363631684240354336344143192140325645444044413834423960383937223622423928373731373624373818183618573837373724322438365235363324192436",
	PressStart2P400 = "9999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999999",
}

-- A new theme from an old one: tables are joined, everything else is replaced.
function Themes.like(name: string, change: { [string]: any }): Theme
	local function join(a: any, b: any): any
		local out = table.clone(a)
		for key, value in b do
			local old = out[key]
			out[key] = if type(value) == "table" and type(old) == "table" and #value == 0 and #old == 0 then join(old, value) else value
		end
		return out
	end
	return join(assert(Themes[name], `no theme {name}`), change)
end

return Themes
