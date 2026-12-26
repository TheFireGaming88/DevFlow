local json = {}
function json.decode(s)
	local at = 1
	local function skip() at = s:find("%S", at) or #s + 1 end
	local value
	local function text()
		local from = at + 1
		local stop = s:find('"', from, true)
		while s:sub(stop - 1, stop - 1) == "\\" do stop = s:find('"', stop + 1, true) end
		at = stop + 1
		return (s:sub(from, stop - 1):gsub("\\(.)", { n = "\n", t = "\t", ['"'] = '"', ["\\"] = "\\", ["/"] = "/" }))
	end
	function value()
		skip()
		local c = s:sub(at, at)
		if c == "{" or c == "[" then
			local out, stop = {}, if c == "{" then "}" else "]"
			at += 1 skip()
			while s:sub(at, at) ~= stop do
				if c == "{" then skip() local k = text() skip() at += 1 out[k] = value() else table.insert(out, value()) end
				skip()
				if s:sub(at, at) == "," then at += 1 skip() end
			end
			at += 1
			return out
		elseif c == '"' then return text() end
		local word = s:match("^[%w%.%+%-]+", at)
		at += #word
		if word == "true" then return true elseif word == "false" then return false elseif word == "null" then return nil end
		return tonumber(word)
	end
	return value()
end
function json.encode(v)
	if type(v) == "table" then
		local out = {}
		if #v > 0 or next(v) == nil then
			for _, x in v do table.insert(out, json.encode(x)) end
			return "[" .. table.concat(out, ",") .. "]"
		end
		for k, x in v do table.insert(out, `"{k}":{json.encode(x)}`) end
		return "{" .. table.concat(out, ",") .. "}"
	elseif type(v) == "string" then return '"' .. v:gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", "\\n"):gsub("\t", "\\t"):gsub("\r", "\\r") .. '"'
	elseif type(v) == "number" then return string.format("%.5g", v) end
	return tostring(v)
end
return json
