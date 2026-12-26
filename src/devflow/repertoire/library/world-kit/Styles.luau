--!strict
-- Styles: eleven ways of building any place. A style says what shapes, edges, materials, tints and
-- light a thing gets; a theme (jungle, desert, snow...) says which land it is and what grows there.
-- `Styles.use("modern-studs")` makes a style current, and every builder reads it.

local Core = require(script.Parent.Core)

type Ramp = Core.Ramp
type Style = Core.Style
type Colours = { [string]: string }

local M = Enum.Material
local Styles = {}

-- Three tints for each role, dark to light. A style names only what differs from here.
local BASE: Colours = {
	ground = "#3f7a38 #5f9f45 #8cc258", -- the top of the land
	ground2 = "#6f9f3c #93bd4c #b8d766", -- its patches
	soil = "#5c3a26 #85573a #a87550", -- its sides
	path = "#a98258 #cfa876 #e6c898",
	kerb = "#6f6a66 #98928a #bdb6aa", -- stones along the path
	sand = "#cfa766 #e8c98c #f6e2b4",
	rock = "#4c5462 #747e8e #a7b0bc",
	moss = "#3d6b34 #5c9440 #8fc04f", -- what lies on rock and ruins
	trunk = "#4d3224 #77503a #9c7050",
	wood = "#6b4229 #96613c #bf8653",
	plank = "#a8774a #c99a63 #e4bf88",
	leaf = "#25602f #438a3a #82bb4b",
	leaf2 = "#1f6a50 #3f9a6a #8ccf8f",
	flower = "#e0486a #ff7d92 #ffb8c4",
	flower2 = "#f0b52c #ffd75a #fff0a8",
	wall = "#c9b592 #e2d2b0 #f4ead2",
	wall2 = "#8c6f58 #b0917a #cfb8a2",
	roof = "#8a3a30 #b85444 #d97a5e",
	trim = "#d8d4c8 #ece9df #ffffff",
	metal = "#59626f #858f9d #b4bdc9",
	dark = "#1f232b #333944 #4c5462",
	glow = "#ffa63c #ffc766 #ffe6ac",
	glow2 = "#35c8ff #7fe2ff #c8f5ff",
	water = "#1f6f9c #2f98c4 #6fd0e4",
	foam = "#bfe6f2 #e2f6fb #ffffff",
	cloth = "#b8322f #dc4b40 #f2776a",
	cloth2 = "#2f5fa8 #4a86d8 #86b4f0",
	gold = "#c98a1c #f2b92e #ffe27a",
	bone = "#b8a98c #dccfb2 #f4ecd8",
}

-- What a theme changes. The style then grades these tints (`grade`: saturation, value).
Styles.themes = {
	grove = { trees = { "round", "round", "broad", "birch" }, fill = { "bush", "fern", "stump" }, bloom = 1, wood = 1, things = { "log", "rocks", "signpost", "rocks" } },
	jungle = {
		colours = {
			ground = "#2b5a2c #447c33 #74a63f", ground2 = "#567f2c #7ba03a #a9c653", soil = "#5f3320 #8a4f30 #b0734a",
			leaf = "#0f3f2a #2a7436 #8cba42", leaf2 = "#24602f #55953a #b4d458", moss = "#2f6b2f #529a3a #92cf4c",
			trunk = "#4a3427 #75533b #a37c56", flower = "#e83a6a #ff6f7d #ffb06a",
		},
		trees = { "jungle", "jungle", "palm", "treefern", "banana" }, fill = { "fern", "banana", "bush", "monstera", "bamboo" }, bloom = 0.6, wood = 1.3, things = { "log", "rocks", "rocks", "bones", "nest" } },
	desert = {
		colours = {
			ground = "#cf9a55 #e6bb78 #f4d69c", ground2 = "#c98646 #e0a663 #f0c488", soil = "#94562f #b87443 #d2925c",
			rock = "#8f4527 #c06f3d #e8a56a", moss = "#b48a4a #cfa862 #e6c888", path = "#b57f4c #cf9c66 #e4ba86",
			leaf = "#4a6b35 #74934a #a6bd68", leaf2 = "#3f7a4a #6aa35f #a3c985", trunk = "#6b4a30 #94694a #b98d66",
		},
		trees = { "cactus", "acacia", "bare", "palm" }, fill = { "cactus", "bush", "stump" }, bloom = 0.2, wood = 0.45, things = { "rocks", "rocks", "bones", "barrel" } },
	snow = {
		colours = {
			ground = "#b4cbe4 #d8e8f6 #ffffff", ground2 = "#9fbbd9 #c4daee #eef7ff", soil = "#59677f #7c8ca6 #a4b4c9",
			rock = "#4d5a70 #7c8ca4 #b6c6d8", moss = "#c8dcee #e6f1fa #ffffff", path = "#8d7a68 #ad9a86 #ccbda9",
			leaf = "#1d4a45 #356e60 #6fa08a", leaf2 = "#2a5a5f #4a8584 #8fbcb4", tip = "#cfe0f0 #eaf4fc #ffffff",
		},
		trees = { "pine", "pine", "pine", "bare" }, fill = { "bush", "stump" }, bloom = 0, wood = 1, things = { "log", "rocks", "rocks" } },
	autumn = {
		colours = {
			ground = "#6f7a34 #97963f #c4b455", ground2 = "#a8762f #cf9a3f #ecc464", leaf = "#a3361d #de722b #f7bc45",
			leaf2 = "#b8541f #ec9a35 #ffd766", moss = "#7a6a2a #a89a3c #d6c65a",
		},
		trees = { "round", "broad", "birch", "pine" }, fill = { "bush", "stump", "fern" }, bloom = 0.4, wood = 1, things = { "log", "rocks", "cart", "crate" } },
	blossom = {
		colours = { leaf = "#c4538a #f08cb6 #ffd2e4", leaf2 = "#7a5ab8 #a98ae0 #d9c8ff", flower = "#e85a9a #ff94c0 #ffd8e8" },
		trees = { "broad", "round", "willow" }, fill = { "bush", "fern", "bamboo" }, bloom = 1.4, wood = 0.8, things = { "rocks", "lamp", "bench" } },
	swamp = {
		colours = {
			ground = "#3a4a2c #55663a #7b8650", ground2 = "#4a5230 #6b7040 #929259", soil = "#33291f #4d3f30 #6b5a44",
			leaf = "#2c4a30 #4a6b3f #7f9455", water = "#2f4a34 #4b6b44 #7f9a62", moss = "#4a6630 #6f8a3f #a3b45c",
		},
		trees = { "willow", "bare", "jungle" }, fill = { "fern", "mushroom", "stump", "bush" }, bloom = 0.1, wood = 0.9, things = { "log", "log", "skull", "rocks" } },
	volcano = {
		colours = {
			ground = "#2a2226 #41363a #62504e", ground2 = "#38292a #57403c #7c5a4c", soil = "#1e181b #33292c #4d3d3e",
			rock = "#1d1a20 #39323a #635660", moss = "#4a3a38 #6b5450 #8f716a", path = "#5a4a48 #7a6864 #9c8a82",
			leaf = "#5a2a22 #8a4230 #c06a3c", glow = "#ff3c0c #ff7a1c #ffc040", water = "#ff3a0c #ff7414 #ffb83c",
		},
		trees = { "bare" }, fill = { "crystal", "stump" }, bloom = 0, wood = 0.3, things = { "rocks", "rocks", "bones" } },
	cave = {
		colours = {
			ground = "#453c3a #645853 #8a7c72", ground2 = "#54463c #776557 #9c8874", soil = "#2f2927 #46403c #635a54",
			rock = "#38343e #5a5462 #857d8c", moss = "#2c5a5a #44827a #7fbfa8", path = "#6b5a4a #8f7a64 #b59d82",
		},
		trees = { "crystal", "mushroom" }, fill = { "crystal", "mushroom" }, bloom = 0, wood = 0.4, things = { "rocks", "crate", "torch", "barrel" } },
	beach = {
		colours = {
			ground = "#dcb674 #f0d298 #fbe8bf", ground2 = "#cfa45e #e6c282 #f4dcaa", soil = "#a87c4a #c99c66 #e0ba88",
			water = "#1391b8 #2fc0d4 #8cf0e6", leaf = "#2a7a34 #55a53c #a5d650", rock = "#7a7468 #a39b8c #cbc3b2",
		},
		trees = { "palm", "palm", "palm", "broad" }, fill = { "bush", "banana" }, bloom = 0.5, wood = 0.6, things = { "rocks", "barrel", "chest" } },
	graveyard = {
		colours = { ground = "#2f3a30 #46533f #687454", ground2 = "#3b4236 #575e48 #7c8062", leaf = "#3a3a2c #5a5638 #86784a" },
		trees = { "bare", "bare", "willow" }, fill = { "bush", "mushroom", "stump" }, bloom = 0.1, wood = 0.6, things = { "rocks", "torch", "skull" } },
	town = {
		colours = { ground2 = "#8b8f96 #abb0b6 #ccd0d4" },
		trees = { "round", "birch", "round" }, fill = { "bush", "bush", "fern" }, bloom = 1.2, wood = 0.55, things = { "bench", "planter", "lamp", "crate", "barrel" } },
} :: { [string]: { colours: Colours?, trees: { string }, fill: { string }, bloom: number, wood: number, things: { string } } }

type Plan = {
	studs: boolean?, snap: number?, tilt: number?,
	edge: ("square" | "cut" | "soft")?,
	rock: ("block" | "slab" | "brick" | "soft" | "facet" | "spike")?,
	crown: ("block" | "slab" | "brick" | "soft" | "facet")?,
	roof: ("gable" | "flat" | "pagoda" | "spire")?,
	material: Enum.Material?, materials: { [string]: Enum.Material }?, clear: { [string]: number }?,
	colours: Colours, grade: { number }, trees: { string }?,
	density: { number }, -- props and dressing on 100 square studs, bare share at most, levels of ground
}

local PLANS: { [string]: Plan } = {
	["studs"] = {
		studs = true, snap = 1, tilt = 0, edge = "square", rock = "block", crown = "block", material = M.Plastic, clear = { water = 0.25 },
		grade = { 1.15, 1.08 }, density = { 1.2, 7, 0.3, 4 },
		colours = {
			ground = "#3c9a3a #4cb547 #63cc55", ground2 = "#58bd3c #74d24c #97e364", soil = "#8a5430 #a86a3f #c48452",
			path = "#d99b4e #efb868 #fbd28c", kerb = "#8792a2 #a5b0be #c6ced8", rock = "#5f6b7e #8592a6 #aebaca",
			trunk = "#7a4727 #96592f #b06f40", wood = "#8f5428 #b56e38 #d68c50", plank = "#d0924e #e8b06a #f8cc8c",
			leaf = "#268a3c #3fae45 #6fd050", leaf2 = "#1f9a72 #36c08c #7fe0b0", flower = "#f23c5c #ff6a80 #ffa4b0",
			wall = "#f0d8a4 #fae8c0 #fff6de", wall2 = "#3f86d8 #5ca4f0 #8cc4ff", roof = "#c8302c #e84a3c #ff7460",
			metal = "#7c8898 #a0acbc #c4ced8", water = "#1f78e0 #3a9af8 #7cc4ff", gold = "#f0a414 #ffc62c #ffe46c",
			cloth = "#d82c34 #f8484a #ff7c74", cloth2 = "#1f64d8 #3c8cf8 #7cb8ff", moss = "#3c9a3a #58b848 #86d85c",
		},
	},
	["modern-studs"] = {
		studs = true, snap = 0, tilt = 0.8, edge = "cut", rock = "slab", crown = "slab", material = M.Plastic, clear = { water = 0.2 },
		grade = { 1.05, 1 }, density = { 2.6, 16, 0.18, 5 },
		colours = {
			ground = "#305f29 #4a8033 #77a742", ground2 = "#587f2b #7c9f38 #aac553", soil = "#57331f #835031 #a96f48",
			path = "#a8794a #cda06a #e6c490", kerb = "#625c62 #8c8588 #b8b0ac", rock = "#3f4458 #69708a #a4a9b8",
			trunk = "#472c1f #714831 #a06c49", wood = "#5e3520 #8f5631 #c4824c", plank = "#a06a3a #c98f55 #e8b983",
			leaf = "#143f28 #2f7433 #8ab843", leaf2 = "#2c5f2c #5f9336 #b4d056", flower = "#e02f5a #ff5f74 #ffa29a",
			roof = "#8a2c2c #bf4a3a #e87a55", metal = "#4a5262 #78828f #b0bac4", water = "#17639c #2690c8 #64cfe8",
			gold = "#c47c14 #f2ae24 #ffdf70", cloth = "#a8242c #d83c3a #f46e5a",
		},
	},
	["modern-roblox"] = {
		studs = false, tilt = 0.7, edge = "cut", rock = "slab", crown = "slab", material = M.SmoothPlastic,
		materials = { ground = M.Grass, wall = M.Concrete, path = M.Concrete, rock = M.Slate, metal = M.Metal, water = M.Glass },
		clear = { water = 0.3 }, grade = { 0.9, 1 }, density = { 2.4, 14, 0.2, 5 },
		colours = {
			ground = "#4a7f38 #689f48 #8cbc5c", ground2 = "#7a9f44 #98b858 #b9d078", path = "#b0a694 #cbc2b0 #e2dbcc",
			kerb = "#8a8880 #aca9a0 #cfccc4", rock = "#5c6068 #858a92 #b4b8bc", wood = "#6f4a32 #9c6e4a #c49a70",
			wall = "#d2ccc0 #e6e1d6 #f8f5ee", wall2 = "#a65f44 #c67f5e #dfa283", roof = "#3a4454 #56647a #7c8aa0",
			trim = "#e4e4e0 #f2f2ee #ffffff", water = "#2f86a8 #4fb0c8 #9adfe4", cloth2 = "#1f6f8a #3a9ab4 #7cc8d8",
		},
	},
	["simulator"] = {
		studs = false, tilt = 0.5, edge = "soft", rock = "soft", crown = "soft", material = M.SmoothPlastic, clear = { water = 0.25 },
		grade = { 1.15, 1.12 }, trees = { "ball", "ball", "lolly", "palm" }, density = { 1.5, 9, 0.3, 4 },
		colours = {
			ground = "#58cc52 #74e060 #9cf07c", ground2 = "#8ce85c #a8f470 #ccff98", soil = "#b06a3c #d08a54 #eaac78",
			path = "#f4c878 #ffdc98 #fff0c4", kerb = "#ffffff #f4f0ff #ffffff", rock = "#7c74d8 #a096f0 #c8c0ff",
			moss = "#58cc52 #7ce860 #b0f884", trunk = "#9a5c34 #bc7848 #d89a68", wood = "#a86434 #cc844c #eaa870",
			plank = "#e8a858 #f8c47c #ffe0a8", leaf = "#24b468 #40d480 #88f0a8", leaf2 = "#ff68b0 #ff90c8 #ffc0e0",
			flower = "#ff4c98 #ff80b8 #ffc0dc", flower2 = "#ffc020 #ffdc50 #fff098", wall = "#fff0d8 #fff8ec #ffffff",
			wall2 = "#48b8f8 #74d0ff #a8e4ff", roof = "#ff5c78 #ff8498 #ffb0bc", trim = "#ffffff #ffffff #ffffff",
			metal = "#8c94e8 #aab4fc #ccd4ff", dark = "#3c2c78 #54409c #7058c0", glow = "#ffc83c #ffe070 #fff4b8",
			glow2 = "#b45cff #cc8cff #e8c8ff", water = "#28b0f8 #54ccff #a0ecff", gold = "#ffac10 #ffcc30 #fff07c",
			cloth = "#ff4470 #ff7090 #ffa0b4", cloth2 = "#7c50f0 #9c78ff #c0a8ff",
		},
	},
	["cartoon"] = {
		studs = false, tilt = 1.7, edge = "cut", rock = "soft", crown = "soft", material = M.SmoothPlastic, clear = { water = 0.15 },
		grade = { 1.1, 1.02 }, density = { 1.6, 9, 0.28, 4 },
		colours = {
			ground = "#5a9c30 #7cbc3c #a8d850", ground2 = "#98c030 #b8d848 #d8ec70", soil = "#7c4424 #a4603a #c88054",
			path = "#e0b060 #f4cc80 #ffe4a8", kerb = "#8878a0 #a898bc #ccc0d8", rock = "#6c5c94 #9080b4 #bcb0d4",
			trunk = "#6c3c2c #945440 #b87458", wood = "#8c4c28 #b86c3c #dc9058", leaf = "#2c8c4c #50b04c #a0d850",
			wall = "#f4d89c #fce8bc #fff4dc", wall2 = "#e88c50 #f8a86c #ffc894", roof = "#4c5cb8 #6c80d8 #98a8f0",
			trim = "#5c3420 #7c4c30 #a06844", water = "#2494c0 #40b8dc #90e4f0",
		},
	},
	["dark-fantasy"] = {
		studs = false, tilt = 1, edge = "cut", rock = "spike", crown = "slab", roof = "spire", material = M.SmoothPlastic,
		materials = { rock = M.Slate, wall = M.Cobblestone, metal = M.Metal, soil = M.Slate },
		clear = { water = 0.15 }, grade = { 0.6, 0.9 }, trees = { "bare", "bare", "pine" }, density = { 2.2, 11, 0.22, 6 },
		colours = {
			ground = "#323b3a #46524b #66725c", ground2 = "#3c3a3c #56524f #746c62", soil = "#2a2526 #3f3838 #5a5050", path = "#4a4850 #65626a #86828a",
			kerb = "#3a3940 #54525a #767479", rock = "#30303a #4b4b58 #747482", moss = "#33453a #4c6249 #74845a", trunk = "#2c2628 #473d3e #6a5b58",
			wood = "#3a2a25 #594037 #80604d", plank = "#54423a #75604f #988068", leaf = "#2b3a38 #42564e #687a64", leaf2 = "#472a3e #6c4058 #97687c",
			flower = "#8a2438 #bc3c50 #e87480", wall = "#45434c #605d66 #848088", wall2 = "#383842 #51515c #747480", roof = "#262a38 #3a4156 #5c6680",
			trim = "#33292a #4c3f3c #6f5e56", metal = "#363840 #54565f #82858e", water = "#17343a #265056 #4a8084", cloth = "#5c1420 #8a222c #b4443f",
			cloth2 = "#33284e #4c3f74 #7464a0", gold = "#8a6420 #c0903a #ecc870", bone = "#8a8070 #b0a690 #d8d0ba",
			glow = "#ff6a1c #ff9a40 #ffd08c", glow2 = "#8a3cff #b478ff #e0c4ff",
		},
	},
	["futuristic"] = {
		studs = false, tilt = 0, edge = "cut", rock = "slab", crown = "slab", roof = "flat", material = M.SmoothPlastic,
		materials = { metal = M.Metal, water = M.Glass }, clear = { water = 0.3 }, grade = { 0.8, 0.9 }, trees = { "holo", "round", "holo" },
		density = { 1.8, 8, 0.35, 5 },
		colours = {
			ground = "#2b3344 #3b465b #54617a", ground2 = "#6f7d92 #93a1b4 #bcc8d6", soil = "#161b26 #232b3a #364154",
			path = "#a9b5c4 #c8d2de #e6edf4", kerb = "#1c2230 #2c3546 #465268", rock = "#2f3850 #4b587a #7c8bb0",
			moss = "#1f6f6a #2fa08c #7fe0c0", trunk = "#3a4456 #56637a #8494ac", wood = "#4a5468 #6f7c92 #a2aec0",
			plank = "#8a96a8 #b2bccb #dbe2ea", leaf = "#0f7a72 #1fb094 #7ff0c4", leaf2 = "#4a3cc8 #7a6cf4 #b8b0ff",
			flower = "#ff4fa0 #ff86c0 #ffc4e0", wall = "#b8c4d2 #d6dfe8 #f6fafd", wall2 = "#39445a #55637e #8391ac",
			roof = "#1f2738 #333e54 #55637e", trim = "#ffffff #f2f7fb #ffffff", metal = "#4a5568 #74829a #aebaca",
			dark = "#0f131c #1b2230 #2f394c", glow = "#ff7a1c #ffa04c #ffd0a0", glow2 = "#12c8ff #54dcff #b4f2ff",
			water = "#0f6fa0 #1fa4cc #7fe4f4", cloth = "#ff5a2c #ff8250 #ffb48c",
		},
	},
	["anime"] = {
		studs = false, tilt = 0.8, edge = "cut", rock = "slab", crown = "soft", roof = "pagoda", material = M.SmoothPlastic,
		clear = { water = 0.2 }, grade = { 1.05, 1.08 }, trees = { "blossom", "broad", "bamboo", "crooked" }, density = { 2, 14, 0.22, 5 },
		colours = {
			ground = "#4fa648 #74c653 #aee06c", ground2 = "#8ccf4c #aee066 #d4f08c", soil = "#8a5c44 #b07e60 #d0a284",
			path = "#cdbfa4 #e4d9c0 #f7f0de", kerb = "#8d93a6 #b2b7c6 #d9dce4", rock = "#6d7694 #9aa3bc #d2d5de",
			moss = "#4fa648 #7ccc56 #b8e878", trunk = "#4a3440 #74525a #a07c7c", wood = "#7a3a2c #a8543c #d07a58",
			plank = "#b88058 #d8a67a #f0cca4", leaf = "#2c8f5a #4cb865 #a8e67c", leaf2 = "#e0719f #f8a2c4 #ffdcea",
			flower = "#f0609c #ff98c0 #ffdcea", wall = "#e8e0d4 #f6f1e8 #ffffff", wall2 = "#c23a34 #e25448 #f8846c",
			roof = "#2c4a78 #42699c #7096c0", trim = "#b8302c #d8483c #f07458", glow = "#ffb450 #ffd488 #fff0c8",
			water = "#2a86d0 #4cb0ec #a0e0fc", cloth = "#c82c3c #ec4c54 #ff8884",
		},
	},
	["block-built"] = {
		studs = false, tilt = 1.2, edge = "square", rock = "brick", crown = "brick", material = M.SmoothPlastic, clear = { water = 0 },
		grade = { 1.05, 1 }, density = { 3.4, 20, 0.12, 6 },
		colours = {
			ground = "#33702f #4f913c #86bd4a", ground2 = "#5f8f2f #86b03e #b4d560", rock = "#45405c #6e6888 #a8a2b8",
			path = "#9a7448 #c49a64 #e6c48c", water = "#15608c #1f92b4 #6fdcdc", leaf = "#1c5c34 #3a8f3c #92cc4c",
		},
	},
	["low-poly"] = {
		studs = false, tilt = 1, edge = "cut", rock = "facet", crown = "facet", material = M.SmoothPlastic, clear = { water = 0.1 },
		grade = { 0.85, 1.05 }, density = { 1.6, 6, 0.35, 6 },
		colours = {
			ground = "#5f9a5c #83b768 #b2d07c", ground2 = "#9cbc62 #bccf78 #dce39a", soil = "#94684c #b98a66 #d6ac86",
			path = "#d2ab78 #e6c798 #f6e2bc", kerb = "#8c8f9c #adb0ba #d0d2d8", rock = "#6c7488 #949cac #c6cad2",
			trunk = "#6b4a3a #8f6850 #b48c70", leaf = "#2f7a62 #4fa070 #9acb80", leaf2 = "#d8763c #f09c54 #ffcc84",
			roof = "#b04a3c #d46c54 #f09a7c", water = "#3a8fb4 #5cb4cc #a4dce0",
		},
	},
	["horror"] = {
		studs = false, tilt = 1.5, edge = "square", rock = "slab", crown = "slab", material = M.SmoothPlastic,
		materials = { wall = M.WoodPlanks, wood = M.Wood, plank = M.WoodPlanks, path = M.Ground, soil = M.Ground, rock = M.Slate, metal = M.CorrodedMetal },
		clear = { water = 0.1 }, grade = { 0.45, 0.78 }, trees = { "bare", "pine", "bare" }, density = { 2, 13, 0.2, 5 },
		colours = {
			ground = "#364236 #495444 #666f54", ground2 = "#494539 #605947 #7f765b", soil = "#39302a #4b4038 #635749",
			path = "#5c5143 #786953 #99876c", kerb = "#51535c #6e6f78 #929298", rock = "#41454d #5f636c #888c93",
			moss = "#425134 #5c6b41 #7f8a50", trunk = "#3b332f #544942 #74665a", wood = "#4b3b31 #6a5649 #907760",
			plank = "#726551 #95856f #baab8c", leaf = "#2c4439 #435c49 #687c57", leaf2 = "#4a4a3c #68654c #8a8260",
			flower = "#6f272a #a63939 #a8483e", wall = "#726e62 #958f80 #beb7a3", wall2 = "#5b5e5b #797e79 #9fa39e",
			roof = "#3d373b #564e55 #786c6f", trim = "#959085 #b8b3a4 #aca797", metal = "#5c4f4c #836b61 #b29685",
			glow = "#ffb04a #ffcc80 #ffe9c0", glow2 = "#7fc8a0 #a8e0bc #d8f4e0", water = "#263737 #364b49 #546c6f",
			cloth = "#741d22 #a12e34 #9c3c38",
		},
	},
}

-- One light for each style, and some for a time of the day that fits several. Judge colour under it.
local LIGHTS: { [string]: Core.Light } = {
	["studs"] = {
		clock = 14, latitude = -14, brightness = 2.6, exposure = 0, ambient = "#8a8f98", outdoor = "#98a4b4", softness = 0.1,
		air = { density = 0.22, offset = 0.2, colour = "#cfe6ff", decay = "#8fb8e8", glare = 0, haze = 0.6 },
		bloom = { intensity = 0.25, size = 20, threshold = 1.6 }, grade = { brightness = 0.01, contrast = 0.08, saturation = 0.12, tint = "#ffffff" },
		clouds = { cover = 0.52, density = 0.55, colour = "#ffffff" },
	},
	["modern-studs"] = {
		clock = 15.6, latitude = -12, brightness = 3, exposure = 0, ambient = "#4a5270", outdoor = "#7480a0", top = "#3a2a10", softness = 0.15,
		air = { density = 0.3, offset = 0.1, colour = "#c4dcf0", decay = "#6f90c0", glare = 0.2, haze = 1.4 },
		bloom = { intensity = 0.45, size = 28, threshold = 1.3 }, grade = { brightness = 0, contrast = 0.14, saturation = 0.12, tint = "#fff8ec" },
		rays = { intensity = 0.1, spread = 0.7 }, clouds = { cover = 0.55, density = 0.6, colour = "#fff6ea" },
	},
	["modern-roblox"] = {
		clock = 14.8, latitude = -10, brightness = 2.7, exposure = 0, ambient = "#6a7078", outdoor = "#8c97a6", softness = 0.2,
		air = { density = 0.28, offset = 0.15, colour = "#d8e6f2", decay = "#94aac4", glare = 0.1, haze = 1.2 },
		bloom = { intensity = 0.3, size = 24, threshold = 1.5 }, grade = { brightness = 0.01, contrast = 0.09, saturation = 0.05, tint = "#fffaf2" },
		rays = { intensity = 0.06, spread = 0.6 }, clouds = { cover = 0.5, density = 0.5, colour = "#ffffff" },
	},
	["simulator"] = {
		clock = 13.8, latitude = -20, brightness = 2.1, exposure = -0.05, ambient = "#8078ac", outdoor = "#8c90c4", softness = 0.35,
		air = { density = 0.2, offset = 0.25, colour = "#b8e0ff", decay = "#98b4ff", glare = 0, haze = 0.5 },
		bloom = { intensity = 0.3, size = 24, threshold = 1.7 }, grade = { brightness = 0, contrast = 0.1, saturation = 0.24, tint = "#ffffff" },
		clouds = { cover = 0.56, density = 0.7, colour = "#ffffff" },
	},
	["cartoon"] = {
		clock = 15.8, latitude = -14, brightness = 2.7, exposure = 0.05, ambient = "#7a6c98", outdoor = "#9a90b8", top = "#30200c", softness = 0.3,
		air = { density = 0.26, offset = 0.2, colour = "#d8e4ff", decay = "#a89cd8", glare = 0.1, haze = 1 },
		bloom = { intensity = 0.35, size = 26, threshold = 1.4 }, grade = { brightness = 0.01, contrast = 0.08, saturation = 0.12, tint = "#fff8ee" },
		clouds = { cover = 0.58, density = 0.75, colour = "#fff4f0" },
	},
	["dark-fantasy"] = {
		clock = 22.6, latitude = -20, brightness = 3.4, exposure = 0.95, ambient = "#5a5d74", outdoor = "#7f88a8", top = "#1c2436", bottom = "#241e30", softness = 0.25,
		air = { density = 0.42, offset = 0, colour = "#7f86a4", decay = "#3a3650", glare = 0, haze = 2.2 },
		bloom = { intensity = 0.8, size = 34, threshold = 1.1 }, grade = { brightness = 0, contrast = 0.16, saturation = -0.02, tint = "#f4f0f6" },
		clouds = { cover = 0.7, density = 0.7, colour = "#5c6480" },
	},
	["futuristic"] = {
		clock = 6.6, latitude = -20, brightness = 2.1, exposure = 0.2, ambient = "#4c5c84", outdoor = "#7488b8", top = "#40281c", bottom = "#14284c", softness = 0.2,
		air = { density = 0.34, offset = 0.05, colour = "#9cc0e0", decay = "#4c5c98", glare = 0.4, haze = 1.8 },
		bloom = { intensity = 0.9, size = 34, threshold = 1.05 }, grade = { brightness = 0, contrast = 0.15, saturation = 0.08, tint = "#f2f8ff" },
		clouds = { cover = 0.45, density = 0.4, colour = "#ffd8c4" },
	},
	["anime"] = {
		clock = 15, latitude = -18, brightness = 2.5, exposure = -0.05, ambient = "#5f6ca0", outdoor = "#7c8cc0", top = "#2c2008", softness = 0.05,
		air = { density = 0.25, offset = 0.15, colour = "#bcdcff", decay = "#7cacf4", glare = 0.2, haze = 0.9 },
		bloom = { intensity = 0.45, size = 32, threshold = 1.4 }, grade = { brightness = 0, contrast = 0.14, saturation = 0.2, tint = "#fffaf4" },
		rays = { intensity = 0.08, spread = 0.8 }, clouds = { cover = 0.62, density = 0.95, colour = "#ffffff" },
	},
	["block-built"] = {
		clock = 16.2, latitude = -8, brightness = 3, exposure = 0, ambient = "#40486a", outdoor = "#6a769c", top = "#40260c", softness = 0.2,
		air = { density = 0.34, offset = 0.05, colour = "#c0d4ec", decay = "#6078b0", glare = 0.2, haze = 1.6 },
		bloom = { intensity = 0.6, size = 30, threshold = 1.2 }, grade = { brightness = 0, contrast = 0.15, saturation = 0.12, tint = "#fff6e8" },
		rays = { intensity = 0.12, spread = 0.7 }, clouds = { cover = 0.55, density = 0.6, colour = "#fff0e0" },
	},
	["low-poly"] = {
		clock = 16.6, latitude = -6, brightness = 2.7, exposure = 0, ambient = "#7c7490", outdoor = "#a094b0", top = "#40240c", softness = 0.3,
		air = { density = 0.25, offset = 0.15, colour = "#f4dccc", decay = "#a898c4", glare = 0.2, haze = 1.6 },
		bloom = { intensity = 0.35, size = 28, threshold = 1.4 }, grade = { brightness = 0.02, contrast = 0.04, saturation = 0.04, tint = "#fff6ec" },
		clouds = { cover = 0.4, density = 0.5, colour = "#fff0e6" },
	},
	["horror"] = {
		clock = 22.8, latitude = -16, brightness = 3, exposure = 0.95, ambient = "#3c4a50", outdoor = "#5e727a", top = "#2c3c44", softness = 0.5,
		air = { density = 0.5, offset = 0, colour = "#6c8084", decay = "#2a363a", glare = 0, haze = 2.8 },
		bloom = { intensity = 0.7, size = 34, threshold = 1.05 }, grade = { brightness = 0, contrast = 0.18, saturation = -0.22, tint = "#e6f0ea" },
		clouds = { cover = 0.85, density = 0.8, colour = "#38434a" },
	},
	["sunset"] = {
		clock = 17.4, latitude = -2, brightness = 2.6, exposure = 0.05, ambient = "#584a68", outdoor = "#8a7488", top = "#5a3010", softness = 0.2,
		air = { density = 0.34, offset = 0.1, colour = "#f2c8a0", decay = "#8a6088", glare = 0.5, haze = 1.9 },
		bloom = { intensity = 0.5, size = 32, threshold = 1.15 }, grade = { brightness = 0, contrast = 0.12, saturation = 0.1, tint = "#fff0e0" },
		rays = { intensity = 0.16, spread = 0.75 }, clouds = { cover = 0.5, density = 0.5, colour = "#ffd8c0" },
	},
	["night"] = {
		clock = 0, latitude = -18, brightness = 1.6, exposure = 0.25, ambient = "#1f2a4c", outdoor = "#34467a", top = "#20304c", softness = 0.3,
		air = { density = 0.34, offset = 0, colour = "#3c5488", decay = "#141c3c", glare = 0, haze = 1.6 },
		bloom = { intensity = 0.9, size = 36, threshold = 1 }, grade = { brightness = 0, contrast = 0.15, saturation = 0.1, tint = "#eaf0ff" },
		clouds = { cover = 0.4, density = 0.4, colour = "#4c5c88" },
	},
	["cave"] = {
		clock = 0, latitude = 0, brightness = 0, exposure = 0.35, ambient = "#3a3450", outdoor = "#3a3450", softness = 0.3,
		air = { density = 0.4, offset = 0, colour = "#2c2840", decay = "#100e1c", glare = 0, haze = 1.4 },
		bloom = { intensity = 1, size = 36, threshold = 0.95 }, grade = { brightness = 0, contrast = 0.16, saturation = 0.12, tint = "#fff4ea" },
	},
	["deep"] = {
		clock = 13, latitude = 0, brightness = 1.6, exposure = 0.2, ambient = "#1c3a5e", outdoor = "#3f7f9c", top = "#20484c", bottom = "#123a6a", softness = 0.4,
		air = { density = 0.44, offset = 0.05, colour = "#3fa4c4", decay = "#0c2c5a", glare = 0, haze = 2.6 },
		bloom = { intensity = 0.9, size = 36, threshold = 1 }, grade = { brightness = 0.01, contrast = 0.16, saturation = 0.16, tint = "#e6fbff" },
	},
}
Core.lights = LIGHTS

-- Making a style ---------------------------------------------------------------------------

local function rampOf(text: string, saturation: number, value: number): Ramp
	local colours: { Color3 | string } = {}
	for _, hex in string.split(text, " ") do
		local h, s, v = Color3.fromHex(hex):ToHSV()
		table.insert(colours, Color3.fromHSV(h, math.clamp(s * saturation, 0, 1), math.clamp(v * value, 0, 1)))
	end
	return Core.palette(colours, 7)
end

local ready: { [string]: Style } = {}
local current: Style

-- The style `name`, on the land of `theme`. The tints of a theme win over those of the style, which
-- grades them; `trim`, `metal` and the like stay the style's own.
function Styles.get(name: string, theme: string?): Style
	local key = `{name}/{theme or ""}`
	local found = ready[key]
	if found then
		return found
	end
	local plan = PLANS[name]
	if plan == nil then
		error(`WorldKit has no style called {name}: {table.concat(Styles.names(), ", ")}`, 2)
	end
	local land = Styles.themes[theme or "grove"]
	if land == nil then
		error(`WorldKit has no theme called {theme}`, 2)
	end
	local s, v = plan.grade[1], plan.grade[2]
	local ramps: { [string]: Ramp } = {}
	for role, text in BASE do
		ramps[role] = rampOf(text, s, v)
	end
	for role, text in plan.colours do
		ramps[role] = rampOf(text, 1, 1)
	end
	for role, text in land.colours or {} :: Colours do
		ramps[role] = rampOf(text, s, v)
	end
	ramps.tip = ramps.tip or ramps.leaf
	local materials = table.clone(plan.materials or {})
	materials.glow, materials.glow2 = M.Neon, M.Neon
	if theme == "volcano" then
		materials.water = M.Neon
	elseif theme == "snow" and materials.ground then
		materials.ground = M.Snow
	elseif (theme == "desert" or theme == "beach") and materials.ground then
		materials.ground = M.Sand
	elseif (theme == "volcano" or theme == "cave") and materials.ground then
		materials.ground = M.Slate
	end
	local clear = table.clone(plan.clear or {})
	if theme == "volcano" then
		clear.water = 0
	end
	found = {
		name = name,
		studs = plan.studs == true,
		snap = plan.snap or 0,
		tilt = plan.tilt or 1,
		edge = plan.edge or "square",
		rock = plan.rock or "slab",
		crown = plan.crown or "slab",
		roof = plan.roof or "gable",
		material = plan.material or M.SmoothPlastic,
		materials = materials,
		ramps = ramps,
		clear = clear,
		trees = if theme == nil and plan.trees then plan.trees else land.trees,
		fill = land.fill,
		bloom = land.bloom,
		wood = land.wood,
		things = land.things,
		density = { props = plan.density[1], dressing = plan.density[2], bare = plan.density[3], steps = plan.density[4] },
		light = name,
	}
	ready[key] = found
	return found
end

function Styles.names(): { string }
	local names = {}
	for name in PLANS do
		table.insert(names, name)
	end
	table.sort(names)
	return names
end

-- Makes a style current, alone or on the land of a theme, and gives its table back.
function Styles.use(name: string?, theme: string?): Style
	if name then
		current = Styles.get(name, theme)
	end
	return current
end

-- The style with single ramps replaced: kit.mix("modern-studs", "jungle", { rock = "#6b3a28 #a8623c #dc9a68" }).
function Styles.mix(name: string, theme: string?, colours: Colours): Style
	local new = table.clone(Styles.get(name, theme))
	new.ramps = table.clone(new.ramps)
	for role, text in colours do
		new.ramps[role] = rampOf(text, 1, 1)
	end
	current = new
	return new
end

Core.styleOf = function(options)
	local wanted, theme = options.style, options.theme
	if typeof(wanted) == "string" then
		return Styles.get(wanted, theme)
	elseif wanted then
		return wanted
	elseif theme then
		return Styles.get(current.name, theme)
	end
	return current
end
current = Styles.get("modern-studs")

return Styles
