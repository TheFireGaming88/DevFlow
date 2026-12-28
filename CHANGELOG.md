# Changelog

## 1.3.2 (2026-12-28)

- **Maya connects without a port number.** The page asked for a port, and Maya shows one: that of its own MCP server
  (27211), where DevFlow's scripts cannot run. DevFlow took it, and Maya then refused to open it a second time. The field is
  gone. Maya now takes the first free port when it starts and writes it down, and DevFlow reads it there. A wrong number
  saved by an earlier version is ignored.
- **The green dot means that Maya answers.** It was green as soon as any program accepted a connection. DevFlow now runs a
  tiny script in Maya and looks again every minute.
- **Clearer advice**: when Maya does not answer, restarting it once is all there is to do.
- **Long work no longer ends with "Autocompact is thrashing".** Claude Code gives up when its working memory is full again
  right after each summary, which a few large files or tool answers can cause. DevFlow now makes the memory 100,000 tokens larger
  for that task, goes on in the same session, and does it again if needed, up to five times. The next task starts with the
  usual size, which keeps the tokens low.
- **Setup** replaces an installed 1.3.2 with a newer build of 1.3.2 and says so. Chats, projects, skills and settings stay.
- The phone shows the model and effort of a request from its first second, not only once Claude has started.

## 1.3.1 (2026-12-28)

- **The right model for each request.** Opus with high effort stays the default. When a request needs less (or
  more), DevFlow says so before it starts: "For this request: Sonnet, medium", with the reason. One click takes it,
  another keeps your choice, a third follows the advice from now on. The judgement comes with the reading of the
  request that happens anyway, so it costs next to nothing. The effort now stands beside the model.
- **Code that holds against cheaters.** Claude plans who may see and do what before it writes, keeps money, items,
  chances, keys and other players' data on the server, and checks every remote, prompt and touch there. The
  reviewer plays the cheater first.
- **DevFlow looks itself, without tokens.** After the work it reads the Luau scripts that were written: keys in the
  code, unread foreign code, data services on the client, clients that name a damage or a price, servers that use a
  client's value unchecked. Claude closes what it finds before it answers; what is left is told to you.
  `studio_check` does the same in the open place.
- **Light and mood**, a new part of the repertoire: fifteen styles of light (golden hour, clear day, overcast, misty
  dawn, violet dusk, moonlight, neon night, storm, dread, torchlight, ember, deep water, toxic, dream, anime sky), each shown
  on the same street and in two other places. Behind them a guide that chooses by game, moment and the other
  styles, an area of its own for such requests, and LightKit: soft changes, zones, a day that passes, living lamps,
  flashes and a check.
- **The work live on the phone.** The app shows each step while it happens: what Claude says, reads, changes and
  runs, its helpers, captures, time, model and what was asked. Finished work can be opened the same way.
- **An easier app**: running work, Studio, Maya and plan usage at a glance, search in the conversations, effort and
  what to do at the usage limit beside the model, and the advice on the model with its own buttons. The app has
  to be updated once: install the new file over the old one, the connection stays.
- **No tap is lost in the app** when a message arrives while the finger is on a button.
- **Tidier code**: one folder's worth per feature, one task per module, nothing that runs without need.
- **Roblox Studio stays connected.** Studio looks every few seconds for the program that connects it, and
  DevFlow only ran that program during a task and asked at once who was there. DevFlow now keeps it running for
  as long as Studio is open, starts it afresh when it has lost Studio, and ends copies that nobody owns any more.
- **A lost connection heals during the work.** Reading is done again by itself; after a change that was cut off,
  Claude is told to look before it repeats it.
- **Maya connects by itself.** Once Maya is connected in a project, its port opens at every start of Maya and is
  opened again when it was closed. Switched off on the Connections page, it stays off. Autodesk's own server is
  no longer started beside DevFlow's: it asked for permission at every start.
- **Connected once, connected in every project**, unless you switched it off there.
- **You see it.** Below the conversations, a dot shows whether Studio and Maya are within reach.
- **Far fewer tokens for documents.** A PDF is one page and one step: DevFlow brings the layout and the pictures,
  prints it, and says which sheet is too long or half empty. The same six-page game design document took
  92 % fewer cache reads, 87 % fewer cache writes and 83 % less output than with 1.3.0 (one run each).
- **Fewer tokens everywhere.** Long answers of Studio are cut and repeated console lines told once; a helper is
  started only when it saves more than it costs; the critic looks once; a long conversation is summarised earlier.
  Claude no longer downloads or builds tools just to check something, and does not read library parts that are
  tested already; what it could not run, it says. A daily-missions system in Luau took 66 % fewer cache reads,
  16 % fewer cache writes and 20 % less output than with 1.3.0 (one run each).

## 1.3.0 (2026-12-26)

- **Goes on after the usage limit for real.** Claude Code ends a turn politely when the limit cuts it off,
  and DevFlow took that for finished work. It now recognises it, waits for the reset and continues.
- **Real meshes in the Roblox place.** A model made in Maya arrives as textured MeshParts stored as assets of
  the game, with joints or bones, in place of scripts full of mesh data. Pictures are stored as image assets
  and the library's kits are installed in one step. The place must be published once.
- **Maya and Roblox Studio are checked before the work starts.** When one does not answer, DevFlow stops,
  says which and asks, instead of building something else.
- **Finished games are checked.** Claude plays the game through and looks for leftovers in the air, plain
  meshes, bare maps, empty pictures and cut off text before it calls the game finished. Tried on a map of
  25,000 parts: every part is looked at and healthy trees are not taken for leftovers.
- **Real Roblox studs**, the small square ones: on blocks, on meshes and on interfaces. Round building-brick
  studs are gone, and the check of a game reports them.
- **Creatures in the modern studs style, rebuilt**: mean heads, layered plates, horns and claws, one mesh per
  material and joints where they move.
- **Environments are styles now, not fixed places.** Eleven styles (modern Roblox studs, studs, modern Roblox,
  simulator, cartoon, dark fantasy, futuristic, anime, block-built, low poly, horror) for any place: town,
  jungle, arena, lobby, mine, plots. The kit dresses the ground densely and measures whether a map is still bare.
- **Interfaces at a professional level**, in ten styles, each with a whole example scene and 192 colour icons
  (136 of our own, 56 from Microsoft's Fluent Emoji, MIT). A new studs style with sharp corners, dark outlines and tiled studs;
  glossy simulator, neon glass and anime redone.
- **The pictures you attach are the measure.** The helpers and the reviewer see them and compare with them.
- **Fewer tokens for models and maps.** A model's script stays a file of the project and Maya runs it from there:
  a change is one edit, no longer the whole script again. Claude works from the kits' tables, not their source.
  Running the script again replaces what its last run made and touches nothing else in the scene.
- **Your own icons.** DevFlow finds your folder of icons, or you choose it in the settings. Claude looks there
  and uses one where it is at least as good as what it would draw.
- **Markdown files open in the chat**, formatted or as written.
- A `devflow` command that is ended from outside also ends Claude Code, which kept working on its own.

## 1.2.0 (2026-12-26)

- **Goes on by itself after the usage limit.** At the five-hour limit DevFlow waits for the reset and
  continues in the same session. On by default; below the message box you choose how many five-hour
  windows a request may use, or switch it off. Windows is asked not to sleep meanwhile.
- **Video director.** Trailers, short vertical clips and animated titles with sound, each built on a
  hook for the first two seconds and on reasons to stay: Claude plans the shots, draws or records them,
  edits, watches the result as a stranger would and corrects. Recording of the Roblox, Roblox Studio
  and Maya windows on Windows.
- **Claude sees and hears videos**, its own and those you attach (up to 500 MB): frames from the moments
  that count and, on one time line, movement, cuts, loudness, beat, names of sounds and spoken words.
- **Images.** Thumbnails, icons and covers, also checked at the size they are seen in a list.
- **Real sounds and music instead of a synthesizer.** More than 250 recordings under 102 names (blows, blades, magic, fire,
  thunder, explosions, steps, creatures, buttons, prizes, cartoon gags, trailer hits), fourteen pieces of music
  from epic to phonk, cosy and eerie, and seven ambiences, all free to use without naming anybody; more is searched at the Internet
  Archive and, after your yes, Wikimedia Commons. Claude puts the loudest moment of each on the picture's frame, leaves a breath of silence before a blow and cuts on the music's
  bars; loudness and peaks are measured. Made-up sounds remain as an addition.
- **Interfaces for games in nine styles**: studs in 3D, glossy simulator, anime shop, anime index, neon glass,
  cosmic, pixel fantasy, torn ink and editorial. Windows, buttons, tabs, bars, counters, prizes, notices and
  prompts that open, answer to the finger and make sounds, 61 icons, boards that stand in the world, for mouse,
  touch and gamepad; previews as pages and one Luau kit that builds them in Roblox.
- **3D models in a style of their own, modern Roblox unless you say otherwise.** Forms with clean planes
  and crisp edges, blades that end in points, layered armour, ringed horns, rings of wool and hair, a
  pose. Each style (also cute, dark fantasy, anime, low poly, studs, towards realism) is written down in
  numbers that Claude holds the model against. Soft skins, eyes, wings, scales and feathers as before.
- **Painted textures.** One texture for a whole model: a gradient on every piece, a light line on every
  edge, shadows, and where wanted relief, roughness, metal and glow as pictures of their own.
- **3D effects in layers.** Slashes, shock waves, domes, columns and bursts as meshes with textures that
  boil and burn away, lightning, sparks, splinters, lit smoke, ground that cracks and glows, impact
  frames; flipbook sheets for particles; and a filmed preview before anything goes into Roblox.
- **A repertoire of styles.** The new page **Repertoire** shows 54 styles for models, effects, animations,
  worlds, interfaces and sound: a picture, a short clip or a sound, what it is, the words that call it and a
  button that puts it into your request. A style is named in Italian or English; you can add your own.
- **A library of finished work.** Eleven models, seven cinematic effects, eleven character animations, a cutscene,
  kits for interfaces, sounds and worlds, and ten Luau modules (saved data, remotes, states, pools, springs, ...).
  Claude starts from them, and puts what it builds well there, for your other projects too.
- **Models in very different styles, finished from the start**: ink strokes and outlines (anime), embossed
  studs, bodies laid from bricks, hand-painted, low poly, sci-fi; shadows painted in as the style asks.
- **As few triangles as the look allows.** Paint, shadows and lines are taken from the fine model, then every
  triangle goes that nobody misses. The storm ram went from 42,144 to 7,656 at the same look, the others
  to between a half and a twentieth.
- **Animations in five styles**: realistic, anime, cartoon, exaggerated and heavy. Feet stay where they
  stand, joints arrive one after the other, hair and cloth swing by themselves, faces change; the same clip
  plays in the preview and in Roblox, on characters, skinned meshes and creatures.
- **Cutscenes as a director makes them**: shots, actors, clips and cues in one file, seen as film first and
  played in the game by the same data, with bars and a skip button.
- **Effects as scenes**: the light of the world goes, gather, silence, impact frame, break; with a Luau player.
- **Effects drawn like an anime**, picture by picture: auras in five kinds that lick round the body, blade
  bands of water, fire, ice, shadow and wind, also as sheets for Roblox.
- **Worlds** from a plan in data: terrain, buildings, plants, light and air, in layers of depth.
- **Maya catches up with Blender**: look into objects and closed scenes, look up commands, x-ray, wire and
  flat views, several moments of an animation in one picture, free models and materials from Poly Haven
  (asks first), and script errors that show their line.
- **Skills made for Blender** are found too and rewritten for Maya when you accept one.
- **Learns from every answer.** Thumbs up or down, what you correct and what you ask to change become
  short rules for this project, seen and removable on the page **Experience**.
- **Cleaner code.** A guide for reusable systems, and a second pair of eyes on larger changes.
- Scripts for Maya know the project's folder (`FOLDER`).
- **Requests aimed at the best result.** What you ask is read into points that you see under the
  message; Claude works through them, a separate reviewer looks at visual work, and points left open
  are taken up again without being asked.
- **Results in the conversation**: pictures, videos and sounds to look at, play and save.
- `devflow doctor` says whether pictures and videos can be made.
- A download of a skill, FFmpeg or the listening tools is tried again when the server is busy for a moment;
  a skill then also comes through GitHub's API.
- A locked file or a full disk on the PC no longer ends the messages to the phone.

Not tried yet: recording, the new Maya tools and the effects with the real programs. See
KNOWN_LIMITATIONS.md.

## 1.1.1 (2026-12-23)

- **A task no longer stays "in progress" for ever without doing anything.** Before Claude starts,
  DevFlow copies the project's files, so that the changes can be undone. On Windows that copy had no
  working time limit and did not notice **Stop**: when a file or a program held it up, Claude never
  started. It now takes 60 seconds at most, then the work goes on, and the conversation says that
  this task cannot be undone.
- **Stop always works.** Claude Code gets five seconds to end, then it is ended with everything it
  started. Work that does not react at all is given up after 30 seconds: the conversation and the
  folder are free again, and the log says where it hung.
- **The conversation says what happens before Claude answers**: the copy of the files, the start of
  Claude Code, and which applications (Roblox Studio, Maya) it waits for. A Claude Code that is not
  ready after three minutes is ended with a message.
- A task that was stopped before Claude started no longer starts it.
- A very long request can no longer block the start of Claude Code.

## 1.1.0 (2026-12-22)

- **No time limit.** A task works for as long as it needs. A configuration file from 1.0 is brought
  up to date once; the old one is kept beside it.
- **Auto mode is the default** in every conversation, old ones included. The menu next to the model
  switches to Accept edits. Where auto mode is not available DevFlow goes on with Accept edits.
- **Send live or into the queue.** A live message is read at the next step of the work that is
  running; a queued one starts after it.
- **Pictures.** What Claude captures in Roblox Studio or Maya, and the images it opens, show in the
  conversation, with a viewer.
- **An architect and helpers.** The chosen model decides and does the hardest part; Sonnet and Haiku
  helpers build the others, several at once.
- **Fewer tokens.** A shorter first request (13,300 instead of 19,900 tokens), sessions that go on
  instead of starting anew, no answer written twice, a cheaper reading of each request.
- **Android app**: notifications when everything is done, when something fails and when permission is
  needed; answers, requests and pictures from the phone, end-to-end encrypted.
- **Claude Code updates**: DevFlow looks for them at its start and offers a button.
- **The setup updates an installed DevFlow** and keeps conversations, projects, skills and settings.
  A copy of the database is made before it changes.
- Token counts of a continued session are no longer counted twice.

Not tried yet: the app on a real phone. See KNOWN_LIMITATIONS.md.

## 1.0.0 (2026-12-22)

The first release. It installs over a release candidate and keeps its data. New since
1.0.0rc3:

- Two published skills are on in every chat from the first message: caveman at level ultra
  (short answers, fewer tokens) and ponytail at level full (the smallest change that solves the
  task). They come with the program, unchanged and with their licences. `styles` under
  `[skills]` turns them off.

Not tried yet: a real Roblox Studio and a real Maya 2027 (the connections follow their
official documentation), and a signed-in Claude Code on Windows. See KNOWN_LIMITATIONS.md.

## 1.0.0rc3 (2026-12-22)

A third review looked at what Undo does to files. In 1.0.0rc1 and rc2 it could remove
files that were there before the task, in rare cases: use this version instead.

- Undo removes only files that were not there before the task. One that Git ignored before,
  that was moved into the project, or that lies in a repository of its own stays where it is,
  also when the task changed it, and the list of changes names it.
- Undo looks at the disk as well as at the snapshots, so later work in a file that Git
  ignores now, or whose name differs only in case, is not overwritten.
- It never writes or removes anything through a link to another folder, Windows junctions
  included. A folder that could not be read is not taken for empty.
- What it removes or replaces is kept for 30 days, in a folder the reply can open: something
  you saved while the task ran may be among it.
- Each file is replaced in one step: with a full disk it stays as it was, and the undo can
  be finished later. No task starts in the folder meanwhile. Line endings stay the same, and
  Git LFS files come back whole even when the task changed `.gitattributes`.
- When you changed a file again after the task, the page asks whether to undo anyway.
- A change made in the same second in which Git last looked, with the same size, is seen.
- A crash is noticed also when Windows gave the old process number to another program.

## 1.0.0rc2 (2026-12-22)

Corrections from two independent reviews of the first candidate.

- The first screen shows the outcome of connecting Roblox Studio or Maya, with the reason
  when it fails and a button to test again. Studio without an open place is not called
  connected; Maya's dialog and token settings are part of the steps.
- An old Claude Code is reported as too old, with a button to update it, and no longer hides
  a current one. A failed installation leaves its window open. When the sign-in has ended or
  the plan's limit is reached, the chat says so and what to do.
- Skill searches name the applications the project uses, look for every part of the work,
  prefer the original of a copied skill, and run for more kinds of requests.
- The chosen project is remembered. A request without a project works in a folder of its
  own, which the reply can open, never in the program's folder.
- What a task changed can be seen and undone in any folder, also without Git. An undo that
  stopped half way can be finished, and files renamed only in case come back.
- An empty project is taken for a Roblox game when Roblox Studio is on the computer, and
  models for Maya. Skills are proposed for short requests too, with the programs you use in
  mind; ones that hardly anyone uses are proposed only when there is little else.
- A task survives a computer that goes to sleep.
- Conversations can be renamed and deleted; projects can be edited (also when their folder
  moved), opened and removed from DevFlow without touching their files.
- A task that cannot start ends and says why; a crash is noticed while the page is open; a
  program left running by Claude no longer keeps a task "at work".
- Requests in line stay out of each other's context and show their answers under them. A
  removed request says so. "Go ahead" pressed in a second window starts nothing.
- Allowing a blocked action goes on with the task from any page. Any number of windows can
  be open. "Checks passed" appears only when a check of the project ran.
- Plans, their review and the reasons of refused actions are in Italian too.
- Runs change files with the editing tools instead of the shell, so there is less to approve,
  and a finished plan ends with the answer, not with internal step names.

## 1.0.0rc1 (2026-12-22)

First downloadable release. It is a candidate because the Roblox Studio and Maya
connections have not met the real applications yet.

- **Skill manager**: for each new task DevFlow looks for published skills that fit, compares
  them, explains why one would help and installs it only after your yes. Updates show the
  difference first; every skill can be switched off, rolled back or removed.
- **Areas**: each request is recognized as programming, 3D modelling, UI, VFX, sound and so
  on, and gets that area's working and checking instructions. Requests can be written in any
  language; the model works from an English version with your own words beside it.
- **Desktop program**: `DevFlow.exe` with its own window, icon and Windows setup program.
  Claude Code can be installed and connected from the first screen.
- **New interface**: light and dark theme, Italian and English.
- Questions are answered in the chat while the task waits, once or for the whole task.
- Maya can open DevFlow's connection by itself at startup.
- Connect Roblox Studio, Maya's own MCP server and Maya scripting to a project from the
  web chat or with `devflow connect`, with a real connection test.
- Tool policy per MCP server: ask for every tool, run those that only read, or run all.
- Scripts for Maya are shown and approved one by one while the task waits.
- `devflow doctor` checks the installation and says how to correct it.
- Installers for Windows, macOS and Linux; shortcuts on Windows; uninstaller on Windows.
- `devflow serve` prepares or updates the data folder itself and backs up an older
  database before changing it.
- Windows: Claude Code installed through npm works, line endings survive a revert,
  running tasks are recognized after a restart. Tests run on Windows, macOS and Linux.

## 0.1.0

Development version: tasks, workflows, chat, context, lessons, research, routines, Luau
project checks. See `IMPLEMENTATION_STATUS.md`.
