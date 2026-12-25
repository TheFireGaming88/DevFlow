--!strict
--[[
	Spring: a value that follows its goal with weight, for cameras, doors, recoil and menus.

	local height = Spring.new(0, { frequency = 3, damping = 0.6 })
	height:Aim(10)
	RunService.PreRender:Connect(function(dt)
		part.Position = Vector3.new(0, height:Step(dt), 0)
	end)
	height:Push(-40) -- a knock

	Spring.new works with a number, a Vector2 or a Vector3; Spring.forCFrame with places that
	also turn, always the short way round.

	- frequency: how often a second it would swing. 2 is lazy, 4 lively, 8 tight.
	- damping: below 1 it swings past the goal, at 1 it arrives as fast as it can without
	  passing it, above 1 it creeps.
	- The motion is solved, not added up: it is the same at 30 and at 240 frames a second, and
	  a long frame cannot make it explode.
	- When Settled() is true, stop stepping. For a fixed way from A to B in a fixed time use
	  TweenService.
]]

export type Options = { frequency: number?, damping: number? }
export type Spring<T> = {
	Value: T,
	Velocity: T,
	Goal: T,
	Aim: (self: Spring<T>, goal: T) -> (),
	Push: (self: Spring<T>, velocity: T) -> (),
	Jump: (self: Spring<T>, value: T) -> (),
	Step: (self: Spring<T>, dt: number) -> T,
	Settled: (self: Spring<T>, tolerance: number?) -> boolean,
}
export type CFrameSpring = {
	Value: CFrame,
	Goal: CFrame,
	Aim: (self: CFrameSpring, goal: CFrame) -> (),
	Push: (self: CFrameSpring, velocity: Vector3, spin: Vector3?) -> (),
	Jump: (self: CFrameSpring, value: CFrame) -> (),
	Step: (self: CFrameSpring, dt: number) -> CFrame,
	Settled: (self: CFrameSpring, tolerance: number?) -> boolean,
}

-- How far a spring gets in dt: the new distance is distance * a + velocity * b, the new
-- velocity distance * c + velocity * d. The exact solution of x'' = -2zw x' - w^2 x.
local function solve(
	frequency: number,
	damping: number,
	dt: number
): (number, number, number, number)
	local w = frequency * 2 * math.pi
	if math.abs(damping - 1) < 1e-4 then
		local decay = math.exp(-w * dt)
		return decay * (1 + w * dt), decay * dt, -decay * w * w * dt, decay * (1 - w * dt)
	elseif damping < 1 then
		local swing = w * math.sqrt(1 - damping * damping)
		local decay = math.exp(-damping * w * dt)
		local cos, sin = math.cos(swing * dt), math.sin(swing * dt) / swing
		return decay * (cos + damping * w * sin),
			decay * sin,
			-decay * w * w * sin,
			decay * (cos - damping * w * sin)
	end
	local root = w * math.sqrt(damping * damping - 1)
	local slow, fast = root - damping * w, -root - damping * w
	local a, b, span = math.exp(slow * dt), math.exp(fast * dt), slow - fast
	return (slow * b - fast * a) / span,
		(a - b) / span,
		slow * fast * (b - a) / span,
		(slow * a - fast * b) / span
end

local function checked(options: Options?): (number, number)
	local frequency = options and options.frequency or 4
	local damping = options and options.damping or 1
	assert(frequency > 0, "frequency must be above 0")
	assert(damping >= 0, "damping must be 0 or more")
	return frequency, damping
end

local function length(value: any): number
	return if type(value) == "number" then math.abs(value) else value.Magnitude
end

local SpringClass = {}
SpringClass.__index = SpringClass

function SpringClass.Aim(self: any, goal: any)
	self.Goal = goal
end

function SpringClass.Push(self: any, velocity: any)
	self.Velocity += velocity
end

function SpringClass.Jump(self: any, value: any)
	self.Goal = value
	self.Value = value
	self.Velocity = value - value -- the zero of its kind
end

function SpringClass.Step(self: any, dt: number): any
	local a, b, c, d = solve(self._frequency, self._damping, dt)
	local distance, velocity = self.Value - self.Goal, self.Velocity
	self.Value = self.Goal + distance * a + velocity * b
	self.Velocity = distance * c + velocity * d
	return self.Value
end

function SpringClass.Settled(self: any, tolerance: number?): boolean
	local near = tolerance or 0.001
	return length(self.Value - self.Goal) < near and length(self.Velocity) < near
end

-- The turn between two places as one arrow: its direction is the axis, its length the angle.
local function turnFrom(goal: CFrame, value: CFrame): Vector3
	local axis, angle = (goal.Rotation:Inverse() * value.Rotation):ToAxisAngle()
	return if angle > 1e-6 then axis * angle else Vector3.zero
end

local function turned(goal: CFrame, turn: Vector3): CFrame
	local angle = turn.Magnitude
	return if angle > 1e-6
		then goal.Rotation * CFrame.fromAxisAngle(turn / angle, angle)
		else goal.Rotation
end

local CFrameClass = {}
CFrameClass.__index = CFrameClass

function CFrameClass.Aim(self: any, goal: CFrame)
	-- The turn is kept as seen from the goal, so it has to be told anew for the next one. Its
	-- speed goes half the way along: a rate of axis times angle is not quite a turning speed,
	-- and to the first order this is what keeps the motion as it was.
	self._turn = turnFrom(goal, self.Value)
	local between: CFrame = self.Goal:Lerp(goal, 0.5)
	self._spin = between:VectorToObjectSpace(self.Goal:VectorToWorldSpace(self._spin))
	self.Goal = goal
end

function CFrameClass.Push(self: any, velocity: Vector3, spin: Vector3?)
	self._velocity += velocity
	if spin then
		self._spin += self.Goal:VectorToObjectSpace(spin)
	end
end

function CFrameClass.Jump(self: any, value: CFrame)
	self.Goal, self.Value = value, value
	self._velocity, self._turn, self._spin = Vector3.zero, Vector3.zero, Vector3.zero
end

function CFrameClass.Step(self: any, dt: number): CFrame
	local a, b, c, d = solve(self._frequency, self._damping, dt)
	local goal: CFrame = self.Goal
	local distance: Vector3, velocity: Vector3 = self.Value.Position - goal.Position, self._velocity
	local turn: Vector3, spin: Vector3 = self._turn, self._spin
	self._velocity = distance * c + velocity * d
	self._turn = turn * a + spin * b
	self._spin = turn * c + spin * d
	self.Value = turned(goal, self._turn) + goal.Position + distance * a + velocity * b
	return self.Value
end

function CFrameClass.Settled(self: any, tolerance: number?): boolean
	local near = tolerance or 0.001
	return (self.Value.Position - self.Goal.Position).Magnitude < near
		and self._velocity.Magnitude < near
		and self._turn.Magnitude < near
		and self._spin.Magnitude < near
end

local Spring = {}

function Spring.new<T>(start: T, options: Options?): Spring<T>
	local frequency, damping = checked(options)
	local spring = setmetatable({ _frequency = frequency, _damping = damping }, SpringClass) :: any
	spring:Jump(start)
	return spring
end

function Spring.forCFrame(start: CFrame, options: Options?): CFrameSpring
	local frequency, damping = checked(options)
	local spring = setmetatable({ _frequency = frequency, _damping = damping }, CFrameClass) :: any
	spring:Jump(start)
	return spring
end

return Spring
