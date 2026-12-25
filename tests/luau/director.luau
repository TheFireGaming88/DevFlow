-- The example cutscene from its first picture to its last, then once more, skipped; and a
-- creature with Bones: its clip moves them, its tail swings behind.
local HttpService, RunService = game:GetService("HttpService"), game:GetService("RunService")
local ClipPlayer, Director = need("ClipPlayer"), need("Director")
local given = HttpService:JSONDecode(input)

local function part(name, parent, at)
	local new = Instance.new("Part")
	new.Name, new.Size, new.CFrame, new.Parent = name, Vector3.new(1, 1, 1), at, parent
	return new
end
local function actor()
	local model = Instance.new("Model")
	local root = part("HumanoidRootPart", model, CFrame.new(0, 3, 0))
	model.PrimaryPart = root
	local humanoid = Instance.new("Humanoid")
	humanoid.HipHeight, humanoid.Parent = 2.5, model
	local rest = { HumanoidRootPart = CFrame.new(0, 3, 0) }
	local function joint(name)
		if rest[name] then return end
		local above, at = given.joints[name][1], given.joints[name][2]
		joint(above)
		rest[name] = CFrame.new(at[1], at[2], at[3])
		local motor = Instance.new("Motor6D")
		motor.C0, motor.C1, motor.Transform = rest[above]:Inverse() * rest[name], CFrame.identity, CFrame.identity
		motor.Part0, motor.Part1 = model:FindFirstChild(above), part(name, model, rest[name])
		motor.Parent = model
	end
	for name in given.joints do joint(name) end
	model.Parent = workspace
	return model
end

local Players = game:GetService("Players")
Players.LocalPlayer = Instance.new("Player")
local gui = Instance.new("Folder")
gui.Name, gui.Parent = "PlayerGui", Players.LocalPlayer
local camera = Instance.new("Camera")
camera.CameraType, camera.CFrame, camera.FieldOfView = "Custom", CFrame.new(9, 9, 9), 70
workspace.CurrentCamera = camera

local clips = {}
for name, text in given.clips do clips[name] = ClipPlayer.load(text) end
local out = { cues = {}, shots = 0, ended = {} }
local function start()
	local run = Director.play(given.scene, {
		actors = { hero = actor(), rival = actor() }, clips = clips, origin = CFrame.new(100, 0, 0), skip = "Skip",
		onCue = function(name) table.insert(out.cues, name) end,
	})
	run.finished:Connect(function(whole) table.insert(out.ended, whole) end)
	return run
end
local function frames(count, seen)
	for _ = 1, count do
		RunService.PreSimulation:Fire(1 / 30)
		RunService.PreRender:Fire(1 / 30)
		if seen then seen() end
	end
end
start()
out.shown = #gui:GetChildren()
local last
frames(math.ceil(Director.duration(HttpService:JSONDecode(given.scene)) * 30) + 2, function()
	if last and (camera.CFrame.Position - last).Magnitude > 3 then out.shots += 1 end
	last = camera.CFrame.Position
	if #out.ended == 0 then assert(math.abs(last.X - 100) < 30, "the camera is at the scene") end
end)
local run = start()
frames(20)
run.stop()
out.left, out.back = #gui:GetChildren(), camera.CFrame.Position.X == 9 and camera.FieldOfView == 70

local creature = Instance.new("Model")
local body = part("Body", creature, CFrame.new(0, 2, 0))
creature.PrimaryPart, creature.Parent = body, workspace
local above = body
for i, name in { "Hips", "Tail1", "Tail2" } do
	local bone = Instance.new("Bone")
	bone.Name, bone.CFrame, bone.Transform, bone.Parent = name, CFrame.new(0, 0, if i == 1 then 0 else 1), CFrame.identity, above
	above = bone
end
local hips = body:FindFirstChild("Hips")
ClipPlayer.play(creature, { length = 1, loop = true, style = "cartoon", tracks = { Hips = { turn = { { 0, { 0, 0, 0 } }, { 0.5, { 0, 40, 0 } } } } } })
local widest = 0
frames(60, function() widest = math.max(widest, math.deg(math.acos(math.clamp(hips.Transform.ZVector.Z, -1, 1)))) end)
out.widest = widest

local rest = ClipPlayer.loosen(creature, { Tail1 = { stiff = 90, drag = 8 }, Tail2 = { stiff = 60, drag = 7 } })
local tail, swung = body:FindFirstChild("Hips"):FindFirstChild("Tail1"), 0
frames(5)
for i = 1, 200 do
	if i <= 20 then body.CFrame = CFrame.new(0, 2, 0) * CFrame.Angles(0, math.rad(i * 6), 0) end
	RunService.PreRender:Fire(1 / 30)
	local off = math.deg(math.acos(math.clamp(tail.Transform.ZVector.Z, -1, 1)))
	swung = math.max(swung, off)
	out.settled = off
end
rest()
out.swung = swung
return HttpService:JSONEncode(out)
