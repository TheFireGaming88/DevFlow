"""Parser tests against stream-json recorded from Claude Code 2.1.353 (sanitized)."""

from __future__ import annotations

from devflow.runtimes.base import EventKind, RuntimeEvent
from devflow.runtimes.claude_stream import StreamState, parse_line
from tests.conftest import CLAUDE_FIXTURES


def _parse(name: str) -> tuple[StreamState, list[RuntimeEvent]]:
    state = StreamState()
    events: list[RuntimeEvent] = []
    for line in (CLAUDE_FIXTURES / name).read_text(encoding="utf-8").splitlines():
        events.extend(parse_line(line, state))
    return state, events


def test_structured_success() -> None:
    state, events = _parse("structured_success.jsonl")
    kinds = [e.kind for e in events]
    assert kinds[0] == EventKind.STARTED
    assert kinds[-1] == EventKind.RESULT
    assert EventKind.RATE_LIMIT in kinds
    started = events[0].data
    assert started["model"] == "claude-haiku-5-5"
    assert started["api_key_source"] == "none"
    assert started["claude_code_version"] == "2.1.353"
    assert state.session_id == "00000000-0000-4000-8000-000000000001"
    assert state.result is not None and state.result["structured_output"] == {"summary": "ok"}
    assert state.effective_models == ["claude-haiku-5-5"]
    assert state.permission_denials == []
    # The synthetic structured-output reminder is not surfaced as user content.
    assert not any("structured-output-enforce" in str(e.data) for e in events)
    windows = state.rate_limit["windows"] if state.rate_limit else {}
    assert set(windows) == {"five_hour", "seven_day"}


def test_permission_denied_stream() -> None:
    state, events = _parse("permission_denied.jsonl")
    denied = [e for e in events if e.kind == EventKind.PERMISSION_DENIED]
    assert len(denied) == 1
    assert denied[0].data["tool_name"] == "Bash"
    assert denied[0].data["tool_input"]["command"] == 'python3 -c "print(41+1)"'
    denials = state.permission_denials
    assert len(denials) == 1
    assert denials[0].tool_input["command"] == 'python3 -c "print(41+1)"'
    assert denials[0].reason  # kept from the streamed event
    tool_results = [e for e in events if e.kind == EventKind.TOOL_RESULT]
    assert tool_results and tool_results[0].data["is_error"] is True


def test_invalid_model_stream() -> None:
    state, events = _parse("invalid_model.jsonl")
    errors = [e for e in events if e.kind == EventKind.ERROR]
    assert errors and errors[0].data["status"] == 404
    assert state.result is not None
    assert state.result["is_error"] is True
    # subtype says "success" even though the run failed; DevFlow must use is_error.
    assert state.result["subtype"] == "success"
    assert state.effective_models == ["not-a-real-model-xyz"]


def test_resume_stream_has_tool_result() -> None:
    state, events = _parse("resume_approved.jsonl")
    assert state.session_id == "00000000-0000-4000-8000-000000000002"
    results = [e for e in events if e.kind == EventKind.TOOL_RESULT]
    assert results[0].data["content"] == "42"
    assert state.texts[-1] == "The command printed `42`."


def test_tolerates_garbage_and_unknown_types() -> None:
    state = StreamState()
    assert parse_line("", state) == []
    warn = parse_line("not json", state)
    assert warn[0].kind == EventKind.WARNING and state.invalid_lines == 1
    assert parse_line('{"type": "brand_new_type", "x": 1}', state) == []
    assert state.unknown_types == {"brand_new_type": 1}
    assert parse_line("[1, 2]", state) == []


def test_events_are_redacted() -> None:
    state = StreamState()
    line = (
        '{"type":"assistant","message":{"content":[{"type":"text",'
        '"text":"key sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA here"}]}}'
    )
    events = parse_line(line, state)
    assert "sk-ant-api03-AAAA" not in str(events[0].data)
