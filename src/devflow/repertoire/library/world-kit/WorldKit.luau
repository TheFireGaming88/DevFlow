--!strict
-- WorldKit: one table with everything the modules beside it offer.
--   local kit = require(game.ServerStorage.WorldKit.WorldKit)
--   kit.style("modern-studs", "jungle")   -- how things are built, and on which land
--   kit.light("modern-studs")             -- sun, air, bloom, colour
--   kit.ground(parent, at, {...})         -- then builders, kit.dress and kit.audit
-- Builders take (parent, CFrame, options) and give a Model back.

local Buildings = require(script.Parent.Buildings)
local Core = require(script.Parent.Core)
local Dress = require(script.Parent.Dress)
local Nature = require(script.Parent.Nature)
local Places = require(script.Parent.Places)
local Props = require(script.Parent.Props)
local Styles = require(script.Parent.Styles)

local kit: { [string]: any } = {}
for _, part in { Core, Nature, Props, Buildings, Dress, Places, Styles } :: { any } do
	for key, value in part do
		kit[key] = value
	end
end
kit.style = Styles.use

return kit
