-- Raven town (dark-fantasy, graveyard). Story: candles in the windows, graves right behind the market.
-- The place "town" of the kit with things of its own; `add` runs before the border and the dressing.
-- Camera: from (0, 10, -58) to (0, 10, 10), field of view 66.
local v3 = Vector3.new

return function(kit, parent, style)
	kit.place(parent, "town", {
		style = style or "dark-fantasy", theme = "graveyard", seed = 8, text = "POTIONS",
		add = function(root)
			for i = 0, 9 do
				kit.grave(root, kit.on(28 + (i % 5) * 5, -30 - math.floor(i / 5) * 9, 10 - i * 4), { size = 4, seed = i })
			end
			kit.fence(root, { v3(24, 0, -24), v3(24, 0, -46), v3(52, 0, -48) }, { kind = "iron", height = 6 })
		end,
	})
end
