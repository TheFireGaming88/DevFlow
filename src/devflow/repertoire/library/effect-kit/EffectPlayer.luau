--!strict
--[[
	EffectPlayer: the building blocks of a cinematic effect, for the client.

	An effect is a list of cues on one clock. Everything that moves is driven by a single
	connection that exists only while something plays, so ten effects cost one update.

	EffectPlayer.sequence({
		{ 0.0, function() EffectPlayer.mesh(fx.Ring, { at = here, from = 6, to = 1, life = 0.8 }) end },
		{ 0.8, function() EffectPlayer.impact(0.08, target) EffectPlayer.shake(1.2, 0.5) end },
		{ 0.88, function() EffectPlayer.shatter(fx.Shards, here, { speed = 40 }) end },
	})

	The server decides that something is hit and fires one event with place and kind; every
	client plays the picture for itself.
]]

local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local Workspace = game:GetService("Workspace")

export type Cue = { any } -- { seconds, () -> () }
export type MeshOptions = {
	at: CFrame,
	life: number,
	from: (number | Vector3)?,
	to: (number | Vector3)?,
	spin: Vector3?, -- degrees over its life
	drift: Vector3?, -- studs a second
	hold: number?, -- share of the life before it fades
	pictures: { string }?, -- a drawn effect: its pictures one after the other on the mesh's Decals
	parent: Instance?,
}
export type ShatterOptions = { speed: number?, spread: Vector3?, gravity: number?, life: number?, count: number?, floor: number?, seed: number? }
export type AuraOptions = { size: number?, offset: Vector3?, rate: number?, glow: number?, colour: Color3? }
export type BoltOptions = { width: number?, jag: number?, branches: number?, life: number?, colour: Color3?, rate: number? }

local EffectPlayer = {}

-- ----- one clock for everything -----

local running: { [(number) -> boolean]: number } = {}
local connection: RBXScriptConnection? = nil

-- Calls `update` with its age in every frame until it gives back false.
local function animate(update: (number) -> boolean)
	running[update] = 0
	if connection then
		return
	end
	connection = RunService.PreRender:Connect(function(delta: number)
		for each, age in table.clone(running) do
			running[each] = age + delta
			local ok, more = pcall(each, age + delta)
			if not ok then
				warn(`EffectPlayer: {more}`)
			end
			if not ok or not more then
				running[each] = nil
			end
		end
		if next(running) == nil and connection then
			connection:Disconnect()
			connection = nil
		end
	end)
end

local function out(p: number): number
	return 1 - (1 - p) ^ 3
end

local function size(value: (number | Vector3)?, base: Vector3): Vector3
	return if typeof(value) == "Vector3" then base * value else base * ((value :: number?) or 1)
end

local function quiet(part: BasePart)
	part.Anchored, part.CanCollide, part.CanTouch, part.CanQuery, part.CastShadow = true, false, false, false, false
end

-- Plays cues in their order; gives back a function that stops those that have not come yet.
function EffectPlayer.sequence(cues: { Cue }): () -> ()
	local sorted = table.clone(cues)
	table.sort(sorted, function(a, b)
		return a[1] < b[1]
	end)
	local upcoming, stopped = 1, false
	animate(function(age)
		while not stopped and sorted[upcoming] and age >= sorted[upcoming][1] do
			upcoming += 1
			sorted[upcoming - 1][2]()
		end
		return not stopped and upcoming <= #sorted
	end)
	return function()
		stopped = true
	end
end

-- One mesh of an effect: fast out, long brake, gone at its own time.
function EffectPlayer.mesh(template: BasePart, options: MeshOptions): BasePart
	local piece = template:Clone()
	quiet(piece)
	local pictures = {}
	for _, child in piece:GetChildren() do
		if child:IsA("Decal") then -- Texture is one of them
			table.insert(pictures, { child, child.Transparency })
		end
	end
	local drawn = options.pictures
	local clear, base = piece.Transparency, template.Size
	local from, to = size(options.from, base), size(options.to, base)
	local spin, drift, hold = options.spin or Vector3.zero, options.drift or Vector3.zero, options.hold or 0.35
	piece.Size, piece.CFrame = from, options.at
	piece.Parent = options.parent or Workspace
	animate(function(age)
		local p = math.min(age / options.life, 1)
		local go, fade = out(p), math.clamp((p - hold) / (1 - hold), 0, 1) ^ 2
		local turn = spin * math.rad(1) * go
		piece.Size = from:Lerp(to, go)
		piece.CFrame = (options.at + drift * age) * CFrame.Angles(turn.X, turn.Y, turn.Z)
		if #pictures == 0 then
			piece.Transparency = clear + (1 - clear) * fade
		end
		for _, picture in pictures do
			if drawn then -- it ends by itself, in ink
				(picture[1] :: Decal).Texture = drawn[math.min(#drawn, math.floor(p * #drawn) + 1)]
			else
				picture[1].Transparency = picture[2] + (1 - picture[2]) * fade
			end
		end
		if p >= 1 then
			piece:Destroy()
		end
		return p < 1
	end)
	return piece
end

-- A drawn aura around a character: two sheets of 4 x 4 pictures from pages/sheet.html, one burning
-- behind the body and one with a few flames before it. Gives back the function that ends it.
function EffectPlayer.aura(character: Model, back: string, front: string?, options: AuraOptions?): () -> ()
	local given: AuraOptions = options or {}
	local root = (character:FindFirstChild("HumanoidRootPart") or character.PrimaryPart) :: BasePart
	local place = Instance.new("Attachment")
	place.Name, place.Position = "Aura", given.offset or Vector3.new(0, 1.6, 0)
	place.Parent = root
	local flames = {}
	for i, texture in { back, front } :: { string } do
		local flame = Instance.new("ParticleEmitter")
		flame.Texture = texture
		flame.FlipbookLayout, flame.FlipbookMode = Enum.ParticleFlipbookLayout.Grid4x4, Enum.ParticleFlipbookMode.Loop
		flame.FlipbookFramerate = NumberRange.new(given.rate or 12) -- on twos, as it is drawn
		flame.Orientation = Enum.ParticleOrientation.FacingCameraWorldUp
		-- One picture that stays: a second one comes only when the first has gone.
		flame.Rate, flame.Lifetime, flame.Speed = 0, NumberRange.new(600), NumberRange.new(0)
		flame.Rotation, flame.RotSpeed, flame.LockedToPart = NumberRange.new(0), NumberRange.new(0), true
		flame.Size = NumberSequence.new(given.size or 9.5)
		flame.Color = ColorSequence.new(given.colour or Color3.new(1, 1, 1))
		flame.LightEmission, flame.LightInfluence, flame.Brightness = 0.35, 0, given.glow or 1.6
		flame.ZOffset = if i == 1 then -1.2 else 1.2
		flame.Parent = place
		flame:Emit(1)
		flames[i] = flame
	end
	return function()
		for _, flame in flames do
			flame:Clear()
		end
		place:Destroy()
	end
end

-- Impact frame: the world loses its colour, the subject turns into a cut-out. Keep it under 0.1 s.
function EffectPlayer.impact(seconds: number, subject: Model?)
	local film = Instance.new("ColorCorrectionEffect")
	film.Saturation, film.Contrast, film.Brightness = -1, 4, 0.35
	film.Parent = Lighting
	local cut: Highlight? = nil
	if subject then
		local new = Instance.new("Highlight")
		new.FillColor, new.OutlineColor, new.FillTransparency = Color3.new(0, 0, 0), Color3.new(1, 1, 1), 0
		new.Adornee = subject
		new.Parent = subject
		cut = new
	end
	animate(function(age)
		if age < seconds then
			local swapped = age > seconds / 2 -- first white on black, then black on white
			film.Brightness = if swapped then -0.35 else 0.35
			if cut then
				cut.FillColor = if swapped then Color3.new(1, 1, 1) else Color3.new(0, 0, 0)
			end
			return true
		end
		film:Destroy()
		if cut then
			cut:Destroy()
		end
		return false
	end)
end

-- A flash that fades: strongest in its first frame.
function EffectPlayer.flash(colour: Color3, seconds: number, power: number?)
	local film = Instance.new("ColorCorrectionEffect")
	film.Parent = Lighting
	animate(function(age)
		local left = math.max(0, 1 - age / seconds) ^ 2
		film.Brightness = (power or 0.6) * left
		film.TintColor = Color3.new(1, 1, 1):Lerp(colour, left)
		if left <= 0 then
			film:Destroy()
		end
		return left > 0
	end)
end

local shakes: { { power: number, left: number, long: number } } = {}

-- Shakes the camera: power in studs, under 0.6 s for a hit. Several add up.
function EffectPlayer.shake(power: number, seconds: number)
	table.insert(shakes, { power = power, left = seconds, long = seconds })
	if #shakes > 1 then
		return
	end
	local name, time = "EffectPlayerShake", 0
	RunService:BindToRenderStep(name, Enum.RenderPriority.Camera.Value + 1, function(delta: number)
		local total = 0
		time += delta
		for i = #shakes, 1, -1 do
			local one = shakes[i]
			one.left -= delta
			if one.left <= 0 then
				table.remove(shakes, i)
			else
				total += one.power * (one.left / one.long) ^ 2
			end
		end
		local camera = Workspace.CurrentCamera
		if camera then
			local x, y = math.noise(time * 22, 1) * total, math.noise(time * 22, 9) * total
			camera.CFrame *= CFrame.new(x, y, 0) * CFrame.Angles(0, 0, math.rad(math.noise(time * 18, 5) * total * 2))
		end
		if #shakes == 0 then
			RunService:UnbindFromRenderStep(name)
		end
	end)
end

-- A lamp that jumps up and falls.
function EffectPlayer.light(at: Vector3, colour: Color3, power: number, reach: number, seconds: number)
	local holder = Instance.new("Part")
	quiet(holder)
	holder.Transparency, holder.Size, holder.Position = 1, Vector3.one * 0.2, at
	local lamp = Instance.new("PointLight")
	lamp.Color, lamp.Range, lamp.Brightness = colour, reach, power
	lamp.Parent = holder
	holder.Parent = Workspace
	animate(function(age)
		local left = math.max(0, 1 - age / seconds)
		lamp.Brightness = power * left * left
		if left <= 0 then
			holder:Destroy()
		end
		return left > 0
	end)
end

-- Throws the parts of `pieces` (splinters, stones, a broken copy of a model) without physics; of a
-- single part it throws `count` copies (14).
function EffectPlayer.shatter(pieces: Instance, at: CFrame, options: ShatterOptions?)
	local o: ShatterOptions = options or {}
	local dice, thrown = Random.new(o.seed or os.clock() * 1000), {}
	local folder = Instance.new("Folder")
	folder.Name = "Shatter"
	local spread, speed, life = o.spread or Vector3.one, o.speed or 30, o.life or 1.2
	local sources = pieces:GetDescendants()
	if pieces:IsA("BasePart") then
		sources = table.create(o.count or 14, pieces)
	end
	for _, source in sources do
		if source:IsA("BasePart") and #thrown < (o.count or 60) then
			local piece = source:Clone()
			quiet(piece)
			local way = Vector3.new(dice:NextNumber(-1, 1), dice:NextNumber(0.1, 1.2), dice:NextNumber(-1, 1)) * spread
			piece.CFrame = at * source.CFrame.Rotation
			piece.Parent = folder
			table.insert(thrown, {
				part = piece,
				size = piece.Size,
				from = piece.CFrame,
				way = way * speed * dice:NextNumber(0.4, 1),
				spin = Vector3.new(dice:NextNumber(-9, 9), dice:NextNumber(-9, 9), dice:NextNumber(-9, 9)),
				life = life * dice:NextNumber(0.6, 1),
			})
		end
	end
	folder.Parent = Workspace
	local gravity, floor = o.gravity or 60, o.floor or -math.huge
	animate(function(age)
		local alive = false
		for _, one in thrown do
			local left = 1 - age / one.life
			if left > 0 then
				alive = true
				local slow = (1 - math.exp(-1.5 * age)) / 1.5
				local place = one.from.Position + one.way * slow - Vector3.new(0, 0.5 * gravity * age * age, 0)
				place = Vector3.new(place.X, math.max(place.Y, floor), place.Z)
				local turn = one.spin * slow
				one.part.CFrame = CFrame.new(place) * one.from.Rotation * CFrame.Angles(turn.X, turn.Y, turn.Z)
				one.part.Size = one.size * math.min(1, left * 4)
			elseif one.part.Parent then
				one.part.Parent = nil
			end
		end
		if not alive then
			folder:Destroy()
		end
		return alive
	end)
end

-- Lightning made of thin neon parts; it strikes anew `rate` times a second.
function EffectPlayer.bolt(from: Vector3, to: Vector3, options: BoltOptions?)
	local o: BoltOptions = options or {}
	local width, jag, life, rate = o.width or 0.5, o.jag or 0.16, o.life or 0.25, o.rate or 20
	local folder, dice = Instance.new("Folder"), Random.new()
	folder.Name = "Bolt"
	folder.Parent = Workspace
	local pool: { Part }, used = {}, 0
	local function segment(a: Vector3, b: Vector3, thick: number)
		used += 1
		local part = pool[used]
		if not part then
			part = Instance.new("Part")
			quiet(part)
			part.Material, part.Color = Enum.Material.Neon, o.colour or Color3.fromRGB(190, 220, 255)
			part.Parent = folder
			pool[used] = part
		end
		part.Size = Vector3.new(thick, thick, (b - a).Magnitude + thick * 0.5)
		part.CFrame = CFrame.lookAt((a + b) / 2, b)
	end
	local function line(a: Vector3, b: Vector3, bend: number, thick: number, steps: number): { Vector3 }
		local row = { a, b }
		for step = 1, steps do
			local finer = { row[1] }
			local far = (b - a).Magnitude * bend * 0.55 ^ step
			for i = 2, #row do
				local off = Vector3.new(dice:NextNumber(-1, 1), dice:NextNumber(-1, 1), dice:NextNumber(-1, 1)) * far
				table.insert(finer, (row[i - 1] + row[i]) / 2 + off)
				table.insert(finer, row[i])
			end
			row = finer
		end
		for i = 2, #row do
			segment(row[i - 1], row[i], thick)
		end
		return row
	end
	local last = -1
	animate(function(age)
		local left = 1 - age / life
		if left <= 0 then
			folder:Destroy()
			return false
		end
		if math.floor(age * rate) ~= last then
			last, used = math.floor(age * rate), 0
			local main = line(from, to, jag, width * left, 5)
			for _ = 1, o.branches or 3 do
				local start = main[dice:NextInteger(4, #main - 4)]
				local side = Vector3.new(dice:NextNumber(-1, 1), dice:NextNumber(-0.6, 0.6), dice:NextNumber(-1, 1))
				line(start, start + ((to - from) * 0.25 + side * (to - from).Magnitude * 0.18), jag * 1.3, width * left * 0.4, 3)
			end
			for i = used + 1, #pool do
				pool[i].Size, pool[i].CFrame = Vector3.one * 0.05, CFrame.new(from)
			end
		end
		return true
	end)
end

-- A cut to another light: sets the given properties of Lighting and gives back how to return.
function EffectPlayer.cut(look: { [string]: any }): () -> ()
	local before, light = {}, Lighting :: any
	for name, value in look do
		before[name] = light[name]
		light[name] = value
	end
	local back = false
	return function()
		if not back then
			back = true
			for name, value in before do
				light[name] = value
			end
		end
	end
end

return table.freeze(EffectPlayer)
