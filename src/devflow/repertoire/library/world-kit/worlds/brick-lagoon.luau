-- Brick lagoon (block-built, jungle). Story: a river, a fall and a ruin that thousands of small bricks follow.
-- The place "wild" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (-14, 11, -40) to (10, 10, 24), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "wild", {
		style = style or "block-built", theme = "jungle", seed = 9,
		add = function(root)
			kit.prop(root, kit.on(-4, 30, -20), "statue", { size = 14, seed = 3 })
		end,
	})
end
