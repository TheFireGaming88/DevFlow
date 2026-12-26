-- Copper mine (studs, desert). Story: a quarry in red rock with galleries, rails and crystals.
-- The place "mine" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (-7, 10, -60) to (-3, 10, 20), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "mine", {
		style = style or "studs", theme = "desert", seed = 3, text = "COPPER",
		add = function(root)
			kit.prop(root, kit.on(-38, -30, 30), "bones", { size = 14, seed = 2 })
			kit.prop(root, kit.on(24, -34, -30), "stall", { seed = 4 })
		end,
	})
end
