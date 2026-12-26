-- Market town (modern-roblox, town). Story: market day on the square.
-- The place "town" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 10, -58) to (0, 10, 10), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "town", {
		style = style or "modern-roblox", theme = "town", seed = 3, text = "BAKERY",
		add = function(root)
			kit.prop(root, kit.on(36, -34, -60), "well", {})
			kit.prop(root, kit.on(-38, -34, 60), "cart", { seed = 3 })
		end,
	})
end
