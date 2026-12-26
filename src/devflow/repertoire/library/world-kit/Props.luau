--!strict
-- Props: what people put into a place, from crates and lamps to gates, machines, portals, egg
-- stands and spawn plazas. Shapes and edges come from the style, tints from its roles.
-- The front of a piece looks along the LookVector (-Z) of its frame; its foot is the frame.

local Core = require(script.Parent.Core)
local Nature = require(script.Parent.Nature)

type Pen = Core.Pen
type Options = Core.Options

local block, shape, tint, between = Core.block, Core.shape, Core.tint, Core.between
local tones, loose, turn, body, prism = Core.ramp, Core.loose, Core.turn, Core.body, Core.prism
local v3 = Vector3.new
local LIE = turn(0, 0, 90)

local Props = {}

type Make = (Pen, CFrame, number, Options) -> ()
local props: { [string]: Make } = {}

-- Goods ------------------------------------------------------------------------------------

-- A box in a frame of beams, one brace on each side.
function props.crate(pen, at, s)
	local put = Core.put(pen, at)
	put("plank", v3(s, s, s) * 0.92, v3(0, s / 2, 0), 0.35, nil, "solid")
	local w = s * 0.15
	for i = 0, 3 do
		local side = at * CFrame.Angles(0, i * math.pi / 2, 0)
		block(pen, "shape", v3(w, s, w), side * CFrame.new(s / 2 - w / 2, s / 2, s / 2 - w / 2), tint(pen, tones(pen, "wood"), 0.55), "wood")
		for y = 0, 1 do
			block(pen, "detail", v3(s - 2 * w, w, w), side * CFrame.new(0, w / 2 + y * (s - w), -s / 2 + w / 2), tint(pen, tones(pen, "wood"), 0.4 + y * 0.35), "wood")
		end
		block(pen, "detail", v3(w * 0.9, s * 1.02, w * 0.6), side * CFrame.new(0, s / 2, -s * 0.47) * turn(0, 0, if i % 2 == 0 then 42 else -42), tint(pen, tones(pen, "wood"), 0.65), "wood")
	end
end

function props.barrel(pen, at, s)
	local w = s * 0.72
	for i, ring in { { 0.86, 0.16, 0.36 }, { 1, 0.5, 0.52 }, { 0.86, 0.84, 0.68 } } do
		prism(pen, if i == 2 then "solid" else "shape", 8, w * ring[1], s * 0.36, at * CFrame.new(0, s * ring[2], 0), "wood", ring[3])
	end
	for y = 0, 1 do
		prism(pen, "detail", 8, w * 1.03, s * 0.08, at * CFrame.new(0, s * (0.3 + 0.4 * y), 0), "metal", 0.4 + y * 0.2)
	end
	prism(pen, "detail", 8, w * 0.7, 0.14, at * CFrame.new(0, s * 1.02, 0), "plank", 0.6)
end

function props.sack(pen, at, s)
	body(pen, "shape", v3(s * 0.8, s * 0.7, s * 0.6), at * CFrame.new(0, s * 0.34, 0) * loose(pen, 6), "bone", 0.4, s * 0.2)
	block(pen, "detail", v3(s * 0.3, s * 0.2, s * 0.28), at * CFrame.new(0, s * 0.74, 0) * loose(pen, 12), tint(pen, tones(pen, "bone"), 0.7), "bone")
	block(pen, "detail", v3(s * 0.36, s * 0.07, s * 0.34), at * CFrame.new(0, s * 0.66, 0), tint(pen, tones(pen, "cloth"), 0.5), "cloth")
end

function props.chest(pen, at, s)
	local put = Core.put(pen, at)
	put("wood", v3(s, s * 0.5, s * 0.62), v3(0, s * 0.25, 0), 0.4, nil, "solid")
	put("wood", v3(s, s * 0.3, s * 0.62), v3(0, s * 0.72, s * 0.14), 0.6, turn(-42, 0, 0))
	for x = -1, 1 do
		put("gold", v3(s * 0.12, s * 0.54, s * 0.68), v3(x * s * 0.42, s * 0.26, 0), 0.5)
		put("gold", v3(s * 0.12, s * 0.34, s * 0.68), v3(x * s * 0.42, s * 0.74, s * 0.13), 0.65, turn(-42, 0, 0), "detail")
	end
	for _ = 1, 7 do
		put("gold", v3(s * 0.2, s * 0.08, s * 0.2), v3(between(pen, -0.36, 0.36) * s, s * between(pen, 0.5, 0.62), between(pen, -0.18, 0.14) * s), 0.8, loose(pen, 40), "detail")
	end
	local heart = put("glow", v3(s * 0.5, 0.1, s * 0.3), v3(0, s * 0.5, 0), 0.6, nil, "detail")
	Core.lamp(heart, tones(pen, "gold")[5], s * 3, 1.2)
end

function props.coins(pen, at, s)
	for i = 1, 14 do
		local a, far = i * 2.4, s * 0.12 * math.sqrt(i - 1)
		local up = 0.15 + s * 0.3 * (1 - far / (s * 0.5)) * between(pen, 0.4, 1)
		prism(pen, "detail", 6, s * 0.22, s * 0.05, at * CFrame.new(math.cos(a) * far, up, math.sin(a) * far) * loose(pen, 30), "gold", between(pen, 0.4, 0.9))
	end
end

-- Eight corner wedges: a cut stone that stands on its point. o: role.
function props.gem(pen, at, s, o)
	local role = o.role or "glow2"
	for half = 0, 1 do
		for i = 0, 3 do
			local tall = if half == 0 then 0.34 else 0.56
			local place = at * CFrame.new(0, s * 0.8, 0) * turn(half * 180, i * 90, 0) * CFrame.new(-s * 0.16, s * tall / 2, s * 0.16)
			shape(pen, "detail", "Corner", v3(s * 0.32, s * tall, s * 0.32), place, tint(pen, tones(pen, role), 0.3 + i * 0.2, 0.04), Enum.Material.SmoothPlastic)
		end
	end
end

-- Light ------------------------------------------------------------------------------------

function props.lamp(pen, at, high, o)
	local put, way = Core.put(pen, at), pen.style.roof
	local glow = o.glow or tones(pen, if way == "flat" then "glow2" else "glow")[4]
	local core: BasePart?
	if way == "flat" or pen.style.name == "modern-roblox" then -- a mast with an arm and a light strip
		put("metal", v3(1.4, 0.7, 1.4), v3(0, 0.35, 0), 0.2)
		put("metal", v3(0.5, high, 0.5), v3(0, high / 2, 0), 0.4, nil, "solid")
		put("metal", v3(0.4, 0.4, 3.2), v3(0, high, -1.3), 0.6)
		put("metal", v3(0.9, 0.35, 2), v3(0, high + 0.05, -2), 0.3)
		core = shape(pen, "detail", "Block", v3(0.7, 0.14, 1.7), at * CFrame.new(0, high - 0.2, -2), glow, "glow")
	else
		local metal = if way == "spire" or way == "pagoda" then "metal" else "wood"
		body(pen, "solid", v3(1.7, 1.2, 1.7), at * CFrame.new(0, 0.5, 0), "kerb", 0.4)
		put(metal, v3(0.7, high, 0.7), v3(0, high / 2, 0), 0.4, loose(pen, 2), "solid")
		put(metal, v3(0.4, 0.4, 2.4), v3(0, high * 0.94, -0.9), 0.6)
		put(metal, v3(0.3, 0.3, 1.9), v3(0, high * 0.86, -0.6), 0.5, turn(-38, 0, 0), "detail")
		local head = CFrame.new(0, high * 0.94 - 1.7, -1.8)
		core = shape(pen, "detail", "Block", v3(0.9, 1.2, 0.9), at * head, glow, "glow")
		for i = 0, 3 do
			local corner = head * CFrame.Angles(0, i * math.pi / 2, 0) * CFrame.new(0.52, 0, 0.52)
			block(pen, "detail", v3(0.2, 1.4, 0.2), at * corner, tint(pen, tones(pen, "metal"), 0.3), "metal")
		end
		put("metal", v3(1.5, 0.25, 1.5), v3(0, high * 0.94 - 2.45, -1.8), 0.3, nil, "detail")
		body(pen, "shape", v3(1.9, 0.7, 1.9), at * head * CFrame.new(0, 0.95, 0), "metal", 0.4, 0.5)
		put("metal", v3(0.2, 0.7, 0.2), v3(0, high * 0.94 - 0.4, -1.8), 0.3, nil, "detail")
	end
	Core.lamp(core, glow, o.range or 20, o.brightness or 1.6)
end

function props.torch(pen, at, high, o)
	local put = Core.put(pen, at)
	put("wood", v3(0.7, high, 0.7), v3(0, high / 2, 0), 0.4, loose(pen, 4), "solid")
	put("metal", v3(1.3, 0.5, 1.3), v3(0, high, 0), 0.3)
	for i = 1, 4 do
		local wide = 1.2 - i * 0.2
		put("glow", v3(wide, 0.8, wide), v3(0, high + i * 0.45, 0), 0.15 + i * 0.2, turn(0, i * 35, i * 4 - 8), "detail")
	end
	local flame = put("glow", v3(0.3, 0.3, 0.3), v3(0, high + 1, 0), 0.8, nil, "detail")
	Core.lamp(flame, tones(pen, "glow")[3], o.range or 18, o.brightness or 1.8)
	if o.air ~= false then
		Core.air(pen.model, at * CFrame.new(0, high + 1, 0), v3(0.8, 0.8, 0.8), "embers", { rate = 5 })
	end
end

function props.campfire(pen, at, s)
	for i = 1, 8 do
		Nature.boulder(pen, at * turn(0, i * 45, 0) * CFrame.new(0, -0.1, -s * 0.5), s * 0.24, "rock", false)
	end
	for i = 1, 5 do
		block(pen, "detail", v3(s * 0.12, s * 0.7, s * 0.12), at * turn(0, i * 72, 0) * CFrame.new(0, s * 0.2, -s * 0.16) * turn(28, 0, 0), tint(pen, tones(pen, "trunk"), 0.4), "trunk")
	end
	props.torch(pen, at * CFrame.new(0, -s * 0.4, 0), s * 0.6, {})
end

-- Signs, banners ---------------------------------------------------------------------------

-- A board on two posts with raised letters. o: text, width, letter (height), back and ink (roles).
function props.sign(pen, at, high, o)
	local put, text = Core.put(pen, at), o.text or "SHOP"
	local letter = o.letter or 1.5
	local wide = o.width or math.max(4, #text * letter * 0.86 + 1.6)
	for x = -1, 1, 2 do
		put("wood", v3(0.7, high, 0.7), v3(x * wide * 0.36, high / 2, 0.3), 0.4, loose(pen, 2), "solid")
	end
	local board = at * CFrame.new(0, high - letter * 0.6, 0) * loose(pen, 1.5)
	local face: string = o.back or "dark"
	body(pen, "shape", v3(wide, letter * 2.1, 0.7), board, "wood", 0.5, 0.25)
	block(pen, "detail", v3(wide - 0.6, letter * 1.7, 0.3), board * CFrame.new(0, 0, -0.35), tint(pen, tones(pen, face), 0.4, 0.05), face)
	Core.letters(pen, board * CFrame.new(0, 0, -0.52), text, letter, tones(pen, o.ink or "trim")[6])
end

function props.signpost(pen, at, high)
	local put = Core.put(pen, at)
	put("wood", v3(0.8, high, 0.8), v3(0, high / 2, 0), 0.4, loose(pen, 3), "solid")
	for i = 0, 2 do
		local side, y = if i % 2 == 0 then 1 else -1, high * (0.88 - i * 0.2)
		local arm = at * CFrame.new(0, y, 0) * turn(0, i * 40 - 30, 0)
		block(pen, "shape", v3(3, 1.1, 0.4), arm * CFrame.new(side, 0, -0.5), tint(pen, tones(pen, "plank"), 0.5, 0.25), "plank")
		for half = -1, 1, 2 do -- the point of the arrow
			shape(pen, "detail", "Wedge", v3(0.4, 0.55, 0.9), arm * CFrame.new(side * 2.94, half * 0.27, -0.5) * turn(0, -side * 90, if half < 0 then 180 else 0), tint(pen, tones(pen, "plank"), 0.6), "plank")
		end
		block(pen, "detail", v3(1.8, 0.16, 0.1), arm * CFrame.new(side, 0.1, -0.72), tones(pen, "dark")[1], "dark")
	end
end

function props.banner(pen, at, high, o)
	local put, role = Core.put(pen, at), o.role or "cloth"
	put("metal", v3(1.4, 0.6, 1.4), v3(0, 0.3, 0), 0.3)
	put("wood", v3(0.5, high, 0.5), v3(0, high / 2, 0), 0.4, nil, "solid")
	put("wood", v3(3.6, 0.35, 0.35), v3(0, high * 0.96, -0.4), 0.6)
	for i = 0, 3 do
		put(role, v3(3, high * 0.14, 0.16), v3(0, high * (0.88 - i * 0.135), -0.5 - i % 2 * 0.12), 0.75 - i * 0.14, turn(between(pen, -5, 5), 0, 0), "detail")
	end
	for x = -1, 1, 2 do
		shape(pen, "detail", "Wedge", v3(0.16, high * 0.1, 1.5), at * CFrame.new(x * 0.75, high * 0.36, -0.55) * turn(0, x * 90, 180), tint(pen, tones(pen, role), 0.25, 0.04), role)
	end
	put("gold", v3(1.2, 1.2, 0.2), v3(0, high * 0.74, -0.72), 0.6, turn(0, 0, 45), "detail")
end

-- Places to sit, buy and look at -------------------------------------------------------------

function props.bench(pen, at, s)
	local put = Core.put(pen, at)
	for x = -1, 1, 2 do
		put("metal", v3(0.5, 1.6, 1.8), v3(x * s * 0.38, 0.8, 0), 0.3, nil, "solid")
	end
	for i = 0, 2 do
		put("plank", v3(s, 0.3, 0.55), v3(0, 1.7, -0.7 + i * 0.65), 0.5, nil, if i == 1 then "solid" else "detail")
		if i < 2 then
			put("plank", v3(s, 0.6, 0.26), v3(0, 2.6 + i * 0.75, 1), 0.6, turn(10, 0, 0), "detail")
		end
	end
end

function props.table(pen, at, s)
	body(pen, "solid", v3(s, 0.6, s * 0.6), at * CFrame.new(0, 2.8, 0), "plank", 0.5, 0.2)
	for i = 0, 3 do
		block(pen, "shape", v3(0.5, 2.6, 0.5), at * CFrame.new((if i < 2 then 1 else -1) * s * 0.4, 1.3, (if i % 2 == 0 then 1 else -1) * s * 0.22), tint(pen, tones(pen, "wood"), 0.4), "wood")
	end
	for i = 1, 3 do
		local role = Core.pick(pen, { "flower", "flower2", "leaf2", "cloth2" })
		block(pen, "detail", v3(0.8, 0.8, 0.8), at * CFrame.new((i - 2) * s * 0.28, 3.5, between(pen, -0.6, 0.6)) * Core.spin(pen), tint(pen, tones(pen, role), 0.6), role)
	end
end

-- A market stall: counter with goods, posts, a striped awning that falls to the front. o: role.
function props.stall(pen, at, s, o)
	local put, deep = Core.put(pen, at), s * 0.6
	local stripe = o.role or "cloth"
	put("wood", v3(s * 0.94, 2.6, 1.4), v3(0, 1.3, -deep * 0.36), 0.35, nil, "solid")
	for i = 0, 4 do
		put("plank", v3(s * 0.17, 2.1, 0.2), v3((i - 2) * s * 0.186, 1.35, -deep * 0.36 - 0.76), 0.5, nil, "detail")
	end
	body(pen, "solid", v3(s * 1.02, 0.5, 2.1), at * CFrame.new(0, 2.85, -deep * 0.36), "plank", 0.65, 0.2)
	for x = -1, 1, 2 do
		put("wood", v3(0.55, 8.4, 0.55), v3(x * s * 0.47, 4.2, deep * 0.45), 0.4, nil, "solid")
		put("wood", v3(0.55, 6.6, 0.55), v3(x * s * 0.47, 3.3, -deep * 0.5), 0.5, nil, "solid")
	end
	put("wood", v3(s, 5, 0.4), v3(0, 4.4, deep * 0.45), 0.2)
	for i = 0, 1 do
		put("plank", v3(s * 0.9, 0.3, 1.2), v3(0, 3.6 + i * 1.7, deep * 0.45 - 0.7), 0.5, nil, "detail")
	end
	local strips = 7
	for i = 0, strips - 1 do
		local role, x, w = if i % 2 == 0 then stripe else "trim", ((i + 0.5) / strips - 0.5) * s * 1.14, s * 1.14 / strips
		put(role, v3(w, 0.4, deep * 1.5), v3(x, 8, -deep * 0.1), 0.6, turn(-16, 0, 0))
		put(role, v3(w, 0.9, 0.3), v3(x, 6.25, -deep * 0.86), 0.45, nil, "detail")
		block(pen, "detail", v3(w * 0.6, 0.5, 0.28), at * CFrame.new(x, 5.6, -deep * 0.86), tint(pen, tones(pen, role), 0.35, 0.04), role)
	end
	for i = 1, 11 do -- goods
		local role = Core.pick(pen, { "flower", "flower2", "leaf2", "cloth2", "gold" })
		local spot = if i <= 7
			then v3((i - 4) * s * 0.125, 3.4, -deep * 0.36 + between(pen, -0.5, 0.5))
			else v3((i - 9.5) * s * 0.2, 4.2 + (i % 2) * 1.7, deep * 0.45 - 0.7)
		body(pen, "detail", v3(0.85, between(pen, 0.6, 1.1), 0.85), at * CFrame.new(spot) * Core.spin(pen), role, 0.5, 0.2)
	end
end

function props.cart(pen, at, s)
	local put = Core.put(pen, at)
	put("plank", v3(s * 0.6, 0.5, s), v3(0, 2, 0), 0.4, nil, "solid")
	for x = -1, 1, 2 do
		put("wood", v3(0.4, 1.6, s), v3(x * s * 0.3, 2.9, 0), 0.5)
		local wheel = at * CFrame.new(x * (s * 0.3 + 0.6), 1.5, s * 0.1) * LIE
		prism(pen, "shape", 8, 3, 0.4, wheel, "wood", 0.3)
		prism(pen, "detail", 8, 1, 0.6, wheel, "metal", 0.6)
		put("wood", v3(0.35, 0.35, s * 0.7), v3(x * s * 0.2, 1.9, -s * 0.8), 0.5)
	end
	put("wood", v3(s * 0.6, 1.6, 0.4), v3(0, 2.9, s * 0.5), 0.6)
	for _ = 1, 6 do
		local spot = CFrame.new(between(pen, -0.18, 0.18) * s, 2.8 + between(pen, 0, 0.9), between(pen, -0.35, 0.35) * s)
		body(pen, "detail", v3(1.4, 1.1, 1.4), at * spot * Core.spin(pen), Core.pick(pen, { "gold", "flower2", "leaf2" }), 0.5, 0.3)
	end
end

function props.well(pen, at, s)
	for i = 0, 1 do
		for k = 0, 7 do
			local stone = at * turn(0, k * 45 + i * 22, 0) * CFrame.new(0, 0.6 + i * 1.2, -s * 0.42)
			block(pen, "solid", v3(s * 0.38, 1.15, s * 0.18), stone * loose(pen, 2), tint(pen, tones(pen, "rock"), 0.4 + i * 0.2, 0.25), "rock")
		end
	end
	prism(pen, "detail", 8, s * 0.7, 0.3, at * CFrame.new(0, 1.7, 0), "water", 0.6)
	local put = Core.put(pen, at)
	for x = -1, 1, 2 do
		put("wood", v3(0.6, 6.4, 0.6), v3(x * s * 0.42, 3.2, 0), 0.4, nil, "solid")
		put("roof", v3(s * 1.2, 0.5, s * 0.66), v3(0, 7, x * s * 0.24), 0.5 + x * 0.1, turn(x * 34, 0, 0))
	end
	put("wood", v3(s, 0.5, 0.5), v3(0, 5.4, 0), 0.5)
	put("plank", v3(1.2, 1.2, 1.2), v3(0, 3.6, 0), 0.5, nil, "detail")
	put("bone", v3(0.16, 1.6, 0.16), v3(0, 4.7, 0), 0.5, nil, "detail")
end

function props.fountain(pen, at, s)
	for i = 0, 1 do
		prism(pen, "solid", 8, s * (1 - i * 0.05), 0.6, at * CFrame.new(0, 0.3 + i * 0.5, 0), "kerb", 0.4 + i * 0.2)
	end
	for k = 0, 7 do
		body(pen, "solid", v3(s * 0.4, 1.5, s * 0.09), at * turn(0, k * 45, 0) * CFrame.new(0, 1.2, -s * 0.44), "trim", 0.4, 0.2)
	end
	prism(pen, "shape", 8, s * 0.84, 0.3, at * CFrame.new(0, 1.4, 0), "water", 0.6)
	local y, wide = 1.2, s * 0.2
	for i = 1, 3 do
		prism(pen, "solid", 8, wide, s * 0.2, at * CFrame.new(0, y + s * 0.1, 0), "kerb", 0.4)
		prism(pen, "shape", 8, s * (0.56 - i * 0.13), 0.6, at * CFrame.new(0, y + s * 0.2, 0), "trim", 0.6)
		prism(pen, "detail", 8, s * (0.5 - i * 0.13), 0.2, at * CFrame.new(0, y + s * 0.2 + 0.36, 0), "water", 0.8)
		for k = 1, 6 do
			block(pen, "detail", v3(0.3, s * 0.2, 0.2), at * turn(0, k * 60 + i * 20, 0) * CFrame.new(0, y + s * 0.1, -s * (0.28 - i * 0.062)), tint(pen, tones(pen, "foam"), 0.5), "foam")
		end
		y += s * 0.2
		wide *= 0.75
	end
	prism(pen, "detail", 6, s * 0.08, s * 0.12, at * CFrame.new(0, y + 0.8, 0), "foam", 0.8)
end

-- A figure on a plinth: a guard with sword and shield, in the stone of the style. o: role.
function props.statue(pen, at, high, o)
	local s, role = high / 12, o.role or "rock"
	body(pen, "solid", v3(5.4, 1.4, 5.4) * s, at * CFrame.new(0, 0.7 * s, 0), "kerb", 0.35)
	body(pen, "solid", v3(4.2, 2, 4.2) * s, at * CFrame.new(0, 2.3 * s, 0), "kerb", 0.55)
	block(pen, "detail", v3(2.6, 1, 0.3) * s, at * CFrame.new(0, 2.4 * s, -2.2 * s), tint(pen, tones(pen, "gold"), 0.4), "gold")
	local figure = at * CFrame.new(0, 3.3 * s, 0)
	local function limb(x: number, y: number, z: number, w: number, h: number, d: number, tone: number, r: CFrame?)
		local frame = figure * CFrame.new(x * s, y * s, z * s)
		body(pen, "shape", v3(w, h, d) * s, if r then frame * r else frame, role, tone, 0.18 * s)
	end
	for x = -1, 1, 2 do
		limb(x * 0.62, 1.2, 0, 1, 2.4, 1.1, 0.35)
		limb(x * 1.75, 4, -0.2, 0.9, 2.5, 0.9, 0.5, turn(-14, 0, x * 7))
		limb(x * 1.6, 5.2, 0, 1.3, 0.9, 1.4, 0.7)
	end
	limb(0, 2.6, 0, 2.3, 0.7, 1.4, 0.4)
	limb(0, 4, 0, 2.5, 2.4, 1.5, 0.5)
	limb(0, 6, 0, 1.4, 1.4, 1.4, 0.65)
	limb(0, 6.6, 0.3, 0.4, 1.2, 1.8, 0.8)
	limb(-1.7, 3.4, -1.6, 0.4, 6, 0.16, 0.8)
	limb(-1.7, 5.2, -1.6, 1.7, 0.4, 0.4, 0.6)
	limb(1.9, 3.6, -1.1, 2.2, 2.6, 0.4, 0.75)
	for _ = 1, 4 do
		local spot = v3(between(pen, -1.6, 1.6), between(pen, -0.1, 0.1), between(pen, -2, 1.6)) * s
		block(pen, "detail", v3(between(pen, 0.8, 1.8) * s, 0.24, between(pen, 0.6, 1.2) * s), figure * CFrame.new(spot), tint(pen, tones(pen, "moss"), 0.6), "moss")
	end
end

-- Things that work ---------------------------------------------------------------------------

-- A dropper for a tycoon: legs, a body with a window, a funnel, pipes, a lamp, a spout in front.
function props.machine(pen, at, s, o)
	local put, role = Core.put(pen, at), o.role or "cloth2"
	for i = 0, 3 do
		put("metal", v3(0.9, s * 0.3, 0.9), v3((if i < 2 then 1 else -1) * s * 0.36, s * 0.15, (if i % 2 == 0 then 1 else -1) * s * 0.3), 0.3, nil, "solid")
	end
	body(pen, "solid", v3(s, s * 0.62, s * 0.8), at * CFrame.new(0, s * 0.6, 0), role, 0.45)
	put("dark", v3(s * 1.04, s * 0.1, s * 0.84), v3(0, s * 0.33, 0), 0.5)
	put("trim", v3(s * 1.03, s * 0.06, s * 0.83), v3(0, s * 0.74, 0), 0.5)
	local pane = put("glow", v3(s * 0.34, s * 0.24, 0.2), v3(-s * 0.22, s * 0.56, -s * 0.41), 0.5, nil, "detail")
	Core.lamp(pane, tones(pen, "glow")[4], s * 1.6, 1)
	for i = 0, 2 do
		put("metal", v3(s * 0.04, s * 0.26, 0.3), v3(-s * (0.12 + i * 0.1), s * 0.56, -s * 0.42), 0.4, nil, "detail")
	end
	for i = 0, 3 do -- the funnel
		local side = at * CFrame.new(0, s * 1.08, 0) * CFrame.Angles(0, i * math.pi / 2, 0)
		block(pen, "shape", v3(s * 0.62, s * 0.36, 0.4), side * CFrame.new(0, 0, -s * 0.24) * turn(-28, 0, 0), tint(pen, tones(pen, "metal"), 0.5 + i * 0.1), "metal")
	end
	put("metal", v3(s * 0.36, s * 0.16, s * 0.36), v3(0, s * 0.94, 0), 0.3)
	for x = 0, 1 do -- pipes
		put("gold", v3(s * 0.1, s * 0.7, s * 0.1), v3(s * 0.57, s * 0.55, s * (0.1 + x * 0.2)), 0.5, nil, "detail")
		put("gold", v3(s * 0.2, s * 0.1, s * 0.1), v3(s * 0.52, s * 0.88, s * (0.1 + x * 0.2)), 0.6, nil, "detail")
	end
	put("metal", v3(s * 0.26, s * 0.2, s * 0.34), v3(s * 0.2, s * 0.42, -s * 0.52), 0.4)
	put("dark", v3(s * 0.18, s * 0.06, s * 0.22), v3(s * 0.2, s * 0.32, -s * 0.54), 0.2, nil, "detail")
	for i, button in { "cloth", "flower2", "leaf2" } do
		put(button, v3(s * 0.07, s * 0.07, 0.3), v3(s * i * 0.12, s * 0.66, -s * 0.42), 0.6, nil, "detail")
	end
	put("glow", v3(s * 0.1, s * 0.12, s * 0.1), v3(-s * 0.36, s * 0.98, s * 0.2), 0.4, nil, "detail")
end

-- A conveyor along -Z that carries who stands on it. o: speed (studs a second), width, high, role.
function props.conveyor(pen, at, long, o)
	local wide, high = o.width or 5, o.high or 1.6
	local belt = block(pen, "solid", v3(wide, 0.6, long), at * CFrame.new(0, high, 0), tint(pen, tones(pen, "dark"), 0.3, 0.03), "dark")
	if belt then
		belt.AssemblyLinearVelocity = at.LookVector * (o.speed or 8)
	end
	local put, count = Core.put(pen, at), math.max(2, math.floor(long / 3))
	for i = 0, count - 1 do -- chevrons that show the way
		local z = long / 2 - (i + 0.5) * long / count
		for x = -1, 1, 2 do
			put("flower2", v3(wide * 0.36, 0.08, 0.5), v3(x * wide * 0.15, high + 0.33, z), 0.5, turn(0, x * -32, 0), "detail")
		end
	end
	for x = -1, 1, 2 do
		local side = x * (wide / 2 + 0.35)
		put("metal", v3(0.7, 1.1, long), v3(side, high + 0.1, 0), 0.5, nil, "solid")
		put(o.role or "cloth2", v3(0.8, 0.3, long + 0.2), v3(side, high + 0.75, 0), 0.6)
		for i = 0, count do
			put("metal", v3(0.6, high, 0.6), v3(side, high / 2 - 0.2, long / 2 - i * long / count), 0.25, nil, if i % 2 == 0 then "shape" else "detail")
		end
	end
	for z = -1, 1, 2 do
		put("metal", v3(wide, 0.7, 0.7), v3(0, high, z * long / 2), 0.7, nil, "detail")
	end
end

-- An egg of rings with spots, from the foot up.
local function egg(pen: Pen, at: CFrame, high: number, role: string, spots: string)
	if pen.style.edge == "soft" then
		shape(pen, "shape", "Puff", v3(high * 0.76, high, high * 0.76), at * CFrame.new(0, high * 0.48, 0), tint(pen, tones(pen, role), 0.55), role)
	else
		for i, ring in { { 0.46, 0.06 }, { 0.66, 0.2 }, { 0.76, 0.36 }, { 0.74, 0.52 }, { 0.62, 0.67 }, { 0.45, 0.8 }, { 0.24, 0.91 } } do
			prism(pen, "shape", 8, high * ring[1], high * 0.165, at * CFrame.new(0, high * ring[2], 0) * turn(0, i * 11, 0), role, 0.16 + i * 0.11)
		end
	end
	for i = 1, 9 do
		local y = between(pen, 0.2, 0.74)
		local r = 0.38 * math.sqrt(math.max(0, 1 - ((y - 0.44) / 0.56) ^ 2))
		local size = high * between(pen, 0.08, 0.17)
		local spot = at * turn(0, i * 40 + between(pen, -9, 9), 0) * CFrame.new(0, high * y, -high * r) * turn((y - 0.42) * 70, 0, 45)
		block(pen, "detail", v3(size, size * 1.1, 0.2), spot, tint(pen, tones(pen, spots), 0.6, 0.2), spots)
	end
end

-- An egg on its stand with a ring of light and a price board. o: role, spots, text.
function props.egg(pen, at, s, o)
	prism(pen, "solid", 8, s * 1.5, 0.8, at * CFrame.new(0, 0.4, 0), "kerb", 0.4)
	prism(pen, "solid", 8, s * 1.2, 0.9, at * CFrame.new(0, 1.2, 0), "trim", 0.5)
	prism(pen, "detail", 8, s * 1.02, 0.3, at * CFrame.new(0, 1.75, 0), "glow2", 0.5)
	prism(pen, "solid", 8, s * 0.86, 1, at * CFrame.new(0, 2.1, 0), "metal", 0.4)
	for i = 0, 3 do -- claws that hold it
		Core.limb(pen, at * turn(0, i * 90 + 45, 0), { v3(0, 2, -s * 0.48), v3(0, 3.2 + s * 0.1, -s * 0.52), v3(0, 3.4 + s * 0.3, -s * 0.5) }, 0.36, 0.16, tones(pen, "gold"), { role = "gold", loose = 0 })
	end
	egg(pen, at * CFrame.new(0, 2.6, 0), s * 1.3, o.role or "flower", o.spots or "flower2")
	local heart = shape(pen, "detail", "Block", v3(0.4, 0.2, 0.4), at * CFrame.new(0, 2.7, -s * 0.6), tones(pen, "glow2")[4], "glow2")
	Core.lamp(heart, tones(pen, "glow2")[4], s * 2.4, 1.4)
	if o.text then
		local board = at * CFrame.new(0, 1.4, -s * 0.98) * turn(18, 0, 0)
		body(pen, "shape", v3(#o.text * 1.05 + 1.2, 1.7, 0.5), board, "dark", 0.5, 0.2)
		Core.letters(pen, board * CFrame.new(0, 0, -0.26), o.text, 1, tones(pen, "gold")[6])
	end
end

-- A nest of twigs with eggs, for the wild. o: count, role, spots.
function props.nest(pen, at, s, o)
	for i = 1, 16 do
		local twig = at * turn(0, i * 22.5, 0) * CFrame.new(0, s * (0.08 + (i % 3) * 0.08), -s * (0.46 + (i % 2) * 0.06)) * loose(pen, 12)
		block(pen, "shape", v3(s * 0.5, s * 0.1, s * 0.14), twig, tint(pen, tones(pen, "wood"), 0.3 + (i % 3) * 0.2, 0.2), "wood")
	end
	prism(pen, "shape", 8, s * 0.8, 0.4, at * CFrame.new(0, 0.2, 0), "plank", 0.3)
	for i = 1, o.count or 3 do
		local place = at * turn(0, i * 120, 0) * CFrame.new(0, 0.3, -s * 0.2) * turn(between(pen, -12, 12), 0, between(pen, -12, 12))
		egg(pen, place, s * between(pen, 0.38, 0.5), o.role or "bone", o.spots or "leaf")
	end
end

-- A way to another zone: steps, a frame in the shape of the style, a field of light.
-- o: role (of the field), stone (role of the frame), text.
function props.portal(pen, at, high, o)
	local role = o.role or "glow2"
	local wide = high * 0.62
	local put, way = Core.put(pen, at), pen.style.roof
	for i = 0, 2 do
		put("kerb", v3(wide * 1.7 - i * 1.4, 0.6, 7 - i * 1.6), v3(0, 0.3 + i * 0.6, 0), 0.35 + i * 0.15, nil, "solid")
	end
	local foot, stone = 1.8, o.stone or (if way == "flat" then "metal" else "rock")
	local posts = 5
	for x = -1, 1, 2 do
		for i = 0, posts - 1 do
			local tall = high * 0.64 / posts
			local w = high * (0.17 - 0.012 * i)
			body(pen, "solid", v3(w, tall * 0.98, w * 1.1), at * CFrame.new(x * wide * 0.56, foot + (i + 0.5) * tall, 0) * loose(pen, 1.5), stone, 0.3 + i * 0.08)
		end
		block(pen, "detail", v3(0.3, high * 0.5, 0.3), at * CFrame.new(x * wide * 0.56, foot + high * 0.32, -high * 0.1), tones(pen, role)[4], role)
	end
	local arc = 7
	for i = 0, arc - 1 do
		local a = (i + 0.5) / arc * 180 - 90
		local key = i == (arc - 1) / 2
		local rise = if way == "spire" then 1.3 else 1
		local x, y = -math.sin(math.rad(a)) * wide * 0.56, math.cos(math.rad(a)) * wide * 0.5 * rise
		body(pen, "shape", v3(wide * 0.34, high * (if key then 0.22 else 0.15), high * 0.17), at * CFrame.new(x, foot + high * 0.64 + y, 0) * turn(0, 0, a), stone, if key then 0.8 else 0.6)
	end
	for i = 0, 3 do -- the field: planes that turn into each other, brighter to the middle
		local field = at * CFrame.new(0, foot + high * 0.44, 0.3 - i * 0.12) * turn(0, 0, i * 24)
		shape(pen, "detail", "Block", v3(wide * (0.92 - i * 0.2), high * (0.84 - i * 0.18), 0.12), field, tint(pen, tones(pen, role), 0.2 + i * 0.24, 0.03), role, if i == 0 then 0.35 else 0.2)
	end
	local heart = shape(pen, "detail", "Block", v3(0.4, 0.4, 0.2), at * CFrame.new(0, foot + high * 0.44, -0.8), tones(pen, role)[4], role)
	Core.lamp(heart, tones(pen, role)[3], math.min(60, high * 2), 2)
	Core.air(pen.model, at * CFrame.new(0, foot + high * 0.4, -1), v3(wide, high * 0.7, 2), "motes", { colour = tones(pen, role)[5], rate = 10, scale = 1.8 })
	if o.text then
		local board = at * CFrame.new(0, foot + high * 1.08, -high * 0.06)
		body(pen, "shape", v3(#o.text * 1.4 + 2, 2.6, 0.9), board, "dark", 0.4, 0.3)
		Core.letters(pen, board * CFrame.new(0, 0, -0.5), o.text, 1.6, tones(pen, "trim")[6])
	end
end

-- A button to step on, with a glowing rim. o: role, text.
function props.pad(pen, at, s, o)
	local role = o.role or "leaf"
	body(pen, "solid", v3(s, 0.6, s), at * CFrame.new(0, 0.3, 0), "dark", 0.5, 0.3)
	body(pen, "shape", v3(s * 0.86, 0.5, s * 0.86), at * CFrame.new(0, 0.55, 0), role, 0.55, 0.25)
	for i = 0, 3 do
		block(pen, "detail", v3(s * 0.94, 0.12, 0.2), at * CFrame.Angles(0, i * math.pi / 2, 0) * CFrame.new(0, 0.66, -s * 0.46), tones(pen, "glow")[5], "glow")
	end
	if o.text then
		Core.letters(pen, at * CFrame.new(0, 0.86, 0) * turn(-90, 0, 0), o.text, s * 0.7 / math.max(2, #o.text), tones(pen, "trim")[7], nil, 0.2)
	end
end

-- Where players arrive: a round of steps with a star inlaid, lamps, planters; a SpawnLocation.
-- o: role, bare (no planters), real (false: no SpawnLocation).
function props.spawn(pen, at, s, o)
	prism(pen, "solid", 8, s, 0.8, at * CFrame.new(0, 0.1, 0), "kerb", 0.35)
	prism(pen, "solid", 8, s * 0.88, 0.8, at * CFrame.new(0, 0.6, 0), "trim", 0.4)
	prism(pen, "shape", 8, s * 0.76, 0.2, at * CFrame.new(0, 1.05, 0), o.role or "cloth2", 0.4)
	prism(pen, "shape", 8, s * 0.5, 0.2, at * CFrame.new(0, 1.13, 0), "trim", 0.5)
	for i = 0, 4 do
		Nature.leaf(pen, at * CFrame.new(0, 1.3, 0) * turn(0, i * 72, 0), s * 0.23, s * 0.15, tint(pen, tones(pen, "gold"), 0.6), "gold", 6, 0.3)
	end
	for i = 0, 7 do
		local set = at * turn(0, i * 45, 0)
		block(pen, "detail", v3(s * 0.2, 0.1, 0.5), set * CFrame.new(0, 1.2, -s * 0.32), tones(pen, "glow")[4], "glow")
		if i % 2 == 1 and o.bare ~= true then
			local pot = set * CFrame.new(0, 0.8, -s * 0.43)
			body(pen, "solid", v3(2.4, 1.6, 2.4), pot, "wood", 0.4)
			Nature.crown(pen, pot * CFrame.new(0, 1.6, 0), 1.4, 0.8, "leaf", 0.5, 0.6)
		end
	end
	if o.real ~= false then
		local spawn = Instance.new("SpawnLocation")
		spawn.Anchored, spawn.CanCollide, spawn.Transparency = true, false, 1
		spawn.Size, spawn.CFrame = v3(s * 0.4, 1, s * 0.4), at * CFrame.new(0, 1.7, 0)
		spawn.Parent = pen.model
	end
end

-- A plot of land to own: soil in a frame, corner posts with lights, a sign, beds with plants.
-- o: deep, text, beds (false), crops, floor (a role).
function props.plot(pen, at, s, o)
	local put, deep = Core.put(pen, at), o.deep or s * 0.8
	put(o.floor or "soil", v3(s, 0.8, deep), v3(0, 0.2, 0), 0.5, nil, "solid")
	for i = 0, 3 do
		local long, far = if i % 2 == 0 then s else deep, if i % 2 == 0 then deep / 2 else s / 2
		local side = at * CFrame.Angles(0, i * math.pi / 2, 0)
		local gap = if i == 0 then 6 else 0 -- the way in
		for k = -1, 1, 2 do
			local piece = (long - gap) / 2
			body(pen, "solid", v3(piece, 1.4, 1), side * CFrame.new(k * (gap / 2 + piece / 2), 0.5, -far), "wood", 0.5, 0.2)
		end
		body(pen, "solid", v3(1.6, 3.2, 1.6), side * CFrame.new(long / 2, 1.4, -far), "wood", 0.35)
		block(pen, "detail", v3(1, 0.5, 1), side * CFrame.new(long / 2, 3.2, -far), tones(pen, "glow")[4], "glow")
	end
	if o.beds ~= false then
		local rows = math.max(1, math.floor(s / 7))
		for i = 0, rows - 1 do
			local x = ((i + 0.5) / rows - 0.5) * (s - 3)
			put("soil", v3(s / rows * 0.6, 0.6, deep * 0.66), v3(x, 0.8, deep * 0.05), 0.2)
			local count = math.floor(deep * 0.66 / 3.2)
			for k = 0, count - 1 do
				local spot = at * CFrame.new(x, 1.1, deep * 0.05 + ((k + 0.5) / count - 0.5) * deep * 0.62)
				Nature.grow(pen, spot, Core.pick(pen, o.crops or { "fern", "bush", "flower", "tuft" }), 2.1)
			end
		end
	end
	if o.text then
		props.sign(pen, at * CFrame.new(-s * 0.32, 0, -deep / 2 - 1.4), 5, { text = o.text, letter = 1.4 })
	end
end

function props.podium(pen, at, s)
	for i, place in { { 0, 1 }, { 1, 0.7 }, { -1, 0.5 } } do
		local tall = s * 0.6 * place[2]
		body(pen, "solid", v3(s * 0.5, tall, s * 0.5), at * CFrame.new(place[1] * s * 0.52, tall / 2, 0), if i == 1 then "gold" elseif i == 2 then "metal" else "wood", 0.5)
		Core.letters(pen, at * CFrame.new(place[1] * s * 0.52, tall * 0.5, -s * 0.25), tostring(i), tall * 0.5, tones(pen, "trim")[6])
	end
end

-- Bones, mines, technology --------------------------------------------------------------------

-- The ribs of something large, half in the ground, with its skull in front.
function props.bones(pen, at, s)
	local colours = tones(pen, "bone")
	local spine = { v3(0, s * 0.1, -s * 0.55), v3(0, s * 0.42, -s * 0.2), v3(0, s * 0.44, s * 0.2), v3(0, s * 0.05, s * 0.75) }
	Core.limb(pen, at, Core.curve(spine, 9), s * 0.045, s * 0.02, colours, { kind = "solid", role = "bone", round = true })
	for i = 0, 5 do
		local z, r = s * (-0.3 + i * 0.13), s * (0.36 - math.abs(i - 2) * 0.05)
		for x = -1, 1, 2 do
			local rib = { v3(0, s * 0.42, z), v3(x * r, s * 0.4, z), v3(x * r * 1.1, s * 0.12, z - s * 0.02), v3(x * r * 0.7, -s * 0.08, z - s * 0.04) }
			Core.limb(pen, at, Core.curve(rib, 5), s * 0.03, s * 0.012, colours, { role = "bone", dark = 0.7, light = 0.3 })
		end
	end
	props.skull(pen, at * CFrame.new(0, 0, -s * 0.78) * turn(6, 14, 0), s * 0.4, {})
end

-- The skull of a hunter with teeth, seen from -Z.
function props.skull(pen, at, s)
	body(pen, "solid", v3(s * 0.7, s * 0.5, s * 0.6), at * CFrame.new(0, s * 0.5, s * 0.2), "bone", 0.5, s * 0.14)
	body(pen, "solid", v3(s * 0.46, s * 0.34, s * 0.7), at * CFrame.new(0, s * 0.42, -s * 0.36), "bone", 0.62, s * 0.1)
	body(pen, "shape", v3(s * 0.42, s * 0.14, s * 0.9), at * CFrame.new(0, s * 0.07, -s * 0.2) * turn(-6, 0, 0), "bone", 0.4, s * 0.05)
	for x = -1, 1, 2 do
		block(pen, "detail", v3(0.2, s * 0.2, s * 0.2), at * CFrame.new(x * s * 0.35, s * 0.56, 0) * turn(45, 0, 0), tones(pen, "dark")[1], "dark")
		shape(pen, "detail", "Wedge", v3(s * 0.12, s * 0.2, s * 0.3), at * CFrame.new(x * s * 0.24, s * 0.8, s * 0.04), tint(pen, tones(pen, "bone"), 0.8), "bone")
		block(pen, "detail", v3(s * 0.06, s * 0.05, s * 0.1), at * CFrame.new(x * s * 0.08, s * 0.5, -s * 0.72), tones(pen, "dark")[2], "dark")
		for i = 0, 4 do
			local tooth = at * CFrame.new(x * s * 0.2, s * 0.2, -s * (0.12 + i * 0.13)) * turn(180, 0, 0)
			shape(pen, "detail", "Wedge", v3(s * 0.06, s * between(pen, 0.12, 0.2), s * 0.08), tooth, tint(pen, tones(pen, "bone"), 0.95, 0.04), "bone")
		end
	end
end

-- A giant with a long neck, as scenery: it looks along -Z. o: role (hide), belly, plates (roles).
function props.longneck(pen, at, high, o)
	local s = high / 20
	local hide, belly, plates = o.role or "leaf", o.belly or "bone", o.plates or "flower2"
	local colours = tones(pen, hide)
	local spine = Core.curve({ v3(0, 6, 17), v3(0, 7.4, 9), v3(0, 9.4, 3), v3(0, 9.6, -3), v3(0, 12, -7.4), v3(0, 16.6, -9.4), v3(1, 19.2, -11.4) }, 17)
	for i = 1, #spine - 1 do
		local t = (i - 0.5) / (#spine - 1)
		local wide = (0.7 + 5.6 * math.max(0, math.sin(math.pi * math.clamp((t - 0.02) / 0.72, 0, 1))) ^ 1.5 + (if t > 0.6 then 1.3 else 0)) * s
		local frame, long = Core.along(spine[i] * s, spine[i + 1] * s)
		local place = at * frame
		body(pen, "solid", v3(wide, long * 1.28, wide * 1.06), place, hide, 0.3 + 0.1 * (i % 3), wide * 0.2)
		block(pen, "shape", v3(wide * 0.7, long * 1.2, wide * 0.3), place * CFrame.new(0, 0, if t < 0.5 then wide * 0.45 else -wide * 0.45) * CFrame.identity, tint(pen, tones(pen, belly), 0.45), belly)
		local top = at * CFrame.new((spine[i] + spine[i + 1]) / 2 * s + v3(0, wide * 0.62, if t > 0.6 then wide * 0.4 else 0))
		shape(pen, "detail", "Wedge", v3(0.5 * s, (0.7 + wide * 0.16) * s, 1.3 * s), top * turn(if t > 0.6 then 50 else 0, 0, 0), tint(pen, tones(pen, plates), 0.55, 0.1), plates)
		for x = -1, 1, 2 do -- spots
			if i % 2 == 0 then
				block(pen, "detail", v3(0.3, long * 0.6, wide * 0.4), place * CFrame.new(x * wide * 0.5, 0, 0) * loose(pen, 14), tint(pen, colours, 0.05), hide)
			end
		end
	end
	for i = 0, 3 do
		local x, z = (if i < 2 then 1 else -1) * 2.5, if i % 2 == 0 then -3.4 else 4.6
		body(pen, "solid", v3(2.5, 4.4, 2.9) * s, at * CFrame.new(x * s, 6 * s, z * s), hide, 0.4, 0.4 * s)
		body(pen, "solid", v3(2, 4.4, 2.1) * s, at * CFrame.new(x * s, 2.4 * s, (z + (if i % 3 == 0 then -0.7 else 0.5)) * s), hide, 0.25, 0.3 * s)
		for k = -1, 1 do
			block(pen, "detail", v3(0.5, 0.5, 0.5) * s, at * CFrame.new((x + k * 0.66) * s, 0.3 * s, (z - 1.7) * s), tint(pen, tones(pen, belly), 0.9), belly)
		end
	end
	local head = at * CFrame.new(1 * s, 19.6 * s, -12.6 * s) * turn(-12, 6, 0)
	body(pen, "shape", v3(2.1, 1.7, 2.6) * s, head, hide, 0.6, 0.4 * s)
	body(pen, "shape", v3(1.7, 0.9, 1.9) * s, head * CFrame.new(0, -0.35 * s, -1.9 * s), hide, 0.7, 0.3 * s)
	block(pen, "detail", v3(1.8, 0.2, 2) * s, head * CFrame.new(0, -0.62 * s, -1.7 * s), tint(pen, colours, 0), hide)
	for x = -1, 1, 2 do
		block(pen, "detail", v3(0.24, 0.62, 0.62) * s, head * CFrame.new(x * 1.06 * s, 0.24 * s, -0.7 * s), tones(pen, "trim")[6], "trim")
		block(pen, "detail", v3(0.3, 0.34, 0.34) * s, head * CFrame.new(x * 1.1 * s, 0.2 * s, -0.8 * s), tones(pen, "dark")[1], "dark")
		block(pen, "detail", v3(0.3, 0.24, 0.24) * s, head * CFrame.new(x * 0.4 * s, 0.2 * s, -2.75 * s), tones(pen, "dark")[1], "dark")
	end
end

-- A frame of timber for the mouth of a mine or a tunnel, with a lamp.
function props.minegate(pen, at, high)
	local put, wide = Core.put(pen, at), high * 0.9
	for i = 0, 2 do
		local z = i * 3.4
		for x = -1, 1, 2 do
			put("wood", v3(1.2, high, 1.2), v3(x * wide / 2, high / 2, z), 0.4, loose(pen, 2), "solid")
			put("wood", v3(0.7, high * 0.34, 0.7), v3(x * wide * 0.38, high * 0.84, z), 0.6, turn(0, 0, x * 45), "detail")
		end
		put("wood", v3(wide + 3, 1.3, 1.4), v3(0, high, z), 0.6, loose(pen, 1.5))
	end
	put("dark", v3(wide, high, 0.6), v3(0, high / 2, 10), 0, nil, "solid")
	props.torch(pen, at * CFrame.new(wide / 2 + 1.4, high * 0.5, -0.8), 1.8, {})
end

-- Rails along -Z with a cart of ore on them. o: cart (false for none).
function props.rails(pen, at, long, o)
	local put = Core.put(pen, at)
	for i = 0, math.floor(long / 2.2) do
		put("wood", v3(5, 0.4, 0.9), v3(0, 0.15, long / 2 - i * 2.2), 0.35, loose(pen, 2), "detail")
	end
	for x = -1, 1, 2 do
		put("metal", v3(0.35, 0.5, long), v3(x * 1.6, 0.55, 0), 0.6)
	end
	if o.cart ~= false then
		local cart = at * CFrame.new(0, 0.8, -long * 0.2)
		body(pen, "solid", v3(4, 2.6, 5.2), cart * CFrame.new(0, 2.2, 0), "metal", 0.35, 0.2)
		block(pen, "detail", v3(4.3, 0.5, 5.5), cart * CFrame.new(0, 3.5, 0), tint(pen, tones(pen, "metal"), 0.7), "metal")
		for i = 0, 3 do
			prism(pen, "detail", 8, 1.5, 0.5, cart * CFrame.new((if i < 2 then 1 else -1) * 1.75, 0.7, (if i % 2 == 0 then 1 else -1) * 1.6) * LIE, "dark", 0.4)
		end
		for i = 1, 7 do
			local spot = CFrame.new(between(pen, -1.1, 1.1), 3.8 + between(pen, 0, 0.7), between(pen, -1.6, 1.6))
			body(pen, "detail", v3(1.3, 1.1, 1.3), cart * spot * Core.anyTurn(pen), if i % 2 == 0 then "glow2" else "gold", 0.5, 0.3)
		end
	end
end

-- Sticks of dynamite on a crate, for a mountain to blast.
function props.dynamite(pen, at, s)
	props.crate(pen, at, s, {})
	for i = 0, 5 do
		local place = at * CFrame.new((i % 3 - 1) * s * 0.24, s * 1.2, (i // 3 - 0.5) * s * 0.3)
		prism(pen, "detail", 6, s * 0.2, s * 0.44, place, "cloth", 0.5)
		block(pen, "detail", v3(s * 0.22, s * 0.06, s * 0.22), place * CFrame.new(0, s * 0.1, 0), tint(pen, tones(pen, "trim"), 0.6), "trim")
		block(pen, "detail", v3(0.12, s * 0.2, 0.12), place * CFrame.new(0, s * 0.3, 0) * turn(0, 0, i * 13 - 30), tones(pen, "dark")[2], "dark")
	end
end

-- Timber stages with a ladder, for a building site or a mountain in work. o: width.
function props.scaffold(pen, at, high, o)
	local put, wide = Core.put(pen, at), o.width or 9
	local floors = math.max(1, math.floor(high / 7))
	for x = -1, 1, 2 do
		for z = -1, 1, 2 do
			put("wood", v3(0.7, high + 3, 0.7), v3(x * wide / 2, high / 2 + 1.5, z * 2.6), 0.4, loose(pen, 1.5), "solid")
		end
		put("wood", v3(0.4, math.sqrt(high * high * 0.2 + 25), 0.4), v3(x * wide / 2, high * 0.3, 0), 0.6, turn(40 * x, 0, 0), "detail")
		put("wood", v3(0.3, high, 0.3), v3(wide * 0.3 + x * 0.9, high / 2, 3.2), 0.5, nil, "detail")
	end
	for i = 1, floors do
		local y = high * i / floors
		for k = 0, 3 do
			put("plank", v3(wide + 1.6, 0.35, 1.2), v3(between(pen, -0.4, 0.4), y, -2 + k * 1.34), 0.5, loose(pen, 1), if k % 2 == 0 then "solid" else "shape")
		end
		put("wood", v3(wide + 1, 0.4, 0.4), v3(0, y + 2.6, -2.8), 0.5, nil, "detail")
		for k = 0, 6 do -- rungs
			put("wood", v3(1.7, 0.25, 0.3), v3(wide * 0.3, y - (k + 0.6) * high / floors / 7, 3.2), 0.7, nil, "detail")
		end
	end
end

function props.console(pen, at, s)
	local put = Core.put(pen, at)
	body(pen, "solid", v3(s, s * 0.6, s * 0.5), at * CFrame.new(0, s * 0.3, 0), "wall", 0.5)
	put("dark", v3(s * 0.9, s * 0.1, s * 0.52), v3(0, s * 0.66, -s * 0.04), 0.4, turn(-18, 0, 0))
	local screen = put("glow2", v3(s * 0.8, s * 0.46, 0.14), v3(0, s * 1.02, s * 0.12), 0.45, turn(12, 0, 0), "detail")
	for i = 0, 3 do
		put("trim", v3(s * between(pen, 0.2, 0.6), s * 0.05, 0.1), v3(-s * 0.06, s * (0.88 + i * 0.09), s * 0.05), 0.6, turn(12, 0, 0), "detail")
		put(if i % 2 == 0 then "glow" else "glow2", v3(s * 0.12, 0.12, s * 0.12), v3((i - 1.5) * s * 0.2, s * 0.73, -s * 0.1), 0.5, turn(-18, 0, 0), "detail")
	end
	Core.lamp(screen, tones(pen, "glow2")[4], s * 2.4, 1)
end

-- A tank of glowing liquid. o: role.
function props.tank(pen, at, s, o)
	local role = o.role or "glow2"
	prism(pen, "solid", 8, s * 0.9, s * 0.3, at * CFrame.new(0, s * 0.15, 0), "metal", 0.3)
	prism(pen, "detail", 8, s * 0.6, s * 1.1, at * CFrame.new(0, s * 0.8, 0), role, 0.4)
	for i = 0, 3 do
		block(pen, "shape", v3(s * 0.12, s * 1.2, s * 0.12), at * turn(0, i * 90 + 45, 0) * CFrame.new(0, s * 0.8, -s * 0.36), tint(pen, tones(pen, "metal"), 0.5), "metal")
	end
	prism(pen, "solid", 8, s * 0.9, s * 0.26, at * CFrame.new(0, s * 1.46, 0), "wall", 0.6)
	prism(pen, "shape", 8, s * 0.5, s * 0.2, at * CFrame.new(0, s * 1.66, 0), "metal", 0.4)
	local lamp = shape(pen, "detail", "Block", v3(0.3, 0.3, 0.3), at * CFrame.new(0, s * 0.8, -s * 0.5), tones(pen, role)[4], role)
	Core.lamp(lamp, tones(pen, role)[3], s * 2.6, 1.4)
end

function props.planter(pen, at, s)
	body(pen, "solid", v3(s, s * 0.32, s), at * CFrame.new(0, s * 0.16, 0), "trim", 0.4)
	block(pen, "detail", v3(s * 0.84, 0.3, s * 0.84), at * CFrame.new(0, s * 0.33, 0), tint(pen, tones(pen, "soil"), 0.3), "soil")
	Nature.crown(pen, at * CFrame.new(0, s * 0.6, 0), s * 0.36, 0.9, "leaf", 0.5, 0.8)
	for i = 1, 4 do
		Nature.grow(pen, at * turn(0, i * 90, 0) * CFrame.new(s * 0.3, s * 0.34, -s * 0.3), "flower", s * 0.22)
	end
end

function props.tent(pen, at, s, o)
	local put, role = Core.put(pen, at), o.role or "cloth"
	for x = -1, 1, 2 do
		for i = 0, 3 do
			put(if i % 2 == 0 then role else "trim", v3(0.3, s * 0.86, s * 0.25), v3(x * s * 0.26, s * 0.36, (i - 1.5) * s * 0.25), 0.5, turn(0, 0, x * 34))
		end
		put("wood", v3(0.4, s * 0.9, 0.4), v3(x * s * 0.05, s * 0.4, -s * 0.5), 0.5, turn(0, 0, x * 34), "detail")
	end
	put("wood", v3(0.5, 0.5, s * 1.16), v3(0, s * 0.72, 0), 0.4)
	put("dark", v3(s * 0.7, s * 0.6, 0.3), v3(0, s * 0.26, s * 0.4), 0.1, nil, "detail")
	put("cloth2", v3(s * 0.7, 0.3, s * 0.4), v3(0, 0.15, -s * 0.1), 0.5, nil, "detail")
end

-- The usual size of each kind: height of what stands (lamp, torch, sign, banner, statue, portal,
-- scaffold, gate of a mine), else width or length.
local SIZES: { [string]: number } = {
	crate = 4, barrel = 4, sack = 3, chest = 4, coins = 3, gem = 2.4, lamp = 11, torch = 6, campfire = 5, sign = 6, signpost = 8, banner = 13,
	bench = 6, table = 6, stall = 11, cart = 7, well = 6, fountain = 18, statue = 14, machine = 8, conveyor = 20, egg = 6, nest = 7, portal = 16,
	pad = 5, spawn = 26, plot = 22, podium = 12, bones = 16, skull = 8, minegate = 12, longneck = 22, rails = 24, dynamite = 3.4, scaffold = 14, console = 4,
	tank = 6, planter = 5, tent = 10,
}

-- kinds: crate barrel sack chest coins gem lamp torch campfire sign signpost banner bench table stall
-- cart well fountain statue machine conveyor egg nest portal pad spawn plot podium bones skull
-- longneck minegate rails dynamite scaffold console tank planter tent. Options: size, seed and those above.
function Props.prop(parent: Instance, at: CFrame, kind: string, options: Options?): Model
	local o: Options = options or {}
	local make = props[kind]
	if make == nil then
		error(`WorldKit has no prop called {kind}: {table.concat(Props.kinds(), " ")}`, 2)
	end
	local pen = Core.open(`Prop_{kind}`, o, 420)
	make(pen, at, o.size or SIZES[kind] or 6, o)
	return Core.close(pen, parent, at)
end

-- A prop straight into the model of a pen.
function Props.set(pen: Pen, at: CFrame, kind: string, size: number?, options: Options?)
	props[kind](pen, at, size or SIZES[kind] or 6, options or {})
end

function Props.kinds(): { string }
	local names = {}
	for name in props do
		table.insert(names, name)
	end
	table.sort(names)
	return names
end

-- Gates and fences ---------------------------------------------------------------------------

-- The gate of a park, a town or a zone; the way through it is along Z. Options: width (of the way),
-- height, text, kind ("log", "stone", "tech"; the style's own without), trophy ("skull"), doors, open.
function Props.gate(parent: Instance, at: CFrame, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Gate", o, 700)
	local wide, high = o.width or 16, o.height or 20
	local kind = o.kind or (if pen.style.roof == "flat" then "tech" elseif pen.style.roof == "spire" then "stone" else "log")
	local put = Core.put(pen, at)
	for x = -1, 1, 2 do
		local foot = at * CFrame.new(x * (wide / 2 + 2.4), 0, 0)
		if kind == "log" then
			for i = 0, 2 do -- three trunks tied together, each cut to a point
				local tall = high * (1.08 - 0.13 * i)
				local set = foot * turn(0, i * 120 + 30, 0) * CFrame.new(0, 0, -1.3) * loose(pen, 1.5)
				prism(pen, "solid", 6, 2.2, tall, set * CFrame.new(0, tall / 2 - 1, 0), "trunk", 0.36 + i * 0.12)
				prism(pen, "shape", 6, 1.6, 0.9, set * CFrame.new(0, tall - 0.55, 0), "plank", 0.6)
				prism(pen, "shape", 6, 0.9, 0.9, set * CFrame.new(0, tall + 0.35, 0), "plank", 0.8)
			end
			for _, y in { 0.2, 0.62, 0.86 } do -- ropes
				prism(pen, "shape", 8, 5.2, 1.1, foot * CFrame.new(0, high * y, 0), "bone", 0.4)
				prism(pen, "detail", 8, 5.35, 0.24, foot * CFrame.new(0, high * y + 0.1, 0) * turn(4, 0, 3), "bone", 0.8)
			end
			Nature.boulder(pen, foot * CFrame.new(x * 2.6, 0, -1.8), 3.6)
			Nature.boulder(pen, foot * CFrame.new(-x * 0.6, 0, 3), 3)
			for _ = 1, 3 do
				Nature.grow(pen, foot * Core.spin(pen) * CFrame.new(0, 0, -3.4), "fern", 3)
			end
		else
			local stone = if kind == "tech" then "wall" else "wall2"
			body(pen, "solid", v3(6.4, 2, 6.4), foot * CFrame.new(0, 0.8, 0), "kerb", 0.4)
			local storeys = 5
			for i = 0, storeys - 1 do
				local tall = high * 0.9 / storeys
				body(pen, "solid", v3(4.8 - i * 0.16, tall * 0.98, 4.8 - i * 0.16), foot * CFrame.new(0, 1.4 + (i + 0.5) * tall, 0) * loose(pen, 0.8), stone, 0.3 + i * 0.1, 0.3)
			end
			body(pen, "solid", v3(6, 1.2, 6), foot * CFrame.new(0, high * 0.9 + 1.8, 0), "trim", 0.4)
			for i = 0, 3 do
				local corner = foot * CFrame.Angles(0, i * math.pi / 2, 0)
				if kind == "tech" then
					block(pen, "detail", v3(0.3, high * 0.8, 0.3), corner * CFrame.new(2.2, high * 0.5, -2.45), tones(pen, "glow2")[4], "glow2")
				else
					body(pen, "shape", v3(1.4, 1.5, 1.4), corner * CFrame.new(2.1, high * 0.9 + 3.1, 2.1), stone, 0.7, 0.3)
					block(pen, "detail", v3(1.4, high * 0.34, 0.24), corner * CFrame.new(0, high * 0.56, -2.5), tint(pen, tones(pen, "cloth"), 0.5), "cloth")
				end
			end
		end
		props.torch(pen, foot * CFrame.new(-x * 0.4, high * 0.34, -3.3), 2, { range = 22 })
	end
	local beam = at * CFrame.new(0, high * 0.9, 0)
	if kind == "log" then
		for i = 0, 1 do
			local lies = beam * CFrame.new(0, i * 1.9 - 0.4, i * 0.3) * turn(0, 0, 90 + (i - 0.5) * 2)
			prism(pen, "solid", 6, 2, wide + 13 - i * 4, lies, "trunk", 0.5 + i * 0.16)
		end
		for x = -1, 1, 2 do -- tusks
			local root = v3(x * (wide / 2 + 5.4), high * 0.92, -0.6)
			local tusk = { root, root + v3(x * 2.6, 1.6, -1), root + v3(x * 3, 5, -1.6), root + v3(x, 7.6, -1.8) }
			Core.limb(pen, at, Core.curve(tusk, 7), 0.8, 0.16, tones(pen, "bone"), { role = "bone", round = true, dark = 0.3, light = 0.95 })
		end
	elseif kind == "tech" then
		body(pen, "solid", v3(wide + 9, 2.6, 4), beam * CFrame.new(0, 1, 0), "wall", 0.6, 0.6)
		put("glow2", v3(wide, 0.3, 0.3), v3(0, high * 0.9 - 0.4, -2), 0.5, nil, "detail")
		put("dark", v3(wide + 9.2, 0.7, 4.1), v3(0, high * 0.9 + 1, 0), 0.4)
	else
		local stones, r = 9, wide / 2 + 1
		for i = 0, stones - 1 do
			local a = (i + 0.5) / stones * 180 - 90
			body(pen, "solid", v3(r * math.pi / stones * 1.1, 2.6, 4.4), at * CFrame.new(0, high * 0.9 - r + 1, 0) * turn(0, 0, a) * CFrame.new(0, r, 0), "wall2", if i == 4 then 0.8 else 0.5, 0.3)
		end
		body(pen, "solid", v3(wide + 5, 2, 4.8), beam * CFrame.new(0, 2.6, 0), "wall2", 0.6, 0.4)
	end
	if o.text then
		local letter = o.letter or math.min(3, (wide + 4) / #o.text)
		local long = #o.text * letter * 0.86 + 2.4
		local board = at * CFrame.new(0, high * 0.9 + 1, -2.2) * loose(pen, 1)
		body(pen, "shape", v3(long + 1, letter * 2.1, 1), board, "wood", 0.3, 0.35)
		if kind == "log" then
			for i = 0, 2 do
				local plank = board * CFrame.new(between(pen, -0.2, 0.2), (i - 1) * letter * 0.6, -0.4) * loose(pen, 1)
				block(pen, "shape", v3(long + between(pen, -0.6, 0.6), letter * 0.58, 0.6), plank, tint(pen, tones(pen, "wood"), 0.2 + 0.1 * i), "wood")
			end
		end
		Core.letters(pen, board * CFrame.new(0, 0, -0.8), o.text, letter, tones(pen, o.ink or "gold")[6], tones(pen, "dark")[1], letter * 0.22)
	end
	if o.trophy == "skull" then
		props.skull(pen, at * CFrame.new(0, high * 0.9 + (if o.text then 4 else 2.2), -1.4), 6.4, {})
	end
	if o.doors then
		for x = -1, 1, 2 do
			local hinge = at * CFrame.new(x * wide / 2, 0, 0) * turn(0, x * (o.open or 62), 0)
			local w = wide / 8
			for i = 0, 3 do
				block(pen, "solid", v3(w * 0.94, high * (0.66 + (i % 2) * 0.05), 0.8), hinge * CFrame.new(-x * (i + 0.5) * w, high * 0.34, 0), tint(pen, tones(pen, "wood"), 0.35 + (i % 2) * 0.2), "wood")
			end
			for _, y in { 0.14, 0.54 } do
				block(pen, "detail", v3(wide / 2, 0.9, 1.1), hinge * CFrame.new(-x * wide / 4, high * y, 0), tint(pen, tones(pen, "metal"), 0.4), "metal")
			end
		end
	end
	return Core.close(pen, parent, at)
end

-- A fence along points of the world; it follows the ground. Kinds: rail, picket, iron, palisade
-- (pointed logs), panel (technology). Options: kind, height, gap, lamps (a light on every nth post).
function Props.fence(parent: Instance, points: { Vector3 }, options: Options?): Model
	local o: Options = options or {}
	local pen = Core.open("Fence", o, 900)
	local way = pen.style.roof
	local kind = o.kind or (if way == "flat" then "panel" elseif way == "spire" then "iron" else "rail")
	local high = o.height or (if kind == "palisade" then 9 elseif kind == "iron" then 5.4 else 3.6)
	local gap = o.gap or (if kind == "palisade" then 1.7 elseif kind == "picket" then 5 else 6)
	local role = if kind == "iron" or kind == "panel" then "metal" elseif kind == "palisade" then "trunk" else "wood"
	local long = Core.lengthOf(points)
	local count = math.max(1, math.floor(long / gap + 0.5))
	local function foot(i: number): Vector3
		local p = Core.walk(points, long * i / count)
		return v3(p.X, Core.floor(p.X, p.Z) or p.Y, p.Z)
	end
	for i = 0, count do
		local here, next = foot(i), foot(math.min(i + 1, count))
		local back = if i == count then foot(i - 1) else here
		local base = CFrame.fromMatrix(here, v3(next.X - back.X, 0, next.Z - back.Z).Unit, Vector3.yAxis)
		local put = Core.put(pen, base)
		if kind == "palisade" then
			local tall = high * between(pen, 0.88, 1.08)
			prism(pen, "solid", 6, 1.7, tall, base * CFrame.new(0, tall / 2 - 0.6, 0) * loose(pen, 1.5), role, between(pen, 0.3, 0.7))
			prism(pen, "shape", 6, 1.05, 0.9, base * CFrame.new(0, tall - 0.3, 0), "plank", 0.7)
		else
			local post = if kind == "iron" then v3(0.9, high * 1.12, 0.9) elseif kind == "panel" then v3(0.8, high * 1.1, 1.2) else v3(1, high * 1.16, 1)
			put(role, post, v3(0, post.Y / 2 - 0.3, 0), 0.4, loose(pen, 2.5), "solid")
			block(pen, "detail", v3(post.X * 1.35, 0.4, post.Z * 1.35), base * CFrame.new(0, post.Y - 0.2, 0), tint(pen, tones(pen, role), 0.75), role)
		end
		if o.lamps and i % o.lamps == 0 then
			local core = put("glow", v3(0.8, 0.9, 0.8), v3(0, high * 1.16 + 0.5, 0), 0.5, nil, "detail")
			put(role, v3(1.2, 0.3, 1.2), v3(0, high * 1.16 + 1.1, 0), 0.3, nil, "detail")
			Core.lamp(core, tones(pen, "glow")[4], 14, 1.2)
		end
		if i < count then
			local gone = next - here
			local flat = v3(gone.X, 0, gone.Z)
			local span = gone.Magnitude
			local middle = CFrame.fromMatrix((here + next) / 2, flat.Unit, Vector3.yAxis) * turn(0, 0, math.deg(math.atan2(gone.Y, flat.Magnitude)))
			local function bar(y: number, tall: number, deep: number, tone: number, other: string?)
				local wood = other or role
				block(pen, "shape", v3(span + 0.2, tall, deep), middle * CFrame.new(0, y, 0) * loose(pen, 1.2), tint(pen, tones(pen, wood), tone, 0.16), wood)
			end
			if kind == "rail" then
				bar(high * 0.42, 0.6, 0.45, 0.5)
				bar(high * 0.86, 0.6, 0.45, 0.65)
			elseif kind == "palisade" then
				if i % 2 == 0 then
					bar(high * 0.6, 0.5, 2, 0.7, "bone")
				end
			elseif kind == "panel" then
				bar(high * 0.45, high * 0.62, 0.35, 0.7, "wall")
				bar(high * 0.86, 0.24, 0.5, 0.5, "glow2")
				bar(high * 0.1, 0.4, 0.6, 0.2)
			else
				bar(high * 0.3, 0.3, 0.36, 0.5)
				bar(high * 0.8, 0.3, 0.36, 0.6)
				local iron = kind == "iron"
				local bars = math.floor(span / (if iron then 1.1 else 0.95))
				for k = 0, bars - 1 do
					local x = ((k + 0.5) / bars - 0.5) * span
					local tall = high * (if iron then 1 else between(pen, 0.88, 1))
					block(pen, "detail", v3(if iron then 0.22 else 0.66, tall, 0.22), middle * CFrame.new(x, tall / 2, if iron then 0 else -0.3) * loose(pen, 1.5), tint(pen, tones(pen, role), 0.6, 0.2), role)
					if iron then
						shape(pen, "detail", "Wedge", v3(0.2, 0.6, 0.34), middle * CFrame.new(x, tall + 0.25, 0), tint(pen, tones(pen, role), 0.8), role)
					end
				end
			end
		end
	end
	return Core.close(pen, parent, CFrame.new(points[1]))
end

return Props
