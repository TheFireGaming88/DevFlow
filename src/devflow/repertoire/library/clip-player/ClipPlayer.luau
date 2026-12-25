--!strict
--[[
	ClipPlayer: plays animation clips that are plain data on R15 characters.

	The format is the one of DevFlow's preview (df.clip): keys by part name, turns in degrees
	about x, then y, then z, feet that stay where they are put, parts that come late, hit stops
	and named events. Nothing has to be uploaded, which makes it right for cutscenes, bosses and
	trying things out. For what players do all the time (walk, attack), make a KeyframeSequence
	with `toKeyframeSequence`, publish it and play it with an Animator, which replicates.

	local clip = ClipPlayer.load(jsonOrTable)
	local run = ClipPlayer.play(character, clip, { onEvent = function(name) ... end })
	run.stop()          -- blends out
	run.finished:Wait() -- a clip without loop ends by itself
]]

local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")

export type Key = { any } -- { time, { x, y, z }, ease? }; for feet { time, place, turn?, ease? }
export type Clip = {
	name: string?,
	length: number,
	loop: boolean?,
	tracks: { [string]: { turn: { Key }?, at: { Key }? } }?,
	feet: { [string]: { Key } }?,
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

local HIP = 2.1 -- height of the hip joints of the figure the clips are made on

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

function ClipPlayer.load(source: string | Clip): Clip
	local clip: Clip = if type(source) == "string" then HttpService:JSONDecode(source) else source
	assert(type(clip.length) == "number" and clip.length > 0, "ClipPlayer: a clip needs a length")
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

-- The joints of a character as it stands at rest, in studs above the floor.
function ClipPlayer.rig(character: Model): Rig
	local motors, joints = {}, {}
	local parents: { [string]: string } = {}
	for _, joint in character:GetDescendants() do
		if joint:IsA("Motor6D") and joint.Part0 and joint.Part1 then
			motors[joint.Part1.Name] = joint
			parents[joint.Part1.Name] = joint.Part0.Name
		elseif joint:IsA("AnimationConstraint") and joint.Attachment0 and joint.Attachment1 then
			local moved = (joint.Attachment1 :: Attachment).Parent :: BasePart
			motors[moved.Name] = joint
			parents[moved.Name] = ((joint.Attachment0 :: Attachment).Parent :: BasePart).Name
		end
	end
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	assert(humanoid and root and motors.LowerTorso, "ClipPlayer: this is not an R15 character")
	local rest: { [string]: CFrame } = { [root.Name] = CFrame.new(0, humanoid.HipHeight + root.Size.Y / 2, 0) }
	local function place(name: string): CFrame
		if not rest[name] then
			local motor = motors[name]
			local c0 = if motor:IsA("Motor6D") then motor.C0 else motor.Attachment0.CFrame
			local c1 = if motor:IsA("Motor6D") then motor.C1 else motor.Attachment1.CFrame
			local joint = place(parents[name]) * c0
			joints[name] = { parent = parents[name], pivot = joint.Position }
			rest[name] = joint * c1:Inverse()
		end
		return rest[name]
	end
	for name in motors do
		place(name)
	end
	local hip = joints.LeftUpperLeg or joints.LowerTorso
	return { joints = joints, motors = motors, scale = hip.pivot.Y / HIP }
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
	local out: { [string]: CFrame } = {}
	for name, kinds in clip.tracks or {} do
		local turn = if kinds.turn then track(kinds.turn, when(name), length, loop, 2, 3) else Vector3.zero
		local at = if kinds.at then track(kinds.at, when(name), length, loop, 2, 3) else Vector3.zero
		out[name] = CFrame.new(at * rig.scale) * turned(turn)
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
