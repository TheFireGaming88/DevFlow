--!strict
-- Floating islands: a great tree and a fall that drops into a sea of clouds, late afternoon.
-- Best seen from (30, 14, -104) towards (0, 4, 0).

return function(WorldKit: any, parent: Instance): ()
	local kit = WorldKit
	kit.light("floating-islands")

	local rock = kit.palette({ "#3f3d5c", "#6f6f90", "#b8aeb0" }, 7)
	local grass = kit.palette({ "#2f6240", "#4d8a4c", "#8db45a" }, 6)
	local soil = kit.palette({ "#4a3226", "#7c573c" }, 4)
	local blossom = kit.palette({ "#c25a86", "#f093b4", "#ffd3de" }, 6)
	local wood = kit.palette({ "#4a2e22", "#86583a", "#b07c4e" }, 5)
	local flowers = kit.palette({ "#ffffff", "#ffd45e", "#ff8fb0" }, 4)
	local lamp = Color3.fromHex("#ffc46a")

	local function island(x: number, y: number, z: number, radius: number, more: any): CFrame
		local at = CFrame.new(x, y, z)
		local options: any = { radius = radius, ramp = rock, top = grass, soil = soil, flowers = flowers, seed = math.floor(radius + x) }
		for key, value in more do
			options[key] = value
		end
		kit.island(parent, at, options)
		return at
	end

	-- the main island: tree, tower, stream and fall
	local main = island(0, 0, 0, 27, { depth = 42, budget = 3000, slab = 2.6, tufts = 0.7 })
	kit.tree(parent, main * CFrame.new(-7, 0.4, 7), { height = 33, style = "broad", leaf = blossom, bark = wood, clump = 90, branches = 9, budget = 1100, seed = 6 })
	kit.tower(parent, main * CFrame.new(13, 0.3, 5), { height = 15, radius = 4, course = 1.4, sides = 10, budget = 620, seed = 3, roof = kit.palette({ "#274a6e", "#4a86b0" }, 5), glow = lamp })
	kit.water(parent, main * CFrame.new(4, 1.1, -12), { size = Vector2.new(9, 26), cell = 3, seed = 2 })
	kit.waterfall(parent, main * CFrame.new(4, -44, -25.5), { height = 45.5, width = 7, throw = 5, budget = 620 })
	kit.path(parent, main * CFrame.new(0, 0.9, 0), { Vector3.new(-24, 0, -4), Vector3.new(-10, 0, -8), Vector3.new(-3, 0, -4) }, { width = 4, budget = 90 })
	kit.path(parent, main * CFrame.new(0, 0.9, 0), { Vector3.new(24, 0, -5), Vector3.new(16, 0, -6), Vector3.new(11, 0, -2) }, { width = 4, budget = 90 })
	kit.rocks(parent, main * CFrame.new(11, 0.6, -15), { size = 4, cover = grass, ramp = rock })
	kit.rocks(parent, main * CFrame.new(-3, 0.6, -19), { size = 3, cover = grass, ramp = rock, seed = 2 })
	kit.lantern(parent, main * CFrame.new(-18, 0.6, -9), { height = 7, glow = lamp, ramp = wood })
	kit.lantern(parent, main * CFrame.new(18, 0.6, -9), { height = 7, glow = lamp, ramp = wood, seed = 2 })

	-- right: a higher island with pines
	island(-56, 14, 14, 15, { depth = 26, budget = 900, tufts = 0.7 })
	for i, spot in { Vector3.new(-60, 14.5, 20), Vector3.new(-52, 14.5, 22), Vector3.new(-64, 14.5, 12) } do
		kit.pine(parent, CFrame.new(spot), { height = 22 - i * 4, leaf = kit.palette({ "#24503f", "#3f7d52", "#8fb060" }, 5), seed = i })
	end
	kit.lantern(parent, CFrame.new(-47, 14.5, 7), { style = "stone", glow = lamp })
	kit.bridge(parent, Vector3.new(-25, 1.6, -3), Vector3.new(-43, 15.2, 8), { width = 5, sag = 3, ramp = wood, lanterns = lamp })

	-- left: a lower island with a cottage
	island(52, -9, 8, 16, { depth = 27, budget = 1000, tufts = 0.8 })
	kit.house(parent, CFrame.new(55, -8.4, 12) * CFrame.Angles(0, -0.5, 0), { size = Vector3.new(10, 7, 10), floors = 1, budget = 520, timber = wood, roof = kit.palette({ "#8a3f3a", "#d0705a" }, 5), glow = lamp, seed = 4 })
	kit.tree(parent, CFrame.new(44, -8.6, 14), { height = 15, leaf = blossom, bark = wood, seed = 8 })
	kit.bridge(parent, Vector3.new(26, 1.6, -5), Vector3.new(38, -7.4, 1), { width = 5, sag = 2, ramp = wood, lanterns = lamp })

	-- near: the dark edge we stand on, and stepping stones
	island(38, 2, -70, 11, { depth = 13, budget = 1000, slab = 2, tufts = 0.9 })
	kit.lantern(parent, CFrame.new(32, 2.6, -68), { height = 9, glow = lamp, ramp = wood, seed = 5 })
	for i, stone in { Vector3.new(24, -9, -42), Vector3.new(-30, -16, -30), Vector3.new(-42, 0, -34) } do
		island(stone.X, stone.Y, stone.Z, 4.5 + i * 0.6, { depth = 9, budget = 220, slab = 2 })
	end

	-- far: pale islands in the haze, and the sea of clouds
	for i, far in { Vector3.new(-70, 34, 150), Vector3.new(34, 40, 170), Vector3.new(120, 8, 160), Vector3.new(-150, -6, 170), Vector3.new(80, 60, 260) } do
		island(far.X, far.Y, far.Z, 15 + (i * 7) % 12, { depth = 34, budget = 330, slab = 5, tufts = 0, roots = 0 })
		kit.pine(parent, CFrame.new(far + Vector3.new(4, 0, 0)), { height = 20, seed = i, budget = 90 })
	end
	local mist = kit.palette({ "#a9a6d8", "#f3dfe4", "#fff6ea" }, 5)
	for i = 0, 15 do
		local x, z = (i % 5 - 2) * 78 + (i % 3) * 14, -20 + math.floor(i / 5) * 66
		kit.cloud(parent, CFrame.new(x, -62 - (i % 3) * 5, z) * CFrame.Angles(0, i, 0), { size = Vector3.new(74, 18, 44), puffs = 6, budget = 130, seed = i + 1, ramp = mist })
	end
	kit.cloud(parent, CFrame.new(-48, 58, 90), { size = Vector3.new(58, 12, 22), budget = 160, ramp = mist, seed = 30 })
	kit.cloud(parent, CFrame.new(84, 40, 80), { size = Vector3.new(44, 9, 18), budget = 130, ramp = mist, seed = 31 })
	kit.air(parent, main * CFrame.new(-7, 26, 5), Vector3.new(34, 4, 34), "leaves")
end
