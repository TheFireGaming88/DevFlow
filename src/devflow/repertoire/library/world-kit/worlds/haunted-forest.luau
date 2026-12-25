--!strict
-- Haunted forest: a gate, graves, and a crooked house on the hill in front of a great moon.
-- Best seen from (12, 7, -70) towards (-2, 15, 20).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("haunted-forest")

	local earth = kit.palette({ "#1a2430", "#2c4350", "#486a70" }, 7)
	local stone = kit.palette({ "#232c40", "#465670", "#7d90a8" }, 6)
	local bark = kit.palette({ "#10121d", "#232638", "#3d4258" }, 5)
	local pine = kit.palette({ "#132833", "#2a5058", "#5a8a84" }, 5)
	local plank = kit.palette({ "#2a2840", "#4a4768", "#76709a" }, 6)
	local moss = kit.palette({ "#1f3a3c", "#3f6a5c", "#6f9a78" }, 5)
	local amber, ghost = Color3.fromHex("#ff9a3c"), Color3.fromHex("#8fe0ff")

	kit.ground(parent, CFrame.new(0, 0, 0), { size = Vector2.new(150, 150), cell = 4.6, bumps = 1.8, ramp = earth, blade = pine, tufts = 0.8, budget = 3000, seed = 7 })
	kit.path(parent, CFrame.new(0, 1.2, 0), { Vector3.new(14, 0, -80), Vector3.new(7, 0, -52), Vector3.new(-2, 0, -34), Vector3.new(3, 0, -16), Vector3.new(-2, 0, 2) }, { width = 6, ramp = stone, edge = stone, budget = 420, seed = 2 })

	-- the hill with the house
	kit.terrace(parent, CFrame.new(-3, 0.4, 42), { size = Vector2.new(112, 64), levels = 3, rise = 5, ramp = earth, wall = stone, blade = pine, tufts = 0.6, budget = 900, seed = 4 })
	kit.stairs(parent, CFrame.new(-2, 0.4, 1), { width = 7, steps = 18, rise = 0.88, run = 1.7, ramp = stone, budget = 200 })
	local home = CFrame.new(-5, 15.4, 46) * CFrame.Angles(0, -0.24, 0)
	kit.house(parent, home, { size = Vector3.new(16, 10, 16), floors = 2, pitch = 63, wall = plank, timber = bark, roof = kit.palette({ "#0f1424", "#26304c", "#46587c" }, 6), stone = stone, shutters = bark, glow = amber, board = 1.5, budget = 1000, seed = 3 })
	kit.tower(parent, home * CFrame.new(-14, 0, 3), { height = 27, radius = 4.6, sides = 10, course = 1.6, ramp = plank, roof = kit.palette({ "#0f1424", "#2c3856", "#4a5c82" }, 5), timber = bark, glow = amber, budget = 760, seed = 4 })

	-- the moon, built of bars far behind
	local pen = kit.open("Moon", { seed = 2 }, 400)
	local moon = CFrame.new(-20, 82, 210)
	for i = -13, 13 do
		local half = math.sqrt(1 - (i / 13.7) ^ 2) * 50
		local x = -half
		while x < half - 0.5 do
			local w = math.min(pen.random:NextNumber(8, 22), half - x)
			kit.block(pen, "detail", Vector3.new(w, 3.8, 1), moon * CFrame.new(x + w / 2, i * 3.7, 0), Color3.fromHex("#b8d4ff"):Lerp(Color3.fromHex("#f2f8ff"), pen.random:NextNumber()), Enum.Material.Neon)
			x += w
		end
	end
	kit.close(pen, parent, moon)

	-- the gate and its fence
	for side = -1, 1, 2 do
		local post = CFrame.new(side * 6.4 + 1, 0.6, -30)
		kit.column(parent, post, { height = 10, width = 2.8, ramp = stone, moss = moss, seed = side + 4, budget = 110 })
		kit.lantern(parent, post * CFrame.new(0, 11, 0), { style = "stone", height = 4, ramp = stone, glow = amber, range = 24, brightness = 2 })
		kit.fence(parent, CFrame.new(1, 1, -30), { Vector3.new(side * 8, 0, 0), Vector3.new(side * 24, 0, 2), Vector3.new(side * 44, 0, -4), Vector3.new(side * 60, 0, -4) }, { kind = "iron", height = 6, seed = side + 3 })
	end
	kit.fence(parent, CFrame.new(-4, 1.2, -30) * CFrame.Angles(0, 1.1, 0), { Vector3.new(0, 0, 0), Vector3.new(-5.4, 0, 0) }, { kind = "iron", height = 7 })

	-- graves in loose rows
	for i, g in {
		{ 21, -44 }, { 27, -38 }, { 19, -52 }, { 31, -50 }, { 15, -18 }, { 23, -14 }, { 31, -20 }, { 13, -8 }, { 28, -6 },
		{ -13, -44 }, { -20, -38 }, { -12, -20 }, { -20, -14 }, { -28, -22 }, { -14, -8 }, { -26, -6 }, { -30, -46 },
	} do
		kit.grave(parent, CFrame.new(g[1], 1.3, g[2]) * CFrame.Angles(0, math.sin(i * 7) * 0.5, 0), { size = 3.6 + (i % 3) * 0.7, cross = i % 4 == 0, ramp = stone, moss = moss, seed = i })
	end
	for i, l in { Vector3.new(-9, 1.4, -46), Vector3.new(-7, 1.4, -14), Vector3.new(8, 1.4, -3) } do
		kit.lantern(parent, CFrame.new(l) * CFrame.Angles(0, i * 2, 0), { height = 7.5, ramp = bark, glow = amber, seed = i, range = 22, brightness = 2 })
	end

	-- crooked trees: two close ones that frame the view, more to the back
	for i, t in {
		{ 30, -46, 36 }, { -21, -50, 32 }, { 36, -26, 30 }, { -38, -30, 34 }, { 26, 10, 26 }, { -34, 4, 30 }, { 46, 8, 36 }, { -52, -8, 38 }, { 30, 52, 26 }, { -44, 48, 28 },
	} do
		kit.tree(parent, CFrame.new(t[1], 0.4, t[2]) * CFrame.Angles(0, i * 1.3, 0), { height = t[3], style = "bare", bark = bark, seed = i + 2, branches = 9, budget = 330 })
	end
	for i = 1, 20 do
		local side = if i % 2 == 0 then 1 else -1
		kit.pine(parent, CFrame.new(side * (46 + (i * 17) % 34), 0, -36 + i * 7.6), { height = 28 + (i * 11) % 18, leaf = pine, bark = bark, layers = 8, budget = 100, seed = i })
	end

	-- small lights that should not be there
	for i, m in { Vector3.new(24, 1.2, -47), Vector3.new(-16, 1.2, -49), Vector3.new(17, 1.2, -24), Vector3.new(-23, 1.2, -28) } do
		kit.mushroom(parent, CFrame.new(m), { height = 2.6 + i % 2, glow = ghost, cap = kit.palette({ "#1f3f6a", "#4f9ac8" }, 4), stem = stone, light = 12, seed = i, budget = 80 })
	end
	for i = 0, 4 do
		kit.air(parent, CFrame.new(-50 + i * 25, 3, -20 + (i % 2) * 30), Vector3.new(26, 2, 40), "mist", { colour = Color3.fromHex("#8fb0dc") })
	end
	kit.air(parent, CFrame.new(0, 6, -26), Vector3.new(60, 8, 50), "fireflies", { colour = ghost })
end
