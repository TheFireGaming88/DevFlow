-- Ember arena (dark-fantasy, graveyard). Story: the last ring of a drowned kingdom, held by torches.
-- The place "arena" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (1, 13, -76) to (0, 9, -20), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "arena", {
		style = style or "dark-fantasy", theme = "graveyard", seed = 3, text = "ARENA",
		add = function(root)
			for i = 0, 5 do
				local x = if i % 2 == 0 then -1 else 1
				kit.grave(root, kit.on(x * (22 + i * 3), -58 + i * 2, x * 20), { size = 4, seed = i })
			end
		end,
	})
end
