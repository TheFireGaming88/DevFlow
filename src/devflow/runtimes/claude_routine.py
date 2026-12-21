"""Claude Code cloud scheduled task ("routine") API trigger.

Documented interface (experimental research preview):
``POST {api_base}/v1/claude_code/routines/{routine_id}/fire``
(https://platform.claude.com/docs/en/api/claude-code/routines-fire,
https://code.claude.com/docs/en/routines). Each fire starts a new Claude Code cloud
session on the user's plan and returns its id and URL.

What this interface does not offer, and DevFlow therefore does not pretend to do:
no streaming, no status or result endpoint, no idempotency key, no per-fire model or
effort choice (they are saved with the routine on claude.ai). Results come back
through the repository (a branch the routine pushes) or the claude.ai session page.
DevFlow never retries a fire automatically, because a retry could start a second
cloud session.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from devflow import __version__
from devflow.config.secrets import resolve_secret
from devflow.config.settings import RoutineProfile
from devflow.core.logging_setup import get_logger
from devflow.core.redaction import redact_text
from devflow.errors import ConfigError, RuntimeUnavailableError, UnsupportedOptionError
from devflow.runtimes.base import (
    CancelToken,
    Capabilities,
    CleanupReport,
    EventKind,
    EventSink,
    RunRequest,
    RunResult,
    RuntimeEvent,
    RuntimeStatus,
    ValidatedRun,
)
from devflow.runtimes.model_catalog import CLAUDE_MODALITIES

log = get_logger("runtimes.claude_routine")

KIND = "claude_code_routine"
MAX_TEXT_CHARS = 65_536
BETA_HEADER = "experimental-cc-routine-2026-04-01"

_ERROR_HINTS = {
    400: "the request was rejected (unsupported anthropic-version, text too long, or the "
    "routine is paused)",
    401: "the trigger token is invalid or was revoked; generate a new one for this routine "
    "on claude.ai",
    403: "the token is not allowed to fire this routine, or your plan does not include it",
    404: "routine not found; check routine_id",
    429: "rate limited (30 fires per hour per routine, 100 per hour per account)",
    500: "Anthropic API error",
    503: "Anthropic API overloaded",
}

Opener = Callable[..., Any]


def adapter_name(profile: RoutineProfile) -> str:
    return f"routine:{profile.name}"


class ClaudeRoutineAdapter:
    kind = KIND

    def __init__(
        self,
        profile: RoutineProfile,
        *,
        secret_resolver: Callable[[str], str | None] = resolve_secret,
        opener: Opener = urllib.request.urlopen,
    ) -> None:
        self.profile = profile
        self.name = adapter_name(profile)
        self._resolve = secret_resolver
        self._open = opener

    def capabilities(self) -> Capabilities:
        return Capabilities(
            streaming=False,
            model_selection="fixed_by_profile",
            effort_selection="fixed_by_profile",
            structured_output=False,
            approvals="none",
            resume=False,
            cancel=False,
            result_retrieval="external",
            modalities=dict(CLAUDE_MODALITIES),
            billing="your Claude plan (cloud session started by the routine)",
            notes=[
                "Experimental Anthropic interface (research preview); it may change.",
                "Model, effort, repository and environment are fixed in the routine's "
                "saved configuration on claude.ai.",
                "DevFlow cannot read the session's output; review it on claude.ai or in the "
                "branch the routine pushes.",
                "Cloud sessions run in auto permission mode; approvals happen on claude.ai.",
            ],
        )

    def _token(self) -> str:
        try:
            token = self._resolve(self.profile.token_ref)
        except ConfigError as exc:
            raise RuntimeUnavailableError(f"{self.name}: {exc}") from exc
        if not token:
            raise RuntimeUnavailableError(
                f"{self.name}: trigger token {self.profile.token_ref!r} is not set"
            )
        return token

    def describe(self, *, refresh: bool = False) -> RuntimeStatus:
        warnings = []
        if self.profile.declared_model or self.profile.declared_effort:
            warnings.append(
                "declared model/effort come from your config and cannot be verified through "
                "the trigger token"
            )
        try:
            self._token()
        except RuntimeUnavailableError as exc:
            return RuntimeStatus(
                name=self.name,
                kind=KIND,
                available=False,
                detail=str(exc),
                capabilities=self.capabilities(),
                warnings=warnings,
            )
        return RuntimeStatus(
            name=self.name,
            kind=KIND,
            available=True,
            detail=(
                f"trigger token found for {self.profile.routine_id}; not contacted (firing "
                "starts a cloud session)"
            ),
            auth={"token_ref": self.profile.token_ref.split(":", 1)[0] + ":***"},
            capabilities=self.capabilities(),
            warnings=warnings,
        )

    def validate(self, request: RunRequest) -> ValidatedRun:
        p = self.profile
        if request.model and request.model != p.declared_model:
            raise UnsupportedOptionError(
                f"{self.name}: the model is fixed in the routine's saved configuration "
                f"(declared: {p.declared_model or 'not declared'}); change it on claude.ai"
            )
        if request.effort and request.effort != p.declared_effort:
            raise UnsupportedOptionError(
                f"{self.name}: the effort level is fixed in the routine's saved configuration "
                f"(declared: {p.declared_effort or 'not declared'}); change it on claude.ai"
            )
        if request.resume_session_id or request.extra_allowed_tools:
            raise UnsupportedOptionError(
                f"{self.name}: resuming sessions and granting tools are not available through "
                "the trigger; continue on claude.ai"
            )
        if request.tools is not None:
            raise UnsupportedOptionError(
                f"{self.name}: tools are fixed by the routine's environment on claude.ai"
            )
        if request.mcp_servers:
            raise UnsupportedOptionError(
                f"{self.name}: MCP servers come from the routine's environment on claude.ai"
            )
        if request.add_dirs:
            raise UnsupportedOptionError(
                f"{self.name}: a cloud session cannot read files on this machine, such as "
                "attachments; use a local runtime such as claude-cli"
            )
        if request.output_schema is not None:
            raise UnsupportedOptionError(
                f"{self.name}: structured output cannot be requested through the trigger"
            )
        if len(request.prompt) > MAX_TEXT_CHARS:
            raise UnsupportedOptionError(
                f"{self.name}: text is {len(request.prompt)} characters; the trigger accepts "
                f"at most {MAX_TEXT_CHARS}"
            )
        return ValidatedRun(
            request=request,
            model=p.declared_model,
            effort=p.declared_effort,
            model_status="fixed_by_profile",
            effort_status="fixed_by_profile",
        )

    def fire_url(self) -> str:
        base = self.profile.api_base.rstrip("/")
        return f"{base}/v1/claude_code/routines/{self.profile.routine_id}/fire"

    def execute(
        self, run: ValidatedRun, on_event: EventSink, cancel: CancelToken | None = None
    ) -> RunResult:
        token = self._token()
        body = json.dumps({"text": run.request.prompt}).encode("utf-8")
        request = urllib.request.Request(
            self.fire_url(),
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "anthropic-version": self.profile.anthropic_version,
                "anthropic-beta": BETA_HEADER,
                "Content-Type": "application/json",
                "User-Agent": f"devflow/{__version__}",
            },
        )
        base: dict[str, Any] = {
            "runtime": self.name,
            "requested_model": run.model,
            "requested_effort": run.effort,
        }
        try:
            with self._open(request, timeout=self.profile.timeout_seconds) as response:
                payload = _json(response.read())
        except urllib.error.HTTPError as exc:
            return self._http_error(exc, base, on_event)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            message = (
                f"could not confirm the fire: {redact_text(str(exc))}. The request may or may "
                "not have reached Anthropic; check claude.ai before firing again, because a "
                "second fire starts a second session."
            )
            on_event(RuntimeEvent(kind=EventKind.ERROR, data={"message": message}))
            return RunResult(status="failed", error=message, error_type="network", **base)
        session_id = payload.get("claude_code_session_id")
        url = payload.get("claude_code_session_url")
        if not isinstance(session_id, str) or not session_id:
            message = "fire returned success without a session id"
            on_event(RuntimeEvent(kind=EventKind.ERROR, data={"message": message}))
            return RunResult(status="failed", error=message, error_type="bad_response", **base)
        on_event(
            RuntimeEvent(
                kind=EventKind.DISPATCHED,
                data={"external_session_id": session_id, "url": url, "routine": self.name},
            )
        )
        return RunResult(
            status="dispatched",
            external_session_id=session_id,
            external_url=url if isinstance(url, str) else None,
            warnings=[
                "DevFlow cannot read this cloud session's output; review it at the URL above."
            ],
            **base,
        )

    def _http_error(
        self, exc: urllib.error.HTTPError, base: dict[str, Any], on_event: EventSink
    ) -> RunResult:
        payload = _json(exc.read() if exc.fp is not None else b"")
        raw_error = payload.get("error")
        error: dict[str, Any] = raw_error if isinstance(raw_error, dict) else {}
        api_type = str(error.get("type") or f"http_{exc.code}")
        api_message = redact_text(str(error.get("message") or ""))
        hint = _ERROR_HINTS.get(exc.code, "unexpected response")
        message = f"HTTP {exc.code} {api_type}: {hint}"
        if api_message:
            message += f" ({api_message})"
        data: dict[str, Any] = {"status": exc.code, "type": api_type, "message": message}
        retry_after = exc.headers.get("Retry-After") if exc.headers else None
        if retry_after:
            data["retry_after"] = retry_after
            message += f"; retry after {retry_after} seconds"
        on_event(RuntimeEvent(kind=EventKind.ERROR, data=data))
        result_metrics: dict[str, Any] = {"http_status": exc.code}
        if retry_after:
            result_metrics["retry_after"] = retry_after
        return RunResult(
            status="failed", error=message, error_type=api_type, metrics=result_metrics, **base
        )

    def cleanup(self, result: RunResult) -> CleanupReport:
        if result.external_session_id is None:
            return CleanupReport()
        where = result.external_url or "claude.ai/code"
        return CleanupReport(
            retained=[f"cloud session {result.external_session_id}"],
            user_action_required=[
                f"Archive or delete the cloud session on claude.ai when finished ({where}); "
                "there is no supported API for it."
            ],
        )


def _json(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}
