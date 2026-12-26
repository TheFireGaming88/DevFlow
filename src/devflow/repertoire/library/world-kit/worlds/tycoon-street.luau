-- Tycoon street (studs, grove). Story: two plots with machines on belts face each other; the street ends at the upgrade shop.
-- The place "plot" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (4, 19, -45) to (-12, 3, 16), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "plot", {
		style = style or "studs", theme = "grove", seed = 4, text = "ACE",
		add = function(root)
			kit.prop(root, kit.on(-22, -44, 200), "podium", {})
			kit.prop(root, kit.on(24, -48, 160), "coins", { size = 7 })
			kit.prop(root, kit.on(0, 40), "gem", { size = 7 })
		end,
	})
end
