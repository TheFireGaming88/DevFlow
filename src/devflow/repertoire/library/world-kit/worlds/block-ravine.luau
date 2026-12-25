--!strict
-- Block ravine: five depths of the sea in one crack of rock, from a reef in the light to the
-- abyss, where something with many arms holds on to a wreck.
-- Best seen from (6, 62, -150) towards (0, 56, 0).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("block-ravine")

	-- every depth has its own rock, its own growth and its own light
	local depths = {
		{ name = "Abyss", low = 0, high = 30, rock = kit.palette({ "#0c1836", "#1b356e", "#2f5fa8" }, 6), cover = kit.palette({ "#123a78", "#2f8fd8" }, 4) },
		{ name = "Fire", low = 30, high = 54, rock = kit.palette({ "#2a0f18", "#6a1f22", "#b8402a" }, 6), cover = kit.palette({ "#8a2418", "#e8622a" }, 4) },
		{ name = "Wreck", low = 54, high = 78, rock = kit.palette({ "#4a2a1e", "#96562c", "#dc9a4a" }, 6), cover = kit.palette({ "#a8682a", "#f0c060" }, 4) },
		{ name = "Kelp", low = 78, high = 102, rock = kit.palette({ "#12402f", "#23805a", "#6fc47a" }, 6), cover = kit.palette({ "#2f8a3f", "#b4e06a" }, 5) },
		{ name = "Reef", low = 102, high = 130, rock = kit.palette({ "#1f7f94", "#46c0c8", "#b0f2e4" }, 6), cover = kit.palette({ "#8a3fb4", "#f08ad8" }, 5) },
	}
	for i, d in depths do
		local high = d.high - d.low + 5
		local wide = 44 + i * 5 -- the crack opens towards the light
		for side = -1, 1, 2 do
			-- a path runs from left to right as the viewer sees it, so the two sides differ
			local path = if side == 1
				then { Vector3.new(wide + 6, 0, -74), Vector3.new(wide, 0, -30), Vector3.new(wide - 8, 0, 14), Vector3.new(wide - 22, 0, 38) }
				else { Vector3.new(-wide + 22, 0, 38), Vector3.new(-wide + 8, 0, 14), Vector3.new(-wide, 0, -30), Vector3.new(-wide - 6, 0, -74) }
			kit.cliff(parent, CFrame.new(0, d.low, 0), {
				name = d.name, path = path, height = high, slab = 6.2, depth = 9, relief = 7, overhang = 0.4, ledges = 0.5, rubble = 0,
				ramp = d.rock, cover = d.cover, budget = 260, seed = i * 2 + (if side == 1 then 0 else 1),
			})
		end
		kit.cliff(parent, CFrame.new(0, d.low, 44), { name = d.name, path = { Vector3.new(wide - 12, 0, 0), Vector3.new(8, 0, 6), Vector3.new(-wide + 12, 0, 0) }, height = high, slab = 6.4, depth = 10, relief = 8, overhang = 0.3, ledges = 0.5, rubble = 0.4, ramp = d.rock, cover = d.cover, budget = 260, seed = i * 3 + 20 })
	end

	-- shelves that step from side to side: the way down
	local function shelf(depth: number, x: number, y: number, z: number, wide: number, deep: number, seed: number): CFrame
		local d = depths[depth]
		local at = CFrame.new(x, y, z)
		kit.island(parent, at, { name = `{d.name}Shelf`, radius = wide / 2, depth = deep, slab = 3.4, ramp = d.rock, soil = d.rock, top = d.cover, blade = d.cover, tufts = 0.8, budget = 380, seed = seed })
		return at
	end

	-- reef
	local reef = shelf(5, 30, 105, 10, 34, 15, 2)
	local reef2 = shelf(5, -38, 110, 8, 28, 13, 3)
	local pinks = kit.palette({ "#7a2fb8", "#d85fd8", "#ffb0ea" }, 6)
	local oranges = kit.palette({ "#e0563a", "#ffa05a", "#ffe0a0" }, 6)
	local corals = {
		{ x = 22, z = 4, kind = "branch" :: any, size = 11 },
		{ x = 32, z = -1, kind = "table" :: any, size = 10 },
		{ x = 40, z = 6, kind = "tube" :: any, size = 9 },
		{ x = 27, z = 14, kind = "fan" :: any, size = 13 },
		{ x = -30, z = 4, kind = "tube" :: any, size = 11 },
		{ x = -40, z = 0, kind = "branch" :: any, size = 12 },
		{ x = -46, z = 8, kind = "fan" :: any, size = 13 },
		{ x = -34, z = 14, kind = "table" :: any, size = 9 },
	}
	for i, c in corals do
		local on = if c.x > 0 then reef else reef2
		kit.coral(parent, CFrame.new(c.x, on.Y + 0.6, c.z) * CFrame.Angles(0, i, 0), { kind = c.kind, size = c.size, ramp = if i % 3 == 0 then oranges else pinks, seed = i, budget = 150 })
	end

	-- kelp and ruins
	local garden = shelf(4, -30, 80, 4, 38, 14, 5)
	local greens = kit.palette({ "#0f5a3a", "#2f9a4a", "#c0f06a" }, 6)
	local marble = kit.palette({ "#4f7a64", "#8fb894", "#dcecc0" }, 5)
	kit.arch(parent, garden * CFrame.new(3, 0.6, 4) * CFrame.Angles(0, -0.3, 0), { span = 9, height = 15, depth = 3, thick = 2.4, missing = 0.15, ramp = marble, moss = greens, seed = 4, budget = 180 })
	kit.column(parent, garden * CFrame.new(13, 0.6, -4), { height = 13, width = 2.6, broken = 0.3, ramp = marble, moss = greens, seed = 2, budget = 110 })
	kit.column(parent, garden * CFrame.new(-9, 0.6, -6), { height = 13, width = 2.6, broken = 0, ramp = marble, moss = greens, seed = 3, budget = 110 })
	for i, k in { Vector3.new(-44, 80, -4), Vector3.new(-18, 80, 12), Vector3.new(-36, 80, 14), Vector3.new(44, 78, 16), Vector3.new(52, 76, -8) } do
		kit.kelp(parent, CFrame.new(k), { height = 25, count = 6, spread = 4, width = 0.9, ramp = greens, seed = i, budget = 170 })
	end
	kit.vines(parent, CFrame.new(30, 92, 6), { height = 14, count = 9, spread = 11, ramp = greens, width = 0.5, seed = 7, budget = 220 })
	kit.bridge(parent, Vector3.new(-14, 81, 0), Vector3.new(18, 105, 4), { width = 5, sag = 5, ramp = kit.palette({ "#5a4a34", "#a8895a" }, 5), lanterns = Color3.fromHex("#ffd98a"), budget = 260 })

	-- the wreck
	local ledge = shelf(3, 31, 56, 6, 40, 15, 8)
	kit.wreck(parent, ledge * CFrame.new(-5, 3, -4) * CFrame.Angles(0.1, 1.05, 0.24), { length = 46, broken = 0.3, budget = 760, seed = 3, ramp = kit.palette({ "#4a2414", "#a05a2a", "#eaa050" }, 6), sail = kit.palette({ "#c88a4a", "#ffe0a0" }, 4), glow = Color3.fromHex("#ffb040") })
	kit.bridge(parent, Vector3.new(-14, 80.6, -2), Vector3.new(14, 57.4, -2), { width = 5, sag = 4, ramp = kit.palette({ "#4a2f20", "#a87040" }, 5), lanterns = Color3.fromHex("#ffb45a"), missing = 0.1, seed = 4, budget = 240 })
	for i, l in { CFrame.new(18, 57, -12), CFrame.new(44, 57, 6), CFrame.new(-16, 81, -8), CFrame.new(-44, 81, 0) } do
		kit.lantern(parent, l * CFrame.Angles(0, i * 1.4, 0), { height = 7, glow = Color3.fromHex("#ffb045"), range = 30, brightness = 2.4, seed = i })
	end

	-- fire: pools on a shelf that spill over
	local forge = shelf(2, -33, 34, 6, 36, 15, 11)
	kit.lavaPool(parent, forge * CFrame.new(0, 1.2, 0), { size = Vector2.new(24, 20), round = true, plate = 3, crust = 0.55, lights = 2, budget = 160, seed = 3 })
	kit.waterfall(parent, CFrame.new(-23, 2, -10), { height = 33, width = 7, throw = 3, ramp = kit.ramps.lava, foam = kit.ramps.lava, glow = true, budget = 260, seed = 4 })
	kit.waterfall(parent, CFrame.new(40, 30, 21) * CFrame.Angles(0, 0.5, 0), { height = 20, width = 5, throw = 2, ramp = kit.ramps.lava, foam = kit.ramps.lava, glow = true, budget = 180, seed = 5 })
	kit.basalt(parent, forge * CFrame.new(-11, 0, 8), { radius = 7, column = 2.6, low = 4, high = 13, ramp = depths[2].rock, budget = 160, seed = 6 })

	-- abyss: a floor, glowing mushrooms, crystals
	kit.ground(parent, CFrame.new(0, 0, -16), { size = Vector2.new(104, 116), cell = 5.4, bumps = 2.4, ramp = depths[1].rock, under = depths[1].rock, blade = depths[1].cover, tufts = 0.5, budget = 1100, seed = 6 })
	for i, m in { { -40, -28, 17 }, { -31, -40, 9 }, { 40, -26, 20 }, { 31, -44, 10 }, { 47, -44, 13 }, { -49, -46, 13 }, { 25, -28, 7 }, { -20, -48, 6 } } do
		local cap = if i % 3 == 0 then kit.palette({ "#4a1f9a", "#a85fff", "#e8b8ff" }, 5) else kit.palette({ "#12409a", "#2f9ae8", "#8ff0ff" }, 5)
		kit.mushroom(parent, CFrame.new(m[1], 0.6, m[2]), { height = m[3], cap = cap, glow = if i % 3 == 0 then Color3.fromHex("#e09aff") else Color3.fromHex("#6ff4ff"), light = m[3] * 2.4, seed = i, budget = 90 })
	end
	for i, c in { Vector3.new(-12, 1, -42), Vector3.new(14, 1, -46), Vector3.new(50, 1, -12), Vector3.new(-50, 1, -14) } do
		kit.crystals(parent, CFrame.new(c), { size = 9 - i, ramp = kit.palette({ "#1f5fc8", "#4fd0ff", "#c8f8ff" }, 5), foot = depths[1].rock, seed = i, budget = 60 })
	end

	-- the creature: a mantle of scales, two eyes that burn, and eight arms that climb the wall
	local pen = kit.open("Kraken", { seed = 9 }, 1800)
	local head = CFrame.new(2, 17, 8)
	local skin = kit.palette({ "#2a0f4a", "#6a2a8a", "#c04a9a" }, 7)
	local belly = kit.palette({ "#c86aa8", "#ffb8c8" }, 4)
	local gold, spark = Color3.fromHex("#ffd23f"), Color3.fromHex("#7ffcff")
	kit.hull(pen.model, head * CFrame.new(0, 11, 5) * kit.turn(64, 0, 0), {
		length = 36, rings = 15, around = 17, thick = 1.5, ramp = kit.palette({ "#4a1f8a", "#9a3fc0", "#f07ac8" }, 7), seed = 3, budget = 400,
		profile = function(t: number): (number, number, number)
			local r = if t < 0.6 then 13.4 * math.sin(math.pi * 0.5 * (t / 0.6)) ^ 0.62 else 13.4 - 6 * ((t - 0.6) / 0.4) ^ 1.6
			return r, r * 0.86, 0
		end,
	})
	kit.block(pen, "shape", Vector3.new(17, 12, 13), head * CFrame.new(0, -1, 0), skin[2])
	for side = -1, 1, 2 do
		local eye = head * CFrame.new(side * 7.6, 1.5, -7.4) * kit.turn(4, -side * 24, side * 8)
		for n = 0, 1 do
			kit.block(pen, "shape", Vector3.new(7.4, 7.4, 3), eye * kit.turn(0, 0, n * 45), skin[1 + n])
			kit.block(pen, "detail", Vector3.new(5, 5, 3.4), eye * kit.turn(0, 0, n * 45), gold, Enum.Material.Neon)
			kit.block(pen, "detail", Vector3.new(3.4, 3.4, 3.7), eye * kit.turn(0, 0, n * 45), Color3.fromHex("#ff7a1c"), Enum.Material.Neon)
		end
		kit.block(pen, "detail", Vector3.new(4.6, 1.1, 4), eye * kit.turn(0, 0, side * 12), Color3.fromHex("#12041c"))
		kit.block(pen, "shape", Vector3.new(9.4, 2.4, 4.6), eye * CFrame.new(0, 4.2, -0.4) * kit.turn(0, 0, -side * 17), skin[4])
		kit.lamp(kit.block(pen, "detail", Vector3.new(0.4, 0.4, 0.4), eye * CFrame.new(0, 0, -4), gold, Enum.Material.Neon), gold, 36, 2.6)
	end
	kit.lamp(kit.block(pen, "detail", Vector3.new(0.6, 0.6, 0.6), head * CFrame.new(0, 16, -22), spark, Enum.Material.Neon), Color3.fromHex("#ff9ae8"), 40, 2.2)
	for i = 0, 22 do -- rows of light on the mantle
		local at = head * CFrame.new(math.sin(i * 1.9) * 8.4, 9 + i * 0.72, -7.6 + i * 0.36 + math.abs(math.sin(i * 1.9)) * 4)
		kit.block(pen, "detail", Vector3.new(1.1, 1.1, 1.1) * (1.25 - i * 0.03), at * kit.loose(pen, 30), spark, Enum.Material.Neon)
	end
	local arms = {
		{ Vector3.new(-6, 9, 0), Vector3.new(-22, 4, -16), Vector3.new(-34, 12, -22), Vector3.new(-37, 26, -18), Vector3.new(-27, 33, -20), Vector3.new(-23, 26, -22) },
		{ Vector3.new(7, 9, 0), Vector3.new(20, 5, -14), Vector3.new(31, 14, -16), Vector3.new(35, 32, -14), Vector3.new(27, 50, -15), Vector3.new(16, 62, -15), Vector3.new(9, 71, -10), Vector3.new(15, 77, -8), Vector3.new(20, 72, -10) },
		{ Vector3.new(-3, 7, -4), Vector3.new(-10, 2.4, -24), Vector3.new(-24, 3, -34), Vector3.new(-32, 8, -28), Vector3.new(-26, 12, -26) },
		{ Vector3.new(4, 7, -4), Vector3.new(9, 2.4, -26), Vector3.new(20, 3, -38), Vector3.new(30, 9, -36), Vector3.new(27, 14, -32), Vector3.new(23, 11, -32) },
		{ Vector3.new(-8, 12, 6), Vector3.new(-20, 18, 10), Vector3.new(-14, 34, 6), Vector3.new(-5, 48, 2), Vector3.new(-13, 58, 0), Vector3.new(-20, 52, 0), Vector3.new(-16, 48, -2) },
		{ Vector3.new(9, 12, 6), Vector3.new(24, 12, 12), Vector3.new(40, 8, 4), Vector3.new(47, 18, -4), Vector3.new(42, 26, -8), Vector3.new(38, 21, -9) },
		{ Vector3.new(0, 6, -5), Vector3.new(-2, 2.2, -28), Vector3.new(6, 2.6, -48), Vector3.new(-3, 7, -56), Vector3.new(-9, 4, -52) },
		{ Vector3.new(4, 12, 10), Vector3.new(14, 26, 16), Vector3.new(6, 42, 14), Vector3.new(10, 56, 10), Vector3.new(4, 66, 8), Vector3.new(-3, 62, 8) },
	}
	for i, arm in arms do
		local line = kit.curve(arm, 9 * (#arm - 1))
		kit.limb(pen, CFrame.identity, line, 3.1, 0.55, skin, { round = true, loose = 3, dark = 0.25, light = 0.85, kind = "solid" })
		for n = 2, #line - 1 do -- suckers below, small lights above
			local t = n / #line
			local wide = 3.1 + (0.55 - 3.1) * t
			local way = (line[n + 1] - line[n]).Unit
			local face = CFrame.lookAt(line[n], line[n] + way)
			for side = -1, 1, 2 do
				kit.block(pen, "detail", Vector3.new(wide * 0.62, 0.5, wide * 0.62), face * CFrame.new(side * wide * 0.52, -wide * 1.04, 0), belly[1 + (n + i) % 4])
			end
			if n % 3 == 0 then
				kit.block(pen, "detail", Vector3.new(0.6, 0.5, 1.2) * (1.5 - t), face * CFrame.new(0, wide * 1.1, 0), spark, Enum.Material.Neon)
			end
		end
	end
	kit.close(pen, parent, head)

	-- what makes it water
	kit.shafts(parent, CFrame.new(-6, 140, 14) * CFrame.Angles(0, 0, 0.16), { length = 92, width = 5, count = 12, spread = 84, colour = Color3.fromHex("#aef6ff"), transparency = 0.93 })
	kit.air(parent, CFrame.new(0, 8, -10), Vector3.new(80, 6, 60), "bubbles", { rate = 30 })
	kit.air(parent, CFrame.new(20, 60, 0), Vector3.new(50, 6, 40), "bubbles")
	kit.air(parent, CFrame.new(0, 30, -20), Vector3.new(90, 50, 70), "motes", { colour = Color3.fromHex("#8ff0ff") })
end
