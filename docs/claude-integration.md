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
4. Runs `claude --print --output-format stream-json --verbose --model ... --effort ...
   --permission-mode acceptEdits --permission-prompts none [--resume ID]
   --json-schema <DevFlow outcome schema> --append-system-prompt <worker note>
   [--allowedTools ...]` in the project folder, with the prompt on stdin.
5. Streams events into the DevFlow event log. If the `init` event reports an
   `apiKeySource` other than `none` in subscription mode, DevFlow interrupts the run.
6. After the run, compares the requested model with the model the CLI reports
   (`init.model`, `modelUsage`). The effective effort level is not reported by the
   CLI, so it is always listed as unverified.
7. Turns `permission_denials` into DevFlow approval requests. Approving one resumes
   the same Claude session with `--resume <session-id>` and a narrow allow rule
   (`Bash(<exact command>)`; other tools are allowed by name, and the approval text
   says so).
8. Cancels with SIGINT (CTRL_BREAK on Windows), then kills the process if it does not
   exit within 15 seconds.

Observed facts used by the parser (fixtures in `tests/fixtures/claude_cli/`):

- A failed run can report `subtype: "success"` with `is_error: true`; DevFlow uses
  `is_error`.
- With `--json-schema` the CLI adds a synthetic reminder message and a
  `StructuredOutput` tool call; the result carries `structured_output`.
- `--permission-prompts none` denies anything that would prompt and emits a
  `system/permission_denied` event plus `permission_denials` in the result.
- Without stdin the CLI waits 3 seconds and warns; DevFlow always writes the prompt
  to stdin.
- `rate_limit_event` carries plan utilization windows (`five_hour`, `seven_day`);
  DevFlow stores them with the run and shows a status line only when a limit is hit.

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
recovery does not mark it interrupted. Reading the result back (for example from a
branch the routine pushes) is not implemented yet.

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
