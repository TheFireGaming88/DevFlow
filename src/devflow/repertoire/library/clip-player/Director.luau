--!strict
--[[
	Director: plays a cutscene that is plain data, on the client.

	The scene is the one of DevFlow's preview (df.scene), so what was judged as film is what
	plays in the game: shots with a camera, actors with clips and a way to go, and cues for
	sound, effects and light.

	local run = Director.play(sceneJsonOrTable, {
		actors = { hero = heroModel, rival = rivalModel }, -- copies, not the players' own characters
		clips = { ["fight-idle"] = ClipPlayer.load(json), ... },
		origin = stagePart.CFrame, -- the scene's 0, 0, 0
		skip = "Skip", -- the text of the button; nil: no button
		onCue = function(name) ... end,
	})
	run.finished:Wait() -- true at the end, false if it was skipped

	A shot: { long = 1.4, eye, look, angle = 40, roll = 0, shake = 0, sway = 0, late = 0 }.
	eye and look: { x, y, z }, keys { { time in the shot, { x, y, z }, word? } } or a place on an
	actor { of = "hero", joint = "Head", off = { x, y, z } }; angle, roll, shake: a number or keys.
]]

local HttpService = game:GetService("HttpService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local ClipPlayer = require(script.Parent.ClipPlayer)

type Place = any
export type Shot = {
	long: number,
	eye: Place,
	look: Place,
	angle: any?,
	roll: any?,
	shake: any?,
	sway: number?,
	late: number?,
}
export type Actor = { at: { any }?, turn: { any }?, plays: { { any } } }
export type Scene = { shots: { Shot }, actors: { [string]: Actor }, cues: { { any } }?, bars: number? }
export type Options = {
	actors: { [string]: Model },
	clips: { [string]: ClipPlayer.Clip },
	origin: CFrame?,
	skip: string?,
	onCue: ((string) -> ())?,
}
export type Run = { stop: () -> (), finished: RBXScriptSignal }

local Director = {}

local function vector(v: any): Vector3
	return Vector3.new(v[1], v[2], v[3])
end

local function wave(t: number, seed: number): number
	return math.sin(t * 1.13 + seed) * 0.5 + math.sin(t * 2.41 + seed * 2.3) * 0.3 + math.sin(t * 4.7 + seed * 5.1) * 0.12
end

local function number(v: any, t: number, default: number): number
	if type(v) ~= "table" then
		return v or default
	end
	local keys = {}
	for i, key in v do
		keys[i] = { key[1], { key[2], 0, 0 }, key[3] }
	end
	return ClipPlayer.curve(keys, t).X
end

-- Where a scene stands at a time: the shot and the time in it.
function Director.shot(scene: Scene, time: number): (number, number)
	local start = 0
	for i, shot in scene.shots do
		if time < start + shot.long or i == #scene.shots then
			return i, math.min(time - start, shot.long)
		end
		start += shot.long
	end
	return 1, 0
end

function Director.duration(scene: Scene): number
	local total = 0
	for _, shot in scene.shots do
		total += shot.long
	end
	return total
end

-- Black bars above and below, and the button that ends the scene.
local function frame(high: number, skip: string?, ended: () -> ()): ScreenGui
	local gui = Instance.new("ScreenGui")
	gui.Name, gui.IgnoreGuiInset, gui.ResetOnSpawn, gui.DisplayOrder = "Scene", true, false, 1000
	for _, top in { true, false } do
		local bar = Instance.new("Frame")
		bar.BackgroundColor3, bar.BorderSizePixel = Color3.new(0, 0, 0), 0
		bar.Size = UDim2.fromScale(1, high)
		bar.Position = UDim2.fromScale(0, if top then 0 else 1 - high)
		bar.Parent = gui
	end
	if skip then
		local button = Instance.new("TextButton")
		button.Text, button.TextScaled, button.BackgroundTransparency = skip, true, 1
		button.TextColor3, button.TextTransparency = Color3.new(1, 1, 1), 0.25
		button.Font = Enum.Font.GothamMedium
		button.AnchorPoint = Vector2.new(1, 0.5)
		button.Position = UDim2.fromScale(0.97, 1 - math.max(high, 0.08) / 2)
		button.Size = UDim2.fromScale(0.12, 0.045)
		button.Activated:Connect(ended)
		button.Parent = gui
	end
	gui.Parent = Players.LocalPlayer:WaitForChild("PlayerGui")
	return gui
end

function Director.play(source: string | Scene, options: Options): Run
	local scene: Scene = if type(source) == "string" then HttpService:JSONDecode(source) else source
	local origin = options.origin or CFrame.identity
	local camera = workspace.CurrentCamera
	local before = { camera.CameraType, camera.CFrame, camera.FieldOfView }
	local total, time, cue, cues = Director.duration(scene), 0, 1, scene.cues or {}
	local done = Instance.new("BindableEvent")
	local running: { [string]: { next: number, run: ClipPlayer.Run? } } = {}
	local connection: RBXScriptConnection
	local gui: ScreenGui
	local eye, look, last = Vector3.zero, Vector3.zero, 0

	for name in scene.actors do
		assert(options.actors[name], `Director: there is no actor "{name}"`)
		running[name] = { next = 1 }
	end

	local function finish(whole: boolean)
		if not connection.Connected then
			return
		end
		connection:Disconnect()
		gui:Destroy()
		for _, actor in running do
			if actor.run then
				actor.run.stop()
			end
		end
		camera.CameraType, camera.CFrame, camera.FieldOfView = before[1], before[2], before[3]
		done:Fire(whole)
		task.defer(done.Destroy, done)
	end

	local function act()
		for name, actor in scene.actors do
			local model, state = options.actors[name], running[name]
			local at = if actor.at then ClipPlayer.curve(actor.at, time) else Vector3.zero
			local turn = if actor.turn then ClipPlayer.curve(actor.turn, time) else Vector3.zero
			local root = model.PrimaryPart :: BasePart
			local humanoid = model:FindFirstChildOfClass("Humanoid")
			local high = (if humanoid then humanoid.HipHeight else 0) + root.Size.Y / 2
			model:PivotTo(origin * CFrame.new(at) * CFrame.Angles(0, math.rad(turn.Y), 0) * CFrame.new(0, high, 0))
			while actor.plays[state.next] and actor.plays[state.next][1] <= time do
				local clip, speed = options.clips[actor.plays[state.next][2]], actor.plays[state.next][3]
				assert(clip, `Director: there is no clip "{actor.plays[state.next][2]}"`)
				if state.run then
					state.run.stop(0.14)
				end
				state.run = ClipPlayer.play(model, clip, { speed = speed, fade = 0.14 })
				state.next += 1
			end
		end
	end

	local function place(v: Place, t: number): Vector3
		if v.of then
			local part = (options.actors[v.of] :: any):FindFirstChild(v.joint, true) :: BasePart
			return part.Position + origin:VectorToWorldSpace(vector(v.off or { 0, 0, 0 }))
		end
		return origin * (if type(v[1]) == "table" then ClipPlayer.curve(v, t) else vector(v))
	end

	local function step(delta: number)
		time += delta
		while cues[cue] and cues[cue][1] <= time do
			if options.onCue then
				task.spawn(options.onCue, cues[cue][2])
			end
			cue += 1
		end
		if time >= total then
			return finish(true)
		end
		act()
		local index, t = Director.shot(scene, time)
		local shot = scene.shots[index]
		local from, to = place(shot.eye, t), place(shot.look, t)
		-- A cut is at once; inside a shot the camera comes `late` seconds behind, which gives it weight.
		local share = if index ~= last or not shot.late then 1 else 1 - math.exp(-delta / shot.late)
		eye, look, last = eye:Lerp(from, share), look:Lerp(to, share), index
		local far = (look - eye).Magnitude * 0.012 * (shot.sway or 0)
		local hand = Vector3.new(wave(time, 1), wave(time, 4), wave(time, 7)) * far
		local aim = Vector3.new(wave(time * 0.8, 11), wave(time * 0.8, 14), wave(time * 0.8, 17)) * far
		local shake = number(shot.shake, t, 0)
		local jolt = Vector3.new(math.noise(time * 28, 1), math.noise(time * 28, 9), math.noise(time * 28, 17)) * shake * 6
		local roll = number(shot.roll, t, 0) + wave(time, 21) * (shot.sway or 0) * 0.5
		camera.CFrame = CFrame.lookAt(eye + hand + jolt, look + aim + jolt) * CFrame.Angles(0, 0, math.rad(roll))
		camera.FieldOfView = number(shot.angle, t, 40)
	end

	camera.CameraType = Enum.CameraType.Scriptable
	gui = frame(scene.bars or 0.11, options.skip, function()
		finish(false)
	end)
	act() -- everybody stands right before the first picture
	connection = RunService.PreRender:Connect(step)
	return {
		finished = done.Event,
		stop = function()
			finish(false)
		end,
	}
end

return table.freeze(Director)
