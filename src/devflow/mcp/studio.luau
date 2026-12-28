--!nocheck
-- What DevFlow runs inside Roblox Studio, through `execute_luau` of Studio's own MCP server.
-- Every call is this file and one job. Data comes first, in pieces, as StringValues in
-- ServerStorage; a job turns them into a mesh or a picture, stores that as an asset of the
-- game's owner and gives back its address, so that the place holds real MeshParts.
local Assets = game:GetService("AssetService")
local Storage = game:GetService("ServerStorage")
local Http = game:GetService("HttpService")
local BOX = "DevFlowTransfer"
local BIGGEST = 1024 -- pixels of an EditableImage
local job = {}

-- Studio stops a script that never lets go. `often` is for the innermost loops.
local started, calls = os.clock(), 0
local function breathe(often)
	calls += 1
	if often and calls % 4096 ~= 0 then return end
	if os.clock() - started > 0.15 then
		task.wait()
		started = os.clock()
	end
end

local function box()
	local found = Storage:FindFirstChild(BOX)
	if not found then
		found = Instance.new("Folder")
		found.Name = BOX
		found.Archivable = false -- never saved with the place
		found.Parent = Storage
	end
	return found
end

-- The bytes that came for `name`, all pieces in order.
local function bytes(name)
	local pieces, total = {}, 0
	local from = box():FindFirstChild(name) or error(`nothing came for {name}`)
	for i = 1, from:GetAttribute("Pieces") do
		local piece = from:FindFirstChild(tostring(i)) or error(`piece {i} of {name} is missing`)
		pieces[i] = piece.Value
		total += #piece.Value
	end
	local text = buffer.fromstring(table.concat(pieces))
	local ok, service = pcall(function() return game:GetService("EncodingService") end)
	if ok and service then
		local fine, out = pcall(function() return service:Base64Decode(text) end)
		if fine and type(out) == "buffer" then
			return out
		end
	end
	local value = {}
	for i, c in { string.byte("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/", 1, -1) } do
		value[c] = i - 1
	end
	local size = total // 4 * 3
	while total > 0 and buffer.readu8(text, total - 1) == 61 do
		total -= 1
		size -= 1
	end
	local out, at = buffer.create(size), 0
	for i = 0, total - 1, 4 do
		local bits = 0
		for k = 0, 3 do
			bits = bits * 64 + (if i + k < total then value[buffer.readu8(text, i + k)] else 0)
		end
		for k = 2, 0, -1 do
			if at < size then
				buffer.writeu8(out, at, bits // 256 ^ k % 256)
				at += 1
			end
		end
		breathe(true)
	end
	return out
end

-- PNG: the pieces of the file, unpacked and with its row filters undone, as RGBA bytes.
local ORDER = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 }
local function codes(lengths, count)
	local longest = 0
	for i = 0, count - 1 do longest = math.max(longest, lengths[i] or 0) end
	local look, code, full = {}, 0, bit32.lshift(1, longest)
	for size = 1, longest do
		for symbol = 0, count - 1 do
			if lengths[symbol] == size then
				local turned, c = 0, code
				for _ = 1, size do
					turned = turned * 2 + c % 2
					c //= 2
				end
				for slot = turned, full - 1, bit32.lshift(1, size) do look[slot] = symbol * 16 + size end
				code += 1
			end
		end
		code *= 2
	end
	return look, longest
end

local function inflate(from, size)
	local out, at = buffer.create(size), 0
	local place, hold, left, ends = 2, 0, 0, buffer.len(from) -- two bytes of zlib's own
	local function need(n)
		while left < n do
			hold += (if place < ends then buffer.readu8(from, place) else 0) * 2 ^ left
			place += 1
			left += 8
		end
	end
	local function take(n)
		if n == 0 then return 0 end
		need(n)
		local v = hold % 2 ^ n
		hold = hold // 2 ^ n
		left -= n
		return v
	end
	local function symbol(look, longest)
		need(longest)
		local found = look[hold % 2 ^ longest] or error("the picture is damaged")
		local n = found % 16
		hold = hold // 2 ^ n
		left -= n
		return found // 16
	end
	repeat
		local last, kind = take(1), take(2)
		if kind == 0 then
			take(left % 8)
			local n = take(16)
			take(16)
			for _ = 1, n do
				buffer.writeu8(out, at, take(8))
				at += 1
			end
		else
			local sizes, count, far = {}, 288, 30
			local ways = {}
			if kind == 1 then
				for i = 0, 287 do sizes[i] = if i < 144 then 8 elseif i < 256 then 9 elseif i < 280 then 7 else 8 end
				for i = 0, 29 do ways[i] = 5 end
			else
				count, far = take(5) + 257, take(5) + 1
				local short = {}
				for i = 1, take(4) + 4 do short[ORDER[i]] = take(3) end
				local look, longest = codes(short, 19)
				local all, i = {}, 0
				while i < count + far do
					local s = symbol(look, longest)
					local value, times = s, 1
					if s == 16 then value, times = all[i - 1], 3 + take(2)
					elseif s == 17 then value, times = 0, 3 + take(3)
					elseif s == 18 then value, times = 0, 11 + take(7) end
					for _ = 1, times do
						all[i] = value
						i += 1
					end
				end
				for k = 0, count - 1 do sizes[k] = all[k] end
				for k = 0, far - 1 do ways[k] = all[count + k] end
			end
			local look, longest = codes(sizes, count)
			local further, most = codes(ways, far)
			while true do
				local s = symbol(look, longest)
				if s < 256 then
					buffer.writeu8(out, at, s)
					at += 1
				elseif s == 256 then
					break
				else
					local n
					if s < 265 then n = s - 254
					elseif s == 285 then n = 258
					else
						local more = (s - 261) // 4
						n = (4 + (s - 261) % 4) * 2 ^ more + 3 + take(more)
					end
					local d = symbol(further, most)
					local back
					if d < 4 then back = d + 1
					else
						local more = d // 2 - 1
						back = (2 + d % 2) * 2 ^ more + 1 + take(more)
					end
					if back >= n then
						buffer.copy(out, at, out, at - back, n)
						at += n
					else
						for _ = 1, n do
							buffer.writeu8(out, at, buffer.readu8(out, at - back))
							at += 1
						end
					end
				end
				breathe(true)
			end
		end
	until last == 1
	return out
end

local CHANNELS = { [0] = 1, [2] = 3, [3] = 1, [4] = 2, [6] = 4 }
local function picture(file)
	local function long(at) return bit32.byteswap(buffer.readu32(file, at)) end
	local wide, high, depth, kind = long(16), long(20), buffer.readu8(file, 24), buffer.readu8(file, 25)
	if buffer.readu8(file, 28) ~= 0 then error("save the picture without interlacing") end
	local parts, total, palette, clear = {}, 0, nil, nil
	local at = 8
	while at < buffer.len(file) do
		local size, name = long(at), buffer.readstring(file, at + 4, 4)
		if name == "IDAT" then
			table.insert(parts, { at + 8, size })
			total += size
		elseif name == "PLTE" then palette = at + 8
		elseif name == "tRNS" then clear = { at + 8, size }
		elseif name == "IEND" then break end
		at += size + 12
	end
	local packed, put = buffer.create(total), 0
	for _, p in parts do
		buffer.copy(packed, put, file, p[1], p[2])
		put += p[2]
	end
	local channels = CHANNELS[kind]
	local row = math.ceil(wide * channels * depth / 8)
	local step = math.max(1, channels * depth // 8)
	local raw = inflate(packed, (row + 1) * high)
	for y = 0, high - 1 do
		local line = y * (row + 1) + 1
		local filter = buffer.readu8(raw, line - 1)
		local above = if y > 0 then line - row - 1 else nil
		if filter ~= 0 then
			for x = 0, row - 1 do
				local left = if x >= step then buffer.readu8(raw, line + x - step) else 0
				local up = if above then buffer.readu8(raw, above + x) else 0
				local guess
				if filter == 1 then guess = left
				elseif filter == 2 then guess = up
				elseif filter == 3 then guess = (left + up) // 2
				else
					local corner = if above and x >= step then buffer.readu8(raw, above + x - step) else 0
					local p = left + up - corner
					local a, b, c = math.abs(p - left), math.abs(p - up), math.abs(p - corner)
					guess = if a <= b and a <= c then left elseif b <= c then up else corner
				end
				buffer.writeu8(raw, line + x, (buffer.readu8(raw, line + x) + guess) % 256)
			end
		end
		breathe()
	end
	local out, seen = buffer.create(wide * high * 4), 0
	for y = 0, high - 1 do
		local line = y * (row + 1) + 1
		local function sample(i)
			if depth == 8 then return buffer.readu8(raw, line + i)
			elseif depth == 16 then return buffer.readu8(raw, line + i * 2) end
			local v = buffer.readu8(raw, line + i * depth // 8) // 2 ^ (8 - depth - i * depth % 8) % 2 ^ depth
			return if kind == 3 then v else v * 255 // (2 ^ depth - 1)
		end
		for x = 0, wide - 1 do
			local r, g, b, a
			if kind == 3 then
				local i = sample(x)
				r, g, b = buffer.readu8(file, palette + i * 3), buffer.readu8(file, palette + i * 3 + 1), buffer.readu8(file, palette + i * 3 + 2)
				a = if clear and i < clear[2] then buffer.readu8(file, clear[1] + i) else 255
			elseif channels <= 2 then
				r = sample(x * channels)
				g, b, a = r, r, if channels == 2 then sample(x * 2 + 1) else 255
			else
				r, g, b = sample(x * channels), sample(x * channels + 1), sample(x * channels + 2)
				a = if channels == 4 then sample(x * 4 + 3) else 255
			end
			if a < 128 then seen += 1 end
			buffer.writeu32(out, (y * wide + x) * 4, r + g * 256 + b * 65536 + a * 16777216)
		end
		breathe()
	end
	local share = seen / (wide * high)
	while wide > BIGGEST or high > BIGGEST do -- half the size: the mean of four
		local w, h = wide // 2, high // 2
		local half = buffer.create(w * h * 4)
		for y = 0, h - 1 do
			for x = 0, w - 1 do
				local p = (y * 2 * wide + x * 2) * 4
				for c = 0, 3 do
					local sum = buffer.readu8(out, p + c) + buffer.readu8(out, p + 4 + c)
						+ buffer.readu8(out, p + wide * 4 + c) + buffer.readu8(out, p + wide * 4 + 4 + c)
					buffer.writeu8(half, (y * w + x) * 4 + c, sum // 4)
				end
			end
			breathe()
		end
		out, wide, high = half, w, h
	end
	return out, wide, high, share
end

-- Stored as an asset of whoever owns the game, so that everyone who edits it can use it.
local function publish(object, kind, name)
	local options = { Name = string.sub(name, 1, 50) }
	if game.CreatorType == Enum.CreatorType.Group and game.CreatorId > 0 then
		options.CreatorId, options.CreatorType = game.CreatorId, Enum.AssetCreatorType.Group
	end
	return Assets:CreatePlatformContentAsync(object, kind, options).Uri
end

function job.look()
	local able = pcall(function() return Assets.CreatePlatformContentAsync end)
	return {
		place = game.Name, placeId = game.PlaceId, gameId = game.GameId, able = able,
		creator = `{if game.CreatorType == Enum.CreatorType.Group then "group" else "user"}:{game.CreatorId}`,
	}
end

function job.put(given)
	local to = box():FindFirstChild(given.name)
	if to and given.piece == 1 then
		to:Destroy()
		to = nil
	end
	if not to then
		to = Instance.new("Folder")
		to.Name = given.name
		to:SetAttribute("Pieces", given.pieces)
		to.Parent = box()
	end
	local value = Instance.new("StringValue")
	value.Name = tostring(given.piece)
	value.Value = given.data
	value.Parent = to
	return { length = #value.Value }
end

function job.image(given)
	local pixels, wide, high, clear = picture(bytes(given.name))
	local size = Vector2.new(wide, high)
	local image = Assets:CreateEditableImage({ Size = size }) or error("Studio has no memory left for a picture")
	image:WritePixelsBuffer(Vector2.new(0, 0), size, pixels)
	local uri = publish(image, Enum.AssetType.Image, given.title)
	image:Destroy()
	return { uri = uri, wide = wide, high = high, clear = clear }
end

function job.mesh(given)
	local data, at = bytes(given.name), 0
	local function floats(count, make, width)
		local list = table.create(count)
		for i = 1, count do
			list[i] = make(buffer.readf32(data, at), buffer.readf32(data, at + 4), if width == 3 then buffer.readf32(data, at + 8) else nil)
			at += width * 4
		end
		breathe()
		return list
	end
	local mesh = Assets:CreateEditableMesh() or error("Studio has no memory left for a mesh")
	local points = mesh:BatchAdd(Enum.MeshAttribute.Vertex, floats(given.points, Vector3.new, 3))
	local normals = mesh:BatchAdd(Enum.MeshAttribute.Normal, floats(given.normals, Vector3.new, 3))
	local uvs = mesh:BatchAdd(Enum.MeshAttribute.UV, floats(given.uvs, Vector2.new, 2))
	local faces, ways, spots = {}, {}, {}
	for i = 1, given.triangles do
		local p, n, t = {}, {}, {}
		for k = 1, 3 do
			p[k] = points[buffer.readu16(data, at) + 1]
			n[k] = normals[buffer.readu16(data, at + 2) + 1]
			t[k] = uvs[buffer.readu16(data, at + 4) + 1]
			at += 6
		end
		faces[i], ways[i], spots[i] = p, n, t
	end
	local made = mesh:BatchAdd(Enum.MeshAttribute.Face, faces)
	breathe()
	mesh:BatchSetFaceAttributes(made, ways)
	mesh:BatchSetFaceAttributes(made, spots)
	if given.skinned then
		local bones = {}
		for i, bone in given.bones do
			bones[i] = mesh:AddBone({ Name = bone.name, ParentId = if bone.parent then bones[bone.parent] else nil, CFrame = CFrame.new(table.unpack(bone.at)) })
		end
		for i = 1, given.points do
			local pull, shares = {}, {}
			for _ = 1, 4 do
				local share = buffer.readf32(data, at + 2)
				if share > 0 then
					table.insert(pull, bones[buffer.readu16(data, at) + 1])
					table.insert(shares, share)
				end
				at += 6
			end
			mesh:SetVertexBones(points[i], pull)
			mesh:SetVertexBoneWeights(points[i], shares)
		end
	end
	mesh:RemoveUnused()
	local uri = publish(mesh, Enum.AssetType.Mesh, given.title)
	mesh:Destroy()
	return { uri = uri }
end

-- "ReplicatedStorage.Models.Dinos": what is missing below the service becomes folders.
local function find(path)
	local names = string.split(path, ".")
	if names[1] == "game" then table.remove(names, 1) end
	local at = if string.lower(names[1]) == "workspace" then workspace else game:GetService(names[1])
	for i = 2, #names do
		local next = at:FindFirstChild(names[i])
		if not next then
			next = Instance.new("Folder")
			next.Name = names[i]
			next.Parent = at
		end
		at = next
	end
	return at
end

-- One step to undo in Studio.
local function undoable(name, f)
	local history = game:GetService("ChangeHistoryService")
	local ok, id = pcall(function() return history:TryBeginRecording(name) end)
	local fine, out = pcall(f)
	if ok and id then
		history:FinishRecording(id, if fine then Enum.FinishRecordingOperation.Commit else Enum.FinishRecordingOperation.Cancel)
	end
	if not fine then error(out, 0) end
	return out
end

-- What was stored before can have been deleted on Roblox since.
local function kept(f)
	local ok, out = pcall(f)
	if not ok then error({ Code = "AssetGone", Message = tostring(out) }, 0) end
	return out
end

local function dressed(part, given)
	part.Color = Color3.new(table.unpack(given.colour))
	part.Material = Enum.Material[given.material]
	local maps = given.maps
	if maps.normal or maps.rough or maps.metal or maps.glow or given.clear then
		local content = {}
		for word, name in { colour = "ColorMap", normal = "NormalMap", rough = "RoughnessMap", metal = "MetalnessMap", glow = "EmissiveMask" } do
			if maps[word] then content[name] = Content.fromUri(maps[word]) end
		end
		local surface = kept(function() return Assets:CreateSurfaceAppearanceAsync(content) end)
		if given.clear then surface.AlphaMode = Enum.AlphaMode.Transparency end
		surface.Parent = part
	elseif maps.colour then
		part.TextureContent = Content.fromUri(maps.colour)
	end
end

function job.build(given)
	return undoable(`DevFlow: {given.name}`, function()
		local into = find(given.into)
		local place = CFrame.new(table.unpack(given.at))
		local old = into:FindFirstChild(given.name)
		if old and not old:GetAttribute("DevFlowModel") then old = nil end
		if old and not given.moved then place = old:GetPivot() end -- a newer version takes its place
		local model = Instance.new("Model")
		model.Name = given.name
		model:SetAttribute("DevFlowModel", given.file)
		local made, root = {}, nil
		for _, one in given.parts do
			local part = kept(function()
				return Assets:CreateMeshPartAsync(Content.fromUri(one.mesh), {
					CollisionFidelity = Enum.CollisionFidelity[given.collision],
				})
			end)
			part.Name = one.name
			part.Size = Vector3.new(table.unpack(one.size))
			part.CFrame = place * CFrame.new(table.unpack(one.centre))
			part.PivotOffset = CFrame.new(table.unpack(one.pivot))
			part.CanCollide = given.solid
			part.Anchored = true
			dressed(part, one)
			for _, bone in one.bones or {} do
				local b = Instance.new("Bone")
				b.Name = bone.name
				b.CFrame = CFrame.new(table.unpack(bone.near))
				b.Parent = if bone.parent then made[one.name .. "/" .. one.bones[bone.parent].name] else part
				made[one.name .. "/" .. bone.name] = b
			end
			part.Parent = model
			made[one.name] = part
			if not root and not one.parent then root = part end
			breathe()
		end
		root.PivotOffset = root.CFrame:Inverse() * place -- the feet, not the middle
		model.PrimaryPart = root
		for _, one in given.parts do
			local part = made[one.name]
			if part ~= root and given.jointed then
				local hold = if one.parent then made[one.parent] else root
				local turn = part.CFrame * CFrame.new(table.unpack(one.pivot))
				local joint = Instance.new(if one.parent then "Motor6D" else "Weld")
				joint.Name = one.name
				joint.Part0, joint.Part1 = hold, part
				joint.C0, joint.C1 = hold.CFrame:Inverse() * turn, part.CFrame:Inverse() * turn
				joint.Parent = hold
				part.Anchored = false
			end
		end
		if old then old:Destroy() end
		model.Parent = into
		return { path = model:GetFullName(), replaced = old ~= nil }
	end)
end

-- Scripts: `given.modules` has {path = {folders...}, name, from = the name its text came under}.
function job.scripts(given)
	return undoable(`DevFlow: {given.name}`, function()
		local lines = {}
		for _, one in given.modules do
			local at = find(given.into)
			for _, name in one.path do
				local next = at:FindFirstChild(name)
				if not next then
					next = Instance.new("Folder")
					next.Name = name
					next.Parent = at
				end
				at = next
			end
			local module = at:FindFirstChild(one.name)
			local new = not (module and module:IsA("ModuleScript"))
			if new then
				module = Instance.new("ModuleScript")
				module.Name = one.name
			end
			local source = buffer.tostring(bytes(one.from))
			if not pcall(function() module.Source = source end) then
				module.Parent = at
				game:GetService("ScriptEditorService"):UpdateSourceAsync(module, function() return source end)
			end
			module.Parent = at
			table.insert(lines, `{module:GetFullName()} ({if new then "new" else "replaced"})`)
		end
		return { modules = lines }
	end)
end

function job.clean()
	local there = Storage:FindFirstChild(BOX)
	if there then there:Destroy() end
	return {}
end

-- What usually gives an unfinished place away. It only reads. In play it runs on the server
-- (the world) or the client (what the player sees on the screen).
local MOST = 30000

local function shown(part)
	return part.Transparency < 0.95 and not part:FindFirstAncestorWhichIsA("Tool")
end

local function dressedMesh(mesh)
	if mesh.TextureID ~= "" or mesh:FindFirstChildWhichIsA("SurfaceAppearance") then return true end
	if mesh:FindFirstChildWhichIsA("Decal") or mesh.MaterialVariant ~= "" then return true end
	local ok, content = pcall(function() return mesh.TextureContent end)
	return ok and content ~= nil and content.SourceType ~= Enum.ContentSourceType.None
end

local function world(note)
	local parts, colours, sizes = {}, {}, {}
	local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
	local loose, all = 0, 0
	local wholes = {}
	local living = {} -- one look per model: a whole map can be one model of many thousand parts
	for _, item in workspace:GetDescendants() do
		breathe(true)
		if item:IsA("BasePart") and not item:IsA("Terrain") and shown(item) then
			all += 1
			if all <= MOST then table.insert(parts, item) end
			local model = item:FindFirstAncestorWhichIsA("Model")
			if model and living[model] == nil then
				living[model] = (model:FindFirstChildWhichIsA("Humanoid", true) or model:FindFirstChildWhichIsA("AnimationController", true)) ~= nil
			end
			low, high = low:Min(item.Position - item.Size / 2), high:Max(item.Position + item.Size / 2)
			colours[item.Color:ToHex()] = true
			sizes[`{math.round(item.Size.X)} {math.round(item.Size.Y)} {math.round(item.Size.Z)}`] = true
			if model and all <= MOST then
				local whole = wholes[model] or { low = item.Position, high = item.Position, parts = {} }
				wholes[model] = whole
				whole.low, whole.high = whole.low:Min(item.Position), whole.high:Max(item.Position)
				table.insert(whole.parts, item)
			end
			if item:IsA("MeshPart") then
				if not dressedMesh(item) then note("meshes of one plain colour, without texture, SurfaceAppearance or material variant", item) end
				local ok, content = pcall(function() return item.MeshContent end)
				if ok and content and content.SourceType == Enum.ContentSourceType.Object then
					note("meshes that exist only in memory: they are gone when the place is opened again (import them with studio_import_model)", item)
				end
			elseif item:IsA("Part") then
				local round = item.Shape == Enum.PartType.Cylinder or item.Shape == Enum.PartType.Ball
				if round and math.max(item.Size.X, item.Size.Y, item.Size.Z) < 1.5 then note("small round parts; if they are studs, they are the wrong ones: Roblox studs are square (Studs.part)", item, 30) end
				if item.Color:ToHex() == "a3a2a5" and math.max(item.Size.X, item.Size.Z) > 2 then note("parts still in the grey of a new part", item) end
			end
			if not item.Anchored and not (model and living[model]) and #item:GetJoints() == 0 then
				loose += 1
				note("loose parts: not anchored and joined to nothing, they fall when the game starts", item)
			end
		end
	end
	-- Groups of parts that touch each other; every group but the ones on the ground hangs free.
	local group, inside = {}, {}
	for _, part in parts do group[part] = part end
	local function top(part)
		while group[part] ~= part do
			group[part] = group[group[part]]
			part = group[part]
		end
		return part
	end
	-- One thing of a normal size counts as a whole: the leaves of a tree need not touch its trunk.
	for _, whole in wholes do
		local span = whole.high - whole.low
		if math.max(span.X, span.Y, span.Z) <= 40 then
			for _, part in whole.parts do group[top(part)] = top(whole.parts[1]) end
		end
	end
	local look = OverlapParams.new()
	look.MaxParts = 60
	for _, part in parts do
		breathe()
		for _, near in workspace:GetPartBoundsInBox(part.CFrame, part.Size + Vector3.one * 0.6, look) do
			if near ~= part and group[near] then group[top(near)] = top(part) end
			-- A part beyond the first MOST holds as well: nothing is known of what it stands on.
			if near:IsA("Terrain") or (all > MOST and not group[near] and shown(near)) then inside[part] = true end
		end
	end
	local groups = {}
	for _, part in parts do
		local head = top(part)
		local g = groups[head] or { parts = 0, volume = 0, first = part, ground = false }
		groups[head] = g
		g.parts += 1
		g.volume += part.Size.X * part.Size.Y * part.Size.Z
		g.ground = g.ground or inside[part] == true
	end
	local function meant(item)
		while item and item ~= workspace do
			if item:IsA("Accessory") or item:GetAttribute("Floats") == true then return true end
			item = item.Parent
		end
		return false
	end
	local hanging = {}
	for _, g in groups do
		if not meant(g.first) then table.insert(hanging, g) end
	end
	table.sort(hanging, function(a, b) return a.volume > b.volume end)
	table.remove(hanging, 1) -- the land itself
	for _, g in hanging do
		if g.ground or g.volume < 1 then continue end
		note("groups of parts that touch nothing: leftovers in the air, the largest first (give the attribute Floats = true to what is meant to hang there)", g.first, 1, `{g.parts} part(s)`)
	end
	local count = function(list) local n = 0 for _ in list do n += 1 end return n end
	local wide = if all > 0 then high - low else Vector3.zero
	local area = math.max(wide.X, 50) * math.max(wide.Z, 50)
	local dense = all / (area / 10000)
	local measures = { `the map spans {math.round(wide.X)} x {math.round(wide.Z)} studs with {all} visible parts of {count(colours)} colours and {count(sizes)} sizes: {math.round(dense)} parts on 100 x 100 studs` }
	if all > 0 and dense < 60 then table.insert(measures, "that is a bare map: finished ones have hundreds of parts there, small ones at the edges and beside the paths") end
	local light = game:GetService("Lighting")
	if not light:FindFirstChildWhichIsA("Atmosphere") and not light:FindFirstChildWhichIsA("Sky") then table.insert(measures, "Lighting has neither Atmosphere nor Sky") end
	if all > MOST then table.insert(measures, `only the first {MOST} parts were looked at for contact`) end
	return measures
end

local function screens(root, live, note)
	local count = 0
	for _, item in root:GetDescendants() do
		if item:IsA("GuiObject") and item.Visible then
			count += 1
			if (item:IsA("ImageLabel") or item:IsA("ImageButton")) and item.Image == "" and item.BackgroundTransparency >= 1 then note("pictures without an image: nothing is seen there", item) end
			if item:IsA("TextLabel") or item:IsA("TextButton") then
				local words = item.Text
				for _, code in utf8.codes(if utf8.len(words) then words else "") do
					if code >= 0x2600 then note("emoji or symbols in place of a drawn icon", item, 1, words) break end
				end
				if live and words ~= "" and not item.TextFits then note("text that does not fit", item, 1, words) end
				if live and words ~= "" and item.TextBounds.Y > 0 and item.TextBounds.Y < 11 then note("text too small to read", item, 1, words) end
			end
			local screen = item:FindFirstAncestorWhichIsA("ScreenGui")
			if live and screen and screen.Enabled and item.AbsoluteSize.X > 0 and not item:FindFirstAncestorWhichIsA("ScrollingFrame") then
				local at, size, all = item.AbsolutePosition, item.AbsoluteSize, workspace.CurrentCamera.ViewportSize
				if at.X < -2 or at.X + size.X > all.X + 2 or at.Y + size.Y > all.Y + 2 then note("things that reach beyond the edge of the screen", item) end
			end
		end
	end
	return count
end

-- The lines DevFlow judges for holes a cheater can use (luau_guard.py): the rest stays here.
local TELLTALE = { "webhooks", "sk%-", "gh[pousr]_", "AKIA", "Bearer", "[Kk][Ee][Yy]", "[Ss][Ee][Cc][Rr][Ee][Tt]", "[Pp]assword", "[Tt]oken", "loadstring", "[gs]etfenv", "require%s*%(%s*%d", "DataStoreService", "MemoryStoreService", "ServerStorage", "ServerScriptService", "GetSecret", "ProcessReceipt", "RequestAsync", "PostAsync", "InvokeClient", "FireServer", "InvokeServer", "leaderstats" }
local function suspicious(item, source)
	local lines, kept, body = string.split(source, "\n"), {}, 0
	for number, line in lines do
		if string.find(line, "OnServerEvent") or string.find(line, "OnServerInvoke") then body = 60 end
		local keep = body > 0
		body -= 1
		for _, word in TELLTALE do keep = keep or string.find(line, word) ~= nil end
		if keep and #line < 2000 and #kept < 400 then table.insert(kept, { number, line }) end
	end
	if #kept == 0 then return nil end
	local place = item:GetFullName()
	if item:IsA("LocalScript") then place ..= ".client" end
	return { place = place, lines = kept }
end

function job.check()
	local found, order = {}, {}
	local function note(what, item, least, more)
		local one = found[what]
		if not one then
			one = { what = what, count = 0, least = least or 1, where = {} }
			found[what] = one
			table.insert(order, one)
		end
		one.count += 1
		if #one.where < 6 then table.insert(one.where, item:GetFullName() .. (if more then ` ({string.sub(more, 1, 60)})` else "")) end
	end
	local Run = game:GetService("RunService")
	local measures, scripts = {}, {}
	if Run:IsRunning() and Run:IsClient() and not Run:IsServer() then
		local player = game:GetService("Players").LocalPlayer
		table.insert(measures, `{screens(player:WaitForChild("PlayerGui", 5), true, note)} visible interface elements on the player's screen`)
	else
		measures = world(note)
		if not Run:IsRunning() then
			table.insert(measures, `{screens(game:GetService("StarterGui"), false, note)} interface elements in StarterGui (those made by scripts show up only in play, on the Client)`)
			for _, item in game:GetDescendants() do
				if item:IsA("LuaSourceContainer") then
					local ok, source = pcall(function() return item.Source end)
					if ok and source then table.insert(scripts, suspicious(item, source)) end
					if ok and source and #source > 20000 and string.find(source, string.rep("[%w+/=]", 120)) then
						note("scripts that carry packed data, such as a mesh or a picture: import the asset instead", item, 1, `{#source} letters`)
					end
				end
			end
		end
	end
	local out = {}
	for _, one in order do if one.count >= one.least then table.insert(out, one) end end
	return { found = out, measures = measures, scripts = scripts }
end

-- The answer travels as base64 between marks: whatever Studio's server puts around it or
-- escapes in it does not matter.
local function answer(value)
	local text = Http:JSONEncode(value)
	local letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
	local out = {}
	for i = 1, #text, 3 do
		local a, b, c = string.byte(text, i, i + 2)
		local bits = a * 65536 + (b or 0) * 256 + (c or 0)
		for k = 0, 3 do
			local at = bits // 64 ^ (3 - k) % 64 + 1
			table.insert(out, if (k == 2 and not b) or (k == 3 and not c) then "=" else string.sub(letters, at, at))
		end
	end
	return `<<df:{table.concat(out)}:df>>`
end

return function(name, given)
	local ok, out = pcall(job[name], given)
	if ok then return answer({ ok = true, value = out }) end
	if type(out) ~= "table" then
		local fine, code = pcall(function() return out.Code end)
		if not fine or not code then return answer({ ok = false, message = tostring(out) }) end
	end
	return answer({ ok = false, code = out.Code, message = tostring(out.Message), reason = out.Reason, after = out.RetryAfter, retry = out.Retryable })
end
