"""Parser for `claude -p --output-format stream-json --verbose` output.

Message shapes were confirmed against Claude Code 2.1.353 in live runs recorded under
``tests/fixtures/claude_cli/``. The parser is tolerant: unknown message types and
fields are ignored (counted, logged at debug level), never fatal, because the CLI
adds fields between releases.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.core.redaction import redact
from devflow.runtimes.base import EventKind, PermissionDenial, RuntimeEvent, RuntimeImage

log = get_logger("runtimes.claude_stream")

MAX_TEXT_CHARS = 20_000
MAX_TOOL_FIELD_CHARS = 2_000


def _clip(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[:limit] + f"... [{len(value) - limit} chars]"


def _clip_input(data: Any) -> Any:
    if isinstance(data, str):
        return _clip(data, MAX_TOOL_FIELD_CHARS)
    if isinstance(data, dict):
        return {str(k): _clip_input(v) for k, v in data.items()}
    if isinstance(data, list):
        return [_clip_input(v) for v in data[:50]]
    return data


def _tool_result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [c.get("text", "") for c in content if isinstance(c, dict)]
        return "\n".join(p for p in parts if p)
    return ""


def _images(content: Any) -> list[RuntimeImage]:
    """The pictures in a tool result: captures of an application, image files it read."""
    found = []
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict) or block.get("type") != "image":
            continue
        source = block.get("source")
        if not isinstance(source, dict):
            continue
        if source.get("type") == "base64" and isinstance(source.get("data"), str):
            found.append(
                RuntimeImage(media_type=str(source.get("media_type")), data=source["data"])
            )
    return found


@dataclass
class StreamState:
    """Everything learned from one CLI run's stream."""

    session_id: str | None = None
    init_model: str | None = None
    permission_mode: str | None = None
    claude_code_version: str | None = None
    api_key_source: str | None = None
    texts: list[str] = field(default_factory=list)
    denials: dict[str, PermissionDenial] = field(default_factory=dict)
    tool_inputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    # One answer per turn: a message sent late, or work in the background, starts another.
    answers: list[str] = field(default_factory=list)
    in_turn: bool = True
    announced: bool = False  # a helper reported back, so another turn is about to start
    helpers: set[str] = field(default_factory=set)  # subagents at work now
    commands: dict[str, str] = field(default_factory=dict)  # left running in the background
    context_tokens: int | None = None  # what the last request of the main conversation held
    api_error: dict[str, Any] | None = None
    rate_limit: dict[str, Any] | None = None
    mcp_servers: list[dict[str, Any]] = field(default_factory=list)
    unknown_types: dict[str, int] = field(default_factory=dict)
    invalid_lines: int = 0

    @property
    def effective_models(self) -> list[str]:
        models: list[str] = []
        usage = (self.result or {}).get("modelUsage")
        if isinstance(usage, dict):
            models.extend(str(k) for k in usage)
        if not models and self.init_model:
            models.append(self.init_model)
        return models

    @property
    def permission_denials(self) -> list[PermissionDenial]:
        """Denials from the result (authoritative) merged with streamed ones."""
        merged = dict(self.denials)
        for raw in (self.result or {}).get("permission_denials") or []:
            if not isinstance(raw, dict) or not raw.get("tool_name"):
                continue
            tool_use_id = raw.get("tool_use_id")
            key = str(tool_use_id or f"{raw['tool_name']}:{len(merged)}")
            previous = merged.get(key)
            merged[key] = PermissionDenial(
                tool_name=str(raw["tool_name"]),
                tool_use_id=tool_use_id,
                tool_input=redact(raw.get("tool_input") or {}),
                reason=previous.reason if previous else None,
            )
        return list(merged.values())


_TASK_ENDED = ("completed", "failed", "stopped", "killed", "cancelled")

# Claude Code's result `modelUsage` keys, per model, and the names DevFlow stores.
_TOKEN_KEYS = {
    "inputTokens": "input",
    "outputTokens": "output",
    "cacheReadInputTokens": "cache_read",
    "cacheCreationInputTokens": "cache_creation",
}


def token_usage(result: dict[str, Any] | None) -> dict[str, dict[str, int]]:
    """Token counts per model from a result's ``modelUsage`` (MOD-005); costs are left
    out: on a subscription they are estimates, not charges. The counts are those of the
    whole session so far, also when it was resumed (seen with Claude Code 2.1.355)."""
    usage = (result or {}).get("modelUsage")
    out: dict[str, dict[str, int]] = {}
    if not isinstance(usage, dict):
        return out
    for model, counts in usage.items():
        if not isinstance(counts, dict):
            continue
        kept = {
            name: int(counts[key])
            for key, name in _TOKEN_KEYS.items()
            if isinstance(counts.get(key), int) and not isinstance(counts.get(key), bool)
        }
        if kept:
            out[str(model)] = kept
    return out


def parse_line(line: str, state: StreamState) -> list[RuntimeEvent]:
    """Translate one stdout line into normalized events, updating ``state``."""
    line = line.strip()
    if not line:
        return []
    try:
        message = json.loads(line)
    except json.JSONDecodeError:
        state.invalid_lines += 1
        return [
            RuntimeEvent(
                kind=EventKind.WARNING,
                data={"code": "invalid_stream_line", "line": _clip(line, 300)},
            )
        ]
    if not isinstance(message, dict):
        state.invalid_lines += 1
        return []
    return [
        RuntimeEvent(kind=e.kind, data=redact(e.data), at=e.at, images=e.images)
        for e in _translate(message, state)
    ]


def _translate(msg: dict[str, Any], state: StreamState) -> list[RuntimeEvent]:
    mtype = msg.get("type")
    subtype = msg.get("subtype")
    if isinstance(msg.get("session_id"), str):
        state.session_id = msg["session_id"]

    if mtype == "system" and subtype == "init":
        state.init_model = msg.get("model")
        state.permission_mode = msg.get("permissionMode")
        state.claude_code_version = msg.get("claude_code_version")
        state.api_key_source = msg.get("apiKeySource")
        servers = msg.get("mcp_servers")
        state.mcp_servers = [
            {k: s.get(k) for k in ("name", "status", "source")}
            for s in (servers if isinstance(servers, list) else [])
            if isinstance(s, dict)
        ]
        return [
            RuntimeEvent(
                kind=EventKind.STARTED,
                data={
                    "external_session_id": state.session_id,
                    "model": state.init_model,
                    "permission_mode": state.permission_mode,
                    "claude_code_version": state.claude_code_version,
                    "api_key_source": state.api_key_source,
                    "mcp_servers": state.mcp_servers,
                },
            )
        ]

    if mtype == "system" and subtype == "permission_denied":
        tool_use_id = msg.get("tool_use_id")
        denial = PermissionDenial(
            tool_name=str(msg.get("tool_name") or "unknown"),
            tool_use_id=tool_use_id,
            tool_input=redact(state.tool_inputs.get(str(tool_use_id), {})),
            reason=msg.get("decision_reason"),
        )
        state.denials[str(tool_use_id or len(state.denials))] = denial
        return [
            RuntimeEvent(
                kind=EventKind.PERMISSION_DENIED,
                data={
                    "tool_name": denial.tool_name,
                    "tool_use_id": tool_use_id,
                    "tool_input": _clip_input(denial.tool_input),
                    "reason": denial.reason,
                },
            )
        ]

    if mtype == "system" and subtype == "api_retry":
        keys = ("attempt", "max_retries", "retry_delay_ms", "error_status", "error")
        return [RuntimeEvent(kind=EventKind.API_RETRY, data={k: msg.get(k) for k in keys})]

    if mtype == "assistant":
        return _assistant(msg, state)

    if mtype == "user":
        return _user(msg, state)

    if mtype == "rate_limit_event":
        info = msg.get("rate_limit_info") or {}
        windows = {
            name: {"utilization": w.get("utilization"), "resets_at": w.get("resetsAt")}
            for name, w in (info.get("unifiedWindows") or {}).items()
            if isinstance(w, dict)
        }
        state.rate_limit = {
            "status": info.get("status"),
            "type": info.get("rateLimitType"),
            "resets_at": info.get("resetsAt"),
            "windows": windows,
        }
        return [RuntimeEvent(kind=EventKind.RATE_LIMIT, data=state.rate_limit)]

    if mtype == "system" and subtype == "task_started":
        if msg.get("task_type") != "local_bash":
            state.helpers.add(str(msg.get("task_id")))
        elif msg.get("is_backgrounded"):
            state.commands[str(msg.get("task_id"))] = str(msg.get("description") or "a command")
        return []
    if mtype == "system" and subtype in ("task_notification", "task_updated"):
        patch = msg.get("patch")
        status = patch.get("status") if isinstance(patch, dict) else msg.get("status")
        if status in _TASK_ENDED:
            state.commands.pop(str(msg.get("task_id")), None)
        if status in _TASK_ENDED and str(msg.get("task_id")) in state.helpers:
            state.helpers.discard(str(msg.get("task_id")))
            state.announced = not state.in_turn
        return []

    if mtype == "result":
        state.result = msg
        state.in_turn = state.announced = False
        if isinstance(msg.get("result"), str) and msg["result"].strip():
            state.answers.append(msg["result"])
        return [
            RuntimeEvent(
                kind=EventKind.RESULT,
                data={
                    "is_error": bool(msg.get("is_error")),
                    "subtype": subtype,
                    "terminal_reason": msg.get("terminal_reason"),
                    "num_turns": msg.get("num_turns"),
                    "duration_ms": msg.get("duration_ms"),
                    "models": state.effective_models,
                    "tokens": token_usage(msg),
                    "external_session_id": msg.get("session_id"),
                    "permission_denials": len(msg.get("permission_denials") or []),
                    "api_error_status": msg.get("api_error_status"),
                },
            )
        ]

    if mtype == "system" and subtype in ("thinking_tokens",):
        return []
    if mtype == "stream_event":
        return []
    key = f"{mtype}/{subtype}" if subtype else str(mtype)
    state.unknown_types[key] = state.unknown_types.get(key, 0) + 1
    log.debug("ignoring stream message type %s", key)
    return []


def _assistant(msg: dict[str, Any], state: StreamState) -> list[RuntimeEvent]:
    body = msg.get("message") or {}
    content = body.get("content") or []
    if msg.get("is_api_error_message") or msg.get("error"):
        text = "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
        state.api_error = {
            "error": msg.get("error"),
            "status": msg.get("api_error_status"),
            "type": msg.get("api_error_type"),
            "message": text,
        }
        return [RuntimeEvent(kind=EventKind.ERROR, data=state.api_error)]
    helper = msg.get("parent_tool_use_id") is not None
    if not helper:
        state.in_turn, state.announced = True, False
        state.context_tokens = _context_tokens(body.get("usage")) or state.context_tokens
    events: list[RuntimeEvent] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "text" and block.get("text"):
            if helper:  # its report goes to the model that asked for it
                continue
            text = str(block["text"])
            state.texts.append(text)
            events.append(
                RuntimeEvent(kind=EventKind.TEXT, data={"text": _clip(text, MAX_TEXT_CHARS)})
            )
        elif btype == "tool_use":
            tool_input = block.get("input") if isinstance(block.get("input"), dict) else {}
            tool_use_id = str(block.get("id") or "")
            state.tool_inputs[tool_use_id] = tool_input or {}
            events.append(
                RuntimeEvent(
                    kind=EventKind.TOOL_USE,
                    data={
                        "tool_use_id": tool_use_id,
                        "name": block.get("name"),
                        "input": _clip_input(tool_input),
                        "subagent": helper,
                    },
                )
            )
    return events


def _context_tokens(usage: Any) -> int | None:
    if not isinstance(usage, dict):
        return None
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    return sum(int(usage.get(k) or 0) for k in keys) or None


def _user(msg: dict[str, Any], state: StreamState) -> list[RuntimeEvent]:
    if msg.get("isSynthetic"):
        return []
    if msg.get("isReplay"):
        state.in_turn = True
        return [RuntimeEvent(kind=EventKind.MESSAGE_READ, data={"uuid": str(msg.get("uuid"))})]
    content = (msg.get("message") or {}).get("content") or []
    events: list[RuntimeEvent] = []
    web = _web_evidence(msg.get("tool_use_result"))
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == "tool_result":
            data: dict[str, Any] = {
                "tool_use_id": block.get("tool_use_id"),
                "is_error": bool(block.get("is_error")),
                "content": _clip(_tool_result_text(block.get("content")), 2_000),
            }
            data.update(web)
            events.append(
                RuntimeEvent(
                    kind=EventKind.TOOL_RESULT, data=data, images=_images(block.get("content"))
                )
            )
    return events


def _web_evidence(result: Any) -> dict[str, Any]:
    """What a WebFetch or WebSearch call actually did, from Claude Code's tool result.

    WebFetch reports the final URL, the HTTP status and the byte count; WebSearch the
    links it returned. DevFlow uses these to check which cited sources were really
    retrieved in the run (spec RES-003, RES-004).
    """
    if not isinstance(result, dict):
        return {}
    if isinstance(result.get("url"), str) and isinstance(result.get("code"), int):
        fetch = {"url": result["url"][:2_000], "code": result["code"]}
        if isinstance(result.get("bytes"), int):
            fetch["bytes"] = result["bytes"]
        return {"fetch": fetch}
    links: list[dict[str, str]] = []
    for entry in result.get("results") or []:
        items = entry.get("content") if isinstance(entry, dict) else None
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict) and isinstance(item.get("url"), str):
                links.append(
                    {"url": item["url"][:2_000], "title": str(item.get("title", ""))[:300]}
                )
    return {"links": links[:50]} if links else {}
