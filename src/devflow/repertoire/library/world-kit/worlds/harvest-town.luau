-- Harvest town (cartoon, autumn). Story: harvest feast under orange trees.
-- The place "town" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 10, -58) to (0, 10, 10), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "town", {
		style = style or "cartoon", theme = "autumn", seed = 4, text = "PIES",
		add = function(root)
			kit.prop(root, kit.on(-34, -36, 60), "cart", { seed = 2 })
			kit.prop(root, kit.on(34, -36), "well", {})
		end,
	})
end
