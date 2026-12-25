--!strict
-- Volcanic arena: a round floor on a lake of lava, held by chains, with a giant sword in it.
-- Best seen from (34, 26, -98) towards (-2, 21, 4).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("volcanic-arena")

	local basalt = kit.palette({ "#1c1a24", "#38343f", "#645c66" }, 6)
	local ash = kit.palette({ "#3a343c", "#625860", "#978a8c" }, 6)
	local iron = kit.palette({ "#4a4c58", "#868a98", "#c8ccd6" }, 5)
	local lava = kit.palette({ "#c81e06", "#f0500c", "#ffa028" }, 5)
	local hot = Color3.fromHex("#ff7a1c")

	kit.lavaPool(parent, CFrame.new(0, 0, 0), { size = Vector2.new(210, 200), plate = 4.8, crust = 0.9, ramp = lava, rock = basalt, budget = 4400, lights = 0, air = false, seed = 5 })

	-- the floor: rings of slabs around a hub, seams of fire between them
	local pen = kit.open("Arena", { seed = 4 }, 2400)
	local floor = CFrame.new(0, 7, 0)
	kit.block(pen, "shape", Vector3.new(34, 0.6, 34), floor * CFrame.new(0, -0.8, 0), hot, Enum.Material.Neon)
	kit.block(pen, "shape", Vector3.new(34, 0.6, 34), floor * CFrame.new(0, -0.82, 0) * kit.turn(0, 45, 0), hot, Enum.Material.Neon)
	for ring = 0, 5 do
		local far = 3 + ring * 4.1
		local count = math.floor(far * 6.28 / 5.2)
		for i = 0, count - 1 do
			local at = floor * kit.turn(0, (i + ring * 0.37) / count * 360, 0) * CFrame.new(0, -0.9 + pen.random:NextNumber(-0.12, 0.16), -far)
			local size = Vector3.new(far * 6.28 / count * 0.94, 1.8, 3.8)
			kit.block(pen, "solid", size, at * kit.loose(pen, 0.9), kit.tint(pen, if ring % 2 == 0 then basalt else ash, 0.55, 0.3))
			if ring == 3 and i % 3 == 0 then -- signs cut into the third ring
				kit.block(pen, "detail", Vector3.new(size.X * 0.5, 0.1, 0.35), at * CFrame.new(0, 0.94, 0.6), hot, Enum.Material.Neon)
				kit.block(pen, "detail", Vector3.new(0.35, 0.1, 2), at * CFrame.new(0, 0.94, -0.2), hot, Enum.Material.Neon)
			end
		end
	end
	for i = 0, 35 do -- the rim, with teeth and the rock that hangs below
		local at = floor * kit.turn(0, i * 10, 0)
		kit.block(pen, "solid", Vector3.new(4.7, 2.6, 2.6), at * CFrame.new(0, -0.2, -26.4) * kit.loose(pen, 2), kit.tint(pen, ash, 0.6, 0.3))
		if i % 3 == 0 then
			kit.block(pen, "solid", Vector3.new(2.4, 3.6, 2.8), at * CFrame.new(0, 2.2, -26.8) * kit.loose(pen, 3), kit.tint(pen, basalt, 0.7, 0.3))
			kit.block(pen, "detail", Vector3.new(1, 1.3, 0.3), at * CFrame.new(0, 2.4, -25.3), hot, Enum.Material.Neon)
		end
		for n = 0, 1 do
			local long = pen.random:NextNumber(4, 9) - n * 2
			kit.block(pen, "shape", Vector3.new(4.6, long, 4), at * CFrame.new(0, -1.6 - long / 2, -25 + n * 4.5) * kit.loose(pen, 4), kit.tint(pen, basalt, 0.3, 0.3))
		end
	end

	-- the sword: blade down through the middle, runes that burn
	local sword = floor * CFrame.new(0, -3, 0) * kit.turn(5, 24, 7)
	for i = 0, 13 do
		local wide = 6.4 + (if i > 11 then 1.2 else 0) + math.sin(i * 1.7) * 0.3
		local at = sword * CFrame.new(0, 1.5 + i * 2.7, 0)
		kit.block(pen, "solid", Vector3.new(wide * 0.56, 2.76, 1.7), at, kit.tint(pen, iron, 0.45, 0.2))
		for side = -1, 1, 2 do
			kit.block(pen, "shape", Vector3.new(wide * 0.25, 2.8, 1.1), at * CFrame.new(side * wide * 0.38, 0, 0) * kit.loose(pen, 1), kit.tint(pen, iron, 0.75, 0.25))
			if i > 1 and i < 12 then
				kit.block(pen, "detail", Vector3.new(0.5 + (i % 3) * 0.5, 0.42, 0.3), at * CFrame.new(math.sin(i * 2.1) * 0.6, 0.5, side * 0.85), hot, Enum.Material.Neon)
				kit.block(pen, "detail", Vector3.new(0.42, 1.7, 0.3), at * CFrame.new(math.cos(i * 1.3) * 0.7, 0, side * 0.85), hot, Enum.Material.Neon)
			end
		end
	end
	for n = -5, 5 do -- guard, grip and pommel
		local rise = math.abs(n) * 0.5
		kit.block(pen, "shape", Vector3.new(2.1, 2.8 - math.abs(n) * 0.16, 3.2 - math.abs(n) * 0.2), sword * CFrame.new(n * 1.75, 40.4 + rise, 0) * kit.turn(0, 0, n * 3), kit.tint(pen, ash, 0.85, 0.2))
	end
	for n = 0, 6 do
		kit.block(pen, "shape", Vector3.new(1.9, 1.5, 1.9), sword * CFrame.new(0, 42.6 + n * 1.4, 0) * kit.turn(0, n * 24, 0), kit.tint(pen, basalt, if n % 2 == 0 then 0.3 else 0.8))
	end
	kit.block(pen, "shape", Vector3.new(3.4, 3.4, 3), sword * CFrame.new(0, 53.6, 0) * kit.turn(0, 0, 45), kit.tint(pen, ash, 0.9))
	kit.lamp(kit.block(pen, "shape", Vector3.new(1.8, 1.8, 3.3), sword * CFrame.new(0, 53.6, 0) * kit.turn(0, 0, 45), hot, Enum.Material.Neon), hot, 40, 2.4)
	for _ = 1, 26 do -- the floor broke where it struck
		local s = pen.random:NextNumber(1, 3)
		kit.block(pen, "shape", Vector3.new(s * 1.4, s, s), floor * kit.turn(0, pen.random:NextNumber(0, 360), 0) * CFrame.new(0, 0.3, -pen.random:NextNumber(3.4, 7)) * kit.loose(pen, 34), kit.tint(pen, ash, 0.6, 0.35))
	end

	-- pillars around it, and the chains that hold the sword
	for i = 0, 5 do
		local turn = i * 60 + 6
		local at = CFrame.new(0, -1, 0) * kit.turn(0, turn, 0) * CFrame.new(0, 0, -43)
		local high = 27 + (i * 5) % 9
		for n = 0, math.floor(high / 3) do
			local wide = 6 - n * 0.24 + (if n * 3 > high - 4 then 2 else 0)
			for corner = 0, 1 do
				kit.block(pen, if corner == 0 then "solid" else "shape", Vector3.new(wide, 3.06, wide) * (1 - corner * 0.06), at * CFrame.new(0, 1.5 + n * 3, 0) * kit.turn(0, corner * 45 + pen.random:NextNumber(-4, 4), 0), kit.tint(pen, basalt, 0.25 + n * 0.05, 0.25))
			end
			if n % 3 == 1 then
				kit.block(pen, "detail", Vector3.new(wide * 0.5, 0.5, wide + 0.2), at * CFrame.new(0, 1.5 + n * 3, 0), hot, Enum.Material.Neon)
			end
		end
		local bowl = at * CFrame.new(0, high + 3, 0)
		for n = 0, 7 do
			kit.block(pen, "shape", Vector3.new(3.4, 2.2, 1), bowl * kit.turn(0, n * 45, 0) * CFrame.new(0, 0, -3.6) * kit.turn(-22, 0, 0), kit.tint(pen, iron, 0.5, 0.3))
			kit.block(pen, "detail", Vector3.new(1.6, pen.random:NextNumber(1.6, 4), 1.6), bowl * kit.turn(0, n * 45, 0) * CFrame.new(0, 1, -1.5) * kit.loose(pen, 16), lava[2 + n % 4], Enum.Material.Neon)
		end
		kit.lamp(kit.block(pen, "shape", Vector3.new(2, 2, 2), bowl * CFrame.new(0, 1.2, 0), hot, Enum.Material.Neon), hot, 34, 2)
		local hook = (sword * CFrame.new(0, 38 - (i % 2) * 5, 0)).Position
		kit.chain(parent, (at * CFrame.new(0, high - 2, 4)).Position, hook, { size = 2, sag = 3 + i % 3, ramp = iron, seed = i })
	end
	for i, glowAt in { Vector3.new(34, 2, -44), Vector3.new(-40, 2, -40), Vector3.new(52, 2, 14), Vector3.new(-52, 2, 20), Vector3.new(0, 2, 46), Vector3.new(0, 2, -52), Vector3.new(70, 2, -60) } do
		kit.lamp(kit.block(pen, "shape", Vector3.new(2, 0.2, 2), CFrame.new(glowAt), lava[3], Enum.Material.Neon), hot, 46, 1.5 + (i % 2) * 0.4)
	end
	kit.close(pen, parent, floor)

	-- the way in, and the walls of columns with falls of lava
	kit.stairs(parent, CFrame.new(20, 0.4, -46) * CFrame.Angles(0, 0.42, 0), { width = 9, steps = 9, rise = 0.76, run = 2.2, ramp = ash, budget = 120 })
	kit.basalt(parent, CFrame.new(0, -1, 0) * CFrame.Angles(0, 0.1, 0), { radius = 96, hollow = 0.66, arc = 262, column = 6.6, low = 5, high = 50, ramp = basalt, hot = lava, seed = 3, budget = 2600 })
	for i, foot in { Vector3.new(38, 0, 68), Vector3.new(-44, 0, 62), Vector3.new(-4, 0, 78) } do
		kit.waterfall(parent, CFrame.lookAt(foot, Vector3.zero), { height = 34 + i * 4, width = 10, throw = 4, ramp = lava, foam = lava, glow = true, seed = i, budget = 320 })
	end
	kit.rocks(parent, CFrame.new(44, 0, -66), { size = 11, count = 5, ramp = basalt, seed = 2 })
	kit.rocks(parent, CFrame.new(10, 0, -70), { size = 7, count = 4, ramp = basalt, seed = 6 })
	kit.air(parent, CFrame.new(0, 4, 0), Vector3.new(120, 2, 120), "embers", { rate = 60 })
end
