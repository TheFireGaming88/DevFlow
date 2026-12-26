-- Neon town (futuristic, town). Story: a night market square between blocks of flats.
-- The place "town" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 10, -58) to (0, 10, 10), field of view 66.
local v3 = Vector3.new

return function(kit, parent, style)
	kit.place(parent, "town", {
		style = style or "futuristic", theme = "town", seed = 5, text = "NOODLES",
		add = function(root)
			for i, x in { -56, -34, 34, 56 } do
				kit.highrise(root, kit.on(x, 56), { size = v3(18, 40 + i * 8, 13), seed = i })
			end
		end,
	})
end
