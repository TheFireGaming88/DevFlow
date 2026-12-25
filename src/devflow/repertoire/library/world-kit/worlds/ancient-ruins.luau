--!strict
-- Ancient ruins: a broken ring gate above overgrown stairs, with the low sun behind it.
-- Best seen from (-14, 12, -92) towards (2, 18, 10).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("ancient-ruins")

	local stone = kit.palette({ "#5f5a50", "#a0947a", "#dccfae" }, 6)
	local moss = kit.palette({ "#2c4a2a", "#4f7a3c", "#8ea650" }, 6)
	local leaf = kit.palette({ "#2b4420", "#567430", "#b0a848" }, 6)
	local bark = kit.palette({ "#3a2a1c", "#6a4f34" }, 5)
	local cliffs = kit.palette({ "#4f4a3a", "#857a58", "#c0ab78" }, 6)

	kit.ground(parent, CFrame.new(0, 0, 0), { size = Vector2.new(170, 150), cell = 4.6, bumps = 1.4, ramp = moss, tufts = 0.55, flowers = kit.palette({ "#ffe9a8", "#ffffff" }, 2), budget = 3000, seed = 4 })

	-- the hill of the gate, in three terraces, with stairs through the middle
	kit.terrace(parent, CFrame.new(0, 0.4, 34), { size = Vector2.new(92, 52), levels = 3, rise = 5, ramp = moss, wall = stone, budget = 1500, tufts = 0.5, seed = 2 })
	kit.stairs(parent, CFrame.new(0, 0, 3), { width = 15, steps = 11, rise = 0.95, run = 2.2, ramp = stone, budget = 200 })

	-- the gate: two rings of stones, broken open at one shoulder
	local gate = CFrame.new(0, 27, 34)
	local pen = kit.open("RingGate", { seed = 5 }, 600)
	local glow = Color3.fromHex("#ffdf8a")
	for i = 0, 35 do
		local turn = i * 10
		local gone = turn > 285 and turn < 328
		for ring = 0, 1 do
			if not gone or (ring == 0 and turn < 300) then
				local far = 13.4 + ring * 3.3
				local at = gate * kit.turn(0, 0, turn + ring * 5) * CFrame.new(0, far, 0) * kit.loose(pen, 1.6)
				local size = Vector3.new(far * 0.1745 * 1.04, 3.1 + pen.random:NextNumber(-0.2, 0.7) * ring, 5.6 - ring * 1.3)
				kit.block(pen, "solid", size, at, kit.tint(pen, stone, 0.5, 0.35))
				if ring == 0 and i % 3 == 0 then
					kit.block(pen, "detail", Vector3.new(0.7, 1.7, 0.2), at * CFrame.new(0, 0, -2.86), glow, Enum.Material.Neon)
				end
				if ring == 1 and (turn < 95 or turn > 265) then
					kit.block(pen, "detail", Vector3.new(size.X * 1.05, 0.5, 3.4), at * CFrame.new(0, size.Y / 2 + 0.15, 0), kit.tint(pen, moss, 0.6, 0.35))
				end
			end
		end
	end
	for side = -1, 1, 2 do -- the feet that hold it
		for n = 0, 4 do
			kit.block(pen, "solid", Vector3.new(7 - n * 0.6, 2.4, 8 - n * 0.5), CFrame.new(side * (15.5 + n * 0.55), 11.4 + n * 2.2, 34) * kit.loose(pen, 2), kit.tint(pen, stone, 0.4, 0.3))
		end
	end
	kit.close(pen, parent, gate)

	-- the way of columns, most of them broken
	for i = 0, 3 do
		for side = -1, 1, 2 do
			local broken = if (i + side) % 3 == 0 then 0 else 0.25 + ((i * 7 + side) % 5) * 0.12
			kit.column(parent, CFrame.new(side * (17 + i * 1.5), 0.2, -48 + i * 13), { height = 21, width = 3.6, broken = broken, ramp = stone, moss = moss, seed = i * 2 + side + 3, budget = 170 })
		end
	end
	kit.arch(parent, CFrame.new(-37, 0, -6) * CFrame.Angles(0, -0.5, 0), { span = 11, height = 19, missing = 0.24, ramp = stone, moss = moss, seed = 3 })
	kit.wall(parent, CFrame.new(36, 0, -18) * CFrame.Angles(0, 0.35, 0), { length = 30, height = 13, window = 8, broken = 0.55, ramp = stone, moss = moss, seed = 6 })
	kit.wall(parent, CFrame.new(-34, 0, -30) * CFrame.Angles(0, -0.7, 0), { length = 22, height = 9, broken = 0.7, ramp = stone, moss = moss, seed = 9 })

	-- water that mirrors the light, and stones across it
	kit.water(parent, CFrame.new(-7, 1.7, -46), { size = Vector2.new(24, 34), cell = 2.6, round = true, ramp = kit.palette({ "#1d4a50", "#3f8a88", "#a8d8b0" }, 6), glints = 0.5, budget = 420, seed = 3 })
	kit.path(parent, CFrame.new(0, 1.8, 0), { Vector3.new(9, 0, -84), Vector3.new(6, 0, -52), Vector3.new(1, 0, -30), Vector3.new(0, -0.6, 2) }, { width = 7, stone = 2.6, ramp = stone, edge = stone, budget = 420 })

	-- trees: one giant that holds the hill with its roots, two that frame the view
	kit.tree(parent, CFrame.new(-30, 9.5, 30), { height = 46, style = "broad", leaf = leaf, bark = bark, clump = 100, branches = 11, budget = 1300, seed = 2 })
	kit.tree(parent, CFrame.new(33, 5, 26), { height = 30, style = "willow", leaf = leaf, bark = bark, seed = 5, budget = 620 })
	kit.tree(parent, CFrame.new(34, 0, -40), { height = 33, style = "willow", leaf = leaf, bark = bark, clump = 90, seed = 7, budget = 1000 })
	kit.tree(parent, CFrame.new(-46, 0, -14), { height = 27, style = "round", leaf = leaf, bark = bark, seed = 9 })
	for i, spot in { Vector3.new(15.5, 26, 32), Vector3.new(-15, 24, 32), Vector3.new(6, 13.4, 34) } do
		kit.vines(parent, CFrame.new(spot), { height = 9, count = 6, spread = 3, ramp = leaf, seed = i })
	end
	kit.rocks(parent, CFrame.new(16, 0.4, -66), { size = 4, count = 5, ramp = cliffs, cover = moss, seed = 3 })
	kit.rocks(parent, CFrame.new(-24, 0.4, -50), { size = 4, count = 5, ramp = cliffs, cover = moss, seed = 4 })

	-- far: cliffs that close the valley
	kit.cliff(parent, CFrame.new(0, -2, 92), { path = { Vector3.new(130, 0, -46), Vector3.new(60, 0, 0), Vector3.new(24, 0, 12) }, height = 52, slab = 7, ramp = cliffs, cover = moss, budget = 700, seed = 3 })
	kit.cliff(parent, CFrame.new(0, -2, 92), { path = { Vector3.new(-24, 0, 14), Vector3.new(-62, 0, 2), Vector3.new(-130, 0, -50) }, height = 60, slab = 7, ramp = cliffs, cover = moss, budget = 700, seed = 8 })
	kit.shafts(parent, CFrame.new(6, 58, 26) * CFrame.Angles(0.5, 0, 0.25), { length = 76, width = 4.5, count = 8, spread = 60, colour = Color3.fromHex("#ffdf9a"), transparency = 0.94 })
	kit.air(parent, CFrame.new(0, 12, -20), Vector3.new(80, 20, 70), "motes")
end
