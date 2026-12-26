--!strict
--[[
	World: interfaces with a body. Slabs of parts with a face each, panels that hang before the
	camera and lean with the pointer, bars over heads, items that turn in a window.

	local World = require(script.Parent.World)
	World.shop(ui, { at = CFrame.new(0, 6, 0), title = "SHOP", offers = { ... } })
	World.panel(ui, { size = Vector2.new(900, 620) })

	Everything is built on the client. SurfaceGuis lie in PlayerGui and point at their part
	(Adornee), else buttons in them get no input.
]]

local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")

local Motion = require(script.Parent.Motion)
local UiKit = require(script.Parent.UiKit)

local World = {}

local UNITS = 70 -- units of the interface in one stud

local function part(parent: Instance, name: string, at: CFrame, size: Vector3, colour: string): Part
	local made = Instance.new("Part")
	made.Name, made.Size, made.CFrame, made.Color = name, size, at, Color3.fromHex(colour)
	made.Anchored, made.CanCollide, made.CanTouch = true, false, false
	made.Material = Enum.Material.SmoothPlastic
	made.TopSurface, made.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	made.Parent = parent
	return made
end

-- The front face (-Z) of a part as a board of its own: returns a ui of the same style on it.
function World.face(ui: any, target: BasePart, order: number?): any
	local gui = Instance.new("SurfaceGui")
	gui.Name = target.Name
	gui.Adornee = target
	gui.Face = Enum.NormalId.Front
	gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	gui.PixelsPerStud = UNITS
	gui.LightInfluence = 0 -- the colours of the style, whatever the light of the place
	gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
	gui.ZOffset = order or 0
	gui.MaxDistance = 120
	gui.Parent = ui.gui.Parent
	local face = UiKit.new({ parent = gui, theme = ui.theme, textures = ui.ids, draft = ui.draft, sound = ui.sound, size = Vector2.new(target.Size.X, target.Size.Y) * UNITS })
	target.Destroying:Once(function()
		face:destroy()
		gui:Destroy()
	end)
	return face
end

--[[
	Lets a model or part lean towards the pointer (degrees), with a slow breath for touch and
	gamepad. Returns the function that ends it.
]]
function World.tilt(target: PVInstance, degrees: number?): () -> ()
	local home, by = target:GetPivot(), math.rad(degrees or 5)
	local x, y = 0, 0
	local link: RBXScriptConnection? = nil
	local function stop(): ()
		if link then
			link:Disconnect()
			link = nil
		end
	end
	if Motion.reduced() then
		return stop
	end
	link = RunService.PreRender:Connect(function(passed)
		local camera = workspace.CurrentCamera
		if not camera then
			return
		end
		local wantX, wantY = math.sin(os.clock() * 0.7) * 0.35, math.cos(os.clock() * 0.5) * 0.25
		local view = camera.ViewportSize
		if UserInputService.PreferredInput == Enum.PreferredInput.KeyboardAndMouse and view.X > 0 then
			local mouse = UserInputService:GetMouseLocation()
			wantX, wantY = mouse.X / view.X * 2 - 1, mouse.Y / view.Y * 2 - 1
		end
		local pull = 1 - math.exp(-7 * passed)
		x += (wantX - x) * pull
		y += (wantY - y) * pull
		target:PivotTo(home * CFrame.Angles(-y * by, x * by, 0))
	end)
	target.Destroying:Once(stop)
	return stop
end

-- Square studs of real parts on the front of a part: dear, so a few rows and 160 at most.
function World.studs(target: BasePart, cell: number?, from: Vector2?, to: Vector2?): number
	local step, count = cell or 0.55, 0
	local a, b = from or Vector2.new(0, 0), to or Vector2.new(1, 1) -- shares of the face
	local cols, rows = math.floor((b.X - a.X) * target.Size.X / step), math.floor((b.Y - a.Y) * target.Size.Y / step)
	for j = 1, rows do
		for i = 1, cols do
			if count >= 160 then
				return count
			end
			local x = -target.Size.X / 2 + a.X * target.Size.X + (i - 0.5) * step
			local y = target.Size.Y / 2 - a.Y * target.Size.Y - (j - 0.5) * step
			local stud = part(target, "Stud", target.CFrame * CFrame.new(-x, y, -target.Size.Z / 2 - 0.04), Vector3.new(step * 0.46, step * 0.46, 0.1), "#" .. target.Color:ToHex())
			stud.CastShadow = false
			count += 1
		end
	end
	return count
end

--[[
	A shop that stands in the world: a thick body, a header with cast letters, a plate for each
	offer and a smaller, higher one for its price.
	{ at, title, icon, onClose, offers = { { title, note, icon, paint, price, wide, onBuy } } }
	`wide` offers take a whole row, the others share one by twos. Faces look along -Z of `at`.
]]
function World.shop(ui: any, o: { [string]: any }): any
	local theme = ui.theme
	local thick = theme.depth or { body = 1, plate = 0.25, header = 0.35, button = 0.18 }
	local rows, row = {}, nil :: { any }?
	for _, offer in o.offers do
		if offer.wide or not row or #row == 2 or row[1].wide then
			row = {}
			table.insert(rows, row)
		end
		table.insert(row :: { any }, offer)
	end
	local width, gap, high = o.width or 14, 0.35, 0
	for _, list in rows do
		high += (if list[1].wide then 4.4 else 4.7) + gap
	end
	local head = 2.1
	local tall = high + head + gap
	local model = Instance.new("Model")
	model.Name = o.title or "Shop"
	local base: CFrame = o.at or CFrame.new()
	local paper: { string } = theme.paper
	local body = part(model, "Body", base, Vector3.new(width, tall, thick.body), paper[#paper])
	model.PrimaryPart = body
	local front = -thick.body / 2
	-- x to the right and y down as the reader sees them, from the upper left corner of the slab
	local function plate(name: string, x: number, y: number, w: number, h: number, deep: number, lift: number, colour: string): Part
		return part(model, name, base * CFrame.new(width / 2 - x - w / 2, tall / 2 - y - h / 2, front - lift - deep / 2), Vector3.new(w, h, deep), colour)
	end
	local shop: any = { model = model, plates = {}, faces = {} }
	local function face(target: Part, paint: { string }): (any, any)
		local on = World.face(ui, target)
		table.insert(shop.faces, on)
		return on, on:plate(on.root, { role = "card", paint = paint, lean = 62, grain = 1.7, tall = target.Size.Y * UNITS })
	end

	local hp: { string } = theme.header.paint
	local bar = plate("Header", -0.2, -0.35, width + 0.4, head, thick.header, 0, hp[math.ceil(#hp / 2)])
	local barUi, barPlate = face(bar, hp)
	local left = if o.icon then head * UNITS else 44
	if o.icon then
		barUi:icon(barPlate.body, o.icon, { size = UDim2.fromOffset(head * UNITS * 0.86, head * UNITS * 0.86), position = UDim2.new(0, head * UNITS * 0.55, 0.5, 0) })
	end
	barUi:text(barPlate.body, { text = o.title or "SHOP", style = "title", size = head * UNITS * 0.84, box = UDim2.new(1, -left - head * UNITS, 1, 0), position = UDim2.fromOffset(left, 0) })
	local cp: { string } = theme.close.paint
	local cross = plate("Close", width - 1.75, -0.7, 2.2, 2.2, thick.header, thick.header, cp[math.ceil(#cp / 2)])
	local crossUi = World.face(ui, cross)
	table.insert(shop.faces, crossUi)
	crossUi:iconButton(crossUi.root, { icon = "close-white", paint = cp, side = 2.2 * UNITS, onClick = function()
		if o.onClose then
			o.onClose()
		else
			shop:close()
		end
	end })

	local y = head + gap * 0.6
	for _, list in rows do
		local h = if list[1].wide then 4.4 else 4.7
		local w = if list[1].wide then width - 2 * gap else (width - 3 * gap) / 2
		for i, offer in list do
			local x = gap + (i - 1) * (w + gap)
			local paint = if offer.paint then ui:paint(offer.paint) else theme.card
			local slab = plate(offer.title, x, y, w, h, thick.plate, 0, paint[math.ceil(#paint / 2)])
			local on, sheet = face(slab, paint)
			local art = (if offer.wide then h * 0.92 else h * 0.6) * UNITS
			on:icon(sheet.body, offer.icon or "gift", { size = UDim2.fromOffset(art, art), position = if offer.wide then UDim2.new(1, -art * 0.62, 0.5, 0) else UDim2.fromScale(0.75, 0.62), z = 8 })
			on:sparkles(sheet.body, if offer.wide then { { 0.7, 0.2, 44 }, { 0.93, 0.66, 36 } } else { { 0.36, 0.42, 34 }, { 0.93, 0.4, 40 } })
			on:text(sheet.body, { text = offer.title, style = "number", size = h * UNITS * (if offer.wide then 0.27 else 0.17), box = UDim2.new(if offer.wide then 0.64 else 1, -40, if offer.wide then 0.32 else 0.24, 0), position = UDim2.fromOffset(34, if offer.wide then 16 else 10), paint = if offer.wide then { "#fff89a", "#ffe01f", "#ffb800" } else nil, on = paint })
			if offer.note then
				on:text(sheet.body, { text = offer.note, size = h * UNITS * 0.12, box = UDim2.new(0.6, -40, 0.2, 0), position = UDim2.new(0, 36, 0.36, 0), on = paint })
			end
			local green = ui:paint("good")
			local buy = plate("Buy", x + 0.45, y + h - 1.7, if offer.wide then 4.6 else 3, 1.3, thick.button, thick.plate, green[math.ceil(#green / 2)])
			local buyUi = World.face(ui, buy)
			table.insert(shop.faces, buyUi)
			buyUi:button(buyUi.root, { text = if type(offer.price) == "number" then UiKit.commas(offer.price) else offer.price, icon = offer.currency or "gem", paint = green, size = UDim2.fromOffset(buy.Size.X * UNITS, buy.Size.Y * UNITS), words = 56, onClick = offer.onBuy })
			table.insert(shop.plates, { slab, buy })
		end
		y += h + gap
	end
	model.Parent = o.parent or workspace

	-- It falls in from above, its plates follow from the front.
	local pieces: { { any } } = { { bar, 0.32 }, { cross, 0.55 } }
	for i, pair in shop.plates do
		table.insert(pieces, { pair[1], 0.36 + i * 0.08 })
		table.insert(pieces, { pair[2], 0.55 + i * 0.08 })
	end
	local homes = {}
	for _, piece in pieces do
		homes[piece[1]] = base:ToObjectSpace(piece[1].CFrame)
	end
	local f, z = theme.motion.f, theme.motion.z
	local settled: (() -> ())? = nil
	local function pose(t: number): ()
		local lift = base * CFrame.new(0, (1 - Motion.spring(t, f, z)) * 26, 0)
		body.CFrame = lift
		for _, piece in pieces do
			piece[1].CFrame = lift * homes[piece[1]] * CFrame.new(0, 0, -(1 - Motion.spring(t - piece[2], f * 1.2, z)) * 9)
		end
	end
	local stop = if Motion.reduced() then nil else Motion.run(2.2, function(p)
		pose(p * 2.2)
	end, 0, function()
		pose(100)
		if o.tilt ~= false then
			settled = World.tilt(model, o.tilt or 4)
		end
	end)
	function shop.close(_: any): ()
		if stop then
			stop()
		end
		if settled then
			settled()
		end
		model:Destroy()
	end
	return shop
end

--[[
	A flat interface that hangs in space before the camera and leans with the pointer: menus in the
	editorial style, inventories, a helmet display. Returns a ui to build on.
	{ size = Vector2 in units, distance, lean = { yaw, pitch }, follow = degrees }
	It costs one part and one step a frame. World geometry nearer than `distance` hides it.
]]
function World.panel(ui: any, o: { [string]: any }): any
	local camera = workspace.CurrentCamera :: Camera
	local size: Vector2, distance = o.size or Vector2.new(1000, 700), o.distance or 9
	local board = part(camera, "Panel", CFrame.new(), Vector3.new(size.X / UNITS, size.Y / UNITS, 0.05), "#000000")
	board.Transparency, board.CastShadow, board.CanQuery = 1, false, true
	local face = World.face(ui, board)
	face.gui.AlwaysOnTop = o.onTop ~= false
	local lean = o.lean or ui.theme.tilt or { 12, -3 }
	local follow = if Motion.reduced() then 0 else o.follow or 4
	local x, y, come = 0, 0, if Motion.reduced() then 1 else 0
	local start = os.clock()
	local link = RunService.PreRender:Connect(function(passed)
		local view = camera.ViewportSize
		local wantX, wantY = 0, 0
		if UserInputService.PreferredInput == Enum.PreferredInput.KeyboardAndMouse and view.X > 0 then
			local mouse = UserInputService:GetMouseLocation()
			wantX, wantY = mouse.X / view.X * 2 - 1, mouse.Y / view.Y * 2 - 1
		end
		local pull = 1 - math.exp(-8 * passed)
		x += (wantX - x) * pull
		y += (wantY - y) * pull
		if come < 1 then
			come = if os.clock() - start > 2 then 1 else Motion.spring(os.clock() - start, 1.7, 0.72)
		end
		-- so large that the board fills `fill` of the height, whatever the field of view
		local tall = 2 * distance * math.tan(math.rad(camera.FieldOfView / 2))
		local wide = tall * view.X / math.max(1, view.Y)
		local need = math.max(size.Y / UNITS / tall, size.X / UNITS / wide) / (o.fill or 0.86)
		-- a part shows its front along its -Z: turned round, it looks back at the camera
		board.CFrame = camera.CFrame * CFrame.new(0, 0, -distance * need - (1 - come) * 6) * CFrame.Angles(math.rad(lean[2] - y * follow), math.rad(180 + lean[1] + x * follow - (1 - come) * 34), 0)
	end)
	board.Destroying:Once(function()
		link:Disconnect()
	end)
	face.part = board
	function face.close(_: any): ()
		board:Destroy()
	end
	return face
end

-- Name and health over a head: { name, level, value, max, paint, high }. set(value).
function World.bar(ui: any, target: Instance, o: { [string]: any }): any
	local gui = Instance.new("BillboardGui")
	gui.Name = "Bar"
	gui.Adornee = target :: any
	gui.Size = UDim2.new(5, 40, 1.3, 14) -- grows with nearness, stays readable far away
	gui.StudsOffsetWorldSpace = Vector3.new(0, o.high or 3, 0)
	gui.MaxDistance = o.far or 90
	gui.LightInfluence = 0
	gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
	gui.Parent = ui.gui.Parent
	local on = UiKit.new({ parent = gui, theme = ui.theme, textures = ui.ids, draft = ui.draft, size = Vector2.new(260, 70) })
	on:text(on.root, { text = o.name or "", style = "number", align = "Center", box = UDim2.fromScale(1, 0.52), size = 40 })
	local bar = on:bar(on.root, { value = o.value or o.max or 100, max = o.max or 100, paint = o.paint or "bad", size = UDim2.fromScale(1, 0.34), position = UDim2.fromScale(0, 0.6) })
	local link = target.Destroying:Once(function()
		on:destroy()
		gui:Destroy()
	end)
	return {
		gui = gui,
		set = function(_: any, value: number): ()
			bar:set(value)
		end,
		destroy = function(_: any): ()
			link:Disconnect()
			on:destroy()
			gui:Destroy()
		end,
	}
end

-- A model that turns in a frame: { speed = degrees a second, pitch, near }. The model is copied.
function World.item(parent: GuiObject, model: Model, o: { [string]: any }?): ViewportFrame
	local how: { [string]: any } = o or {}
	local view = Instance.new("ViewportFrame")
	view.Name = model.Name
	view.Size, view.BackgroundTransparency, view.ZIndex = UDim2.fromScale(1, 1), 1, 7
	view.Ambient, view.LightColor = Color3.fromRGB(150, 150, 165), Color3.fromRGB(255, 250, 240)
	view.LightDirection = Vector3.new(-1, -1.4, -0.8)
	local copy = model:Clone()
	copy.Parent = view
	local camera = Instance.new("Camera")
	camera.FieldOfView = 30
	camera.Parent = view
	view.CurrentCamera = camera
	local centre, size = copy:GetBoundingBox()
	local far = size.Magnitude / 2 / math.sin(math.rad(15)) * (how.near or 0.92)
	local pitch = CFrame.Angles(math.rad(how.pitch or -14), 0, 0)
	local stop = Motion.loop(function(t)
		camera.CFrame = CFrame.new(centre.Position) * CFrame.Angles(0, math.rad((how.start or 30) + t * (how.speed or 40)), 0) * pitch * CFrame.new(0, 0, far)
	end)
	view.Destroying:Once(stop)
	view.Parent = parent
	return view
end

return World
