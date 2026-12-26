-- Drowned town (horror, swamp). Story: nobody has crossed the square for years, yet the lights are on.
-- The place "town" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 10, -58) to (0, 10, 10), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "town", {
		style = style or "horror", theme = "swamp", seed = 6, text = "MOTEL",
		add = function(root)
			for i = 0, 7 do
				kit.grave(root, kit.on(28 + (i % 4) * 6, -30 - math.floor(i / 4) * 9, 12 - i * 5), { size = 4, seed = i })
			end
		end,
	})
end
