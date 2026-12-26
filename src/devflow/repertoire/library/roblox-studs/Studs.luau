--!strict
-- The real Roblox stud: a small square, slightly raised, one for each stud of the grid.
-- Never build studs out of cylinders or balls, and never draw round ones: that is another toy.
--
-- Blocks use the engine's own studs (Enum.SurfaceType.Studs), which need no image at all.
-- Meshes have no such surfaces: paint the stud into their texture (Maya: relief "studs"), or
-- give a mesh of one plain colour the material variant below. Interfaces lay a tile over a frame.

local MaterialService = game:GetService("MaterialService")

local Studs = {}

-- The classic stud as an image, public on the Creator Store: 4 by 4 studs, light on clear.
Studs.CLASSIC = "rbxassetid://18878365966"
-- One stud, drawn for DevFlow (studs.png, studs-normal.png). Import them with studio_upload_images
-- and pass the ids; without them the classic image does the job.
Studs.VARIANT = "RobloxStuds"

export type Look = {
	image: string?, -- the uploaded studs.png; CLASSIC without it
	cells: number?, -- studs along one side of the image: 1 for studs.png, 4 for CLASSIC
	strength: number?, -- 0 clear to 1 full, .85 is a good start on interfaces
	colour: Color3?,
}

local SURFACES = {
	"TopSurface",
	"BottomSurface",
	"LeftSurface",
	"RightSurface",
	"FrontSurface",
	"BackSurface",
}

local function image(look: Look?): (string, number)
	local id = look and look.image
	if id then
		return id, look and look.cells or 1
	end
	return Studs.CLASSIC, 4
end

-- Engine studs on all sides of a block, wedge or corner wedge, or on the sides named.
-- Plastic shows them; SmoothPlastic and the other materials do not.
function Studs.part(part: BasePart, sides: { string }?)
	part.Material = Enum.Material.Plastic
	for _, side in sides or SURFACES do
		(part :: any)[side] = Enum.SurfaceType.Studs
	end
end

-- Every block under root that is large enough to carry a stud. Returns how many it changed.
function Studs.all(root: Instance, smallest: number?): number
	local count, least = 0, smallest or 1
	for _, item in root:GetDescendants() do
		if item:IsA("Part") or item:IsA("WedgePart") or item:IsA("CornerWedgePart") then
			local size = item.Size
			local shown = item.Transparency < 1 and item.Material ~= Enum.Material.Neon
			local flat = if size.X > size.Z then size.Z else size.X
			if shown and math.max(size.Y, flat) >= least and math.max(size.X, size.Z) >= least then
				Studs.part(item)
				count += 1
			end
		end
	end
	return count
end

-- Studs as Texture objects: for a face whose stud should have another size or strength.
function Studs.faces(part: BasePart, pitch: number?, look: Look?)
	local id, cells = image(look)
	for _, face in Enum.NormalId:GetEnumItems() do
		local texture = Instance.new("Texture")
		texture.Name = "Studs"
		texture.Face = face :: Enum.NormalId
		texture.Texture = id
		texture.StudsPerTileU = (pitch or 1) * cells
		texture.StudsPerTileV = (pitch or 1) * cells
		texture.Transparency = 1 - (look and look.strength or 1)
		texture.Color3 = look and look.colour or Color3.new(1, 1, 1)
		texture.Parent = part
	end
end

-- A material variant with raised studs, in the size of the grid, for meshes and unions of one
-- plain colour. It needs the uploaded normal map and must run in Studio (Edit).
function Studs.variant(normal: string, pitch: number?): MaterialVariant
	local old = MaterialService:FindFirstChild(Studs.VARIANT)
	if old then
		old:Destroy()
	end
	local variant = Instance.new("MaterialVariant")
	variant.Name = Studs.VARIANT;
	(variant :: any).BaseMaterial = Enum.Material.Plastic;
	(variant :: any).NormalMap = normal
	variant.StudsPerTile = pitch or 1
	variant.Parent = MaterialService
	return variant
end

function Studs.mesh(mesh: BasePart)
	mesh.Material = Enum.Material.Plastic
	mesh.MaterialVariant = Studs.VARIANT
end

-- Studs over a frame, button or panel. `pitch` is the distance of two studs in pixels (20 to 30
-- on a 1080p screen, smaller on small buttons). The gui object keeps its own colour and gradient.
function Studs.gui(under: GuiObject, pitch: number?, look: Look?): ImageLabel
	local id, cells = image(look)
	local size = (pitch or 24) * cells
	local tile = Instance.new("ImageLabel")
	tile.Name = "Studs"
	tile.BackgroundTransparency = 1
	tile.Size = UDim2.fromScale(1, 1)
	tile.Image = id
	tile.ImageColor3 = look and look.colour or Color3.new(1, 1, 1)
	tile.ImageTransparency = 1 - (look and look.strength or 0.85)
	tile.ScaleType = Enum.ScaleType.Tile
	tile.TileSize = UDim2.fromOffset(size, size)
	tile.ZIndex = under.ZIndex
	tile.Parent = under
	return tile
end

return Studs
