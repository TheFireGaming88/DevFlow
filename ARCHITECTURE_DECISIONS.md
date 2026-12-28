# Architecture decisions

Short records of decisions that shape the code. Newest last. Status is "accepted"
unless stated.

## ADR-001: Python, src layout, small dependency set

Python 3.11+, hatchling, `src/devflow`. Runtime dependencies: pydantic (typed,
validated records) and PyYAML (workflow files). The web UI adds FastAPI and uvicorn
as the optional `web` extra. Standard library for the CLI (argparse), HTTP client
(urllib), TOML (tomllib) and SQLite. Rationale: spec 11.1 asks for an inspectable,
local-first system; fewer dependencies mean fewer supply-chain and upgrade risks.

## ADR-002: SQLite with hand-written SQL, no ORM

One database file in the DevFlow home, WAL mode, foreign keys on, versioned SQL
migrations, one connection per unit of work (`transaction()` uses `BEGIN
IMMEDIATE`). Repositories are plain functions over a connection. FTS5 provides
keyword search for messages and experience. Rationale: inspectable data (spec 10),
no ORM magic, safe concurrent use by the CLI, the web server and worker threads.

## ADR-003: Explicit task state machine with gated completion

Task states are exactly those of ORC-002, transitions are checked in one table, and
every transition is an event. `completed` requires a stored outcome with a
validation record. Pending approvals expire when a task ends. Rationale: the spec
forbids claiming success without evidence (9.2).

## ADR-004: Leases for crash recovery

A running task holds a 60-second lease renewed every 20 seconds. An active task
without a live lease was interrupted: its local sessions are marked failed and a
single `task.interrupted` event is written; nothing is retried automatically.
Tasks dispatched to an external cloud session are exempt. The web server runs
recovery at startup.

## ADR-005: Runtime choice: Claude Code CLI first, routine trigger second (option C)

One provider-neutral `RuntimeAdapter` interface with two adapters: the local
headless CLI (full fidelity: streaming, model/effort, approvals, resume) and the
cloud routine trigger (dispatch only). Rejected: automating Claude Code on the web
through browser sessions or internal endpoints (unsupported and prohibited);
embedding the Agent SDK with subscription login (the SDK docs require API keys for
third-party products); silently using the Anthropic API (the user asked for plan
usage). API-key providers can be added later as explicit, separate adapters. See
`docs/claude-integration.md`.

## ADR-006: Billing guard in subscription mode

The CLI prefers an API key when one is in its environment. In
`billing_mode = "subscription"` DevFlow removes API-billing variables from the
child environment and interrupts any run whose `init` event reports an
`apiKeySource` other than `none`. Never uses `--bare`, which only supports API keys.

## ADR-007: DevFlow validates model and effort itself

Claude Code silently ignores unsupported effort levels, applies admin caps
silently, and lets `CLAUDE_CODE_EFFORT_LEVEL` override `--effort`. DevFlow keeps a
dated model/effort table from the official model-config page, rejects known-bad
combinations before a run, warns on unknown models, strips the override variable
when an effort is requested, checks the reported model after the run, and always
lists the effort as unverified because the CLI does not report the applied level.

## ADR-008: Approvals through deny-and-resume

Runs use `--permission-mode acceptEdits --permission-prompts none`: edits inside
the working folder proceed, and anything that would prompt is denied by Claude Code
itself and reported. DevFlow turns each denial into an approval request
(category `runtime_tool_permission`, with the exact allow rule). After the user
decides, DevFlow resumes the same Claude session with `--resume` and the approved
rules. `bypassPermissions` requires an explicit config opt-in. An inline
permission-prompt tool (answering prompts mid-run) is deferred because it needs a
DevFlow MCP server.

## ADR-009: Structured outcomes; DevFlow checks are separate from runtime claims

Every CLI run requests a JSON schema (`response`, `summary`, `changed_files`,
`decisions`, `open_issues`, `checks`, `lessons`). The validation record lists what
DevFlow verified (exit status, schema shape, reported model) in `checks_passed`,
puts the runtime's own "passed" claims and the effort level in `unverified`, and
treats runtime-reported failures as failed checks.

## ADR-010: Redaction before persistence

Known token formats, `key=value` secrets, private keys and every secret value
DevFlow resolves are replaced before logs, events, messages or JSON columns are
written. Key-name based blanking skips descriptive fields such as `apiKeySource`
but still scans their values.

## ADR-011: Context precedence and deterministic compaction

Context order follows spec 5.4: request (appended last and declared to win),
explicit project instructions, validated knowledge, compacted earlier work, recent
messages. Older messages are replaced by their tasks' structured outcomes rather
than by a model-written summary, so compaction is reproducible and costs no model
call. A character budget trims the lowest-precedence sections first (newest recent
messages are kept). Token-accurate budgets need a tokenizer per model and are
deferred.

## ADR-012: Selective learning with human validation

Lessons come only from the structured outcome of a completed task, pass filters
(no secrets, temporary paths, transcripts, missing evidence; speculative wording
becomes a low-confidence hypothesis), are stored as project-scoped candidates with
provenance, and reach future context only after a person validates them. Promotion
to global scope is a separate explicit choice (spec 10.3). Learning runs before
session cleanup and a learning failure never loses the outcome.

## ADR-013: One active task per conversation, follow-ups queue

A conversation runs one task at a time: two sessions editing the same folder at
once could conflict. A message sent while a task holds the conversation (running,
awaiting approval, interrupted, or dispatched to the cloud) becomes a new task in
state `received` recorded in `conversation_queue` (CHAT-008); it is never shown as
running before it starts. The run-or-queue decision and the task insert happen in
one write transaction, so two concurrent sends never both run. A queued request
gets its context when it starts, so it sees the answer before it. The queue
continues automatically only after a task completes; after a failure or cancel it
waits until the user runs it or removes entries, since later requests may depend on
the one that did not complete. Routing a follow-up into the running Claude turn is
not done: the CLI's print mode has no documented way to add a message to a turn in
progress.

## ADR-014: Local web chat security for this milestone

`devflow serve` binds loopback addresses only and refuses others. No user
authentication yet, so two checks protect against other web pages: an allowed Host
header list (DNS rebinding) and a required `X-DevFlow-Client` header on every
state-changing request (a cross-site page cannot send it without a CORS preflight,
which the server never approves). All server text is inserted in the page with
`textContent`. Phone access waits for pairing and authentication (MOB-007).

## ADR-015: Synchronous adapters, threads for concurrency

Adapters expose a synchronous `execute` with an event callback and a cancel token.
The web server runs each turn in a worker thread and serves events from the
database. Rationale: subprocess and SQLite code stays simple and testable; the
event log already decouples producers from consumers.

## ADR-016: Cloud results come back through git

There is no supported API to read a Claude Code cloud session's output, so DevFlow
does not try. The fire text asks the session to push `claude/devflow-<task id>` with
a JSON outcome file; `devflow task collect` fetches that branch with the user's own
git credentials into remote-tracking refs and records what git shows. The branch
name keeps the `claude/` prefix cloud sessions use by default, so it also works
with rulesets that only allow those branches. Git facts (branch, commits, changed
files) are verified checks; everything in the outcome file is a claim, and claimed
files missing from the diff fail validation. DevFlow never checks out, merges,
pushes, or deletes anything; collection is read and fetch only. Collection is
manual (a command or button) rather than polling, because each check is a network
call the user should control.

## ADR-017: Resuming interrupted runs

A run is interrupted when DevFlow stops while it is executing (startup recovery finds
an active task without a lease). Resuming is explicit (`devflow task resume`, or
**Resume** in the web chat), never automatic. If the Claude session had started,
DevFlow continues it with `--resume <session id>` and tells Claude that nothing
after its last turn was recorded; otherwise it runs the request again with a note
that the workspace may hold partial changes. Approvals granted earlier in the task
still apply. Because the CLI child lives in its own process group, it can outlive
DevFlow; DevFlow records its pid and refuses to resume while that process is alive,
so two processes never edit the same workspace. DevFlow never signals a process
from an earlier run, since its pid may have been reused.

## ADR-018: Intent interpretation as a separate read-only call

"Plan first" sends one extra runtime call before the work: the request, its context,
and a JSON schema for the brief (spec 5.2), with the tools limited to Read, Glob and
Grep so the interpreter can look at the project but cannot change it. The brief is
parsed defensively (redacted, de-duplicated, bad subtask keys dropped with
warnings) and stored on the task; the execution prompt then carries it, and its
acceptance criteria appear in the outcome as unverified until a check covers them.
A separate call, rather than asking the worker to plan inside its own turn, keeps
the questions in DevFlow's hands: the task pauses in `planning` with an
`task.awaiting_input` event, startup recovery leaves it alone, and the user's next
message in the conversation is recorded as the answer on the same task instead of
becoming a new one. The interpretation runtime, model and effort are configured
separately (`[interpretation]`), so a small model can do this step. It is opt-in
because it costs one more call per request.

## ADR-019: Deterministic routing rules, user choice first

Model and effort routing (spec MOD-003) is a first-match list of rules in
config.toml, matched on the brief's domain and complexity, not a model call: the
decision is cheap, repeatable and explainable. Routing only fills what the user left
open; a model or effort chosen with the message is kept and the rule's alternative
is noted. A routed option is checked against the runtime first and dropped, with
the reason, if the runtime rejects it, so a stale rule cannot fail a run. Every
decision is stored as a `task.routed` event and in the reply's metadata. Cost,
latency and measured quality are not inputs yet; they need usage data DevFlow does
not collect, and the spec rules out building a telemetry product to get it.

## ADR-020: DevFlow decides which MCP servers run

Claude Code starts a project's `.mcp.json` servers without asking in print mode
(documented, and verified with 2.1.353), so any repository DevFlow works in could
run programs on the host. By default the CLI adapter therefore passes
`--strict-mcp-config` on every run and adds only servers the user approved in
DevFlow, through a private temporary `--mcp-config` file rather than the command
line. Approval is per project and pinned to a SHA-256 fingerprint of the full
definition; `.mcp.json` is read again before each run, so an edit after approval
takes the server out until it is approved again. The registry keeps a reviewable
summary (transport, command, arguments, URL, env and header names) and never the
configured values; Claude Code expands `${VAR}` references itself. As defence in
depth the adapter stops a run whose `init` still lists a server from Claude Code's
own configuration. The cost is that servers added to Claude Code at user or local
scope stop loading in DevFlow runs; `mcp = "claude_config"` restores Claude Code's
behaviour for users who accept it.

## ADR-021: Workflow execution runs only steps that are real today

Registered workflows (WFE-003) now execute, but only step types
DevFlow can carry out without simulation: a runtime call, a check command DevFlow
runs itself, a bounded refinement that continues the runtime session with the
failed check's output, an approval gate, and the built-in context, learning and
cleanup phases. Everything else, including any `integration`, is refused before a
task is created, with the reasons listed, rather than skipped or faked.

- **One session per run.** The first runtime step starts a session with the task's
  request and context; later runtime and refinement steps continue it with
  `--resume`, so the runtime keeps its own working memory and DevFlow does not
  replay history.
- **Checks are DevFlow's, not the runtime's.** A `deterministic_validation` step's
  argv command runs in the project folder with no shell; exit code 0 passes. Its
  result is a DevFlow-verified line in the outcome, kept apart from what the runtime
  claims (MOD-008). A required check that still fails after refinement fails the
  task, with its outcome recorded.
- **Checkpoints in `task_steps`.** Each step is a row keyed `wf.<id>`; the run's
  definition and options are pinned in the `workflow.started` event. Resume skips
  finished steps and restores the session id and the last runtime outcome from their
  outputs, so it works after a pause and after an interruption (the interrupted
  runtime step is told to check the workspace first, as in ADR-017).
- **Order.** Steps run in dependency order; among ready steps, gates and runtime
  work go before checks, so a gate never has to follow validation (the task state
  machine does not allow validating -> awaiting approval). Gates that depend on a
  check are refused.
- **Budgets.** `max_runtime_calls`, `max_refinement_cycles` and
  `max_duration_seconds` are enforced; each stop is recorded with its reason.

- **From the chat.** A chat turn names its workflow explicitly. The choice is checked
  before the message is written and pinned (id, version, inputs) in the message, so
  a queued turn runs what was checked. The conversation's context replaces the
  workflow's own `context` step, and the reply lists the steps.

Rejected: running steps in parallel now (conflicting edits in one workspace, WFE-007
needs isolation first); a new step state for "paused" (the step stays `running` with
its approvals in its output, which the existing schema already holds); letting the
runtime run the check commands (its report would be a claim, not a verification).

## ADR-022: Research is a separate read-only call; DevFlow checks the fetches

Status: accepted (M7a).

Research (spec 5.3) uses the same runtime adapter as execution, as its own call:
`--tools WebSearch,WebFetch,Read,Glob,Grep` with the two web tools pre-allowed, a
JSON schema for summary, findings and sources, and a note that web content is
untrusted. It never changes files or runs commands, and its session is never
resumed as the task's session or used for learning.

- **Provenance from the stream, not the answer.** The CLI's stream carries each
  WebFetch result's URL and HTTP status (`tool_use_result.code`, recorded live in
  `research_web.jsonl`). A cited source is "fetched" only if DevFlow saw that URL
  return 200-399 in the same run; the retrieval time is set only then. Everything
  else the model says about its sources stays a claim and is shown as such.
- **Where it runs.** `devflow research ask` makes research the task itself (the
  bundle is the outcome; fetched sources are the checks passed, unfetched ones are
  unverified). With "plan first", the brief's `research_questions` are researched
  while the task is planning (planning -> researching -> planning), before blocking
  questions are asked. A workflow `research` step does the same inside a run.
- **How it is used.** Bundles go into later runtime prompts as a labelled, capped
  section: in full for a new session, only the new bundles when a session is
  continued. Later requests in the same project get matching earlier bundles
  (keyword index, M7d) as the lowest-precedence context section, dated and labelled
  untrusted, so it is the first thing cut when the budget is tight.
- **Failures do not block work.** A research call that cannot run or returns nothing
  usable is recorded and the task goes on without it; only `research ask` fails.

Rejected (research): a separate search API or HTTP fetcher in DevFlow (a new dependency and
network surface when the signed-in runtime already has web tools); trusting the
runtime's "I read this" (no evidence); asking the user before researching what
documentation can answer (INT-004).

## ADR-023: A plan is a workflow built by code from the brief

Status: accepted (M7b).

WFE-001 asks for a structured execution plan from the task brief. DevFlow already
has a versioned workflow format and an executor with checkpoints, budgets,
approvals and resume, so a plan is not a new structure: it is a workflow definition
that code builds from the brief's subtasks (MOD-004), one `runtime_execution` step
per subtask, in dependency order, each with the subtask's acceptance criteria as
success criteria. It is registered as `plan.<task id>` v1 with provenance
`{"source": "brief", "task_id": ...}` and hidden from workflow lists and the
composer's selector, since it belongs to one task.

- **Opt-in.** "Step by step" runs the plan; without it the brief still goes into
  one call. Each step is a runtime call on the user's plan, so the default stays
  one call (`[planning] stepwise = false`). A brief with fewer than 2 or more than
  12 subtasks, or a runtime that cannot continue a session, runs as one call with a
  note saying why.
- **One session.** Steps continue one session, as in ADR-021: the runtime keeps its
  working memory, and the step that runs last is told to report on the whole task.
- **Plan review reuses questions.** "Review plan" marks the task as waiting for the
  user's answer with a fixed review question, so the existing answer path (chat
  message, `task answer`, web) carries "go ahead" or the requested changes. Changes
  revise the brief and the plan (ADR-025).
- **Choices recorded on the task.** Step by step and review are recorded as a
  `plan.options` event when the request is sent, so an answer, a queued start or a
  resume follows them without the caller repeating them.

Rejected: asking a model to write the workflow (its output would need the same
checks, and the brief already holds the structure); a separate plan table (the
workflow registry already versions, validates and runs definitions); running
subtasks in parallel (WFE-007 needs isolated workspaces first).

## ADR-024: A project check is the user's command, run by DevFlow

Status: accepted (M7c).

A project can name check commands (`devflow project set-check <project> [--name
lint] -- python -m pytest -q`), each stored as an argv list with a name and a
timeout. When any is set, every run in the project goes through a generated plan
(ADR-023): the work (one runtime step, or one per subtask with step by step), then
each check (all run, in the order added, even if an earlier one fails), then at most
`[planning] fix_cycles` rounds of "fix in the same session, re-run the failing
checks". The fix step's condition names every check step (a workflow condition may
name several steps; it holds when any of them ended in the given status). Each
check's result is a DevFlow-verified line in the outcome; a check that still fails
fails the task with its outcome recorded. The unnamed check keeps the step id
`project_check`, so plans made before names existed read the same (M8b).

- **Who sets it.** Only the user, from the CLI. The web API cannot set it and a
  runtime never can: the command runs with the user's permissions, so it is
  reviewed where it is typed, like a registered workflow's commands.
- **No shell.** The command is an argv list started in the project folder; exit
  code 0 passes. Shell features need an explicit `sh -c`, which the user then sees.
- **`{tmp}` for outputs (M8d).** In any argument of a check (project or workflow),
  `{tmp}` becomes a folder made for that run and removed after it, and the folder's
  path in the output reads `{tmp}` again. A build check (`rojo build ... --output
  {tmp}/build.rbxl`) then never writes into the project.
- **Versioned plans.** A changed check gives the task's plan a new version instead
  of rewriting the one that ran.
- **A missing program is not a failure (WFE-008).** When a check's program is not
  on this machine (not on PATH, or a relative path not in the project folder), the
  step is skipped and the outcome lists it as not verified; it is not retried and no
  fix round runs, because a fix in the project cannot install a program, and the
  task completes with partial validation instead of failing on a gap in the host.
  The runtime's prompt names such checks apart from the ones that will run.
- **Fallback.** A runtime that cannot continue a session (the cloud routine) runs
  the request as one call, with a note that the check did not run.

Rejected: asking the runtime to run the tests and report (a claim, not a check);
running the check only with "plan first" (the check is about the project, not about
how the request was phrased); a single check per project (M7c had one; a Roblox
project typically needs a formatter, a linter and a build, so M8b named them);
writing build outputs into the project (it would change the work tree a task's
changes are measured on).

## ADR-025: Plan review answers are read by code; changes revise the brief

Status: accepted (M7e).

With review on, the user's answer either approves the plan or asks for changes.
DevFlow decides which with plain code: only a short approval that is the whole
answer ("go ahead", "ok", "yes", "procedi", ignoring case and punctuation) runs the
plan. Anything else, including "go ahead but use a corgi", is a change request.

- **Revision is one read-only call.** The interpreter gets the request, the brief
  the user reviewed and the requested changes, and returns a whole new brief, which
  DevFlow checks like the first one. The task goes planning -> interpreting ->
  planning (a new lifecycle edge). The user's answers carry over, so the run's
  prompt still has them. If the call returns nothing usable the earlier brief and
  plan stay, and the review stays open.
- **Show it again.** The revised plan is shown for review; new blocking questions
  are asked first; new research questions are researched, earlier ones are not
  repeated. A task whose blocking questions were answered is reviewed before it
  runs, when review is on.
- **Bounded.** At most `[planning] max_revisions` (3) revision calls per task; after
  that DevFlow answers without a runtime call that the plan can run as shown or the
  task can be cancelled.
- **Recorded.** `plan.revised` (each attempt, with whether it produced a brief) and
  `plan.approved` events, so the CLI, the chat and the web agree.

Rejected: asking a model whether the answer approves (an unclear answer would run
work the user did not approve; a plain list fails safe, toward one more review);
patching the old brief in code (the change request is free text; the interpreter
already turns free text into a checked brief).

## ADR-026: Project inspection reads files; the profile is context, not policy

Status: accepted (M8a).

Spec 6.4 asks DevFlow to inspect a project's conventions before editing. DevFlow
reads them from the project's own files with plain code, per ecosystem detector
(Roblox and Luau first; git and manifests for everything), and stores the result
as a profile on the project: kinds, the files read, one-line facts, the tools the
project uses and whether this host has them, and suggested checks.

- **Read, do not guess.** Each fact quotes a file (the Rojo tree, a tool pin, a
  StyLua option). Formats follow each tool's documentation; unreadable files are
  warnings, not errors.
- **Running anything is limited to `--version`** of tools the project names, found
  on PATH, in the project folder, with a 5 second timeout.
- **Context, not policy.** The facts go into every run's context in the project,
  after the user's own project instructions. Suggested checks are only suggestions:
  setting one stays a CLI action by the user (ADR-024).
- **Refreshed on request** (`project inspect`, project add, the web Inspect button),
  so a run never pays for a scan and the profile has a date.

Rejected: asking a model to describe the project (slow, uses plan usage, can invent
conventions); scanning at every run (cost on large repositories, and a changing
context between runs of one conversation); running the suggested checks on their
own (they are the user's commands to approve).

## ADR-027: Task changes are git tree snapshots; revert refuses to overwrite later work

Status: accepted (M8c).

Phase 5 asks that a task's changes be reviewable and reversible, and 9.2 forbids
silently overwriting the only copy of user work. Around every execution call
DevFlow records the work tree it runs in as a git tree object, and the task's
changes are the difference between its first "before" and its last "after" tree.

- **The user's repository state is not touched.** The snapshot is made with a copy
  of the index in a temporary folder (`GIT_INDEX_FILE`), `git add --all` and
  `git write-tree`: no commit, branch, ref, stash or index change. Tracked and
  untracked files are included; ignored files are not.
- **The task's changes only.** Files the user had changed before the task are in
  both trees and do not show up; a task with several calls (workflow steps, fix
  rounds, resume) has one "before" and one span.
- **Revert writes back exactly those files** (added ones removed, others written
  from the "before" tree with their mode, symlinks kept as symlinks), and refuses
  while the task is active, when it was already reverted, or when any of those
  files changed after the task ended. `--force` is the user's explicit choice to
  lose that later work. Each revert is recorded as an event.
- **Git work trees only.** Runs elsewhere record that no snapshot was taken;
  `task changes` says so instead of guessing.

Rejected: committing or stashing in the user's repository (changes their history
and index); copying the work tree (slow, disk use, and needs its own ignore rules);
asking the model for a change summary (it can be wrong; the diff is the record);
reverting with `git checkout` or `git restore` (they touch the index).

Consequence: the snapshot trees are unreferenced objects, so `git gc` can prune them
after the repository's prune expiry; after that the task's changes can no longer be
shown or reverted, and DevFlow reports the git error.

## ADR-028: The project file index is a pointer, built by code

Status: accepted (CTX-004).

Spec 5.4 asks DevFlow to index project files and their metadata. DevFlow keeps, per
project, each file's path, size, modification time, language and the names it
defines, plus an FTS5 keyword index (porter stemming) over path words and those
names. The files a request matches go into the context as a short list ("open them
before relying on this"); their content never does.

- **Code, not a model** (MOD-004): names come from per-language regular
  expressions. Indexing costs no plan usage and gives the same answer every time.
- **The project's own view of its files.** In a git work tree the list is `git
  ls-files --cached --others --exclude-standard`, so `.gitignore` applies; installed
  packages (`Packages`, `node_modules`) and build folders are skipped either way.
- **Incremental and automatic.** Before each context build only files whose size or
  modification time changed are read again (a stat per file), so the list is current
  without a watcher. `[context] max_file_items = 0` turns the section off.
- **Low precedence.** The list sits below the conversation's earlier work and above
  earlier research: it is a fact about the folder, not an instruction.

Rejected: embeddings or a model summary per file (plan usage, a dependency, and not
needed to point at a file); putting file contents in the context (Claude Code reads
files itself, and contents would crowd out the instructions); a file watcher (a
running process for what a stat pass does before each run).

## ADR-029: Repeated failures are counted from DevFlow's own check runs

Status: accepted (EXP-005).

Spec EXP-005 asks DevFlow to notice repeated failure patterns and successful
corrections. The evidence DevFlow can trust most is its own: the checks it runs
after the work, recorded as `workflow.step` events. Each check event now also
carries the command, the exit code and the line that names the failure.

- **Counted by code.** After a task with checks ends (completed or failed), DevFlow
  groups the project's recent check failures by command and a normalized key: the
  linter rule id (`error[undefined_variable]`) when there is one, else the failure
  line with paths, quoted names and numbers blanked. A task counts once per pattern;
  it is "corrected" when a later run of the same check in that task passed.
- **One record per pattern, still a candidate.** At two tasks DevFlow proposes a
  `failure_pattern` candidate citing each task; later tasks extend it. While it is
  under review its text is rewritten with the new count; once validated only its
  evidence grows, because the text is what the user approved; a rejected pattern is
  never proposed again. Confidence rises with the number of tasks (EXP-009).
- **Shown where it applies.** A validated pattern is listed under the checks in the
  workflow step prompt ("these checks have failed the same way before") and is kept
  out of the general knowledge section, so it reaches only runs that will face the
  same check.

Rejected: asking the model to summarize failures (plan usage, and the count would
no longer be a fact); a pattern per exact output line (file names and line numbers
would keep any two failures apart); proposing a pattern from one task (a single
failure is the fix loop's job, not experience); changing workflows automatically
from a pattern (that is EXP-006/007, which need a benchmark against the previous
version first).

## ADR-030: Attachments are files the runtime reads, kept outside the project

Status: accepted (CHAT-010).

A chat message can carry files (a screenshot of an error, a log, a reference image).
DevFlow copies each one into its home (`attachments/<conversation>/<attachment>/`),
binds it to the message and the task, names it with its absolute path in the
prompt, and passes its folder to Claude Code with `--add-dir` on every call of that
task. The model opens it with its own Read tool, which handles images and PDFs.

- **Not in the project folder.** A copy there would show up in the task's changes
  (ADR-027) and could be committed; the home is DevFlow's own space.
- **One folder per file, per task.** `--add-dir` gets only the folders of the files
  sent with this message, not the whole attachments tree, so a task cannot read
  another conversation's files. Verified with Claude Code 2.1.353: a Read outside
  the working directory is denied without the flag.
- **DevFlow does not interpret them.** No image processing or text extraction (and
  no dependency for it); the runtime is the multimodal part.
- **Runtimes declare it.** `local_files` is a runtime capability; the cloud routine
  has none and refuses attachments instead of dropping them silently.
- **Safe to show.** The web API serves PNG, JPEG, GIF and WebP inline and anything
  else as a download with `nosniff` and a sandboxing CSP, so an uploaded HTML or SVG
  never runs in DevFlow's origin. Uploads are a raw request body (no multipart
  dependency) behind the same client-header guard as every other change.

Rejected: inlining file contents into the prompt (images cannot go through stdin
text, and logs would crowd out the instructions); Claude Code's `--file` (it takes
Files API ids, which need an API key); a multipart parser dependency for uploads.

## ADR-031: A stuck fix loop escalates once, in the same session, when asked to

Status: accepted (ORC-009).

A fix round that leaves the failing checks printing exactly what they printed before
already ends the loop early. When the refinement step names an `escalate` model
and/or effort (generated plans take them from `[planning] escalate_model` and
`escalate_effort`), the next round runs with them instead, continuing the same
Claude session; if that round also changes nothing, the loop stops.

- **Same session.** The stronger model sees the earlier attempts and their check
  output. Verified with Claude Code 2.1.353: `--resume <id> --model sonnet` on a
  haiku session kept the session id and the earlier turns.
- **Once.** A second escalation would only repeat the first; the budget of rounds
  (`max_refinement_cycles`) still caps the total.
- **Opt-in.** A stronger model or effort draws more of the user's plan, so nothing
  escalates unless the user configured it. The escalation is part of the versioned
  workflow, so a run's plan records what it would do.
- **Refused early.** An escalation the runtime cannot accept (an unknown effort,
  for example) is a workflow issue reported before the task is created.

Rejected: restarting in a new session on the stronger model (loses the attempts and
costs the context again); escalating on every failure (most failures are fixed in
the first round, and the early stop is what detects "stuck"); switching runtime
(a different runtime cannot resume the session).

## ADR-032: Retention removes raw output, never DevFlow's records

Status: accepted (CONV-008).

Raw execution artifacts grow without bound: every runtime call stores its text,
tool calls and tool results as events, and attachments are whole files. The
`[retention]` policy removes those after a number of days the user sets, and
nothing else.

- **Opt-in.** `runtime_events_days` and `attachments_days` are unset by default, so
  an upgrade never deletes anything; `--dry-run` counts first.
- **Raw output only.** Removed: `runtime.text`, `runtime.tool_use`,
  `runtime.tool_result`, `runtime.api_retry`. Kept: tasks and their state changes,
  outcomes and validation, workflow steps and check results, approvals, messages,
  `runtime.result` (models and token counts), rate-limit readings and knowledge.
- **Finished tasks only, failed ones longer.** A task that can still run keeps
  everything; failed and cancelled tasks keep their raw output at least
  `failed_task_recovery_days` (the setting existed before without effect), since
  that is when it is needed to understand what went wrong.
- **Rows stay.** A removed attachment keeps its row with `removed_at`, so the
  conversation still says what was attached; files are deleted after the database
  commit, so a failed commit never loses a file the database still points to.
- **When asked.** `devflow retention prune` and the start of `devflow serve`; no
  background timer to reason about.

Rejected: deleting old tasks or conversations (they are the user's history and
the context of later work); changing Claude Code's transcript settings (they are
the user's Claude Code configuration, and they cover sessions DevFlow did not
start); `--no-session-persistence` (resuming a session is how approvals and fixes
work).

## ADR-033: Capability needs are inferred by the model and checked by code

Status: accepted (SKL-002, SKL-003, MOD-009 partly).

A request often depends on more than files: a program (Rojo), an MCP server, a
desktop application (Roblox Studio), or a modality (reading a sketch). The
interpretation call already reads the request and the project, so its brief now
lists `capability_needs` with the reason for each; DevFlow does the checking.

- **Code decides availability.** A program is looked up on PATH only when the
  runtime runs on the DevFlow host; an MCP server is matched against the project's
  registry, so "found but not approved" and "rejected by you" are told apart from
  "not there"; a modality is compared with the runtime's documented model inputs
  and outputs (models overview, read 2026-12-21). An application is never marked
  available, because nothing in reach can prove a tool controls it.
- **Checked twice.** Once when the brief is recorded (plan message, `task
  interpret`, the `capability.needs` event) and again when the run prompt is built,
  so an approval or install in between is reflected; `devflow task needs` checks on
  demand.
- **Told to the runtime.** The run prompt lists what could not be confirmed and asks
  the runtime not to claim results that depend on it.
- **No action taken.** Nothing is installed, approved or enabled from a need, and a
  missing need does not block the task: the list is a model's inference and a false
  positive must not stop work the user asked for.

Rejected: a keyword table from request words to tools (brittle, and the model
already reads the request); blocking on any missing required need (a guessed need
would stop real work); probing tools by running them (DevFlow runs only what the
user configured as a check).

## ADR-034: A task gets a subset of the approved MCP servers, never more

Status: accepted (SKL-006).

Approval (ADR on MCP policy) decides which servers may run in a project at all.
Task scope narrows that list per task and cannot widen it.

- **Explicit choice first.** `devflow run --mcp NAME` (repeatable) or `--no-mcp`
  records an `mcp.scope` event on the task; a name that is not an approved server of
  the project is refused before the task exists, so a typo cannot silently run the
  task without the server meant.
- **Optional automatic scope.** `[capabilities] mcp_activation = "needed"` passes only
  the approved servers the brief lists under `capability_needs`, matched by name the
  same way the needs check matches them. The default stays `"approved"` so existing
  projects behave as before.
- **Recorded.** `mcp.config` lists the servers passed and why the others were left
  out, so a run's tool set can be explained afterwards.

Rejected: letting the scope name servers that are not approved (approval would no
longer mean anything); a separate per-task approval flow (one approval per project
and definition is already pinned to a fingerprint; the scope only removes).

## ADR-035: Project skills are listed for review, not gated

Status: accepted (SKL-001, SKL-004, SKL-010).

A cloned project can carry Claude Code skills (`.claude/skills/<name>/SKILL.md`,
format per the official skills page, read 2026-12-21). They are instructions, and
some bring scripts, hooks or `!` shell commands. Claude Code loads them when it runs
in the project.

- **Same registry, own kind.** `devflow capability scan` records each skill as kind
  `skill` with a fingerprint over all its files, so a changed or removed skill is
  reported like a changed MCP server.
- **Instructions told apart from code.** The summary lists scripts, hooks, `!`
  shell commands and `Bash` entries in `allowed-tools`; a skill with none of them is
  "instructions only". The scan warns about the others.
- **No approval that would not mean anything.** DevFlow does not control which
  skills Claude Code loads, so approve, disable and reject are refused for skills
  with that reason, instead of recording a decision that has no effect.

Rejected for now: `--disable-slash-commands` when a skill is unreviewed (it turns
off every skill and command, the user's own included); writing Claude Code
settings to switch skills off (the user's Claude Code configuration, and the
behavior in `claude -p` was not verified).

## ADR-036: Fix rounds stay in the task's files unless the user allows more

Status: accepted (spec roadmap M8d, QLT-008).

A fix round asks the model to make failing checks pass, and the easiest fix is
sometimes in a file the task never touched (in a live Luau task, a line removed
from another script to satisfy selene). The spec asks for fixes limited to the
task's files unless the user allows more.

- **The task's files** are those changed between the task's first workspace
  snapshot and its last one before the fix rounds (the same snapshots as
  `task changes`). A fix may change or delete them and may add new files; changing
  or deleting any other existing file is out of scope.
- **Said in the prompt, checked by code.** The fix prompt lists the files; after
  each round DevFlow snapshots the work tree and compares it with the one taken
  just before the round, so changes made by the checks in between are not counted.
  An out-of-scope round stops the refinement as failed, records
  `workflow.fix_out_of_scope` with the files, and names them in the step detail.
- **Stopped, not reverted.** Reverting part of a round could leave the files
  inconsistent; the user reviews them with `task changes` and can revert the task.
- **Who allows more.** `[planning] fix_scope` (`task_files` by default, or `any`)
  for every run, `fix_scope` on a `conditional_refinement` step for one workflow.
  A task that changed no files gets no fix round under `task_files`.
- **Git work trees only**, like task changes: elsewhere there is nothing to
  compare, so fixes are not limited.

Rejected: a pre-tool-call filter on Edit/Write paths (Claude Code's permission
rules would need per-file allow rules for every run and would not cover Bash);
reverting the out-of-scope files automatically (see above).

## ADR-037: Spec tests run through the project's own Lune script

Status: accepted (spec roadmap M8d).

Roblox projects name tests `*.spec.luau` (TestEZ style), but there is no single
command that runs them: TestEZ and Jest Lua run inside the Roblox engine, and Lune,
the standalone Luau runtime, has no test runner of its own. Projects that test
outside Studio usually keep a script for it under `.lune/`.

- **Use what the project has.** Inspection looks for a `test`, `tests`, `spec` or
  `specs` script where `lune run` would find it (Lune's documented lookup in the
  project folder: the folder itself, `lune/`, `.lune/`) and, when `lune` is on the
  host, suggests `lune run <name>` as a `tests` check. Like the other suggestions
  (ADR-024), only the user sets it.
- **No runner of DevFlow's own.** Writing one would mean choosing a test framework
  and a Roblox API stand-in for the user's code; a check that passes on DevFlow's
  assumptions would not say the project's tests pass.
- **Matched to the real tool.** Lune 0.11.2 also matches `<name>/init.luau` and
  refuses a name with two matches in one folder; inspection follows that and
  warns instead of suggesting a command that would fail.

## ADR-038: Run slots on the task row, one task per work tree

Status: accepted (ORC-007, WFE-007 in part).

Two tasks editing one work tree at once make conflicting edits, and DevFlow could
no longer tell their changes apart (task changes are work-tree snapshots,
ADR-027). Runs also start from separate processes (`devflow run`, the
web server), so an in-process lock would not cover them.

- **The slot is on the task row**, next to the lease: `slot_workspace` and
  `slot_at` (migration 0014). A slot counts only while the task's lease is live,
  and releasing the lease frees it, so a crashed run cannot hold a work tree.
- **Check and claim in one IMMEDIATE transaction.** SQLite serializes them, so two
  processes cannot both take the last slot or the same work tree.
- **The work tree is the git work tree** of the run's folder (`git rev-parse
  --show-toplevel`), else the folder itself.
- **Waiting, not refusing.** A task waits (polling, cancellable) for its work tree
  and for a free slot (`[execution] max_parallel`, default 2 because parallel
  Claude Code runs share one subscription's usage limits), up to `wait_seconds`;
  then it fails with the reason. Each change in why it waits is a `task.waiting`
  event.
- **Execution only.** Runtime execution and workflow runs take slots; read-only
  calls (interpretation, research, collecting a cloud result) do not.
- **Dependencies wait in the same loop** (added later, migration 0015,
  `task_dependencies`). A task named with `--after` must complete first; that wait
  has no time limit (the earlier task can run as long as any run), and
  `wait_seconds` starts only once the task waits for a slot. A failed or cancelled
  earlier task fails the task without running it, and cannot be named at submit.
  Dependencies can only name tasks that already exist, so they cannot form a cycle.

Rejected: a lock file per work tree (stale after a crash, and it would live in the
user's project); refusing at once (a second chat message in the same project is
normal and should run when the first is done).

## ADR-039: Workflow changes proposed from recorded runs, one kind, never applied on their own

Status: accepted (EXP-006 in part).

The runs of a workflow version already say which checks failed on their first run
and which a fix round fixed (EXP-004). A check that fails first in most runs costs
a fix round each time; telling the step before it about the check is the smallest
change that can avoid that.

- **One change kind.** The proposal adds a sentence to the prompt of the nearest
  runtime step(s) before the check: the check id and command, in how many of the
  runs it failed first, and the failure line seen most often. Prompts already tell
  the runtime that DevFlow runs the checks itself, so the sentence does not ask it
  to run them.
- **Thresholds.** At least half of the finished runs of that version, and at least
  `min_runs` (default 2). Runs of other versions do not count: the definition
  differed.
- **Notes, not changes,** where no change is safe without a person: a check still
  failing after the fix rounds (more rounds may only cost more), a check whose
  program was missing (removing it weakens verification), a check with no runtime
  step before it.
- **Never applied automatically.** The user writes the proposal to a file and
  registers it, or passes `--register`; it is stored as the next version
  (candidate) with the runs it rests on in its provenance, and the earlier version
  stays runnable with `--version`. A proposal equal to a registered version is not
  offered again.

Rejected: changing budgets or removing checks automatically; asking a model to
rewrite the workflow (not reproducible, and the evidence would not show what
changed); counting runs of every version together.

## ADR-040: Comparing versions on recorded runs; rollback by rejecting

Status: accepted (EXP-007 and EXP-008 in part).

- **Recorded runs, not reruns.** `workflow compare` reads the finished runs each
  version already has. Rerunning the old version's requests on the new one would
  be a controlled benchmark, but every rerun is a real runtime call on the user's
  plan and edits their project, so it is not done on DevFlow's own initiative. The
  output says the runs were on different requests.
- **Measures with a direction.** Runs completed and runs with every check passing
  first time (higher is better), fix rounds per run and each check's first-run
  failures (lower is better). The verdict is "better" only when one measure
  improved and none got worse; fewer than `min_runs` finished runs of either
  version gives "not enough runs".
- **The default is the previous validated version.** A proposal is compared with
  what was last accepted, not with any newer candidate.
- **Rollback is rejecting.** Runs that name no version use the newest version
  that is not rejected, so rejecting the latest one returns runs to the one
  before, and `workflow rollback` rejects every version after the newest validated
  one (WFE-011); nothing is deleted and `--version` still runs any version. Promote and
  reject keep the reason and time in the version's provenance (`reviews`); the
  definition never changes.

Rejected: a separate "active version" pointer (one more state to keep in step with
the statuses); deleting rejected versions (their runs would lose their definition).

## ADR-041: The capability-to-task map is read from run events

Status: accepted (SKL-009 in part).

- **No new store.** Claude Code's init message already lists the MCP servers and
  their status (`runtime.started`), and each tool call is a `runtime.tool_use`
  event. Retention removes those tool events, so a session writes one
  `session.tools` event (tool name -> calls) when it ends; the map prefers it and
  falls back to the raw events for sessions recorded before it existed.
- **Attribution by the documented name.** MCP tools are named
  `mcp__<server>__<tool>` (permissions and MCP pages); a live call showed a
  hyphenated server name kept as is. The longest reported server name that is a
  prefix wins, so `a__b` is not counted as `a`.
- **Counts, not conclusions.** The map lists outcomes of the tasks that used a
  server; it does not rank servers or act on the counts.

Rejected: asking the model which tools helped (a claim, not a record); keeping the
raw tool events forever (retention exists to remove them).


## ADR-042: Applications are connected through the project's `.mcp.json`, with a tool policy

Status: accepted.

- **One place, the project's own file.** `devflow connect` and the web chat write the
  documented entry of Roblox Studio's or Maya's MCP server to `.mcp.json`, approve that
  exact definition and test it with a real MCP handshake. Claude Code reads the same file.
- **A policy per server.** `ask` (every tool), `read` (tools that the application's
  documentation says only read run by themselves) or `all`. The read list is DevFlow's own,
  not the server's claim about itself. A tool that sends data away without asking
  (`submit_feedback`) is never allowed.
- **Secrets by name.** A token in an entry goes to the system's credential store or a
  private file and is passed as `${DEVFLOW_SECRET_...}`; it is not written to `.mcp.json`.

Rejected: editing `~/.claude.json` (it is Claude Code's file and holds other data).

## ADR-043: DevFlow's own Maya server, over the command port

Status: accepted. Not yet tried with a real Maya.

- Autodesk's server reads the scene for Claude Code; its script tools need a client that
  shows MCP Apps. `devflow mcp-server maya` adds scripts, a scene list and viewport
  pictures through Maya's documented `commandPort`.
- Every script is shown and runs only after a yes; it is one undo step.
- The port has no sign-in. DevFlow connects to this computer only, says so, and opens it at
  Maya's start only if the user turns that on. It then owns one marked block in
  `userSetup.py` and removes only that block.

## ADR-044: Approvals are answered while the run waits

Status: accepted; replaces deny-and-resume as the default.

- Claude Code's documented `--permission-prompt-tool` points at `devflow mcp-server
  approvals`. The question becomes an approval record, any channel may answer it, and the
  same turn goes on. "For the rest of this task" is remembered by an exact rule.
- The time spent waiting does not count as run time. After 20 minutes without an answer
  the action is refused and the run says so.
- Without anyone to ask (a script, no terminal) the earlier behaviour stays: the action is
  denied, becomes an approval, and the task resumes after the decision.

## ADR-045: A short call reads every new request

Status: accepted (INT-006, INT-008, SKL-004 in part).

- **What it returns.** Language, an English version, the areas of work, whether something is
  built at all, and up to four skill searches. A small model answers in two to three
  seconds; it has no tools and runs in an empty folder.
- **It only adds.** The working model gets the English text *and* the user's own words, and
  is told that the user's words count where the two differ. If the call fails, the request
  runs as written and the area is guessed from words.
- **Areas are data in one table** (`orchestrator/areas.py`): how to work and check, which
  application is needed, and what cannot be done. Limits are shown to the user rather than
  papered over: no audio is generated, sculpting stays at broad forms.

Rejected: translating without the original (names and nuances get lost); asking the working
model to sort its own request (the searches must happen before it starts).

## ADR-046: Published skills are proposed, pinned and disarmed

Status: accepted (SKL-004, 005, 006, 008).

- **Sources with documented access.** skills.sh through its own command (`npx skills find`,
  needs Node.js) and GitHub's repository search. The web API of skills.sh is off limits to
  robots, so it is not used. Repositories are read with a shallow git fetch, or through
  GitHub's REST API where Git is missing; every file is checked against git's own hash.
- **Judged, then asked.** A small model compares candidates as untrusted text and may only
  pick from the list, at most two. DevFlow then reads every file of the picked ones and
  drops those with signs of danger. The user sees source, licence, stars, contents and the
  reason, and nothing is installed without a yes. A no is remembered for the project.
- **Made for this user's programs.** The model that reads the request and the one that
  compares candidates are told which of Roblox Studio and Maya are on the computer or
  connected, so an empty folder does not lead to skills for another engine. Candidates
  with fewer than 10 stars and 50 installs are compared only when fewer than four others
  are left: nobody but the author has tried them. A search without results is repeated
  with fewer words. Looked at with the real model on 24 requests, three choices each (the
  rule on installs on 8 of them): the picks fit the engine and the work and mostly
  repeat. Whether they improve the result was not measured.
- **Exactly what was shown.** Installs are pinned to the commit; updates show the
  difference first; earlier versions stay for a rollback; a file edited afterwards stops
  the skill from being used.
- **Disarmed copy.** `allowed-tools`, `model`, `hooks` and commands that run on load are
  removed, because they would take effect without DevFlow's approval step. What the skill
  asks Claude to do still goes through approvals.
- **Outside the project.** Skills live in DevFlow's data folder and reach a run as a
  temporary `--add-dir` copy, so the user's repository stays as it is.

Rejected: installing into `.claude/skills` (changes the project and cannot be switched per
task); running third-party installers (they run code before anyone has looked).

## ADR-047: A desktop program without a new interface toolkit

Status: accepted.

- `DevFlow.exe` runs the server in its own process and opens the chat in Edge's app mode
  with a profile of its own; closing the window stops DevFlow once running tasks are done.
- PyInstaller makes one folder with two programs: the windowed one, and `devflow-cli.exe`
  for the command line and MCP servers, which need standard input and output.
- Inno Setup installs it for one user without administrator rights and leaves the data
  folder alone when it is removed.
- The setup program is **not signed**: a certificate costs money and needs the owner's
  identity. Windows therefore shows a warning at the first start.

Rejected: Electron or a webview library (another runtime to ship and update for the same
page).

## ADR-048: Undo works without git

Status: accepted.

- Most people who open a game folder in DevFlow have no repository there, and undoing a
  task is what makes it safe to let one run. So a folder outside git gets snapshots too:
  a list of files with their contents, stored once per content under the DevFlow home.
- Both kinds answer the same questions (changes, diff, restore), so the chat, the CLI and
  the API do not know the difference. A project with git keeps using git.
- The copies are kept 30 days, skip installed packages and DevFlow's own data, and have
  limits per file, per folder and in number of files. Over them DevFlow says what it
  cannot undo and touches nothing.
- Undo reads everything it needs before it writes the first file.
- **A snapshot is not the disk.** Git leaves ignored files out, and a folder may not have
  been readable. So "not in the first snapshot" does not mean "made by the task", and "not
  in the snapshot now" does not mean "not there": the disk is asked before writing.
- **Notes instead of guesses** (`vcs/notes.py`). With the first snapshot DevFlow notes what
  git ignores and, for each file, its size and when it was made. By these an undo knows a
  file that was there before, one that was renamed and then changed, the line endings a file
  had, and a Git LFS file that comes back as a pointer. Only a file that came from outside the
  project is still told by its age.
- **Later work is a question, not a dead end.** The page names the files that changed again
  after the task and asks; what it then replaces is kept like the rest.
- **One place writes** (`vcs/files.py`), for both kinds: checks first, then removals, then
  files, each replaced in one step, never through a link. The task holds the folder like a
  running one meanwhile. What cannot be put back is said before anything is touched.
- **What an undo takes away is kept** for 30 days in a folder of its own under the DevFlow
  home (`undo/taken`), as plain files the page can open. Nobody can tell a file the user saved
  while the task ran from one the task made, so the undo must not be the end of it.

Rejected: running `git init` in the user's folder, or a hidden repository elsewhere (git may
not be installed, and it rewrites line endings according to settings that are not ours).

## ADR-049: Caveman ultra and ponytail full are part of every run

Status: accepted, at the user's request.

- The texts are those of the published skills at a fixed commit, in `src/devflow/styles`, with
  their licences (Apache-2.0 and MIT). They go into the instructions of each run of a task's own
  work. As installed skills they would need a download and a tool call in each run, and caveman's
  ultra level cannot be loaded by the model itself.
- DevFlow's rules come first: the user's language, every field of the result, and what failed or
  was not checked. The calls that only classify a request do not get the styles.
- Cloud routines do not get them: their instructions are fixed in the routine.

## ADR-050: Work has no time limit

Status: accepted, at the user's request.

- `timeout_seconds` and `[execution] wait_seconds` are 0 by default: no deadline. A number still
  sets one. Reading a new request keeps its own short limit, because it must not hold up the work.
- Claude Code's own limits that end waiting work are lifted in the runs DevFlow starts
  (`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`, `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT=0`).
- A long session is condensed at 150,000 tokens (`compact_at_tokens`), so that it can go on.
- The 1.0 configuration file wrote the old limits out as if the user had chosen them. The first
  start of 1.1 replaces exactly those lines and keeps the old file as `backups/config-1.0.toml`;
  a line that says anything else is left alone.

## ADR-051: Auto mode by default, chosen per conversation

Status: accepted, at the user's request.

- A run gets `--permission-mode auto`: Claude Code reviews each action with its own classifier and
  stops what looks dangerous. `acceptEdits` is the other choice. It belongs to the conversation;
  conversations from 1.0 follow the setting, so they are in auto mode too.
- DevFlow does not approve anything itself. What Claude Code still asks arrives as an approval.
- Allow rules skip the classifier. In auto mode DevFlow therefore does not allow Maya's script
  tool beforehand, although Maya's own question is off: each script is reviewed.
- Where auto mode is not available the CLI starts in another mode. DevFlow sees it in the first
  event, stops that run before it does anything, and starts it again in `acceptEdits` with a
  notice.
- `bypassPermissions` is not offered in the page.

## ADR-052: Claude listens while it works

Status: accepted.

- Runs read `--input-format stream-json` and keep standard input open. A message sent live is
  written there with an id of its own; `--replay-user-messages` sends it back when Claude takes it
  up, which is at the next step of the running turn. Only then is it shown as read.
- Each task has one inbox. A message that nobody read becomes the next request in the queue: when
  the work ends, is stopped or fails, nothing the user wrote is lost, and nothing is sent twice.
- Queueing stays a separate choice. A Claude Code without these flags only queues.

## ADR-053: The chosen model leads, Sonnet and Haiku help

Status: accepted, at the user's request.

- `--agents` defines `worker` (Sonnet), `helper` (Haiku) and replaces `Explore` (Haiku instead of
  the lead's model). The instructions tell the lead to decide, to keep the hardest part, to hand
  out the rest from about 150 lines or two separable parts on, and to check the whole once.
- A helper starts with about 12,500 tokens of its own, so the lead does smaller jobs itself. How
  much is handed out is the model's decision; DevFlow does not split the work in code.
- Tried once each with Opus on the same request (a seven-module Python program with tests, about
  1,250 lines). A first wording that only offered helpers: none used, 25,587 output tokens of
  Opus, 176 s. Helpers off: 30,257, 217 s. This wording: three workers at once, 8,417 of Opus and
  26,342 of Sonnet, 202 s; its tests passed. So it saves the expensive model's tokens, not the
  total, and it was not faster than the first wording. One run each: no more than an indication.
- Helpers start none of their own, and only one at a time may use Studio or Maya. The permission
  mode covers them too. `[claude_cli] workers = false` turns them off.

## ADR-054: Fewer tokens for the same work

Status: accepted.

- Tools that a run cannot use are denied, which removes their descriptions; Claude Code's own
  memory and git instructions are off, because DevFlow supplies the project's context. The first
  request of an empty run went from 19,911 to 13,332 tokens (Haiku, Claude Code 2.1.355).
- A follow-up goes on in the conversation's last session (`--resume`) for 55 minutes and up to
  100,000 tokens, with the same model and tools: what is in the prompt cache costs a tenth.
  Otherwise a new session starts with DevFlow's summary. A session that is gone is started anew.
- The answer is plain text with a short report block at its end, instead of a schema that made the
  model write the answer twice. DevFlow takes the block out of what it shows. The files changed
  come from its own snapshots, not from the report.
- The call that reads a request has a system prompt of its own: about 1,800 tokens instead of
  5,500. An answer of up to three words in a conversation makes no such call.

## ADR-055: Pictures of a task are kept as files

Status: accepted.

- Images in tool results (captures of Studio or Maya, screenshots, image files Claude opened) are
  stored under `images/<task>` in DevFlow's home, once per content, and named by the event. The
  event log stays small.
- Only PNG, JPEG, GIF and WebP, recognised by their first bytes, up to 20 MB, served with a
  sandboxing policy. They go with the conversation, and with `attachments_days` of `[retention]`.

## ADR-056: The phone talks to the PC through an encrypted relay

Status: accepted.

- PC and phone each keep a connection to an ntfy server (`https://ntfy.sh` by default) and exchange
  messages there, encrypted end to end with keys made at pairing. No port is opened, and neither
  an account, a VPN nor a server of ours is needed. A private network such as Tailscale was the
  other candidate: no third party, but one more program to install and sign in to on both devices.
- The app is native Android without Google services: a foreground service keeps the connection, so
  notifications arrive without Firebase, which would need a Google project and a key in the app.
- The phone has no powers of its own: it calls what the page calls. Two rights per phone, sending
  and approving, can be taken away on the PC, and removing a phone ends it at once.
- Protocol: docs/mobile-protocol.md. Threats: docs/mobile-threat-model.md.

## ADR-057: Claude Code is updated by its own command, when the user presses the button

Status: accepted.

- DevFlow reads the newest version from the public address that kind of installation updates from
  (native, npm), three seconds after its start and every six hours: a plain GET without any detail
  of the user. `[claude_cli] check_updates = false`, `DISABLE_UPDATES` and
  `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` turn it off; channel and version limits in Claude
  Code's settings are respected.
- Installing is `claude update` (WinGet: `winget upgrade`). It waits until no task runs, new tasks
  wait for it, and the version afterwards decides whether it worked, not the exit code.
- Homebrew and apt have ways of their own: no button there.

## ADR-058: The setup updates in place, DevFlow brings its data up to date

Status: accepted.

- One setup for both cases. It reads the installed version from its own uninstall entry and shows
  update, repair or a warning about a newer version. It replaces only the program folder; the data
  folder is not its business.
- The first start copies the database to `backups/devflow-before-<version>.db`, then migrates. If
  that fails, the message names the copy. The two newest copies are kept.
- An open DevFlow is asked to end with `devflow app --close`, which refuses while a task runs. 1.0.0
  cannot be asked: there the setup tells the user to close it.

## ADR-059: Nothing before, during or after a run is waited for without a limit

Status: accepted. Replaces the 120-second limit of a git call, which did not hold on Windows.

- The work itself has no time limit (ADR-050). Everything around it has one, and says on the page
  what it is doing: the copy of the files (60 s, 10 s after a stop), the start of Claude Code (180 s;
  it waits 30 s for its MCP servers), the end of Claude Code after a stop (5 s, then the whole
  process tree is ended).
- `subprocess.run(timeout=...)` with pipes is not such a limit on Windows: it ends the program only,
  then reads until everything that holds the pipes has ended. `core.processes.run` writes to files,
  waits for the program alone and ends the whole tree.
- The undo is a help, the work is the point: when the copy fails, the task runs without an undo. The
  alternative, failing the task, would stop people whose folder is large.
- Last resort: the run manager gives up a run that does not react to a stop within 30 s. Threads
  cannot be ended in Python, so the run is marked as abandoned: its lease and sessions are closed,
  the task is cancelled, and whatever it does later raises `AbandonedError` or is only logged.
- Checked against the real Claude Code on Windows with a stand-in for its service, from the source
  and from the installed program (`packaging/test_real_claude.py`, `packaging/test_installed.py`).

## ADR-060: Pictures, videos and sounds are drawn from pages

Status: accepted.

- Claude writes code well and has no image generator, so a scene is a page. DevFlow opens it in the
  browser already on the computer, replaces the page's clock, and takes one picture per frame. The
  same page gives the same video every time, however slow the computer is.
- The sound comes from the same page (`window.soundtrack`, an offline audio context), so it is in
  step with the picture.
- FFmpeg puts it together. It is not shipped: it is large and under its own licence. One version is
  fetched on demand from the Python package index, where a published file never changes, and checked
  by its SHA-256.
- The browser is driven through its DevTools protocol, without Playwright: no new dependency. It has
  an empty profile, deleted afterwards, and reaches only DevFlow's own small server.
- Files are reachable only inside the project; hidden files are refused. Recording is limited to the
  windows of Roblox, Roblox Studio and Maya and is asked for outside auto mode.
- Rejected: an external image or video service (cost, keys, the user's material leaves the
  computer). It can come later as something the user connects.

## ADR-061: Aim at the best result without more rounds than needed

Status: accepted.

- The small model that already reads each request also lists what was asked. The list costs few
  tokens, the main model gets it numbered, and the page shows it.
- The model reports what it did not finish. DevFlow lets the same session go on, at most twice and
  only while the number of open points shrinks: the context is already paid for.
- Expert knowledge comes as guides that Claude Code loads only when the area needs them. DevFlow
  brings four of its own: modelling, video, images, sound.
- A reviewer with fresh eyes looks at visual work, twice at most. It sees the result, not the reasons,
  and it changes nothing.
- Rejected: several attempts with a vote, and a rewrite of the request by a large model. Both
  multiply the cost of every request.

## ADR-062: Shapes for Maya are sent along, not installed

Status: accepted. `maya_shapes.py` has bodies, tubes, lathes, lofts and rounded boxes as closed quad
meshes. It is sent with a script that uses it, so nothing is installed in Maya and it always fits the
running DevFlow. `maya_check` counts faults in the geometry; `maya_views` shows several sides in one
picture, which costs less than one picture per side.

## ADR-063: The five-hour limit is waited for, the weekly one is not

Status: accepted. A run that ends at the plan's five-hour limit waits for the reset the runtime names
and goes on in the same session, up to the number of windows chosen for the conversation (three unless
changed, the first included). The wait lives in the event log, so it survives a restart. A limit that
resets later than the next window ends the task with a message: days of silence would look like a fault.
DevFlow asks the system not to sleep while it works or waits.

## ADR-064: Sight and hearing are measured, not pretended

Status: accepted. Claude takes pictures but no sound or moving image. `media_watch` therefore chooses
frames where something happens and writes one time line of movement, cuts, loudness, beat, recognised
sounds and spoken words, all worked out on the user's computer (FFmpeg, sherpa-onnx, fixed versions
checked by SHA-256, fetched after one yes). The guides and the documents say what this cannot notice.

## ADR-065: Creatures and colour are functions, taste is a guide

Status: accepted. What is hard to get right by hand (one skin with creases, eyes, wings, pieces laid on
a surface, texture coordinates for a whole model, gradients without seams) is code in `maya_shapes.py`,
without packages, because Maya's Python has none. What is judgement (shape language, proportions,
palette, order of work) is in `devflow-3d-modeling`, with one complete example that the tests build.

## ADR-066: Effects are meshes first, and are seen before they reach Roblox

Status: accepted. Effect meshes carry coordinates that run with the movement, so that one drawn texture
flows along them. `df.stage`, a small WebGL viewer, plays them in a page, and `media_render` films it:
timing is tuned in seconds, without Studio. The guide names only documented Roblox properties and says
where the documentation is silent.

## ADR-067: Style is geometry first, written down in numbers

Status: accepted. The first models of 1.2.0 were rejected as toy-like: melted balls and tubes look soft
whatever is painted on them. Bodies are now drawn as an outline that travels through sections and is
subdivided with creases (`form`, `blade`, `cage` in `maya_shapes.py`), as modellers do it by hand; melted
skins are kept for soft and hidden parts. `styles.md` gives each style as measurable proportions, planes,
sizes and a list of what is forbidden, with modern Roblox as the default, and the reviewer looks for the
signs of a toy. Previews are lit and filmed with physically based light and many cheap layers, since a
model or effect that looks flat in the preview cannot be judged.

## ADR-068: A style is an entry with a finished work behind it

Status: accepted. The user wants many different looks, each finished from the start, and a page to choose
from. A style is data (`repertoire/catalogue`, one file per kind): title, words that call it in both languages, a recipe, a
guide, a picture. Naming it in a request adds the recipe to the prompt; nothing else is paid for. Behind it
lies an item of the library (`repertoire/library/<id>/item.json` and files) that Claude copies and changes,
because starting from a finished script gives a far better result than a description. The user's own
styles and items lie beside the database and are read by the same code. The pictures are rendered from
these items, never taken from other people's work.

## ADR-069: Animations are data that a page and Roblox play alike

Status: accepted. A clip is JSON: keys per joint, an ease per key, a lag per joint, events. `motion.js`
plays it on the preview page and `ClipPlayer.luau` in Roblox; a check runs both on every clip and compares
all matrices. So timing is judged as film in seconds, without Studio, and what was judged is what plays.

## ADR-070: Skills for Blender are adapted, not refused

Status: accepted. Most published 3D skills are for Blender. After the user's yes, one call without tools
rewrites the instructions with DevFlow's own dictionary (`devflow-blender-to-maya`); plain code refuses an
answer with commands Maya does not have. Where the licence forbids changes the text stays as it is, with
a note in front. The published files stay beside the adapted copy.

## ADR-071: Feedback becomes small rules, by project, with weight

Status: accepted. Thumbs and corrections in later messages are read by the intake call that runs anyway, so
learning costs no call of its own. Rules belong to a project, gain weight when repeated, are shown on the
page and can be removed. They guide; they never widen permissions.

## ADR-072: Code gets a reviewer, as visual work has a critic

Status: accepted. A helper without write access reads larger changes once, after the checks have passed,
with a short list of what goes wrong in this field. One round, so that the cost stays bounded.

## ADR-073: Paint from the fine model, ship the light one

Status: accepted. Shadows, lines and colours are painted while the model is fine; then triangles go where
nobody misses them, and the paint stays because the texture is shared. The reduction keeps borders,
sharp edges and the seams of the texture, takes a share per part and runs with the painting unless told
not to; faces hidden inside other parts go with `drop_hidden`. The limit is the look: each library model was compared side by side with its
fine version. Rejected: Maya's own `polyReduce`, whose result cannot be checked here, and a fixed number for
every model, because a ram's horns and a flat blade need different shares.

## ADR-074: A cutscene is one file that a page and Roblox play alike

Status: accepted. A scene names its actors, the clips they play and when, their places and faces, the shots
(what the camera follows, from where, how the lens and height change) and the cues for effects and sound.
`df.scene` plays it on the preview page, `Director.luau` in the game with bars, a skip button and the
camera given back. So a film is judged and corrected in seconds, and what was judged is what plays.
Rejected: a cutscene as Luau code, which nobody can watch before it is in Studio.

## ADR-075: Some effects are drawn, not simulated

Status: accepted. Particles and moving noise looked like a game engine's default, above all an aura. An
aura in an anime is a drawing that changes twelve times a second. `drawn.js` draws flames and blade
bands as flat shapes with a hard rim, in sheets of sixteen pictures; the preview and Roblox (flipbook
particles, or pictures on a mesh) show the same sheet.

## ADR-076: Sounds are recordings, chosen by name and set by their loudest moment

Status: accepted. Synthesised effects sounded like synthesised effects, whatever the settings. The program now
carries recordings and music that are CC0 or in the public domain (about 16 MB; every source with its page and
licence in `sources.json`, checked on the day it was taken). Only such licences are allowed in: a user can
publish a game or a video without naming anyone and without a licence question.

Claude cannot hear. So each recording comes with what a listener would know: what it is, how long, how loud and
where its loudest moment lies (`hit`), and each piece of music with tempo, bars and the level of every bar.
`df.sound.cues` puts the loudest moments on the seconds of the picture, `until` cuts a sound for the silence
before a blow, `duck` lowers the music under it. The result is judged by measurement (level before, at and after
the blow; loudness; peaks), and by the user's ears.

Rejected: services that make sounds with a model or need an account, and libraries that ask for a credit in every
work made with them.

## ADR-077: One kit for interfaces, nine themes, drawn in a page first

Status: accepted. A style is data (colours, corners, fonts, outlines, how things move, which sounds), the
components are one module. A new style is a new table, and an interface can change its style without new code. The
page shows a style complete with its drawings before anything goes into Roblox. Shapes Roblox does not have
(leaning, torn, pixel) are pictures the user uploads; without them the kit draws plain rectangles in the same
colours, so that a game never breaks for want of a picture.

## ADR-078: The end of a turn at the limit is not the end of the work

Status: accepted. At the usage limit Claude Code lets the model finish its sentence and ends the run as a success.
DevFlow took that for finished work. The limit events of the run now decide, not its ending: a run whose window
was used up waits for the reset and goes on in the same session, whatever its last words were.

## ADR-079: The applications are tried before the work starts

Status: accepted. An approved connection says nothing about today. What a request cannot do without (Maya for models,
an open place for worlds, effects and interfaces) is called once before Claude starts. When it does not answer, the
work waits and asks; it goes on by itself as soon as the application is back, or without it when the user says so,
and then the model is told not to replace it with something else. A program that never answers holds the start for a
minute at most. The same question comes when the application goes away in the middle.

## ADR-080: Models enter the place as assets, never as text

Status: accepted. A mesh written into a ModuleScript is unreadable, has no texture and is rebuilt in every
game. `studio_import_model` reads the OBJ that Maya saved, builds an EditableMesh in the open place, stores it with
`AssetService:CreatePlatformContentAsync` for the owner of the game and builds MeshParts from the stored assets, with
SurfaceAppearance, joints or bones. Objects that cannot move by themselves become one part for each material. What
was stored once is found again by its content; what has been deleted on Roblox since is stored again.
Consequence: the place must be published once, because assets need an owner. Rejected: Open Cloud with an API key,
which would ask the user for a secret, and files the user has to import by hand.

## ADR-081: Studs are Roblox's own

Status: accepted. Round studs with a rim are another company's bricks. On blocks the engine draws its own
(`SurfaceType.Studs`); on meshes and interfaces one small picture of the same square studs is repeated at the same
size in the world. The studs come from one library item, so that nothing draws its own.

## ADR-082: A world has a style and a place, and they are chosen apart

Status: accepted. The first worlds were presets: one scene each. A style is now a table (forms, proportions,
materials, edges, colours, light, what lies on the ground) that any place can wear: a town, a mine, an arena, a lobby.
A place is a plan of layers with a list of what makes it lived in. So the user names a style and gets their own map.

## ADR-083: The user's picture is the measure

Status: accepted. A picture attached to a request was shown to the lead only; helpers built from a sentence about it,
and the critic judged without it. The paths of the user's pictures and the chosen style now go with every
piece that is handed on, the lead builds the first piece of each kind itself, and the critic compares side by side.

## ADR-084: A game is finished when it has been played

Status: accepted. `studio_check` looks at the running game for what gives unfinished work away: parts left in the air,
meshes without a texture, maps with bare ground, letters in place of icons, pictures that are not there, text that is
cut off. It finds faults, not ugliness; pictures from the player's height remain Claude's own duty.

## ADR-085: DevFlow keeps the programs within reach, a task only uses them

Status: accepted. Studio connects itself to the one StudioMCP that holds a port of the computer, by looking every few
seconds. A copy that starts with a task is met by nobody in its first seconds, and one that outlives a Studio may never
notice the next. So a keeper in the DevFlow server holds one copy while Studio runs, restarts it with growing pauses
when Studio does not come, and ends only copies whose starter is gone, never another program's. The task itself talks to
Studio through a small server of DevFlow's that reconnects, repeats reads and never repeats a change. DevFlow reads no
access token and changes no security setting of Studio. Maya is the reverse: it opens its own port, so DevFlow's
lines in `userSetup.py` hold it open. That is switched on once the user has connected Maya; a "no" is remembered.

## ADR-086: A document is one page and one step

Status: accepted. A game design document was built with 106 tool calls: pictures drawn one by one, sheets turned into
pictures to look at, two helpers and a critic. What could be checked by a program was checked by looking. `media_render`
now prints a PDF with a layout DevFlow brings, measures every sheet and returns one small overview. A request that only
writes gets no helpers, critic, picture guide, Studio or Maya, and the repertoire's pictures stand in for drawn ones.
Asking for illustrations brings the old way back.

## ADR-087: The model is advised by code from a judged difficulty

Status: accepted. The call that sorts a request also judges how hard it is, in five steps with a reason. A table in code
(`orchestrator/advice.py`) turns that into model and effort, so the rule can be read and tested. The user is asked in the
conversation, at the same time as about skills, and no answer means their own choice. Hard work never gets a weaker model
than Opus. Rejected: a call of its own for the advice (costs what it saves), and switching without asking by default.

## ADR-088: Holes in Luau are looked for by a program

Status: accepted. Instructions alone do not show whether they were followed, and a second model reading everything costs
tokens each time. `orchestrator/luau_guard.py` reads only scripts written during the task and reports only patterns that are
almost always wrong, so that a report is worth a round of work. Findings join the unfinished points, at most two rounds;
what stays open is a warning in the answer. The judgement of a check's strength stays with the writer and the critic.

## ADR-089: Light is a kind of style of its own

Status: accepted. A mood fits many looks and a look many moods, so light is not part of a world's style: `light` is a kind
beside `world`, one request can name both, and WorldKit keeps a neutral light for each look. The moods are data in one Luau
module of the library (LightKit), and a test holds the numbers in the catalogue to it. Changes in play belong to the client:
the server names the mood, it never sends values. Every picture shows the same street, so that the light is what differs.

## ADR-090: The phone gets steps in batches, only while it looks

Status: accepted. The relay allows about 250 messages a day, so events are not streamed one by one. The phone opens the details
of a task (`work`), the PC sends the steps since the last one together, slower the less is left of the day, and stops when the
page is closed. Steps carry kinds and values, the words are the phone's, so its language holds and an old app ignores
new kinds. Rejected: polling by the phone (each question and answer costs messages too) and a server of our own.

## ADR-091: Maya says which port it opened

Status: accepted. A port that the user types can be wrong, and a fixed one can be taken: 1.3.1 failed for both reasons on a
real computer. The lines in `userSetup.py` try ten ports, never those of Maya's own MCP server, and write the one they got to
`devflow-ports/<process id>` in Maya's folder. DevFlow believes only files whose process is a running Maya, the last started
first, and falls back to the configured port for a Maya that still has older lines. Being connected means that a script
ran, not that a port is open. Rejected: scanning ports (it sends code to programs that are not Maya).

## ADR-092: The context grows only for the task that needs it

Status: accepted. DevFlow has long sessions summarized at 100,000 tokens, because every request carries the whole conversation. With
real Claude Code that summary comes near 72,000 tokens, so two large answers after it can fill the context again, and after three
such rounds Claude Code ends the run (`terminal_reason: rapid_refill_breaker`). The runner then resumes the session with 100,000
tokens more, at most five times. The number is an event of the task (`context.more_room`): it holds for every later run of the
task, also after a restart of DevFlow, and ends with it. Rejected: a larger size for all work (each request costs more) and a new
session (it loses what was done).
