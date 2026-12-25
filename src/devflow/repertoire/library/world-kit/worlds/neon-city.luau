--!strict
-- Neon city: a narrow wet street at night that leads to a sun of light on the last tower.
-- Best seen from (4, 6, -64) towards (-1, 17, 30).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("neon-city")

	local pink, cyan, gold = Color3.fromHex("#ff2f92"), Color3.fromHex("#38e0ff"), Color3.fromHex("#ffb238")
	local violet, mint = Color3.fromHex("#8a4dff"), Color3.fromHex("#4dffb8")
	local concrete = kit.palette({ "#17162a", "#2b2c48", "#474a6c" }, 6)
	local brick = kit.palette({ "#241528", "#43243f", "#6a3a56" }, 6)
	local asphalt = kit.palette({ "#0f1020", "#1b1d33", "#2a2d49" }, 6)

	-- street, kerbs and stripes
	kit.ground(parent, CFrame.new(0, 0, 40), { size = Vector2.new(26, 230), cell = 5, bumps = 0.12, thick = 1.5, tufts = 0, ramp = asphalt, under = asphalt, budget = 900 })
	local pen = kit.open("Street", { seed = 7 }, 1600)
	for z = -72, 150, 3 do
		for side = -1, 1, 2 do
			local size = Vector3.new(4.4, 1, 2.9)
			kit.block(pen, "solid", size, CFrame.new(side * 13, 0.5, z) * kit.loose(pen, 0.8), kit.tint(pen, concrete, 0.6, 0.3))
			kit.block(pen, "detail", Vector3.new(0.7, 1.16, 2.8), CFrame.new(side * 10.7, 0.5, z) * kit.loose(pen, 1), kit.tint(pen, concrete, 0.9, 0.1))
		end
		if z % 9 == 0 and z > -30 then
			kit.block(pen, "detail", Vector3.new(0.5, 0.1, 4), CFrame.new(0, 0.22, z), Color3.fromHex("#c9c4e8"))
		end
	end
	for i = -4, 4 do -- the crossing in front
		kit.block(pen, "detail", Vector3.new(1.3, 0.12, 8), CFrame.new(i * 2.3, 0.3, -38) * kit.loose(pen, 0.4), Color3.fromHex("#8f8ab4"))
	end

	-- light that lies on the wet ground: long, thin, almost clear, always towards the viewer
	local function streak(x: number, z: number, colour: Color3, wide: number)
		for n = 1, 7 do
			local long = pen.random:NextNumber(5, 19)
			local at = CFrame.new(x + pen.random:NextNumber(-wide, wide), 0.26 + n * 0.012, z - long / 2 + pen.random:NextNumber(-7, 6))
			kit.block(pen, "detail", Vector3.new(pen.random:NextNumber(0.15, wide * 0.5), 0.02, long), at, colour, Enum.Material.Neon, 0.8 + n * 0.025)
		end
	end

	-- two rows of houses, each with its own height, colour and signs
	local rows = {
		{ x = 24, z = -48, y = 46, ramp = brick, signs = { cyan, pink, gold }, shop = gold },
		{ x = 25, z = -27, y = 62, ramp = concrete, signs = { pink, cyan, mint }, shop = pink },
		{ x = 24, z = -5, y = 40, ramp = brick, signs = { gold, pink, cyan }, shop = cyan },
		{ x = 25, z = 18, y = 74, ramp = concrete, signs = { violet, cyan, pink }, shop = gold },
		{ x = 24, z = 42, y = 54, ramp = brick, signs = { mint, gold }, shop = pink },
		{ x = 25, z = 68, y = 84, ramp = concrete, signs = { pink, violet }, shop = cyan },
		{ x = -25, z = -45, y = 58, ramp = concrete, signs = { gold, cyan, pink }, shop = cyan },
		{ x = -24, z = -23, y = 38, ramp = brick, signs = { pink, gold, violet }, shop = gold },
		{ x = -25, z = -1, y = 70, ramp = concrete, signs = { cyan, pink, gold }, shop = mint },
		{ x = -24, z = 22, y = 48, ramp = brick, signs = { violet, gold, cyan }, shop = pink },
		{ x = -25, z = 46, y = 80, ramp = concrete, signs = { pink, mint }, shop = gold },
		{ x = -24, z = 70, y = 60, ramp = brick, signs = { gold, cyan }, shop = violet },
	}
	for i, h in rows do
		local face = if h.x > 0 then math.pi / 2 else -math.pi / 2
		kit.neonBuilding(parent, CFrame.new(h.x, 0.6, h.z) * CFrame.Angles(0, face, 0), {
			size = Vector3.new(19, h.y, 19), ramp = h.ramp, signs = h.signs, trim = h.signs[1], shop = h.shop, seed = i, lit = 0.34, budget = if h.z > 30 then 420 else 760,
		})
		streak(h.x * 0.32, h.z, h.signs[1], 1.6)
		streak(h.x * 0.38, h.z + 6, h.shop, 1.4)
	end

	-- the end of the street: a dark tower with a sun of bars
	local tower = CFrame.new(-2, 0, 128)
	kit.neonBuilding(parent, tower, { size = Vector3.new(48, 124, 26), ramp = concrete, trim = violet, lit = 0.24, seed = 40, budget = 900, setbacks = 1 })
	local sun = tower * CFrame.new(0, 58, -16)
	for i = -11, 11 do
		local half = math.sqrt(1 - (i / 11.6) ^ 2) * 25
		if i > -3 or i % 2 == 0 then
			local tone = (i + 11) / 22
			kit.block(pen, "detail", Vector3.new(half * 2, if i > -3 then 2.2 else 1.2, 0.6), sun * CFrame.new(0, i * 2.26, 0), pink:Lerp(gold, tone ^ 1.3), Enum.Material.Neon)
		end
	end
	for n = 0, 5 do
		streak((n - 2.5) * 2.2, 40 - n * 14, if n % 2 == 0 then pink else gold, 2.4)
	end

	-- across the street: a bridge for trains, cables and lights
	for x = -30, 30, 3 do
		kit.block(pen, "solid", Vector3.new(3.1, 2.4, 9), CFrame.new(x, 25, 58) * kit.loose(pen, 0.6), kit.tint(pen, concrete, 0.45, 0.3))
		kit.block(pen, "detail", Vector3.new(0.4, 2.4, 0.4), CFrame.new(x, 27.4, 53.8), kit.tint(pen, concrete, 0.8))
		kit.block(pen, "detail", Vector3.new(2.6, 2, 0.3), CFrame.new(x, 30.2, 54.6), if x % 2 == 0 then gold else Color3.fromHex("#ffe9b8"), Enum.Material.Neon)
	end
	kit.block(pen, "solid", Vector3.new(60, 5.4, 6), CFrame.new(0, 29.8, 58), kit.tint(pen, concrete, 0.3))
	kit.block(pen, "detail", Vector3.new(60, 0.3, 0.3), CFrame.new(0, 24, 53.4), cyan, Enum.Material.Neon)
	for i = 0, 7 do
		local z = -46 + i * 13
		kit.cable(parent, Vector3.new(15, 21 + (i * 5) % 9, z), Vector3.new(-15, 20 + (i * 3) % 8, z + 7), { sag = 3, thick = 0.07, seed = i, bulbs = if i % 3 == 1 then kit.palette({ "#ff8a3c", "#ffe08a" }, 3) else nil })
	end
	for i = 0, 3 do
		kit.lantern(parent, CFrame.new(12, 1, -50 + i * 26) * CFrame.Angles(0, math.pi / 2, 0), { style = "street", glow = Color3.fromHex("#9fd8ff"), height = 14, range = 26 })
		kit.lantern(parent, CFrame.new(-12, 1, -37 + i * 26) * CFrame.Angles(0, -math.pi / 2, 0), { style = "street", glow = Color3.fromHex("#ffb0d8"), height = 14, range = 26 })
	end

	-- two cars and what stands on the pavement
	for i, car in { CFrame.new(-5.6, 0.3, -22), CFrame.new(5.6, 0.3, 12) * CFrame.Angles(0, math.pi, 0) } do
		local paint = kit.palette(if i == 1 then { "#5a1f5a", "#a83a7c" } else { "#1f3f6a", "#3f86b0" }, 4)
		for _, piece in { { 6, 1.6, 12, 0, 1.6, 0 }, { 5.4, 1.5, 6.4, 0, 3, 0.8 }, { 5.8, 0.7, 11.4, 0, 0.8, 0 }, { 5.2, 0.5, 5.4, 0, 3.9, 1 } } do
			kit.block(pen, "solid", Vector3.new(piece[1], piece[2], piece[3]), car * CFrame.new(piece[4], piece[5], piece[6]), kit.tint(pen, paint, piece[2] * 0.35, 0.2))
		end
		kit.block(pen, "detail", Vector3.new(5, 1.1, 6.5), car * CFrame.new(0, 3.05, 0.8), Color3.fromHex("#0b0d1a"))
		for side = -1, 1, 2 do
			kit.block(pen, "detail", Vector3.new(1.5, 0.5, 0.2), car * CFrame.new(side * 2, 1.7, -6.05), Color3.fromHex("#fff3d0"), Enum.Material.Neon)
			kit.block(pen, "detail", Vector3.new(1.8, 0.4, 0.2), car * CFrame.new(side * 1.8, 1.8, 6.05), Color3.fromHex("#ff2440"), Enum.Material.Neon)
			for wheel = -1, 1, 2 do
				kit.block(pen, "detail", Vector3.new(0.7, 2, 2), car * CFrame.new(side * 2.8, 1, wheel * 3.6), Color3.fromHex("#0c0c14"))
				kit.block(pen, "detail", Vector3.new(0.72, 2, 2), car * CFrame.new(side * 2.8, 1, wheel * 3.6) * kit.turn(45, 0, 0), Color3.fromHex("#0c0c14"))
			end
		end
		streak(car.X, car.Z - 5, if i == 1 then Color3.fromHex("#fff3d0") else Color3.fromHex("#ff2440"), 1.6)
	end
	for i = 1, 16 do
		local side = if i % 2 == 0 then 1 else -1
		local s = pen.random:NextNumber(1.2, 2.8)
		kit.block(pen, "solid", Vector3.new(s, s * 1.2, s), CFrame.new(side * 13.6, 1 + s * 0.6, -58 + i * 9) * kit.turn(0, i * 20, 0), kit.tint(pen, brick, 0.7, 0.3))
	end
	kit.close(pen, parent, CFrame.identity)
	kit.air(parent, CFrame.new(0, 40, 0), Vector3.new(26, 1, 130), "rain")
	kit.air(parent, CFrame.new(0, 2, 20), Vector3.new(20, 2, 90), "mist", { colour = violet, scale = 0.7 })
end
