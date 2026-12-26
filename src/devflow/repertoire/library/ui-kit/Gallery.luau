--!strict
--[[
	Gallery: one whole interface with every component, in any style. A place to start from, and the
	quickest way to compare styles in Studio:

	local ui = UiKit.new({ parent = player.PlayerGui, theme = "neon-glass" })
	Gallery.show(ui)
]]

local Gallery = {}

local GOODS = {
	{ name = "Edge of Dawn", icon = "sword", rarity = "legendary", price = 800 },
	{ name = "Long Night", icon = "bow", rarity = "rare", price = 650 },
	{ name = "Old Thunder", icon = "hammer", rarity = "mythic", price = 900 },
	{ name = "Tide Caller", icon = "staff", rarity = "rare", price = 720 },
	{ name = "Last Wall", icon = "shield", rarity = "epic", price = 540 },
	{ name = "Quiet King", icon = "crown", rarity = "legendary", locked = "Level 40" },
	{ name = "Ember Heart", icon = "flame", rarity = "mythic", price = 990 },
	{ name = "Lucky Leaf", icon = "clover", rarity = "uncommon", price = 120 },
}

function Gallery.show(ui: any): any
	local made: any = { cards = {} }
	local root = ui.root

	-- money above on the left
	made.gold = ui:currency(root, { icon = "coin", value = 12480, position = UDim2.fromOffset(24, 18), onAdd = function() end })
	made.gems = ui:currency(root, { icon = "gem", value = 2450, position = UDim2.fromOffset(250, 18) })

	-- the ways into the menus, in two columns on the left
	local side = Instance.new("Frame")
	side.Name, side.BackgroundTransparency = "Side", 1
	side.Size, side.Position, side.AnchorPoint = UDim2.fromOffset(190, 290), UDim2.new(0, 24, 0.5, -20), Vector2.new(0, 0.5)
	side.Parent = root
	ui:grid(side, Vector2.new(84, 84), 14)
	made.side = {}
	for i, entry in { { "cart", "Shop", "accent" }, { "bag", "Items", "gold" }, { "paw", "Pets", "second" }, { "rebirth", "Rebirth", "bad" }, { "upgrade", "Upgrade", "good" }, { "gift", "Rewards", "info" } } do
		made.side[i] = ui:iconButton(side, { icon = entry[1], text = entry[2], paint = entry[3], order = i, badge = if i == 6 then "!" elseif i == 4 then 2 else nil, onClick = function()
			made.shop:open()
		end })
	end
	ui:tooltip(made.side[4].plate.plate, "Start again with twice the luck")

	-- life and the hotbar below
	made.health = ui:bar(root, { paint = "health", value = 76, max = 100, size = UDim2.fromOffset(330, 32), position = UDim2.new(0, 24, 1, -24), anchor = Vector2.new(0, 1), show = function(value: number, max: number)
		return `{math.floor(value + 0.5)} / {max}`
	end })
	made.hotbar = ui:hotbar(root, { slots = 6 })
	made.hotbar:set(1, { icon = "sword" })
	made.hotbar:set(2, { icon = "potion", count = 7 })
	made.hotbar:set(3, { icon = "bolt" })

	-- the shop
	local shop = ui:window({ title = "Armory", icon = "helm", size = Vector2.new(740, 520), tabs = { { "Weapons", "sword" }, { "Charms", "gem" }, { "Settings", "gear" } } })
	made.shop = shop
	local goods = Instance.new("Frame")
	goods.Name, goods.BackgroundTransparency, goods.AutomaticSize = "Goods", 1, Enum.AutomaticSize.Y
	goods.Size = UDim2.fromScale(1, 0)
	goods.Parent = shop.body
	local cell = math.floor((shop.inside - 3 * 14) / 4)
	ui:grid(goods, Vector2.new(cell, 176), 14)
	for i, item in GOODS do
		made.cards[i] = ui:card(goods, { name = item.name, icon = item.icon, rarity = item.rarity, price = item.price, locked = item.locked, order = i, onClick = function()
			for n, card in made.cards do
				card:pick(n == i)
			end
		end })
	end

	local settings = Instance.new("Frame")
	settings.Name, settings.BackgroundTransparency, settings.Visible = "Settings", 1, false
	settings.Size = UDim2.new(1, 0, 0, 300)
	settings.Parent = shop.body
	ui:text(settings, { text = "Music", position = UDim2.fromOffset(10, 16), box = UDim2.fromOffset(200, 30), on = ui.theme.paper })
	made.music = ui:slider(settings, { value = 0.6, position = UDim2.fromOffset(240, 20) })
	ui:text(settings, { text = "Other players' pets", position = UDim2.fromOffset(10, 86), box = UDim2.fromOffset(220, 30), on = ui.theme.paper })
	made.pets = ui:toggle(settings, { value = true, position = UDim2.fromOffset(240, 80) })
	made.level = ui:meter(settings, { icon = "star", name = "Level 42", value = 590, max = 800, position = UDim2.fromOffset(10, 150) })
	made.redeem = ui:button(settings, { text = "Redeem", icon = "ticket", paint = "good", main = true, position = UDim2.fromOffset(10, 226), size = UDim2.fromOffset(220, 58), onClick = function()
		made.redeem:busy(true)
	end })
	made.trade = ui:button(settings, { text = "Trade", position = UDim2.fromOffset(250, 226), size = UDim2.fromOffset(180, 58), enabled = false })

	made.offer = ui:offer(root, { title = "Starter Pack", note = "Sword, wings and 500 gems", icon = "gift", price = 149, time = "3d 4h", size = UDim2.fromOffset(330, 150), position = UDim2.new(1, -354, 1, -180), onBuy = function()
		made.confirm = ui:dialog({ title = "Buy it?", text = "The Starter Pack costs 149 gems.", yes = "Buy", no = "Not now", onAnswer = function(yes: boolean)
			if yes then
				made.gems:set(2301)
				made.won = ui:reward({ name = "Dawn Wings", icon = "crown", rarity = "legendary", title = "Yours!" })
				ui:burst(Vector2.new(640, 330), { icon = "star", count = 12 })
			end
		end })
	end })

	function made.page(_: any, at: number): ()
		goods.Visible, settings.Visible = at < 3, at == 3
		shop:tab(at)
	end
	shop:open()
	ui:stagger(made.cards, 0.18)
	made.toast = ui:toast({ text = "Golden Hour is on!", icon = "coins", paint = "gold" })
	return made
end

return Gallery
