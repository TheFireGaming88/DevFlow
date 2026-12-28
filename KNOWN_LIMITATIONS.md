# Known limitations

## Applications (Roblox Studio, Maya)

- **Never tried with the real applications.** Both connections follow the official
  documentation and pass tests against stand-ins. The first real test is yours.
- **Maya's command port has no sign-in.** While it is open, any program on your computer
  can run code in Maya. DevFlow has Maya open it at every start once you have connected Maya in a
  project, until you switch that off on the Projects page.
- **Maya has to be restarted once** after DevFlow added or changed its lines in Maya's start file, which it does
  when it starts. With two Mayas open DevFlow works in the one started last.
- **Studio's connection was rebuilt from what Roblox documents and its forum reports**, and tested
  against stand-ins that behave the same way: late, stale and dying servers. It keeps one program of
  Roblox running while Studio is open. When Studio refuses the connection itself (a 401 in its
  output, or the MCP option switched off), DevFlow cannot repair that.
- **Autodesk's own Maya server only reads** when Claude Code uses it; changes go through
  DevFlow's Maya connection.
- **Shapes and redo.** The shapes DevFlow builds in Maya can be undone with Ctrl+Z; Redo after that
  may not bring them back. Tried only against a stand-in for Maya.
- **Importing models was tried on a stand-in for Roblox Studio** that follows the published interface of
  `AssetService`. The place must be published once, and the signed-in account must be allowed to add assets for
  the game's owner. Skeletons (`shapes.rig`) are the part most likely to need a correction. One mesh has at most
  20,000 triangles, one picture at most 1024 x 1024; larger pictures are halved.
- **Assets stay on Roblox.** What DevFlow stores for a game is not deleted when a model is replaced.
- **The check before the work costs a moment** (one call to each application the request needs), and cannot
  know what happens later: an application that goes away in the middle is asked about then.
- **The check of a played game finds faults, not ugliness**, and only what is loaded while it looks.
- **Undo does not cover files.** One Undo in Maya takes back a script's changes to the
  scene, not files the script wrote.

## Advice and security checks

- **The advice on a model is a small model's judgement** of the request, turned into model and effort by a fixed
  table. It can be wrong in both directions; what it saves depends on the work and was not measured.
- **The search for holes finds the plain ones**: patterns that are almost always wrong, in Luau only. A check that
  is there but too weak, a race between two calls or a wrong rule passes. Nothing found does not mean safe.

## Areas of work

- **Sounds are chosen, not heard.** Recordings and music come from the program's collection (102 sounds,
  14 pieces, 7 ambiences) or, after your yes, from the Internet Archive and Wikimedia Commons, picked by
  description and set by measurement. No voices, no song made for you. Whether they fit is for you to
  judge; DevFlow can use sounds you put into the project. The program's own listening model recognised
  176 of the 251 recordings; footsteps, interface clicks and electricity are the least clear ones.
- **In Roblox, sounds must be uploaded by you**, because Studio's interface for connected programs stores only
  meshes and pictures; without their ids a kit is silent. The pictures of an interface DevFlow stores
  itself in a published place; elsewhere leaning, torn or pixel shapes are plain rectangles.
  Fantasy pixel letters do not exist in Roblox: such a title needs a picture.
- **The interface kit ran in a real Luau with a stand-in for Roblox's classes**, not in Roblox Studio.
- **Sculpting means shaping geometry with scripts.** Stylised creatures, mounts, armour and props with
  clean planes are possible; the pores, wrinkles and folds of a realistic sculpture are not. How good a model gets
  depends on the model you choose and on how clear the request is.
- **Creatures, painting and effect meshes were tried on a stand-in for Maya**, not in Maya 2027 itself.
  Painting takes 10 to 20 seconds here for a texture of 1024 to 2048, and Maya does not react meanwhile.
- **Effects in Roblox are not tried in the real Studio.** The Roblox documentation does not say how a
  sliding `Texture` lies on a mesh, so Claude is told to try one in a playtest first. Effect meshes and
  their pictures are brought in with DevFlow's own tools for Studio, like models: the place must be published once.
- **The preview of an effect is not the game.** It is drawn by DevFlow's own small 3D viewer; light and
  colours differ in Roblox. The same goes for the pictures of models and worlds in the repertoire.
- **No image or video generation by an AI model.** Pictures and videos are drawn from code (HTML, SVG,
  canvas, WebGL) and from your material: designed graphics, not photorealistic scenes. Textures come
  from procedural nodes, code or your own files.
- **The mesh check finds faults, not ugliness.** Holes, flipped faces, loose parts and too many
  triangles are counted; proportions and appeal are judged by Claude from pictures.
- **Visual checks need a connected application** (or a picture you attach): Claude looks at
  viewport captures from Roblox Studio or Maya; otherwise nobody has looked at the result.
- **"The best possible" is Claude's own judgement**, also when a separate reviewer looks. An
  unfinished point is taken up again only if Claude reports it, twice at most.
- The area comes from a small model's reading and can be wrong; you can set it yourself.

## Pictures and videos

- **A browser is needed**: Microsoft Edge or Google Chrome. Windows 11 has Edge.
- **FFmpeg is not part of the setup.** DevFlow fetches one fixed version (39 MB, from the Python
  package index) the first time a video or a sound needs it, after your yes, in auto mode too, and
  checks its fingerprint. Without it only pictures can be made.
- **At most ten minutes and 3840x2160 for a rendered scene, three minutes for a recording.** A
  frame is drawn at a time: a second of 1080p video takes several seconds.
- **Recording works only on Windows**, for the windows of Roblox, Roblox Studio and Maya. The window
  must be open and uncovered, and the game's sound is not recorded. Checked on Windows with a
  stand-in window, not with the real programs.
- **Fonts are those of your computer**, unless the project has its own.
- **The live view on the phone comes in batches** of 5 to 30 seconds and has about 190 messages a day, some 50 minutes
  of watching without a pause; after that the steps come when Refresh is pressed.
- **The moods of light were drawn by DevFlow's own viewer, not by Studio.** The numbers are starting points that
  Claude has to judge in the place; Studio's sky, bloom and lamps look somewhat different.
- **Videos and sounds are not sent to the phone**, pictures only up to 1 MB.
- **Claude has no ear and sees no motion.** It gets frames from chosen moments and what DevFlow
  measures and recognises: movement, cuts, loudness, beat, 527 kinds of sound, spoken words. A jerk
  between two frames, a wrong note or a dull melody can escape it.
- **What was heard can be wrong.** Quiet sounds under loud music are missed. Spoken English over music
  was recognised in trials; other languages, Italian included, have not been tried.
- **The listening tools are not part of the setup**: 74 MB after your yes, 375 MB more the first time
  somebody speaks in a video. Without them loudness, movement and cuts are still measured. There are
  none for Macs with Intel processors.
- A video is watched up to ten minutes at a time.

## Published skills

- **Quality is judged from the outside**: the text, stars, installs and age. Nobody has
  measured whether a skill improves results, and DevFlow says so.
- **The danger check looks for known signs** in text files. It is not a security audit;
  read a skill before you accept it.
- **skills.sh is searched only when Node.js is installed**, by running its own published
  command (`npx skills`, a fixed version). `[skills] directory = false` turns that off.
  GitHub is always searched, with its limit of about ten searches a minute without an account.
- **`devflow run` and `devflow workflow run` take the request as it is**: areas, the English
  version and skill proposals belong to the chat. Installed skills are used by both.
- **Only public GitHub repositories**, up to 200 files per skill.
- Skills are given to the Claude Code runtime on this computer, not to cloud routines.

## Desktop program (Windows)

- **In the Italian interface some details stay in English**: the exact reason of a rare error,
  and what Claude Code, git or a check program says. Buttons, pages, questions and DevFlow's
  usual messages are translated.
- **The setup program is not signed**, so Windows SmartScreen warns at the first start.
- It needs Microsoft Edge or Chrome for its window; without them the chat opens in the
  default browser.
- Updates are not automatic: run a newer setup program over the old one.

## Claude Code integration

- **No programmatic access to Claude Code on the web sessions.** There is no
  supported API to list, read, stream, archive or delete them. The routine trigger
  can only start one and return its URL; DevFlow cannot show its output or its
  progress. DevFlow collects the result from the branch the session pushes
  (`devflow task collect`), which works only if the session follows the delivery
  instructions in the fire text. Collection is manual; DevFlow does not poll.
- **Cancelling a dispatched task does not stop the cloud session.** DevFlow stops
  tracking it and tells you to stop or archive it on claude.ai.
- **Collection needs a local git checkout** of the routine's repository with fetch
  access, and the outcome file is committed to the result branch (remove it before
  merging if unwanted).
- **The routine trigger is an experimental research preview.** It may change
  without notice. It was tested only against a local server that implements the
  documented contract.
- **The CLI runtime needs Claude Code installed and signed in on the machine that
  runs DevFlow.** DevFlow cannot run as a service inside a cloud session.
- **Effort cannot be verified.** The CLI does not report the applied effort level and
  silently ignores unsupported levels and applies admin caps. DevFlow validates
  against a dated table and marks effort as unverified on every run.
- **Model options come from documentation, not the account.** Claude Code has no
  command that lists the models an account may use. An unavailable model fails at
  run time with the CLI's error.
- **A question waits 20 minutes.** Then the action is refused and the run goes on
  without it. Without a web chat or a terminal to ask in, a blocked action ends the turn
  and the task continues after you decide and resume.
- **MCP servers run only when approved in DevFlow.** With the default
  `mcp = "approved"`, runs use `--strict-mcp-config`, which also skips MCP servers you
  added to Claude Code itself (user or local scope in `~/.claude.json`). DevFlow does
  not read that file, so such servers cannot be approved in DevFlow yet: declare them
  in the project's `.mcp.json`, or set `mcp = "claude_config"`, which brings back
  Claude Code's behaviour of starting project servers in print mode without asking.
  Only `.mcp.json` servers are registered; skills, plugins and hooks that Claude Code
  loads from the project are not controlled by DevFlow. Tool calls of an approved
  server follow the tool policy you chose for it.
- **Auto mode is Claude Code's judgement, not DevFlow's.** Its classifier lets through what it
  takes for safe and can be wrong in both directions. DevFlow adds no check of its own; undo
  covers the project's files, not commands or what happened inside Studio or Maya. After several
  blocked actions Claude Code asks, and the question comes to you. Where the plan or model has no
  auto mode, the run goes on in `acceptEdits` and says so.
- **`acceptEdits` lets Claude edit files inside the project folder without asking.**
  That is Claude Code's own permission mode; anything else that would prompt is
  blocked and becomes an approval request. The menu of each connected program counts in this mode.
- **Going on after the usage limit needs DevFlow open** and the computer awake; a laptop with its lid
  closed may sleep all the same and goes on when it wakes. Only the five-hour limit is waited for, not
  the weekly one. It was tried once with a real limit: the work waited and went on after the
  reset. DevFlow had to be opened again there, because the test computer had been restarted meanwhile.
- **A context that keeps filling up costs tokens.** When large files or answers fill Claude's working memory again right
  after each summary, DevFlow enlarges it by 100,000 tokens for that task and goes on, five times at most. A larger
  memory makes each step dearer, up to the size the model has. If it still fills up, the task ends and asks for
  smaller parts.
- **No time limit means no end by itself.** A command that never finishes (a server Claude left
  running) keeps the task at work until you stop it; the activity says what it waits for.
- **How much is handed to helpers is the model's decision.** On small tasks it works alone, which
  is cheaper: each helper starts with about 12,500 tokens of its own. In one trial per setting the
  chosen model wrote about a third of the tokens it wrote alone, the helpers wrote the rest, and
  the time was about the same (ADR-053). Quality was checked only by the tests of that trial.
- **Claude Code transcripts are retained.** DevFlow does not delete the CLI's local
  session files; the cleanup report says so.
- If DevFlow is killed while a run is active, the `claude` child (started in its own
  process group so cancel can signal it) is not stopped with DevFlow and may keep
  running until it finishes or fails writing to its closed output pipe. DevFlow
  cannot re-attach to its output. `devflow task resume` continues the task in the
  same Claude session (or restarts it if the session never started), and refuses
  while the old process is still alive. That liveness check uses the recorded pid
  (and, on Linux, its command line); it is skipped on Windows, and a reused pid on
  macOS can make it refuse wrongly (`--force` overrides). Work the old process did
  after its last recorded event is not in DevFlow's log.

## Chat and context

- **The file index is keyword-based.** A file is found when a request word matches a
  word of its path or of a name it defines (English stemming, case and `snake_case`
  split); file contents are not indexed, so a request phrased differently from the
  code finds nothing. Names come from regular expressions for Luau, Lua, Python,
  JavaScript and TypeScript (other files by path only), so they can miss unusual
  definitions. In a git work tree `.gitignore` decides what is listed (hidden
  folders included); outside git, hidden folders are skipped.
- **Retention runs when asked.** `devflow retention prune` and the start of
  `devflow serve` apply the `[retention]` policy; nothing runs on a timer, and a
  pruned task's event stream no longer shows its tool calls or text (its outcome,
  steps and messages stay). Claude Code's own session transcripts are kept under
  Claude Code's settings; DevFlow does not remove them.
- **Plan usage is the last reading, not a live value.** Claude Code reports its
  usage windows only during a run, so the figure shown is from the last run on
  this DevFlow home (its time is shown); other Claude use (claude.ai, another
  machine) since then is not in it. Nothing blocks a run on it.
- **Token counts come from the runtime only.** They are Claude Code's own per-model
  counts; the cloud routine runtime reports none. They are recorded, not budgeted:
  nothing stops a task at a token count, and cost estimates are not kept because
  on a subscription they are not charges.

- One active task per conversation. Follow-ups queue behind it and run in order;
  a message sent live goes into the running turn instead, and is read when Claude finishes the
  step it is on: a long command or a helper's work is not cut short. It is one more message to the
  same model, not a second task. Queued requests continue
  automatically only in the process that ran the previous task (the web server, or
  the `devflow chat send` that is waiting), and only after it completes; otherwise
  use **Run queued** or `devflow chat run-queued`.
- **Plan first is opt-in and asks once.** While a task waits for answers, the next
  message in its conversation is always taken as the answer; to send a new request
  instead, cancel the waiting task first. After the answer DevFlow runs the task
  without interpreting again, on the runtime, model and effort chosen with the
  original message. Interpretation needs a runtime that returns structured output
  inline (the CLI); a cloud routine cannot interpret, so "plan first" on a routine
  task interprets on the configured `[interpretation] runtime` and dispatches after.
- The brief is the model's reading of the request. DevFlow checks its shape and
  keeps stated requirements apart from assumptions, but cannot check that the
  reading is right; acceptance criteria are reported as unverified unless a check
  covers them.
- **Routing is rule-based and needs a brief.** Rules match only the brief's domain
  and complexity, so they apply after "plan first" (or `task answer`), not to plain
  messages. The runtime is never changed by a rule, only model and effort. The web
  chat sends the runtime selected in the composer, which DevFlow cannot tell apart
  from a default, so rules do not choose runtimes yet.
- Context budget is measured in characters, not tokens. Retrieval is keyword (FTS5)
  only.
- Lessons are proposed by the model in its structured outcome and filtered by
  rules. Runs that fail outright are not mined for model-written lessons; lessons
  from runs whose validation failed are kept only as low-confidence hypotheses.
  Nothing reaches context without human validation.
- **Repeated failures come from DevFlow's own checks only.** A pattern is a project
  check (a workflow's `deterministic_validation` step) failing with the same key in
  two or more of the project's last 200 tasks; failures the runtime saw while
  working, or a check run outside DevFlow, do not count. The key is a linter rule id
  such as `error[undefined_variable]` when the failure line has one, else that line
  with paths, quoted names and numbers blanked, so two different problems with the
  same wording merge and one problem worded differently (another tool version) does
  not. The pattern says how often a fix round corrected it, not how: the fix itself
  is in the task's changes (`task changes`). A validated pattern is shown only next
  to the checks in workflow prompts, and DevFlow does not yet change a workflow
  because of one (EXP-006). Check events recorded before this version have no
  command and are not counted.
- **Attachments go to the task they were sent with.** The runtime gets each file's
  path in the prompt and its folder with `--add-dir`, and reads it with its own Read
  tool (images and PDFs included); DevFlow does not read, describe or index them,
  and later tasks in the conversation do not get earlier files (attach again).
  Only the Claude CLI runtime takes them; a cloud routine cannot read files on this
  machine. At most 10 files of 20 MB each per message, videos and sounds up to 500 MB; they are kept in the DevFlow
  home until `[retention] attachments_days` removes them (unset: kept), and the web view
  shows only PNG, JPEG, GIF and WebP inline (anything else is a download). Videos and sounds are
  watched and heard with DevFlow's own tools.

## Web interface

- **Keyword search only.** The sidebar search and `chat search` match words (FTS5);
  a task is found by its title, request and result summary, not by the files it
  changed or its event log. Tasks without a result (still running, never finished)
  are not in the task results.
- Loopback only, no user authentication, single user. Not suitable for exposing on
  a network. A phone is connected in another way: see "Phone".
- **A Markdown subset.** Messages show fenced code, headings, bullet and numbered
  lists, block quotes, pipe tables, inline code, bold and http(s) links; nested
  lists are flattened, and italics, images and raw HTML stay as written text. The
  CLI prints messages as written.
- **Notifications only while a DevFlow page is open.** The Notify button shows
  browser notifications for every conversation (finished, failed, cancelled,
  approval, question, paused) while a DevFlow tab is open, even in the background;
  with every tab closed nothing arrives (no service worker or push). Notices start
  from the moment Notify is on; earlier events are not replayed. A connected phone gets
  its own notifications.

## Phone

- **Not tried on the user's phone.** The app passes its tests on emulators of Android 14 and 16;
  its screens were driven in a browser against the real PC side. A Galaxy S24 Ultra, the camera,
  hours in the background and the app over the real ntfy.sh have not been tried. Samsung's battery
  settings can delay notifications (docs/telefono.md).
- **The PC must be on, with DevFlow open.** A request sent while it is off is not kept.
- **Messages depend on ntfy.sh**, a free public service with 250 messages a day per IP address and
  no promise of availability. It cannot read them, but sees times, sizes and IP addresses.
  `[mobile] relay` names another ntfy server.
- **The app is not from the Play Store.** Android asks to allow the installation, and updates are
  installed by hand. Google plans to ask developers to verify themselves for such apps from 2027.
- **A long request for permission can only be refused on the phone**, because it cannot be shown in
  full there. Pictures over 1 MB are not sent.
- **The key of a phone is readable for programs that run as the same user on the PC**
  (docs/mobile-threat-model.md, decision 4).

## Workflows

- **"No progress" means identical output.** A fix round stops the loop when the
  failing checks print exactly what they printed before (durations and memory
  addresses aside). A check whose output changes on every run (a timestamp, a
  random seed) never looks stuck and uses all rounds; one that shows only its first
  error can look stuck while a fix made progress elsewhere. The only change of
  strategy is one escalated round (another model and/or effort in the same
  session) when `[planning] escalate_model`/`escalate_effort` or a step's
  `escalate` is set; it is off by default because a stronger model uses more of
  the plan. No research step, no other workflow and no new session is tried.
- **Only some step types run.** `capability_discovery`, `tool`, `model`,
  `model_and_tool` and `multimodal_evaluation` steps, and any step with an
  `integration`, are refused with the reason (`devflow workflow check`). The Roblox
  example is a schema example and cannot run yet.
- **Checks run with your permissions.** A `deterministic_validation` command runs as
  an argv list (no shell) in the project folder with the DevFlow process's
  environment. Register only workflows whose commands you have read; registering is
  the review step, there is no separate approval per command.
- **One step at a time, one runtime per run.** Steps never run in parallel. All
  runtime steps use the run's runtime, model and effort, and continue one session;
  the cloud routine runtime cannot run workflows (it returns no result inline).
- **Approval gates must come before the checks** (a task cannot go back from
  validating to awaiting approval). DevFlow refuses workflows that need it.
- **A refinement that hits a blocked tool call stops.** It is recorded as failed
  with the reason; approving the tool and re-running starts a new run.
- **`max_duration_seconds`** counts time spent in steps (runtime calls and checks),
  not time waiting for approvals, and also caps each runtime call's timeout.
  `outputs`, `checkpoint: false` and `require_approval_for_external_install` are
  stored but not enforced: every step is checkpointed.
- **Workflows are chosen explicitly.** A chat turn runs a registered workflow only
  when you pick one (`--workflow`, or the composer's selector); DevFlow does not pick
  one from the brief yet (it only builds a plan from the brief's subtasks when asked
  to run step by step). The web UI shows step events and the step list in the reply, not a
  live step diagram.

## Planning

- **Plans add only the project checks.** A generated plan adds the project's check
  commands when any are set, and no research, approval gates or other validation
  chosen for the task (WFE-002); acceptance criteria stay unverified unless a check
  covers them.
- **Project checks run with your permissions,** in the project folder, as argument
  lists (no shell), after every run in that project, at most 10 per project. They
  are set and cleared only from the CLI. A slow test suite makes every run in the
  project slower. A check whose program is not on the host is skipped and reported
  as not verified on every run (no fix round); DevFlow does not install it.
- **Approval is a fixed list of words.** In a plan review only a whole answer such
  as "go ahead", "ok", "yes" or "procedi" runs the plan; anything longer, even "go
  ahead, thanks", revises it instead (one more runtime call on your plan). Other
  languages' approvals are not recognized.
- **Revisions are bounded and not live-tested.** At most `[planning] max_revisions`
  (3) revisions per task; then the plan runs as shown or you cancel. The revision
  call was tested with the fake CLI only; the revised brief is only as good as the
  interpreter's reading of your changes.
- **Without review, answering questions is the go-ahead.** When the brief has
  blocking questions and review is off, the answer runs the task.
- **More runtime calls.** Step by step makes one runtime call per subtask (plus the
  interpretation call), each on your plan's usage.

## Research

- **A fetch is not a reading.** DevFlow checks that a cited page was fetched in the
  run, not that the page says what the finding says, and the `documented` /
  `third_party_claim` / `hypothesis` labels and the source kind are the model's. In
  a live run a finding marked documented cited the fetched page for a claim that
  came from a search result.
- **Web access comes from the runtime.** Research needs a runtime with web tools and
  inline structured results (the Claude CLI). The cloud routine runtime cannot
  research. A network policy that blocks a site shows up as a failed fetch, so the
  source stays unverified.
- **No refresh or ranking.** Staleness is judged by age alone: a bundle older than
  `[context] research_stale_days` is marked STALE in the context, but nothing
  re-checks its sources or ranks them (RES-007, RES-008, RES-010). Earlier research
  of the same project comes back into a later request's context by keyword match
  only, with its date, at the lowest precedence; a younger bundle can still be
  outdated.
- **Research uses plan usage.** Each research call is a runtime call on your plan;
  set `[research] model` and `effort` to keep it small, or `in_plan = false` to stop
  plan-first research.

## Project inspection (Roblox and Luau)

- **Files only, refreshed on request.** Inspection reads the project's files when the
  project is added and when you run `devflow project inspect` (or press Inspect);
  it does not watch for changes, so a stale profile stays in the context until then.
- **Roblox Studio is not involved.** Nothing reads a place file or talks to Studio;
  the instance mapping comes from the Rojo project file only.
- **selene's Roblox standard library needs a download.** With `std = "roblox"`,
  selene fetches Roblox's API dump the first time; on a network that blocks it (as
  this cloud environment does) the selene check fails with "Could not collect
  standard library". Generating it once with network access fixes that. Offline,
  a small custom standard library file (selene's YAML format, `base: lua51`,
  `lua_versions: [luau]`, the Roblox globals the code uses) works, as in the live
  Luau test, but it does not know Roblox's API.
- **Suggested checks are set one by one.** `project inspect` prints a
  `set-check --name ...` line per suggested check; nothing sets them for you.
- **`rojo build` checks the project tree, not the Luau code.** With Rojo 7.8.1 it
  fails on an unreadable model file or on a missing `$path` under a node without
  `$className`, but a missing `$path` on a service node still builds, and a Luau
  syntax error builds too (selene reports those). A project whose Wally
  `Packages` folder is not installed fails the build check until `wally install`
  has run; inspection says so.
- **`*.spec.luau` tests run only through the project's own Lune script.** DevFlow
  suggests `lune run <name>` when the project has a `test`, `tests`, `spec` or `specs`
  script where `lune run` finds it (the project folder, then `lune/`, then `.lune/`);
  it has no runner of its own, and Lune has none either. The check passes when the
  script exits 0, so a script that prints failures but exits 0 hides them. Specs
  that need the Roblox engine (TestEZ or Jest Lua inside Studio, `run-in-roblox`)
  cannot run here. The lookup rules beyond the documentation (init folders,
  ambiguous names) were seen with Lune 0.11.2 and may change in other versions.
- **Known formats only.** Rojo, Rokit, Aftman, Foreman, Wally, StyLua, selene, Lune
  scripts and `.luaurc` are recognized; a `.luaurc` with comments or trailing commas is reported
  as unreadable. Other ecosystems get only git and manifest names.

## Task changes and revert

- **A blocked command pauses the task even when the model did not need it.** In the
  first live Luau task the model tried to run the linters itself; the policy
  blocked Bash and the task waited for an approval although the edit was done.
  The step prompt now says not to run DevFlow's checks, and a later run did not
  try, but nothing stops a model from trying.
- **A fix that leaves the task's files is stopped, not undone.** With
  `fix_scope = "task_files"` (the default) a fix round that changes or deletes an
  existing file the task had not changed stops the refinement as failed; the change
  stays in the work tree for review with `task changes` (in the live test a fix
  removed a line from another script to make selene pass, which now stops the run).
  The check runs after the round, so it cannot stop the edit itself. New files are
  allowed. A task that changed no files gets no fix round at all; set
  `fix_scope = "any"` (in `[planning]` or on the refinement step) to allow more.
  Outside a git work tree fixes are not limited.

- **Without git, DevFlow keeps its own copies.** They are in the `undo` folder of the
  DevFlow home for 30 days, readable by your user only, and hold whatever the project
  folder holds, passwords in a settings file included. Files over 50 MB, what goes
  beyond 500 MB in one folder, and OneDrive files that are not downloaded are listed
  without a copy: a change to them is shown but a task that changed one cannot be undone.
  A folder with more than 20,000 files is not tracked, and its list of changed files says so.
  The first snapshot of a large folder takes seconds (4,000 files and 180 MB: 4 s here), the
  next ones a fraction. Folders behind a link or a junction are not followed.
- **The copy before a task has a minute.** When the files cannot be copied in 60 seconds (a
  large folder on a slow disk, a file or a Git filter that does not answer) the task runs
  without: its changes are not listed and cannot be undone, and the conversation says so. Without
  Git the next task goes on where the copy stopped.
- **What made the copy hang in 1.1.0 on the user's PC is not known.** The hang was reproduced on
  Windows with a Git filter that never ends; there the task showed the same signs (nothing after
  "in progress", live messages unread, Stop without effect). DevFlow 1.1.1 no longer depends on the
  cause, and its log (`logs/devflow.log`) says how long each stage took.
- **Work that is given up after a stop may leave something behind.** When a run does not react
  within 30 seconds DevFlow ends the task without it. A thread that hangs in a drive or a driver
  stays until DevFlow is closed; nothing it does later is recorded.
- **What Undo leaves in place.** A file that is new in the list but older than the task is not
  removed: Git ignored it before, or the task moved it in. On Linux, which does not tell when
  a file was made, that holds for files with an old date too, such as those from an archive.
  A task's commits in a repository inside the project are not undone, and a Windows junction
  that a task made is neither listed nor removed. Empty folders stay. A file that Git ignored
  before and the task changed stays as the task left it: there is no copy of it. So does all
  that a task writes into a folder Git ignored as a whole. A file with mixed line endings
  comes back with one kind when Git converts them (`core.autocrlf`). After 30 days a task can
  no longer be undone. With a Git
  older than 2.41, a Git LFS file is refused when the task changed `.gitattributes`.
- **Undo is for files.** What a task did inside Roblox Studio or Maya through their
  connections is undone in that program.
- **What you save while a task runs counts as the task's.** Undo takes back a place or a
  scene saved in that folder meanwhile, too. The list of files shows it first, and what Undo
  removes or replaces stays in `undo/taken` of the DevFlow home for 30 days (**Open the
  folder** under the list), which takes as much disk space as those files.
- **In a git work tree ignored files are never part of a task's changes,** so a task
  that writes only ignored files (build output, logs) shows nothing.
- **Snapshots can be pruned.** In a git work tree they are unreferenced git objects, so
  `git gc` can remove them once they are older than the repository's prune expiry; the
  task's changes then cannot be shown or reverted.
- **Changes by DevFlow's own checks after the last call** (a check command that
  rewrites files instead of only checking them) are not part of the task's changes;
  a revert sees them as later edits and refuses without `--force`.
- **Whole work tree.** The snapshot covers the repository the run's folder is in,
  so files another program changes in that repository while the task runs are
  counted as the task's (other DevFlow tasks of the same DevFlow home wait for it,
  ORC-007). Every snapshot hashes the untracked files again, which is
  slow for very large untracked files.
- **No partial revert** of single files or hunks yet; a revert is all of the task's
  files or none.

## Capability registry

- **A project's own skills are listed, not controlled.** Claude Code loads the skills in
  the project's `.claude/skills` itself; DevFlow cannot switch those off. The ones DevFlow
  installs are switched per project (see "Published skills").
- **Only project skills.** Personal skills (`~/.claude/skills`), plugin skills,
  nested `.claude/skills` folders below the project root and subfolders of
  `.claude/commands` are not read.
- **"Can run things" is a reading, not a sandbox.** It flags scripts (by suffix or
  executable bit), hooks, `!` shell commands and `Bash` in `allowed-tools`; a skill
  that tells Claude in plain words to run a command is still "instructions only",
  and such a command still goes through the run's permission mode.

- **Lesson usage counts presence, not usefulness.** `experience usage` lists the
  tasks whose context held a validated lesson and how they ended; it cannot say
  the lesson helped. Only chat turns and workflow runs build a DevFlow context, so
  only they are counted.
- **The map counts presence, not cause.** `capability map` shows where a server
  was connected and where its tools were called, next to how those tasks ended;
  it does not say the server made a task succeed or fail. Server names with
  characters other than letters, digits, `_` and `-` are matched as reported and
  with those characters as `_` (the dot case comes from a documentation summary,
  not a verbatim quote or a live run). Skills are not in the map.

## Capability needs

- **The list is the model's guess.** `capability_needs` come from the
  interpretation call; DevFlow checks each entry but cannot know what the model left
  out, and a model can list something the work does not need.
- **Application control is never confirmed.** An application need (Roblox Studio,
  Maya, Blender) is always "not checked": DevFlow cannot tell whether an MCP server or
  tool really drives it, and it never assumes so (spec 5.7).
- **Name matching is loose.** An MCP server need matches a registered server whose
  name contains it or is contained in it, ignoring case and punctuation; a server
  named differently from the need is reported as missing.
- **Programs are looked up, not run.** "Available" means the executable is on PATH
  (or at the relative path in the project); its version is not checked. For a
  runtime that runs elsewhere (the cloud routine) programs are "not checked".
- **Per-task MCP choice.** `devflow run` and `chat send` take `--mcp` (several) and
  `--no-mcp`; the web composer offers all approved, none, or one server, not an
  arbitrary subset. A message that answers a waiting task keeps that task's choice.
  With `"needed"`, a task without a brief, or whose brief names no MCP server, gets
  none.
- **Reported, not enforced.** A missing required capability does not stop the task
  or reroute it; the plan message and the run prompt say so and the runtime is told
  not to claim that part.

## Tool versions

- **Only for known programs.** A check's program version is recorded when the
  program is one whose `--version` only prints a version (the Roblox tools and a
  few common ones); for anything else, a project script included, nothing is run
  to ask, so no version is recorded. A tool reached through a wrapper (`npx`,
  `python -m`) reports the wrapper's version.

## Workflow run patterns

- **Read back, not interpreted.** `workflow runs` lists and counts what each run
  recorded; it does not say why a version does better, and the patterns do not go into the context of later runs (retention
  never removes the `workflow.started` and `workflow.step` events they come from).
  A generated plan is a workflow of its own, so plans of the same shape are not
  grouped.

- **Proposals are of one kind.** `workflow propose` only adds a warning about a
  check to the runtime step before it; it does not reorder steps, change budgets,
  add checks or remove them (those become notes or nothing). A registered
  proposal becomes the latest version, which runs by default while it is a
  candidate; reject it to go back.
- **Validated workflows are named by exact domain.** A workflow is suggested with a
  generated plan only when its `domain` is the brief's domain; the brief's terms
  come from the model (`code`, `3d_art`, ...) and a workflow domain must start with
  a letter, so a brief domain such as `3d_art` never matches. Nothing is reused on
  its own.
- **Budgets in calls, time and rounds.** The planned-against-used lines count
  runtime calls, seconds inside steps and fix rounds. Tokens and the CLI's dollar
  estimate are not compared (no budget sets them, and on a subscription the dollar
  figure is not what is paid). A workflow that sets no budget shows "no limit set".
- **Comparisons are not benchmarks.** `workflow compare` compares runs on
  different requests, and a handful of runs says little; no request is rerun on
  both versions. A version is not promoted or rejected on the comparison's
  verdict: the user decides.

## Styles, library and learning

- **The examples were built and drawn without Maya and Roblox Studio.** Models, effects and clips were
  made by DevFlow's own geometry code and seen in its 3D viewer; the Luau modules ran in a real Luau with a
  stand-in for Roblox's classes. Light, bloom and textures look a little different in Studio.
- **The reduction of triangles ran only in a stand-in scene**, not in Maya. It keeps the look from the usual
  distance; very close, round forms such as the lamb's wool show slight corners.
- **Cutscenes and drawn auras were played in a stand-in for Roblox's classes**, not in Studio. On a
  phone an aura is several large see-through pictures over each other; turn its size down there.
- **The pictures of an effect sheet reach Roblox through you or a connected tool**: DevFlow draws the
  sheet, the upload gives it its number.
- **The seven example worlds have 6,800 to 14,500 parts.** Frame rates were not measured, above all not on phones;
  the kit's `budget` lowers the count. The mist uses a smoke picture of Roblox that is not documented.
- **A named style is a strong start, not a guarantee.** Results vary with the request and the model.
- **Adapted Blender skills** are checked for command names, not for every flag, and were not run in Maya.
- **Rules learned from feedback** are written in English. Messages sent into running work are not read for
  feedback. Nobody has measured by how much they improve results.
- **Autodesk's own MCP server** in Maya 2027.3 is a preview that asks for a yes at every script; DevFlow uses
  its own connection for building.
- **Poly Haven** is reached through its public interface; the assets are CC0.

## Parallel runs

- **Two tasks in one work tree run one after the other.** Execution runs and
  workflow runs wait for each other per work tree (the git work tree, or the folder
  when it is not in git); nested folders outside git count as different work trees.
  Interpretation, research and result collection read only and take no slot, and a
  cloud dispatch holds its slot only while it fires: the cloud session itself is
  not counted.
- **A waiting web turn holds its thread.** The web server waits in the turn's
  background thread; the turn shows "waiting" in its events and can be cancelled.
- **Dependencies are named by hand and waited for in the foreground.** `--after
  TASK` works on `devflow run`, `workflow run`, `chat send`, the message API and
  the web composer, and
  the waiting process (or web turn) holds its lease and thread until the earlier
  task ends, with no time limit: a task after one paused for approval waits until
  it is answered or the wait is cancelled. A task whose run was interrupted has
  not ended (it can be resumed), so the one after it keeps waiting. Dependencies
  cannot be changed after submit: a task after a cancelled or failed one stays
  `received` until something runs it, and then fails without running (cancel
  names these tasks). Two DevFlow homes on one machine do
  not see each other's slots or tasks.

## Platform

- The test suite runs on Windows, macOS and Linux in CI. On Windows it uses a stand-in for
  Claude Code: the real program is installed and asked for its state there, but no request
  has run with a signed-in account on Windows.
- **Documents have no drawn illustrations unless you ask.** A PDF is laid out with DevFlow's own
  design and shows your captures or the repertoire's pictures, which stand for a style and not
  for your game. Ask for "illustrazioni" to have them drawn; that costs about eight times as much.
