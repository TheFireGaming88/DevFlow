-- Candy plots (simulator, blossom). Story: plots in the pink wood with machines and an egg.
-- The place "plot" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 13, -47) to (0, 6, 14), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "plot", {
		style = style or "simulator", theme = "blossom", seed = 7, text = "STAR",
		add = function(root)
			kit.prop(root, kit.on(-24, -46, 200), "gem", { size = 8 })
		end,
	})
end
