-- Every part of UiKit in one style, used as a player would. The input is JSON:
-- { theme, ids = whether the pictures are uploaded, reduced, screen = { w, h }, input }.
local UiKit, World, Gallery = require("UiKit"), require("World"), require("Gallery")
local Motion, Assets = UiKit.Motion, UiKit.Assets
local how = json.decode(input)
local places = roblox.services.PlayerGui
if how.reduced then roblox.services.GuiService._p.ReducedMotionEnabled = true end
if how.input then roblox.services.UserInputService._p.PreferredInput = Enum.PreferredInput[how.input] end
if how.screen then roblox.screen = Vector2.new(how.screen[1], how.screen[2]) end

local ids = {}
if how.ids then for name, texture in Assets.textures do local file = texture.sheet or name ids[file] = "rbxassetid://" .. file end end

if not how.ids then -- nothing may start without its pictures unless a draft is asked for
	local ok, why = pcall(UiKit.new, { parent = places, theme = how.theme })
	assert(not ok and why:find("library:ui-kit/textures/icons-1.png", 1, true) and why:find("ImageIds", 1, true), tostring(why))
end
local before = roblox.open.count
local heard = {} -- what the kit plays by itself, or tells your own player
local voices = {}
for _, name in Assets.sounds do voices[name] = "rbxassetid://1" end
for _, name in UiKit.Themes[how.theme].sounds or {} do voices[name] = "rbxassetid://1" end
local ui = UiKit.new({
	parent = places, theme = how.theme, textures = ids, draft = not how.ids, sounds = if how.ids then voices else nil,
	sound = if how.own then function(event, name) table.insert(heard, event .. " " .. name) end else nil,
})
local out = { scale = ui.scale, touch = ui.touch == true, said = {} }
local function pictures()
	local n = 0
	for _, object in places:GetDescendants() do
		if (object:IsA("ImageLabel") or object:IsA("ImageButton")) and object._p.Image and object._p.Image ~= "" then n += 1 end
	end
	return n
end
local function has(name, value) out.said[name] = value end

local made = Gallery.show(ui)
roblox.pass(3)
out.pictures = pictures()
out.instances = #ui.gui:GetDescendants()
out.strokes = 0
local function strokes(object) -- of what is to be seen
	for _, child in object:GetChildren() do
		if child:IsA("UIStroke") then out.strokes += 1 end
		if not child:IsA("GuiObject") or child.Visible then strokes(child) end
	end
end
strokes(ui.gui)
local root = ui.root

-- values
made.gold:set(20000) made.gems:set(5) made.health:set(10) made.level:set(700)
roblox.pass(2)
made.music:set(0.25) made.pets:set(false)
has("music", made.music:value())
made.hotbar:set(4, { icon = "bow", count = 2 }) made.hotbar:pick(2) made.hotbar:pick(4) made.hotbar:set(4, nil)
-- states
made:page(3) made:page(1)
made.redeem:busy(true) roblox.pass(0.5) made.redeem:busy(false)
made.redeem:enable(false) made.redeem:enable(true) made.redeem:set("Riscatta il codice leggendario")
made.side[1]:badge(3) made.side[1]:badge(nil)
for _, card in made.cards do card:pick(true) card:pick(false) end
roblox.pass(1)

-- a press on each kind of button, as the mouse, a finger and a gamepad do it
local pressed = 0
local own = ui:button(root, { text = "Press", icon = "check", main = true, onClick = function() pressed += 1 end })
local click = nil
for _, object in own.frame:GetDescendants() do if object:IsA("GuiButton") then click = object end end
if own.frame:IsA("GuiButton") then click = own.frame end
click.MouseEnter:Fire() roblox.pass(0.2)
click.Activated:Fire() roblox.pass(0.2)
click.MouseLeave:Fire() roblox.pass(0.2)
click.SelectionGained:Fire() roblox.pass(0.2) click.SelectionLost:Fire()
own:refuse() roblox.pass(0.1) own:refuse() roblox.pass(1)
own:enable(false) click.Activated:Fire()
ui.sound("buy")
has("pressed", pressed)
has("home", own.plate.plate.Position.X.Offset)

-- messages, questions, the great moment
ui:toast({ text = "Saved", icon = "check", paint = "good" })
local answers = {}
local ask = ui:dialog({ title = "Leave?", text = "Your streak ends.", yes = "Leave", no = "Stay", onAnswer = function(yes) table.insert(answers, yes) end })
roblox.pass(1)
ask:close()
local sure = ui:dialog({ title = "Buy?", yes = "Buy" })
roblox.pass(1)
sure.first.Activated:Fire()
roblox.pass(1)
ui:sparkles(own.frame, { { 0.2, 0.2, 30 } })
ui:burst(Vector2.new(300, 300), { icon = "coin", count = 6 })
UiKit.fx.glow(own.frame, "#ff00ff") UiKit.fx.gloss(own.frame, 0.2) UiKit.fx.sweep(own.frame)
local reward = ui:reward({ name = "Dawn Wings", icon = "crown", rarity = "mythic", title = "Yours!" })
roblox.pass(2)
reward:close()
made.shop:close() roblox.pass(1) made.shop:open() roblox.pass(1) made.shop:close()
own.frame:Destroy() -- its sparkles twinkle as long as it is there
roblox.pass(6) -- toasts are gone by now
has("resting", Motion.busy())

-- all icons, by every word they have
for sheet, names in Assets.icons do
	for _, name in names do
		local one = ui:icon(root, name, { look = if sheet == "icons-flat" then "flat" else "colour", big = sheet == "icons-big" })
		assert(not how.ids or one.Image == "rbxassetid://" .. sheet, name)
	end
end
for word in Assets.also do ui:icon(root, word, {}) end
assert(not pcall(ui.icon, ui, root, "no such thing", {}))

-- in the world
local shop = World.shop(ui, { title = "Shop", icon = "cart", offers = {
	{ title = "Bundle", note = "Limited time", icon = "crown", paint = "gold", price = 1500, wide = true },
	{ title = "Aura", icon = "flame", price = 95 }, { title = "Pets", icon = "paw", paint = "#ff6a0a", price = "Free" },
} })
roblox.pass(3)
has("faces", #shop.faces)
local small = Instance.new("Part") small.Size = Vector3.new(4, 4, 1) small.Parent = workspace
has("studs", World.studs(small, 1))
local panel = World.panel(ui, { size = Vector2.new(1000, 640) })
panel:button(panel.root, { text = "In space" })
roblox.pass(2.5)
local spot = Instance.new("Part") spot.Parent = workspace
local over = World.bar(ui, spot, { name = "Warden", value = 80, max = 100 })
over:set(20) roblox.pass(1)
local other = Instance.new("Part") other.Parent = workspace
World.bar(ui, other, { name = "Guard" })
local model = Instance.new("Model") model.Name = "Prize"
local body = Instance.new("Part") body.CFrame = CFrame.new(0, 2, 0) body.Parent = model
model.PrimaryPart = body
local view = World.item(root, model, { speed = 90 })
roblox.pass(1)
has("item", #view:GetDescendants())
model:Destroy()

-- when all is over nothing listens and nothing is left
shop:close() panel:close() over:destroy() other:Destroy() spot:Destroy() small:Destroy()
ui:destroy()
roblox.pass(3)
out.heard = if how.own then heard else roblox.played
out.left = roblox.open.count - before
out.busy = Motion.busy()
out.gui = #places:GetDescendants()
out.world = #workspace:GetDescendants()
out.warned = #roblox.warned
out.camera = #workspace.CurrentCamera:GetDescendants()
return json.encode(out)
