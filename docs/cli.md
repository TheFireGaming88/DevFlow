# The `devflow` command

Everything the window does is also a command. The Windows setup program puts `devflow` on your
PATH; open a new terminal after installing. `devflow --help` and `devflow <command> --help`
list every option.

## Skills, areas and applications

```bash
devflow skill find roblox datastore            # skills.sh and GitHub; installs nothing
devflow skill show owner/repo@skill            # read it, with what in it can run
devflow skill install owner/repo@skill --project mygame
devflow skill list
devflow skill proposals                        # what DevFlow proposed; then: accept ID, decline ID
devflow skill updates                          # then: devflow skill update NAME (shows the difference)
devflow skill rollback NAME                    # also: enable, disable, remove
devflow chat send <conversation-id> "..." --area ui --no-skills

devflow connect roblox-studio --project mygame
devflow connect maya-scripts --project mygame --at-startup
devflow doctor --connect                       # what is missing and how to correct it
```

## By example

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

When Claude needs a permission DevFlow has not granted (for example a shell command), it asks
in the terminal that started the run, or in the web chat, and goes on after your answer.
Without anyone to ask, the run stops cleanly and you decide later:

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
