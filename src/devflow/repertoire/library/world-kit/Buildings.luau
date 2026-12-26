--!strict
-- Buildings: houses and shops with the roof of the style, towers, high-rises, bridges, stairs, ruins
-- of columns, arches and walls, chains, cables, graves, a wreck.
-- The front of a building looks along the LookVector (-Z) of its frame; its foot is the frame.

local Core = require(script.Parent.Core)
local Nature = require(script.Parent.Nature)
local Props = require(script.Parent.Props)

type Pen = Core.Pen
type Ramp = Core.Ramp
type Options = Core.Options

local block, shape, tint, between, chance = Core.block, Core.shape, Core.tint, Core.between, Core.chance
local tones, loose, body, prism, wave = Core.ramp, Core.loose, Core.body, Core.prism, Core.wave
local v3 = Vector3.new
local NEON = Enum.Material.Neon

local Buildings = {}

-- Parts of a house -------------------------------------------------------------------------

-- Light behind the panes: by the style's own hour, or as the options say.
local function lit(pen: Pen, o: Options): boolean
	if o.lit ~= nil then
		return o.lit
	end
	local light: any = Core.lights[pen.style.light]
	return light ~= nil and (light.clock < 7 or light.clock > 17.8)
end

-- A window whose frame's -Z looks out of the wall: pane, frame, bars, sill; shutters and a flower
-- box where the style has them.
local function window(pen: Pen, at: CFrame, wide: number, high: number, bright: boolean, extras: boolean)
	local frame = if pen.style.roof == "flat" then "metal" else "trim"
	local pane = if bright and chance(pen, 0.8) then "glow" else "dark"
	local colour = if pane == "glow" then tint(pen, tones(pen, "glow"), 0.45, 0.3) else tint(pen, tones(pen, "water"), 0.3, 0.2)
	block(pen, "detail", v3(wide, high, 0.3), at, colour, if pane == "glow" then NEON else Enum.Material.SmoothPlastic)
	for x = -1, 1, 2 do
		block(pen, "detail", v3(0.36, high + 0.5, 0.5), at * CFrame.new(x * wide / 2, 0, -0.12), tint(pen, tones(pen, frame), 0.5), frame)
		block(pen, "detail", v3(wide + 0.4, 0.36, 0.5), at * CFrame.new(0, x * high / 2, -0.12), tint(pen, tones(pen, frame), 0.5 + x * 0.15), frame)
	end
	block(pen, "detail", v3(0.18, high, 0.4), at, tint(pen, tones(pen, frame), 0.4), frame)
	block(pen, "detail", v3(wide, 0.18, 0.4), at * CFrame.new(0, high * 0.12, 0), tint(pen, tones(pen, frame), 0.4), frame)
	block(pen, "detail", v3(wide + 1, 0.35, 0.9), at * CFrame.new(0, -high / 2 - 0.35, -0.3), tint(pen, tones(pen, frame), 0.7), frame)
	if extras then
		for x = -1, 1, 2 do
			block(pen, "detail", v3(wide * 0.42, high + 0.2, 0.26), at * CFrame.new(x * wide * 0.76, 0, -0.16) * loose(pen, 1), tint(pen, tones(pen, "cloth2"), 0.4, 0.1), "cloth2")
		end
		block(pen, "detail", v3(wide + 0.4, 0.7, 0.8), at * CFrame.new(0, -high / 2 - 0.55, -0.7), tint(pen, tones(pen, "wood"), 0.4), "wood")
		for i = 0, 3 do
			local x = (i - 1.5) * wide * 0.27
			local role = if i % 2 == 0 then "flower" else "leaf"
			block(pen, "detail", v3(0.8, between(pen, 0.5, 0.95), 0.8), at * CFrame.new(x, -high / 2, -0.8) * loose(pen, 16), tint(pen, tones(pen, role), 0.55, 0.3), role)
		end
	end
end

local function door(pen: Pen, at: CFrame, wide: number, high: number, bright: boolean)
	for i = 0, 2 do
		block(pen, "shape", v3(wide / 3 * 0.96, high, 0.4), at * CFrame.new((i - 1) * wide / 3, high / 2, 0), tint(pen, tones(pen, "wood"), 0.3 + i * 0.12), "wood")
	end
	for x = -1, 1, 2 do
		block(pen, "shape", v3(0.6, high + 0.6, 0.9), at * CFrame.new(x * (wide / 2 + 0.2), high / 2, -0.1), tint(pen, tones(pen, "trim"), 0.5), "trim")
	end
	block(pen, "shape", v3(wide + 1.6, 0.7, 1), at * CFrame.new(0, high + 0.4, -0.1), tint(pen, tones(pen, "trim"), 0.7), "trim")
	block(pen, "detail", v3(0.3, 0.3, 0.4), at * CFrame.new(-wide * 0.32, high * 0.45, -0.3), tones(pen, "gold")[5], "gold")
	for i = 0, 1 do
		body(pen, "solid", v3(wide + 2.6 - i, 0.7, 2.6 - i), at * CFrame.new(0, -1 + i * 0.6, -1.4 + i * 0.4), "kerb", 0.4 + i * 0.2, 0.2)
	end
	local glow = tones(pen, "glow")[4]
	local core = shape(pen, "detail", "Block", v3(0.7, 1, 0.7), at * CFrame.new(wide / 2 + 1.4, high * 0.82, -0.7), glow, "glow")
	block(pen, "detail", v3(1.1, 0.3, 1.1), at * CFrame.new(wide / 2 + 1.4, high * 0.82 + 0.65, -0.7), tint(pen, tones(pen, "metal"), 0.3), "metal")
	if bright then
		Core.lamp(core, glow, 14, 1.4)
	end
end

-- Roofs. The frame is the middle of the eaves; the ridge of a gable runs along Z.

local function gable(pen: Pen, at: CFrame, w: number, d: number, pitch: number, wallRole: string, roof: string)
	local a = math.rad(pitch)
	local r = w / 2 + 1.3
	local rise, slope = w / 2 * math.tan(a), r / math.cos(a)
	for side = -1, 1, 2 do
		shape(pen, "solid", "Wedge", v3(d - 0.1, rise, w / 2), at * CFrame.new(side * w / 4, rise / 2, 0) * Core.turn(0, -90 * side, 0), tint(pen, tones(pen, wallRole), 0.6, 0.03), wallRole)
		local rows = math.max(3, math.floor(slope / 1.7))
		local count = math.max(2, math.floor((d + 2.6) / 3.6))
		for row = 0, rows - 1 do
			local far = (row + 0.5) / rows * slope
			for i = 0, count - 1 do
				local long = (d + 2.6) / count
				local z = (i + 0.5) * long - (d + 2.6) / 2
				local spot = at * CFrame.new(side * (r - far * math.cos(a)), -1.3 * math.tan(a) + far * math.sin(a) + 0.35, z) * Core.turn(0, 0, -side * (pitch - 5))
				block(pen, if i % 2 == 0 then "solid" else "shape", v3(slope / rows * 1.24, 0.5, long * 0.985), spot * loose(pen, 1.2), tint(pen, tones(pen, roof), 0.25 + 0.4 * row / rows, 0.22), roof)
			end
		end
		for z = -1, 1, 2 do -- the boards of the gable
			local mid = slope / 2
			local spot = at * CFrame.new(side * (r - mid * math.cos(a)), -1.3 * math.tan(a) + mid * math.sin(a) - 0.1, z * (d / 2 + 1.35)) * Core.turn(0, 0, -side * pitch)
			block(pen, "shape", v3(slope + 0.6, 0.9, 0.5), spot, tint(pen, tones(pen, "trim"), 0.5), "trim")
		end
	end
	block(pen, "shape", v3(1.1, 0.8, d + 3), at * CFrame.new(0, rise + 0.75, 0), tint(pen, tones(pen, roof), 0.75), roof)
	return rise
end

-- A hipped roof with a hollow curve and corners that turn up: `rows` rings of four sides.
local function hip(pen: Pen, at: CFrame, w: number, d: number, rise: number, rows: number, roof: string, inner: number?)
	local stop = inner or 0.08
	for row = 0, rows - 1 do
		local t, n = row / rows, (row + 1) / rows
		local s1, s2 = 1 + (stop - 1) * t, 1 + (stop - 1) * n
		local y1, y2 = rise * t ^ 1.7, rise * n ^ 1.7
		for i = 0, 3 do
			local long, deep = if i % 2 == 0 then w else d, if i % 2 == 0 then d else w
			local run = deep / 2 * (s1 - s2)
			local slope = math.sqrt(run * run + (y2 - y1) ^ 2)
			local side = at * CFrame.Angles(0, i * math.pi / 2, 0) * CFrame.new(0, (y1 + y2) / 2 + 0.3, -deep / 2 * (s1 + s2) / 2) * CFrame.Angles(math.atan2(y2 - y1, run), 0, 0)
			block(pen, "solid", v3(long * (s1 + s2) / 2 + 0.5, 0.55, slope * 1.2), side, tint(pen, tones(pen, roof), 0.25 + 0.5 * t, 0.06), roof)
			for k = 1, math.floor(long * s1 / 2.6) do -- ribs of tile
				local x = (k / (math.floor(long * s1 / 2.6) + 1) - 0.5) * long * s2
				block(pen, "detail", v3(0.4, 0.3, slope * 1.15), side * CFrame.new(x, 0.36, 0), tint(pen, tones(pen, roof), 0.6 + 0.3 * t, 0.06), roof)
			end
		end
	end
	for i = 0, 3 do
		local corner = v3((if i < 2 then 1 else -1) * w / 2, 0.3, (if i % 2 == 0 then 1 else -1) * d / 2)
		local out = v3(corner.X, 0, corner.Z).Unit
		Core.limb(pen, at, { corner - out * 1.4, corner + out * 0.5 + v3(0, 0.5, 0), corner + out * 1.4 + v3(0, 1.6, 0) }, 0.4, 0.16, tones(pen, roof), { role = roof, loose = 0, dark = 0.6, light = 0.9 })
	end
end

-- A pointed cap of eight sides for towers and turrets.
local function cone(pen: Pen, at: CFrame, wide: number, rise: number, roof: string)
	local rows = math.max(4, math.floor(rise / 1.6))
	for i = 0, rows - 1 do
		local t = i / rows
		prism(pen, "shape", 8, wide * (1 - t) ^ 0.85 + 0.3, rise / rows * 1.15, at * CFrame.new(0, rise * (i + 0.5) / rows, 0) * Core.turn(0, i * 6, 0), roof, 0.25 + 0.5 * t)
	end
	block(pen, "detail", v3(0.24, rise * 0.24, 0.24), at * CFrame.new(0, rise * 1.1, 0), tones(pen, "gold")[4], "gold")
end
Buildings.cone = cone

local function flat(pen: Pen, at: CFrame, w: number, d: number, bright: boolean)
	body(pen, "solid", v3(w + 2, 1, d + 2), at * CFrame.new(0, 0.5, 0), "roof", 0.4, 0.3)
	for i = 0, 3 do
		local long, deep = if i % 2 == 0 then w + 2 else d + 2, if i % 2 == 0 then d + 2 else w + 2
		local side = at * CFrame.Angles(0, i * math.pi / 2, 0) * CFrame.new(0, 0, -deep / 2)
		block(pen, "solid", v3(long, 1.4, 0.7), side * CFrame.new(0, 1.4, 0.35), tint(pen, tones(pen, "trim"), 0.5), "trim")
		block(pen, "detail", v3(long * 0.96, 0.22, 0.2), side * CFrame.new(0, 0.3, -0.02), tones(pen, if bright then "glow2" else "metal")[4], if bright then "glow2" else "metal")
	end
	body(pen, "solid", v3(w * 0.3, 2.2, d * 0.24), at * CFrame.new(w * 0.2, 2, d * 0.16), "metal", 0.5, 0.2)
	for i = 0, 3 do
		block(pen, "detail", v3(w * 0.26, 0.2, 0.3), at * CFrame.new(w * 0.2, 3.2, d * (0.08 + i * 0.05)), tint(pen, tones(pen, "dark"), 0.5), "dark")
	end
	prism(pen, "shape", 8, 2.4, 1.6, at * CFrame.new(-w * 0.26, 1.7, d * 0.2), "metal", 0.6)
	block(pen, "detail", v3(0.24, 7, 0.24), at * CFrame.new(-w * 0.3, 4.4, -d * 0.2), tint(pen, tones(pen, "metal"), 0.4), "metal")
	block(pen, "detail", v3(1.8, 0.2, 0.2), at * CFrame.new(-w * 0.3, 6.6, -d * 0.2), tint(pen, tones(pen, "metal"), 0.4), "metal")
	block(pen, "detail", v3(0.4, 0.4, 0.4), at * CFrame.new(-w * 0.3, 8, -d * 0.2), tones(pen, "glow")[3], "glow")
end

-- A house or a shop: plinth, floors, beams, windows on four sides, a door, the roof of the style.
-- Options: size (width, height of a floor, depth), floors, roof ("gable" "flat" "pagoda" "spire"),
-- wall and tiles (roles), text (a shop sign with an awning), chimney, lit, pitch.
function Buildings.house(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("House", o, 900)
	local style = pen.style
	local size, floors = o.size or v3(14, 9, 13), o.floors or 2
	local way, wallRole, tiles = o.roof or style.roof, o.wall or "wall", o.tiles or "roof"
	local h, bright = size.Y, lit(pen, o)
	local steps = way == "gable" or way == "spire"
	local jetty = if steps and style.snap == 0 then 0.8 elseif style.snap >= 1 then 1 else 0
	local beam = if way == "flat" then "metal" elseif way == "pagoda" then "trim" else "wood"
	local extras = style.density.dressing >= 7 and not bright and way ~= "flat"

	body(pen, "solid", v3(size.X + 1.6, 2.4, size.Z + 1.6), at * CFrame.new(0, 0, 0), "kerb", 0.35, 0.4)
	for i = 1, 10 do -- stones of the foot
		local side = at * CFrame.Angles(0, (i % 4) * math.pi / 2, 0)
		local long, deep = if i % 2 == 0 then size.X else size.Z, if i % 2 == 0 then size.Z else size.X
		block(pen, "detail", v3(between(pen, 1.2, 2.6), between(pen, 0.7, 1.2), 0.4), side * CFrame.new(between(pen, -0.42, 0.42) * long, between(pen, 0, 0.7), -deep / 2 - 0.85), tint(pen, tones(pen, "kerb"), 0.7, 0.3), "kerb")
	end

	local lean = CFrame.identity
	for f = 0, floors - 1 do
		local w, d = size.X + jetty * 2 * f, size.Z + jetty * 2 * f
		lean *= if f > 0 and style.tilt > 1.2 then loose(pen, 1.6) else CFrame.identity
		local base = at * CFrame.new(0, 1 + f * h, 0) * lean
		local role = if f == 0 and floors > 1 then o.lower or wallRole else wallRole
		body(pen, "solid", v3(w, h, d), base * CFrame.new(0, h / 2, 0), role, 0.4 + 0.12 * f, 0.25)
		for i = 0, 3 do
			local long, deep = if i % 2 == 0 then w else d, if i % 2 == 0 then d else w
			local side = base * CFrame.Angles(0, i * math.pi / 2, 0) * CFrame.new(0, 0, -deep / 2)
			block(pen, "shape", v3(1.1, h, 1.1), side * CFrame.new(long / 2 - 0.2, h / 2, 0.2), tint(pen, tones(pen, beam), 0.45), beam)
			block(pen, "shape", v3(long + 0.9, 0.9, 0.9), side * CFrame.new(0, h - 0.3, 0.05), tint(pen, tones(pen, beam), 0.6), beam)
			block(pen, "detail", v3(long, 0.7, 0.7), side * CFrame.new(0, 0.45, 0.08), tint(pen, tones(pen, beam), 0.3), beam)
			for _ = 1, math.floor(long * h / 26) do -- single stones or boards in a second tone
				local w2, h2 = math.floor(between(pen, 2, 4.9)), math.floor(between(pen, 1, 2.9))
				local spot = v3(between(pen, -0.5, 0.5) * (long - w2 - 1), between(pen, 1, h - 1.6), -0.02)
				block(pen, "detail", v3(w2, h2, 0.24), side * CFrame.new(spot), tint(pen, tones(pen, role), if chance(pen, 0.5) then 0.12 else 0.85, 0.12), role)
			end
			local entry = i == 0 and f == 0
			if way == "flat" and not entry then
				-- bands of glass between fins
				local pane = if bright then tint(pen, tones(pen, "glow2"), 0.25, 0.2) else tint(pen, tones(pen, "water"), 0.35, 0.1)
				block(pen, "detail", v3(long * 0.8, h * 0.42, 0.3), side * CFrame.new(0, h * 0.52, 0), pane, if bright then NEON else Enum.Material.SmoothPlastic)
				for k = 0, math.floor(long / 3) do
					block(pen, "detail", v3(0.36, h * 0.5, 0.8), side * CFrame.new((k / math.floor(long / 3) - 0.5) * long * 0.8, h * 0.52, -0.1), tint(pen, tones(pen, "metal"), 0.6), "metal")
				end
			else
				local count = math.max(1, math.floor(long / (if entry then 4.6 else 5.4)))
				for k = 0, count - 1 do
					local x = ((k + 0.5) / count - 0.5) * long
					if entry and math.abs(x) < long / count * 0.6 then
						continue
					end
					local shop = entry and o.text
					window(pen, side * CFrame.new(x, h * (if shop then 0.46 else 0.54), -0.05), if shop then 3.4 else 2.5, h * 0.4, bright, extras and not shop)
					if steps and f > 0 and k < count - 1 then -- a brace between two windows
						block(pen, "detail", v3(0.55, h * 0.86, 0.4), side * CFrame.new(x + long / count / 2, h * 0.48, 0) * Core.turn(0, 0, if k % 2 == 0 then 24 else -24), tint(pen, tones(pen, beam), 0.5), beam)
					end
				end
			end
			if entry then
				door(pen, side * CFrame.new(0, 0, -0.1), 3.4, h * 0.72, bright)
			end
		end
		if way == "pagoda" and f < floors - 1 then
			hip(pen, base * CFrame.new(0, h - 0.6, 0), w + 6, d + 6, 1.9, 2, tiles, 0.62)
		end
		if f < floors - 1 and jetty > 0 then -- beam ends below the floor that steps out
			for k = 0, 4 do
				block(pen, "detail", v3(0.6, 0.6, 1.4), base * CFrame.new((k / 4 - 0.5) * (w - 1), h + 0.1, -d / 2 - 0.5), tint(pen, tones(pen, beam), 0.7), beam)
			end
		end
	end

	local w, d = size.X + jetty * 2 * (floors - 1), size.Z + jetty * 2 * (floors - 1)
	local top = at * CFrame.new(0, 1 + floors * h, 0) * lean
	if way == "flat" then
		flat(pen, top, w, d, bright)
	elseif way == "pagoda" then
		hip(pen, top * CFrame.new(0, -0.4, 0), w + 7, d + 7, h * 0.72, 5, tiles)
		body(pen, "shape", v3(w * 0.34, 1.2, 1.4), top * CFrame.new(0, h * 0.74, 0), tiles, 0.9, 0.3)
		for x = -1, 1, 2 do
			Core.limb(pen, top, { v3(x * w * 0.15, h * 0.74, 0), v3(x * w * 0.24, h * 0.8, 0), v3(x * w * 0.25, h * 0.98, 0) }, 0.45, 0.2, tones(pen, "gold"), { role = "gold", loose = 0 })
		end
	else
		local pitch = o.pitch or (if way == "spire" then 60 elseif style.tilt > 1.2 then 54 else 46)
		local rise = gable(pen, top, w, d, pitch, wallRole, tiles)
		window(pen, top * CFrame.new(0, rise * 0.34, -d / 2 - 0.02), 2.2, rise * 0.3, bright, false)
		if o.chimney ~= false then
			local x, z = w * 0.24, d * 0.2
			for i = 0, 3 do
				body(pen, "solid", v3(2.3, rise * 0.36, 2.3), top * CFrame.new(x, rise * (0.3 + i * 0.3), z) * loose(pen, 1.6), "rock", 0.4 + i * 0.1, 0.2)
			end
			block(pen, "shape", v3(3, 0.6, 3), top * CFrame.new(x, rise * 1.4, z), tint(pen, tones(pen, "rock"), 0.8), "rock")
		end
		if way == "spire" then -- a turret on the corner
			local corner = at * CFrame.new(-size.X / 2 - 0.4, 1 + h * 0.8, -size.Z / 2 - 0.4)
			local tall = h * (floors - 0.4)
			prism(pen, "solid", 8, 5, tall, corner * CFrame.new(0, tall / 2, 0), "wall2", 0.45)
			for i = 0, 2 do
				prism(pen, "shape", 8, 3.2 + i * 0.9, 0.9, corner * CFrame.new(0, -2 + i * 0.8, 0), "wall2", 0.3 + i * 0.12)
			end
			prism(pen, "shape", 8, 5.8, 0.8, corner * CFrame.new(0, tall, 0), "trim", 0.4)
			window(pen, corner * CFrame.new(0, tall * 0.6, -2.5), 1.4, h * 0.4, bright, false)
			cone(pen, corner * CFrame.new(0, tall + 0.3, 0), 7, h * 1.3, tiles)
		end
	end

	if o.text then
		local front = at * CFrame.new(0, 1 + h * 0.8, -size.Z / 2)
		local strips = math.floor(size.X / 1.8)
		for i = 0, strips - 1 do
			local role = if i % 2 == 0 then o.awning or "cloth" else "trim"
			local x = ((i + 0.5) / strips - 0.5) * size.X
			block(pen, "shape", v3(size.X / strips, 0.35, 4), front * CFrame.new(x, 0, -1.9) * Core.turn(-20, 0, 0), tint(pen, tones(pen, role), 0.6, 0.04), role)
			block(pen, "detail", v3(size.X / strips, 0.9, 0.3), front * CFrame.new(x, -1, -3.8), tint(pen, tones(pen, role), 0.45, 0.04), role)
		end
		local letter = math.min(2.2, (size.X - 2) / #o.text)
		local board = front * CFrame.new(0, 2.6, -1)
		body(pen, "shape", v3(#o.text * letter * 0.86 + 1.8, letter * 1.8, 0.8), board, "dark", 0.4, 0.25)
		Core.letters(pen, board * CFrame.new(0, 0, -0.42), o.text, letter, tones(pen, "gold")[6])
	end
	return Core.close(pen, parent, at)
end

-- A bridge of stone or planks over water: a low arc with cheeks, posts and lights. In world space.
-- Options: width, rise, role ("wood" or "rock"), lamps.
function Buildings.span(parent: Instance, from: Vector3, to: Vector3, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Span", o, 420)
	local wide, role = o.width or 8, o.role or (if pen.style.roof == "flat" then "metal" elseif pen.style.roof == "spire" then "rock" else "wood")
	local way = to - from
	local long = way.Magnitude
	local rise = o.rise or long * 0.12
	local count = math.max(5, math.floor(long / 2))
	local side = v3(way.X, 0, way.Z).Unit:Cross(Vector3.yAxis)
	local function deck(t: number): Vector3
		return from + way * t + v3(0, 4 * rise * t * (1 - t), 0)
	end
	for i = 0, count - 1 do
		local a, b = deck(i / count), deck((i + 1) / count)
		local z = -(b - a).Unit
		local frame = CFrame.fromMatrix((a + b) / 2, side, z:Cross(side).Unit)
		local step = (b - a).Magnitude
		block(pen, "solid", v3(wide, 0.7, step * (if role == "wood" then 0.94 else 1.04)), frame * CFrame.new(0, -0.3, 0) * loose(pen, 0.8), tint(pen, tones(pen, if role == "wood" then "plank" else role), 0.5, 0.3), if role == "wood" then "plank" else role)
		for x = -1, 1, 2 do
			body(pen, "solid", v3(1, 1.6, step * 1.06), frame * CFrame.new(x * wide / 2, 0.1, 0), role, 0.35, 0.2)
			block(pen, "shape", v3(0.6, 0.5, step * 1.08), frame * CFrame.new(x * wide / 2, 3, 0), tint(pen, tones(pen, role), 0.65), role)
			if i % 2 == 0 or i == count - 1 then
				block(pen, "solid", v3(0.9, 3.8, 0.9), frame * CFrame.new(x * wide / 2, 1.5, 0), tint(pen, tones(pen, role), 0.45), role)
				block(pen, "detail", v3(1.2, 0.4, 1.2), frame * CFrame.new(x * wide / 2, 3.5, 0), tint(pen, tones(pen, role), 0.8), role)
			end
		end
	end
	for _, foot in { from, to } do
		for x = -1, 1, 2 do
			local post = CFrame.lookAt(foot, v3((from + to).X / 2, foot.Y, (from + to).Z / 2)) * CFrame.new(x * (wide / 2 + 0.3), 0, 0)
			body(pen, "solid", v3(2, 6.4, 2), post * CFrame.new(0, 1.8, 0), "rock", 0.4, 0.3)
			if o.lamps ~= false then
				local glow = tones(pen, "glow")[4]
				local core = shape(pen, "detail", "Block", v3(1, 1.1, 1), post * CFrame.new(0, 5.7, 0), glow, "glow")
				block(pen, "detail", v3(1.6, 0.4, 1.6), post * CFrame.new(0, 6.4, 0), tint(pen, tones(pen, "metal"), 0.3), "metal")
				Core.lamp(core, glow, 14, 1.2)
			end
		end
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

-- What time left of a hall: a floor of broken slabs, walls in an L, columns, one arch, plants.
-- Options: size (Vector2).
function Buildings.ruin(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Ruin", o, 500)
	local size, seed = o.size or Vector2.new(34, 28), o.seed or 1
	local function sub(n: number, more: Options): Options
		more.seed, more.style = seed * 10 + n, pen.style
		return more
	end
	for x = -size.X / 2 + 2, size.X / 2 - 2, 4 do
		for z = -size.Y / 2 + 2, size.Y / 2 - 2, 4 do
			local edge = math.max(math.abs(x) / size.X, math.abs(z) / size.Y) * 2
			if chance(pen, 1.25 - edge * 0.7) then
				block(pen, "solid", v3(3.9, 1, 3.9), at * CFrame.new(x, between(pen, -0.3, 0.05), z) * loose(pen, 1.6), tint(pen, tones(pen, "wall2"), 0.45, 0.3), "wall2")
			elseif chance(pen, 0.7) then
				Nature.grow(pen, at * CFrame.new(x, 0, z), if chance(pen, 0.6) then "tuft" else "fern", between(pen, 1.6, 2.8))
			end
		end
	end
	local w, d = size.X / 2, size.Y / 2
	Buildings.wall(pen.model, at * CFrame.new(0, 0, d - 1), sub(1, { length = size.X, height = 13, broken = 0.6, window = 7, moss = tones(pen, "moss") }))
	Buildings.wall(pen.model, at * CFrame.new(-w + 1, 0, 0) * CFrame.Angles(0, -math.pi / 2, 0), sub(2, { length = size.Y, height = 11, broken = 0.8, moss = tones(pen, "moss") }))
	Buildings.arch(pen.model, at * CFrame.new(w * 0.2, 0, -d + 2), sub(3, { span = 8, height = 14, depth = 3, thick = 2.4, missing = 0.2, moss = tones(pen, "moss") }))
	for i = 0, 3 do
		local x, z = w * (0.8 - (i % 2) * 0.9), d * (if i < 2 then 0.3 else -0.35)
		Buildings.column(pen.model, at * CFrame.new(x, 0, z), sub(4 + i, { height = 14, width = 2.6, broken = if i == 0 then 0 else between(pen, 0.4, 0.9), moss = tones(pen, "moss") }))
	end
	for _ = 1, 5 do
		Nature.boulder(pen, at * CFrame.new(between(pen, -0.45, 0.45) * size.X, 0, between(pen, -0.45, 0.45) * size.Y), between(pen, 1.4, 3), "wall2")
	end
	return Core.close(pen, parent, at)
end

-- A raised floor of plates for halls, stations and plazas: edge, joints, light strips, hatches.
-- Options: size (Vector2), height, strips (false), role.
function Buildings.deck(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Deck", o, 420)
	local size, high, role = o.size or Vector2.new(40, 30), o.height or 2, o.role or "ground2"
	local neon = o.strips ~= false and pen.style.roof == "flat"
	block(pen, "solid", v3(size.X, high, size.Y), at * CFrame.new(0, high / 2 - 0.6, 0), tint(pen, tones(pen, "kerb"), 0.3), "kerb")
	local cell = o.cell or 5
	local nx, nz = math.max(1, math.floor(size.X / cell + 0.5)), math.max(1, math.floor(size.Y / cell + 0.5))
	local cx, cz = (size.X - 1) / nx, (size.Y - 1) / nz
	for i = 0, nx - 1 do
		for k = 0, nz - 1 do
			local spot = at * CFrame.new((i + 0.5) * cx - (size.X - 1) / 2, high - 0.45, (k + 0.5) * cz - (size.Y - 1) / 2)
			block(pen, "solid", v3(cx - 0.18, 0.9, cz - 0.18), spot, tint(pen, tones(pen, role), 0.35 + 0.2 * ((i + k) % 2), 0.12), role)
			if chance(pen, 0.16) then
				block(pen, "detail", v3(cx * 0.6, 0.1, cz * 0.6), spot * CFrame.new(0, 0.5, 0), tint(pen, tones(pen, "metal"), 0.4, 0.2), "metal")
				for n = -1, 1 do
					block(pen, "detail", v3(cx * 0.46, 0.08, 0.2), spot * CFrame.new(0, 0.58, n * cz * 0.16), tint(pen, tones(pen, "dark"), 0.4), "dark")
				end
			end
		end
	end
	for i = 0, 3 do
		local long, deep = if i % 2 == 0 then size.X else size.Y, if i % 2 == 0 then size.Y else size.X
		local side = at * CFrame.Angles(0, i * math.pi / 2, 0) * CFrame.new(0, 0, -deep / 2)
		body(pen, "solid", v3(long + 1, 0.7, 1.2), side * CFrame.new(0, high - 0.2, 0.2), "trim", 0.5, 0.15)
		if neon then
			block(pen, "detail", v3(long * 0.98, 0.26, 0.2), side * CFrame.new(0, high - 0.9, -0.05), tones(pen, "glow2")[4], "glow2")
		end
	end
	local half, inside = Vector2.new(size.X / 2, size.Y / 2), tostring(role)
	Core.field(at, half, function()
		return high, if inside == "ground" then "path" else "deck"
	end)
	return Core.close(pen, parent, at)
end

-- Stone, rope and iron ------------------------------------------------------------------------

-- Steps that climb away from the front. Each is laid of two or three uneven blocks.
function Buildings.stairs(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Stairs", o, 300)
	local wide, rise, run, steps = o.width or 8, o.rise or 0.8, o.run or 1.6, o.steps or 10
	local ramp = o.ramp or tones(pen, "rock")
	for i = 0, steps - 1 do
		local x, pieces = -wide / 2, pen.random:NextInteger(2, 3)
		for n = 1, pieces do
			local w = if n == pieces then wide / 2 - x else wide / pieces * between(pen, 0.75, 1.2)
			local tall = if o.open then rise * 0.7 else rise * between(pen, 1.3, 1.9)
			local frame = at * CFrame.new(x + w / 2, (i + 1) * rise - tall / 2 + between(pen, -0.05, 0.05), (i + 0.5) * run + between(pen, -0.08, 0.08))
			block(pen, "solid", v3(w * 0.98, tall, run * 1.22), frame * loose(pen, 1), tint(pen, ramp, 0.55, 0.35), o.material or "rock")
			x += w
		end
		if not o.open then
			for side = -1, 1, 2 do -- cheeks that step up beside it
				local tall = rise * between(pen, 1.7, 2.6)
				block(pen, "solid", v3(1, tall, run * 1.05), at * CFrame.new(side * (wide / 2 + 0.4), (i + 1) * rise - tall / 2 + 0.5, (i + 0.5) * run), tint(pen, ramp, 0.35, 0.25), o.material or "rock")
			end
		end
	end
	if o.rail then
		for side = -1, 1, 2 do
			local x, high = side * (wide / 2 + (if o.open then -0.2 else 0.4)), 3.4
			for i = 0, steps, 3 do
				local foot = v3(x, i * rise, (i + 0.5) * run)
				Core.limb(pen, at, { foot, foot + v3(0, high, 0) }, 0.2, 0.16, o.rail, { loose = 2 })
			end
			Core.limb(pen, at, { v3(x, high, 0), v3(x, steps * rise + high, (steps + 0.5) * run) }, 0.18, 0.18, o.rail, { loose = 0 })
		end
	end
	return Core.close(pen, parent, at)
end

-- A rope bridge between two points of the world: planks of uneven length, ropes, ties, posts.
function Buildings.bridge(parent: Instance, from: Vector3, to: Vector3, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Bridge", o, 700)
	local wide, plank = o.width or 6, o.plank or 1.1
	local ramp, rope, post = o.ramp or tones(pen, "wood"), o.rope or tones(pen, "sand"), o.post or o.ramp or tones(pen, "wood")
	local way = to - from
	local long = way.Magnitude
	local sag = o.sag or long * 0.1
	local level = Vector3.new(way.X, 0, way.Z).Unit
	local side = level:Cross(Vector3.yAxis)
	local function deck(t: number): Vector3
		return from + way * t - v3(0, 4 * sag * t * (1 - t), 0)
	end
	local count = math.floor(long / plank)
	for i = 0, count - 1 do
		if not chance(pen, o.missing or 0.04) then
			local a, b = deck(i / count), deck((i + 1) / count)
			local x = (side + v3(0, between(pen, -0.03, 0.03), 0)).Unit
			local z = -(b - a).Unit
			local frame = CFrame.fromMatrix((a + b) / 2, x, z:Cross(x).Unit) * loose(pen, 2.4)
			local size = v3(wide * between(pen, 0.9, 1.12), between(pen, 0.26, 0.42), plank * between(pen, 0.72, 0.9))
			block(pen, "solid", size, frame * CFrame.new(between(pen, -0.25, 0.25), 0, 0), tint(pen, ramp, 0.6, 0.4), "plank")
		end
	end
	local pieces = math.max(8, math.floor(long / 2.6))
	for edge = -1, 1, 2 do
		local out = side * (edge * wide * 0.5)
		local low, top = {}, {}
		for i = 0, pieces do
			local t = i / pieces
			table.insert(low, deck(t) + out - v3(0, 0.25, 0))
			table.insert(top, deck(t) + out * 1.06 + v3(0, 3.1 + 0.9 * (2 * t - 1) ^ 2, 0))
		end
		Core.limb(pen, CFrame.identity, low, 0.16, 0.16, rope, { kind = "detail", loose = 1 })
		Core.limb(pen, CFrame.identity, top, 0.17, 0.17, rope, { kind = "detail", loose = 1 })
		for i = 1, pieces - 1 do
			Core.limb(pen, CFrame.identity, { low[i + 1], top[i + 1] }, 0.09, 0.09, rope, { kind = "detail", loose = 3 })
			if o.lanterns and i % 4 == 2 then
				local lamp = block(pen, "detail", v3(0.6, 0.8, 0.6), CFrame.new(top[i + 1] - v3(0, 0.8, 0)) * loose(pen, 8), o.lanterns, NEON)
				block(pen, "detail", v3(0.8, 0.2, 0.8), CFrame.new(top[i + 1] - v3(0, 0.3, 0)), post[1])
				if i % 8 == 2 then
					Core.lamp(lamp, o.lanterns, 14, 1.2)
				end
			end
		end
		for _, foot in { from, to } do
			local base = foot + out * 1.1
			Core.limb(pen, CFrame.identity, { base - v3(0, 2, 0), base + v3(0, 4.7, 0) }, 0.5, 0.42, post, { kind = "solid", loose = 3 })
			block(pen, "detail", v3(1.3, 0.35, 1.3), CFrame.new(base + v3(0, 4.7, 0)) * loose(pen, 8), tint(pen, post, 0.8))
			block(pen, "detail", v3(1.12, 0.5, 1.12), CFrame.new(base + v3(0, 3.7, 0)) * loose(pen, 5), tint(pen, rope, 0.5))
		end
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

-- A chain between two points of the world: links of four bars, every second one turned.
function Buildings.chain(parent: Instance, from: Vector3, to: Vector3, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Chain", o, 600)
	local size, ramp = o.size or 1.6, o.ramp or tones(pen, "metal")
	local sag = o.sag or (to - from).Magnitude * 0.12
	local line = {}
	for i = 0, 24 do
		local t = i / 24
		table.insert(line, from + (to - from) * t - v3(0, 4 * sag * t * (1 - t), 0))
	end
	local long, x, n = Core.lengthOf(line), 0, 0
	while x < long do
		local a, b = Core.walk(line, x), Core.walk(line, math.min(x + size * 1.4, long))
		if (b - a).Magnitude < 0.05 then
			break
		end
		local link = Core.along(a, b) * Core.turn(0, (n % 2) * 90 + between(pen, -12, 12), 0)
		local bar = size * 0.24
		for side = -1, 1, 2 do
			block(pen, "shape", v3(bar, size * 1.5, bar), link * CFrame.new(side * size * 0.38, 0, 0), tint(pen, ramp, 0.5, 0.4))
			block(pen, "detail", v3(size * 0.98, bar, bar * 1.05), link * CFrame.new(0, side * size * 0.72, 0), tint(pen, ramp, 0.7, 0.3))
		end
		x += size * 1.16
		n += 1
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

-- A dark cable that hangs through; with `bulbs` small lights along it.
function Buildings.cable(parent: Instance, from: Vector3, to: Vector3, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Cable", o, 120)
	local sag, line = o.sag or (to - from).Magnitude * 0.1, {}
	for i = 0, 14 do
		local t = i / 14
		table.insert(line, from + (to - from) * t - v3(0, 4 * sag * t * (1 - t), 0))
	end
	Core.limb(pen, CFrame.identity, line, o.thick or 0.1, o.thick or 0.1, o.ramp or tones(pen, "metal"), { kind = "detail", loose = 0 })
	if o.bulbs then
		for i = 2, #line - 1 do
			block(pen, "detail", v3(0.42, 0.55, 0.42), CFrame.new(line[i] - v3(0, 0.4, 0)) * loose(pen, 12), tint(pen, o.bulbs, 0.5, 0.5), NEON)
		end
	end
	return Core.close(pen, parent, CFrame.new((from + to) / 2))
end

-- A fluted column of drums; `broken` (0 to 1) takes off its top and leaves the pieces beside it.
function Buildings.column(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Column", o, 260)
	local high, wide, broken = o.height or 20, o.width or 3.4, o.broken or 0
	local ramp = o.ramp or tones(pen, "wall2")
	for n, size in { 1.7, 1.42, 1.2 } do
		block(pen, "solid", v3(wide * size, 0.7, wide * size), at * CFrame.new(0, n * 0.66 - 0.35, 0) * loose(pen, 1), tint(pen, ramp, 0.4, 0.25), o.material or "wall2")
	end
	local function drum(frame: CFrame, tall: number)
		local r = wide * 0.5
		block(pen, "solid", v3(r * 1.62, tall, r * 1.62), frame, tint(pen, ramp, 0.3, 0.12), o.material or "wall2")
		block(pen, "shape", v3(r * 1.62, tall * 0.99, r * 1.62), frame * Core.turn(0, 45, 0), tint(pen, ramp, 0.35, 0.12), o.material or "wall2")
		for i = 0, 7 do -- flutes
			local rib = frame * Core.turn(0, i * 45 + 22.5, 0) * CFrame.new(0, between(pen, -0.06, 0.06), -r * 0.86)
			block(pen, "shape", v3(r * 0.38, tall * between(pen, 0.94, 1), r * 0.3), rib, tint(pen, ramp, 0.7, 0.25), o.material or "wall2")
		end
	end
	local y, stop = 2, high * (1 - broken * 0.7)
	while y < stop do
		local tall = math.min(between(pen, 2.4, 4.4), stop - y + 0.4)
		drum(at * CFrame.new(between(pen, -0.14, 0.14), y + tall / 2, between(pen, -0.14, 0.14)) * Core.turn(between(pen, -1, 1), between(pen, 0, 12), between(pen, -1, 1)), tall)
		y += tall
	end
	if broken == 0 then
		for n, size in { 1.15, 1.4, 1.72 } do
			block(pen, "solid", v3(wide * size, 0.75, wide * size), at * CFrame.new(0, y + n * 0.7 - 0.35, 0) * loose(pen, 0.8), tint(pen, ramp, 0.55, 0.3), o.material or "wall2")
		end
	else
		for i = 1, 3 do -- a jagged end
			block(pen, "shape", v3(wide * 0.4, between(pen, 0.8, 2.2), wide * 0.4), at * CFrame.new(math.cos(i * 2.1) * wide * 0.24, y + 0.2, math.sin(i * 2.1) * wide * 0.24) * loose(pen, 7), tint(pen, ramp, 0.6, 0.3), o.material or "wall2")
		end
		local round = between(pen, 0, 360)
		drum(at * Core.turn(0, round, 0) * CFrame.new(0, wide * 0.42, -wide * 1.9) * Core.turn(6, 30, 90), wide * 1.1)
		for _ = 1, 8 do
			local s = wide * between(pen, 0.12, 0.34)
			block(pen, "detail", v3(s, s * 0.8, s), at * Core.turn(0, between(pen, 0, 360), 0) * CFrame.new(0, s * 0.3, -wide * between(pen, 1, 2.2)) * Core.anyTurn(pen), tint(pen, ramp, 0.5, 0.4), o.material or "wall2")
		end
	end
	if o.moss then
		for _ = 1, 9 do
			local rise = between(pen, 0, 1) ^ 2 * stop
			local spot = at * Core.turn(0, between(pen, 0, 360), 0) * CFrame.new(0, 1 + rise, -wide * 0.54)
			block(pen, "detail", v3(wide * between(pen, 0.2, 0.5), between(pen, 0.5, 2.2), 0.25), spot, tint(pen, o.moss, 0.5, 0.4))
		end
	end
	return Core.close(pen, parent, at)
end

-- An arch: two piers of courses, wedge stones around a half circle, a keystone, a stepped top.
function Buildings.arch(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Arch", o, 360)
	local span, high, deep, thick = o.span or 12, o.height or 18, o.depth or 4, o.thick or 3
	local ramp, missing = o.ramp or tones(pen, "wall2"), o.missing or 0
	local radius = span / 2
	local spring = math.max(high - radius - thick, 2)
	for side = -1, 1, 2 do
		local y = -0.4
		while y < spring do
			local tall = math.min(between(pen, 1.2, 2.2), spring - y + 0.05)
			local wide = thick * (if y < 1 then 1.35 else between(pen, 0.96, 1.1))
			local split = between(pen, 0.35, 0.65)
			local mid = at * CFrame.new(side * (radius + thick / 2), y + tall / 2, 0) * loose(pen, 1)
			block(pen, "solid", v3(wide, tall * 0.97, deep * split), mid * CFrame.new(0, 0, -deep * (1 - split) / 2), tint(pen, ramp, 0.5, 0.35), o.material or "wall2")
			block(pen, "solid", v3(wide * between(pen, 0.94, 1.06), tall * 0.97, deep * (1 - split)), mid * CFrame.new(0, 0, deep * split / 2), tint(pen, ramp, 0.5, 0.35), o.material or "wall2")
			y += tall
		end
		block(pen, "solid", v3(thick * 1.4, 0.8, deep * 1.22), at * CFrame.new(side * (radius + thick / 2), spring + 0.1, 0), tint(pen, ramp, 0.8), o.material or "wall2")
	end
	local stones = math.max(9, math.floor(radius * 1.6))
	stones += 1 - stones % 2
	for i = 0, stones - 1 do
		local key = i == (stones - 1) / 2
		if key or not chance(pen, missing) then
			local turn = (i + 0.5) / stones * 180 - 90
			local wedge = at * CFrame.new(0, spring, 0) * Core.turn(0, 0, turn) * CFrame.new(0, radius + thick / 2, 0) * loose(pen, 1)
			local size = v3((radius + thick * 0.7) * math.pi / stones * 1.02, thick * (if key then 1.3 else between(pen, 0.94, 1.08)), deep * (if key then 1.16 else between(pen, 0.96, 1.08)))
			block(pen, "solid", size, wedge, tint(pen, ramp, 0.55, 0.35), o.material or "wall2")
		end
	end
	local x = -radius - thick
	while x < radius + thick - 0.2 do -- a cornice, gone where the arch has lost its stones
		local w = math.min(between(pen, 1.6, 3.4), radius + thick - x)
		if not chance(pen, missing * 1.6) then
			block(pen, "solid", v3(w * 0.98, between(pen, 0.9, 1.5), deep * 1.2), at * CFrame.new(x + w / 2, high + 0.5, 0) * loose(pen, 1), tint(pen, ramp, 0.75, 0.25), o.material or "wall2")
			for face = -1, 1, 2 do -- the stones between the round and the straight
				local far = math.abs(x + w / 2)
				local low = if far < radius + thick then math.sqrt((radius + thick) ^ 2 - far * far) + spring else spring
				if high - low > 0.6 then
					block(pen, "shape", v3(w * 0.96, high - low + 0.4, deep * 0.44), at * CFrame.new(x + w / 2, (high + low) / 2, face * deep * 0.2), tint(pen, ramp, 0.4, 0.3), o.material or "wall2")
				end
			end
		end
		x += w
	end
	if o.moss then
		for _ = 1, 16 do
			local spot = at * CFrame.new(between(pen, -1, 1) * (radius + thick), high + 1.1, between(pen, -0.5, 0.5) * deep)
			block(pen, "detail", v3(between(pen, 0.8, 2.4), 0.35, between(pen, 0.8, 1.8)), spot * loose(pen, 5), tint(pen, o.moss, 0.7, 0.3))
			local drop = between(pen, 0.8, 3)
			block(pen, "detail", v3(between(pen, 0.4, 1), drop, 0.25), spot * CFrame.new(0, -drop * 0.4, 0) + at.LookVector * deep * 0.3, tint(pen, o.moss, 0.45, 0.35))
		end
	end
	return Core.close(pen, parent, at)
end

-- A wall of stones in running bond whose top is broken off in a wave; `window` puts gaps in it.
function Buildings.wall(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Wall", o, 500)
	local long, high, thick, broken = o.length or 24, o.height or 10, o.thick or 2, o.broken or 0.5
	local course = math.max(o.course or 1.5, math.sqrt(long * high / pen.budget / 1.8))
	local ramp, seed = o.ramp or tones(pen, "wall2"), o.seed or 1
	local y, row = 0, 0
	while y < high do
		local x = -long / 2 - (row % 2) * course * 0.8
		while x < long / 2 do
			local w = course * between(pen, 1.3, 2.4)
			local mid = x + w / 2
			local top = high * (1 - broken * (0.45 + 0.6 * wave(mid / (long * 0.3), 0.4, seed)))
			local gap = o.window and math.abs((mid / o.window) % 1 - 0.5) < 0.17 and y > high * 0.3 and y < high * 0.66
			if y < top and not gap and math.abs(mid) < long / 2 + 0.3 then
				local frame = at * CFrame.new(mid, y + course / 2, between(pen, -0.12, 0.12)) * loose(pen, 1.2)
				block(pen, "solid", v3(w * 0.97, course * 0.97, thick * between(pen, 0.92, 1.14)), frame, tint(pen, ramp, 0.5, 0.38), o.material or "wall2")
				if o.moss and y + course >= top and chance(pen, 0.75) then
					block(pen, "detail", v3(w * 0.9, 0.35, thick * 1.12), frame * CFrame.new(0, course / 2 + 0.1, 0), tint(pen, o.moss, 0.7, 0.3))
				end
			end
			x += w
		end
		y += course
		row += 1
	end
	for _ = 1, math.floor(long * 0.5 * broken) do
		local s = course * between(pen, 0.4, 1)
		block(pen, "shape", v3(s * 1.5, s, s), at * CFrame.new(between(pen, -0.5, 0.5) * long, s * 0.3, -thick * between(pen, 0.8, 2.6)) * loose(pen, 40), tint(pen, ramp, 0.4, 0.35), o.material or "wall2")
	end
	return Core.close(pen, parent, at)
end

-- A gravestone, leaning, with a mound and moss.
function Buildings.grave(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Grave", o, 40)
	local s, ramp = o.size or 4, o.ramp or tones(pen, "rock")
	block(pen, "solid", v3(s * 0.95, s * 0.6, s * 0.5), at * CFrame.new(0, -s * 0.17, 0) * loose(pen, 3), tint(pen, ramp, 0.3))
	local stone = at * CFrame.new(0, s * 0.1, 0) * Core.turn(between(pen, -9, 6), between(pen, -6, 6), between(pen, -8, 8))
	if o.cross then
		block(pen, "solid", v3(s * 0.2, s * 1.2, s * 0.18), stone * CFrame.new(0, s * 0.6, 0), tint(pen, ramp, 0.6))
		block(pen, "shape", v3(s * 0.76, s * 0.2, s * 0.17), stone * CFrame.new(0, s * 0.82, 0), tint(pen, ramp, 0.7))
	else
		block(pen, "solid", v3(s * 0.7, s * 0.78, s * 0.2), stone * CFrame.new(0, s * 0.39, 0), tint(pen, ramp, 0.55))
		block(pen, "shape", v3(s * 0.52, s * 0.14, s * 0.2), stone * CFrame.new(0, s * 0.84, 0), tint(pen, ramp, 0.65))
		block(pen, "shape", v3(s * 0.3, s * 0.1, s * 0.19), stone * CFrame.new(0, s * 0.94, 0), tint(pen, ramp, 0.75))
		for n = 1, 3 do -- worn lines of writing
			block(pen, "detail", v3(s * between(pen, 0.24, 0.42), s * 0.045, 0.1), stone * CFrame.new(0, s * (0.74 - n * 0.13), -s * 0.1), ramp[1])
		end
	end
	for _ = 1, 6 do
		block(pen, "detail", v3(between(pen, 0.2, 0.5) * s, s * 0.07, between(pen, 0.2, 0.4) * s), at * CFrame.new(between(pen, -0.4, 0.4) * s, s * 0.06, -s * between(pen, 0.2, 0.9)) * loose(pen, 12), tint(pen, o.moss or tones(pen, "soil"), 0.5, 0.4))
	end
	return Core.close(pen, parent, at)
end

-- A window: a glowing pane, frame, bars and a sill. The frame's -Z looks out.
local function slot(pen: Pen, at: CFrame, wide: number, high: number, frame: Ramp, glow: Color3, shutters: Ramp?)
	block(pen, "detail", v3(wide, high, 0.16), at, glow, NEON)
	for side = -1, 1, 2 do
		block(pen, "detail", v3(0.3, high + 0.5, 0.42), at * CFrame.new(side * wide / 2, 0, -0.06), tint(pen, frame, 0.6))
		block(pen, "detail", v3(wide + 0.5, 0.3, 0.42), at * CFrame.new(0, side * high / 2, -0.06), tint(pen, frame, 0.6))
		if shutters then
			local leafOf = at * CFrame.new(side * (wide * 0.5 + wide * 0.3), 0, -0.16) * Core.turn(0, side * 14, 0)
			block(pen, "detail", v3(wide * 0.46, high * 1.04, 0.2), leafOf, tint(pen, shutters, 0.4))
			for n = -1, 1 do
				block(pen, "detail", v3(wide * 0.36, high * 0.2, 0.26), leafOf * CFrame.new(0, n * high * 0.3, -0.02), tint(pen, shutters, 0.8))
			end
		end
	end
	block(pen, "detail", v3(0.16, high, 0.26), at * CFrame.new(0, 0, -0.06), tint(pen, frame, 0.8))
	block(pen, "detail", v3(wide, 0.16, 0.26), at * CFrame.new(0, high * 0.08, -0.06), tint(pen, frame, 0.8))
	block(pen, "detail", v3(wide + 1, 0.26, 0.8), at * CFrame.new(0, -high / 2 - 0.2, -0.24), tint(pen, frame, 0.9))
end

-- A tower of stone courses with a slight taper, slit windows, a head on corbels, a stepped roof.
function Buildings.tower(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Tower", o, 1100)
	local high, radius, sides = o.height or 36, o.radius or 7, o.sides or 12
	local ramp, timber, glow = o.ramp or tones(pen, "wall2"), o.timber or tones(pen, "wood"), o.glow or tones(pen, "glow")[4]
	local roof = o.roof or tones(pen, "roof")
	local ruined, seed = o.ruined or 0, o.seed or 1
	local course = math.max(o.course or 1.9, high * sides / (pen.budget * 0.55))
	local function ring(y: number, r: number, tall: number, tone: number, shift: number, skip: boolean?)
		for i = 0, sides - 1 do
			local turn = (i + shift) / sides * 360
			local gone = skip and y > high * (1 - ruined * (0.5 + 0.6 * wave(i / sides * 4, 0.4, seed)))
			if not gone then
				local w = 2 * r * math.tan(math.pi / sides)
				local frame = at * Core.turn(0, turn, 0) * CFrame.new(0, y + tall / 2, -r + 0.8 + between(pen, -0.14, 0.14)) * loose(pen, 1.4)
				block(pen, "solid", v3(w * between(pen, 1, 1.12), tall * 0.97, 2.2), frame, tint(pen, ramp, tone, 0.3), "wall2")
			end
		end
	end
	block(pen, "solid", v3(radius * 1.25, high * (1 - ruined * 0.8), radius * 1.25), at * CFrame.new(0, high * (1 - ruined * 0.8) / 2, 0), ramp[1])
	local y, row = -0.5, 0
	while y < high do
		local t = y / high
		ring(y, radius * (1.16 - 0.18 * t + (if row < 2 then 0.1 else 0)), course, 0.32 + 0.3 * t, (row % 2) * 0.5, true)
		y += course
		row += 1
	end
	for i = 0, 5 do -- windows that climb with the stairs inside
		local up = high * (0.16 + i * 0.14)
		if up < high * (1 - ruined) - 3 then
			local slit = at * Core.turn(0, i * 74 - 20, 0) * CFrame.new(0, up, -radius * (1.17 - 0.18 * up / high) - 0.35)
			slot(pen, slit, 1.1, 2.9, ramp, glow, nil)
		end
	end
	if ruined == 0 then
		for i = 0, sides - 1 do -- corbels
			block(pen, "shape", v3(1, 1.6, 2), at * Core.turn(0, i / sides * 360, 0) * CFrame.new(0, high - 1, -radius * 1.12) * Core.turn(-18, 0, 0), tint(pen, ramp, 0.3))
		end
		ring(high, radius * 1.3, 1.1, 0.75, 0)
		ring(high + 1, radius * 1.24, 3, 0.5, 0.5)
		for i = 0, sides - 1, 2 do
			slot(pen, at * Core.turn(0, (i + 0.5) / sides * 360, 0) * CFrame.new(0, high + 2.6, -radius * 1.24 - 0.4), 1.5, 2, timber, glow, nil)
		end
		local rows, tall = 11, radius * 2.7
		for i = 0, rows - 1 do
			local t = i / rows
			local r = radius * 1.72 * (1 - t) ^ 1.12 + 0.25
			local boards = math.max(5, math.floor(sides * 1.5 * (1 - t * 0.6)))
			for k = 0, boards - 1 do
				local w = 2 * r * math.tan(math.pi / boards) * between(pen, 1, 1.2)
				local lie = at * Core.turn(0, (k + (i % 2) * 0.5) / boards * 360, 0) * CFrame.new(0, high + 3.6 + t * tall, -r + 0.7) * Core.turn(-(48 + 14 * t), 0, between(pen, -3, 3))
				block(pen, "shape", v3(w, 0.4, tall / rows * 1.62), lie * CFrame.new(0, between(pen, 0, 0.16), 0), tint(pen, roof, 0.25 + 0.6 * t, 0.3))
			end
		end
		Core.limb(pen, at, { v3(0, high + 3 + tall * 0.9, 0), v3(0, high + tall * 1.32, 0) }, 0.3, 0.1, timber)
	end
	if o.banner then
		for n = 0, 4 do
			block(pen, "detail", v3(3 - n * 0.2, high * 0.07, 0.2), at * CFrame.new(0, high * (0.86 - n * 0.066), -radius * 1.12 - 0.7) * Core.turn(between(pen, -4, 4), 0, 0), tint(pen, o.banner, 0.7 - n * 0.12, 0.1))
		end
	end
	if o.moss then
		for _ = 1, 40 do
			local up = between(pen, 0, 1) ^ 2.4 * high * 0.7
			local spot = at * Core.turn(0, between(pen, 0, 360), 0) * CFrame.new(0, up, -radius * (1.17 - 0.18 * up / high) - 0.25)
			block(pen, "detail", v3(between(pen, 0.7, 2.2), between(pen, 0.7, 3), 0.4), spot * loose(pen, 4), tint(pen, o.moss, 0.5, 0.4))
		end
	end
	return Core.close(pen, parent, at)
end

-- A neon sign: a dark board, a glowing frame and glyphs of bars. `text` writes real letters
-- on it with a SurfaceGui instead of the glyphs.
function Buildings.neonSign(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Sign", o, 90)
	local wide, high = o.width or 8, o.height or 3
	local colour, second = o.colour or tones(pen, "glow")[3], o.second or tones(pen, "glow2")[3]
	local board = block(pen, "shape", v3(wide, high, 0.6), at, tones(pen, "dark")[1])
	block(pen, "detail", v3(wide * 0.94, high * 0.94, 0.7), at, tones(pen, "dark")[3])
	for side = -1, 1, 2 do
		block(pen, "detail", v3(wide * 0.98, 0.16, 0.2), at * CFrame.new(0, side * high * 0.45, -0.42), colour, NEON)
		block(pen, "detail", v3(0.16, high * 0.9, 0.2), at * CFrame.new(side * wide * 0.485, 0, -0.42), colour, NEON)
	end
	if o.text and board then
		local gui = Instance.new("SurfaceGui")
		gui.Face = Enum.NormalId.Front
		gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
		gui.PixelsPerStud = 40
		gui.LightInfluence = 0
		local label = Instance.new("TextLabel")
		label.Size = UDim2.fromScale(1, 1)
		label.BackgroundTransparency = 1
		label.TextColor3 = second
		label.TextScaled = true
		label.Text = o.text
		label.Parent = gui
		gui.Parent = board
	else
		local along, across = if o.upright then high else wide, if o.upright then wide else high
		local cell = across * 0.62
		local count = math.max(1, math.floor(along * 0.86 / (cell * 1.12)))
		for i = 0, count - 1 do
			local off = (i - (count - 1) / 2) * cell * 1.12
			local mid = at * (if o.upright then CFrame.new(0, -off, -0.44) else CFrame.new(-off, 0, -0.44))
			local bar = cell * 0.13
			for line = -1, 1 do -- a made-up letter: some of three bars across and three upright
				if line == 0 or chance(pen, 0.66) then
					block(pen, "detail", v3(cell * between(pen, 0.55, 0.86), bar, 0.18), mid * CFrame.new(0, line * cell * 0.36, 0), second, NEON)
				end
				if chance(pen, 0.62) then
					block(pen, "detail", v3(bar, cell * between(pen, 0.4, 0.86), 0.18), mid * CFrame.new(line * cell * 0.34, 0, 0), second, NEON)
				end
			end
		end
	end
	if o.light ~= 0 then
		local lamp = block(pen, "detail", v3(0.2, 0.2, 0.2), at * CFrame.new(0, 0, -0.9), colour, NEON)
		Core.lamp(lamp, colour, o.light or 18, 1.7)
	end
	return Core.close(pen, parent, at)
end

-- A city block: stepped mass, floors with ledges, window bands, fins, pipes, machines, signs.
function Buildings.highrise(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Highrise", o, 700)
	local size = o.size or v3(18, 44, 18)
	local ramp = o.ramp or tones(pen, "wall2")
	local windows = o.windows or Core.palette({ tones(pen, "glow")[2], tones(pen, "glow")[5], tones(pen, "glow2")[4] }, 5)
	local trim, lit = o.trim or tones(pen, "glow2")[4], o.lit or 0.4
	local steps = o.setbacks or 2
	local storey = 4.4
	local faces = size.Y / storey * (size.X + size.Z) * 2 / 3.2
	local bay = 3.2 * math.max(1, faces * 1.7 / pen.budget)
	local y = 0
	for step = 0, steps do
		local share = 1 - step * 0.17
		local w, d = size.X * share, size.Z * share
		local tall = math.floor(size.Y / (steps + 1) * (if step == 0 then 1.25 else 0.87) / storey) * storey
		block(pen, "solid", v3(w, tall, d), at * CFrame.new(0, y + tall / 2, 0), tint(pen, ramp, 0.2, 0.1))
		for floor = 0, tall / storey - 1 do
			local base = y + floor * storey
			local ground = step == 0 and floor == 0
			block(pen, "shape", v3(w + between(pen, 0.5, 1.1), 0.5, d + between(pen, 0.5, 1.1)), at * CFrame.new(0, base + storey, 0), tint(pen, ramp, 0.6, 0.3))
			for side = 0, 3 do
				local long, off = if side % 2 == 0 then w else d, if side % 2 == 0 then d / 2 else w / 2
				local face = at * Core.turn(0, side * 90, 0) * CFrame.new(0, base, -off)
				local bays = math.max(2, math.floor(long / bay))
				local dark = chance(pen, 0.18)
				for i = 1, bays do
					local mid = ((i - 0.5) / bays - 0.5) * long
					local on = not dark and chance(pen, lit)
					if ground and o.shop then
						local pane = v3(long / bays * 0.86, storey * 0.74, 0.3)
						block(pen, "detail", pane, face * CFrame.new(mid, storey * 0.45, -0.1), if side == 0 or on then o.shop:Lerp(Color3.new(1, 1, 1), between(pen, 0, 0.35)) else ramp[1], if side == 0 or on then NEON else nil)
						block(pen, "detail", v3(0.34, storey, 0.7), face * CFrame.new(mid - long / bays / 2, storey / 2, -0.2), tint(pen, ramp, 0.4))
						block(pen, "detail", v3(long / bays * 0.84, 0.2, 0.44), face * CFrame.new(mid, storey * between(pen, 0.22, 0.6), -0.14), ramp[1])
					else
						local pane = v3(long / bays * between(pen, 0.52, 0.78), storey * 0.48, 0.3)
						block(pen, "detail", pane, face * CFrame.new(mid, storey * 0.5, -0.08), if on then tint(pen, windows, 0.4, 0.5) else tint(pen, ramp, 0.05, 0.05), if on then NEON else nil)
						block(pen, "detail", v3(pane.X + 0.5, 0.24, 0.55), face * CFrame.new(mid, storey * 0.24, -0.15), tint(pen, ramp, 0.7, 0.2))
					end
				end
				if side ~= 2 then
					for i = 0, 1 do -- machines and pipes
						if not ground and chance(pen, 0.3) then
							local box = face * CFrame.new(between(pen, -0.42, 0.42) * long, storey * 0.2, -0.8)
							block(pen, "detail", v3(1.7, 1.2, 1.1), box, tint(pen, ramp, 0.85, 0.15))
							block(pen, "detail", v3(1.1, 0.8, 0.2), box * CFrame.new(0.1, 0, -0.52), ramp[1 + i])
						end
					end
				end
			end
		end
		for corner = 0, 3 do -- fins up the corners, one of them a line of light
			local a = at * Core.turn(0, corner * 90, 0)
			local cw, cd = if corner % 2 == 0 then w else d, if corner % 2 == 0 then d else w
			block(pen, "shape", v3(1, tall + between(pen, 0.6, 2), 1), a * CFrame.new(cw / 2, y + tall / 2, -cd / 2), tint(pen, ramp, 0.5, 0.3))
			if corner < 2 then
				block(pen, "detail", v3(0.24, tall * between(pen, 0.6, 0.95), 0.24), a * CFrame.new(cw / 2 + 0.35, y + tall * 0.5, -cd / 2 - 0.45), trim, NEON)
			end
			local pipe = cw * between(pen, -0.36, 0.36)
			block(pen, "detail", v3(0.4, tall, 0.4), a * CFrame.new(pipe, y + tall / 2, -cd / 2 - 0.4), tint(pen, ramp, 0.75, 0.2))
		end
		block(pen, "detail", v3(w + 0.9, 0.2, d + 0.9), at * CFrame.new(0, y + tall + 0.35, 0), trim, NEON)
		y += tall
	end
	local top = size.X * (1 - steps * 0.17)
	for _ = 1, 7 do -- what stands on the roof
		local s = v3(between(pen, 1.2, 4), between(pen, 1, 3.4), between(pen, 1.2, 4))
		block(pen, "shape", s, at * CFrame.new(between(pen, -0.3, 0.3) * top, y + s.Y / 2, between(pen, -0.3, 0.3) * top), tint(pen, ramp, 0.6, 0.35))
	end
	Core.limb(pen, at, { v3(top * 0.2, y, 0), v3(top * 0.2, y + size.Y * 0.2, 0) }, 0.3, 0.08, ramp)
	block(pen, "detail", v3(0.5, 0.5, 0.5), at * CFrame.new(top * 0.2, y + size.Y * 0.2, 0), tones(pen, "glow")[1], NEON)
	local signs: { Color3 } = o.signs or {}
	for i, colour in signs do
		local second = signs[i % #signs + 1]
		local seed = (o.seed or 1) * 10 + i
		if i % 2 == 1 then -- upright, out from the wall, to be read from both sides
			local x, up = size.X * (if i % 4 == 1 then 0.36 else -0.36), size.Y * (0.24 + 0.09 * i)
			for _, level in { up - size.Y * 0.09, up + size.Y * 0.09 } do -- brackets
				block(pen, "shape", v3(0.24, 0.4, 2.4), at * CFrame.new(x, level, -size.Z / 2 - 1), ramp[#ramp])
			end
			for face = -1, 1, 2 do
				local place = at * CFrame.new(x - face * 0.31, up, -size.Z / 2 - 1.9) * Core.turn(0, face * 90, 0)
				Buildings.neonSign(pen.model, place, { width = 3, height = size.Y * 0.26, upright = true, colour = colour, second = second, seed = seed, light = if face == 1 then 18 else 0 })
			end
		else
			local place = at * CFrame.new(0, storey * (1.4 + i * 0.9), -size.Z / 2 - 0.9)
			Buildings.neonSign(pen.model, place, { width = size.X * 0.66, height = 3, colour = colour, second = second, seed = seed })
		end
	end
	return Core.close(pen, parent, at)
end

-- A wooden ship that lies broken: ribs, planks with holes, decks, masts, torn sails.
-- It lies along Z with the bow at -Z.
function Buildings.wreck(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Wreck", o, 900)
	local long, broken, seed = o.length or 40, o.broken or 0.35, o.seed or 1
	local ramp = o.ramp or tones(pen, "wood")
	local wide, deep = long * 0.14, long * 0.17
	local function half(t: number): number -- the outline seen from above: sharp bow, broad stern
		return wide * math.clamp((t * 2.1) ^ 0.7, 0.05, 1) * (1 - 0.22 * math.max(0, t - 0.7) / 0.3)
	end
	local function rail(t: number): number
		return deep * (0.85 + 0.55 * (2 * t - 0.95) ^ 2)
	end
	local ribs = 13
	for i = 0, ribs do
		local t = 0.04 + 0.92 * i / ribs
		for side = -1, 1, 2 do
			local w, h, z = half(t), rail(t), (t - 0.5) * long
			local line = Core.curve({ v3(0, 0, z), v3(side * w * 0.72, h * 0.16, z), v3(side * w, h * 0.6, z), v3(side * w * 0.96, h * (if chance(pen, broken) then between(pen, 0.62, 0.9) else 1.14), z) }, 6)
			Core.limb(pen, at, line, long * 0.011, long * 0.008, ramp, { dark = 0.05, light = 0.4, loose = 2 })
		end
	end
	Core.limb(pen, at, Core.curve({ v3(0, rail(0) * 1.25, -long * 0.515), v3(0, deep * 0.5, -long * 0.485), v3(0, -0.2, -long * 0.42), v3(0, -0.4, long * 0.48), v3(0, deep * 0.8, long * 0.51) }, 16), long * 0.014, long * 0.014, ramp, { kind = "solid", dark = 0.05, light = 0.2, loose = 1 })
	local strakes, pieces = 8, 14
	for side = -1, 1, 2 do
		for s = 0, strakes - 1 do
			for i = 0, pieces - 1 do
				local t = 0.02 + 0.96 * (i + 0.5) / pieces
				local hole = wave(t * 5 + side * 9, s * 0.42, seed) > 1 - broken * 1.5
				if not hole then
					local function skin(at_t: number, up: number): Vector3
						local round = up * math.pi * 0.5
						return v3(side * half(at_t) * math.sin(round) ^ 0.62, rail(at_t) * (1 - math.cos(round)) ^ 0.9, (at_t - 0.5) * long)
					end
					local up = (s + 0.6) / strakes
					local a, b = skin(t - 0.52 / pieces, up), skin(t + 0.52 / pieces, up)
					local higher = skin(t, math.min(up + 0.06, 1)) - skin(t, up - 0.06)
					local z = (b - a).Unit
					local x = higher:Cross(z).Unit
					local frame = at * CFrame.fromMatrix((a + b) / 2, x, z:Cross(x)) * loose(pen, 2)
					block(pen, "solid", v3(0.45, higher.Magnitude * between(pen, 0.95, 1.12), (b - a).Magnitude * between(pen, 0.98, 1.12)), frame, tint(pen, ramp, 0.3 + 0.35 * up, 0.3), "plank")
				end
			end
		end
	end
	for i = 0, 22 do -- deck
		local t = 0.16 + 0.8 * i / 22
		if not chance(pen, broken * 0.8) then
			local w = half(t) * 1.86
			block(pen, "solid", v3(w * between(pen, 0.7, 1), 0.4, long * 0.032), at * CFrame.new(between(pen, -0.1, 0.1) * w, rail(t) * 0.82, (t - 0.5) * long) * loose(pen, 2), tint(pen, ramp, 0.65, 0.3), "plank")
		end
	end
	local stern = at * CFrame.new(0, rail(1) * 0.95, long * 0.41)
	block(pen, "solid", v3(wide * 1.6, deep * 0.6, long * 0.15), stern, tint(pen, ramp, 0.3))
	for n = -1, 1 do
		slot(pen, stern * Core.turn(0, 180, 0) * CFrame.new(n * wide * 0.48, 0, -long * 0.08), wide * 0.26, deep * 0.3, ramp, o.glow or tones(pen, "glow")[3], nil)
	end
	for i, mast in { { 0.32, 0.72, 8 }, { 0.62, 0.95, -5 } } do
		local foot = at * CFrame.new(0, deep * 0.3, (mast[1] - 0.5) * long) * Core.turn(mast[3], 0, mast[3] * 1.4)
		local tall = long * mast[2] * 0.62
		Core.limb(pen, foot, { v3(0, 0, 0), v3(0, tall * 0.5, 0), v3(0, tall, 0) }, long * 0.014, long * 0.008, ramp, { kind = "solid", loose = 1, round = true })
		for yard = 1, 2 do
			local y, w = tall * (0.45 + yard * 0.22), wide * (2.5 - yard * 0.6)
			Core.limb(pen, foot, { v3(-w / 2, y - 0.4, -0.5), v3(w / 2, y + 0.4, -0.5) }, 0.3, 0.24, ramp, { loose = 1 })
			for n = 0, 6 do -- rags of the sail, each with its own length
				local rag = tall * 0.2 * between(pen, 0.15, 1.1) * (if chance(pen, 0.2) then 0 else 1)
				if rag > 0.5 then
					block(pen, "detail", v3(w / 7.4, rag, 0.14), foot * CFrame.new((n / 6 - 0.5) * w * 0.9, y - rag / 2, -0.7) * Core.turn(between(pen, -16, 4), 0, between(pen, -4, 4)), tint(pen, o.sail or tones(pen, "sand"), 0.55, 0.4))
				end
			end
		end
		if i == 2 then
			block(pen, "shape", v3(wide * 0.6, 0.5, wide * 0.6), foot * CFrame.new(0, tall * 0.8, 0), tint(pen, ramp, 0.5))
		end
	end
	return Core.close(pen, parent, at)
end

return Buildings
