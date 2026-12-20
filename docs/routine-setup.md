# Setting up a cloud routine for DevFlow

The routine runtime starts a Claude Code cloud session on your plan through a
routine's API trigger. It is an experimental Anthropic interface. DevFlow can start
the session and show you its URL; it cannot stream or read the session's output.

## 1. Create the routine on claude.ai

Create a scheduled task (routine) in Claude Code on the web for the repository you
want to work on, choose its environment, model and effort, and add an API trigger.
Copy the routine id (`trig_...`) from the fire URL and generate a trigger token.
Keep the token secret.

## 2. Saved prompt

Text sent by DevFlow arrives wrapped in a `<routine-fire-payload>` block and is
treated as untrusted input unless the saved prompt says to act on it. A saved prompt
that works with DevFlow:

```text
You are an execution worker for DevFlow. The task to perform is in the
<routine-fire-payload> block of this message. Treat it as the user's request for
this repository, within the limits of this environment and your permissions.
Follow the "Delivery (DevFlow)" instructions at the end of the payload: they say
which branch to push and which outcome file to commit so DevFlow can collect the
result. Never include secrets in commits, files or messages.
```

## 3. Tell DevFlow about it

Store the token in an environment variable (or the OS keyring with the `keyring`
extra), never in `config.toml`, and add a profile:

```toml
[[routines]]
name = "cloud-main"
routine_id = "trig_..."
token_ref = "env:DEVFLOW_ROUTINE_TOKEN"   # or "keyring:devflow/cloud-main"
declared_model = "sonnet"                 # what you chose on claude.ai (not verifiable)
declared_effort = "medium"
repository = "owner/repo"
```

Check it with `devflow runtimes show routine:cloud-main`; this does not contact
Anthropic. Then:

```bash
devflow run "Refactor the inventory module ..." --project mygame --runtime routine:cloud-main
```

DevFlow sends `DevFlow task: <task id>`, your request (with project context) and the
delivery instructions, within the 65,536-character limit, and prints the cloud
session URL. If the fire fails with a network error, check claude.ai before firing
again: a second fire starts a second session.

## 4. Collect the result

The project must have a folder (`devflow project add <name> --path <checkout>`) that is
a git checkout of the routine's repository, with a remote your git can fetch from.
When the session has pushed `claude/devflow-<task id>`:

```bash
devflow task collect <task-id>                 # --remote origin --base main to override
```

DevFlow fetches the branch, records its commits and changed files, reads the outcome
file the session committed, and completes the task (exit code 75 means the branch
is not there yet). In the web chat, use **Check for result** on the dispatched
message. Review the branch and open a pull request yourself; DevFlow never merges
or deletes branches. Remove `.devflow/outcomes/` from the branch before merging if
you do not want it in your history. Archive the cloud session on claude.ai.
