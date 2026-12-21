# Implementation status

Updated 2026-12-21 (after workflow change proposals), version 0.1.0, branch `claude/festive-bohr-5x42ss`.
Status values: **done** (implemented and tested), **partial** (the named part is
implemented and tested, the rest is not), **not started**. Nothing listed as done
relies on simulated behaviour; where a test uses a double (the fake `claude`
executable, a local HTTP server) that is stated.

## Verification

| Check | Result |
|---|---|
| `pytest -q` | 529 passed, 7 skipped (4 live tests, opt-in; the real StyLua/selene, Rojo and Lune tests when those tools are not on PATH; with them on PATH all three pass) |
| `DEVFLOW_LIVE_CLAUDE=1 pytest tests/live` | 2 passed against Claude Code 2.1.353 (real CLI, `haiku`, effort `low`); the workflow test (3rd) passed in a separate run: one real runtime step wrote `ok.txt`, DevFlow's own check verified its content, task completed; the research test (4th) passed in its own run: one real call used WebSearch and WebFetch, DevFlow recorded the fetched python.org page as fetched (HTTP 200) and kept the cited bundle |
| `ruff check src tests`, `ruff format` | clean |
| `mypy src` (strict) | no issues in 105 source files |
| Live MCP policy | real CLI: a plain `claude -p` started a project `.mcp.json` server unasked; with `--strict-mcp-config --mcp-config` only the passed server loaded; a `devflow run` in a project with one approved and one unapproved server loaded only the approved one (`source: dynamic`) |
| Live interpretation | `devflow task interpret --model haiku --effort low` on the real CLI: brief schema accepted with `--tools Read,Glob,Grep`, brief parsed with no warnings, defaults assumed instead of questions asked |
| Real Luau tools | StyLua 2.7.0, selene 0.33.0, Rojo 7.8.1 and Lune 0.11.2 built with `cargo install` (test-only, not DevFlow dependencies). Lune: `lune run test` resolved the project folder, then `lune/`, then `.lune/` as documented; it also matched `test/init.luau`, passed over a folder without an init file, and refused a name with two matches in one folder (exit 1); the suggested `tests` check ran a `.lune/test.luau` that requires project code through DevFlow's check runner, passed, and failed with exit 1 once `Math.add` was broken (`test_inspection.py`, runs when `lune` is on PATH); `project inspect` printed the suggestion and `set-check` stored it. Rojo: the suggested `rojo build <project> --output {tmp}/build.rbxl` check ran through DevFlow's check runner, wrote only into the per-run folder (nothing in the project) and passed; a malformed `.model.json` failed it with exit 1 (`test_inspection.py`, runs when `rojo` is on PATH). StyLua and selene: `project inspect` found both with their versions next to the project's pins; the suggested `stylua --check` passed on clean files and exited 1 on a formatting diff; selene exited 1 on an undefined global (`std = "lua51"`; `std = "roblox"` could not download Roblox's API dump here). The Projects view showed the profile and Inspect re-read it, no console errors |
| Live Luau task | three `devflow run` tasks on the real CLI (`haiku`, `low`) in a Rojo test repository with StyLua 2.7.0 and selene 0.33.0 set as named checks (selene with a small custom standard library: `base: lua51`, `lua_versions: luau`, a few Roblox globals). 1: added a typed `Shared.clamp` and its use, matching the 4-space style; the model also tried to run the linters through Bash, the policy blocked it and the task paused; deny and `task resume` finished it and both DevFlow checks passed. `task changes` listed the two files, `task revert` refused while one had a later edit, then restored both (work tree clean). 2 (after the prompt said not to run DevFlow's checks): one call, no attempt to run them, both checks passed. 3: the committed client script had an undefined global; selene failed, the fix round in the same session removed the line, the re-run passed, and `task changes` showed both the requested function and the fix |
| Live attachments | `devflow serve` + Playwright with the real CLI (`haiku`, `low`): a 64x64 red PNG attached with the composer's Attach button was uploaded, shown as a thumbnail on the message (desktop and 390 px), and the reply was "Red"; the event log shows one Read of the file in the DevFlow home's attachments folder, no console errors. Before building it, two direct `claude -p` calls showed the same Read denied without `--add-dir` and allowed with it |
| Live capability needs | `devflow task interpret` on the real CLI (`haiku`, `low`) in a Rojo test project, request "build the place file with Rojo, then open it in Roblox Studio and check that the spawn point works": the brief listed `rojo` (program, found on PATH: available) and Roblox Studio (application: not checked, no approved MCP server); both shown under the plan, recorded as `capability.needs` |
| Markdown messages | `devflow serve` + Playwright (Chromium) on a stored reply with a heading, bold, a bullet and a numbered list, inline code, a pipe table, a `luau` code block, a quote, an https link, a `javascript:` link, a raw `<img onerror>` and a `<script>`: each block rendered as its element at 1200 px and 390 px; the https link became a link (`noopener noreferrer`), the `javascript:` one and both tags stayed text (no `img` or `script` element, the handler never ran), no console errors. `test_web_static.py` fails if a script uses `innerHTML` or similar |
| Browser notifications | `devflow serve` + Playwright (Chromium) with `Notification` replaced by a recorder: after Notify was pressed, a task failed and an approval was requested from another process; the page created "DevFlow: Task failed" (body "Build the lobby: failed: rojo build failed: missing Packages") and "DevFlow: Approval needed" at 1200 px and 390 px, the choice was kept in localStorage, no console errors. With the real API and the permission granted by Playwright, no errors either; whether headless Chromium displayed them was not observable |
| Run slots in the web UI | `devflow serve` + Playwright (Chromium) with one task holding a slot in a work tree and a second waiting for it (both from another process): the composer showed "Running 1 of 2: Add a coin pickup to the lobby in obby; 1 waiting to start" at 1200 px and 390 px, no console errors |
| Composer MCP choice | `devflow serve` + Playwright (Chromium), runtime = the fake CLI: with a project that has two approved servers the composer showed "approved MCP servers / no MCP servers / only files / only search"; sending with "only search" passed only `search` in the run's MCP config; no console errors |
| Live research | `devflow research ask` on the real CLI (`haiku`, `low`, from a minimal environment): one WebSearch and one WebFetch, 2 sources cited, the fetched sqlite.org page marked fetched, the cited but unfetched release-log page marked not fetched and listed as unverified, task completed. The research events were not checked in a browser |
| Live stepwise plan | `devflow run --plan --stepwise` on the real CLI (`haiku`, `low`): the brief had 2 subtasks, the generated plan ran them as 2 runtime steps in one session (same session id); the first step paused on a Bash call the policy blocked, deny then `task resume` continued in the same session, both files had the exact content, task completed. This run found that `--cwd` was not used for the interpretation call (fixed, `test_plan_stepwise.py`) |
| Manual browser check | `devflow serve` + Playwright: a chat message on `haiku`/`low` ran the real CLI, created the requested file in the project folder, reply and metadata shown; desktop and 390 px mobile layouts checked. Follow-up queue checked the same way with the fake CLI: queued badge and Remove shown, second request ran after the first completed, no console errors. Plan first checked the same way: question shown, label "Waiting for your answer", the reply ran the same task to completion, no console errors. Projects view: Scan listed both MCP servers with command, package and env/header names, Approve enabled one, no console errors. Workflow turn (fake CLI, real check command): the selector listed the runnable workflow and greyed out the Roblox example, a missing input was refused (422), the gate paused the turn with its question, Approve then Resume task in the Approvals view ran the build and the check, and the reply listed each step; the only console error was the intended 422. Plan review and step by step (fake CLI): both boxes disabled until Plan first is ticked, the review message listed the generated steps and the review question with "Waiting for your answer", "go ahead" ran the three steps and the reply listed them, no console errors. Changes (fake CLI writing two files in a git project): the Changes button listed "modified: existing.txt" and "added: ok.txt" with the diff stat, Revert asked for confirmation, put both files back and the box showed "(reverted since)", no console errors |

Live CLI behaviour recorded (sanitized) in `tests/fixtures/claude_cli/`: structured
output, permission denial, resume with an allow rule, invalid model, and the exact
command DevFlow builds. The routine trigger was tested only against a local server
implementing the documented contract; it was not fired against Anthropic. Result
collection was tested against real git repositories (a bare remote, a checkout, and
a clone that pushes the result branch), not against a real cloud session.

## Foundation (spec 11, 14.1)

| Area | Status | Evidence |
|---|---|---|
| src layout, `pyproject.toml`, CLI entry point | done | `tests/integration/test_cli_foundation.py` |
| Configuration (TOML + `DEVFLOW_*`, secret references, data dir per OS) | done | `tests/unit/test_settings.py` |
| Logging (JSON lines file, console) and redaction | done | `tests/unit/test_redaction.py` |
| Typed domain models, workflow schema with DAG validation | done | `tests/unit/test_workflow.py` |
| SQLite storage with migrations (v1 core, v2 chat and experience) | done | `tests/unit/test_storage.py`, `test_conversations_repo.py` |

## Orchestrator (5.1)

| ID | Status | Notes |
|---|---|---|
| ORC-001 | done | `devflow task submit`, `devflow run`, chat messages |
| ORC-002 | done | all 100 state pairs tested (`test_lifecycle.py`) |
| ORC-003 | partial | context, runtime execution, validation, learning, cleanup are coordinated; research, planning and tool steps are not implemented |
| ORC-004 | done | leases and startup recovery mark interrupted tasks; `task resume` continues the same Claude session (or restarts the request if the session never started) and refuses while the old process is alive (`test_interrupted_resume.py`). Dispatched cloud tasks survive restarts and complete through `task collect` (`test_collector.py`) |
| ORC-005 | done | every runtime event (tool calls, results, denials, errors) and decision is in the redacted event log |
| ORC-006 | partial | runtime tool permissions become approvals before they run; DevFlow itself performs no other sensitive actions yet |
| ORC-007 | partial | bounded parallel execution: a run takes a slot on its task row once it holds the lease, and waits (cancellable, up to `[execution] wait_seconds`) while another running task holds the same work tree (its git work tree, else the folder) or while `max_parallel` tasks run (default 2, 0: no limit); the check and the claim are one IMMEDIATE transaction, so separate processes take turns; the slot goes with the lease, so a crashed run frees it. A task that cannot start in time fails, one cancelled while waiting is cancelled; `task.waiting` and `task.slot_taken` events, and `devflow run` prints why it waits. `devflow status`, `/api/status` (`execution`) and a line under the web composer list the running tasks of every process with their work tree, and the waiting ones with what they wait for (`test_run_slots.py`, including two real `devflow run` processes in one git work tree with the fake CLI). Dependencies between separate tasks are not supported (subtasks of a generated plan run in dependency order inside one workflow) |
| ORC-008 | done | cancel (SIGINT, kill fallback), cleanup reports |
| ORC-009 | partial | a fix round that leaves the same checks failing with the same output (exit code and output, durations and memory addresses blanked) stops the refinement instead of using the remaining rounds, with the reason in the step detail; works after a resume, from the stored check results (`test_workflow_runner.py::test_refinement_stops_early_when_the_failure_does_not_change`). Change of strategy: a refinement step can name an `escalate` model and/or effort (generated plans take `[planning] escalate_model`/`escalate_effort`, off by default); after a round that changes nothing, one more round runs with it in the same session (`--resume` with the other `--model`/`--effort`), and if that also changes nothing the loop stops; an escalation the runtime refuses is reported before the workflow runs (`test_workflow_runner.py::test_an_unchanged_failure_escalates_once_then_stops` and the three after it). Live: `claude -p --resume <id> --model sonnet` on 2.1.353 continued a haiku session (same session id, the earlier turn remembered, `init.model` sonnet); a full escalated workflow was not run live. No research step or other workflow is tried |

## Conversation and session manager (5.1A) and Unified Chat (4.3)

| ID | Status | Notes |
|---|---|---|
| CONV-001 | done | messages stored independently of runtime transcripts |
| CONV-002 | done | `execution_sessions` with checked lifecycle states |
| CONV-003 | done | model/effort validated before a run (`test_claude_cli_adapter.py`) |
| CONV-004 | done | CLI live printer; web server-sent events |
| CONV-005 | done | learning runs before cleanup (`test_chat_service.py`) |
| CONV-006 | done | cleanup stores an exact report; conversation survives cleanup |
| CONV-007 | partial | event stream replay (`after`, `Last-Event-ID`), startup recovery, resume after restart; re-attaching to the output of a run that outlived DevFlow is not possible |
| CONV-008 | partial | `[retention] runtime_events_days` and `attachments_days` (unset: keep): `devflow retention prune [--dry-run]`, also run when `devflow serve` starts, removes the raw runtime output events (text, tool calls, tool results, API retries) of finished tasks older than the policy, and attachment files (the row stays with the removal date, migration 0012; the prompt and the web view say it was removed); failed and cancelled tasks keep theirs at least `failed_task_recovery_days`; tasks, decisions, outcomes, messages, workflow steps, token counts and knowledge are never removed; each prune is a `retention.pruned` event (`test_retention.py`, `test_web.py`). Claude Code's own transcripts stay under Claude Code's settings |
| CHAT-001 | done | web chat and `devflow chat` with history, status, cancel, results |
| CHAT-002 | done | project selection; plain-language requests |
| CHAT-003 | partial | model and effort selection; options come from the documented alias/effort table, not from the account (Claude Code has no command to list entitled models) |
| CHAT-004 | done | runtime, model, effort and warnings shown before a run; reported model after; plan usage as Claude Code last reported it (each window's utilization and reset time, with the time of the reading; a window whose reset time has passed shows as reset since) in `devflow status`, `/api/status` and above the chat composer, updated when a run reports it (`test_plan_usage.py`; browser check at desktop and 390 px, no console errors). DevFlow cannot ask for usage between runs |
| CHAT-005 | done | project instructions, validated lessons, compacted history (`test_context_builder.py`) |
| CHAT-006 | done | unmodified `claude` CLI signed in by the user |
| CHAT-007 | done | tool activity, approvals, final reply |
| CHAT-008 | partial | follow-ups queue as new tasks and run in order after the active task completes (`test_chat_queue.py`); a message sent while a task waits for answers is routed to that task (`test_chat_plan.py`); routing a follow-up into a running Claude turn is not implemented (no documented way in print mode) |
| CHAT-009 | partial | many conversations per project; keyword search over messages and over finished tasks' title, request and result summary (migration 0013 indexes existing outcomes; `chat search`, `/api/search/tasks`); a task's thread (`chat show --task`: its request, questions, answers and result) (`test_task_search.py`, `test_web.py`). Web UI: a sidebar search over tasks and messages; a result opens its conversation, a task result on that task's thread; "Thread" on a request shows only that task's messages, "Show all" goes back (checked in Chromium at 1200 px and 390 px against the fake CLI, no console errors) |
| CHAT-010 | partial | files attached to a message (`chat send --attach`, the composer's Attach button or a pasted image) are copied into the DevFlow home (migration 0011, outside the project folder), bound to the message and its task, named with their absolute paths in the prompt, and their folders passed with `--add-dir` to every call of that task (start, approval resume, interrupted resume, interpretation, workflow steps and fix rounds); the cloud routine refuses them; the web view shows images inline and other files as downloads (`test_attachments.py`, `test_attachment_names.py`, `test_web.py`). Live: see the attachments row above. Later tasks do not get earlier attachments; no audio or video |

## Context, experience, models

| ID | Status | Notes |
|---|---|---|
| CTX-001 | partial | project and task scope; no domain/global context store beyond experience records |
| CTX-002 | partial | FTS keyword retrieval of validated lessons and of earlier research bundles of the same project (never other projects', never the task's own, which its prompt already has) (`test_context_research.py`) |
| CTX-003 | done | deterministic compaction from task outcomes |
| CTX-004 | done | a per-project file index (migration 0010): path, size, modification time, language (Rojo project/model/meta files by name) and the names each Luau, Lua, Python, JavaScript or TypeScript file defines, read with regular expressions; listed with `git ls-files` (ignored files out) or a bounded walk, skipping installed packages and build folders; refreshed incrementally (only files whose size or mtime changed are read) before each context build, and with `devflow project files [--query]`. Up to `[context] max_file_items` (8) files matching the request by path words or names go into the context, below earlier work and above earlier research (`test_file_index.py`, `test_file_index_parse.py`). Measured on this repository: 186 files indexed in about 0.25 s, a no-change refresh about the same |
| CTX-005 | partial | provenance and timestamps on experience records; earlier research is shown with its date and the URLs fetched then |
| CTX-006 | partial | keyword only, no semantic retrieval |
| CTX-007 | partial | precedence order applied: once a section is trimmed to fit the budget, every lower-precedence section is left out, and a long line is clipped rather than dropped; no conflict detection |
| CTX-008 | partial | character budget, not per-model tokens |
| CTX-009 | partial | context section stats stored per task; usefulness not tracked |
| EXP-002, EXP-003 | done | candidates from outcomes, project scope by default, explicit global promotion |
| EXP-001 | partial | inputs, outputs, validation and failures recorded per task, the workflow and version of a workflow run, the Claude Code version and reported model of each session, and the version of each check's program when it is one DevFlow knows to ask (`--version` of the Roblox tools inspection reports and of python, git, node, npm, cargo, ruff, mypy, pytest; never a project's own script), once per run, with the check's result, its `workflow.step` event and its line in the outcome (`test_tool_versions.py`). Tool versions of anything the runtime itself runs are not recorded |
| EXP-005 | partial | every DevFlow check run is recorded with its command, exit code and the line naming the failure; when the same check fails with the same key (linter rule id, else the line with paths, quoted names and numbers blanked) in 2 or more of a project's tasks, one candidate (`failure_pattern`) cites each task and says in how many a fix round corrected it. A later task extends it (rewritten while under review; a validated one only gains evidence; a rejected one is not proposed again). Once validated it is listed next to those checks in workflow prompts and kept out of the general knowledge section (`test_failure_patterns.py`, `test_failure_key.py`). Patterns are not yet drawn from runtime-side failures, and the correction is counted, not described |
| EXP-008, EXP-009 | partial | invalidation with reason; confidence per record; a failure pattern's confidence grows with the number of tasks it was seen in (0.6 at 2, capped at 0.9) |
| EXP-004 | partial | the successful and unsuccessful runs of a workflow are read back per version from what each run already stores (its `workflow.started` and `workflow.step` events and checkpoints): outcome, the checks that failed on their first run, which a fix round then fixed, which stayed failing or could not run, and fix rounds; `devflow workflow runs ID [--version] [--project] [--json]`, `GET /api/workflows/{id}/runs` (`test_workflow_history.py`). Only registered workflows gather several runs (a generated plan runs once); the patterns feed the proposals of EXP-006 |
| EXP-006 | partial | `devflow workflow propose ID [--version] [--project] [--min-runs N] [--output FILE \| --register] [--json]` and `GET /api/workflows/{id}/proposals` read the finished runs of one version. When a check failed on its first run in at least half of them (and in at least `--min-runs`, default 2), the next version adds one sentence to the prompt of the runtime step before it: the check, how often it failed first, and the failure line seen most often; nothing else in the definition changes. A check still failing after the fix rounds, or one whose program was missing, becomes a note for a person, with no change. Nothing is applied unless the user writes the file and registers it or passes `--register` (stored as a candidate with the runs it rests on in its provenance); a proposal already registered is not offered again (`test_workflow_proposals.py`: the run after registering gets the sentence in its prompt). Only this one kind of change is proposed |
| EXP-007, EXP-010 | not started | no benchmarks of a proposed version against the previous one, no knowledge packs |
| MOD-001 | done | `RuntimeAdapter` interface with two adapters |
| MOD-002 | partial | runtime capability flags; modalities of the Claude runtimes from the models overview (image input; no audio or video input, no image or audio output) and whether the runtime's tools run on the DevFlow host; no context size or availability metadata |
| MOD-005 | done | model requested and reported, effort requested, turns, duration, errors; token counts per model (input, output, cache read, cache creation) from Claude Code's `modelUsage` on every `runtime.result` event, summed over all of a task's calls into the outcome and shown by `task show` (`test_tokens.py`). The applied effort is not reported by the runtime (listed as unverified); cost estimates are not stored |
| MOD-003 | partial | `[[routing.rules]]` pick model and effort from the brief's domain and complexity; the user's explicit choice wins; options the runtime rejects are not applied; each decision recorded as `task.routed` (`test_routing.py`, `test_chat_plan.py`). Cost, latency and quality are not inputs yet, and whole tasks are routed, not subtasks |
| MOD-006 | done | default model/effort per runtime, interpretation model/effort, routing rules, all in config.toml |
| MOD-008 | done | runtime claims kept apart from DevFlow-verified checks |
| MOD-007 | partial | `[claude_cli] fallback_models` passes `--fallback-model` (in order, without the main model) when the CLI's help lists it; a run reported only under a fallback model is "ran as fallback" (unverified), not a failed model check; an older CLI gets a warning and runs without one (`test_fallback_models.py`, fake CLI). Live: a `devflow run` (`haiku`, `low`) with `fallback_models = ["sonnet"]` on Claude Code 2.1.353 passed `--fallback-model sonnet` and completed on haiku, so the CLI accepts the flag in headless stream-json mode; the switch itself was not triggered (an overloaded model cannot be produced on purpose). No fallback across runtimes |
| MOD-009 | partial | a modality the brief needs that the runtime's models lack is reported as missing in the plan and in the run prompt; the task is not rerouted (both runtimes use the same Claude models) |
| other MOD | not started | |
| WFE-003 | done | versioned workflow definitions, validation, registration |
| WFE-005 | partial | `devflow workflow run` executes `runtime_execution` (a runtime call; later steps continue the same session), `deterministic_validation` (an argv command DevFlow runs itself, no shell; exit 0 passes), `conditional_refinement` (continues the session with the failed output, re-runs the failed checks, bounded by `max_refinement_cycles`; its condition names one check with `step` or several with `steps`, any of them failing), `human_approval` (pauses on a `workflow_gate` approval, `workflow resume` continues), and `context`/`learning`/`cleanup`. Also from the chat: `chat send --workflow ID [--input k=v]` and the web composer's workflow selector; the workflow is checked before the message is written, its version is pinned for queued turns, the first runtime call gets the conversation's context, an answer to plan-first questions continues on the same workflow, and the reply lists each step (`test_chat_workflows.py`, `test_web.py`). Each step is checkpointed (`wf.<id>` in `task_steps`), so a paused or interrupted run continues after its last finished step. `research` runs one research call (planning -> researching -> planning before any runtime step) and its bundle goes into the next runtime call's prompt, also when that call continues the session. Any other step type and any `integration` is refused before a task is created (`test_workflow_runner.py`, `test_cli_workflows.py`, live test) |
| WFE-006 | partial | per-step `success_criteria` go into the runtime prompt; a check's command, exit code and output tail are recorded and become DevFlow-verified lines in the outcome, apart from runtime claims; `outputs` are not checked |
| WFE-001 | partial | with "plan first" and step by step, a brief with 2 to 12 subtasks becomes a workflow built by code (`plan.<task id>`, registered with provenance `brief`): one runtime step per subtask in dependency order, the subtask's acceptance criteria as its success criteria, one continued session, checkpoints and resume as for any workflow (`test_planner.py`, `test_plan_stepwise.py`, live). When the project has a check command, the plan ends with that check and a bounded fix step, also for requests that are not split (one runtime step); no research or gates are added |
| WFE-008 | partial | a check whose program is missing on the host (not on PATH, or a relative path not in the project folder) is skipped, listed as not verified, not retried and not sent to a fix round, so the task completes with partial validation; the runtime's prompt lists such checks apart (`test_workflow_runner.py::test_a_check_whose_program_is_missing_is_unverified_not_fixed`). A failed runtime step or an unavailable runtime does not change the workflow yet |
| WFE-002 | partial | selected from configuration and the brief, by code: model and effort by `[[routing.rules]]` on the brief's domain and complexity (MOD-003), the project's named checks as the validation steps of generated plans (M7c/M8b), and with `mcp_activation = "needed"` only the approved MCP servers the brief needs (SKL-006). Skills are not chosen (Claude Code loads them), and nothing is selected by learned results |
| WFE-007 | partial | tasks in different work trees run at the same time and tasks in one work tree wait for each other (ORC-007); the steps of one workflow still run one at a time |
| WFE-004, WFE-009..011 | not started | no reuse of validated workflow components, no planned-versus-actual cost comparison, no improvement proposals; every registered version is kept and `workflow run --version N` runs an earlier one, but nothing marks a version as validated or rolls back to it |

## Intent interpreter (5.2)

One read-only runtime call (`--tools Read,Glob,Grep`) with a JSON schema returns the
brief; DevFlow checks its shape, redacts it, and stores it on the task. The model
does the understanding, so the quality of a brief is not something DevFlow verifies.

| ID | Status | Notes |
|---|---|---|
| INT-001 | done | domain, intended output, style, constraints, likely tools (`test_interpreter.py`, live run) |
| INT-002 | done | `explicit_requirements` and `inferred_assumptions` kept apart and shown apart |
| INT-003 | done | blocking questions pause the task; the next chat message (or `task answer`) is the answer (`test_chat_plan.py`, `test_cli_plan.py`). Plan review (`--review`, the composer's "Review plan") uses the same pause: a plain approval runs the plan; any other answer revises the brief with one read-only call and shows the revised plan again, at most `[planning] max_revisions` (3) times; answered questions are reviewed before running (`test_plan_review.py`, `test_plan_stepwise.py`) |
| INT-004 | partial | the interpreter is told to put questions documentation can answer in `research_questions` (at most 3) and keep `blocking_questions` for what only the user knows; with "plan first", DevFlow researches those questions before asking or running (`run --plan`, chat, `test_research.py`, `test_cli_research.py`). Whether the model sorts a question correctly is not checked |
| INT-005 | done | subtasks with keys and acceptance criteria; bad keys dropped with warnings |
| INT-006 | partial | dependencies by key between subtasks; with step by step each subtask runs as its own step after the ones it depends on. Art, code, UI and other kinds of work are not told apart |
| INT-007 | done | brief and acceptance criteria added to the run prompt; criteria listed as unverified in the outcome |
| INT-008 | partial | the instructions ask the model to keep the user's terms; not checked by DevFlow |

## Research engine (5.3)

One read-only runtime call (`--tools WebSearch,WebFetch,Read,Glob,Grep`, web tools
pre-allowed) with a JSON schema returns a summary, findings and sources. DevFlow
does not take the runtime's word for what it read: it watches the WebFetch results
in the event stream and marks a cited source "fetched" only if that URL came back
with HTTP 200-399 in the same run. Bundles and sources are stored
(`research_bundles`, `research_sources`) and given to later runtime calls as an
untrusted, capped context section.

| ID | Status | Notes |
|---|---|---|
| RES-001 | done | `devflow research ask`, plan-first research questions, and the workflow `research` step search without user-given references (`test_research.py`, live) |
| RES-002 | partial | the instructions ask for official documentation first and each source carries `official_docs`/`third_party`/`other`; the label is the model's, not checked against the domain |
| RES-003 | done | URL, title, retrieval time (only when DevFlow saw the fetch), excerpt or summary, HTTP status, and whether the URL appeared in search results (`test_research_bundle.py`) |
| RES-004 | partial | findings carry `documented`/`third_party_claim`/`hypothesis` and the indexes of their sources; DevFlow adds `backed_by_fetch` and warns on a "documented" finding without a fetched source. Whether a fetched page actually states the finding is not checked |
| RES-005 | partial | `version_notes` are asked for, stored and passed on; no version is checked against the project |
| RES-009 | partial | at most 10 sources, 20 findings and short excerpts are kept; the context section is capped at 6,000 characters; later requests get at most `[context] max_research_items` (2) matching earlier bundles, trimmed first |
| RES-006, RES-007, RES-010 | not started | no visual/audio references, source ranking or scheduled research |
| RES-008 | partial | earlier research older than `[context] research_stale_days` (30) is marked STALE in the context, with its age, so the runtime re-checks it; nothing re-fetches sources on its own |

## Quality engine (5.9)

| ID | Status | Notes |
|---|---|---|
| QLT-001 | partial | acceptance criteria come from the brief before execution and go into the prompt; DevFlow checks them only through a project check or a registered workflow's checks |
| QLT-002 | done | a project check (`devflow project set-check`) or a workflow check runs as an argv command DevFlow starts itself, after the work and before any further model call; a failure drives a bounded fix in the same session (`test_project_check.py`, `test_workflow_runner.py`) |
| QLT-004 | partial | each check's command, exit code, duration and redacted output tail are stored with the step and listed in the outcome; a failure's summary shows the first line that names an error (selene's `error[...]`, pytest's `FAILED`, StyLua's `Diff in`), else the last line (`test_telling_line.py`) |
| QLT-008 | partial | fix rounds are capped (`[planning] fix_cycles`, workflow `max_refinement_cycles`), as are runtime calls and duration; a round that changes nothing in the failure ends the loop (ORC-009). In a git work tree a fix round may change only the files the task changed before the fix rounds, plus new files (`[planning] fix_scope`, default `task_files`, or `fix_scope` on the refinement step; `any` lifts it): the prompt lists them, and a round that changes another existing file stops the refinement as failed with a `workflow.fix_out_of_scope` event and the files named; nothing is reverted (`test_fix_scope.py`). Not run live |
| QLT-009 | done | outcomes list unverified criteria and runtime claims apart from DevFlow-verified checks |
| QLT-003, QLT-005..007, QLT-010 | not started | no visual or creative evaluation, defect ranking, multimodal checks or benchmarks |

## Programming module, Roblox and Luau first (6.4, Phase 5)

| Item | Status | Notes |
|---|---|---|
| Repository inspection | partial | `devflow project inspect` (also on `project add --path`, and the Projects view's Inspect button) reads the project's files: Rojo `*.project.json` tree (`$path` -> instance), `globIgnorePaths`, Rokit/Aftman/Foreman tool pins, Wally packages and realm, StyLua and selene config, `.luaurc` languageMode, Luau file counts and `--!strict` headers (Packages folders skipped), `*.spec.luau` tests, the project's Lune test script (`test`/`tests`/`spec`/`specs` where `lune run` finds it); plus git and common manifests. Formats checked against each tool's documentation (`test_inspection.py`) |
| Luau conventions in context | done | the facts and the tools found go into every run's context in the project, right after the project's own instructions (`test_inspection.py`) |
| Tools on the host | done | `stylua`, `selene`, `rojo`, `wally`, `lune`, `luau-lsp` and pinned tools are looked up on PATH and asked `--version` in the project folder (so Rokit/Aftman shims report the pinned version) |
| Static checks | partial | suggested `stylua --check <source folders>` and `selene <source folders>` when configured and installed; and `rojo build <project file> --output {tmp}/build.rbxl` (`.rbxm` for a model tree) when Rojo is installed, where `{tmp}` in any check argument is a folder made for that run and removed after it (`test_workflow_runner.py`); set them with `project set-check --name ...`. Inspection lists Rojo `$path` entries missing on disk (for example an uninstalled Wally `Packages` folder). Verified with StyLua 2.7.0 and selene 0.33.0 built from crates.io: exit 0 when clean, 1 on a formatting diff or a lint error (`test_inspection.py`, runs when both are on PATH). Several named checks per project all run after the work and one bounded fix round re-runs the failing ones (`test_project_check.py`) |
| Change summary, reviewable and reversible changes | done | every execution call in a git work tree is bracketed by tree snapshots made through a temporary index (the user's index, HEAD and files untouched; ignored files excluded). `devflow task changes <id> [--patch]`, `task revert <id> [--force]`, the API and the chat's Changes button list the task's own files and diff and put them back; revert refuses while the task is active, twice, or when a file changed after the task ended (`test_changes.py`: plain runs, a workflow with a fix round, CLI and API; browser check above). Runs outside git record that nothing was tracked |
| Code workflow, focused patches, regression validation | partial | a bounded Luau task runs as a generated plan: the work, each named check, one bounded fix round, then the changes for review and revert (live, see Verification). Regression validation is only what the project's own checks cover (StyLua, selene, a Rojo build); `*.spec.luau` tests run through the project's own Lune script as a suggested `tests` check (`lune run test`), verified with Lune 0.11.2; specs that need the Roblox engine do not run, no Roblox Studio |

## Skills and capabilities (5.7)

| ID | Status | Notes |
|---|---|---|
| SKL-001 | partial | registry of MCP servers found in a project's `.mcp.json` and of its Claude Code skills (`.claude/skills/<name>/SKILL.md`, and the older `.claude/commands/*.md`) (`devflow capability scan`); changed and removed skills are tracked by fingerprint (`test_project_skills.py`). Personal skills, plugins and CLI tools are not registered |
| SKL-002, SKL-003 | partial | the brief lists `capability_needs` (program, MCP server, application, modality; why; required or recommended); DevFlow checks each with code: a program on this host's PATH when the runtime runs here, an MCP server against the project's registry (approved, needs approval, disabled, rejected, gone), a modality against the runtime; an application is never marked available. Missing ones, with what they are needed for, are shown in the plan message and `task interpret`, recorded as `capability.needs`, checked again before the run and listed in the run prompt; `devflow task needs` checks again on demand (`test_capability_needs.py` x2, live). The needs are the model's inference; nothing is installed or enabled from them |
| SKL-004 | partial | MCP servers: transport, command and arguments or URL, resolved executable, package and whether it is pinned, env/header names (never values), source file, fingerprint; skills: description, file count, scripts, `allowed-tools`, hooks, `!` shell commands in the text, whether Claude may load it on its own, fingerprint over all its files. No publisher or signature data (none in either format) |
| SKL-005 | done | nothing runs until approved; the CLI runs with `--strict-mcp-config` by default; approvals are pinned to the definition's fingerprint; a run that still loads an unapproved configured server is stopped (`test_capabilities.py`, `test_claude_cli_mcp.py`, live) |
| SKL-006 | partial | approve, disable, reject per project; per task: `devflow run --mcp NAME` (repeatable) or `--no-mcp` passes only those approved servers (an unknown or unapproved name is refused before the task is created), and `[capabilities] mcp_activation = "needed"` passes only the approved servers the brief lists as needs; what was left out is recorded in `mcp.config` (`test_capabilities.py` x3). The chat takes the same choice: `chat send --mcp`/`--no-mcp`, `mcp_servers` on the messages API, and a composer menu (approved servers, none, or only one) shown when the conversation's project has approved servers (`test_capabilities.py`, `test_web.py`; checked in Chromium with Playwright against the fake CLI: the run got only the chosen server) |
| SKL-007 | partial | `capability scan` warns when servers run the same command and arguments or the same URL under different names, and when one package is used in two versions (or pinned and unpinned); two approved servers that conflict are noted in `mcp.config` at run time (`test_capabilities.py`). Nothing is disabled automatically; compatibility with a runtime (a local server and the cloud routine) is not checked |
| SKL-008, SKL-009 | not started | |
| SKL-010 | partial | records carry a kind (`mcp_server`, `skill`); a skill is "instructions only" unless it has scripts, hooks, `!` shell commands or a `Bash` entry in `allowed-tools`, and the scan warns about those. Skills cannot be approved, disabled or rejected in DevFlow: Claude Code loads them itself |

## Not started

Research beyond the parts above, skills beyond MCP servers,
quality engine beyond deterministic checks, DevFlow's own MCP client and server, Roblox Studio and Maya integrations, mobile companion
(MOB), benchmarks. The architecture keeps room for mobile: approvals record a
channel, and the event log can be replayed by any client.

## Acceptance (16.1A)

| Item | Status | Evidence |
|---|---|---|
| Submit and follow a task entirely from DevFlow Chat | done | `test_web.py::test_chat_round_trip_with_stream`, manual browser run |
| Claude Code runtime with the user's own authentication | done | live tests |
| Unsupported model/effort rejected clearly | done | `test_chat_service.py::test_unsupported_options_write_nothing`, `test_web.py::test_bad_options_and_busy_conversation` |
| Conversation remains after session cleanup | done | `test_chat_service.py::test_send_runs_task_learns_and_keeps_history` |
| Learning keeps only evidence-backed records, no secrets or raw transcripts | done | `test_experience.py` |
| Paired mobile client | not started | groundwork only: notices (finished, failed, cancelled, approval, question, paused) come from the event log after any event id (`GET /api/notices`, `/api/notices/stream`), so a later paired client can catch up; the web UI's Notify button shows them as browser notifications on this computer (MOB-003 local part, `test_notices.py`) |
| Phone approvals cannot bypass desktop policy | not started | |
