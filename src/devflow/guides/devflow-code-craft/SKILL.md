---
name: devflow-code-craft
description: Write code that is clean, fast and reusable - Roblox Luau first, the rules hold for any language - with a professional order of work, a project layout, typed modules, safe remotes and player data, measured performance, tests and a library of own systems for later projects. Load it before you write or change more than a few lines of code.
---

# Code that the next game can use too

## The order of work

1. **Read.** The code around the change, its conventions, its tests, how it starts. Follow what is
   there: a second style in one project is worse than an imperfect one.
2. **Look in the library** (`library_search`, see the end): tested beats new.
3. **Name the interfaces.** Before any body: which modules, who owns which data, the functions and
   signals the others use, with types. If you cannot say in one sentence what a module does, split
   or merge it.
4. **The smallest design that carries the next two features.** Ask what will most likely be wanted
   next (a second currency, a third weapon) and check that it would be a new line of configuration
   or a new module, not a change in five files. Build nothing for it yet.
5. **Write** it in slices that run: one feature from input to result, then the next.
6. **Test** the ordinary case, the empty one, the wrong one and the one that fails half way.
7. **Measure** if it runs every frame, for many things or over the network. Do not guess.
8. **Review** your own diff with the list below, and take out what is not needed.
9. **Keep** what is general with `library_save`.

For a small fix: 1, find the cause, 5, 6, 8, and touch nothing else.

## Layout of a Roblox project

One script starts each side, everything else is a ModuleScript
([script locations](https://create.roblox.com/docs/scripting/locations)).

```
src/shared/   Config/  Remotes.luau  Types.luau  + library modules   -> ReplicatedStorage.Shared
src/client/   Main.client.luau  Controllers/                         -> ReplicatedStorage.Client
src/server/   Main.server.luau  Services/                            -> ServerScriptService.Server
```

With **Rojo** (`"emitLegacyScripts": false` makes `.client.luau` a Script with RunContext Client,
which may live in ReplicatedStorage):

```json
{ "name": "Game", "emitLegacyScripts": false, "tree": { "$className": "DataModel",
  "ReplicatedStorage": { "Shared": { "$path": "src/shared" }, "Client": { "$path": "src/client" } },
  "ServerScriptService": { "Server": { "$path": "src/server" } } } }
```

**Studio only:** the same folders in the Explorer; Script Sync (right click a folder) keeps them as
files on disk. Do not turn a project from one way to the other unless the user asks.

Clients can read everything in ReplicatedStorage: prices are fine there, secrets are not. Templates
only the server uses go to ServerStorage. A feature is one folder's worth: its service, its
controller, its config, named alike (`ShopService`, `ShopController`, `Config/Shop`); a module past
300 lines usually does two things.

## A module

```lua
--!strict
-- Shop: sells items for coins. Server only. The prices are in Config.Shop.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Config = require(ReplicatedStorage.Shared.Config.Shop)
local Remotes = require(ReplicatedStorage.Shared.Remotes)
local Data = require(script.Parent.Data)

export type Result = "bought" | "unknown" | "poor" | "unavailable"

local Shop = { Needs = { "Data" } }

function Shop.buy(player: Player, id: string): Result
	local item, profile = Config.Items[id], Data.get(player)
	if not item then
		return "unknown"
	elseif not profile then
		return "unavailable"
	elseif profile.Data.coins < item.price then
		return "poor"
	end
	profile.Data.coins -= item.price
	table.insert(profile.Data.items, id)
	return "bought"
end

function Shop.Init(_self: any)
	Remotes.Buy:Handle(function(player, id)
		Remotes.Bought:Fire(player, id, Shop.buy(player, id))
	end)
end

return Shop
```

- `--!strict` in every file, types on what others call. `any` only at a border, with a check.
- Early returns instead of nested `if`. One name for one thing.
- The core (`Shop.buy`) is a plain function: other code and tests can call it without a remote.
- Results have names (`"poor"`), not `nil` for five reasons. Errors are for mistakes in the code.
- Comments say why. Code that needs a comment to say what it does needs better names.
- If two modules need each other, a signal or a third module is missing.

**One place for numbers.** Everything a designer would change is in `Config`, one ModuleScript for
each topic, with a type, and nowhere else.

```lua
if distance < 12 then humanoid:TakeDamage(25) end -- bad: written in three places, changed in two
if distance < sword.range then humanoid:TakeDamage(sword.damage) end -- good
```

**Data flows one way.** Each piece of state has one owner. Others ask it to change something by a
function and hear of it by a signal or an attribute. The client shows state, it does not own it.
More than two flags that exclude each other are one state: use `state-machine`.

## Connections end

The engine never collects a connected handler or what it refers to, and tables with players as keys
keep them ([improve performance](https://create.roblox.com/docs/performance-optimization/improve)).

```lua
-- Bad: one more connection with every round
function startRound() goal.Touched:Connect(onGoal) end
-- Good: what the round made ends with the round. local round = Cleaner.new()
function startRound() round:Add(goal.Touched:Connect(onGoal)) end
function endRound() round:Clean() end
```

Ask of every `Connect`, `task.spawn` loop, `Instance.new` and table entry: what ends it? For players
it is `PlayerRemoving`, for characters `CharacterRemoving`, for instances `Destroying`. After every
wait check that what you use still exists: the player may be gone.

## Security: the server owns it, the client asks

Somebody who cheats controls their whole client
([security](https://create.roblox.com/docs/scripting/security/security-tactics)). They read every
LocalScript, ModuleScript, value and attribute that is replicated, call any remote with anything as
often as they like, set off `Touched` and ProximityPrompts from any distance, move their own
character and every loose part they own. So draw the line before the first line of code:

| Only on the server (ServerScriptService, ServerStorage) | May go to the client |
|---|---|
| money, items, health, cooldowns, chances and their rolls | the result, for showing it |
| loot tables and what is not revealed yet, other players' data | their own data, only what the screen needs |
| keys, webhooks, admin lists, checks against cheating | prices, names, pictures |
| templates of what must be earned | effects, sounds, screens |

Then ask for each remote, prompt, click and touch: *what does somebody gain who sends anything, a
thousand times a second, from anywhere?* If the answer is not "nothing", it is not finished.

```lua
-- Bad: the client says what happened
Hit.OnServerEvent:Connect(function(player, enemy, damage) enemy.Humanoid:TakeDamage(damage) end)
-- Good: the client says what it wants, the server knows the rest
Swing.OnServerEvent:Connect(function(player, enemy)
	if not limiter:Allow(player) then return end -- by the server's clock
	if typeof(enemy) ~= "Instance" or not enemy:IsDescendantOf(Enemies) then return end
	local weapon = Loadout.equipped(player) -- what the server gave them
	if weapon and Combat.canReach(player, enemy, weapon.range) then Combat.hit(player, enemy, weapon) end
end)
```

- **Intent, not result:** `Buy("Sword")`, never `SetCoins(500)`, a price, a damage, a time, a chance.
- **Check in this order:** rate, type (`typeof`), range (`x == x` against NaN, whole numbers, length
  of text, size of tables), then right: owns it, near enough, alive, not on cooldown.
- **Take first, then give,** without a wait between check and change, or two calls at once are paid
  twice. Trades change both sides in one step, on the server.
- **A prompt or a touch is a remote too:** check distance and cooldown again on the server.
- **Loose parts:** `SetNetworkOwner(nil)` for what decides something (a ball, a crate with loot).
- **Movement:** compare the distance walked with what is possible, with room for lag; put back before
  you kick. For shooters and races look at Roblox's server authority first.
- One list of remotes with their checks (`net`). No question to a client (`InvokeClient`): it may
  never answer. Admin commands check `player.UserId` against a list on the server.
- **From outside:** no `loadstring`, no `require` of a number, no free model whose scripts you have not
  read. An answer from HTTP is checked like one from a client. Keys come from
  `HttpService:GetSecret` ([secrets](https://create.roblox.com/docs/cloud-services/secrets)), never
  from the code, a value or a DataStore. Text of players shown to others goes through TextService.
- Do not hide the rules in the client and hope: obfuscation and a client that kicks itself stop nobody.

DevFlow looks for the plainest holes by itself after your work (and `studio_check` does in the
place), but it cannot judge whether a check is enough. That is your work.

**Send little and on change:** the item that was bought, not the whole inventory; never every frame.
About 500 messages a second and client are the limit for all remotes of a kind. What is replaced a
moment later goes by UnreliableRemoteEvent, under 1,000 bytes.

## Player data

Use `player-store`; if the project has its own system, hold it against these points
([best practices](https://create.roblox.com/docs/cloud-services/data-stores/best-practices)):

- `UpdateAsync`, not `SetAsync` after `GetAsync`. One key for each player with everything in it.
- One server at a time owns a record (session lock), or items get doubled.
- Loading failed: no play with new data that would later be saved over the real one.
- Try again with growing, uneven pauses; keep the order of writes. A failed write may have arrived.
- Save on leaving, on `BindToClose` (30 seconds for everything) and every few minutes.
- A version number and one migration for each change of form. Old migrations are never edited.
- Purchases: in `ProcessReceipt` write the `PurchaseId` and the goods into the data together, save,
  and only then answer `PurchaseGranted`. An id that is there already is not granted again.

## Performance

Make it right, measure in the MicroProfiler (Ctrl F6; name your parts with
`debug.profilebegin("Shop")` and `debug.profileend()`), change one thing, measure again. A frame at
60 a second has 16.7 ms for everything.

| Fact | So |
|---|---|
| Work on `Heartbeat`, `PreRender`, `PreSimulation` runs every frame | listen to a change instead; what may be late goes into `scheduler` or a loop with `task.wait(0.2)` |
| Searching the tree each frame is paid each frame | look things up once and keep them; tags (CollectionService) for many of a kind |
| Making and destroying is costly and replicates | `pool` for bullets, hits, coins; effects on the client only |
| A tween on the server sends each frame to everybody | send the event, tween on the client |
| Big trees created at once are sent at once | build maps in pieces, over frames |
| Same mesh and same texture are one draw call | import an asset once and duplicate it |
| Unanchored parts and precise collision cost physics | anchor what stands; `CollisionFidelity` Box or Hull |
| Humanoids are heavy | switch off states an NPC does not need, animate it on clients, or use an AnimationController instead |
| With streaming, distant instances do not exist on the client | `WaitForChild` with a time limit, react to tags being added, `Atomic` models for what belongs together |
| Parallel Luau needs several Actors and must not change instances | calculate after `task.desynchronize()`, apply after `task.synchronize()`; for thousands of rays or noise, not for ten |
| `--!native` speeds up calculation on the server | for hot, typed functions with numbers and buffers, after measuring; the total is limited |

```lua
-- Bad: 60 searches a second for each lamp
RunService.Heartbeat:Connect(function() map:FindFirstChild("Lamp").Light.Enabled = isNight() end)
-- Good: looked up once, and set only when it changes
Lighting:GetPropertyChangedSignal("ClockTime"):Connect(function() light.Enabled = isNight() end)
```

With many things the algorithm counts most: a table by key instead of a search in a list, a grid or
`workspace:GetPartBoundsInRadius` instead of everybody against everybody.

## Tests without a framework

Keep rules apart from the engine: a function from tables to tables can be tested anywhere. Services
come in as arguments or options (like `source` of `player-store`), so a test can hand over a bad one.

```lua
local function test(name: string, check: () -> ())
	local ok, problem = pcall(check)
	print(if ok then "ok" else "FAILED", name, problem or "")
end
test("too few coins buys nothing", function()
	local data = { coins = 5, items = {} }
	assert(buy(data, "Sword") == "poor" and data.coins == 5 and #data.items == 0)
end)
```

Run it with Lune when it is installed (`lune run tests/shop.luau`), otherwise in Studio through its
connected tools. Then play it with Studio's *Server & Clients* for what only exists there:
replication, streaming, leaving in the middle. For a bug, first a test that fails. Say in your
answer what you ran and what you could not.

## Review your diff before you say it is done

- Does each changed line serve the request? Remove what was tried and left, prints, dead code.
- What if it is nil, zero, negative, NaN, empty, called twice, called at the same moment by two?
- What if the player leaves here, the call fails here, the instance is destroyed here?
- Does every connection, thread and table entry end?
- What does a cheater gain at each remote, prompt and touch? What can players read that they should not?
- Is a number, a name or a rule written twice? Is there a function in the project for this already?

## A system of your own

Build one when the **second** use is in sight, not before; two similar functions are cheaper than a
wrong abstraction. Then:

1. Write down what differs between the uses. That becomes configuration, on top or handed to `new`.
   All else is fixed.
2. No name from this game inside: no `Dragon`, no path like `workspace.Map`. Instances, tables and
   functions come in from outside; what happens goes out by a signal or a callback.
3. A small public face, three to seven functions, few options: each one doubles the cases.
4. It stands alone or needs only library modules, and says by name what is wrong with its input.
5. A head comment: what it is, an example that runs, what it does not do. Tests, also for failure.

`DragonEggs.hatch(player)` serves one game, `Weighted.new(Config.Eggs.Forest):Pick(luck)` any.

## The library

It belongs to the user and goes with them into every project.

- `library_search(query, kind)`: before you write anything general, in English, `kind: "code"`.
- `library_get(id)`: how to use it, and its files. Read the head of the file before you use it.
- `library_add_to_project(id, folder)`: copies it, for example to `src/shared`. A different file that
  is there already stays, and you are told. Do not edit the copy for one game: configure it, or
  improve it for all and save it again.
- `library_save(id, kind, title, about, use, tags, files)`: when a system is general, tested and was
  used for real. The same id again adds a version. Not for code that holds this game's names.

Ready from the start: `signal`, `cleaner`, `net`, `player-store`, `state-machine`, `pool`, `spring`,
`loader`, `scheduler`, `weighted`. A new game usually begins with `loader`, `net`, `player-store`
and `cleaner`. If the project already has something for the same job, stay with that.

## In any other language

The order of work, the review and the rules for systems hold as they are. Run the language's own
formatter, linter and type checker before you finish. The standard library before a package. Handle
errors where something can be done about them. No secret and no path of this computer in the code.
