--!strict
-- Places: six complete small places that take any style and any theme: town, wild, arena, lobby,
-- mine, plot. Use one as it is, as a district of a larger map, or as an example of the order of work:
-- ground with its ways, landmark, buildings, things, border, dressing.
--   kit.place(parent, "arena", { style = "futuristic", theme = "volcano", seed = 3 })

local Buildings = require(script.Parent.Buildings)
local Core = require(script.Parent.Core)
local Dress = require(script.Parent.Dress)
local Nature = require(script.Parent.Nature)
local Props = require(script.Parent.Props)
local Styles = require(script.Parent.Styles)

type Options = Core.Options
type Build = (Instance, number, Options) -> ()

local v3, v2 = Vector3.new, Vector2.new
local at = CFrame.new
local on = Core.on

-- What the caller adds before the border and the dressing, so that both keep clear of it.
local function extra(root: Instance, o: Options)
	if o.add then
		o.add(root)
	end
end

local Places = {}
local places: { [string]: Build } = {}

-- A square with a fountain, houses around it, a market, a street that leads in and out.
function places.town(root, seed, o)
	local street = { v3(0, 0, -62), v3(-2, 0, -40), v3(0, 0, -16) }
	Nature.ground(root, at(), {
		size = v2(124, 124), hills = 5, rim = 5, seed = seed, flat = { { at = v3(0, 0, 4), radius = 40 } },
		paths = { { points = street, width = 12 }, { points = { v3(-60, 0, -2), v3(-22, 0, 2) }, width = 8 }, { points = { v3(22, 0, 2), v3(60, 1, -4) }, width = 8 }, { points = { v3(-24, 0, 4), v3(24, 0, 4) }, width = 46 } },
	})
	Props.prop(root, on(0, 2), "fountain", { size = 20 })
	local house = function(x: number, z: number, turn: number, more: Options)
		more.seed = seed + #root:GetChildren()
		Buildings.house(root, on(x, z, turn), more)
	end
	house(-22, 38, 0, { text = o.text or "SHOP", size = v3(16, 9, 14) })
	house(2, 42, 0, { floors = 3, size = v3(13, 9, 13) })
	house(24, 38, 0, { size = v3(15, 9, 13) })
	house(42, 18, 90, { floors = 1, size = v3(16, 9, 13) })
	house(-42, 20, -90, { size = v3(14, 9, 13), wall = "wall2" })
	if Styles.use().roof == "flat" then
		Buildings.highrise(root, on(-46, 46), { size = v3(16, 46, 15), seed = seed })
	else
		Buildings.tower(root, on(-44, 44), { height = 34, radius = 7, seed = seed })
	end
	for i, x in { -28, -14, 16, 29 } do
		Props.prop(root, on(x, -20 + (i % 2) * 3, if x < 0 then -40 else 40), "stall", { seed = seed + i, role = ({ "cloth", "cloth2", "leaf2", "flower" })[i] })
	end
	for _, x in { -11, 11 } do
		for _, z in { -54, -30, -10, 16 } do
			Props.prop(root, on(x, z, if x < 0 then -90 else 90), "lamp", {})
		end
		Props.prop(root, on(x * 1.5, 12, if x < 0 then -90 else 90), "bench", {})
	end
	Props.prop(root, on(-24, -8, 30), "crate", { seed = 2 })
	Props.prop(root, on(-20.5, -9, 50), "barrel", {})
	Props.prop(root, on(24, -7, -30), "cart", {})
	extra(root, o)
	Dress.border(root, at(), { size = v2(122, 122), kind = "wood", height = 22, seed = seed })
	Dress.dress(root, { at = Vector3.zero, size = v2(120, 120) }, { seed = seed, budget = o.budget or 5000, keepClear = { { points = street, width = 20 } } })
end

-- A way through the wild: cliff with a waterfall, pond, bridge, logs, a ruin.
function places.wild(root, seed, o)
	local way = { v3(-20, 0, -62), v3(-14, 0, -34), v3(-20, 1, -6), v3(-6, 2, 22), v3(-26, 4, 58) }
	Nature.ground(root, at(), {
		size = v2(124, 124), hills = 6, rim = 7, seed = seed, paths = { { points = way, width = 8 } },
		ponds = { { at = v3(22, 0, 12), radius = 15, depth = 3 }, { points = { v3(24, 0, 4), v3(16, 0, -16), v3(26, 0, -38), v3(20, 0, -66) }, width = 9, depth = 2 } },
	})
	Nature.cliff(root, at(0, 0, 44), { path = { v3(64, 0, -22), v3(44, 0, -6), v3(22, 0, 0), v3(0, 0, 8), v3(-14, 0, 16) }, height = 32, seed = seed })
	Nature.waterfall(root, at(24, -0.6, 32), { height = 30, width = 9, seed = seed })
	Buildings.span(root, v3(33, 1.4, -26), v3(9, 1.4, -24), { width = 7 })
	Buildings.ruin(root, on(-42, 18, -60), { size = v2(26, 22), seed = seed })
	Props.prop(root, on(-30, -30, -50), "tent", {})
	Props.prop(root, on(-24, -26), "campfire", {})
	extra(root, o)
	Dress.border(root, at(), { size = v2(122, 122), kind = "wood", height = 24, seed = seed })
	Dress.dress(root, { at = Vector3.zero, size = v2(120, 120) }, { seed = seed, budget = o.budget or 7000, keepClear = { { points = way, width = 14 } } })
end

-- A ring to fight in: sunken floor, steps for who watches, gates, banners, torches, statues.
function places.arena(root, seed, o)
	Nature.ground(root, at(), {
		size = v2(136, 136), hills = 6, rim = 9, seed = seed, flat = { { at = Vector3.zero, radius = 50, y = 1 } },
		paths = { { points = { v3(0, 1, -68), v3(0, 1, -30) }, width = 12 }, { points = { v3(-0.1, 1, 0), v3(0.1, 1, 0) }, width = 62 } },
	})
	local pen = Core.open("Arena", { seed = seed }, 1400)
	local tones = pen.style.ramps
	for i = 0, 35 do -- the ring of the floor, and three steps with gaps for the ways in
		local a = i * 10
		local set = at(0, 1, 0) * Core.turn(0, a, 0)
		Core.body(pen, "solid", v3(5.1, 1, 2), set * at(0, 0, -29), "trim", 0.4 + (i % 2) * 0.2, 0.2)
		if i % 9 ~= 0 then
			for step = 0, 2 do
				local r = 36 + step * 4.4
				Core.body(pen, "solid", v3(r * 0.176, 2 + step * 2, 4.6), set * at(0, 1 + step, -r), if step == 1 then "wall" else "wall2", 0.3 + step * 0.16, 0.25)
			end
			if i % 3 == 0 then
				Core.block(pen, "detail", v3(1.6, 5, 0.3), set * at(0, 6, -47.4), Core.tint(pen, tones.cloth, 0.5), "cloth")
			end
		end
	end
	Core.prism(pen, "solid", 8, 22, 0.8, at(0, 1.2, 0), "wall", 0.4)
	Core.prism(pen, "shape", 8, 16, 0.3, at(0, 1.7, 0), "cloth2", 0.35)
	Core.prism(pen, "shape", 8, 11, 0.3, at(0, 1.8, 0), "trim", 0.5)
	for i = 0, 7 do
		Core.block(pen, "detail", v3(0.5, 0.12, 7), at(0, 1.98, 0) * Core.turn(0, i * 45, 0) * at(0, 0, -6), tones.glow[4], "glow")
	end
	Core.close(pen, root, at())
	Props.gate(root, on(0, -46), { text = o.text or "ARENA", width = 13, height = 17 })
	for i, a in { 90, 180, 270 } do
		Props.gate(root, at(0, 1, 0) * Core.turn(0, a, 0) * at(0, 0, 44) * Core.turn(0, 180, 0), { width = 9, height = 12, seed = i })
	end
	for i = 0, 3 do
		local set = at(0, 1, 0) * Core.turn(0, 45 + i * 90, 0)
		Props.prop(root, set * at(0, 0, -25) * Core.turn(0, 180, 0), "statue", { size = 14, seed = i })
		Props.prop(root, set * Core.turn(0, 22, 0) * at(0, 0, -26), "torch", { size = 5 })
		Props.prop(root, set * Core.turn(0, -22, 0) * at(0, 0, -26), "torch", { size = 5 })
	end
	extra(root, o)
	Dress.border(root, at(), { size = v2(134, 134), height = 30, seed = seed })
	Dress.dress(root, { at = Vector3.zero, size = v2(130, 130) }, { seed = seed, budget = o.budget or 5000, keepClear = { { at = Vector3.zero, radius = 51 }, { points = { v3(0, 0, -72), v3(0, 0, -44) }, width = 30 } } })
end

-- Where players arrive: spawn plaza, three portals to other zones, eggs, a shop, a podium.
function places.lobby(root, seed, o)
	Nature.ground(root, at(), {
		size = v2(132, 132), hills = 4, rim = 7, seed = seed, flat = { { at = v3(0, 1, 4), radius = 44, y = 1 } },
		paths = {
			{ points = { v3(0, 0, -70), v3(0, 1, -14) }, width = 12 }, { points = { v3(-0.1, 1, 0), v3(0.1, 1, 0) }, width = 38 }, { points = { v3(0, 1, 10), v3(0, 2, 50) }, width = 11 },
			{ points = { v3(8, 1, 8), v3(38, 1, 34) }, width = 9 }, { points = { v3(-8, 1, 8), v3(-38, 1, 34) }, width = 9 },
			{ points = { v3(10, 1, -4), v3(48, 1, -8) }, width = 9 }, { points = { v3(-10, 1, -4), v3(-48, 1, -8) }, width = 9 },
		},
	})
	Props.prop(root, at(0, 1, 0), "spawn", { size = 28 })
	Props.prop(root, on(0, 48), "portal", { size = 20, text = "WORLD 2" })
	Props.prop(root, on(38, 38, -38), "portal", { size = 15, role = "glow", text = "ICE" })
	Props.prop(root, on(-38, 38, 38), "portal", { size = 15, role = "flower", text = "LAVA" })
	for i, spot in { { 30, -14, 0 }, { 42, -16, 0 }, { 54, -10, -20 } } do
		Props.prop(root, on(spot[1], spot[2] + 14, spot[3]), "egg", { size = 5, seed = i, role = ({ "flower", "cloth2", "gold" })[i], spots = ({ "flower2", "glow2", "flower" })[i], text = ({ "100", "2.5K", "1M" })[i] })
	end
	Buildings.house(root, on(-48, 8, 30), { text = "SHOP", floors = 1, size = v3(15, 10, 13), seed = seed })
	Props.prop(root, on(-32, -22, 35), "podium", {})
	Props.prop(root, on(30, -24, -35), "chest", { size = 7 })
	Props.prop(root, on(-17, 24, 20), "sign", { text = "PETS" })
	for i = 0, 7 do
		local spot = at(0, 1, 0) * Core.turn(0, 22 + i * 45, 0) * at(0, 0, -21)
		Props.prop(root, at(spot.X, 1, spot.Z) * Core.turn(0, 22 + i * 45, 0), if i % 2 == 0 then "lamp" else "planter", {})
	end
	extra(root, o)
	Dress.border(root, at(), { size = v2(130, 130), kind = o.border or "cliff", height = 24, seed = seed })
	Dress.dress(root, { at = Vector3.zero, size = v2(126, 126) }, { seed = seed, budget = o.budget or 5000, keepClear = { { at = v3(0, 0, 2), radius = 24 }, { points = { v3(0, 0, -70), v3(0, 0, -16) }, width = 20 } } })
end

-- A quarry in a mountain: galleries in the rock, rails, scaffolds, ore, crates, a crane of timber.
function places.mine(root, seed, o)
	Nature.ground(root, at(), {
		size = v2(128, 128), hills = 5, rim = 8, seed = seed, flat = { { at = v3(0, 0, 4), radius = 30 } },
		paths = { { points = { v3(-10, 1, -64), v3(-4, 0, -30), v3(0, 0, 8), v3(0, 0, 30) }, width = 11 }, { points = { v3(0, 0, 6), v3(30, 0, 14) }, width = 8 } },
	})
	Nature.cliff(root, at(0, 0, 40), { path = { v3(60, 0, -30), v3(40, 0, -10), v3(12, 0, 0), v3(-12, 0, 0), v3(-34, 0, -8), v3(-58, 0, -34) }, height = 36, seed = seed, ledges = 0.7 })
	Props.prop(root, on(0, 27), "minegate", { size = 14 })
	Props.prop(root, on(0, 6), "rails", { size = 40 })
	Props.prop(root, on(34, 16, -30), "minegate", { size = 10 })
	Props.prop(root, on(-27, 24, 20), "scaffold", { size = 22, width = 12 })
	Props.prop(root, on(20, 25, -10), "scaffold", { size = 14 })
	for i, spot in { { -14, 25 }, { 13, 28 }, { 26, 6 }, { -34, 10 }, { 44, 2 }, { -20, -14 } } do
		Nature.crystals(root, on(spot[1], spot[2]), { size = 4 + (i % 3) * 2, seed = seed + i, count = 7, light = if i < 4 then 14 else 0, ramp = Core.ramp({ style = Styles.use() } :: any, if i % 2 == 0 then "gold" else "glow2") })
	end
	for i, kind in { "crate", "barrel", "crate", "dynamite", "cart", "machine" } do
		Props.prop(root, on(({ 14, 17, 18, 22, 27, -20 })[i], ({ -2, 1, -5, -10, -16, -2 })[i], i * 40), kind, { seed = i })
	end
	for _, z in { -46, -24, -4 } do
		Props.prop(root, on(9, z, 90), "lamp", { size = 9 })
	end
	Props.prop(root, on(-13, -34, 20), "sign", { text = o.text or "MINE" })
	extra(root, o)
	Dress.border(root, at(), { size = v2(126, 126), kind = "wood", height = 22, seed = seed })
	Dress.dress(root, { at = Vector3.zero, size = v2(122, 122) }, { seed = seed, budget = o.budget or 5500, keepClear = { { points = { v3(-10, 0, -66), v3(-4, 0, -30), v3(0, 0, 26) }, width = 18 } } })
end

-- Land to own: a street with plots left and right, machines on belts, pads, gates and fences.
function places.plot(root, seed, o)
	Nature.ground(root, at(), {
		size = v2(140, 124), hills = 4, rim = 6, seed = seed, flat = { { at = v3(0, 0, 0), radius = 60 } },
		paths = { { points = { v3(0, 0, -62), v3(0, 0, 62) }, width = 13 }, { points = { v3(-34, 0, 16), v3(-6, 0, 16) }, width = 7 }, { points = { v3(6, 0, 16), v3(34, 0, 16) }, width = 7 } },
	})
	for i, side in { 1, -1 } do
		local x = side * 34
		Buildings.deck(root, at(x, 0, 16), { size = v2(42, 46), height = 1, role = if side == 1 then "wall" else "wall2", seed = i, strips = true })
		for k = 0, 2 do
			local z = 4 + k * 13
			Props.prop(root, at(x + side * 14, 1, z) * Core.turn(0, side * 90, 0), "machine", { size = 7.5, seed = k, role = ({ "cloth2", "cloth", "leaf2" })[k + 1] })
			Props.prop(root, at(x - side * 5, 1, z) * Core.turn(0, side * 90, 0), "conveyor", { size = 24 })
		end
		Props.prop(root, at(x + side * 2, 1, -3) * Core.turn(0, 0, 0), "chest", { size = 5 })
		for k = 0, 3 do
			Props.prop(root, at(x + side * (12 - k * 7), 1, -5.2), "pad", { size = 4, role = if k < 2 then "leaf" else "cloth", seed = k })
		end
		Props.gate(root, at(side * 11, 0, 16) * Core.turn(0, 90, 0), { width = 9, height = 12, text = if side == 1 then o.text or "ACE" else "BOLT", seed = i })
		Props.fence(root, { v3(side * 11, 0, 25), v3(side * 11, 0, 40), v3(side * 56, 0, 41) }, { lamps = 3 })
		Props.fence(root, { v3(side * 11, 0, 7), v3(side * 11, 0, -9), v3(side * 56, 0, -9) }, { lamps = 3 })
		Props.prop(root, on(side * 30, -32, side * 60), if side == 1 then "stall" else "egg", { size = if side == 1 then 11 else 6 })
		for _, z in { -50, -24, 0, 34 } do
			Props.prop(root, on(side * 8.5, z, side * 90), "lamp", {})
		end
	end
	Buildings.house(root, on(0, 56), { size = v3(20, 10, 12), text = "UPGRADE", seed = seed })
	extra(root, o)
	Dress.border(root, at(), { size = v2(138, 122), kind = o.border or "wood", height = 22, seed = seed })
	Dress.dress(root, { at = Vector3.zero, size = v2(134, 118) }, { seed = seed, budget = o.budget or 4500, keepClear = { { points = { v3(0, 0, -64), v3(0, 0, 60) }, width = 21 } } })
end

-- Builds a place into a new folder. Options: style, theme, light, seed, text, budget (of the
-- dressing), add(root): your own landmark and things, built before the border and the dressing.
function Places.place(parent: Instance, name: string, options: Options?): Folder
	local o: Options = options or {}
	local build = places[name]
	if build == nil then
		error(`WorldKit has no place called {name}: town wild arena lobby mine plot`, 2)
	end
	local style = Styles.use(o.style or Styles.use().name, o.theme)
	Core.light(o.light or style.light)
	local root = Dress.zone(o.name or name, parent)
	build(root, o.seed or 3, o)
	return root
end

return Places
