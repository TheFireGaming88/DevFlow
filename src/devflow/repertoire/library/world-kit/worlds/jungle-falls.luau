-- Jungle falls (modern-studs, jungle). Story: a camp below a waterfall; the bridge leads to a sunken temple.
-- The place "wild" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (-17, 9, -56) to (8, 9, 20), field of view 66.

return function(kit, parent, style)
	kit.place(parent, "wild", {
		style = style or "modern-studs", theme = "jungle", seed = 6,
		add = function(root)
			kit.prop(root, kit.on(-2, 30), "statue", { size = 16, seed = 2 })
			for _, x in { -8, 4 } do
				kit.prop(root, kit.on(x, 26), "torch", { size = 7 })
			end
		end,
	})
end
