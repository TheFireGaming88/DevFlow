<p align="center"><img src="src/devflow/web/static/icon-192.png" width="96" alt="DevFlow"></p>

# DevFlow

**Write what you need, in any language. DevFlow works out what kind of work it is, finds the
right skills, prepares the context and lets Claude work in your project. You follow the work,
write to it while it runs, and decide how much it may do by itself.**

A program for Windows 11 (it also runs on macOS and Linux) for making games, first of all on
**Roblox** and with **Maya 2027**, and for any programming project. It uses your Claude
subscription through Claude Code, without API credits.

[Versione italiana](README.md) · [Installing and connecting](docs/install.md) ·
[Known limitations](KNOWN_LIMITATIONS.md) · [Changelog](CHANGELOG.md)

> Everything below is covered by automatic tests, on Windows too, and tried with the real
> Claude. The Roblox Studio and Maya connections follow the official documentation; during
> development they were tried with stand-ins, not with the real applications.

## Install

1. Get **`DevFlow-Setup-<version>.exe`** from [Releases](../../releases), if this version is
   published there. Otherwise open [Actions](../../actions), choose the latest run with a green
   mark and download **DevFlow-Setup** under **Artifacts**, a zip with the setup in it. Open it. No
   administrator rights are needed. The program is not signed: if SmartScreen warns, choose
   **More info**, then **Run anyway**.
2. Open **DevFlow**. The first screen helps you install and sign in to Claude Code (Pro plan or
   higher), choose your project's folder and connect Roblox Studio or Maya.

Recommended: [Node.js](https://nodejs.org), to search skills.sh as well as GitHub. What a task
changed can be reviewed and undone with or without Git. Run a newer setup program
to update; your data stays. On macOS and Linux use the ZIP and `sh install.sh`.

## What happens to a request

1. **It is read** (2 to 3 seconds): language, area of work, whether something is to be built. The
   model gets an English version next to your own words, which take precedence.
2. **Skills are searched** on skills.sh and GitHub and compared; at most two are proposed, with
   the reason. They are installed only if you say yes.
3. **Context is prepared**: project instructions and conventions, matching files, lessons you
   approved, the conversation so far.
   When the request needs Maya or Roblox Studio, DevFlow first tries whether they answer. If one is
   missing it stops, says which and waits: it goes on as soon as you open it, or without it if you say so.
4. **Claude works** in the project's folder and, if connected, in Roblox Studio and Maya, for as
   long as it takes. The model you chose is the architect: it decides, keeps the hard parts and
   gives the others to Sonnet and Haiku helpers, several at once. You see each step and picture.
5. **It works by itself or asks you**, as you prefer (see below). Files in the project's folder
   are changed without asking in either case: under the answer you find the list, the differences
   and the button to undo, which keeps what it removes for 30 days.
6. **DevFlow checks the result** with the project's own commands and has failures corrected,
   within a limit.
   **Pictures you attach are the measure**: the helpers and the reviewer see them too.
7. **You get an answer in your language**: what was done, what was verified and what was not.

## While Claude works

- **Send live** (Ctrl + Enter): Claude reads the message when it finishes the step it is on, without
  stopping. The message shows when it was read.
- **Queue** (Alt + Enter): a new request that starts when the current work is done. A live message
  nobody read before the work ended goes into the queue.
- **Pictures**: captures from Studio or Maya and images Claude opens appear while it works and stay
  under the answer. A click opens them full screen.

The menu next to the model sets how far the conversation goes by itself. **Auto** (the default)
works without asking, while a safety check in Claude Code stops what looks dangerous. **Accept
edits** changes the project's files and asks before commands, scripts and actions in connected
programs. Where auto mode is not available DevFlow goes on with Accept edits and says so. What
happens inside Studio or Maya can be undone only there: keep a copy before large work.

## When the plan's limit is reached

At the five-hour limit DevFlow waits for the reset and goes on by itself from the same point. This is
on from the start. Below the message box you can switch it off or choose **how many five-hour
windows** each request may use, the first one included. The conversation says when it goes on; **Stop**
ends the wait. DevFlow must stay open and asks Windows not to sleep meanwhile. The weekly limit is not
waited for.

## Models, maps and interfaces in Roblox Studio

- **Models made in Maya arrive in the place as real MeshParts**, with their textures and, where they
  must move, their joints. DevFlow stores them as assets of your game.
- **Publish the place once** (in Studio: File > Publish to Roblox; it can stay private). Without a
  published game Roblox has nowhere to store meshes and pictures, and DevFlow asks you for it.
- **Studs are Roblox's own**, small and square, on parts, models and interfaces.
- **Icons can be yours.** DevFlow looks for a folder of icons in your documents, or you choose it in
  **Settings**. Claude uses one only where it is at least as good as what it would draw.
- **A game is finished when it has been played.** Claude starts it and looks for pieces left in the air,
  models without textures, bare maps, missing icons and cut-off text, then corrects them.

`.md` files named in the chat open with a click, **Formatted** or **Original**.

## Video, pictures and sound

Ask for "a thumbnail and a 20 second trailer for my game". Claude directs: it starts from a hook for
the first two seconds, chosen among several ideas, and builds the rest so that people stay to the end.
Then it draws, edits, watches and listens to the result like a stranger who scrolls past, and corrects. The result shows in the
conversation, ready to play and save; the files stay in the project's `media` folder.

It makes thumbnails, icons, covers, animated titles, trailers, vertical clips, music and
recorded sound effects set to the picture. It can use your own pictures and videos, pictures of the
models in Maya, captures of Roblox Studio and, on Windows, recordings of the Roblox, Roblox Studio and
Maya windows (without the game's sound). Scenes are pages drawn frame by frame by Microsoft Edge or Google Chrome; FFmpeg puts
the video together: DevFlow asks once whether it may fetch it (39 MB) and checks the file.

Claude **sees and hears videos**, its own and those you attach (up to 500 MB): frames from the moments
where something happens and, on the same time line, movement, cuts, loudness, beat, names of sounds and
spoken words. DevFlow asks once whether it may fetch the listening tools (74 MB, and 375 MB more when
somebody speaks); everything stays on your PC. It makes no photorealistic AI pictures or footage and no
voices, and it has no real ear: it reads what the tools recognise.

## From the phone

The Android app tells you when DevFlow has finished everything, when something fails and when your
permission is needed. You can answer, write requests and follow the work from there, away from home
too. The work stays on the PC, which must be on with DevFlow open. Open **Phone** in DevFlow, scan
the first code to get the app and the second to connect it. Messages pass through
[ntfy.sh](https://ntfy.sh), encrypted with a key that only your PC and your phone have. Guide (in
Italian): [docs/telefono.md](docs/telefono.md).

## Styles, repertoire and learning

The page **Repertoire** shows every style DevFlow knows, with a picture or a clip, a description and the
words that call it. **Use in prompt** puts it into your message; naming it is enough too, in English
or Italian ("a wolf *in the studded creature style*").

| | Styles |
|---|---|
| Models | modern Roblox, anime ink, studded, built from blocks, cute pet, dark fantasy, low poly, hand-painted, sci-fi |
| Effects | anime domain, power aura, cosmic, clockwork, elemental blade, thunder strike, cartoon pop |
| Animations | realistic, anime, cartoon, exaggerated, heavy, cutscene, fighting stance, run, heavy hit, blade combo, squash and stretch, wing flight, assembly |
| Interfaces | studs, glossy simulator, neon glass, 3D studded shop, editorial slanted menu, torn ink HUD, pixel dark fantasy, anime store, anime index, cosmic profile |
| Light and mood | golden hour, clear day, overcast, misty dawn, violet dusk, moonlight, neon night, storm, dread, torchlight, ember, deep water, toxic, dream, anime sky. Each works for any map and style |
| Worlds | modern Roblox studs, studs, modern Roblox, simulator, cartoon, dark fantasy, futuristic, anime, block-built, low poly, horror. Each works for any place: lobby, town, jungle, desert, mine, arena |

![Nine styles of models](docs/images/stili-modelli.jpg)

![Nine of the ten styles of interfaces](docs/images/stili-interfacce.jpg)

![Nine moods: the same street and two other places, only the light changes](docs/images/luci.jpg)

![Nine of the eleven styles of worlds, each in three places](docs/images/ambienti.jpg)

Behind every style lies finished work in the **library** (models, effects, clips, a kit for worlds, Luau
modules): Claude starts from it, and keeps there what it builds well, for your other projects. Attach
pictures or a video you like and ask for a style of your own. **Thumbs up or down** and your corrections
become short rules for the project, which you can change or remove under **Experience**.

## Areas

| Area | What to expect | Needs |
|---|---|---|
| Programming | The strongest part: Luau and Roblox, other languages too, with reusable systems, tests, checks and a reviewer for larger changes | nothing else |
| UI design | Menus, HUDs, shops and 3D interfaces in ten finished styles (studs, simulator, neon, anime, pixel fantasy and more), with own icons and motion, that fit small screens, looked at inside Studio | Roblox Studio |
| 3D modelling | Refined, painted creatures, pets, characters and props built in your scene, looked at from several sides, geometry checked, brought into the place as real meshes | Maya; Studio to bring them into the game |
| Video direction | Trailers, short clips and animated titles with sound, recorded or drawn | nothing else |
| Images and thumbnails | Thumbnails, icons and covers, checked at small size too | nothing else |
| VFX | Slashes, explosions, lightning, auras and portals in many layers: animated meshes of their own, sparks, debris, smoke, ground that cracks, with a filmed preview | Roblox Studio; Maya for the meshes |
| Levels and worlds | Places in layers of depth from a plan in data: terrain, buildings, plants, light and air, playtest | Roblox Studio |
| Rigging and animation | Movement with weight, hit stop, sword trails, flying creatures, seen as film before it goes into the game; skeletons | Maya or Studio |
| Materials | Painted textures with colour gradients, procedural materials; no photographs | Maya or Studio |
| 3D sculpting | Creatures, mounts and bosses with clean planes, armour and a pose, built by script; not realistic pores and wrinkles | Maya |
| Sound | More than 250 real recordings (blows, blades, magic, creatures, steps, interface) and 14 pieces of music in different styles, chosen by what is seen and set to its time; more found online after your yes; where and how they play in the game; no voices | nothing else |
| Game design and writing | Economy, progression, documents, dialogue, translations | nothing else |

## Also

Conversations per project with search and attachments; model and effort choice, with advice before the work when another one fits a request better; plan first, step
by step, plan review; web research with sources; files changed per task with diff and undo;
lessons and workflows you approve; notifications; light and dark theme; Italian and English.
Skills made for Blender are found too and rewritten for Maya when you accept one. Skills can be searched, read, installed per project or everywhere, updated with the difference in
view, rolled back and removed.

Everything is also a command: [docs/cli.md](docs/cli.md).

## Always on: caveman and ponytail

Two skills come with the program and apply in every chat from the first message:
[caveman](https://github.com/JuliusBrussee/caveman) at level ultra (very short answers, fewer
tokens) and [ponytail](https://github.com/DietrichGebert/ponytail) at level full (the smallest
change that solves the task). Write "stop caveman" or "stop ponytail" to turn one off in a chat, or
set `styles = []` under `[skills]` in `config.toml` in the data folder and restart DevFlow.

## Your data

Chats, projects and settings stay on your computer (`%LOCALAPPDATA%\DevFlow`,
`~/Library/Application Support/DevFlow`, `~/.local/share/devflow`). The program's server answers
this computer only; with a connected phone, encrypted messages pass through ntfy.sh. Requests and the files Claude reads go to Anthropic through Claude Code;
skill searches send a few English words about the topic to GitHub and skills.sh. DevFlow never
sees your password and collects no statistics. An `ANTHROPIC_API_KEY` on the computer is kept
out of runs, so nothing is billed to an API account.

## For developers

[Code and tests](docs/development.md) · [Status of each requirement](IMPLEMENTATION_STATUS.md) ·
[Architecture decisions](ARCHITECTURE_DECISIONS.md) · [Roadmap](ROADMAP.md) ·
[Claude integration](docs/claude-integration.md) · [Specification](DEVFLOW_MASTER_SPEC.md)
