-- Orbital plots (futuristic, grove). Story: fabrication plots under the towers of a colony.
-- The place "plot" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 13, -47) to (0, 6, 14), field of view 66.
local v3 = Vector3.new

return function(kit, parent, style)
	kit.place(parent, "plot", {
		style = style or "futuristic", theme = "grove", seed = 3, text = "NOVA",
		add = function(root)
			for i, x in { -46, -24, 24, 46 } do
				kit.highrise(root, kit.on(x, 58 - (i % 2) * 2), { size = v3(16, 44 + i * 7, 12), seed = i })
			end
			kit.prop(root, kit.on(-20, -46), "tank", { size = 9 })
			kit.prop(root, kit.on(20, -46, 150), "console", { size = 6 })
		end,
	})
end
