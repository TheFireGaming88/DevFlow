# Development guide

## Setup

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

Checks (all must pass before a commit):

```bash
pytest -q          # unit + integration; live tests are skipped by default
ruff check src tests
ruff format --check src tests
mypy src           # strict
```

Opt-in live checks against the installed, signed-in Claude Code CLI (each makes one
tiny call on `haiku` at effort `low`, using the signed-in user's plan):

```bash
DEVFLOW_LIVE_CLAUDE=1 pytest tests/live -q
```

## Layout

```
src/devflow/
  config/        settings (TOML + DEVFLOW_* env), data-dir paths, secret references
  core/          ids, clock, logging (JSON lines), secret redaction, process checks
  domain/        enums, pydantic records, task/session state machines, workflow schema
  storage/       SQLite (WAL) with versioned SQL migrations, repositories, FTS helpers
  orchestrator/  TaskService (states, leases, recovery), ExecutionRunner (run,
                 resume, collect), outcome schema, git result collector,
                 interpreter (briefs), planner (plans from briefs), WorkflowExecutor,
                 areas (the table of kinds of work), intake (language, English version,
                 areas, searches), assistant (intake and skill proposals)
  policy/        approval categories and decisions
  runtimes/      adapter interface, Claude CLI adapter + stream parser, routine
                 adapter, model/effort table, registry
  context/       ContextBuilder (precedence, compaction, budget)
  experience/    lesson filters and the review/promotion service
  chat/          ChatService (conversation -> task -> runtime -> reply, queue)
  capabilities/  .mcp.json reader, the capability registry (approve, fingerprint) and
                 the applications DevFlow can connect (apps.py)
  skills/        published skills: sources, reading and danger signs, choice by a small
                 model, install, update, rollback, the copy each run gets
  mcp/           DevFlow's MCP servers (approvals, Maya), the client that tests a
                 connection, Maya's command port and startup block
  inspection/    project inspection: Roblox/Luau detector, tool lookup, profile text
  research/      research calls, bundle checks (fetch evidence), context section
  vcs/           read and fetch only git access (result collection)
  mobile/        the phone link: encryption, relay connection, paired phones, requests and
                 notifications (docs/mobile-protocol.md, docs/mobile-threat-model.md)
  web/           FastAPI app, background runs, static UI (no build step)
  cli/           argparse entry point and commands
  desktop.py     DevFlow.exe: the server and its own window; frozen.py, desktop_help.py
  doctor.py      checks of the installation
packaging/       Windows setup program (PyInstaller, Inno Setup), ZIP with installers
tests/
  unit/ integration/ live/   fixtures/claude_cli (recorded, sanitized streams)
  fakes/fake_claude.py       test double for the claude CLI (never a runtime);
                             FAKE_CLAUDE_GATE holds a run until a file exists;
                             FAKE_CLAUDE_SEQUENCE replays one fixture per run;
                             FAKE_CLAUDE_WRITES writes files on a given call
```

## Request flow

```
chat message / devflow run
  -> TaskService.submit                      task: received
  -> Assistant.read, suggest, offer (chat)   area, English version, skill proposals
  -> ContextBuilder.build (chat)             step "context" with stats
  -> ExecutionRunner.run_task                task: planning -> executing
       RuntimeAdapter.validate / execute     events -> event log (redacted)
       permission questions -> approvals     answered while the run waits
       permission denials -> approvals       task: awaiting_approval (nobody to ask)
       outcome + validation record           task: validating -> completed
       learning hook (lesson candidates)     session.learning_state
       adapter cleanup report                session.cleanup_state
  -> ChatService stores the reply message
```

The event log (`events` table) is the single source for the CLI printer, the web
UI's server-sent events (`/api/stream`, replayable with `after` or
`Last-Event-ID`), and the phone link (`mobile/service.py`).

## Conventions

- Services own transactions; repositories take a connection and do one thing.
- Every JSON column and event payload is redacted before it is written
  (`storage.db.dumps`, `core.redaction`).
- State changes go through `TaskService.transition` (checked against the state
  machine) so they are always recorded as events.
- New schema changes are new files `storage/migrations/NNNN_name.sql`; never edit
  an applied migration.
- Adapters report capabilities honestly; an option a runtime cannot honour is
  rejected with `UnsupportedOptionError`, never silently mapped.
- Recorded fixtures must be sanitized (ids, paths, signatures) before commit; see
  `tests/fixtures/claude_cli/README.md`.

## Adding a runtime adapter

Implement the `RuntimeAdapter` protocol in `runtimes/base.py` (`capabilities`,
`describe`, `validate`, `execute`, `cleanup`), register it in
`RuntimeRegistry.from_settings`, and add a settings section. Test it against a local
double of the documented interface, plus opt-in live tests.

## Adding an area of work

Add one entry to `orchestrator/areas.py`: how to work and check, the applications it needs,
the words that suggest it and what DevFlow cannot do there. The reading call, the run's
instructions, the skill search and the interface take it from that table.

## Building the release

CI builds everything on each push: `DevFlow-Setup-<version>.exe` (job `windows-setup`, which
also installs, starts, updates and removes it) and the ZIP for macOS and Linux (job
`package`). On Windows: `pip install ".[web,keyring,windows-setup]"`, then
`packaging/build_setup.ps1 -InstallInno`. The ZIP anywhere:
`pip install -e ".[release]"`, then `python packaging/build_release.py --output dist`.
