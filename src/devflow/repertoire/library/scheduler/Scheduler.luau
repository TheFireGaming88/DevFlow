--!strict
--[[
	Scheduler: long work in small pieces, so that no frame is late.

	local scheduler = Scheduler.new(0.002) -- at most 2 ms of every frame, for all its jobs
	scheduler:Each(tiles, function(tile)
		tile:Build()
	end, function() print("the map stands") end)
	local job = scheduler:Run(function(pause)
		for x = 1, 500 do
			for y = 1, 500 do
				heights[x][y] = math.noise(x / 40, y / 40)
				pause() -- goes on at once while there is time in this frame
			end
		end
	end)
	job:Cancel()

	- Call pause() after every small piece. A single piece that is longer than the budget
	  still makes the frame late: nothing can interrupt it.
	- A job must not wait in another way (task.wait, WaitForChild, a remote): it is ended with
	  a message. Load what it needs first.
	- Jobs take turns. While there is none the scheduler costs nothing.
	- For pure calculation without instances look at Parallel Luau (Actor, task.desynchronize)
	  as well: it uses the other cores.
]]

local RunService = game:GetService("RunService")

export type Pause = () -> ()
export type Job = {
	Done: boolean, -- finished, failed or cancelled
	Problem: string?, -- why it failed
	Cancel: (self: Job) -> (),
}
export type Scheduler = {
	Run: (self: Scheduler, work: (pause: Pause) -> (), whenDone: (() -> ())?) -> Job,
	Each: <T>(
		self: Scheduler,
		list: { T },
		work: (item: T, index: number) -> (),
		whenDone: (() -> ())?
	) -> Job,
	Count: (self: Scheduler) -> number,
	Step: (self: Scheduler) -> (),
	Destroy: (self: Scheduler) -> (),
}

local JobClass = {}
JobClass.__index = JobClass

function JobClass.Cancel(self: any)
	self.Done = true -- the scheduler drops it at its next turn
end

local SchedulerClass = {}
SchedulerClass.__index = SchedulerClass

local function fail(job: any, problem: string)
	job.Done = true
	job.Problem = problem
	warn(`Scheduler: a job failed: {problem}`)
end

-- One turn of a job: until it is over or the time of this frame is used up.
local function turn(job: any)
	job._paused = false
	local ok, problem = coroutine.resume(job._thread)
	if not ok then
		fail(job, debug.traceback(job._thread :: thread, tostring(problem)))
	elseif coroutine.status(job._thread) == "dead" then
		job.Done = true
		if job._whenDone then
			task.spawn(job._whenDone)
		end
	elseif not job._paused and not job.Done then
		fail(job, "it waited for something else than pause()")
	end
end

function SchedulerClass.Step(self: any)
	self._until = os.clock() + self._budget
	local jobs = self._jobs
	repeat
		local job = table.remove(jobs, 1)
		if not job then
			break
		end
		if not job.Done then
			turn(job)
			if not job.Done then
				table.insert(jobs, job) -- the others come first in the next frame
			end
		end
	until os.clock() >= self._until
	if #jobs == 0 and self._connection then
		self._connection:Disconnect()
		self._connection = nil
	end
end

function SchedulerClass.Run(self: any, work: (pause: Pause) -> (), whenDone: (() -> ())?): Job
	local job = setmetatable({ Done = false, Problem = nil, _whenDone = whenDone }, JobClass) :: any
	local function pause()
		assert(coroutine.running() == job._thread, "pause() belongs to the job it was given to")
		if job.Done or os.clock() >= self._until then
			job._paused = true
			coroutine.yield()
		end
	end
	job._thread = coroutine.create(function()
		work(pause)
	end)
	table.insert(self._jobs, job)
	if not self._connection then
		self._connection = RunService.Heartbeat:Connect(function()
			self:Step()
		end)
	end
	return job
end

function SchedulerClass.Each(
	self: any,
	list: { any },
	work: (item: any, index: number) -> (),
	whenDone: (() -> ())?
): Job
	return self:Run(function(pause)
		for index, item in list do
			work(item, index)
			pause()
		end
	end, whenDone)
end

function SchedulerClass.Count(self: any): number
	return #self._jobs
end

function SchedulerClass.Destroy(self: any)
	for _, job in self._jobs do
		job.Done = true
	end
	table.clear(self._jobs)
	if self._connection then
		self._connection:Disconnect()
		self._connection = nil
	end
end

local Scheduler = {}

function Scheduler.new(budget: number?): Scheduler
	local seconds = budget or 0.002
	assert(seconds > 0, "the budget is in seconds and above 0")
	return setmetatable(
		{ _budget = seconds, _until = 0, _jobs = {}, _connection = nil },
		SchedulerClass
	) :: any
end

return Scheduler
