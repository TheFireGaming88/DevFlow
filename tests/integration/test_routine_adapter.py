"""Routine trigger adapter against a local server implementing the documented contract.

Contract (platform.claude.com/docs/en/api/claude-code/routines-fire, read 2026-12-20):
POST /v1/claude_code/routines/{id}/fire with Bearer token, anthropic-version header and
{"text": ...}; 200 -> {"type": "routine_fire", "claude_code_session_id", ...}; errors use
the standard Anthropic error envelope; 429 carries Retry-After.
"""

from __future__ import annotations

import json
import threading
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from devflow.config.settings import RoutineProfile
from devflow.errors import UnsupportedOptionError
from devflow.runtimes.base import EventKind, RunRequest, RuntimeEvent
from devflow.runtimes.claude_routine import MAX_TEXT_CHARS, ClaudeRoutineAdapter

TOKEN = "sk-ant-oat01-" + "T" * 40


class _Handler(BaseHTTPRequestHandler):
    server: Any

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.server.requests.append(
            {"path": self.path, "headers": dict(self.headers.items()), "body": body}
        )
        status, payload, headers = self.server.reply
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[HTTPServer]:
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    httpd.requests = []  # type: ignore[attr-defined]
    httpd.reply = (200, {}, {})  # type: ignore[attr-defined]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def _adapter(server: HTTPServer, **profile: Any) -> ClaudeRoutineAdapter:
    host, port = server.server_address[:2]
    no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return ClaudeRoutineAdapter(
        RoutineProfile(
            name="nightly",
            routine_id="trig_01ABCDEF",
            token_ref="env:TEST_ROUTINE_TOKEN",
            api_base=f"http://{host}:{port}",
            **profile,
        ),
        secret_resolver=lambda ref: TOKEN,
        opener=no_proxy.open,
    )


def _fire(adapter: ClaudeRoutineAdapter, text: str = "do the thing"):
    events: list[RuntimeEvent] = []
    result = adapter.execute(adapter.validate(RunRequest(prompt=text)), events.append)
    return result, events


def test_fire_success(server: HTTPServer) -> None:
    server.reply = (  # type: ignore[attr-defined]
        200,
        {
            "type": "routine_fire",
            "claude_code_session_id": "session_01XYZ",
            "claude_code_session_url": "https://claude.ai/code/session_01XYZ",
        },
        {},
    )
    result, events = _fire(_adapter(server))
    assert result.status == "dispatched"
    assert result.external_session_id == "session_01XYZ"
    assert result.external_url == "https://claude.ai/code/session_01XYZ"
    assert events[0].kind == EventKind.DISPATCHED
    req = server.requests[0]  # type: ignore[attr-defined]
    assert req["path"] == "/v1/claude_code/routines/trig_01ABCDEF/fire"
    assert req["body"] == {"text": "do the thing"}
    headers = {k.lower(): v for k, v in req["headers"].items()}
    assert headers["authorization"] == f"Bearer {TOKEN}"
    assert headers["anthropic-version"] == "2026-10-21"
    assert headers["content-type"] == "application/json"


@pytest.mark.parametrize(
    ("status", "etype", "hint"),
    [
        (400, "invalid_request_error", "paused"),
        (401, "authentication_error", "revoked"),
        (403, "permission_error", "not allowed"),
        (404, "not_found_error", "routine not found"),
        (500, "api_error", "Anthropic API error"),
        (503, "overloaded_error", "overloaded"),
    ],
)
def test_fire_errors_are_mapped(server: HTTPServer, status: int, etype: str, hint: str) -> None:
    server.reply = (  # type: ignore[attr-defined]
        status,
        {"type": "error", "error": {"type": etype, "message": "nope"}},
        {},
    )
    result, events = _fire(_adapter(server))
    assert result.status == "failed"
    assert result.error_type == etype
    assert hint in (result.error or "")
    assert events[0].kind == EventKind.ERROR
    assert len(server.requests) == 1  # type: ignore[attr-defined]  # never retried


def test_rate_limit_reports_retry_after_without_retrying(server: HTTPServer) -> None:
    server.reply = (  # type: ignore[attr-defined]
        429,
        {"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}},
        {"Retry-After": "120"},
    )
    result, _ = _fire(_adapter(server))
    assert result.status == "failed"
    assert result.metrics["retry_after"] == "120"
    assert "retry after 120 seconds" in (result.error or "")
    assert len(server.requests) == 1  # type: ignore[attr-defined]


def test_network_failure_warns_about_duplicate_fires() -> None:
    adapter = ClaudeRoutineAdapter(
        RoutineProfile(
            name="x",
            routine_id="trig_1",
            token_ref="env:T",
            api_base="http://127.0.0.1:9",
            timeout_seconds=2,
        ),
        secret_resolver=lambda ref: TOKEN,
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({})).open,
    )
    result, _ = _fire(adapter)
    assert result.status == "failed" and result.error_type == "network"
    assert "check claude.ai before firing again" in (result.error or "")


def test_validation_limits(server: HTTPServer) -> None:
    adapter = _adapter(server, declared_model="sonnet", declared_effort="high")
    with pytest.raises(UnsupportedOptionError, match="fixed in the routine"):
        adapter.validate(RunRequest(prompt="x", model="opus"))
    with pytest.raises(UnsupportedOptionError, match="fixed in the routine"):
        adapter.validate(RunRequest(prompt="x", effort="low"))
    with pytest.raises(UnsupportedOptionError, match="at most"):
        adapter.validate(RunRequest(prompt="x" * (MAX_TEXT_CHARS + 1)))
    with pytest.raises(UnsupportedOptionError, match="structured output"):
        adapter.validate(RunRequest(prompt="x", output_schema={"type": "object"}))
    with pytest.raises(UnsupportedOptionError, match="resuming"):
        adapter.validate(RunRequest(prompt="x", resume_session_id="s"))
    run = adapter.validate(RunRequest(prompt="x" * MAX_TEXT_CHARS, model="sonnet"))
    assert run.model == "sonnet" and run.model_status == "fixed_by_profile"


def test_describe_without_token_and_never_contacts_api(server: HTTPServer) -> None:
    adapter = ClaudeRoutineAdapter(
        RoutineProfile(name="x", routine_id="trig_1", token_ref="env:MISSING_TOKEN_VAR"),
    )
    status = adapter.describe()
    assert not status.available and "not set" in status.detail
    ok = _adapter(server).describe()
    assert ok.available and ok.capabilities.streaming is False
    assert ok.capabilities.result_retrieval == "external"
    assert server.requests == []  # type: ignore[attr-defined]


def test_cleanup_requires_user_action(server: HTTPServer) -> None:
    server.reply = (  # type: ignore[attr-defined]
        200,
        {"claude_code_session_id": "s1", "claude_code_session_url": "https://x/s1"},
        {},
    )
    adapter = _adapter(server)
    result, _ = _fire(adapter)
    report = adapter.cleanup(result)
    assert report.removed == []
    assert "no supported API" in report.user_action_required[0]
