-- Dinosaur valley (modern-studs, jungle). Story: a park that is just opening. Through the log gate the
-- way leads past the plots for eggs to the red mountain that players blast open; a waterfall feeds
-- the river, long-necks graze by the lake.
-- Landmark: the mountain with its glowing cracks. Route: gate, plaza, plots or bridge, mountain.
-- Camera: from (6, 14, -121) to (2, 14, -60), field of view 66. Also (-52, 9, -30) to (40, 12, 40),
-- (30, 10, -8) to (-46, 12, 58), (60, 46, -96) to (0, 2, 10), (-6, 8, 20) to (4, 11, -76).
local v3, v2 = Vector3.new, Vector2.new

return function(kit, parent)
	kit.mix("modern-studs", "jungle", { rock = "#4c4650 #7a7078 #b0a6a4" })
	kit.light("modern-studs")
	local red = kit.palette({ "#4a241c", "#8a4228", "#c8703c", "#eeb070" }, 7)
	local on = kit.on
	local plaza, lake = v3(0, 1, -18), v3(-50, 0, 24)
	local main = { v3(8, 0, -124), v3(5, 0, -92), v3(-2, 0, -66), v3(4, 1, -40), v3(0, 1, -18) }
	local toMountain = { v3(6, 1, -14), v3(26, 1, 0), v3(38, 2, 20), v3(40, 2, 36) }
	local toFall = { v3(-6, 1, -12), v3(-18, 1, 6), v3(-16, 2, 30), v3(-4, 3, 58) }
	local plots = { v3(-6, 1, -24), v3(-34, 1, -30), v3(-62, 2, -34) }
	local shops = { v3(6, 1, -24), v3(34, 1, -34), v3(64, 2, -40) }

	kit.ground(parent, CFrame.new(), {
		size = v2(200, 236), hills = 6, rim = 8, seed = 11, budget = 3600, cell = 5,
		flat = { { at = plaza, radius = 15, y = 1 }, { at = v3(44, 2, 50), radius = 22, y = 2 }, { at = v3(-48, 1, -46), radius = 22, y = 1 }, { at = v3(46, 1, -52), radius = 19, y = 1 } },
		paths = { { points = main, width = 12 }, { points = toMountain, width = 10 }, { points = toFall, width = 8 }, { points = plots, width = 8 }, { points = shops, width = 8 }, { points = { v3(-0.1, 1, -18), v3(0.1, 1, -18) }, width = 26 } },
		ponds = { { at = lake, radius = 19, depth = 3 }, { points = { v3(-36, 0, 66), v3(-46, 0, 44), lake }, width = 13, depth = 3 }, { points = { lake, v3(-78, 0, 8), v3(-104, 0, -2) }, width = 11, depth = 2 } },
	})

	-- the back: a wall of rock with the fall, and the red mountain that wants to be blasted
	kit.cliff(parent, CFrame.new(0, 0, 86), { path = { v3(24, 0, 8), v3(4, 0, -4), v3(-20, 0, -8), v3(-40, 0, -14), v3(-66, 0, -10), v3(-96, 0, -30) }, height = 46, seed = 5, budget = 1500 })
	kit.waterfall(parent, CFrame.new(-38, -0.6, 63), { height = 45, width = 13, seed = 3, budget = 520 })
	kit.waterfall(parent, CFrame.new(-54, -0.6, 66), { height = 37, width = 5, seed = 4, budget = 200 })
	kit.mountain(parent, CFrame.new(52, 1, 82), { radius = 34, height = 62, tiers = 4, seed = 8, ramp = red, budget = 1500, slab = 9 })
	local pen = kit.open("Cracks", { seed = 2 }, 200)
	for i, spot in { { 26, 16, 56 }, { 58, 30, 53.5 }, { 72, 14, 50 } } do -- light that breaks out of the rock
		local at, points = v3(spot[1], spot[2], spot[3]), {}
		for k = 0, 5 do
			table.insert(points, at + v3(kit.between(pen, -2.4, 2.4), k * 2.6 - 6, k * 0.8 - 1))
		end
		kit.limb(pen, CFrame.new(), points, 0.55, 0.2, kit.ramp(pen, "glow"), { kind = "detail", role = "glow", loose = 8 })
		kit.lamp(kit.block(pen, "detail", v3(0.4, 0.4, 0.4), CFrame.new(at - v3(0, 0, 3)), kit.ramp(pen, "glow")[3], "glow"), kit.ramp(pen, "glow")[2], 26, 2 + i * 0.2)
	end
	kit.close(pen, parent, CFrame.new()):SetAttribute("Floats", true)
	kit.prop(parent, on(42, 45), "minegate", { size = 15 })
	kit.prop(parent, on(42, 27), "rails", { size = 32 })
	kit.prop(parent, on(62, 45, -10), "scaffold", { size = 26, width = 13 })
	kit.prop(parent, on(24, 48, 16), "scaffold", { size = 16 })
	for i, spot in { { 52, 34 }, { 57, 36 }, { 54.5, 31 }, { 30, 36 }, { 26.5, 34 } } do
		kit.prop(parent, on(spot[1], spot[2], i * 35), if i == 3 then "barrel" else "dynamite", { seed = i })
	end
	kit.prop(parent, on(30, 24, -10), "sign", { text = "BLAST IT", size = 8, letter = 1.9, ink = "glow" })

	-- the front: the gate and its palisade
	kit.gate(parent, on(5, -88), { text = "DINO VALLEY", width = 20, height = 25, letter = 2.7, trophy = "skull", seed = 4 })
	kit.fence(parent, { v3(19, 0, -88), v3(48, 0, -92), v3(96, 0, -86) }, { kind = "palisade", height = 11, seed = 1 })
	kit.fence(parent, { v3(-9, 0, -88), v3(-44, 0, -92), v3(-96, 0, -86) }, { kind = "palisade", height = 11, seed = 2 })
	kit.prop(parent, on(27, -101, -20), "bones", { size = 17, seed = 3 })

	-- plots for eggs on the left, the market on the right
	for i, spot in { { -30, -48 }, { -58, -52 }, { -40, -12 } } do
		kit.prop(parent, on(spot[1], spot[2], if i == 3 then 0 else 180), "plot", { size = 21, deep = 17, beds = false, seed = i, text = ({ "REX", "EGGS", "HORN" })[i] })
		for k = 1, 3 do
			kit.prop(parent, on(spot[1] + (k - 2) * 6.2, spot[2] + (k % 2) * 4 - 1, k * 50, 0.7), "nest", { size = 5.4, seed = i * 4 + k, role = ({ "flower2", "cloth2", "flower" })[(i + k) % 3 + 1], spots = ({ "leaf", "trim", "gold" })[k], count = if k == 2 then 1 else 3 })
		end
	end
	kit.house(parent, on(40, -54, 180), { size = v3(17, 9, 13), floors = 1, text = "EGG SHOP", seed = 6 })
	kit.prop(parent, on(62, -56, 160), "stall", { seed = 7, role = "cloth2" })
	kit.prop(parent, on(22, -50, 210), "stall", { seed = 8 })
	kit.prop(parent, on(18, -28, 200), "cart", { seed = 2 })
	kit.prop(parent, on(-14, -34, 30), "signpost", {})
	kit.prop(parent, on(13, -7, -30), "chest", { size = 5 })
	kit.prop(parent, on(0, -18), "campfire", { size = 6 })
	for i = 0, 5 do
		local a = i * 60 + 30
		kit.prop(parent, on(math.cos(math.rad(a)) * 11.5, -18 + math.sin(math.rad(a)) * 11.5, 90 - a), if i % 2 == 0 then "torch" else "bench", { size = if i % 2 == 0 then 6 else 5 })
	end
	for _, spot in { { 13, -74 }, { -8, -56 }, { 12, -44 }, { 33, 6 }, { -26, 14 }, { -24, -26 }, { 27, -24 } } do
		kit.prop(parent, on(spot[1], spot[2]), "torch", { size = 7 })
	end

	-- the river and who lives there
	kit.span(parent, v3(-26, 2.4, 47), v3(-52, 2.4, 40), { width = 7, seed = 2 })
	kit.prop(parent, CFrame.new(-60, -2, 22) * CFrame.Angles(0, -1.9, 0), "longneck", { size = 27, role = "cloth2", belly = "bone", plates = "flower2", seed = 1 })
	kit.prop(parent, on(-74, 40, 200), "longneck", { size = 17, role = "leaf2", belly = "bone", plates = "flower", seed = 2 })
	kit.prop(parent, on(76, -4, 60), "longneck", { size = 21, role = "wood", belly = "bone", plates = "cloth", seed = 3 })
	for i = 1, 6 do
		kit.plant(parent, CFrame.new(lake + v3(math.cos(i * 1.1) * 15, -0.6, math.sin(i * 1.1) * 15)), if i % 2 == 0 then "lilies" else "reeds", { size = 5, seed = i })
	end
	kit.air(parent, CFrame.new(-10, 12, -10), v3(120, 24, 120), "motes", { rate = 14 })

	kit.border(parent, CFrame.new(0, 0, -8), { size = v2(192, 200), kind = "wood", height = 32, seed = 3, budget = 3200 })
	local keep = { { points = main, width = 17 }, { at = plaza, radius = 16 }, { at = v3(44, 0, 38), radius = 19 }, { points = { v3(9, 0, -112), v3(-2, 0, 0) }, width = 14 } }
	-- the meadow in the middle first, so that it is not what the budget runs out on
	kit.dress(parent, { at = v3(-4, 0, 14), size = v2(104, 76) }, { seed = 9, budget = 1900, density = 1.1, thick = 0, fine = 0.3, trees = { "treefern", "banana" }, things = { "log", "rocks" }, keepClear = keep })
	kit.dress(parent, { at = v3(0, 0, -8), size = v2(188, 206) }, { seed = 21, budget = 4900, fine = 0.3, keepClear = keep })
end
