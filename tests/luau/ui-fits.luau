-- Does the scene of a style fit a screen? The input is JSON: { theme, screen = { w, h }, input }.
-- Answers with what is wrong, in words, and how much there was to look at.
local UiKit, Scenes = require("UiKit"), require("Scenes")
local how = json.decode(input)
roblox.screen = Vector2.new(how.screen[1], how.screen[2])
if how.input then roblox.services.UserInputService._p.PreferredInput = Enum.PreferredInput[how.input] end
local ids = {}
for name, texture in UiKit.Assets.textures do local file = texture.sheet or name ids[file] = "rbxassetid://" .. file end
local ui = UiKit.new({ parent = roblox.services.PlayerGui, theme = how.theme, textures = ids })
ui.flat = true
local scene = Scenes.show(ui)
for _ = 1, 130 do roblox.pass(1 / 60) end

local wrong, seen = {}, { texts = 0, icons = 0, buttons = 0, windows = 0, strokes = 0 }
local OUTSIDE = { Tag = true, Above = true, Badge = true, Sign = true, Was = true, Header = true, Deep = true } -- may stand over an edge
local ink = ui.theme.letters.ink > 0
local function shown(object)
	while object and object ~= ui.root do
		if object:IsA("GuiObject") and not object._p.Visible then return false end
		object = object._p.Parent
	end
	return true
end
local function says(text) if #wrong < 12 then table.insert(wrong, text) end end
local function look(root, s)
	for _, object in root:GetDescendants() do
		if object:IsA("GuiObject") and shown(object) then
			local at, up = roblox.place(object), object._p.Parent
			if object:IsA("TextLabel") and object._p.Text ~= "" then
				seen.texts += 1
				local stroke = object:FindFirstChildOfClass("UIStroke")
				if ink and not stroke then says(`no outline: {object._p.Text}`) end
				-- the words in their field: the field in the plate it was put on
				local field = up
				local home = field and field._p.Parent
				if home and home._p.Name == "Body" and not OUTSIDE[field._p.Name] and (field._p.Rotation or 0) == 0 then
					local a, b = roblox.place(field), roblox.place(home)
					local free = 14 * s
					if a.x < b.x - free or a.y < b.y - free or a.x + a.w > b.x + b.w + free or a.y + a.h > b.y + b.h + free then says(`leaves its plate: {object._p.Text}`) end
				end
			elseif object:IsA("ImageLabel") and tostring(object._p.Image):find("icons") then
				seen.icons += 1
			elseif object:IsA("TextButton") and object._p.Name == "Plate" then
				seen.buttons += 1
				if how.input == "Touch" and math.min(at.w, at.h) < 32 then says(`too small to touch: {up._p.Name} {math.floor(at.w)} x {math.floor(at.h)}`) end
			end
			if object:FindFirstChildOfClass("UIStroke") then seen.strokes += 1 end
		end
	end
end
if scene.shop and scene.shop.faces then -- a thing in the world: each face on its own part
	for _, face in scene.shop.faces do look(face.root, 1) end
	seen.windows = 1
else
	look(ui.root, ui.scale)
	for _, window in ui.windows do
		seen.windows += 1
		local r = roblox.place(window.frame)
		if r.x < -1 or r.y < -1 or r.x + r.w > roblox.screen.X + 1 or r.y + r.h > roblox.screen.Y + 1 then says(`a window leaves the screen: {window.frame._p.Name} {math.floor(r.x)} {math.floor(r.y)} {math.floor(r.w)} {math.floor(r.h)}`) end
		local cross = roblox.place(window.cross.frame)
		if cross.x + cross.w > roblox.screen.X + 1 or cross.y < -1 then says(`nobody can close {window.frame._p.Name}`) end
	end
end
ui:destroy()
return json.encode({ wrong = wrong, seen = seen })
