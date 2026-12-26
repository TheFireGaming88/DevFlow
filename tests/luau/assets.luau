-- The parts of Studio that store meshes and pictures, for tests of DevFlow's import: they
-- check what they are given as the documentation of AssetService, EditableMesh and
-- EditableImage says, and keep what was stored to look at it afterwards.
return function(roblox)
	local game, Instance, Vector3, CFrame, Enum = roblox.game, roblox.Instance, roblox.Vector3, roblox.CFrame, roblox.Enum
	local S = { stored = {}, count = 0, fail = {}, limit = nil }
	game.Name, game.PlaceId, game.GameId = "Dino Mine", 11, 22
	game.CreatorId, game.CreatorType = 77, Enum.CreatorType.User
	local Assets = game:GetService("AssetService")

	local Mesh = {}
	Mesh.__index = Mesh
	function Mesh.BatchAdd(self, kind, values)
		local ids = {}
		for i, value in values do
			self.next += 1
			ids[i] = self.next
			local list = self[kind.Name]
			if kind.Name == "Face" then
				assert(#value == 3 and value[1] ~= value[2] and value[2] ~= value[3] and value[1] ~= value[3], "a face needs three different vertices")
				for _, v in value do assert(self.Vertex[v], "no such vertex") end
				self.faces += 1
				assert(self.faces <= 20000, "too many triangles")
			end
			list[self.next] = value
		end
		return ids
	end
	function Mesh.BatchSetFaceAttributes(self, faces, given)
		assert(#faces == #given)
		for i, face in faces do
			assert(self.Face[face], "no such face")
			local kind = if self.Normal[given[i][1]] then "Normal" elseif self.UV[given[i][1]] then "UV" else error("neither normals nor uvs")
			for _, id in given[i] do assert(self[kind][id], "no such " .. kind) end
			self.of[kind][face] = given[i]
		end
	end
	function Mesh.AddBone(self, about)
		for _, b in self.bones do assert(b.Name ~= about.Name, "the bone name is already in use") end
		if about.ParentId then assert(self.bones[about.ParentId], "the parent ID is invalid") end
		self.next += 1
		self.bones[self.next] = about
		return self.next
	end
	function Mesh.SetVertexBones(self, v, bones) assert(self.Vertex[v]) for _, b in bones do assert(self.bones[b], "no such bone") end self.pulls[v] = { bones } end
	function Mesh.SetVertexBoneWeights(self, v, shares) assert(#self.pulls[v][1] == #shares) self.pulls[v][2] = shares end
	function Mesh.RemoveUnused() end
	function Mesh.Destroy(self) self.gone = true end
	rawset(Assets, "CreateEditableMesh", function()
		return setmetatable({ kind = "Mesh", next = 0, faces = 0, Vertex = {}, Normal = {}, UV = {}, Face = {}, of = { Normal = {}, UV = {} }, bones = {}, pulls = {} }, Mesh)
	end)

	local Image = {}
	Image.__index = Image
	function Image.WritePixelsBuffer(self, at, size, pixels)
		assert(at.X == 0 and at.Y == 0 and size.X == self.Size.X and size.Y == self.Size.Y and buffer.len(pixels) == size.X * size.Y * 4, "the buffer has another size")
		self.pixels = pixels
	end
	function Image.Destroy(self) self.gone = true end
	rawset(Assets, "CreateEditableImage", function(_, options)
		assert(options.Size.X <= 1024 and options.Size.Y <= 1024 and options.Size.X >= 1 and options.Size.Y >= 1, "at most 1024 x 1024")
		return setmetatable({ kind = "Image", Size = options.Size }, Image)
	end)

	rawset(Assets, "CreatePlatformContentAsync", function(_, object, kind, options)
		assert(object.kind == kind.Name and not object.gone, "an unsupported pair of object and asset type")
		assert(options.Name and #options.Name <= 50 and #options.Name > 0, "a name")
		local fail = table.remove(S.fail, 1)
		if fail then error(fail, 0) end
		S.count += 1
		local uri = `rbxassetid://{1000 + S.count}&version=1`
		S.stored[uri] = { object = object, name = options.Name, options = options }
		return { Uri = uri }
	end)
	rawset(Assets, "CreateMeshPartAsync", function(_, content, options)
		local mesh = (S.stored[content.Uri] or error("no such asset")).object
		assert(mesh.kind == "Mesh" and options.CollisionFidelity.Kind)
		local low, high = Vector3.new(1e9, 1e9, 1e9), Vector3.new(-1e9, -1e9, -1e9)
		for _, v in mesh.Vertex do
			low = Vector3.new(math.min(low.X, v.X), math.min(low.Y, v.Y), math.min(low.Z, v.Z))
			high = Vector3.new(math.max(high.X, v.X), math.max(high.Y, v.Y), math.max(high.Z, v.Z))
		end
		local part = Instance.new("MeshPart")
		part.Size, part.MeshId, part.CFrame = high - low, content.Uri, CFrame.new()
		return part
	end)
	rawset(Assets, "CreateSurfaceAppearanceAsync", function(_, maps)
		local surface = Instance.new("SurfaceAppearance")
		for name, content in maps do
			assert(table.find({ "ColorMap", "NormalMap", "RoughnessMap", "MetalnessMap", "EmissiveMask" }, name), name)
			assert(S.stored[content.Uri].object.kind == "Image")
			surface[name] = content.Uri
		end
		return surface
	end)

	local History = game:GetService("ChangeHistoryService")
	S.undo = {}
	rawset(History, "TryBeginRecording", function(_, name) table.insert(S.undo, name) return #S.undo end)
	rawset(History, "FinishRecording", function(_, id, how) S.undo[id] ..= `: {how.Name}` end)
	-- The pixel at x, y of a stored picture.
	function S.pixel(uri, x, y)
		local image = S.stored[uri].object
		local out = {}
		for c = 0, 3 do out[c + 1] = buffer.readu8(image.pixels, (y * image.Size.X + x) * 4 + c) end
		return out
	end
	S.Content = { fromUri = function(uri) return { Uri = uri } end }
	return S
end
