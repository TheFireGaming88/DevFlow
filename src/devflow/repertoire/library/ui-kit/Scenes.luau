--!strict
--[[
	Scenes: the interface of each style's picture, whole. Run the one of your style first, compare
	Studio with the picture, then change words, icons and offers to those of the game:

	local ui = UiKit.new({ parent = player.PlayerGui, theme = "studs" })
	Scenes.show(ui)
]]

local Scenes: any = {}

local function box(parent: Instance, name: string, size: UDim2, position: UDim2, anchor: Vector2?): Frame
	local made = Instance.new("Frame")
	made.Name, made.BackgroundTransparency, made.BorderSizePixel = name, 1, 0
	made.Size, made.Position, made.AnchorPoint = size, position, anchor or Vector2.zero
	made.Parent = parent
	return made
end

local function list(parent: Instance, gap: number): ()
	local made = Instance.new("UIListLayout")
	made.Padding, made.SortOrder = UDim.new(0, gap), Enum.SortOrder.LayoutOrder
	made.Parent = parent
end

-- Two columns of square buttons at the left edge: { icon, text, paint, badge, tag }.
local function side(ui: any, entries: { any }, cell: number, position: UDim2, onClick: (number) -> ()): { any }
	local frame = box(ui.root, "Side", UDim2.fromOffset(cell * 2 + 12, math.ceil(#entries / 2) * (cell + 12)), position)
	ui:grid(frame, Vector2.new(cell, cell), 10)
	local made = {}
	for i, one in entries do
		made[i] = ui:iconButton(frame, { icon = one[1], text = one[2], paint = one[3], badge = one[4], tag = one[5], side = cell, order = i, onClick = function()
			onClick(i)
		end })
	end
	return made
end

-- --- studs: a park of dug up dinosaurs -------------------------------------------------------

local DINOS = {
	{ "dino", "T-Rex", "legendary", "$67/s" }, { "sauropod", "Longneck", "epic", "$41/s" }, { "t-rex", "Raptor", "rare", "$22/s" }, { "egg-dino", "Mossy Egg", "uncommon", "$9/s" }, { "bone", "Old Rib", "common", "$3/s" },
	{ "dino-foot", "Big Claw", "rare", "$18/s" }, { "dragon", "Horned One", "mythic", "$95/s" }, { "skull", "Cave King", "epic", nil }, { "shark", "Deep Fin", "legendary", nil }, { "wings", "First Wing", "mythic", nil },
}

function Scenes.studs(ui: any): any
	local root, made = ui.root, {} :: any
	-- where to go: the place of the round is larger
	local places = box(root, "Places", UDim2.fromOffset(620, 66), UDim2.new(0.5, 0, 0, 10), Vector2.new(0.5, 0))
	for i, one in { { "Museum", "accent", 176, 52 }, { "Dig Site", "orange", 220, 66 }, { "My Camp", "good", 176, 52 } } do
		ui:button(places, { text = one[1], paint = one[2], size = UDim2.fromOffset(one[3], one[4]), position = UDim2.fromOffset(({ 0, 192, 428 })[i], 0), words = if i == 2 then 38 else 29 })
	end

	-- what to do next
	local quest = ui:plate(root, { role = "card", name = "Quest", paint = { "#173f50", "#0e2c3a", line = { "#3f7f92", "#24586a" } }, see = 0.12, foot = false, size = UDim2.fromOffset(256, 88), position = UDim2.new(1, -10, 0, 98), anchor = Vector2.new(1, 0) })
	ui:icon(quest.body, "bone", { size = UDim2.fromOffset(64, 64), position = UDim2.new(0, 42, 0.5, 0) })
	ui:text(quest.body, { text = "Skeleton Hunt", style = "number", size = 21, box = UDim2.new(1, -92, 0, 26), position = UDim2.fromOffset(82, 7) })
	ui:text(quest.body, { text = "Find 5 amber fossils", size = 15, colour = ui.theme.colours.mute, box = UDim2.new(1, -92, 0, 20), position = UDim2.fromOffset(82, 32) })
	made.quest = ui:bar(quest.body, { paint = "gold", value = 3, max = 5, size = UDim2.new(1, -98, 0, 20), position = UDim2.fromOffset(84, 56), show = function(value: number, max: number)
		return `{math.floor(value + 0.5)}/{max}`
	end })

	made.side = side(ui, {
		{ "basket", "Shop", "bad", nil, "SALE!" }, { "index", "Index", "accent", 3 },
		{ "egg-dino", "Hatch", "good" }, { "backpack", "Finds", "orange" },
		{ "gift", "Daily", "#8a2bd8", "!" }, { "rebirth", "Rebirth", "#c0305a" },
	}, 80, UDim2.new(0, 10, 0.5, -160), function(i)
		if i == 1 then
			made.index:close()
			made.shop:open()
		elseif i == 2 then
			made.shop:close()
			made.index:open()
		end
	end)

	-- money below on the left, boosts on the right
	made.amber = ui:currency(root, { icon = "crystal", value = 1240, paint = "pink", position = UDim2.new(0, 12, 1, -120) })
	made.cash = ui:currency(root, { icon = "cash", value = 48250, prefix = "$", paint = "good", position = UDim2.new(0, 12, 1, -66), onAdd = function()
		made.shop:open()
	end })
	made.boosts = ui:boosts(root, { list = { { "clover", "x3" }, { "magnet", "+20%" }, { "speed", "4:12" } }, side = 62, position = UDim2.new(1, -20, 1, -12), anchor = Vector2.new(1, 1) })

	-- the shop
	local shop = ui:window({ title = "Fossil Shop", icon = "shop", size = Vector2.new(640, 584), position = UDim2.new(0.5, -10, 0.5, 34), dim = false })
	made.shop = shop
	list(shop.body, 14)
	made.block = ui:offer(shop.body, { title = "Lucky Dig Block", icon = "lucky-block", paint = { "#ff9a3c", "#f24a1c", "#c81c10", line = { "#ffd98a", "#ff8a4a" } }, tag = "NEW!", currency = "currency", size = UDim2.new(1, 0, 0, 218), order = 1,
		items = { { "bone", "common", "$3/s", "60%" }, { "egg-dino", "uncommon", "$9/s", "28%" }, { "sauropod", "epic", "$41/s", "10%" }, { "dino", "legendary", "$67/s", "2%" } },
		prices = { { 49, "good", "1 block" }, { 399, "pink", "10 blocks" } },
	})
	made.pass = ui:offer(shop.body, { title = "Ranger Pass", note = "Double pay for every bone you sell, for good.", icon = "vip", paint = "gold", tag = "LAST 2 DAYS", price = 199, was = 399, best = "HALF PRICE", currency = "currency", size = UDim2.new(1, 0, 0, 160), order = 2, onGift = function() end, onBuy = function() end })
	local pair = box(shop.body, "Pair", UDim2.new(1, 0, 0, 150), UDim2.new())
	pair.LayoutOrder, pair.AutomaticSize = 3, Enum.AutomaticSize.Y
	ui:offer(pair, { title = "2x Cash", note = "Runs until you leave.", icon = "cash", paint = "pink", price = 79, currency = "currency", half = true, size = UDim2.new(0.5, -7, 0, 150) })
	ui:offer(pair, { title = "3x Luck", note = "Rarer bones for an hour.", icon = "clover", paint = "good", price = 99, currency = "currency", half = true, size = UDim2.new(0.5, -7, 0, 150), position = UDim2.new(0.5, 7, 0, 0) })

	-- the index, with a column of finishes beside it
	local index = ui:window({ title = "Dino Index", icon = "index", count = "7/40", size = Vector2.new(640, 560), position = UDim2.new(0.5, -108, 0.5, 34), dim = false })
	made.index = index
	made.tabs = ui:tabs(index.plate.body, { list = { { "Normal", "normal" }, { "Gold", "gold" }, { "Diamond", "diamond" }, { "Rainbow", "rainbow" } }, size = Vector2.new(166, 64), gap = 14, position = UDim2.new(1, 18, 0, 92), words = 30, picked = 1, step = 8 })
	ui:grid(index.body, Vector2.new(140, 178), 10)
	made.cards = {}
	for i, one in DINOS do
		made.cards[i] = ui:card(index.body, { icon = one[1], name = one[2], rarity = one[3], top = one[3]:upper(), rate = one[4], unknown = one[4] == nil, order = i, tall = 178 })
	end
	shop:open()

	function made.step(t: number): ()
		if made.at == nil and t > 2.8 then
			made.at = 1
			shop:close()
			index:open()
			ui:stagger(made.cards, 0.1)
		elseif made.at == 1 and t > 4.4 then
			made.at = 2
			made.tabs:pick(2)
			made.cash:set(61400)
		end
	end
	return made
end

-- --- glossy simulator: a shop of small animals ------------------------------------------------

Scenes["glossy-simulator"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	made.coins = ui:currency(root, { icon = "coin", value = 5700000, short = true, width = 230, position = UDim2.fromOffset(18, 16), onAdd = function() end })
	made.gems = ui:currency(root, { icon = "gem", value = 2450, width = 220, position = UDim2.fromOffset(18, 78), onAdd = function() end })

	-- the level above
	local level = box(root, "Level", UDim2.fromOffset(440, 60), UDim2.new(0.5, 0, 0, 16), Vector2.new(0.5, 0))
	made.level = ui:bar(level, { paint = "accent", value = 84, max = 100, size = UDim2.fromOffset(396, 42), position = UDim2.fromOffset(44, 9) })
	ui:text(level, { text = "Level 42", style = "number", size = 23, box = UDim2.fromOffset(180, 42), position = UDim2.fromOffset(80, 9), z = 9 })
	ui:text(level, { text = "8,450 / 10K", style = "number", size = 19, align = "Right", box = UDim2.fromOffset(150, 42), position = UDim2.fromOffset(272, 9), z = 9 })
	ui:icon(level, "star", { size = UDim2.fromOffset(76, 76), position = UDim2.fromOffset(38, 30), z = 10, turn = -8 })

	made.side = side(ui, {
		{ "basket", "Shop", "bad" }, { "paw", "Pets", "gold", 3 },
		{ "egg-rainbow", "Hatch", "second" }, { "trade", "Trade", "accent" },
		{ "upgrade", "Upgrade", "good" }, { "gift", "Rewards", "pink", "!" },
	}, 88, UDim2.new(0, 16, 0.5, -150), function()
		made.shop:open()
	end)

	-- what runs, on the right
	local boost = box(root, "Boosts", UDim2.fromOffset(170, 330), UDim2.new(1, -16, 0.5, -150), Vector2.new(1, 0))
	ui:icon(boost, "gift-red", { size = UDim2.fromOffset(104, 104), position = UDim2.fromOffset(98, 52), turn = 6 })
	ui:text(boost, { text = "Starter Pack", style = "number", size = 20, align = "Center", box = UDim2.fromOffset(180, 26), position = UDim2.fromOffset(4, 92), paint = { "#fff27a", "#ffb81e" }, z = 9 })
	for i, one in { { "coins", "2x Coins", "gold" }, { "speed", "2x Speed", "accent" }, { "clover", "3x Luck", "good" } } do
		ui:button(boost, { text = one[2], icon = one[1], paint = one[3], iconSize = 0.9, words = 19, size = UDim2.fromOffset(166, 50), position = UDim2.fromOffset(4, 72 + i * 62) })
	end

	-- the team below
	made.team = ui:hotbar(root, { slots = 6, side = 74 })
	for i, name in { "cat", "fox", "unicorn", "panda" } do
		made.team:set(i, { icon = name })
	end

	local shop = ui:window({ title = "Pet Shop", icon = "paw", size = Vector2.new(680, 560), position = UDim2.new(0.5, -6, 0.5, 14), dim = false })
	made.shop = shop
	list(shop.body, 16)
	made.offer = ui:offer(shop.body, { title = "Rainbow Egg", note = "A unicorn in one of ten!", icon = "egg-rainbow", paint = "second", tag = "2 LEFT", price = 450, was = 900, best = "HALF", size = UDim2.new(1, 0, 0, 168), order = 1, main = true, onBuy = function()
		made.gems:set(2000)
	end })
	local goods = box(shop.body, "Goods", UDim2.new(1, 0, 0, 196), UDim2.new())
	goods.LayoutOrder = 2
	ui:grid(goods, Vector2.new(148, 196), 15)
	made.cards = {}
	for i, one in { { "cat", "Mochi", "common", 120 }, { "dog", "Biscuit", "uncommon", 260 }, { "fox", "Ember", "rare", 480 }, { "panda", "Bao", "epic", 750 } } do
		made.cards[i] = ui:card(goods, { icon = one[1], name = one[2], rarity = one[3], price = one[4], order = i, tall = 196 })
	end
	made.club = ui:offer(shop.body, { title = "Pet Club", note = "Six pets walk with you.", icon = "crown", paint = "gold", price = 299, currency = "currency", size = UDim2.new(1, 0, 0, 150), order = 3 })
	shop:open()
	ui:stagger(made.cards, 0.25)

	function made.step(t: number): ()
		if made.at == nil and t > 2.4 then
			made.at = 1
			made.offer:sweep(0.6)
			ui:burst(Vector2.new(740, 420), { icon = "gem", count = 10 })
			made.gems:set(2000)
		elseif made.at == 1 and t > 3 then
			made.at = 2
			made.won = ui:reward({ name = "Stardust", icon = "unicorn", rarity = "legendary", title = "You got a unicorn!", seconds = 2.2 })
		end
	end
	return made
end

-- --- neon glass: an armoury with a page for the piece that is picked ----------------------------

Scenes["neon-glass"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	local colours = ui.theme.colours
	local win = ui:window({ title = "Armory", icon = "helm", size = Vector2.new(1040, 690), position = UDim2.new(0.5, 0, 0.5, 26), dim = false })
	made.window = win
	local body = win.plate.body
	ui:currency(body, { icon = "gem", value = 2450, width = 160, position = UDim2.new(1, -236, 0, 10) })
	made.tabs = ui:tabs(body, { across = true, list = { { "Weapons", "accent", "sword" }, { "Charms", "second", "aura" }, { "Potions", "second", "potion" } }, size = Vector2.new(203, 48), gap = 10, position = UDim2.fromOffset(24, 72), words = 20, step = 0 })

	local field = ui:plate(body, { role = "well", name = "Goods", size = UDim2.fromOffset(645, 536), position = UDim2.fromOffset(18, 134) })
	local goods = box(field.body, "Grid", UDim2.new(1, -24, 1, -24), UDim2.fromOffset(12, 12))
	ui:grid(goods, Vector2.new(196, 160), 16)
	made.cards = {}
	local picked = 1
	for i, one in {
		{ "sword", "Edge of Dawn", "legendary", 800 }, { "bow", "Long Night", "rare", 650 }, { "hammer", "Old Thunder", "mythic", 900 },
		{ "staff", "Tide Caller", "rare", 720 }, { "shield", "Last Wall", "epic", 540 }, { "swords", "Twin Fangs", "uncommon", 380 },
		{ "axe", "Red Harvest", "mythic", 990 }, { "crown", "Quiet King", "epic", nil, "Level 40" }, { "bomb", "Loud Friend", "legendary", 1500 },
	} do
		made.cards[i] = ui:card(goods, { icon = one[1], name = one[2], rarity = one[3], price = one[4], locked = one[5], order = i, tall = 160, onClick = function()
			made.cards[picked]:pick(false)
			picked = i
			made.cards[i]:pick(true)
		end })
	end

	-- the piece itself, on the right
	local page = ui:plate(body, { role = "well", name = "Piece", size = UDim2.fromOffset(342, 598), position = UDim2.fromOffset(680, 72) })
	local stage = ui:plate(page.body, { role = "card", name = "Stage", paint = { "#6a2bd0", "#1a0838", "#4a1a9a", line = { "#f0c8ff", "#a43bff" } }, size = UDim2.fromOffset(314, 236), position = UDim2.fromOffset(14, 14), tall = 236, glow = "#a43bff" })
	ui:shine(stage, { rays = true, size = UDim2.fromOffset(500, 500), colour = "#e6b4ff", see = 0.45 })
	made.piece = ui:icon(stage.body, "sword", { size = UDim2.fromOffset(196, 196), z = 8 })
	ui:text(page.body, { text = "Edge of Dawn", style = "number", size = 28, align = "Center", box = UDim2.new(1, -20, 0, 34), position = UDim2.fromOffset(10, 258) })
	ui:text(page.body, { text = "LEGENDARY", style = "number", size = 16, align = "Center", box = UDim2.new(1, 0, 0, 20), position = UDim2.fromOffset(0, 292), paint = { "#ffe27a", "#ff9a1f" } })
	ui:text(page.body, { text = "Glows before the first light and cuts whatever has a shadow.", size = 15, align = "Center", wrap = true, colour = colours.mute, box = UDim2.new(1, -40, 0, 42), position = UDim2.fromOffset(20, 316) })
	made.bars = {}
	for i, one in { { "Power", "bad", 0.86, "86" }, { "Speed", "info", 0.62, "62" }, { "Luck", "good", 0.4, "40" } } do
		local y = 340 + i * 30
		ui:text(page.body, { text = one[1], size = 16, box = UDim2.fromOffset(70, 22), position = UDim2.fromOffset(20, y - 3) })
		made.bars[i] = ui:bar(page.body, { paint = one[2], value = one[3], size = UDim2.fromOffset(186, 16), position = UDim2.fromOffset(92, y) })
		ui:text(page.body, { text = one[4], style = "number", size = 16, align = "Right", box = UDim2.fromOffset(36, 22), position = UDim2.fromOffset(286, y - 3) })
	end
	for i, one in { { "swords", "bad" }, { "speed", "info" }, { "shield", "second" }, { "aura", "accent" } } do
		ui:iconButton(page.body, { icon = one[1], paint = one[2], side = 62, position = UDim2.fromOffset(20 + (i - 1) * 80, 460) })
	end
	made.buy = ui:button(page.body, { text = "Buy  800", icon = "gem", paint = "good", main = true, size = UDim2.fromOffset(306, 56), position = UDim2.fromOffset(18, 530) })
	win:open()
	ui:stagger(made.cards, 0.25)
	made.cards[1]:pick(true)

	function made.step(t: number): ()
		if made.at == nil and t > 2.4 then
			made.at = 1
			made.cards[1]:pick(false)
			made.cards[3]:pick(true)
		elseif made.at == 1 and t > 3.4 then
			made.at = 2
			made.buy.plate:sweep(0.6)
		end
	end
	return made
end

-- --- anime store: three packs on a violet sky ----------------------------------------------------

Scenes["anime-store"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	local colours = ui.theme.colours
	-- the page covers the screen: sky, stars, a bolt, clouds in the corners
	local sky = box(root, "Sky", UDim2.fromScale(1, 1), UDim2.new())
	sky.BackgroundTransparency, sky.BackgroundColor3, sky.ZIndex = 0, Color3.new(1, 1, 1), 0
	local fall = Instance.new("UIGradient")
	fall.Color, fall.Rotation = ColorSequence.new({ ColorSequenceKeypoint.new(0, Color3.fromHex("#4a12d8")), ColorSequenceKeypoint.new(0.55, Color3.fromHex("#8a35ff")), ColorSequenceKeypoint.new(1, Color3.fromHex("#c46aff")) }), 62
	fall.Parent = sky
	local stars = ui:picture(sky, "stars", { ImageColor3 = Color3.fromHex("#c9a0ff"), ImageTransparency = 0.88 })
	if stars then
		ui:tile(stars, 150, 122)
	end
	ui:picture(sky, "halftone", { ImageColor3 = Color3.fromHex("#4a12c8"), ImageTransparency = 0.55, ScaleType = Enum.ScaleType.Crop })
	ui:picture(sky, "light", { Size = UDim2.fromOffset(1100, 1000), Position = UDim2.fromScale(0.5, 0.52), AnchorPoint = Vector2.new(0.5, 0.5), ImageColor3 = Color3.fromHex("#ff9aff"), ImageTransparency = 0.5, ZIndex = 2 })
	local bolt = ui:picture(sky, "bolt", { Size = UDim2.new(0, 230, 1.06, 0), Position = UDim2.new(0, 6, -0.03, 0), ZIndex = 3 })
	if bolt then
		local shade = Instance.new("UIGradient")
		shade.Color, shade.Rotation = ColorSequence.new(Color3.fromHex("#ffd0ff"), Color3.fromHex("#b43bff")), 80
		shade.Parent = bolt
	end
	for i, at in { { 0, -60, 1, 60, 0, 1, 400 }, { 1, 60, 0, -36, 1, 0, 360 } } do
		local cloud = ui:picture(sky, "cloud", { Name = `Cloud{i}`, Size = UDim2.fromOffset(at[7], at[7] * 0.5625), Position = UDim2.new(at[1], at[2], at[3], at[4]), AnchorPoint = Vector2.new(at[5], at[6]), ZIndex = 4 })
		if cloud and i == 2 then
			cloud.Rotation = 180
		end
	end

	made.title = ui:text(root, { text = "BAZAAR", style = "title", size = 92, paint = ui.theme.header.paint, turn = -6, box = UDim2.fromOffset(470, 110), position = UDim2.fromOffset(44, 34), z = 9 })
	ui:sparkles(root, { { 0.03, 0.04, 70 }, { 0.4, 0.13, 46 }, { 0.62, 0.86, 40 }, { 0.93, 0.33, 54 } })
	local x = 560
	for i, name in { "DAILY", "STYLES", "GEMS" } do
		local on = i == 2
		local wide = ui:wide(name, 26, "number") + 16
		ui:text(root, { text = name, style = "number", size = 26, align = "Center", box = UDim2.fromOffset(wide, 34), position = UDim2.fromOffset(x, 62), colour = if on then "#ffffff" else colours.mute, z = 9 })
		if on then
			local rule = box(root, "Rule", UDim2.fromOffset(wide - 12, 5), UDim2.fromOffset(x + 6, 100))
			rule.BackgroundTransparency, rule.BackgroundColor3, rule.ZIndex = 0, Color3.new(1, 1, 1), 9
		end
		x += wide + 34
	end

	local shelf = box(root, "Shelf", UDim2.fromOffset(1010, 560), UDim2.new(0.5, 40, 0.5, 44), Vector2.new(0.5, 0.5))
	made.packs = {
		ui:pack(shelf, { title = "STAR PASS", icon = "crystal", with = { "coins", "potion" }, paint = { "#ff8af6", "#d838ff", "#7a1fe8", line = "#ffd0ff" }, time = "12d 7h", price = 799, currency = "currency", main = true, size = UDim2.fromOffset(380, 500), position = UDim2.fromOffset(0, 24) }),
		ui:pack(shelf, { title = "TIDE PACK", icon = "gems", with = { "coins", "potion-blue" }, paint = { "#7ae0ff", "#2f9bff", "#1f4ad8", line = "#c8f4ff" }, time = "3d 4h", price = 449, currency = "currency", size = UDim2.fromOffset(280, 400), position = UDim2.fromOffset(418, 78) }),
		ui:pack(shelf, { title = "EMBER PACK", icon = "gold-bar", with = { "coins", "potion-red" }, paint = { "#ffc85a", "#ff8a1f", "#d8430a", line = "#ffe6a8" }, time = "3d 4h", price = 299, was = 399, currency = "currency", size = UDim2.fromOffset(280, 400), position = UDim2.fromOffset(730, 78) }),
	}
	local purse = box(root, "Purse", UDim2.fromOffset(640, 56), UDim2.new(0.5, 40, 1, -24), Vector2.new(0.5, 1))
	made.purse = {}
	for i, one in { { "coin", 84300 }, { "gem-pink", 2140 }, { "currency", 360 } } do
		made.purse[i] = ui:currency(purse, { icon = one[1], value = one[2], width = 200, position = UDim2.fromOffset((i - 1) * 214, 0) })
	end
	made.back = ui:iconButton(root, { icon = "back", name = "Back", text = "BACK", paint = "bad", solid = true, side = 92, position = UDim2.new(1, -28, 1, -28), anchor = Vector2.new(1, 1), z = 12 })
	ui:stagger(made.packs, 0.15)

	function made.step(t: number): ()
		if made.at == nil and t > 2.2 then
			made.at = 1
			made.packs[1]:sweep(0.8)
		elseif made.at == 1 and t > 3.2 then
			made.at = 2
			made.packs[2]:sweep(0.6)
			made.purse[1]:set(91550)
		end
	end
	return made
end

-- --- anime index: the spirits that were found -----------------------------------------------------

local SPIRITS = {
	{ "dragon", "Ryujin", "mythic" }, { "fox", "Kitsu", "mythic" }, { "devil", "Oni", "mythic" }, { "unicorn", "Kirin", "mythic" }, { "lion", "Shishi", nil },
	{ "wings", "Tengu", "legendary" }, { "cat", "Neko", "legendary" }, { "shark", "Same", "legendary" }, { "flame-blue", "Hitodama", "legendary" }, { "ghost", "Yurei", nil },
	{ "panda", "Kuma", "rare" }, { "skull", "Gasha", "rare" }, { "robot", "Karakuri", "rare" }, { "bolt-blue", "Raiju", "rare" }, { "dog", "Inu", nil },
}

Scenes["anime-index"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	made.side = side(ui, {
		{ "shop", "Store", "gold" }, { "index", "Index", "bad" }, { "backpack", "Items", "info" },
		{ "swords", "Blades", "second" }, { "upgrade", "Upgrade", "good" }, { "scroll", "Quests", "#1aa8a0", 2 },
	}, 90, UDim2.new(0, 18, 0.5, -176), function() end)
	made.tabs = ui:tabs(root, { list = { { "Normal", { "#eef1f6", "#b4bac6", "#8a91a0" } }, { "Golden", "gold" }, { "Diamond", "info" }, { "Cursed", "bad" } }, size = Vector2.new(170, 56), gap = 14, position = UDim2.new(1, -194, 0.5, -170), words = 25, picked = 1, step = -12 })

	local win = ui:window({ title = "Spirit Index", icon = "index", size = Vector2.new(790, 640), position = UDim2.new(0.5, 4, 0.5, -24), dim = false })
	made.window = win
	ui:grid(win.body, Vector2.new(138, 160), 11)
	made.cards = {}
	for i, one in SPIRITS do
		local row = ({ "mythic", "legendary", "rare" })[math.ceil(i / 5)]
		made.cards[i] = ui:card(win.body, { icon = one[1], name = one[2], rarity = row, top = ({ "Mythic", "Legendary", "Rare" })[math.ceil(i / 5)], unknown = one[3] == nil, order = i, tall = 160 })
	end
	win.body.Size -= UDim2.fromOffset(0, 58)
	ui:text(win.plate.body, { text = "+5% power for every spirit", style = "number", size = 17, box = UDim2.fromOffset(400, 24), position = UDim2.new(0, 26, 1, -62) })
	ui:text(win.plate.body, { text = "12 / 60", style = "number", size = 17, align = "Right", box = UDim2.fromOffset(200, 24), position = UDim2.new(1, -226, 1, -62) })
	made.found = ui:bar(win.plate.body, { paint = "good", value = 12, max = 60, size = UDim2.new(1, -52, 0, 22), position = UDim2.new(0, 26, 1, -36) })

	made.team = ui:hotbar(root, { slots = 7, side = 80 })
	for i, name in { "egg-gold", "potion", "gem", "scroll", "crown", "key", "shuriken" } do
		made.team:set(i, { icon = if name == "shuriken" then "star" else name, count = if i == 2 then 7 else nil })
	end
	win:open()
	ui:stagger(made.cards, 0.25)

	function made.step(t: number): ()
		if made.at == nil and t > 2.4 then
			made.at = 1
			made.tabs:pick(2)
			made.found:set(24)
			for i, card in made.cards do
				card:sweep(0.5, i * 0.03)
			end
		end
	end
	return made
end

-- --- cosmic profile: the page of a player ---------------------------------------------------------

Scenes["cosmic-profile"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	local win = ui:window({ title = "Profile", size = Vector2.new(980, 620), position = UDim2.new(0.5, 0, 0.5, 20), dim = false })
	made.window = win
	local body = win.plate.body

	-- the player: here the emblem of the rank; in a game a ViewportFrame with the character
	local hero = ui:plate(body, { role = "card", name = "Hero", paint = { "#7a2bff", "#2a0a5c", "#5a14c8", line = { "#f0b8ff", "#8a2bff" } }, size = UDim2.fromOffset(410, 400), position = UDim2.fromOffset(62, 92), tall = 400, glow = "#b43bff" })
	ui:shine(hero, { rays = true, size = UDim2.fromOffset(470, 470), position = UDim2.fromScale(0.5, 0.46), colour = "#f0b4ff", see = 0.2 })
	ui:icon(hero.body, "wings", { size = UDim2.fromOffset(330, 330), position = UDim2.fromScale(0.5, 0.42), z = 7 })
	made.crown = ui:icon(hero.body, "crown", { size = UDim2.fromOffset(190, 190), position = UDim2.fromScale(0.5, 0.43), z = 8 })
	ui:text(hero.body, { text = "36%", style = "number", size = 30, box = UDim2.fromOffset(100, 36), position = UDim2.fromOffset(98, 16), paint = { "#fff27a", "#ffb81e" }, z = 9 })
	ui:icon(hero.body, "bolt", { size = UDim2.fromOffset(44, 44), position = UDim2.fromOffset(76, 34), z = 9 })
	ui:text(hero.body, { text = "Nova Hex", style = "number", size = 44, align = "Center", box = UDim2.new(1, -40, 0, 54), position = UDim2.new(0, 10, 1, -96), z = 9 })
	ui:text(hero.body, { text = "Rift Walker", size = 22, align = "Center", colour = "#d8b0ff", box = UDim2.new(1, -40, 0, 28), position = UDim2.new(0, 10, 1, -44), z = 9 })

	local stats = ui:plate(body, { role = "card", name = "Stats", paint = { "#1c0a38", "#0c0418", line = { "#c06aff", "#5a1fb0" } }, size = UDim2.fromOffset(426, 400), position = UDim2.fromOffset(494, 92), tall = 400 })
	made.stats = {}
	for i, one in { { "Strike", "swords", 590 }, { "Vigour", "heart", 744 }, { "Aether", "moon", 370 }, { "Fortune", "clover", 512 } } do
		local lean = 34 - i * 9 -- the rows follow the slope of the plate
		made.stats[i] = ui:meter(stats.body, { icon = one[2], name = one[1], value = one[3], max = 800, width = 318, paint = "chrome", position = UDim2.fromOffset(44 + lean, 34 + (i - 1) * 88) })
	end
	ui:button(body, { text = "To the lobby", paint = "bad", size = UDim2.fromOffset(238, 64), position = UDim2.fromOffset(36, 520), words = 25 })
	ui:button(body, { text = "Next round", paint = "info", size = UDim2.fromOffset(238, 64), position = UDim2.fromOffset(292, 520), words = 25 })
	made.up = ui:button(body, { text = "Upgrade", icon = "upgrade", paint = "good", main = true, size = UDim2.fromOffset(350, 78), position = UDim2.fromOffset(548, 512), words = 38 })
	win:open()

	function made.step(t: number): ()
		if made.at == nil and t > 2 then
			made.at = 1
			made.up.plate:sweep(0.6)
		elseif made.at == 1 and t > 2.6 then
			made.at = 2
			made.stats[1]:set(655)
			made.stats[2]:set(780)
			ui:burst(Vector2.new(640, 480), { icon = "sparkles", count = 8 })
		end
	end
	return made
end

-- --- editorial slant: the front page of a ship, hung in the air before the camera -----------------

Scenes["editorial-slant"] = function(ui: any): any
	local made = {} :: any
	local page = ui
	if ui.flat ~= true then -- on a glass in the world: it leans, and follows the mouse a little
		page = require(script.Parent.World).panel(ui, { size = Vector2.new(1000, 760), fill = 0.92 })
		made.page = page
	end
	local board = box(page.root, "Board", UDim2.fromOffset(1000, 760), UDim2.fromScale(0.5, 0.5), Vector2.new(0.5, 0.5))
	page:text(board, { text = "18:19", size = 22, colour = "#ffffff", box = UDim2.fromOffset(70, 30), position = UDim2.fromOffset(18, 4) })
	made.purse = {}
	for i, one in { { "ticket", 1284 }, { "gem", 4360 }, { "coin", 23 } } do
		made.purse[i] = page:currency(board, { icon = one[1], value = one[2], width = 190, position = UDim2.fromOffset(110 + (i - 1) * 206, 0), onAdd = if i > 1 then function() end else nil })
	end

	-- energy and the voyage, with a picture beside them
	local top = page:plate(board, { role = "card", name = "Voyage", size = UDim2.fromOffset(640, 214), position = UDim2.fromOffset(0, 58), tall = 214 })
	local energy = page:plate(top.body, { role = "card", name = "Energy", paint = { "#d8d9de", "#c4c5cc" }, size = UDim2.fromOffset(206, 118), position = UDim2.fromOffset(18, 22), tall = 118 })
	page:icon(energy.body, "bolt", { size = UDim2.fromOffset(112, 112), position = UDim2.fromOffset(46, 60), tint = "#ffffff" })
	made.energy = page:text(energy.body, { text = "118", style = "number", size = 92, align = "Right", box = UDim2.new(1, -12, 1, 0) })
	page:button(top.body, { text = "Energy / 140", paint = "second", size = UDim2.fromOffset(206, 42), position = UDim2.fromOffset(18, 150), words = 24 })
	page:text(top.body, { text = "Voyage", style = "number", size = 74, box = UDim2.fromOffset(300, 90), position = UDim2.fromOffset(252, 14) })
	page:button(top.body, { text = "Current", paint = "second", size = UDim2.fromOffset(92, 32), position = UDim2.fromOffset(252, 112), words = 20 })
	page:text(top.body, { text = "3-07  The Silent Reef", size = 25, box = UDim2.fromOffset(300, 36), position = UDim2.fromOffset(252, 150) })
	page:icon(top.body, "map", { size = UDim2.fromOffset(150, 150), position = UDim2.fromOffset(556, 84), see = 0.82, tint = page.theme.colours.text })
	local rule = box(top.plate, "Rule", UDim2.new(1, 0, 0, 6), UDim2.fromScale(0, 1), Vector2.new(0, 1))
	rule.BackgroundTransparency, rule.BackgroundColor3, rule.ZIndex = 0, Color3.fromHex(page.theme.header.rule), 9

	local event = page:plate(board, { role = "card", name = "Event", paint = { "#1b2440", "#b0344a", "#ff9a3c" }, size = UDim2.fromOffset(340, 214), position = UDim2.fromOffset(656, 58), tall = 214, layers = false })
	page:shine(event, { rays = true, size = UDim2.fromOffset(520, 520), position = UDim2.fromScale(0.66, 0.62), colour = "#ffd48a", see = 0.3 })
	page:icon(event.body, "boat", { look = "colour", size = UDim2.fromOffset(168, 168), position = UDim2.fromScale(0.68, 0.5), z = 7 })
	page:text(event.body, { text = "THE LONG", style = "number", size = 30, colour = "#ffffff", box = UDim2.fromOffset(160, 36), position = UDim2.fromOffset(18, 126), z = 9 })
	page:text(event.body, { text = "TIDE", style = "number", size = 46, colour = "#ffd48a", box = UDim2.fromOffset(160, 54), position = UDim2.fromOffset(18, 152), z = 9 })

	made.fields = {}
	for i, one in {
		{ 0, 288, 316, 148, { text = "Crews", icon = "friends" } },
		{ 332, 288, 352, 148, { text = "Officers", note = "Training and gear", icon = "shield" } },
		{ 700, 288, 296, 148, { text = "Orders", note = "2 open", icon = "scroll", paint = "second" } },
		{ 44, 462, 288, 136, { text = "Market", icon = "cart", paint = "accent", tag = { "16 days", "clock", "good", UDim2.fromOffset(-22, -22) } } },
		{ 332, 462, 236, 136, { text = "Hire", icon = "chat", paint = "accent" } },
		{ 568, 462, 264, 136, { text = "Signal", icon = "target", paint = "accent", tag = { "1 free call", "sound", "gold" } } },
		{ 0, 624, 300, 132, { text = "Tasks", icon = "check", rule = "top" } },
		{ 316, 624, 330, 132, { text = "Harbour", note = "Under repair", icon = "home" } },
		{ 662, 624, 250, 132, { text = "Depot", icon = "backpack", paint = "second", tag = { "3", "bell", "accent" } } },
	} do
		local o: any = one[5]
		o.size, o.position, o.words = UDim2.fromOffset(one[3], one[4]), UDim2.fromOffset(one[1], one[2]), 50
		made.fields[i] = page:field(board, o)
	end
	page:stagger(made.fields, 0.2)

	function made.step(t: number): ()
		if made.at == nil and t > 2.4 then
			made.at = 1
			made.fields[4]:sweep(0.6)
			made.purse[2]:set(4510)
			made.energy:set("120")
		end
	end
	return made
end

-- --- torn ink: a fight ------------------------------------------------------------------------------

Scenes["torn-ink"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	local boss = ui:plate(root, { role = "header", name = "Boss", size = UDim2.fromOffset(620, 92), position = UDim2.new(0.5, 0, 0, 26), anchor = Vector2.new(0.5, 0), tall = 92 })
	ui:text(boss.body, { text = "VESPER, THE UNLIT", style = "number", size = 32, align = "Center", box = UDim2.new(1, 0, 0, 40), position = UDim2.fromOffset(0, 12) })
	made.boss = ui:bar(boss.body, { paint = { "#ff6a86", "#d81a44" }, value = 0.72, size = UDim2.new(1, -150, 0, 14), position = UDim2.new(0.5, 0, 0, 58), anchor = Vector2.new(0.5, 0) })

	made.hit = ui:text(root, { text = "-35", style = "number", size = 84, align = "Center", box = UDim2.fromOffset(260, 100), position = UDim2.new(0.5, 40, 0.5, -90), anchor = Vector2.new(0.5, 0.5), paint = { "#ffd0d8", "#ff2f56" }, turn = -8 })
	made.combo = ui:text(root, { text = "x12", style = "number", size = 76, align = "Right", box = UDim2.fromOffset(170, 90), position = UDim2.new(1, -60, 0.5, -60), anchor = Vector2.new(1, 0), paint = { "#ffffff", "#8ff0ff" }, turn = -5 })
	ui:text(root, { text = "COMBO", style = "number", size = 24, align = "Right", box = UDim2.fromOffset(170, 30), position = UDim2.new(1, -64, 0.5, -86), anchor = Vector2.new(1, 0), turn = -5 })

	-- life on the stroke of a brush
	local hud = ui:plate(root, { role = "panel", name = "Life", texture = "torn", size = UDim2.fromOffset(760, 230), position = UDim2.new(0, 40, 1, -40), anchor = Vector2.new(0, 1), tall = 230 })
	local body = hud.body
	made.skill = ui:iconButton(body, { icon = "bolt", paint = { "#e2fbff", "#7fdcf4", "#3f9bd0" }, side = 88, turn = 45, position = UDim2.fromOffset(104, 74), anchor = Vector2.new(0.5, 0.5) })
	ui:text(body, { text = "HP", style = "number", size = 38, align = "Right", box = UDim2.fromOffset(70, 60), position = UDim2.fromOffset(430, 34), colour = "#a9b8d8" })
	made.hp = ui:text(body, { text = "41", style = "number", size = 74, align = "Center", box = UDim2.fromOffset(110, 80), position = UDim2.fromOffset(502, 18) })
	ui:text(body, { text = "/100", size = 30, box = UDim2.fromOffset(80, 60), position = UDim2.fromOffset(616, 36), colour = "#a9b8d8" })
	made.life = ui:bar(body, { paint = { "#e2fbff", "#8ff0ff", "#4fb4dc" }, value = 41, max = 100, size = UDim2.fromOffset(600, 22), position = UDim2.fromOffset(92, 106) })
	ui:icon(body, "target", { size = UDim2.fromOffset(46, 46), position = UDim2.fromOffset(126, 164) })
	ui:text(body, { text = "3/5", style = "number", size = 36, box = UDim2.fromOffset(80, 44), position = UDim2.fromOffset(160, 142) })
	for i = 1, 5 do
		local shot = box(body, `Shot{i}`, UDim2.fromOffset(18, 34), UDim2.fromOffset(238 + i * 26, 148))
		shot.BackgroundTransparency, shot.BackgroundColor3, shot.Rotation, shot.ZIndex = if i <= 3 then 0 else 0.75, Color3.fromHex("#8ff0ff"), 14, 7
	end

	made.skills = {}
	for i, one in { { "swords", "Q" }, { "fast", "E" }, { "eye", "R" } } do
		local at = UDim2.new(1, -330 + i * 92, 1, if i == 2 then -92 else -130)
		made.skills[i] = ui:iconButton(root, { icon = one[1], paint = if i == 3 then "gold" else "second", side = 76, turn = 45, position = at, anchor = Vector2.new(0.5, 0.5) })
		ui:text(root, { text = one[2], style = "number", size = 26, align = "Center", box = UDim2.fromOffset(40, 32), position = at + UDim2.fromOffset(0, 72), anchor = Vector2.new(0.5, 0.5) })
	end

	function made.step(t: number): ()
		if made.at == nil and t > 1.2 then
			made.at = 1
			made.boss:set(0.58)
			made.hit:set("-62")
			made.combo:set("x13")
			made.skills[1].plate:sweep(0.4)
		elseif made.at == 1 and t > 2.2 then
			made.at = 2
			made.life:set(68)
			made.hp:set("68")
		elseif made.at == 2 and t > 3.2 then
			made.at = 3
			made.boss:set(0.31)
			made.hit:set("-148")
			made.combo:set("x14")
		end
	end
	return made
end

-- --- pixel fantasy: a satchel by candlelight --------------------------------------------------------

Scenes["pixel-fantasy"] = function(ui: any): any
	local root, made = ui.root, {} :: any
	local colours = ui.theme.colours
	for i, y in { 14, 134 } do
		ui:picture(root, "pixel-rule", { Name = `Rule{i}`, Size = UDim2.fromOffset(768, 6), Position = UDim2.new(0.5, 0, 0, y), AnchorPoint = Vector2.new(0.5, 0) })
	end
	ui:text(root, { text = "Ashen Keep", style = "title", size = 76, align = "Center", colour = colours.bright, box = UDim2.fromOffset(700, 90), position = UDim2.new(0.5, 0, 0, 30), anchor = Vector2.new(0.5, 0) })

	-- the one who carries it
	local hero = ui:plate(root, { role = "card", name = "Hero", size = UDim2.fromOffset(120, 120), position = UDim2.new(0.5, -602, 0, 166), tall = 120 })
	ui:icon(hero.body, "helm", { size = UDim2.fromOffset(92, 92) })
	made.bars = {}
	for i, one in { { "health", 0.86 }, { "mana", 0.97 }, { "stamina", 0.58 } } do
		made.bars[i] = ui:bar(root, { paint = one[1], value = one[2], size = UDim2.fromOffset(330 - i * 24, 24), position = UDim2.new(0.5, -466, 0, 170 + (i - 1) * 42) })
	end
	made.gold = ui:currency(root, { icon = "coin", value = 90210, width = 250, position = UDim2.new(0.5, 602, 0, 176), anchor = Vector2.new(1, 0) })

	local satchel = ui:window({ title = "Satchel", size = Vector2.new(640, 590), position = UDim2.new(0.5, -290, 0.5, 144), dim = false })
	made.satchel = satchel
	ui:grid(satchel.body, Vector2.new(104, 104), 18)
	made.slots = {}
	for i, one in { { "sword" }, { "potion-red", 7 }, { "key", 2 }, { "helm" }, { "scroll" }, { "shield" }, { "bow" }, { "skull" }, { "gem-green" }, { "book" }, { "hammer" }, { "crown" }, { "flame" }, { "staff" }, { "coins", 90 }, { "leaf", 12 }, { "bone", 4 }, {}, {}, {} } :: { { any } } do
		local slot = ui:plate(satchel.body, { role = "card", tap = true, name = `Slot{i}`, order = i, tall = 104 })
		if one[1] then
			ui:icon(slot.body, one[1], { size = UDim2.fromScale(0.74, 0.74) })
		end
		if one[2] then
			ui:text(slot.body, { text = one[2], style = "number", size = 18, align = "Right", colour = colours.bright, box = UDim2.new(1, -12, 0, 22), position = UDim2.new(0, 0, 1, -32), z = 9 })
		end
		made.slots[i] = slot
	end

	local piece = ui:window({ title = "Gravesinger", size = Vector2.new(540, 590), position = UDim2.new(0.5, 326, 0.5, 144), dim = false })
	made.piece = piece
	local page = piece.body
	local stage = ui:plate(page, { role = "card", name = "Stage", size = UDim2.fromOffset(200, 200), position = UDim2.fromOffset(4, 6), tall = 200 })
	ui:icon(stage.body, "sword", { size = UDim2.fromOffset(160, 160) })
	for i, one in { { "Edge", "48", colours.bright }, { "Weight", "9", colours.bright }, { "Spirit", "+12", "#6ac890" } } do
		local y = 16 + (i - 1) * 62
		ui:text(page, { text = one[1], style = "title", size = 42, colour = colours.text, box = UDim2.fromOffset(160, 50), position = UDim2.fromOffset(226, y) })
		ui:text(page, { text = one[2], style = "number", size = 24, align = "Right", colour = one[3], box = UDim2.fromOffset(120, 50), position = UDim2.new(1, -128, 0, y) })
	end
	ui:text(page, { text = "Forged where the last bell fell. It hums near the dead.", wrap = true, level = "Top", size = 20, box = UDim2.new(1, -16, 0, 110), position = UDim2.fromOffset(8, 230) })
	made.wield = ui:button(page, { text = "Wield", paint = "accent", size = UDim2.new(1, -140, 0, 66), position = UDim2.fromOffset(70, 366), words = 28 })
	satchel:open()
	piece:open()

	local mark: any = nil
	local function pick(i: number): ()
		if mark then
			mark:Destroy()
		end
		mark = box(made.slots[i].plate, "Picked", UDim2.new(1, 6, 1, 6), UDim2.fromOffset(-3, -3))
		mark.ZIndex = 9
		ui:stroke(mark, colours.bright, 3)
	end
	pick(1)
	function made.step(t: number): ()
		local at = if t < 1.6 then 1 elseif t < 2.2 then 2 elseif t < 2.8 then 3 elseif t < 3.6 then 4 else 1
		if at ~= made.at then
			made.at = at
			pick(at)
			if at == 4 then
				made.bars[1]:set(1)
			end
		end
	end
	return made
end

-- --- studded slab: a shop that stands in the world as a thing --------------------------------------

Scenes["studded-slab"] = function(ui: any): any
	local World = require(script.Parent.World)
	local camera = workspace.CurrentCamera
	-- upright, 24 studs before the camera; in a game: the CFrame of the stall it belongs to
	local at = if camera and ui.flat ~= true then camera.CFrame * CFrame.new(0, 0, -24) * CFrame.Angles(0, math.rad(180 + 16), 0) else CFrame.new()
	local shop = World.shop(ui, { title = "SHOP", at = at, width = 14, offers = {
		{ title = "Bundle!", note = "Crown and wings", icon = "crown", price = 150, paint = "#ffb300", wide = true },
		{ title = "MAX Rebirth", icon = "rebirth", price = 95, paint = "second" },
		{ title = "MAX Aura", icon = "flame", price = 175, paint = "#ff7a1a" },
	} })
	return { shop = shop, model = shop.model }
end

function Scenes.show(ui: any): any
	return (assert(Scenes[ui.theme.scene or ui.name], "no scene for this style"))(ui)
end

return Scenes
