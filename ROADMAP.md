# Roadmap

Dependency-ordered. Each milestone ends with passing tests and updated status docs.

## Done (0.1.0)

- **M1 Foundation**: config, domain, lifecycle, SQLite, task service, approvals, CLI.
- **M2 Runtime layer**: adapter interface, Claude CLI adapter, routine trigger
  adapter, execution runner with approvals and resume.
- **M3 Unified Chat slice**: conversations, context builder, selective learning,
  local web chat with live events.
- **M4 Cloud results, recovery, follow-ups**: routine results collected from git,
  interrupted runs resumed (with an orphan-process guard), follow-up queue per
  conversation.
- **M5a Intent interpreter**: "plan first" turns a request into a checked brief
  (explicit vs inferred requirements, acceptance criteria, subtasks) with one
  read-only call, pauses on blocking questions, and routes the user's answer back
  to the waiting task.
- **M5b Rule-based routing**: `[[routing.rules]]` choose model and effort from the
  brief; explicit user choices win; decisions recorded with reasons.
- **M5c MCP approval and capability registry**: project `.mcp.json` servers are
  registered, reviewed and approved per project; CLI runs use
  `--strict-mcp-config` with only approved, unchanged definitions.
- **M6a Workflow execution**: registered workflows run step by step with
  checkpoints: runtime steps in one continued session, checks DevFlow runs itself,
  bounded refinement when a check fails, approval gates, budgets, resume after a
  pause or an interruption. Unsupported steps are refused, not simulated.
- **M6b Workflows from the chat**: a chat turn (CLI or web) can run a registered
  workflow with the conversation's context; approvals, resume and the follow-up
  queue work as for single runs.

- **M7a Research engine**: read-only research calls with cited sources; DevFlow
  marks a source fetched only when it saw the fetch; used by `research ask`,
  plan-first research questions and the workflow `research` step.

- **M7b Plans from briefs**: "step by step" runs the brief's subtasks as a
  generated, versioned workflow in one session; "review plan" waits for the user's
  go-ahead before anything runs.

- **M7c Project checks**: a project's own check command runs after every run in
  the project, with bounded fixes in the same session.

- **M7d Research in context**: earlier research of a project comes back, dated
  and at the lowest precedence, for later requests that match it; trimming keeps
  precedence; research older than `[context] research_stale_days` is marked stale.

- **M7e Re-planning**: a plan review answer that is not a plain approval revises
  the brief and the plan, shown again for review (bounded).

- **M8a Project inspection**: Rojo, toolchain pins, Wally, StyLua, selene and
  `.luaurc` read from the project's files; Luau conventions and host tools in the
  context; suggested StyLua/selene checks, verified with the real tools.

- **M8b Named checks**: several checks per project (for example StyLua and
  selene) run after the work; one bounded fix round re-runs the failing ones.

- **M8c Reviewable, reversible changes and a live Luau task**: each task's changes
  in a git project are recorded as tree snapshots, listed with their diff (CLI,
  API, chat) and reverted on request, refusing to overwrite later edits. Live:
  bounded Luau tasks in a Rojo test repository with real StyLua and selene checks,
  one with a fix round (Phase 5 exit criteria, without Roblox Studio).

- **M8d part 1 Rojo build check**: `{tmp}` in check arguments is a per-run folder;
  inspection suggests `rojo build` into it and reports missing Rojo paths.

- **Token counts and file index**: per-model token counts kept per task (MOD-005);
  an incremental index of project files and their defined names, with the files a
  request matches named in its context (CTX-004).

- **Repeated failure patterns** (EXP-005): the same check failing the same way in
  several tasks of a project becomes one reviewable candidate that cites the tasks
  and counts fix-round corrections; validated ones are shown next to the checks.

- **Missing check programs and attachments**: a check whose program is not on the
  host is reported as not verified instead of sent to fix rounds (WFE-008); files
  attached to a chat message are read by the runtime from DevFlow's home (CHAT-010).

- **Fix escalation** (ORC-009): a fix round that changes nothing can be followed by
  one round on a stronger model or effort in the same session (opt-in).

- **Capabilities in the task** (SKL-001..003, 006, 007, 010): needs inferred from
  the brief and checked; a task or chat message can use a subset of the approved
  MCP servers; duplicate servers and package versions are flagged; project skills
  are listed.

- **Task search and threads** (CHAT-009): finished tasks are found by their
  summaries; one task's thread can be shown on its own (CLI, API, web sidebar).

- **M8d part 2**: fix rounds limited to the task's files unless allowed (ADR-036);
  `*.spec.luau` tests through the project's own Lune script (ADR-037).

- **Bounded parallel runs and task dependencies** (ORC-007): one task per work
  tree and at most `max_parallel` at once, across processes; `--after TASK`
  from the CLI, chat, API and web composer; cancel names the tasks left waiting
  (ADR-038).

- **Workflow run patterns** (EXP-004): each workflow's runs per version, with the
  checks that failed first, the ones fixed and fix rounds (`workflow runs`).

- **Workflow change proposals** (EXP-006, one kind): the next version warns the
  step before a check that fails first in most runs; never applied on its own
  (`workflow propose`, ADR-039).

- **Workflow budgets and reuse** (WFE-009, WFE-004 in part): planned budgets next
  to what runs used (`workflow runs`); validated workflows of the brief's domain
  named with a generated plan.

- **Version comparison and rollback** (EXP-007, EXP-008 in part): `workflow
  compare` on recorded runs; `workflow promote`, `reject` and `rollback` to the
  newest validated version (WFE-011, ADR-040).

- **Lesson usage** (CTX-009 in part): per validated lesson, the tasks whose context
  held it and how they ended (`experience usage`).

- **Capability-to-task map** (SKL-009): per MCP server, the tasks it was connected
  in and used by, and how they ended (`capability map`, ADR-041).

- **Retention** (CONV-008): opt-in removal of raw runtime output and attachment
  files after a number of days, keeping every DevFlow record.

- **1.0 release**: connections for Roblox Studio and Maya with a tool policy (ADR-042,
  043), approvals answered while the run waits (ADR-044), areas and English processing of
  each request (ADR-045), the skill manager (ADR-046), the desktop program and Windows
  setup (ADR-047), the interface in Italian and English with a dark theme.

- **1.1 release**: work without a time limit (ADR-050), auto mode with a switch (ADR-051), live and
  queued messages (ADR-052), a lead with Sonnet and Haiku helpers (ADR-053), fewer tokens
  (ADR-054), pictures in the conversation (ADR-055), the Android app (ADR-056, M9), Claude Code
  updates from the page, and a setup that updates an installed DevFlow.
- **1.2.0**: video direction and images (scenes rendered to pictures, video and sound, editing,
  recording), videos built on a hook, watching and listening to videos, refined and painted creatures
  in Maya (shape kit, several views, mesh check), 3D effect meshes with a filmed preview, requests read
  into points, open points taken up again, a reviewer for visual work, results shown in the
  conversation, going on after the five-hour limit; a repertoire of styles with a library of finished
  work, clips and effects that play alike in the preview and in Roblox, a kit for worlds, Maya tools that
  close the gap to Blender, adapted Blender skills, and rules learned from feedback; the fewest triangles
  at the same look (ADR-073), cutscenes from one file (ADR-074), drawn effects (ADR-075), recordings and
  music instead of synthesis (ADR-076), and interfaces in nine styles (ADR-077).
- **1.3.0**, after the first real game made with 1.2.0: goes on after the real limit (ADR-078), applications tried
  before the work (ADR-079), real meshes and pictures in the place (ADR-080), Roblox's own studs (ADR-081), worlds as
  styles (ADR-082), the user's picture as the measure (ADR-083), a check of the played game (ADR-084), the user's own
  icons, and Markdown files in the chat.
- **1.3.1**: light and mood as styles (ADR-089) and the work live on the phone (ADR-090); Studio and Maya stay connected by themselves (ADR-085); documents in one step and leaner work (ADR-086); advice on model and effort (ADR-087) and a search for holes in Luau (ADR-088).
- **1.3.2**: Maya picks its port and DevFlow finds it (ADR-091); a task whose context keeps filling up gets more room (ADR-092).

## Next

1. **Correct what real use shows**: the app on a Galaxy S24 Ultra, and long work with Roblox Studio
   and Maya 2027 on the user's computer.
2. **Measure skills, styles and helpers.** Run the same requests with and without them, so that a
   proposal can rest on results (needs the user's go-ahead: every run costs plan usage).
3. **Faster writes on Windows.** Every write opens and closes the database, which takes about
   0.2 s on the Windows machines of CI. Measure it on a real computer, then keep one connection
   open if it counts.

## Later

Image, voice and music generators the user chooses, as opt-in connections; recording with the
game's sound; finding and proposing MCP servers the way skills are proposed; plugins and CLI tools in the
registry; rollback to an earlier server definition (SKL-008); DevFlow as an MCP server for
other clients; a signed setup program.

Research refresh and
ranking (RES-007/008/010), quality engine and multimodal evaluation,
semantic retrieval, API-key provider adapters as explicit opt-ins, benchmarks
(EXP-007 compares versions on recorded runs; rerunning the same requests on two
versions would be a real benchmark and is left for the user to start).
