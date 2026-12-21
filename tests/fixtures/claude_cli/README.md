# Recorded Claude Code CLI streams

Real `claude -p --output-format stream-json --verbose` output from Claude Code
2.1.353, recorded on 2026-12-20 with tiny prompts on the `haiku` alias at effort
`low`, then sanitized: session ids, message/request ids, uuids, thinking signatures,
working directories, and environment-specific init fields (plugins, skills, socket
paths) were replaced or removed. Nothing else was edited.

| File | Command shape | Shows |
|---|---|---|
| `structured_success.jsonl` | `--permission-mode dontAsk --json-schema {summary}` | init, text, rate-limit event, synthetic structured-output reminder, StructuredOutput tool call, result with `structured_output` and `modelUsage` |
| `permission_denied.jsonl` | `--permission-mode acceptEdits --permission-prompts none`, asked to run a Bash command | `system/permission_denied` event and `permission_denials` in the result |
| `resume_approved.jsonl` | `--resume <id of the run above> --allowedTools 'Bash(python3 -c *)'` | the same session id; the previously denied command now runs |
| `invalid_model.jsonl` (+ `.stderr`) | `--model not-a-real-model-xyz` | API error message, result with `is_error: true` while `subtype` is still `success`, exit code 1 |
| `outcome_schema_success.jsonl` | the exact command DevFlow builds (DevFlow outcome schema, worker note, prompt on stdin) | structured outcome with `response` and `summary` |
| `mcp_project_loaded.jsonl` | `--tools ""` in a folder whose `.mcp.json` defines server `probe` (`/bin/true`) | init lists `probe` with `source: "project"`: print mode starts project servers without approval |
| `research_web.jsonl` | `--tools WebSearch,WebFetch --allowedTools WebSearch WebFetch`, asked for the latest Python release on python.org | WebSearch input `{query, mode}` and a `tool_use_result` with result links; WebFetch input `{url, prompt}` and a `tool_use_result` with `code` (HTTP status), `bytes` and `url`; no `structured_output` (tests add one) |
| `mcp_strict_dynamic.jsonl` | the same folder with `--strict-mcp-config --mcp-config <file defining "approved">` | init lists only `approved`, `source: "dynamic"` |
| `mcp_tool_call.jsonl` | recorded 2026-12-21: `--strict-mcp-config --mcp-config <file defining "studio-probe", a minimal stdio server with one tool echo_word> --allowedTools mcp__studio-probe__echo_word`, no `--json-schema` | init lists `studio-probe` as `connected` (`source: "dynamic"`) and its tool as `mcp__studio-probe__echo_word` (the hyphen kept); the model loads it with ToolSearch, calls it, and the result has no `structured_output` |

The two MCP files keep only the init, assistant text and result events (hook and
stream events of the recording container were dropped).

Tests replay these through `tests/fakes/fake_claude.py`, a test double that is never
used as a runtime.
