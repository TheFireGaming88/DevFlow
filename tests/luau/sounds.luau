-- SoundKit as a game would use it: takes that change, levels, distance, buses, a change of tune
-- on the bar, ducking, steps by the ground. The stand-in gets a Sound that can play.
local SoundKit = need("SoundKit")
local RunService, SoundService = game:GetService("RunService"), game:GetService("SoundService")
local make, played = Instance.new, {}
Instance.new = function(class, parent)
	local made = make(class, parent)
	if class == "Sound" then
		made.TimePosition, made.TimeLength, made.Volume, made.PlaybackSpeed, made.IsPlaying = 0, 2, 0.5, 1, false
		made.Ended = make("BindableEvent").Event
		if not made.Ended.Once then
			rawset(made.Ended, "Once", function(self, f)
				local connection
				connection = self:Connect(function() connection:Disconnect() f() end)
			end)
		end
		made.Play = function(self) self.IsPlaying = true table.insert(played, self) end
		made.Stop = function(self) self.IsPlaying = false end
	end
	return made
end
make("Terrain").Parent = workspace
workspace:GetChildren()[1].Name = "Terrain"
local clock = 0
os = setmetatable({ clock = function() clock += 0.05 return clock end }, { __index = os })
local loaded = 0
rawset(game:GetService("ContentProvider"), "PreloadAsync", function(_, list) loaded = #list end)
local later = {}
task.delay = function(seconds, f, ...) if seconds <= 0 then f(...) else table.insert(later, { seconds, f, { ... } }) end end
local function pass(seconds)
	for _ = 1, math.ceil(seconds * 60) do
		RunService.Heartbeat:Fire(1 / 60)
		for i = #later, 1, -1 do
			later[i][1] -= 1 / 60
			if later[i][1] <= 0 then local one = table.remove(later, i) one[2](table.unpack(one[3])) end
		end
	end
end

local out = {}
SoundKit.setup({ ["impact-heavy"] = { 1, 2, 3 }, ["ui-click"] = "rbxassetid://9", ["music-battle"] = 20, ["music-cosy"] = 21, ["bed-forest"] = 30, ["step-wood"] = { 40, 41 }, ["step-stone"] = 42 })
SoundKit.preload({ "impact-heavy" })
out.loaded = loaded
assert(SoundKit.play("magic-burst") == nil, "a name without an id is silent, not an error")

-- never the same take twice, never quite the same pitch, always near the level of the file
local twice, pitches, loudest, softest = 0, {}, 0, 9
local before
for _ = 1, 60 do
	local sound = SoundKit.play("impact-heavy", { at = Vector3.new(1, 2, 3) })
	if sound.SoundId == before then twice += 1 end
	before = sound.SoundId
	pitches[sound.PlaybackSpeed] = true
	loudest, softest = math.max(loudest, sound.Volume), math.min(softest, sound.Volume)
	if _ == 1 then out.mode, out.far, out.bus, out.holder = sound.RollOffMode.Name, sound.RollOffMaxDistance, sound.SoundGroup.Name, sound.Parent.Parent.Name end
end
local n = 0
for _ in pitches do n += 1 end
out.twice, out.pitches, out.loudest, out.softest = twice, n, loudest, softest
local terrain = workspace:FindFirstChild("Terrain")
out.voices = #terrain:GetChildren()
for _, sound in table.clone(played) do if sound.IsPlaying then sound.Ended:Fire(sound.SoundId) end end
out.left = #terrain:GetChildren()

-- in the ear, then the player turns the interface down
local click = SoundKit.play("ui-click")
out.click = click.Parent.ClassName
SoundKit.volume("Interface", 0.25)
out.interface = click.SoundGroup.Volume

-- music: fades in, crosses over on the bar with a steady level, and only one is left
SoundKit.music("music-battle")
pass(1)
local battle = SoundService:FindFirstChild("music-battle")
out.battle = battle.Volume
battle.TimePosition = 1.0 -- a bar of 165 beats a minute lasts 1.4545 s
SoundKit.music("music-cosy", { fade = 1, onBar = true })
pass(0.3)
out.waited = battle.Volume
pass(0.7)
local cosy = SoundService:FindFirstChild("music-cosy")
out.power = battle.Volume ^ 2 + cosy.Volume ^ 2
pass(1)
out.cosy, out.gone = cosy.Volume, SoundService:FindFirstChild("music-battle") == nil
local group = cosy.SoundGroup
SoundKit.duck(1, -12)
pass(0.2)
out.ducked = group.Volume
SoundKit.duck(1, -12)
pass(0.05)
out.again = group.Volume
pass(1.2)
out.back = group.Volume
SoundKit.intensity(0, 0.5)
pass(0.6)
out.muffled = group:FindFirstChildOfClass("EqualizerSoundEffect").HighGain
SoundKit.bed("bed-forest")
SoundKit.music(nil, { fade = 0.5 })
pass(1)
out.silent = SoundService:FindFirstChild("music-cosy") == nil
out.bed = SoundService:FindFirstChild("bed-forest") ~= nil

-- steps: by the ground, by the way walked, none in the air
local character, humanoid, body = make("Model"), make("Humanoid"), make("Part")
body.CFrame, body.Parent, humanoid.Parent, character.PrimaryPart = CFrame.new(), character, character, body
humanoid.FloorMaterial = Enum.Material.WoodPlanks
local count = #played
local stop = SoundKit.steps(character)
local function walk(studs) for _ = 1, studs * 4 do body.CFrame = body.CFrame + Vector3.new(0.25, 0, 0) RunService.Heartbeat:Fire(1 / 60) end end
walk(22)
out.steps, out.wood = #played - count, string.find("40 41", string.match(played[#played].SoundId, "%d+")) ~= nil
humanoid.FloorMaterial = Enum.Material.Air
count = #played
walk(22)
out.air = #played - count
humanoid.FloorMaterial = Enum.Material.Brick
walk(6)
out.stone = played[#played].SoundId
stop()
count = #played
walk(22)
out.stopped = #played - count
pass(1)
out.idle = next(RunService.Heartbeat.calls) == nil
return game:GetService("HttpService"):JSONEncode(out)
