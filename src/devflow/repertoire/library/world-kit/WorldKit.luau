--!strict
-- WorldKit: builds environments out of thousands of blocks that belong together.
--
-- Put WorldKit, Core, Nature and Buildings side by side as ModuleScripts and require WorldKit.
-- Builders take (parent, CFrame, options) and give back a Model. Every option has a default,
-- the same seed builds the same piece, and the front of a piece looks along the LookVector.

local Buildings = require(script.Parent.Buildings)
local Core = require(script.Parent.Core)
local Nature = require(script.Parent.Nature)

export type Ramp = Core.Ramp
export type Light = Core.Light

return {
	-- colour, light, air
	palette = Core.palette,
	ramps = Core.ramps,
	light = Core.light,
	lights = Core.lights,
	air = Core.air,

	-- to write builders of your own in the same way
	open = Core.open,
	close = Core.close,
	block = Core.block,
	tint = Core.tint,
	loose = Core.loose,
	turn = Core.turn,
	limb = Core.limb,
	curve = Core.curve,
	lamp = Core.lamp,

	-- nature
	cliff = Nature.cliff,
	rocks = Nature.rocks,
	basalt = Nature.basalt,
	ground = Nature.ground,
	terrace = Nature.terrace,
	island = Nature.island,
	tree = Nature.tree,
	pine = Nature.pine,
	kelp = Nature.kelp,
	vines = Nature.vines,
	coral = Nature.coral,
	mushroom = Nature.mushroom,
	crystals = Nature.crystals,
	water = Nature.water,
	stream = Nature.stream,
	waterfall = Nature.waterfall,
	lavaPool = Nature.lavaPool,
	cloud = Nature.cloud,
	shafts = Nature.shafts,
	hull = Nature.hull,

	-- buildings
	stairs = Buildings.stairs,
	bridge = Buildings.bridge,
	path = Buildings.path,
	fence = Buildings.fence,
	chain = Buildings.chain,
	cable = Buildings.cable,
	lantern = Buildings.lantern,
	column = Buildings.column,
	arch = Buildings.arch,
	wall = Buildings.wall,
	grave = Buildings.grave,
	house = Buildings.house,
	tower = Buildings.tower,
	sign = Buildings.sign,
	neonBuilding = Buildings.neonBuilding,
	wreck = Buildings.wreck,
}
