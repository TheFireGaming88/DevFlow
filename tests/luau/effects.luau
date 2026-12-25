-- One effect with everything in it, sixty frames a second: it must play its cues in order and
-- leave nothing behind.
local EffectPlayer = need("EffectPlayer")
local RunService, Lighting = game:GetService("RunService"), game:GetService("Lighting")
local HttpService = game:GetService("HttpService")
Lighting.ClockTime = 14
local ring = Instance.new("MeshPart")
ring.Size, ring.Transparency, ring.CFrame = Vector3.new(4, 1, 4), 0, CFrame.new()
local splinters = Instance.new("Folder")
for i = 1, 8 do
	local part = Instance.new("Part")
	part.Size, part.CFrame = Vector3.one * i, CFrame.new(i, 0, 0)
	part.Parent = splinters
end
local target, said = Instance.new("Model"), {}
workspace.CurrentCamera = Instance.new("Camera")
workspace.CurrentCamera.CFrame = CFrame.new()
local before = #workspace:GetChildren()
local here = CFrame.new(0, 5, 0)
local restore = EffectPlayer.cut({ ClockTime = 0 })
EffectPlayer.sequence({
	{ 0.5, function() table.insert(said, "hit") EffectPlayer.impact(0.08, target) EffectPlayer.shake(1, 0.4) EffectPlayer.flash(Color3.new(1, 0, 0), 0.2) end },
	{ 0, function() table.insert(said, "gather") EffectPlayer.mesh(ring, { at = here, from = 3, to = 1, life = 0.5, spin = Vector3.new(0, 90, 0) }) end },
	{ 0.6, function() table.insert(said, "break") EffectPlayer.shatter(splinters, here, { seed = 1, floor = 0 }) EffectPlayer.bolt(Vector3.new(0, 30, 0), here.Position) EffectPlayer.light(here.Position, Color3.new(1, 1, 1), 8, 30, 0.4) end },
})
local most, steps = 0, 0
for _ = 1, 150 do
	RunService.PreRender:Fire(1 / 60)
	if RunService.steps then
		for _, f in RunService.steps do f(1 / 60) steps += 1 end
	end
	most = math.max(most, #workspace:GetDescendants())
end
EffectPlayer.shatter(ring, here, { count = 5, life = 0.2 }) -- a single part: copies of it
assert(#workspace:GetDescendants() >= 5, "copies of one part fly")
for _ = 1, 30 do
	RunService.PreRender:Fire(1 / 60)
end
assert(Lighting.ClockTime == 0, "the cut holds")
restore()
return HttpService:JSONEncode({ said = said, most = most, left = #workspace:GetChildren() - before, films = #Lighting:GetChildren(), marks = #target:GetChildren(), clock = Lighting.ClockTime, running = next(RunService.PreRender.calls) ~= nil, steps = steps, bound = next(RunService.steps) ~= nil })
