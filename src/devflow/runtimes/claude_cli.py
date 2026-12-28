"""Claude Code CLI runtime: runs the user's own, unmodified ``claude`` binary headless.

Supported interface: ``claude -p --output-format stream-json --verbose``
(https://code.claude.com/docs/en/headless). DevFlow never reads, copies, or stores
Claude credentials; the user signs in to the CLI with Anthropic's own flow, and the
CLI uses that login. In ``subscription`` billing mode DevFlow removes API-key
variables from the child environment and stops any run whose CLI reports that it is
using an API key, so a run is never silently billed to the API.

MCP: in print mode Claude Code starts a project's ``.mcp.json`` servers without
asking (verified with 2.1.353). Under the default ``mcp = "approved"`` policy DevFlow
passes ``--strict-mcp-config`` and only the servers approved in DevFlow, and stops a
run whose init still lists a server from project, local or user configuration.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any, Literal

from devflow.config.settings import PERMISSION_MODES, ClaudeCliSettings
from devflow.core import processes
from devflow.core.logging_setup import get_logger
from devflow.core.processes import interrupt as interrupt_process
from devflow.core.processes import kill_tree, launch_command, no_window
from devflow.core.redaction import redact_text
from devflow.errors import RuntimeUnavailableError, UnsupportedOptionError
from devflow.mcp.approval_server import PROMPT_TOOL
from devflow.mcp.approval_server import SERVER as APPROVAL_SERVER
from devflow.runtimes import model_catalog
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
from devflow.runtimes.claude_stream import StreamState, parse_line, token_usage
from devflow.runtimes.usage import is_reached

log = get_logger("runtimes.claude_cli")

NAME = "claude-cli"
KIND = "claude_code_cli"

# Flags DevFlow relies on; probed from `claude --help` before the runtime is used.
REQUIRED_FLAGS = (
    "--print",
    "--output-format",
    "--verbose",
    "--model",
    "--effort",
    "--permission-mode",
    "--permission-prompts",
    "--allowedTools",
    "--disallowedTools",
    "--resume",
    "--json-schema",
    "--append-system-prompt",
)
# Needed for the default MCP policy (mcp = "approved").
MCP_FLAGS = ("--strict-mcp-config", "--mcp-config")
# Tools that open a dialog; in a run nobody sees one.
DIALOG_TOOLS = ("AskUserQuestion", "EnterPlanMode", "ExitPlanMode")
# Used only when [claude_cli] fallback_models is set.
FALLBACK_FLAG = "--fallback-model"
# Used when the installed version has them.
LIVE_FLAGS = ("--input-format", "--replay-user-messages")
WORKERS_FLAG = "--agents"
SYSTEM_FLAG = "--system-prompt"
COMPACT_FLAG = "--autocompact"
SHARED_PROMPT_FLAG = "--exclude-dynamic-system-prompt-sections"

# What Claude Code offers for its own terminal sessions and a DevFlow task never uses. Their
# descriptions go with every request: without them, the memory instructions and the git
# instructions a request starts at 13,300 tokens instead of 19,900 (measured, 2.1.355).
UNUSED_TOOLS = (
    "CronCreate",
    "CronDelete",
    "CronList",
    "DesignSync",
    "EnterWorktree",
    "ExitWorktree",
    "Monitor",
    "PushNotification",
    "RemoteTrigger",
    "ReportFindings",
    "SavePlugin",
    "ScheduleWakeup",
    "Workflow",
)
# A run ends when its work is done, never because a clock ran out.
# https://code.claude.com/docs/en/env-vars
CHILD_ENV = {
    "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0",  # wait for its subagents, however long
    "CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT": "0",  # a build in Studio or a render in Maya
    "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0",  # nor go on without its result
    "MCP_TIMEOUT": "60000",  # a virus scanner can hold a program's first start for long
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",  # DevFlow keeps the project's memory
}
AUTO, ACCEPT_EDITS = "auto", "acceptEdits"
HELD_SECONDS = 30.0  # how long a run stays open for a turn that was announced
# Claude Code's MCP configuration scopes (https://code.claude.com/docs/en/mcp).
# Servers passed with --mcp-config report source "dynamic".
MCP_CONFIG_SOURCES = ("project", "local", "user")

# Variables that make the CLI bill an API account or another provider instead of the
# user's Claude login.
API_BILLING_VARS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)
# Overrides --effort when set (model-config docs, effort precedence).
EFFORT_ENV_VAR = "CLAUDE_CODE_EFFORT_LEVEL"

LEFTOVER_SECONDS = 3.0  # how long to read on once claude itself has ended
INTERRUPT_GRACE_SECONDS = 5.0  # it takes 0.1 s, also on Windows and while it still starts
# Claude Code waits up to 30 s for the applications it connects to before its first line.
WAITING_SECONDS = 8.0  # then the user is told what it waits for
START_SECONDS = 180.0  # nothing at all by then: it will not come
PROBE_TIMEOUT_SECONDS = 20.0
STDERR_TAIL_LINES = 200

_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+)")

# What Claude Code says when a sign-in is missing or over, and when the plan's limit is
# reached (https://code.claude.com/docs/en/errors, read 2026-12-22). Its advice, /login,
# is a command of its terminal interface and does not exist in DevFlow.
_SIGNED_OUT_RE = re.compile(
    r"Please run /login|^Not logged in|^Login expired|OAuth token (?:revoked|has expired)"
    r"|token has expired|401 Invalid authentication credentials|^Authentication required"
    r"|Please login again",
    re.IGNORECASE,
)
# The session to go on with is not there any more, or belongs to another account.
_NO_SESSION_RE = re.compile(
    r"No conversation found with session ID|This session was started with", re.IGNORECASE
)
# "You've hit your limit", "... your session limit", "... your org's monthly spend limit",
# "usage limit reached", "You're out of extra usage" (Claude Code 2.1.358).
_LIMIT_RE = re.compile(
    r"hit your (?:[\w'\u2019-]+ ){0,4}limit|usage limit (?:reached|exceeded)|reached your "
    r"(?:[\w-]+ ){0,4}limit|out of (?:extra )?usage",
    re.IGNORECASE,
)
# Claude Code gives up when the context is full again right after each of three summaries.
_REFILLED = "rapid_refill_breaker"
_REFILLED_RE = re.compile(r"autocompact is thrashing", re.IGNORECASE)
CONTEXT_FULL = (
    "Claude's working memory was full again right after each summary, also with more room. "
    "Ask for the work in smaller parts."
)
SIGN_IN_AGAIN = (
    "Claude Code is not signed in any more. Sign in again (System page, or `claude auth login` "
    "in a terminal), then send the request again."
)
NO_AUTO = (
    "Auto mode is not available with this plan or model: DevFlow goes on in acceptEdits, so "
    "Claude edits files by itself and asks before other actions."
)
STILL_RUNNING = (
    "Claude has answered, and waits for a command it left running in the background; stop the "
    "task to end it: "
)
PLAN_LIMIT = (
    "The usage limit of your Claude plan is reached. Send the request again after it resets."
)

UPDATING = "Claude Code is being updated; the work starts as soon as that is done."
NEVER_STARTED = (
    "Claude Code was started and was not ready after {minutes} minutes, so DevFlow ended it. "
    "Send the request again; if it happens again, restart {what} and try once more."
)

Runner = Callable[..., subprocess.CompletedProcess[str]]


def _probe_run(
    command: list[str], *, timeout: float, env: Mapping[str, str]
) -> subprocess.CompletedProcess[str]:
    done = processes.run(command, timeout=timeout, env=env)
    out, err = (
        data.decode("utf-8", errors="replace").replace("\r\n", "\n")
        for data in (done.stdout, done.stderr)
    )
    return subprocess.CompletedProcess(command, done.returncode, out, err)


def _lines_while_running(proc: subprocess.Popen[str]) -> Iterator[str]:
    """The lines ``proc`` prints, until its output ends or it has been gone for a while.

    A program Claude started (a development server, say) can outlive it and hold the same
    output open; reading to the end would then wait for that program instead."""
    lines: queue.Queue[str | None] = queue.Queue()

    def read() -> None:
        assert proc.stdout is not None
        with contextlib.suppress(OSError, ValueError):
            for line in proc.stdout:
                lines.put(line)
        lines.put(None)

    threading.Thread(target=read, name="devflow-claude-stdout", daemon=True).start()
    gone_at: float | None = None
    while True:
        if gone_at is None and proc.poll() is not None:
            gone_at = time.monotonic()
        try:
            line = lines.get(timeout=0.5)
        except queue.Empty:
            if gone_at is not None and time.monotonic() - gone_at > LEFTOVER_SECONDS:
                log.warning("claude ended, but a program it started keeps its output open")
                return
            continue
        if line is None:
            return
        yield line


def _never_ran(run: ValidatedRun, cancel: CancelToken) -> RunResult:
    return RunResult(
        status="cancelled",
        runtime=NAME,
        requested_model=run.model,
        requested_effort=run.effort,
        error=cancel.reason,
        error_type="cancelled",
    )


class ClaudeCliAdapter:
    name = NAME
    kind = KIND

    def __init__(
        self,
        settings: ClaudeCliSettings,
        *,
        base_env: Mapping[str, str] | None = None,
        run_probe: Runner = _probe_run,
    ) -> None:
        self.settings = settings
        self._base_env = dict(os.environ if base_env is None else base_env)
        self._run_probe = run_probe
        self._status: RuntimeStatus | None = None
        self._help: str | None = None  # `claude --help`, known after describe()
        self._no_auto: set[str | None] = set()  # models that refused auto mode
        self._chosen: str | None = None  # the copy describe() found fit for use
        self.updating = threading.Event()  # set while claude_update replaces the program

    # --- discovery -------------------------------------------------------------

    def capabilities(self) -> Capabilities:
        billing = (
            "your Claude plan, through your own `claude` login (API-key variables removed)"
            if self.settings.billing_mode == "subscription"
            else "whatever credentials the CLI finds, including API keys (billing_mode=api_key)"
        )
        return Capabilities(
            streaming=True,
            model_selection="per_run",
            effort_selection="per_run",
            structured_output=True,
            approvals="deny_and_resume",
            inline_approvals=self.settings.approvals == "inline",
            resume=True,
            live_messages=self._has(*LIVE_FLAGS),
            workers=self._has(WORKERS_FLAG),
            cancel=True,
            result_retrieval="inline",
            billing=billing,
            mcp="devflow" if self.settings.mcp == "approved" else "runtime",
            local_files=True,
            skills=True,
            runs_on_host=True,
            modalities=dict(model_catalog.CLAUDE_MODALITIES),
            notes=[
                "Runs on the machine where DevFlow runs; the CLI must be installed and "
                "signed in there.",
                "The CLI does not report the effective effort level; admin caps can lower "
                "it silently.",
            ],
        )

    def resolve_executable(self) -> str | None:
        found = self._installed()
        if self._chosen in found:
            return self._chosen
        return found[0] if found else None

    def _installed(self) -> list[str]:
        """Every copy of the CLI DevFlow may use, the one on PATH first."""
        exe = self.settings.executable
        if os.path.sep in exe or (os.altsep and os.altsep in exe):
            return [exe] if Path(exe).is_file() else []
        found = [shutil.which(exe, path=self._base_env.get("PATH")), self._native_install(exe)]
        return list(dict.fromkeys(f for f in found if f))

    def _native_install(self, exe: str) -> str | None:
        """Where Claude Code's own installer puts it, when that folder is not on PATH yet.

        https://code.claude.com/docs/en/setup names ``~/.local/bin`` for every system.
        """
        user = self._base_env.get("USERPROFILE" if sys.platform == "win32" else "HOME")
        if not user or exe != "claude":
            return None
        name = "claude.exe" if sys.platform == "win32" else "claude"
        path = Path(user) / ".local" / "bin" / name
        return str(path) if path.is_file() and os.access(path, os.X_OK) else None

    def _probe(self, exe: str, *args: str) -> subprocess.CompletedProcess[str]:
        return self._run_probe(
            [*launch_command(exe), *args],
            timeout=PROBE_TIMEOUT_SECONDS,
            env=self.child_env(effort_requested=False),
        )

    def describe(self, *, refresh: bool = False) -> RuntimeStatus:
        if self._status is not None and not refresh:
            return self._status
        caps = self.capabilities()
        if not self.settings.enabled:
            self._status = RuntimeStatus(
                name=NAME,
                kind=KIND,
                available=False,
                detail="disabled in config",
                capabilities=caps,
            )
            return self._status
        installed = self._installed()
        if not installed:
            self._status = RuntimeStatus(
                name=NAME,
                kind=KIND,
                available=False,
                problem="missing",
                detail=(
                    f"Claude Code CLI {self.settings.executable!r} not found on PATH. Install "
                    "it and sign in with `claude auth login` on this machine."
                ),
                capabilities=caps,
            )
            return self._status
        warnings: list[str] = []
        required = REQUIRED_FLAGS + (MCP_FLAGS if self.settings.mcp == "approved" else ())
        # An old copy on PATH (npm, WinGet) must not hide the current one that Claude
        # Code's installer put in the user's folder.
        looked: list[tuple[str, str | None, list[str], str]] = []
        failure = ""
        for exe in installed:
            try:
                version_text = self._probe(exe, "--version").stdout or ""
                help_text = self._probe(exe, "--help").stdout or ""
            except (OSError, subprocess.TimeoutExpired) as exc:
                failure = failure or f"could not run {exe}: {exc}"
                continue
            match = _VERSION_RE.search(version_text)
            missing = [f for f in required if f not in help_text]
            looked.append((exe, match.group(1) if match else None, missing, help_text))
            if not missing:
                break
        auth: dict[str, Any] = {}
        if looked:
            exe, version, missing, help_text = min(looked, key=lambda x: len(x[2]))
            try:
                auth = _parse_auth(self._probe(exe, "auth", "status", "--json").stdout)
            except (OSError, subprocess.TimeoutExpired) as exc:
                failure, looked = f"could not run {exe}: {exc}", []
        if not looked:
            self._status = RuntimeStatus(
                name=NAME,
                kind=KIND,
                available=False,
                problem="no_answer",
                detail=failure,
                capabilities=caps,
            )
            return self._status
        self._chosen = exe
        self._help = help_text
        caps = self.capabilities()
        if self.settings.fallback_models and FALLBACK_FLAG not in help_text:
            warnings.append(
                f"fallback_models is set but CLI {version or '?'} has no {FALLBACK_FLAG}; "
                "runs go without a fallback"
            )
        problem: Literal["outdated", "signed_out"] | None = None
        detail = "ready"
        if missing:
            problem = "outdated"
            detail = (
                f"Claude Code {version or '?'} is too old for DevFlow; install the current "
                f"version (missing: {', '.join(missing)})"
            )
        elif not auth.get("loggedIn"):
            problem = "signed_out"
            detail = "Claude Code CLI is not signed in; run `claude auth login` yourself."
        if self.settings.billing_mode == "subscription":
            present = [v for v in API_BILLING_VARS if self._base_env.get(v)]
            if present:
                warnings.append(
                    f"{', '.join(present)} set in DevFlow's environment; removed for CLI runs "
                    "(billing_mode=subscription)."
                )
        self._status = RuntimeStatus(
            name=NAME,
            kind=KIND,
            available=problem is None,
            problem=problem,
            detail=detail,
            version=version,
            auth={k: auth.get(k) for k in ("loggedIn", "authMethod", "apiProvider")},
            capabilities=caps,
            warnings=warnings,
        )
        return self._status

    # --- validation ------------------------------------------------------------

    def validate(self, request: RunRequest) -> ValidatedRun:
        warnings: list[str] = []
        model = request.model or self.settings.default_model
        effort = request.effort or self.settings.default_effort
        if effort is not None and effort not in model_catalog.EFFORT_LEVELS:
            raise UnsupportedOptionError(
                f"effort {effort!r} is not a Claude Code effort level "
                f"({', '.join(model_catalog.EFFORT_LEVELS)})"
            )
        effort_status: Any = "runtime_default"
        if effort is not None:
            effort_status = "requested"
            if model is None:
                warnings.append(
                    "no model selected: the CLI default model applies, and DevFlow cannot "
                    "check in advance that it supports this effort level"
                )
                effort_status = "unknown_support"
            else:
                info = model_catalog.lookup(model)
                if info.effort_levels is None:
                    effort_status = "unknown_support"
                    warnings.append(
                        f"DevFlow's model table ({model_catalog.CATALOG_DATE}) does not list "
                        f"effort support for {model!r}; Claude Code ignores unsupported levels "
                        "silently"
                    )
                elif effort not in info.effort_levels:
                    raise UnsupportedOptionError(
                        f"model {model!r} does not support effort {effort!r}; supported: "
                        f"{', '.join(info.effort_levels)}"
                    )
        if (
            model is not None
            and model_catalog.lookup(model).family is None
            and model.lower() not in model_catalog.ALIASES
        ):
            warnings.append(
                f"model {model!r} is not a recognized alias or Claude model id; the CLI "
                "will reject it if it does not exist"
            )
        mode = request.permission_mode or self.settings.permission_mode
        if mode not in PERMISSION_MODES:
            raise UnsupportedOptionError(f"unknown permission mode {mode!r}")
        if mode == "bypassPermissions" and not self.settings.allow_bypass_permissions:
            raise UnsupportedOptionError(
                "permission_mode=bypassPermissions requires allow_bypass_permissions = true "
                "in [claude_cli]; it lets Claude run every tool without approval"
            )
        fallbacks = self._fallbacks(model, warnings)
        if request.cwd is not None and not request.cwd.is_dir():
            raise UnsupportedOptionError(f"working directory {request.cwd} does not exist")
        if request.output_schema is not None and request.output_schema.get("type") != "object":
            raise UnsupportedOptionError("output schema must be a JSON Schema of type 'object'")
        if request.mcp_servers and self.settings.mcp == "claude_config":
            warnings.append(
                'mcp = "claude_config": the servers approved in DevFlow are not passed; '
                "Claude Code uses its own MCP configuration"
            )
        return ValidatedRun(
            request=request,
            model=model,
            effort=effort,
            model_status="verified_after_run" if model else "runtime_default",
            effort_status=effort_status,
            fallback_models=fallbacks,
            warnings=warnings,
        )

    def _fallbacks(self, model: str | None, warnings: list[str]) -> list[str]:
        """The configured fallback models this run can pass, in order."""
        if not self.settings.fallback_models:
            return []
        if self._help is None:
            self.describe()  # probes `claude --help` once
        if not self._has(FALLBACK_FLAG):
            return []
        out: list[str] = []
        for name in self.settings.fallback_models:
            if name == model or name in out:
                continue
            if (
                model_catalog.lookup(name).family is None
                and name.lower() not in model_catalog.ALIASES
            ):
                warnings.append(
                    f"fallback model {name!r} is not a recognized alias or Claude model id; "
                    "the CLI will reject it if it does not exist"
                )
            out.append(name)
        return out

    # --- execution -------------------------------------------------------------

    def child_env(self, *, effort_requested: bool) -> dict[str, str]:
        env = dict(self._base_env)
        if self.settings.billing_mode == "subscription":
            for var in API_BILLING_VARS:
                env.pop(var, None)
        if effort_requested:
            env.pop(EFFORT_ENV_VAR, None)
        for name, value in CHILD_ENV.items():
            env.setdefault(name, value)
        return env

    def _has(self, *flags: str) -> bool:
        """Whether the installed Claude Code knows these optional flags."""
        return self._help is not None and all(f in self._help for f in flags)

    def _live(self, request: RunRequest) -> bool:
        return request.live and self._has(*LIVE_FLAGS)

    def build_command(
        self,
        run: ValidatedRun,
        exe: str,
        mcp_config_path: Path | None = None,
        *,
        mode: str | None = None,
    ) -> list[str]:
        req = run.request
        cmd = [*launch_command(exe), "--print", "--output-format", "stream-json", "--verbose"]
        if self._live(req):
            cmd += ["--input-format", "stream-json", "--replay-user-messages"]
        # A small call has its own instructions and no tools: nothing below applies to it.
        works = req.system_prompt is None
        if works:
            cmd += ["--settings", json.dumps({"includeGitInstructions": False})]
            if self._has(SHARED_PROMPT_FLAG):
                cmd.append(SHARED_PROMPT_FLAG)
            compact = self.settings.compact_at_tokens
            if compact and self._has(COMPACT_FLAG) and "[1m]" not in (run.model or ""):
                cmd += [COMPACT_FLAG, str(compact + req.more_context)]
            if req.workers and self._has(WORKERS_FLAG):
                cmd += [WORKERS_FLAG, json.dumps(req.workers, separators=(",", ":"))]
        if self.settings.mcp == "approved":
            cmd.append("--strict-mcp-config")
        if mcp_config_path is not None:
            cmd += ["--mcp-config", str(mcp_config_path)]
        if run.model:
            cmd += ["--model", run.model]
        if run.fallback_models:
            cmd += [FALLBACK_FLAG, ",".join(run.fallback_models)]
        if run.effort:
            cmd += ["--effort", run.effort]
        if req.add_dirs:
            # Verified with Claude Code 2.1.353: without it a Read outside the working
            # directory is denied; with it the image in that folder was read.
            cmd += ["--add-dir", *(str(d) for d in req.add_dirs)]
        cmd += [
            "--permission-mode",
            mode or req.permission_mode or self.settings.permission_mode,
        ]
        if req.approval_server is None:
            cmd += ["--permission-prompts", "none"]
        else:
            cmd += ["--permission-prompts", "host", "--permission-prompt-tool", PROMPT_TOOL]
        if req.resume_session_id:
            cmd += ["--resume", req.resume_session_id]
        if req.output_schema is not None:
            cmd += ["--json-schema", json.dumps(req.output_schema, separators=(",", ":"))]
        if req.system_prompt is not None:
            cmd += [SYSTEM_FLAG, req.system_prompt]
        if req.append_system_prompt:
            cmd += ["--append-system-prompt", req.append_system_prompt]
        if req.tools is not None:
            # Verified with Claude Code 2.1.353: StructuredOutput stays available.
            cmd += ["--tools", ",".join(req.tools)]
        allowed = [
            *self.settings.allowed_tools,
            *req.mcp_allowed_tools,
            *req.extra_allowed_tools,
        ]
        denied = [*self.settings.disallowed_tools, *req.mcp_denied_tools]
        if req.approval_server is not None:
            # With a permission host Claude Code offers these; DevFlow asks its
            # questions through the brief, and its plans are its own.
            denied += [t for t in DIALOG_TOOLS if t not in denied]
        if req.tools is None:
            denied += [t for t in UNUSED_TOOLS if t not in (*denied, *allowed)]
        if denied:
            cmd += ["--disallowedTools", *denied]
        if allowed:
            # Variadic flag last: the prompt goes through stdin, so nothing follows it.
            cmd += ["--allowedTools", *allowed]
        return cmd

    def execute(
        self, run: ValidatedRun, on_event: EventSink, cancel: CancelToken | None = None
    ) -> RunResult:
        cancel = cancel or CancelToken()
        told = False
        while self.updating.is_set() and not cancel.wait(0.5):
            if self.updating.is_set() and not told:
                told = True
                on_event(RuntimeEvent(kind=EventKind.WARNING, data={"message": UPDATING}))
        if cancel.cancelled:
            return _never_ran(run, cancel)
        exe = self.resolve_executable()
        if exe is None:
            raise RuntimeUnavailableError(self.describe().detail)
        if self._help is None:
            self.describe()
        req = run.request
        timeout = req.timeout_seconds  # 0: no limit
        if timeout is None:
            timeout = self.settings.timeout_seconds
        for warning in run.warnings:
            on_event(RuntimeEvent(kind=EventKind.WARNING, data={"message": warning}))
        servers = dict(req.mcp_servers) if self.settings.mcp == "approved" else {}
        if req.approval_server is not None:
            servers[APPROVAL_SERVER] = req.approval_server
        mode = req.permission_mode or self.settings.permission_mode
        if mode == AUTO and run.model in self._no_auto:
            mode = ACCEPT_EDITS

        def attempt(config: Path | None) -> RunResult:
            result = self._execute(run, exe, config, on_event, cancel, timeout, mode)
            if result.error_type != "mode_refused":
                return result
            # Claude Code would go on in its manual mode and ask about every edit.
            self._no_auto.add(run.model)
            if cancel.cancelled:
                return _never_ran(run, cancel)
            on_event(RuntimeEvent(kind=EventKind.WARNING, data={"message": NO_AUTO}))
            return self._execute(run, exe, config, on_event, cancel, timeout, ACCEPT_EDITS)

        if not servers:
            return attempt(None)
        # A private file, not a command-line argument: definitions may hold values
        # that must not show up in the process list.
        with tempfile.TemporaryDirectory(prefix="devflow-mcp-") as tmp:
            path = Path(tmp) / "mcp.json"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"mcpServers": servers}, fh)
            return attempt(path)

    def _execute(
        self,
        run: ValidatedRun,
        exe: str,
        mcp_config_path: Path | None,
        on_event: EventSink,
        cancel: CancelToken,
        timeout: int,
        mode: str,
    ) -> RunResult:
        req = run.request
        live = self._live(req)
        cmd = self.build_command(run, exe, mcp_config_path, mode=mode)
        env = self.child_env(effort_requested=run.effort is not None)

        popen_kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | no_window()
        else:
            popen_kwargs["start_new_session"] = True
        started = time.monotonic()
        log.info("starting claude, %s", "live" if live else "one request")
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(req.cwd) if req.cwd else None,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **popen_kwargs,
            )
        except OSError as exc:
            raise RuntimeUnavailableError(f"could not start {exe}: {exc}") from exc
        # Recorded so a later DevFlow process can tell whether this child outlived it.
        on_event(
            RuntimeEvent(kind=EventKind.PROCESS, data={"pid": proc.pid, "command": Path(exe).name})
        )

        state = StreamState()
        stderr_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        outcome = {
            "timed_out": False,
            "billing_stop": False,
            "mcp_stop": False,
            "mode_stop": False,
            "server_stop": False,
            "interrupted": False,
            "never_started": False,
        }
        # The session is open. Lines about hooks and settings come before, at once.
        heard = threading.Event()
        servers = sorted(req.mcp_servers) if mcp_config_path is not None else []
        done = threading.Event()

        def interrupt(reason: str) -> None:
            if proc.poll() is not None or outcome["interrupted"]:
                return
            outcome["interrupted"] = True
            log.info("interrupting claude run (%s)", reason)
            # On a thread: on Windows it goes through the child's console, which may be stuck.
            threading.Thread(
                target=interrupt_process, args=(proc,), name="devflow-claude-interrupt", daemon=True
            ).start()
            if not done.wait(INTERRUPT_GRACE_SECONDS) and proc.poll() is None:
                log.warning("claude did not exit after interrupt; terminating")
                kill_tree(proc)

        def watchdog() -> None:
            deadline = started + timeout
            told = False
            while not done.is_set():
                quiet = 0.0 if heard.is_set() else time.monotonic() - started
                if quiet > WAITING_SECONDS and not told:
                    told = True
                    log.info("claude has said nothing for %.0f s; servers: %s", quiet, servers)
                    with contextlib.suppress(Exception):  # the watch goes on without the page
                        on_event(RuntimeEvent(kind=EventKind.WAITING, data={"servers": servers}))
                if quiet > START_SECONDS:
                    outcome["never_started"] = True
                    interrupt("it never started")
                    return
                if cancel.wait(0.2):
                    interrupt(cancel.reason or "cancelled")
                    return
                if outcome["mode_stop"] or outcome["server_stop"]:
                    interrupt("auto mode is not available")
                    return
                if timeout and time.monotonic() > deadline + cancel.paused_seconds:
                    outcome["timed_out"] = True
                    interrupt("timeout")
                    return

        said = {"at": time.monotonic()}  # when claude last wrote something

        def say(text: str, message_uuid: str | None = None) -> None:
            assert proc.stdin is not None
            message: dict[str, Any] = {
                "type": "user",
                "message": {"role": "user", "content": [{"type": "text", "text": text}]},
            }
            if message_uuid is not None:
                message["uuid"] = message_uuid
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()

        def over() -> bool:
            """Whether claude may end: it gave its answer, nothing it still waits for."""
            if state.in_turn or state.helpers:  # helpers report back: another turn
                return False
            # A turn that was announced and never came must not hold the run for ever.
            waited = time.monotonic() - said["at"] > HELD_SECONDS
            return waited or (not state.announced and cancel.inbox.stop_listening())

        def ask() -> None:
            """Hand over the request. Not on the thread that listens: a pipe holds 4 KB on
            Windows, and each side would wait for the other to read first."""
            assert proc.stdin is not None
            try:
                if live:
                    say(req.prompt)
                else:
                    proc.stdin.write(req.prompt)
                    proc.stdin.close()
            except (OSError, ValueError):
                log.warning("claude closed stdin early")
                with contextlib.suppress(OSError, ValueError):
                    proc.stdin.close()  # or the finalizer flushes into the closed pipe
                return
            if live:
                cancel.inbox.listen()
                talk()

        def talk() -> None:
            """Pass on what the user writes, until the work is done."""
            assert proc.stdin is not None
            try:
                while not done.is_set() and proc.poll() is None:
                    message = cancel.inbox.take()
                    if message is not None:
                        said["at"] = time.monotonic()
                        say(message.text, message.uuid)
                        continue
                    if cancel.cancelled or over():
                        break
                    done.wait(0.1)
            except (OSError, ValueError):
                log.warning("claude stopped listening")
            if state.commands and not cancel.cancelled:
                left = ", ".join(state.commands.values())
                on_event(
                    RuntimeEvent(kind=EventKind.WARNING, data={"message": STILL_RUNNING + left})
                )
            with contextlib.suppress(OSError, ValueError):
                proc.stdin.close()

        def read_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                stderr_tail.append(line.rstrip("\n"))

        threads = [
            threading.Thread(target=watchdog, name="devflow-claude-watchdog", daemon=True),
            threading.Thread(target=read_stderr, name="devflow-claude-stderr", daemon=True),
            threading.Thread(target=ask, name="devflow-claude-talk", daemon=True),
        ]
        for t in threads:
            t.start()
        try:
            for line in _lines_while_running(proc):
                said["at"] = time.monotonic()
                if outcome["mode_stop"] or outcome["server_stop"]:
                    continue
                for event in parse_line(line, state):
                    if event.kind != EventKind.WARNING and not heard.is_set():
                        heard.set()
                        log.info("claude is ready after %.1f s", said["at"] - started)
                    if event.kind == EventKind.MESSAGE_READ:
                        message_id = cancel.inbox.mark_read(event.data["uuid"])
                        if message_id is None:  # the request itself, or a subagent's report
                            continue
                        event.data = {"message_id": message_id}
                    if (
                        event.kind == EventKind.STARTED
                        and mode == AUTO
                        and state.permission_mode not in (None, AUTO)
                    ):
                        outcome["mode_stop"] = True
                        break
                    if (
                        event.kind == EventKind.STARTED
                        and self.settings.billing_mode == "subscription"
                        and state.api_key_source not in (None, "none")
                    ):
                        outcome["billing_stop"] = True
                        cancel.cancel("CLI reported API-key authentication")
                    if event.kind == EventKind.STARTED and _not_there(state.mcp_servers, req):
                        outcome["server_stop"] = True
                        break
                    if event.kind == EventKind.STARTED and self.settings.mcp == "approved":
                        known = {**req.mcp_servers, APPROVAL_SERVER: {}}
                        stray = _unapproved_servers(state.mcp_servers, known)
                        if stray:
                            outcome["mcp_stop"] = True
                            cancel.cancel(f"unapproved MCP servers loaded: {', '.join(stray)}")
                    on_event(event)
            proc.wait()
        except KeyboardInterrupt:
            cancel.cancel("interrupted from keyboard")
            interrupt("keyboard interrupt")
            proc.wait()
        finally:
            done.set()
            for t in threads:
                t.join(timeout=2)
        log.info("claude ended with code %s", proc.returncode)
        if outcome["mode_stop"] and not cancel.cancelled:
            return RunResult(status="failed", runtime=NAME, error_type="mode_refused")
        if outcome["server_stop"] and not cancel.cancelled:
            missing = ", ".join(_not_there(state.mcp_servers, req))
            return RunResult(
                status="failed",
                runtime=NAME,
                error=f"Claude Code could not start the connection to {missing}",
                error_type="server_missing",
                exit_code=proc.returncode,
            )
        if outcome["never_started"] and not cancel.cancelled:
            what = ", ".join(servers) or "the computer"
            return RunResult(
                status="failed",
                runtime=NAME,
                error=NEVER_STARTED.format(minutes=round(START_SECONDS / 60), what=what),
                error_type="never_started",
                exit_code=proc.returncode,
            )
        return self._result(
            run,
            state,
            proc.returncode,
            list(stderr_tail),
            outcome,
            cancel,
            time.monotonic() - started,
        )

    def _result(
        self,
        run: ValidatedRun,
        state: StreamState,
        exit_code: int | None,
        stderr_tail: list[str],
        outcome: dict[str, bool],
        cancel: CancelToken,
        elapsed: float,
    ) -> RunResult:
        res = state.result or {}
        warnings: list[str] = list(run.warnings)
        effective = state.effective_models
        if run.model and effective:
            matches = [model_catalog.model_matches(run.model, m) for m in effective]
            if all(m is False for m in matches):
                if model_catalog.fell_back(run.fallback_models, effective):
                    warnings.append(
                        f"model {run.model!r} was busy or unavailable; the CLI used the "
                        f"fallback {', '.join(effective)}"
                    )
                else:
                    warnings.append(
                        f"requested model {run.model!r} but the CLI reported {', '.join(effective)}"
                    )
        if state.unknown_types:
            log.debug("unknown stream types: %s", state.unknown_types)
        structured = res.get("structured_output")
        metrics: dict[str, Any] = {
            "elapsed_seconds": round(elapsed, 3),
            "num_turns": res.get("num_turns"),
            "duration_ms": res.get("duration_ms"),
            "tokens": token_usage(res),
            "claude_code_version": state.claude_code_version,
            "permission_mode": state.permission_mode,
            "api_key_source": state.api_key_source,
        }
        if state.rate_limit:
            metrics["rate_limit"] = state.rate_limit
        if state.context_tokens:
            metrics["context_tokens"] = state.context_tokens
        text = "\n\n".join(state.answers) or None
        if text is None and state.texts:
            text = "\n\n".join(state.texts)
        base: dict[str, Any] = {
            "runtime": NAME,
            "external_session_id": state.session_id,
            "requested_model": run.model,
            "requested_effort": run.effort,
            "effective_models": effective,
            "text": text,
            "structured_output": structured if isinstance(structured, dict) else None,
            "permission_denials": state.permission_denials,
            "exit_code": exit_code,
            "metrics": metrics,
            "warnings": warnings,
        }
        stderr_text = redact_text("\n".join(stderr_tail[-20:]))
        if outcome["billing_stop"]:
            return RunResult(
                status="failed",
                error=(
                    f"stopped: the CLI reported apiKeySource={state.api_key_source!r}, which "
                    "would bill an API account. Remove the API key from the CLI's settings or "
                    'set billing_mode = "api_key" to allow it.'
                ),
                error_type="billing_guard",
                **base,
            )
        if outcome["mcp_stop"]:
            return RunResult(
                status="failed",
                error=(
                    f"stopped: {cancel.reason}. DevFlow passed --strict-mcp-config, so this "
                    "Claude Code version did not honour it; approve the servers with "
                    '`devflow capability approve` or set mcp = "claude_config" knowingly.'
                ),
                error_type="mcp_guard",
                **base,
            )
        if outcome["timed_out"]:
            return RunResult(
                status="timed_out", error="run exceeded its timeout", error_type="timeout", **base
            )
        if cancel.cancelled:
            return RunResult(
                status="cancelled", error=cancel.reason, error_type="cancelled", **base
            )
        if state.result is None:
            detail = state.api_error.get("message") if state.api_error else None
            return RunResult(
                status="failed",
                error=detail
                or f"claude exited with code {exit_code} without a result"
                + (f": {stderr_text}" if stderr_text else ""),
                error_type=(
                    "usage_limit"
                    if _LIMIT_RE.search(detail or "") or is_reached(state.rate_limit)
                    else "no_result"
                ),
                **base,
            )
        if res.get("is_error"):
            status_code = res.get("api_error_status")
            errors = res.get("errors")
            said = str(res.get("result") or "") or "; ".join(
                str(e) for e in (errors if isinstance(errors, list) else [])
            )
            if run.request.resume_session_id and _NO_SESSION_RE.search(said):
                return RunResult(status="failed", error=said, error_type="session_gone", **base)
            if res.get("terminal_reason") == _REFILLED or _REFILLED_RE.search(said):
                return RunResult(
                    status="failed",
                    error=f"{CONTEXT_FULL}\nClaude Code said: {said}",
                    error_type="context_full",
                    **base,
                )
            if _SIGNED_OUT_RE.search(said):
                self._status = None  # look again before the next run
                return RunResult(
                    status="failed",
                    error=f"{SIGN_IN_AGAIN}\nClaude Code said: {said}",
                    error_type="signed_out",
                    **base,
                )
            if _LIMIT_RE.search(said) or (status_code == 429 and is_reached(state.rate_limit)):
                return RunResult(
                    status="failed",
                    error=f"{PLAN_LIMIT}\nClaude Code said: {said}",
                    error_type="usage_limit",
                    **base,
                )
            return RunResult(
                status="failed",
                error=said or "the run reported an error",
                error_type=(
                    f"api_error_{status_code}"
                    if status_code
                    else str(res.get("terminal_reason") or res.get("subtype") or "error")
                ),
                **base,
            )
        if run.request.output_schema is not None and base["structured_output"] is None:
            warnings.append("an output schema was requested but no structured output arrived")
        return RunResult(status="succeeded", **base)

    def cleanup(self, result: RunResult) -> CleanupReport:
        retained = []
        if result.external_session_id:
            retained.append(
                f"Claude Code transcript for session {result.external_session_id} (kept by the "
                "CLI in its local data directory; DevFlow retention policy: retain)"
            )
        return CleanupReport(
            removed=["CLI process (exited)"] if result.exit_code is not None else [],
            retained=retained,
        )


def _parse_auth(stdout: str | None) -> dict[str, Any]:
    try:
        data = json.loads(stdout or "")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _not_there(loaded: list[dict[str, Any]], req: RunRequest) -> list[str]:
    """Servers the work needs whose connection failed; one still connecting may come."""
    failed = {s.get("name") for s in loaded if s.get("status") == "failed"}
    return [name for name in req.required_servers if name in failed]


def _unapproved_servers(loaded: list[dict[str, Any]], approved: Mapping[str, Any]) -> list[str]:
    """Servers the CLI loaded from its own configuration that DevFlow did not pass."""
    return [
        str(s.get("name"))
        for s in loaded
        if s.get("source") in MCP_CONFIG_SOURCES and s.get("name") not in approved
    ]
