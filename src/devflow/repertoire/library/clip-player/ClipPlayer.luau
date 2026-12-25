--!strict
--[[
	ClipPlayer: plays animation clips that are plain data on R15 characters.

	The format is the one of DevFlow's preview (df.clip): keys by part name, turns in degrees
	about x, then y, then z, feet that stay where they are put, parts that come late, hit stops,
	named events and a style (how it moves between the keys: realistic, anime, cartoon,
	exaggerated, heavy). It moves Motor6Ds, AnimationConstraints and the Bones of a skinned
	mesh, so creatures play clips too. Nothing has to be uploaded, which makes it right for cutscenes, bosses and
	trying things out. For what players do all the time (walk, attack), make a KeyframeSequence
	with `toKeyframeSequence`, publish it and play it with an Animator, which replicates.

	local clip = ClipPlayer.load(jsonOrTable)
	local run = ClipPlayer.play(character, clip, { onEvent = function(name) ... end })
	run.stop()          -- blends out
	run.finished:Wait() -- a clip without loop ends by itself

	local rest = ClipPlayer.loosen(character, { Tail1 = { stiff = 90, drag = 8, fall = 6 } })
	-- on the client: these Bones (hair, cloth, tail) swing behind the body; rest() ends it
]]

local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")

export type Key = { any } -- { time, { x, y, z }, ease? }; for feet { time, place, turn?, ease? }
export type Style = {
	flow: number?, -- seconds by which each joint follows the one it hangs on
	follow: { number }?, -- how fast it swings into a pose, how much it settles, how it winds up
	push: number?, -- how far extremes go beyond the keys
	alive: number?, -- breath in poses that are held
	step: number?, -- pictures a second: 12 looks drawn on twos
}
export type Loose = { stiff: number?, drag: number?, fall: number?, long: number? }
export type Clip = {
	name: string?,
	length: number,
	loop: boolean?,
	tracks: { [string]: { turn: { Key }?, at: { Key }? } }?,
	feet: { [string]: { Key } }?,
	style: (string | Style)?,
	lag: { [string]: number }?,
	stops: { { number } }?,
	events: { { any } }?,
}
export type Rig = {
	joints: { [string]: { parent: string?, pivot: Vector3 } },
	motors: { [string]: any },
	scale: number,
}
export type Options = { speed: number?, fade: number?, onEvent: ((string) -> ())? }
export type Run = { stop: (fade: number?) -> (), finished: RBXScriptSignal }

local ClipPlayer = {}

local HIP = 2.62 -- height of the hip joints of the figure the clips are made on

-- The same numbers as STYLES in the preview (motion.js). Squash and stretch of the whole body is
-- only seen there: the joints of a character do not scale.
ClipPlayer.STYLES = {
	realistic = { flow = 0.03, follow = { 6.5, 0.95, 0.4 }, push = 1, alive = 1 },
	anime = { flow = 0.02, follow = { 9, 0.6, 1.3 }, push = 1.15, alive = 0.8 },
	cartoon = { flow = 0.04, follow = { 4.6, 0.4, 1.1 }, push = 1.2, alive = 1.3 },
	exaggerated = { flow = 0.032, follow = { 5.6, 0.5, 1.4 }, push = 1.3, alive = 1.2 },
	heavy = { flow = 0.05, follow = { 3.6, 0.8, 0.3 }, push = 1.1, alive = 1.6 },
} :: { [string]: Style }

local BREATH = {
	UpperTorso = Vector3.new(2.2, 0, 0),
	Head = Vector3.new(-1.4, 0, 0),
	LeftUpperArm = Vector3.new(1, 0, -1.6),
	RightUpperArm = Vector3.new(1, 0, 1.6),
	LeftLowerArm = Vector3.new(1.4, 0, 0),
	RightLowerArm = Vector3.new(1.4, 0, 0),
}

local EASE: { [string]: (number) -> number } = {
	linear = function(t)
		return t
	end,
	["in"] = function(t)
		return t * t * t
	end,
	out = function(t)
		return 1 - (1 - t) ^ 3
	end,
	inout = function(t)
		return if t < 0.5 then 4 * t ^ 3 else 1 - (2 - 2 * t) ^ 3 / 2
	end,
	back = function(t)
		return 1 + 2.7 * (t - 1) ^ 3 + 1.7 * (t - 1) ^ 2
	end,
	snap = function(t)
		return 1 - (1 - t) ^ 6
	end,
	hold = function()
		return 0
	end,
}

local function slope(p: Key?, q: Key, r: Key?, field: number, axis: number): number
	if not p or not r then
		return 0
	end
	local before = (q[field][axis] - p[field][axis]) / (q[1] - p[1])
	local after = (r[field][axis] - q[field][axis]) / (r[1] - q[1])
	return if before * after <= 0 then 0 else 2 * before * after / (before + after)
end

-- The value of a track at a time. Keys without a word run in one curve that never overshoots.
local function track(keys: { Key }, t: number, length: number, loop: boolean, field: number, word: number): Vector3
	local count = #keys
	local first = keys[1]
	local function value(key: Key): Vector3
		local v = key[field]
		return if v then Vector3.new(v[1], v[2], v[3]) else Vector3.zero
	end
	local function shifted(key: Key, by: number): Key
		local copy = table.clone(key)
		copy[1] += by
		copy[field] = key[field] or { 0, 0, 0 }
		return copy
	end
	local function key(i: number): Key?
		if i >= 1 and i <= count then
			return shifted(keys[i], 0)
		elseif not loop then
			return nil
		elseif i < 1 then
			return if count > 1 then shifted(keys[count + i], -length) else nil
		end
		return shifted(keys[(i - 1) % count + 1], length * ((i - 1) // count))
	end
	if loop and t < first[1] then
		t += length
	end
	if t <= first[1] then
		return value(first)
	end
	local i = count
	while keys[i][1] > t do
		i -= 1
	end
	local a, b = key(i) :: Key, key(i + 1)
	if not b or b[1] - a[1] < 1e-6 then
		return value(a)
	end
	local span = b[1] - a[1]
	local s = (t - a[1]) / span
	local kind = a[word]
	local out = { 0, 0, 0 }
	if kind and kind ~= "smooth" then
		local ease = EASE[kind]
		assert(ease, `ClipPlayer: there is no movement "{kind}"`)
		local w = ease(s)
		for axis = 1, 3 do
			out[axis] = a[field][axis] + (b[field][axis] - a[field][axis]) * w
		end
	else
		local before, after = key(i - 1), key(i + 2)
		for axis = 1, 3 do
			local m0 = slope(before, a, b, field, axis) * span
			local m1 = slope(a, b, after, field, axis) * span
			out[axis] = (2 * s ^ 3 - 3 * s * s + 1) * a[field][axis]
				+ (s ^ 3 - 2 * s * s + s) * m0
				+ (3 * s * s - 2 * s ^ 3) * b[field][axis]
				+ (s ^ 3 - s * s) * m1
		end
	end
	return Vector3.new(out[1], out[2], out[3])
end

local function turned(v: Vector3): CFrame
	return CFrame.Angles(0, 0, math.rad(v.Z)) * CFrame.Angles(0, math.rad(v.Y), 0) * CFrame.Angles(math.rad(v.X), 0, 0)
end

-- Keys { seconds, { x, y, z }, word? } at a time: the same curve for whatever else moves in a scene.
function ClipPlayer.curve(keys: { Key }, time: number): Vector3
	return track(keys, time, math.huge, false, 2, 3)
end

-- Turns as quaternions { x, y, z, w }: they can be averaged and followed without a jump.
type Row = { number }

local function spin(a: Row, b: Row): Row
	return {
		a[4] * b[1] + a[1] * b[4] + a[2] * b[3] - a[3] * b[2],
		a[4] * b[2] - a[1] * b[3] + a[2] * b[4] + a[3] * b[1],
		a[4] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[4],
		a[4] * b[4] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
	}
end

local function quaternion(v: Vector3): Row
	local x, y, z = math.rad(v.X) / 2, math.rad(v.Y) / 2, math.rad(v.Z) / 2
	local zy = spin({ 0, 0, math.sin(z), math.cos(z) }, { 0, math.sin(y), 0, math.cos(y) })
	return spin(zy, { math.sin(x), 0, 0, math.cos(x) })
end

local function near(q: Row, to: Row): Row
	if q[1] * to[1] + q[2] * to[2] + q[3] * to[3] + q[4] * to[4] < 0 then
		return { -q[1], -q[2], -q[3], -q[4] }
	end
	return { q[1], q[2], q[3], q[4] }
end

local function frame(m: Row): CFrame
	local size = math.sqrt(m[1] ^ 2 + m[2] ^ 2 + m[3] ^ 2 + m[4] ^ 2)
	local x, y, z, w = m[1] / size, m[2] / size, m[3] / size, m[4] / size
	return CFrame.fromMatrix(
		Vector3.new(m[5], m[6], m[7]),
		Vector3.new(1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)),
		Vector3.new(2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)),
		Vector3.new(2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y))
	)
end

type Raw = (name: string, time: number) -> (Vector3, Vector3)

-- One joint of a clip worked out once, 120 pictures a second: its keys, then breath, push, and
-- the follow of a second-order system that arrives on time.
local function worked(raw: Raw, name: string, depth: number, style: Style, length: number, loop: boolean): { Row }
	local flow, push, alive = style.flow or 0, style.push or 1, style.alive or 0
	local follow = style.follow or { 8, 1, 0 }
	local count = math.max(2, math.round(length * 120))
	local dt = length / count
	local f = follow[1] / (1 + 0.1 * depth)
	local k1 = follow[2] / (math.pi * f)
	local k3 = follow[3] * follow[2] / (2 * math.pi * f)
	local k2 = math.max((2 * math.pi * f) ^ -2, dt * dt / 2 + dt * k1 / 2, dt * k1)
	local early = flow * (2 - depth) + k1 - k3
	local function row(i: number): number -- 0 to count
		return if loop then i % count else math.clamp(i, 0, count)
	end
	local q: { [number]: Row }, at: { [number]: Vector3 } = {}, {}
	for i = 0, count do
		local t = i * dt + early
		local turn, shift = raw(name, if loop then t % length else math.clamp(t, 0, length))
		q[i], at[i] = quaternion(turn), shift
		if i > 0 then
			q[i] = near(q[i], q[i - 1])
		end
	end
	local breath = BREATH[name]
	if alive ~= 0 and breath then
		local turns, breathing = math.max(1, math.round(length / 3)), {}
		for i = 0, count do
			local a = q[row(i - 6)]
			local b = near(q[row(i + 6)], a)
			local gap = math.sqrt((a[1] - b[1]) ^ 2 + (a[2] - b[2]) ^ 2 + (a[3] - b[3]) ^ 2 + (a[4] - b[4]) ^ 2)
			local calm = alive / (1 + (math.deg(2 * gap / (12 * dt)) / 20) ^ 2)
			local wave = math.sin(2 * math.pi * turns * i / count - depth * 0.5) * calm
			breathing[i] = spin(q[i], quaternion(breath * wave))
		end
		q = breathing
	end
	if push ~= 1 then
		local wide, pushed = math.round(0.28 / dt), {}
		for i = 0, count do
			local v, sum = q[i], { 0, 0, 0, 0 }
			for k = -wide, wide, 3 do
				local c = near(q[row(i + k)], v)
				for j = 1, 4 do
					sum[j] += c[j]
				end
			end
			local size = math.sqrt(sum[1] ^ 2 + sum[2] ^ 2 + sum[3] ^ 2 + sum[4] ^ 2)
			local mean = { sum[1] / size, sum[2] / size, sum[3] / size, sum[4] / size }
			local away = spin({ -mean[1], -mean[2], -mean[3], mean[4] }, v)
			local sine = math.sqrt(away[1] ^ 2 + away[2] ^ 2 + away[3] ^ 2)
			if sine < 1e-5 then
				pushed[i] = v
			else
				local half = math.atan2(sine, away[4])
				local more = half * (1 + (push - 1) * math.max(0, 1 - half / 1.2))
				local s = math.sin(more) / sine
				pushed[i] = spin(mean, { away[1] * s, away[2] * s, away[3] * s, math.cos(more) })
			end
		end
		q = pushed
	end
	local function goal(i: number, to: Row): Row
		local now = near(q[i], to)
		now[5], now[6], now[7] = at[i].X, at[i].Y, at[i].Z
		return now
	end
	local ways: { [number]: Row } = {}
	local y = goal(0, q[0])
	local v, last = { 0, 0, 0, 0, 0, 0, 0 }, table.clone(y)
	for turn = if loop then 0 else 1, 1 do -- a loop runs in once, so that its seam moves too
		for i = 0, if loop then count - 1 else count do
			local now = goal(i, y)
			local was = near(last, now)
			local new, fast = table.create(7), table.create(7)
			for k = 1, 7 do
				local before = if k <= 4 then was[k] else last[k]
				new[k] = y[k] + dt * v[k]
				fast[k] = v[k] + dt * (now[k] + k3 * (now[k] - before) / dt - new[k] - k1 * v[k]) / k2
			end
			y, v, last = new, fast, now
			if turn == 1 then
				ways[i] = y
			end
		end
	end
	if loop then
		ways[count] = ways[0]
	end
	return ways
end

-- Clips with a style, worked out: kept as long as somebody holds the clip.
local ready: { [Clip]: { [string]: { Row } } } = setmetatable({}, { __mode = "k" }) :: any

function ClipPlayer.load(source: string | Clip): Clip
	local clip: Clip = if type(source) == "string" then HttpService:JSONDecode(source) else source
	assert(type(clip.length) == "number" and clip.length > 0, "ClipPlayer: a clip needs a length")
	assert(
		type(clip.style) ~= "string" or ClipPlayer.STYLES[clip.style :: string],
		`ClipPlayer: there is no style "{clip.style}"`
	)
	return clip
end

-- How long a clip lasts, its hit stops included.
function ClipPlayer.duration(clip: Clip): number
	local total = clip.length
	for _, stop in clip.stops or {} do
		total += stop[2]
	end
	return total
end

-- The joints of a character or a creature as it stands at rest, in studs above the floor.
function ClipPlayer.rig(character: Model): Rig
	local motors, joints = {}, {}
	local parents: { [string]: Instance } = {}
	for _, joint in character:GetDescendants() do
		if joint:IsA("Motor6D") and joint.Part0 and joint.Part1 then
			motors[joint.Part1.Name], parents[joint.Part1.Name] = joint, joint.Part0
		elseif joint:IsA("AnimationConstraint") and joint.Attachment0 and joint.Attachment1 then
			local moved = (joint.Attachment1 :: Attachment).Parent :: BasePart
			motors[moved.Name] = joint
			parents[moved.Name] = (joint.Attachment0 :: Attachment).Parent :: BasePart
		elseif joint:IsA("Bone") and not motors[joint.Name] then
			motors[joint.Name], parents[joint.Name] = joint, joint.Parent :: Instance
		end
	end
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	local root = (character:FindFirstChild("HumanoidRootPart") or character.PrimaryPart) :: BasePart
	assert(root and next(motors), "ClipPlayer: this model has no joints, or no PrimaryPart")
	local floor = (if humanoid then humanoid.HipHeight else 0) + root.Size.Y / 2
	local rest: { [string]: CFrame } = {}
	local function place(part: Instance): CFrame
		local name = part.Name
		if not rest[name] then
			local motor = motors[name]
			if not motor then -- nothing moves it: where it stands in the model
				rest[name] = CFrame.new(0, floor, 0) * root.CFrame:ToObjectSpace((part :: BasePart).CFrame)
				return rest[name]
			end
			local c0, c1 = CFrame.identity, CFrame.identity
			if motor:IsA("Motor6D") then
				c0, c1 = motor.C0, motor.C1
			elseif motor:IsA("Bone") then
				c0 = motor.CFrame
			else
				c0, c1 = motor.Attachment0.CFrame, motor.Attachment1.CFrame
			end
			local joint = place(parents[name]) * c0
			joints[name] = { parent = parents[name].Name, pivot = joint.Position }
			rest[name] = joint * c1:Inverse()
		end
		return rest[name]
	end
	for name, motor in motors do
		place(if motor:IsA("Bone") then motor else { Name = name } :: any)
	end
	local hip = joints.LeftUpperLeg
	return { joints = joints, motors = motors, scale = if hip then hip.pivot.Y / HIP else 1 }
end

-- The clip at a time: for every part the CFrame its joint moves by.
function ClipPlayer.sample(clip: Clip, time: number, rig: Rig): { [string]: CFrame }
	local loop, length = clip.loop == true, clip.length
	local total = ClipPlayer.duration(clip)
	local now = if loop then time % total else math.clamp(time, 0, total)
	for _, stop in clip.stops or {} do
		if now <= stop[1] then
			break
		end
		now = if now < stop[1] + stop[2] then stop[1] else now - stop[2]
	end
	local lag = clip.lag or {}
	local function when(name: string): number
		local t = now - (lag[name] or 0)
		return if loop then t % length else math.max(0, t)
	end
	local tracks = clip.tracks or {}
	local function raw(name: string, t: number): (Vector3, Vector3)
		local kinds = tracks[name] or {}
		return if kinds.turn then track(kinds.turn, t, length, loop, 2, 3) else Vector3.zero,
			if kinds.at then track(kinds.at, t, length, loop, 2, 3) else Vector3.zero
	end
	local style = if type(clip.style) == "string" then ClipPlayer.STYLES[clip.style] else clip.style :: Style?
	local out: { [string]: CFrame } = {}
	if style then
		if style.step then
			now = math.floor(now * style.step + 1e-6) / style.step
		end
		local rows = ready[clip]
		if not rows then
			rows = {}
			ready[clip] = rows
		end
		local function add(name: string)
			if not rows[name] then
				local depth, parent = 0, rig.joints[name] and rig.joints[name].parent
				while parent and rig.joints[parent] do
					depth, parent = depth + 1, rig.joints[parent].parent
				end
				rows[name] = worked(raw, name, depth, style, length, loop)
			end
			local ways = rows[name]
			local place = math.min(length, when(name)) / length * #ways
			local i = math.min(#ways - 1, math.floor(place))
			local a = ways[i]
			local b, w, mixed = near(ways[i + 1], a), place - i, table.create(7)
			for k = 1, 7 do
				mixed[k] = a[k] + ((if k <= 4 then b[k] else ways[i + 1][k]) - a[k]) * w
			end
			local pose = frame(mixed)
			out[name] = CFrame.new(pose.Position * rig.scale) * pose.Rotation
		end
		for name in tracks do
			add(name)
		end
		for name in if (style.alive or 0) ~= 0 then BREATH else {} do
			if rig.joints[name] and not out[name] then
				add(name)
			end
		end
	else
		for name in tracks do
			local turn, at = raw(name, when(name))
			out[name] = CFrame.new(at * rig.scale) * turned(turn)
		end
	end
	for side, keys in clip.feet or {} do -- two bones that reach for a place
		local hip = rig.joints[side .. "UpperLeg"].pivot
		local knee = rig.joints[side .. "LowerLeg"].pivot
		local ankle = rig.joints[side .. "Foot"].pivot
		local waist = rig.joints.LowerTorso.pivot
		local t = when(side .. "Foot")
		local place = track(keys, t, length, loop, 2, 4) * rig.scale
		local foot = turned(track(keys, t, length, loop, 3, 4))
		local body = CFrame.new(waist) * (out.LowerTorso or CFrame.identity)
		local goal = place + foot * Vector3.new(0, ankle.Y, 0)
		local l1, l2 = (hip - knee).Magnitude, (knee - ankle).Magnitude
		local way = body:VectorToObjectSpace(goal - body * (hip - waist))
		local far = math.min(way.Magnitude, (l1 + l2) * 0.9995)
		way = way.Unit
		local pole = body:VectorToObjectSpace(foot * Vector3.new(if side == "Left" then -0.12 else 0.12, 0, -1))
		local axis = way:Cross(pole).Unit
		local bend = axis:Cross(way)
		local lean = math.acos(math.clamp((l1 * l1 + far * far - l2 * l2) / (2 * l1 * far), -1, 1))
		local thigh = way * math.cos(lean) + bend * math.sin(lean)
		local shin = (way * far - thigh * l1).Unit
		local upper = CFrame.fromMatrix(Vector3.zero, axis, -thigh, axis:Cross(-thigh))
		local lower = CFrame.fromMatrix(Vector3.zero, axis, -shin, axis:Cross(-shin))
		out[side .. "UpperLeg"] = upper
		out[side .. "LowerLeg"] = upper:Inverse() * lower
		out[side .. "Foot"] = (body.Rotation * lower):Inverse() * foot
	end
	return out
end

function ClipPlayer.play(character: Model, clip: Clip, options: Options?): Run
	local given: Options = options or {}
	local rig = ClipPlayer.rig(character)
	local speed, fade = given.speed or 1, given.fade or 0.12
	local total, loop = ClipPlayer.duration(clip), clip.loop == true
	local done = Instance.new("BindableEvent")
	local time, weight, target, rate = 0, 0, 1, 1 / math.max(fade, 1e-3)
	local events = {}
	for _, event in clip.events or {} do -- in real time, after the hit stops before them
		local at = event[1]
		for _, stop in clip.stops or {} do
			if stop[1] < event[1] then
				at += stop[2]
			end
		end
		table.insert(events, { at = at, name = event[2] })
	end
	local connection: RBXScriptConnection
	local function finish()
		if connection.Connected then
			connection:Disconnect()
			done:Fire()
			task.defer(done.Destroy, done)
		end
	end
	-- After the Animator has written its pose and before physics: ours blends over it.
	connection = RunService.PreSimulation:Connect(function(delta: number)
		if not character.Parent then
			return finish()
		end
		local before = time
		time += delta * speed
		if given.onEvent and target == 1 then
			for _, event in events do
				local at = event.at + (if loop then (before // total) * total else 0)
				if (at >= before and at < time) or (loop and at + total >= before and at + total < time) then
					task.spawn(given.onEvent, event.name)
				end
			end
		end
		if not loop and time >= total - 1 / rate then
			target = 0
		end
		weight = math.clamp(weight + (if target == 1 then 1 else -1) * delta * rate, 0, 1)
		if weight == 0 and target == 0 then
			return finish()
		end
		local smooth = weight * weight * (3 - 2 * weight)
		for name, pose in ClipPlayer.sample(clip, time, rig) do
			local motor = rig.motors[name]
			if motor then
				motor.Transform = motor.Transform:Lerp(pose, smooth)
			end
		end
	end)
	return {
		finished = done.Event,
		stop = function(seconds: number?)
			target, rate = 0, 1 / math.max(seconds or fade, 1e-3)
		end,
	}
end

-- Bones that hang loose (hair, cloth, a tail, ears): each is a weight on a spring at the end of
-- its bone. On the client, for what the camera sees. Gives back the function that ends it.
function ClipPlayer.loosen(model: Model, loose: { [string]: Loose }): () -> ()
	local springs = {}
	for _, bone in model:GetDescendants() do
		local given = bone:IsA("Bone") and loose[bone.Name]
		if given then
			local tip = bone:FindFirstChildWhichIsA("Bone") :: Bone?
			local way = if tip and tip.Position.Magnitude > 1e-3 then tip.Position else -Vector3.yAxis
			local depth, parent = 0, bone.Parent
			while parent and parent:IsA("Bone") do
				depth, parent = depth + 1, parent.Parent
			end
			local spring = { bone = bone, way = way.Unit, long = given.long or way.Magnitude, depth = depth }
			spring.stiff, spring.drag, spring.fall = given.stiff or 120, given.drag or 9, given.fall or 0
			spring.at, spring.fast = nil :: Vector3?, Vector3.zero
			table.insert(springs, spring)
		end
	end
	table.sort(springs, function(a, b)
		return a.depth < b.depth
	end)
	local connection = RunService.PreRender:Connect(function(delta: number)
		local steps = math.max(1, math.ceil(math.min(delta, 0.1) * 240))
		local dt = math.min(delta, 0.1) / steps
		for _, spring in springs do
			local bone = spring.bone
			local above = bone.Parent :: any
			local rest = (if above:IsA("Bone") then above.TransformedWorldCFrame else above.CFrame) * bone.CFrame
			local goal = rest * (spring.way * spring.long)
			local at = spring.at
			if not at or (at - goal).Magnitude > spring.long * 4 then -- new, or moved far at once
				at, spring.fast = goal, Vector3.zero
			end
			for _ = 1, steps do
				local pull = (goal - at) * spring.stiff - Vector3.yAxis * spring.fall
				spring.fast = (spring.fast + pull * dt) / (1 + spring.drag * dt)
				at += spring.fast * dt
			end
			spring.at = at
			local to = rest:PointToObjectSpace(at).Unit
			local axis = spring.way:Cross(to)
			local angle = math.atan2(axis.Magnitude, spring.way:Dot(to))
			bone.Transform = if angle > 1e-4 then CFrame.fromAxisAngle(axis.Unit, angle) else CFrame.identity
		end
	end)
	return function()
		connection:Disconnect()
		for _, spring in springs do
			spring.bone.Transform = CFrame.identity
		end
	end
end

-- The clip as a KeyframeSequence, to publish in Studio and play with an Animator.
function ClipPlayer.toKeyframeSequence(clip: Clip, rig: Rig, fps: number?): KeyframeSequence
	local sequence = Instance.new("KeyframeSequence")
	sequence.Name = clip.name or "Clip"
	sequence.Loop = clip.loop == true
	sequence.Priority = if clip.loop then Enum.AnimationPriority.Movement else Enum.AnimationPriority.Action
	local rate, total = fps or 30, ClipPlayer.duration(clip)
	local steps = math.max(1, math.round(total * rate))
	for step = 0, steps do
		local time = total * step / steps
		-- the last frame of a loop is its first
		local poses = ClipPlayer.sample(clip, if clip.loop and step == steps then 0 else time, rig)
		local keyframe = Instance.new("Keyframe")
		keyframe.Time = time
		local made: { [string]: Pose } = {}
		local function pose(name: string): Pose
			if not made[name] then
				local new = Instance.new("Pose")
				new.Name = name
				new.CFrame = poses[name] or CFrame.identity
				new.Weight = if poses[name] then 1 else 0
				local joint = rig.joints[name]
				if joint and joint.parent then
					pose(joint.parent):AddSubPose(new)
				else
					keyframe:AddPose(new)
				end
				made[name] = new
			end
			return made[name]
		end
		for name in poses do
			pose(name)
		end
		for _, event in clip.events or {} do
			local at = event[1]
			for _, stop in clip.stops or {} do
				at += if stop[1] < event[1] then stop[2] else 0
			end
			if math.round(at / total * steps) == step then
				local marker = Instance.new("KeyframeMarker")
				marker.Name = event[2]
				keyframe:AddMarker(marker)
			end
		end
		sequence:AddKeyframe(keyframe)
	end
	return sequence
end

return table.freeze(ClipPlayer)
