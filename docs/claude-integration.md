# Claude Code integration

DevFlow uses Claude Code as an execution runtime. This page records which Claude
Code interfaces are officially supported, which ones DevFlow uses, and which it
refuses to use. Documentation was read on 2026-12-20; the CLI behaviour marked
"verified" was observed with Claude Code 2.1.353 in live runs.

## Constraints DevFlow follows

- The user's Claude Pro (or other plan) subscription is used only through Anthropic's
  own Claude Code product, signed in by the user with Anthropic's own login flow.
- DevFlow never reads, copies, stores, proxies, or replays Claude credentials,
  browser cookies, OAuth tokens, or internal session endpoints.
- DevFlow never substitutes Anthropic API billing for the subscription silently.
  API-key billing is a separate, explicit opt-in (`billing_mode = "api_key"`).
- The Claude Agent SDK documentation says third-party products should authenticate
  with API keys and must not offer claude.ai login; the legal and compliance page
  allows a person to sign in to the unmodified Claude Code binary with their own
  subscription. DevFlow therefore drives the unmodified CLI as a subprocess and does
  not embed the Agent SDK with subscription credentials.

## Interfaces

| Interface | Status | DevFlow use |
|---|---|---|
| `claude -p --output-format stream-json --verbose` (headless CLI) | Supported and documented | **Primary runtime** (`claude-cli`). Verified: event stream, `--model`, `--effort`, `--permission-mode`, `--permission-prompts none`, `--allowedTools`, `--resume`, `--json-schema`, `--append-system-prompt`, prompt on stdin, SIGINT ends a turn cleanly. |
| Scheduled task ("routine") API trigger `POST /v1/claude_code/routines/{id}/fire` | Documented, **experimental research preview** | **Cloud runtime** (`routine:<name>`). Tested against a local server implementing the documented contract; not fired against Anthropic (it needs a routine and token the user creates). |
| `claude --cloud "<task>"`, `claude -p "<msg>" --cloud <session-id>` | Supported CLI commands | Not used yet. `--cloud <description>` cannot be combined with `-p`; follow-ups return only `{ok, session_id, url}` and no output stream. |
| claude.ai/code, Claude mobile app, Remote Control | Supported browser and app workflows | Where the user watches, steers, approves, archives and deletes cloud sessions. Not automated. |
| Claude Agent SDK | Supported, with API-key authentication for third-party products | Not used (would require API billing or claude.ai login in a third-party product). |
| Browser cookies, `~/.claude` credential files, internal session APIs, a cloud container's internal session tools | Unsupported or prohibited | Never used. |

There is no supported public API that creates, lists, reads, streams, archives or
deletes Claude Code on the web sessions. The routine trigger can only create a
session and return its id and URL.

## Claude CLI runtime (`claude-cli`)

What DevFlow does on each run:

1. Probes `claude --version`, `claude --help` (required flags) and
   `claude auth status --json` (only `loggedIn`, `authMethod`, `apiProvider` are kept).
2. Validates the model and effort. Claude Code ignores unsupported effort levels
   silently, so DevFlow checks the combination against its dated table
   (`src/devflow/runtimes/model_catalog.py`, from the model-config page) and rejects
   known-unsupported combinations before anything runs. Unknown models are allowed
   with a warning. `devflow runtimes models` prints the table.
3. Builds the child environment. In subscription mode it removes
   `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `CLAUDE_CODE_USE_BEDROCK` and
   `CLAUDE_CODE_USE_VERTEX`; when an effort is requested it removes
   `CLAUDE_CODE_EFFORT_LEVEL`, which would otherwise override `--effort`.
   It never passes `--bare` (bare mode authenticates only with an API key).
4. Runs `claude --print --output-format stream-json --verbose --strict-mcp-config
   [--mcp-config <private file>] --model ... [--fallback-model a,b] --effort ...
   [--add-dir <folder>...] --permission-mode auto|acceptEdits
   (--permission-prompts host --permission-prompt-tool <DevFlow's tool> |
   --permission-prompts none) [--resume ID] [--agents <helpers>] [--autocompact N]
   --append-system-prompt <worker note> --settings <no memory, no git notes>
   [--allowedTools ...] --disallowedTools <unused tools>` in the project folder. The request
   goes to stdin as a stream-json message (`--input-format stream-json
   --replay-user-messages`), and stdin stays open for what the user writes meanwhile
   (ADR-052). A flag the installed version does not list in `--help` is left out. `--add-dir` is passed for the folders of files
   attached to the task's chat message and for the task's copy of the installed skills: verified with 2.1.353, a Read of a file
   outside the working directory was denied without it ("outside the allowed working
   directories") and an image in the added folder was read and described with it.
5. Streams events into the DevFlow event log. If the `init` event reports an
   `apiKeySource` other than `none` in subscription mode, DevFlow interrupts the run.
   It also records the MCP servers `init` lists and interrupts the run if one comes
   from Claude Code's own configuration (source `project`, `local` or `user`) under
   the default MCP policy (see below).
6. After the run, compares the requested model with the model the CLI reports
   (`init.model`, `modelUsage`). The effective effort level is not reported by the
   CLI, so it is always listed as unverified. With `[claude_cli] fallback_models`
   set, DevFlow passes `--fallback-model` (listed in `claude --help` of 2.1.353:
   "Models to fall back to when the main model is busy or unavailable
   (comma-separated, in order)"); a run reported only under a fallback model is
   listed as "ran as fallback", not as a model mismatch. Older CLIs without the flag
   get a warning and run without a fallback. Token counts per model are kept from
   `modelUsage`.
7. Asks while the run waits: with a web chat or a terminal to ask in, Claude Code calls
   DevFlow's own MCP tool (`devflow mcp-server approvals`) for each permission. The tool
   creates an approval record, waits for the decision and answers allow or deny, so the
   same turn goes on (ADR-044). The wait does not count as run time; after 20 minutes the
   action is refused.
   Without anyone to ask, `permission_denials` become approval requests. Approving one resumes
   the same Claude session with `--resume <session-id>` and a narrow allow rule
   (`Bash(<exact command>)`; other tools are allowed by name, and the approval text
   says so).
8. Cancels with SIGINT (CTRL_BREAK on Windows), then kills the process if it does not
   exit within 15 seconds.

Observed facts used by the parser (fixtures in `tests/fixtures/claude_cli/`):

- A failed run can report `subtype: "success"` with `is_error: true`; DevFlow uses
  `is_error`.
- A message written to stdin while two subagents worked was read at the next tool boundary
  and carried out in the same turn; the CLI repeated it with `isReplay: true` and the id it
  was sent with (2.1.355). The first request and the subagents' reports are repeated too.
- `modelUsage` counts the whole session so far, also after `--resume` and over several
  `result` lines. DevFlow counts what each report adds.
- `--permission-mode auto` works in print mode; `init` names the mode that is in force.
- With `--json-schema` the CLI adds a synthetic reminder message and a
  `StructuredOutput` tool call; the result carries `structured_output`.
- `--permission-prompts none` denies anything that would prompt and emits a
  `system/permission_denied` event plus `permission_denials` in the result.
- Without stdin the CLI waits 3 seconds and warns; DevFlow always writes the prompt
  to stdin.
- `rate_limit_event` carries plan utilization windows (`five_hour`, `seven_day`);
  DevFlow stores them with the run and shows a status line only when a limit is hit.
- Research calls (ADR-022) add `--tools WebSearch,WebFetch,Read,Glob,Grep` and
  `--allowedTools WebSearch WebFetch`; in print mode both web tools ran with no
  denial (live, 2.1.353). A WebFetch result's `tool_use_result` carries `url`,
  `code` (HTTP status) and `bytes`; a WebSearch result's carries the result links.
  DevFlow reads these to decide which cited sources were really fetched.

### MCP servers

The MCP docs say that in `claude -p` runs Claude Code "loads project-scoped servers
without asking". Verified with 2.1.353 (`mcp_project_loaded.jsonl`): in a folder
whose `.mcp.json` defines a server, a plain print-mode run started it (`source:
"project"`) with no approval step. A repository's `.mcp.json` can therefore run
programs on the DevFlow host as soon as a task runs in it.

DevFlow's default (`[claude_cli] mcp = "approved"`) closes that gap:

- every run gets `--strict-mcp-config`, which per the CLI's help uses "only built-in
  MCP servers and those from --mcp-config, ignoring all other MCP configurations"
  (so user- and local-scope servers from `~/.claude.json` are not loaded either);
- servers approved with `devflow capability approve` (or in the web UI's Projects
  view) are written to a private temporary file (mode 0600, removed after the run)
  and passed with `--mcp-config`. Verified live (`mcp_strict_dynamic.jsonl`, and a
  DevFlow run with one approved and one unapproved server): only the passed server
  loaded, reported as `source: "dynamic"`;
- an approval is pinned to a SHA-256 fingerprint of the server's full definition.
  DevFlow re-reads `.mcp.json` before each run and leaves out any approved server
  whose definition changed; it then needs approval again;
- DevFlow stores only a summary for review (transport, command and arguments or URL,
  the names of environment variables and headers), never their values.

MCP tool names follow the documented form `mcp__<server>__<tool>` (permissions and
MCP pages of the Claude Code docs). One live call on 2026-12-21
(`mcp_tool_call.jsonl`) with a minimal stdio server named `studio-probe` showed it
`connected` in `init`, its tool listed and called as `mcp__studio-probe__echo_word`
(the hyphen kept), and the model loading it through ToolSearch before the call.
DevFlow uses that form to count, per server, the tasks that called its tools
(`devflow capability map`).

`mcp = "claude_config"` turns this off and leaves MCP entirely to Claude Code's own
configuration, including the unapproved loading described above. Cloud routines use
the MCP connectors configured for their environment on claude.ai; DevFlow passes
nothing to them.

### Skills

Claude Code loads the skills in `.claude/skills/` of a folder passed with `--add-dir`.
DevFlow uses that to give a run the skills installed for its project without writing into
the project: a temporary copy outside it, removed after the run. The `Skill` tool calls in
the event stream show which ones were used. Verified live with 2.1.354: two installed skills
were listed, loaded and followed by a run.

### Helper calls

Reading a request and comparing skills are separate short `claude -p` calls on the model of
`[intake]` (`haiku`, effort `low`), in an empty folder, without tools, with a JSON schema for
the answer. They use the same subscription sign-in as the work itself.

Cleanup: DevFlow records that the CLI process exited and that Claude Code's own
transcript is retained in the CLI's local data (retention policy `retain`). It does
not claim to delete anything it did not delete.

## Cloud routine runtime (`routine:<name>`)

Contract implemented (platform API reference for routines-fire):

- `POST {api_base}/v1/claude_code/routines/{routine_id}/fire`
- Headers: `Authorization: Bearer <routine token>`, `anthropic-version: 2026-10-21`,
  `anthropic-beta: experimental-cc-routine-2026-04-01`, `Content-Type: application/json`.
- Body: `{"text": "..."}`, at most 65,536 characters.
- 200: `{"type": "routine_fire", "claude_code_session_id", "claude_code_session_url"}`.
- Errors: 400 invalid request (also a paused routine), 401 bad or revoked token,
  403, 404, 429 with `Retry-After`, 500, 503.

Limits DevFlow states instead of hiding:

- Experimental; Anthropic may change it.
- No streaming, status, or result endpoint; the token cannot read anything.
- No idempotency key, so DevFlow never retries a fire automatically, and a network
  error is reported as "may or may not have been received".
- Model, effort, repository and environment are fixed in the routine on claude.ai;
  DevFlow rejects per-run model or effort changes for this runtime.
- 30 fires per hour per routine, 100 per account.
- Fire text reaches the session as untrusted input wrapped in a
  `<routine-fire-payload>` block, so the routine's saved prompt must tell Claude to
  act on it. See [`routine-setup.md`](routine-setup.md).
- Cloud sessions run in auto permission mode; approvals happen on claude.ai.
- Sessions are archived or deleted only in the claude.ai interface.

A dispatched task stays `executing` in DevFlow with the session URL; startup
recovery does not mark it interrupted.

### Results through git

Since there is no supported way to read a cloud session's output, DevFlow reads the
repository instead. The fire text ends with delivery instructions: commit the work
to `claude/devflow-<task id>` (the routines documentation says cloud sessions push to
`claude/`-prefixed branches unless the prompt says otherwise, and start from the
default branch) and commit a JSON outcome file at
`.devflow/outcomes/<task id>.json` matching DevFlow's outcome schema.

`devflow task collect <task id>` (or **Check for result** in the web chat) then, in
the project's own checkout and with the user's own git credentials:

1. reads the remote's default branch (`git ls-remote --symref <remote> HEAD`) unless
   `--base` is given;
2. fetches the result branch and the base into `refs/remotes/<remote>/...` (nothing
   is checked out, merged, pushed or deleted);
3. records what git shows: commits since the merge base, changed files, diffstat;
4. reads the outcome file (at most 256 KiB) and checks its shape;
5. records a TaskOutcome and completes the task. Facts from git are verified checks;
   the file's summary, passed checks and model are claims and are marked
   unverified. Files the outcome claims but the branch does not change fail
   validation.

If the branch is not on the remote yet, nothing changes and the command exits 75.
Cancelling a dispatched task marks its cloud session detached in DevFlow; the
session itself keeps running until stopped on claude.ai.

## Where DevFlow itself runs

DevFlow is a local program. It cannot run as a persistent service inside a Claude
Code cloud session; it needs a machine the user controls (normally their computer),
with the Claude CLI installed and signed in for the `claude-cli` runtime, or only
outbound HTTPS for the routine runtime.

## Sources

- https://code.claude.com/docs/en/headless
- https://code.claude.com/docs/en/model-config
- https://code.claude.com/docs/en/claude-code-on-the-web
- https://code.claude.com/docs/en/routines
- https://code.claude.com/docs/en/remote-control
- https://code.claude.com/docs/en/agent-sdk/overview
- https://code.claude.com/docs/en/legal-and-compliance
- https://platform.claude.com/docs/en/api/claude-code/routines-fire
