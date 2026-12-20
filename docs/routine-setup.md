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

When you finish:
1. Commit your changes to a new branch named devflow/<task id>, where <task id> is
   the "DevFlow task:" value in the payload, and push it.
2. Write a short summary of what you changed, what you verified, and anything left
   open, as the last message of the session.
Never include secrets in commits or messages.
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
devflow run "Refactor the inventory module ..." --runtime routine:cloud-main
```

DevFlow sends `DevFlow task: <task id>` followed by your request (and project
context), within the 65,536-character limit, and prints the cloud session URL. Review and archive the session on claude.ai.
If the fire fails with a network error, check claude.ai before firing again: a
second fire starts a second session.
