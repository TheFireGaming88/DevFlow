-- Facet pass (low-poly, snow). Story: a camp in a snowy pass under a frozen fall.
-- The place "wild" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (-15, 9, -40) to (6, 11, 30), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "wild", {
		style = style or "low-poly", theme = "snow", seed = 4,
		add = function(root)
			kit.prop(root, kit.on(-36, -18, 20), "crate", {})
		end,
	})
end
