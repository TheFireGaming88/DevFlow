-- Blossom dojo (anime, blossom). Story: a school of fighters in the cherry wood.
-- The place "arena" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (1, 13, -76) to (0, 9, -20), field of view 66.
local v3 = Vector3.new

return function(kit, parent, style)
	kit.place(parent, "arena", {
		style = style or "anime", theme = "blossom", seed = 4, text = "DOJO",
		add = function(root)
			kit.house(root, kit.on(-52, 52, 0), { size = v3(18, 9, 15), seed = 4 })
		end,
	})
end
