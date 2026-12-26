-- Egg lobby (simulator, grove). Story: eggs, portals and a podium around the star.
-- The place "lobby" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 11, -50) to (0, 9, 14), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "lobby", {
		style = style or "simulator", theme = "grove", seed = 3, text = "SHOP",
		add = function(root)
			kit.prop(root, kit.on(-22, -44, 200), "coins", { size = 7 })
			kit.prop(root, kit.on(20, -46, 160), "gem", { size = 7 })
		end,
	})
end
