--!strict
-- Cute village: small pastel houses around a stream, below a windmill, on a warm afternoon.
-- Best seen from (30, 25, -76) towards (-3, 9, 6).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("cute-village")

	local grass = kit.palette({ "#4f8f68", "#76b070", "#a9cf84" }, 6)
	local soil = kit.palette({ "#a87f6a", "#d0a98a" }, 4)
	local stone = kit.palette({ "#8f86a0", "#bdb2c4", "#e6dae0" }, 5)
	local cream = kit.palette({ "#dcbf9c", "#f6e4c8" }, 5)
	local wood = kit.palette({ "#8a5a4a", "#b98062" }, 4)
	local flowers = kit.palette({ "#ff9fb8", "#fff0c0", "#c9a4f0" }, 5)
	local pinks = kit.palette({ "#e07f9c", "#f7a9ba", "#ffd9dc" }, 6)
	local mints = kit.palette({ "#4f9a86", "#7cc3a0", "#bfe6b8" }, 6)
	local peach = kit.palette({ "#e89a6a", "#ffc48f", "#ffe6b8" }, 6)
	local lilac = kit.palette({ "#9a7cc8", "#c3a4e6", "#e6d3f8" }, 6)
	local glow = Color3.fromHex("#ffdc8a")

	kit.ground(parent, CFrame.new(0, 0, 0), { size = Vector2.new(150, 140), cell = 4, bumps = 1.1, ramp = grass, under = soil, tufts = 0.5, flowers = flowers, budget = 2700, seed = 5 })

	-- the hill of the windmill
	local hill = CFrame.new(-24, 0, 38)
	kit.terrace(parent, hill, { size = Vector2.new(58, 42), levels = 4, rise = 3.6, ramp = grass, wall = stone, flowers = flowers, tufts = 0.5, budget = 800, seed = 3 })
	kit.stairs(parent, CFrame.new(-12, 0, 12), { width = 6, steps = 13, rise = 0.83, run = 1.75, ramp = stone })
	local mill = CFrame.new(-26, 10.8, 42) * CFrame.Angles(0, -0.42, 0)
	kit.tower(parent, mill, { height = 21, radius = 6, sides = 12, course = 1.5, ramp = cream, roof = pinks, timber = wood, glow = glow, moss = mints, budget = 640, seed = 2 })
	local pen = kit.open("Sails", { seed = 3 }, 400)
	local hub = mill * CFrame.new(0, 23.5, -10.6) * kit.turn(4, 0, 0)
	kit.block(pen, "shape", Vector3.new(2, 2, 5), hub * CFrame.new(0, 0, 2), kit.tint(pen, wood, 0.4))
	kit.block(pen, "shape", Vector3.new(2.6, 2.6, 1), hub * kit.turn(0, 0, 45), kit.tint(pen, wood, 0.8))
	for arm = 0, 3 do
		local sail = hub * kit.turn(0, 0, arm * 90 + 28)
		kit.block(pen, "shape", Vector3.new(0.7, 17, 0.5), sail * CFrame.new(0, 8.5, 0), kit.tint(pen, wood, 0.5))
		for n = 0, 8 do
			local rung = sail * CFrame.new(1.7, 3.6 + n * 1.55, 0.1)
			kit.block(pen, "detail", Vector3.new(4.2, 0.28, 0.34), rung, kit.tint(pen, wood, 0.7))
			kit.block(pen, "detail", Vector3.new(3.4, 1.36, 0.16), rung * CFrame.new(0.1, 0.75, 0.1) * kit.loose(pen, 2), kit.tint(pen, if (n + arm) % 2 == 0 then cream else pinks, 0.7, 0.2))
		end
		kit.block(pen, "detail", Vector3.new(0.3, 13.6, 0.34), sail * CFrame.new(3.6, 10, 0.1), kit.tint(pen, wood, 0.6))
	end
	kit.close(pen, parent, hub)

	-- the stream, with a humpbacked bridge
	local stream = kit.palette({ "#3a9fb8", "#6fcbd0", "#c8f4ea" }, 5)
	kit.stream(parent, CFrame.new(0, 1.5, 0), { Vector3.new(62, 0, 40), Vector3.new(42, 0, 18), Vector3.new(24, 0, -6), Vector3.new(9, 0, -27), Vector3.new(-10, 0, -44), Vector3.new(-26, 0, -78) }, { width = 11, ramp = stream, bank = stone, cover = grass, glints = 0.5, budget = 760, seed = 2 })
	kit.bridge(parent, Vector3.new(16, 2.2, -34), Vector3.new(-1, 2.2, -21), { width = 6, sag = -2.2, plank = 1, ramp = wood, rope = cream, post = wood, missing = 0, lanterns = glow })
	kit.path(parent, CFrame.new(0, 1.2, 0), { Vector3.new(34, 0, -76), Vector3.new(27, 0, -52), Vector3.new(16, 0.6, -34) }, { width = 6, ramp = cream, edge = stone, budget = 260 })
	kit.path(parent, CFrame.new(0, 1.2, 0), { Vector3.new(-1, 0.6, -21), Vector3.new(-9, 0, -8), Vector3.new(-13, 0, 10) }, { width = 6, ramp = cream, edge = stone, budget = 260 })

	-- the houses
	local homes = {
		{ x = 13, z = 16, turn = 0.35, size = Vector3.new(12, 8, 13), floors = 2, roof = pinks, wall = cream, shutters = mints },
		{ x = -34, z = -4, turn = -0.75, size = Vector3.new(12, 8, 12), floors = 1, roof = lilac, wall = cream, shutters = pinks },
		{ x = 46, z = -14, turn = 0.9, size = Vector3.new(11, 8, 12), floors = 1, roof = peach, wall = cream, shutters = lilac },
		{ x = 34, z = 40, turn = 0.5, size = Vector3.new(12, 8, 12), floors = 2, roof = mints, wall = cream, shutters = peach },
		{ x = -50, z = 20, turn = -0.6, size = Vector3.new(11, 8, 12), floors = 2, roof = peach, wall = cream, shutters = mints },
	}
	for i, h in homes do
		kit.house(parent, CFrame.new(h.x, 1, h.z) * CFrame.Angles(0, h.turn, 0), {
			size = h.size, floors = h.floors, roof = h.roof, wall = h.wall, shutters = h.shutters, timber = wood, stone = stone,
			flowers = flowers, glow = glow, seed = i, pitch = 52, budget = 560, board = 1.5,
		})
	end

	-- round trees, fences, lamps, strings of lights
	local trees = {
		{ x = 27, z = 24, high = 17, leaf = pinks },
		{ x = -2, z = 27, high = 19, leaf = mints },
		{ x = -20, z = 6, high = 14, leaf = pinks },
		{ x = -46, z = -16, high = 17, leaf = mints },
		{ x = 54, z = 4, high = 18, leaf = pinks },
		{ x = 60, z = 34, high = 20, leaf = mints },
		{ x = 0, z = 56, high = 18, leaf = peach },
		{ x = -58, z = 44, high = 20, leaf = pinks },
		{ x = 20, z = 60, high = 19, leaf = pinks },
		{ x = 45, z = -44, high = 21, leaf = pinks },
		{ x = -30, z = -34, high = 15, leaf = peach },
	}
	for i, tree in trees do
		kit.tree(parent, CFrame.new(tree.x, 0.8, tree.z), { height = tree.high, leaf = tree.leaf, bark = wood, clump = 54, branches = 5, seed = i, budget = 420 })
	end
	kit.fence(parent, CFrame.new(0, 1, 0), { Vector3.new(4, 0, 4), Vector3.new(8, 0, 1), Vector3.new(20, 0, 5) }, { ramp = cream, height = 2.6 })
	kit.fence(parent, CFrame.new(0, 1, 0), { Vector3.new(-40, 0, -16), Vector3.new(-29, 0, -19), Vector3.new(-22, 0, -10) }, { ramp = cream, height = 2.6, seed = 2 })
	for i, lamp in { Vector3.new(22, 1, -39), Vector3.new(-7, 1, -17), Vector3.new(-16, 1, 7), Vector3.new(4, 1, 8) } do
		kit.lantern(parent, CFrame.new(lamp) * CFrame.Angles(0, i, 0), { height = 7.5, glow = glow, ramp = wood, seed = i, range = 16 })
	end
	kit.cable(parent, Vector3.new(7, 14, 9), Vector3.new(-14, 12, 9), { sag = 2.6, bulbs = flowers })
	kit.cable(parent, Vector3.new(-14, 12, 9), Vector3.new(-29, 12, -8), { sag = 2.6, bulbs = flowers, seed = 2 })

	-- soft hills and clouds behind
	for i, far in { Vector3.new(70, -4, 110), Vector3.new(-10, -2, 122), Vector3.new(-84, -4, 100) } do
		kit.terrace(parent, CFrame.new(far), { size = Vector2.new(96, 50), levels = 3, rise = 8, cell = 10, ramp = mints, wall = mints, tufts = 0, budget = 420, seed = i })
	end
	for i, puff in { Vector3.new(56, 62, 130), Vector3.new(-30, 74, 150), Vector3.new(-104, 50, 130) } do
		kit.cloud(parent, CFrame.new(puff), { size = Vector3.new(64, 16, 24), budget = 190, seed = i, ramp = kit.palette({ "#dcc4ea", "#ffeef2", "#fffaf2" }, 5) })
	end
	kit.air(parent, CFrame.new(0, 22, 0), Vector3.new(90, 4, 80), "leaves")
end
