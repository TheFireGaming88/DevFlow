--!strict
--[[
	SoundKit: every sound of a game goes through here, on the client.

	Upload the .ogg files you use (Creator Hub or Studio's Asset Manager), then write their ids:

	local SoundKit = require(ReplicatedStorage.SoundKit)
	SoundKit.setup({
		["impact-heavy"] = { 1001, 1002, 1003 }, -- the takes of one name: they take turns
		["ui-click"] = { 1010, 1011 },
		["music-battle"] = 1020,
	})
	SoundKit.preload({ "impact-heavy", "ui-click" })

	SoundKit.play("impact-heavy", { at = enemy.PrimaryPart })  -- in the world: a part, an attachment or a point
	SoundKit.play("ui-click")                                  -- in the ear
	SoundKit.music("music-battle", { fade = 1.5, onBar = true })
	SoundKit.duck(0.6)                                         -- the music steps back for a blow
	SoundKit.intensity(0.2, 2)                                 -- muffled and low: nobody is fighting
	SoundKit.bed("bed-forest")
	local stop = SoundKit.steps(character)

	The server decides that something happened and tells the clients; each one plays it for itself.
	The files are levelled to one another: leave the volume alone and change a bus instead.
]]

local ContentProvider = game:GetService("ContentProvider")
local RunService = game:GetService("RunService")
local SoundService = game:GetService("SoundService")
local Workspace = game:GetService("Workspace")

export type Ids = { [string]: number | string | { number | string } }
export type Place = BasePart | Attachment | Vector3
export type PlayOptions = {
	at: Place?,
	db: number?, -- louder or softer than the file, in decibels
	pitch: number?, -- semitones
	spread: number?, -- how much takes differ: 1 is half a semitone and 1 dB, 0 is none
	bus: string?,
	near: number?, -- studs: full level up to here
	far: number?, -- studs: silent from here on
	delay: number?, -- seconds
	from: number?, -- seconds into the file
	take: number?,
}
export type MusicOptions = { fade: number?, db: number?, onBar: boolean? }

type Bus = { group: SoundGroup, level: number, fade: number }
type Voice = { sound: Sound, holder: Attachment?, started: number }
type Tune = { name: string, sound: Sound, level: number }

local SoundKit = {}

-- What a kind of sound is by itself: its bus, and from where to where it is heard.
local KINDS: { [string]: { bus: string, near: number, far: number, voices: number, spread: number } } = {
	music = { bus = "Music", near = 0, far = 0, voices = 1, spread = 0 },
	bed = { bus = "Ambience", near = 0, far = 0, voices = 1, spread = 0 },
	ui = { bus = "Interface", near = 0, far = 0, voices = 4, spread = 0.4 },
	sting = { bus = "Interface", near = 0, far = 0, voices = 1, spread = 0 },
	step = { bus = "Effects", near = 5, far = 60, voices = 8, spread = 1.4 },
	explosion = { bus = "Effects", near = 30, far = 700, voices = 4, spread = 1 },
	thunder = { bus = "Effects", near = 60, far = 2000, voices = 2, spread = 1 },
	roar = { bus = "Effects", near = 25, far = 400, voices = 3, spread = 1 },
	other = { bus = "Effects", near = 10, far = 180, voices = 6, spread = 1 },
}
-- Beats a minute, for changes on the bar. Every tune of the kit has four beats in a bar.
SoundKit.tempo = {
	["music-epic"] = 80, ["music-boss"] = 88, ["music-battle"] = 165, ["music-phonk"] = 92.02, ["music-arcade"] = 112.5,
	["music-cute"] = 96, ["music-cosy"] = 85, ["music-tavern"] = 145, ["music-eerie"] = 80, ["music-neon"] = 103,
	["music-comedy"] = 90, ["music-sad"] = 90, ["music-wonder"] = 100, ["music-victory"] = 119.94,
} :: { [string]: number }
-- What the ground sounds like. Everything that is not named sounds like stone.
SoundKit.ground = {
	Grass = "step-grass", LeafyGrass = "step-grass", Ground = "step-dirt", Mud = "step-dirt", Sand = "step-dirt",
	Wood = "step-wood", WoodPlanks = "step-wood", Metal = "step-metal", DiamondPlate = "step-metal", CorrodedMetal = "step-metal",
	Snow = "step-snow", Ice = "step-snow", Glacier = "step-snow", Pebble = "step-gravel", Salt = "step-gravel", Water = "step-water",
} :: { [string]: string }

local ids: { [string]: { string } } = {}
local buses: { [string]: Bus } = {}
local voices: { [string]: { Voice } } = {}
local last: { [string]: { take: number, at: number } } = {}
local idle: { Sound } = {}
local root: SoundGroup? = nil
local filter: EqualizerSoundEffect? = nil
local tune: Tune? = nil
local ambience: Tune? = nil
local random = Random.new()

local function gain(db: number): number
	return 10 ^ (db / 20)
end

local function kindOf(name: string)
	return KINDS[string.match(name, "^%a+") or ""] or KINDS.other
end

-- ----- one clock for every fade -----

local fades: { [any]: { at: number, seconds: number, step: (number) -> (), done: (() -> ())? } } = {}
local clock: RBXScriptConnection? = nil

local function fade(key: any, seconds: number, step: (number) -> (), done: (() -> ())?)
	fades[key] = { at = 0, seconds = math.max(seconds, 1e-3), step = step, done = done }
	if clock then
		return
	end
	clock = RunService.Heartbeat:Connect(function(delta: number)
		for each, one in table.clone(fades) do
			one.at += delta
			local p = math.min(one.at / one.seconds, 1)
			one.step(p)
			if p >= 1 then
				if fades[each] == one then
					fades[each] = nil
				end
				if one.done then
					one.done()
				end
			end
		end
		if next(fades) == nil and clock then
			clock:Disconnect()
			clock = nil
		end
	end)
end

-- ----- buses -----

local function newBus(name: string): Bus
	local group = Instance.new("SoundGroup")
	group.Name, group.Volume, group.Parent = name, 1, root
	local bus = { group = group, level = 1, fade = 1 }
	buses[name] = bus
	return bus
end

local function busOf(name: string): Bus
	if not root then
		local main = Instance.new("SoundGroup")
		main.Name, main.Volume, main.Parent = "SoundKit", 1, SoundService
		root = main
	end
	return buses[name] or newBus(name)
end

local function apply(bus: Bus)
	bus.group.Volume = bus.level * bus.fade
end

-- Names and asset ids. It may be called again with more.
function SoundKit.setup(given: Ids)
	for name, value in given do
		local list = {}
		for _, id in (if type(value) == "table" then value else { value }) :: { number | string } do
			table.insert(list, if type(id) == "number" then `rbxassetid://{id}` else id)
		end
		ids[name] = list
	end
	for _, name in { "Music", "Ambience", "Effects", "Interface" } do
		busOf(name)
	end
end

-- The player's own setting for a bus (Music, Ambience, Effects, Interface or your own), 0 to 1.
function SoundKit.volume(name: string, level: number)
	local bus = busOf(name)
	bus.level = math.clamp(level, 0, 2)
	apply(bus)
end

-- Fetches the files before they are needed. Yields: call it while a loading screen is up.
function SoundKit.preload(names: { string }?)
	local wanted, all = {}, {}
	for name, list in ids do
		if not names or table.find(names, name) then
			for _, id in list do
				local sound = Instance.new("Sound")
				sound.SoundId = id
				table.insert(wanted, sound)
				table.insert(all, sound :: Instance)
			end
		end
	end
	ContentProvider:PreloadAsync(all)
	for _, sound in wanted do
		table.insert(idle, sound)
	end
end

-- ----- effects -----

local function release(list: { Voice }, voice: Voice)
	local index = table.find(list, voice)
	if not index then
		return
	end
	table.remove(list, index)
	voice.sound:Stop()
	-- a sound that sat on a part which is gone went with it, and Roblox locks its parent
	local kept = pcall(function()
		voice.sound.Parent = nil
	end)
	if kept and #idle < 64 then
		table.insert(idle, voice.sound)
	end
	if voice.holder then
		voice.holder:Destroy()
	end
end

local function fresh(id: string): Sound
	for index = #idle, 1, -1 do -- one that already holds this file plays without loading
		if idle[index].SoundId == id then
			return table.remove(idle, index) :: Sound
		end
	end
	local sound = Instance.new("Sound")
	sound.SoundId = id
	return sound
end

-- Plays one take; gives back the Sound, or nil when the name has no id yet or too many of it play.
function SoundKit.play(name: string, given: PlayOptions?): Sound?
	local options: PlayOptions = given or {}
	local list = ids[name]
	if not list or #list == 0 then
		return nil
	end
	if options.delay and options.delay > 0 then
		local later = table.clone(options)
		later.delay = nil
		task.delay(options.delay, SoundKit.play, name, later)
		return nil
	end
	local kind, now = kindOf(name), os.clock()
	local before = last[name]
	if before and now - before.at < 0.03 then
		return nil -- ten hits in one frame are one sound, not ten times the level
	end
	local take = options.take or random:NextInteger(1, #list)
	if not options.take and before and #list > 1 and take == before.take then
		take = take % #list + 1
	end
	last[name] = { take = take, at = now }
	local playing = voices[name] or {}
	voices[name] = playing
	if #playing >= kind.voices then
		release(playing, playing[1]) -- the oldest gives way
	end

	local sound = fresh(list[(take - 1) % #list + 1])
	local loose = (options.spread or 1) * kind.spread
	sound.Volume = gain((options.db or 0) + random:NextNumber(-1, 1) * loose)
	sound.PlaybackSpeed = 2 ^ (((options.pitch or 0) + random:NextNumber(-0.5, 0.5) * loose) / 12)
	sound.SoundGroup = busOf(options.bus or kind.bus).group
	sound.Looped = false
	local voice: Voice = { sound = sound, started = now }
	local at = options.at
	if at then
		sound.RollOffMode = Enum.RollOffMode.InverseTapered -- natural near by, and really silent at the end
		sound.RollOffMinDistance = options.near or math.max(kind.near, 1)
		sound.RollOffMaxDistance = options.far or math.max(kind.far, 60)
		if typeof(at) == "Vector3" then
			local holder = Instance.new("Attachment")
			holder.Name = "SoundKit"
			holder.Parent = Workspace.Terrain
			holder.WorldPosition = at
			voice.holder = holder
			sound.Parent = holder
		else
			sound.Parent = at :: Instance
		end
	else
		sound.Parent = SoundService
	end
	table.insert(playing, voice)
	sound.Ended:Once(function()
		release(playing, voice)
	end)
	sound:Play()
	if options.from then
		sound.TimePosition = options.from
	end
	return sound
end

-- A rising sound ends on the blow: gives back after how many seconds the blow must come.
function SoundKit.rise(name: string, given: PlayOptions?): number
	local sound = SoundKit.play(name, given)
	return if sound and sound.TimeLength > 0 then sound.TimeLength / sound.PlaybackSpeed else 0
end

-- ----- music and ambience -----

local function change(old: Tune?, name: string?, busName: string, options: MusicOptions): Tune?
	local seconds = options.fade or 1.5
	if old and old.name == name then
		return old
	end
	local new: Tune? = nil
	local list = if name then ids[name] else nil
	if name and list and list[1] then
		local sound = Instance.new("Sound")
		sound.Name, sound.SoundId, sound.Looped, sound.Volume = name, list[1], true, 0
		sound.SoundGroup, sound.Parent = busOf(busName).group, SoundService
		new = { name = name, sound = sound, level = gain(options.db or 0) }
	end
	local wait = 0
	local bpm = if old then SoundKit.tempo[old.name] else nil
	if options.onBar and old and bpm then
		local bar = 240 / bpm
		wait = bar - old.sound.TimePosition % bar
	end
	task.delay(wait, function()
		if old then
			local leaving, from = old.sound, old.sound.Volume
			fade(old, seconds, function(p)
				leaving.Volume = from * math.cos(p * math.pi / 2) -- the two together keep the level
			end, function()
				leaving:Destroy()
			end)
		end
		if new then
			local coming, level = new.sound, new.level
			coming:Play()
			fade(new, if old then seconds else math.min(seconds, 0.4), function(p)
				coming.Volume = level * math.sin(p * math.pi / 2)
			end)
		end
	end)
	return new
end

-- Crosses over to another tune, or fades out with nil. `onBar` waits for the next bar.
function SoundKit.music(name: string?, options: MusicOptions?)
	tune = change(tune, name, "Music", options or {})
end

-- The place: a loop of wind, forest, sea ... or nil.
function SoundKit.bed(name: string?, options: MusicOptions?)
	ambience = change(ambience, name, "Ambience", options or { fade = 3 })
end

-- The same tune for calm and for danger: 0 is muffled and low, 1 is all of it.
function SoundKit.intensity(level: number, seconds: number?)
	local bus = busOf("Music")
	if not filter then
		local new = Instance.new("EqualizerSoundEffect")
		new.HighGain, new.MidGain, new.LowGain, new.Parent = 0, 0, 0, bus.group
		filter = new
	end
	local equalizer = filter :: EqualizerSoundEffect
	local high, mid, low = equalizer.HighGain, equalizer.MidGain, equalizer.LowGain
	local less = 1 - math.clamp(level, 0, 1)
	fade("intensity", seconds or 1, function(p)
		equalizer.HighGain = high + (-24 * less - high) * p
		equalizer.MidGain = mid + (-9 * less - mid) * p
		equalizer.LowGain = low + (-3 * less - low) * p
	end)
end

-- Music and ambience step back at once and come back over the end.
function SoundKit.duck(seconds: number?, db: number?)
	local down, length = gain(db or -8), seconds or 0.6
	for _, name in { "Music", "Ambience" } do
		local bus = busOf(name)
		local from = bus.fade
		fade(bus, length, function(p)
			bus.fade = if p < 0.08 then from + (down - from) * p / 0.08 elseif p < 0.4 then down else down + (1 - down) * (p - 0.4) / 0.6
			apply(bus)
		end)
	end
end

-- ----- steps and buttons -----

-- Footsteps by the ground and the way walked, for one character; gives back what stops them.
-- With an animation of your own, call SoundKit.play(SoundKit.under(humanoid), ...) from its markers.
function SoundKit.steps(character: Model, stride: number?): () -> ()
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	local body = character.PrimaryPart
	if not humanoid or not body then
		return function() end
	end
	local own = body:FindFirstChild("Running") -- Roblox's own steps
	if own and own:IsA("Sound") then
		own.Volume = 0
	end
	local way, where = 0, body.Position
	local connection = RunService.Heartbeat:Connect(function()
		local now = body.Position
		local moved = ((now - where) * Vector3.new(1, 0, 1)).Magnitude
		where = now
		if humanoid.FloorMaterial == Enum.Material.Air or moved > 8 then -- in the air, or carried off
			way = 0
			return
		end
		way += moved
		if way >= (stride or 5.5) then
			way = 0
			SoundKit.play(SoundKit.under(humanoid), { at = body })
		end
	end)
	return function()
		connection:Disconnect()
	end
end

-- The name of the step for what a humanoid stands on.
function SoundKit.under(humanoid: Humanoid): string
	return SoundKit.ground[humanoid.FloorMaterial.Name] or "step-stone"
end

-- A button that answers: hover and press.
function SoundKit.button(button: GuiButton, press: string?)
	button.MouseEnter:Connect(function()
		SoundKit.play("ui-hover")
	end)
	button.Activated:Connect(function()
		SoundKit.play(press or "ui-click")
	end)
end

return SoundKit
