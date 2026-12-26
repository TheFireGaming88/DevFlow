-- Frost lobby (modern-roblox, snow). Story: arrival in a snowed-in valley with three portals.
-- The place "lobby" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 11, -50) to (0, 9, 14), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "lobby", {
		style = style or "modern-roblox", theme = "snow", seed = 5, text = "SHOP",
		add = function(root)
			kit.prop(root, kit.on(-26, -46, 40), "campfire", { size = 6 })
			kit.prop(root, kit.on(-32, -40, -50), "bench", {})
		end,
	})
end
