# DevFlow

DevFlow is a local-first, provider-neutral orchestration engine for AI-assisted
development. You describe a task in plain language; DevFlow adds the right project
context, runs it on an execution runtime (today: Claude Code), streams progress,
asks you before sensitive actions, records a structured outcome, and keeps only
the lessons you approve for future work.

The product specification is [`DEVFLOW_MASTER_SPEC.md`](DEVFLOW_MASTER_SPEC.md).
What is built so far, and how it was verified, is in
[`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md).

## Status

Version 0.1.0, early. Working today:

- Durable tasks with an explicit state machine, SQLite storage, crash recovery.
- **Claude Code CLI runtime**: runs your own signed-in `claude` binary headless,
  streams its events, validates model and effort choices, turns blocked tool calls
  into approval requests, and resumes the same session after you decide.
- **Claude Code cloud routine runtime** (experimental Anthropic interface): starts a
  cloud session through a routine's API trigger, then collects its result from the
  branch it pushes (`devflow task collect`).
- **Unified Chat**: persistent conversations per project, context built from
  project instructions, validated lessons and compacted history, a local web chat
  with live activity, approvals and lesson review.

- **Workflows**: registered workflow definitions run step by step: runtime steps,
  checks DevFlow runs itself (your test command), bounded fix-and-recheck loops,
  approval gates, resume after a pause. Each version's runs are kept: DevFlow can
  propose the next version from them, compare two versions, and roll back.
- **Research**: a read-only call with web search and fetch returns cited findings;
  DevFlow marks a source as fetched only when it saw the page come back in that run.
  Used on its own, before a plan-first task runs, and as a workflow step.
- **Reviewable, reversible changes**: in a git project DevFlow records what each
  task changed (without touching your index or history), shows the files and diff,
  and puts them back on request, refusing if you edited them since.

Not built yet: Roblox and Maya integrations, DevFlow's own MCP
server, phone access. See [`ROADMAP.md`](ROADMAP.md) and
[`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md).

## How Claude is used

DevFlow never handles Claude credentials. You install Claude Code and sign in with
`claude auth login` yourself; DevFlow starts that unmodified CLI as a subprocess.
In the default `billing_mode = "subscription"` DevFlow removes `ANTHROPIC_API_KEY`
and similar variables from the CLI's environment and stops any run whose CLI reports
API-key authentication, so a run is never silently billed to an API account.
Details and sources: [`docs/claude-integration.md`](docs/claude-integration.md).

## Install

Requires Python 3.11 or newer. For the Claude runtime, install
[Claude Code](https://code.claude.com/docs) on the same machine and sign in.

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[web]"          # add ",dev" for tests and linters
```

## Quickstart

```bash
devflow init                                   # data dir, config, database
devflow project add mygame --path ~/games/mygame   # reads Rojo, StyLua, selene, ... files
devflow project inspect mygame                     # again, after the project changes
devflow project files mygame --query "coin pickup"  # files a run's context would name
devflow runtimes list                          # is the Claude CLI found and signed in?
devflow runtimes models                        # model aliases and effort levels

# One-off task in the project folder:
devflow run "Add a coin pickup script" --project mygame --model sonnet --effort medium

# Durable conversation (messages sent while a task runs are queued behind it):
devflow chat new --project mygame
devflow chat send <conversation-id> "Now make the coins spin"
devflow chat send <conversation-id> "Why does this error show up?" --attach error.png
devflow chat run-queued <conversation-id>      # run waiting follow-ups now

# Plan first: DevFlow writes a brief (requirements vs assumptions, acceptance
# criteria) with one read-only call and asks if something blocks the work.
# Your next message in the conversation is the answer.
devflow chat send <conversation-id> "Make a low-poly dog" --plan
devflow run "Make a low-poly dog" --project mygame --plan   # then: devflow task answer <id> "..."
# DevFlow runs your checks itself after every run in the project, and fixes (max 2):
devflow project set-check mygame -- python -m pytest -q
devflow project set-check mygame --name stylua -- stylua --check src   # more, by name
# {tmp} is a folder made for that check run and removed after it:
devflow project set-check mygame --name rojo_build -- rojo build default.project.json --output '{tmp}/build.rbxl'
# Show the plan first, then run each subtask as its own checkpointed step:
devflow run "Add a shop UI and its server script" --plan --review --stepwise
devflow task answer <task-id> "put the shop button top right"   # revises the plan
devflow task answer <task-id> "go ahead"                        # runs it

# MCP servers from the project's .mcp.json run only after you approve them:
devflow capability scan mygame
devflow capability show <id>          # what it would run; env/header names only
devflow capability approve <id>       # pinned to this definition
# The scan also lists the project's Claude Code skills (.claude/skills) and what in them can run.
devflow task needs <task-id>          # programs, MCP servers, apps, modalities it needs: found or not
devflow run "..." --project mygame --mcp files   # only this approved server (--no-mcp: none); chat send takes the same
devflow capability map --project mygame         # which servers tasks had and used, and how those tasks ended

# Workflows: a change, your tests run by DevFlow, fixes until they pass (max 3):
devflow workflow register examples/workflows/general.change_with_tests.yaml
devflow workflow check general.change_with_tests      # can it run here?
devflow workflow run general.change_with_tests "Add a slugify helper" --project mygame
devflow workflow steps <task-id>
devflow task resume <task-id>         # after an approval gate or an interruption
devflow chat send <conversation-id> "Add a slugify helper" --workflow general.change_with_tests

# What the runs of a workflow say, and changing it on that evidence (never on its own):
devflow workflow runs general.change_with_tests       # per version: outcomes, checks that failed first, fixes
devflow workflow propose general.change_with_tests --output next.yaml   # then: devflow workflow register next.yaml
devflow workflow compare general.change_with_tests    # the version runs use against the last validated one
devflow workflow promote general.change_with_tests 2  # or: reject ... 2 --reason "..."
devflow workflow rollback general.change_with_tests --reason "..."      # back to the newest validated version

# Order and parallelism: one task per work tree, at most [execution] max_parallel at once
devflow run "Write the tests for it" --project mygame --after <task-id>
devflow status                        # running tasks and what the waiting ones wait for

# Research with cited sources (read-only; web search and fetch):
devflow research ask "Which SQLite version added STRICT tables?"
devflow research show <task-id>
devflow research sources --url sqlite.org

# Local web chat on http://127.0.0.1:8765/
devflow serve --open
```

When Claude needs a permission DevFlow has not granted (for example a shell
command), the run stops cleanly and you get an approval request:

```bash
devflow approvals list
devflow approvals approve <approval-id>      # or: deny <approval-id> --note "..."
devflow task resume <task-id>                # continues the same Claude session
```

`devflow task resume` also continues a task whose run was cut off because DevFlow
stopped (it refuses while the old `claude` process is still alive). For the cloud
routine runtime, `devflow task collect <task-id>` completes a dispatched task from the
branch the cloud session pushed.

What a task changed in a git project, and putting it back:

```bash
devflow task changes <task-id>              # files it added, modified, deleted
devflow task changes <task-id> --patch      # with the diff
devflow task revert <task-id>               # refuses if you edited those files since
```

Lessons proposed by completed tasks wait for review and are used as context only
after you validate them:

```bash
devflow experience list
devflow experience promote <record-id>       # or: reject <record-id> --reason "..."
devflow experience usage                     # which tasks each validated lesson reached, and how they ended
```

`devflow --help` and `devflow <command> --help` list every option.

## Where data lives

`$DEVFLOW_HOME`, or by default `~/.local/share/devflow` (Linux),
`~/Library/Application Support/DevFlow` (macOS), `%LOCALAPPDATA%\DevFlow` (Windows).
It holds `config.toml` (no secrets, only references such as `env:NAME`), the
SQLite database, and logs. Nothing there belongs in version control.

## Documentation

- [`docs/claude-integration.md`](docs/claude-integration.md): supported Claude Code
  interfaces, what DevFlow uses, and what it deliberately does not.
- [`docs/routine-setup.md`](docs/routine-setup.md): setting up a cloud routine for
  the routine runtime.
- [`docs/development.md`](docs/development.md): code layout, tests, conventions.
- [`docs/mobile-threat-model.md`](docs/mobile-threat-model.md): draft threat model
  for the future phone companion (design only).
- [`ARCHITECTURE_DECISIONS.md`](ARCHITECTURE_DECISIONS.md),
  [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md),
  [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md), [`ROADMAP.md`](ROADMAP.md).
