-- Every clip at twelve moments, on the joints of the preview's figure: a list of matrices.
local ClipPlayer = need("ClipPlayer")
local HttpService = game:GetService("HttpService")
local given = HttpService:JSONDecode(input)
local joints = {}
for name, joint in given.joints do
	joints[name] = { parent = joint[1], pivot = Vector3.new(joint[2][1], joint[2][2], joint[2][3]) }
end
local rig = { joints = joints, motors = {}, scale = 1 }
local out = {}
for name, text in given.clips do
	local clip = ClipPlayer.load(text)
	local rows = {}
	for i = 0, 11 do
		local row = {}
		for part, c in ClipPlayer.sample(clip, ClipPlayer.duration(clip) * i / 11, rig) do
			row[part] = { c.X, c.Y, c.Z, c.XVector.X, c.XVector.Y, c.XVector.Z, c.YVector.X, c.YVector.Y, c.YVector.Z }
		end
		table.insert(rows, row)
	end
	out[name] = rows
	local sequence = ClipPlayer.toKeyframeSequence(clip, rig, 30)
	assert(#sequence:GetChildren() > 5, "a sequence has frames")
end
return HttpService:JSONEncode(out)
