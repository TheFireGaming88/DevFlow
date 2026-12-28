"""Typed DevFlow settings.

Sources, lowest to highest precedence:

1. Built-in defaults (this module).
2. ``<home>/config.toml``.
3. ``DEVFLOW_*`` environment variables for a small set of operational overrides.

The config file holds no secret values, only secret references (see
:mod:`devflow.config.secrets`).
"""

from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, get_args
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from devflow.config.paths import resolve_home
from devflow.errors import ConfigError

# Permission modes accepted by Claude Code 2.1.x (`claude --help`, --permission-mode).
PermissionMode = Literal["acceptEdits", "auto", "bypassPermissions", "manual", "dontAsk", "plan"]
# What a conversation can choose; the other modes need the configuration file.
PERMISSION_CHOICES = ("auto", "acceptEdits")
PERMISSION_MODES: tuple[str, ...] = get_args(PermissionMode)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClaudeCliSettings(_Strict):
    """Local Claude Code CLI runtime (``claude -p``)."""

    enabled: bool = True
    executable: str = "claude"
    # Look for a newer Claude Code at the start and every 6 hours: a plain request for the
    # version number. Nothing is installed before you press the button.
    check_updates: bool = True
    default_model: str | None = None
    default_effort: str | None = None
    # For conversations that chose none. auto: Claude Code reviews each action itself and
    # stops the risky ones. acceptEdits: file edits in the workspace run without prompts;
    # other actions become approval requests.
    permission_mode: PermissionMode = "auto"
    # Five-hour usage windows a request may use, for conversations that chose nothing: at the
    # limit the work waits for the reset and goes on by itself. 1: it stops at the limit.
    limit_windows: int = Field(default=3, ge=1, le=20)
    allowed_tools: list[str] = Field(default_factory=list)
    disallowed_tools: list[str] = Field(default_factory=list)
    # Seconds a run may work (0: as long as it needs); time it waits for your approval
    # does not count.
    timeout_seconds: int = Field(default=0, ge=0)
    # The selected model leads and hands well-defined parts to Sonnet and Haiku helpers.
    workers: bool = True
    # A conversation this long is summarized by Claude Code before it goes on (0: only when
    # Claude Code itself thinks so). Every request carries the whole conversation.
    compact_at_tokens: int = Field(default=100_000, ge=0)
    # "inline": where someone can answer (the web chat, a terminal) a run waits for the
    # answer and goes on. "deferred": blocked calls become approvals after the run.
    approvals: Literal["inline", "deferred"] = "inline"
    # "approved": only MCP servers approved in DevFlow run (`--strict-mcp-config`);
    # in `claude -p` Claude Code would otherwise start a project's .mcp.json servers
    # without asking. "claude_config": leave MCP to Claude Code's own configuration.
    mcp: Literal["approved", "claude_config"] = "approved"
    # "subscription": strip API-key variables from the child environment so the CLI
    # uses the user's own Claude login. "api_key": the user explicitly opts into API
    # billing; DevFlow passes the environment through unchanged.
    billing_mode: Literal["subscription", "api_key"] = "subscription"
    allow_bypass_permissions: bool = False
    # Models Claude Code may switch to, in order, when the selected one is busy or
    # unavailable (`--fallback-model`; MOD-007). Empty: no fallback, the run fails.
    fallback_models: list[str] = Field(default_factory=list, max_length=5)


class RoutineProfile(_Strict):
    """A Claude Code cloud scheduled task (formerly "routine") with an API trigger.

    Model, effort, repository, and environment are configured on claude.ai and cannot
    be read through the trigger token, so the ``declared_*`` fields are the user's own
    description and are shown to the user as unverified.
    """

    name: str = Field(min_length=1, max_length=64)
    routine_id: str
    token_ref: str
    declared_model: str | None = None
    declared_effort: str | None = None
    repository: str | None = None
    api_base: str = "https://api.anthropic.com"
    anthropic_version: str = "2026-10-21"
    timeout_seconds: int = Field(default=30, ge=1, le=300)

    @field_validator("routine_id")
    @classmethod
    def _check_routine_id(cls, value: str) -> str:
        if not re.fullmatch(r"trig_[A-Za-z0-9]+", value):
            raise ValueError("routine_id must look like 'trig_...' (copy it from the fire URL)")
        return value

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
            raise ValueError("name may contain letters, digits, '.', '_' and '-'")
        return value


class WebSettings(_Strict):
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)


class MobileSettings(_Strict):
    """The phone link (docs/mobile-protocol.md). ``relay``: an ntfy server; it carries
    encrypted messages only."""

    enabled: bool = True
    relay: str = "https://ntfy.sh"

    @field_validator("relay")
    @classmethod
    def _check_relay(cls, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("relay must be the address of an ntfy server, like https://ntfy.sh")
        if parts.username or re.search(r"[\s?#]", value):
            raise ValueError("relay must be an address without a user name, spaces, '?' or '#'")
        return value.rstrip("/")


class RetentionSettings(_Strict):
    """What `devflow retention prune` removes (CONV-008); nothing while unset.

    Raw runtime output (text, tool calls and tool results) of finished tasks goes
    after ``runtime_events_days``; a failed or cancelled task keeps it at least
    ``failed_task_recovery_days``. Attachment files go after ``attachments_days``.
    Tasks, decisions, outcomes, messages and approved knowledge are never removed.
    """

    failed_task_recovery_days: int = Field(default=14, ge=0, le=3650)
    runtime_events_days: int | None = Field(default=None, ge=1, le=3650)
    attachments_days: int | None = Field(default=None, ge=1, le=3650)
    # DevFlow never deletes Claude Code's own transcripts in this release; the value is
    # recorded so cleanup reports state the policy explicitly.
    claude_transcripts: Literal["retain"] = "retain"


class ContextSettings(_Strict):
    budget_chars: int = Field(default=24_000, ge=2_000, le=2_000_000)
    recent_messages: int = Field(default=8, ge=0, le=200)
    max_prior_outcomes: int = Field(default=10, ge=0, le=200)
    max_experience_items: int = Field(default=8, ge=0, le=200)
    # Earlier research bundles of the same project that match the request; older
    # than research_stale_days they are marked stale (RES-008).
    max_research_items: int = Field(default=2, ge=0, le=20)
    research_stale_days: int = Field(default=30, ge=1, le=3650)
    # Files of the project whose path or defined names match the request (CTX-004);
    # the index is refreshed (only changed files are read) before each context build.
    max_file_items: int = Field(default=8, ge=0, le=50)
    max_index_files: int = Field(default=20_000, ge=100, le=200_000)
    # A new request goes on in the conversation's last Claude session when that one ended
    # less than this long ago (0: never). Claude Code keeps a conversation cached for an
    # hour: going on costs a tenth of reading everything again, and nothing is forgotten.
    continue_minutes: int = Field(default=55, ge=0)
    # Longer sessions are not continued: a fresh one with DevFlow's summary is cheaper.
    continue_max_tokens: int = Field(default=80_000, ge=0)


class InterpretationSettings(_Strict):
    """The read-only call that turns a request into a task brief (spec 5.2).

    ``model`` and ``effort`` left unset use the runtime's defaults. A small model at
    low effort is usually enough to read a request and ask the right questions.
    """

    runtime: str = "claude-cli"
    model: str | None = None
    effort: str | None = None
    timeout_seconds: int = Field(default=0, ge=0)  # 0: no limit


class IntakeSettings(_Strict):
    """The short call that reads each new request: its area, language, English version
    and the skills to look for. Without it the area is guessed from words."""

    enabled: bool = True
    runtime: str = "claude-cli"
    model: str | None = "haiku"
    effort: str | None = "low"
    timeout_seconds: int = Field(default=90, ge=10, le=600)


class AdviceSettings(_Strict):
    """The model and effort for a message, and what DevFlow says when others fit it better."""

    model: str = "opus"  # what a message runs with when nothing was chosen
    effort: Effort = "high"
    mode: Literal["ask", "always", "never"] = "ask"
    wait_minutes: int = Field(default=3, ge=1, le=240)  # then it runs as the user chose


class SkillSettings(_Strict):
    """Published skills: searching for them and proposing them (spec 5.7)."""

    suggest: bool = True  # propose skills for new tasks that build or change something
    max_proposals: int = Field(default=2, ge=1, le=5)
    wait_minutes: int = Field(default=20, ge=1, le=240)  # then the task goes on without
    directory: bool = True  # search skills.sh with its own command (needs Node.js)
    adapt_model: str = "sonnet"  # rewrites an accepted skill for Blender for a user of Maya
    # On in every run: short answers (caveman ultra), the least code (ponytail full).
    styles: list[Literal["caveman", "ponytail"]] = ["caveman", "ponytail"]


class ResearchSettings(_Strict):
    """The read-only research call (spec 5.3): web search and fetch, project reads.

    ``in_plan``: after "plan first", research the brief's research questions before
    the work starts instead of asking the user (INT-004).
    """

    runtime: str = "claude-cli"
    model: str | None = None
    effort: str | None = None
    timeout_seconds: int = Field(default=0, ge=0)  # 0: no limit
    in_plan: bool = True


Complexity = Literal["low", "medium", "high"]
Effort = Literal["low", "medium", "high", "xhigh", "max"]


class RoutingRule(_Strict):
    """Pick a model and effort from the task brief (spec MOD-003, MOD-004).

    A rule matches when every condition it sets matches: ``domains`` against the
    brief's domain, ``complexity`` against its complexity. A rule with no conditions
    never matches (defaults belong in the runtime's settings). The first match wins.
    """

    name: str = Field(min_length=1, max_length=100)
    domains: list[str] = Field(default_factory=list)
    complexity: list[Complexity] = Field(default_factory=list)
    model: str | None = None
    effort: Effort | None = None

    @field_validator("domains")
    @classmethod
    def _lower(cls, value: list[str]) -> list[str]:
        return [d.strip().lower() for d in value if d.strip()]


class RoutingSettings(_Strict):
    rules: list[RoutingRule] = Field(default_factory=list)


class ExecutionSettings(_Strict):
    """How many tasks run at once (ORC-007).

    Never two in one work tree (a git work tree, or the folder outside git): a task
    waits while another runs there, as their edits and change records would mix.
    ``max_parallel``: at most this many tasks run at once on this DevFlow home
    (0: no limit). ``wait_seconds``: how long a task waits to start before it fails
    (0: as long as it takes).
    """

    max_parallel: int = Field(default=2, ge=0, le=32)
    wait_seconds: int = Field(default=0, ge=0)


class PlanningSettings(_Strict):
    """What "plan first" does once the brief is ready (spec 5.5, WFE-001).

    ``stepwise``: run a brief with several subtasks as a generated workflow, one
    checkpointed runtime step per subtask in one continued session.
    ``review``: show the plan and wait for "go ahead" (or changes) before running.
    Both are defaults; a message can turn either on or off.
    """

    stepwise: bool = False
    review: bool = False
    # A project with a check command: fix-and-recheck rounds after a failed check.
    fix_cycles: int = Field(default=2, ge=0, le=10)
    # Plan review: how many times an answer that asks for changes revises the plan.
    max_revisions: int = Field(default=3, ge=0, le=10)
    # When a fix round leaves the same checks failing the same way, the next round
    # runs on this model and/or effort instead of stopping (ORC-009). Unset: stop.
    escalate_model: str | None = Field(default=None, min_length=1, max_length=100)
    escalate_effort: Effort | None = None
    # Which files a fix round may change: "task_files" (only those the task changed
    # before the fix) or "any". Checked in git work trees, where DevFlow snapshots runs.
    fix_scope: Literal["task_files", "any"] = "task_files"


class CapabilitySettings(_Strict):
    """Which approved MCP servers a task gets (spec SKL-006).

    ``mcp_activation``: "approved" passes every approved server of the project;
    "needed" passes only the approved servers the task's brief lists as needs (a
    task without a brief then gets none). A task's own choice (``devflow run --mcp``)
    wins over both.
    """

    mcp_activation: Literal["approved", "needed"] = "approved"


class Settings(_Strict):
    home: Path
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    claude_cli: ClaudeCliSettings = Field(default_factory=ClaudeCliSettings)
    routines: list[RoutineProfile] = Field(default_factory=list)
    web: WebSettings = Field(default_factory=WebSettings)
    mobile: MobileSettings = Field(default_factory=MobileSettings)
    retention: RetentionSettings = Field(default_factory=RetentionSettings)
    context: ContextSettings = Field(default_factory=ContextSettings)
    interpretation: InterpretationSettings = Field(default_factory=InterpretationSettings)
    intake: IntakeSettings = Field(default_factory=IntakeSettings)
    advice: AdviceSettings = Field(default_factory=AdviceSettings)
    skills: SkillSettings = Field(default_factory=SkillSettings)
    research: ResearchSettings = Field(default_factory=ResearchSettings)
    planning: PlanningSettings = Field(default_factory=PlanningSettings)
    execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
    routing: RoutingSettings = Field(default_factory=RoutingSettings)
    capabilities: CapabilitySettings = Field(default_factory=CapabilitySettings)

    @property
    def config_path(self) -> Path:
        return self.home / "config.toml"

    @property
    def db_path(self) -> Path:
        return self.home / "devflow.db"

    @property
    def log_dir(self) -> Path:
        return self.home / "logs"

    def routine(self, name: str) -> RoutineProfile | None:
        return next((r for r in self.routines if r.name == name), None)


_ENV_OVERRIDES = {
    "DEVFLOW_LOG_LEVEL": ("log_level",),
    "DEVFLOW_CLAUDE_EXECUTABLE": ("claude_cli", "executable"),
    "DEVFLOW_WEB_PORT": ("web", "port"),
}


def _apply_env(data: dict[str, object], env: Mapping[str, str]) -> None:
    for var, path in _ENV_OVERRIDES.items():
        if var not in env or env[var] == "":
            continue
        target: dict[str, object] = data
        for key in path[:-1]:
            nested = target.setdefault(key, {})
            if not isinstance(nested, dict):
                raise ConfigError(f"config section {key!r} must be a table")
            target = nested
        target[path[-1]] = env[var]


def load_settings(home: str | Path | None = None, env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    home_path = resolve_home(home, env)
    config_file = home_path / "config.toml"
    data: dict[str, object] = {}
    if config_file.exists():
        try:
            data = tomllib.loads(config_file.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"{config_file}: invalid TOML: {exc}") from exc
    if "home" in data:
        raise ConfigError(f"{config_file}: 'home' cannot be set in the config file")
    _drop_old_defaults(data)
    _apply_env(data, env)
    data["home"] = home_path
    try:
        settings = Settings.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        raise ConfigError(f"{config_file}: {problems}") from exc
    names = [r.name for r in settings.routines]
    if len(names) != len(set(names)):
        raise ConfigError(f"{config_file}: routine profile names must be unique")
    return settings


# What earlier versions wrote into every config file. Left there untouched it is no choice of
# the user, and the present default applies.
_OLD_DEFAULTS = {
    ("claude_cli", "compact_at_tokens"): 150_000,
    ("context", "continue_max_tokens"): 100_000,
}


def _drop_old_defaults(data: dict[str, object]) -> None:
    for (part, key), old in _OLD_DEFAULTS.items():
        section = data.get(part)
        if isinstance(section, dict) and section.get(key) == old:
            del section[key]


DEFAULT_CONFIG_TOML = """\
# DevFlow configuration. This file never contains secret values.
# Secrets are referenced as "env:VAR_NAME" or "keyring:SERVICE/USER".

log_level = "INFO"

[claude_cli]
# Local Claude Code CLI (`claude -p`). Sign in with `claude auth login` yourself;
# DevFlow never reads or stores Claude credentials.
enabled = true
executable = "claude"
check_updates = true           # offer a button when there is a newer Claude Code
# default_model = "sonnet"     # alias or full model name; validated before each run
# default_effort = "medium"    # low | medium | high | xhigh | max (model dependent)
# fallback_models = ["sonnet"] # used in order when the selected model is busy or unavailable
# How far Claude goes without asking, for conversations where you chose nothing else.
# "auto": Claude Code reviews each action itself and stops the risky ones; "acceptEdits":
# it edits files in the project and asks before other actions.
permission_mode = "auto"
limit_windows = 3              # five-hour windows a request may use (1: stop at the limit)
workers = true                 # Sonnet and Haiku helpers take the well-defined parts
compact_at_tokens = 100000     # summarize a conversation this long (0: Claude Code decides)
allowed_tools = []
disallowed_tools = []
# "inline": a run waits (up to 20 minutes) while you approve a blocked action and then
# goes on; "deferred": it ends, and you resume it after deciding.
approvals = "inline"
timeout_seconds = 0            # 0: a task works as long as it needs
# "subscription" removes ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN from the CLI's
# environment so runs use your Claude plan, never API billing by accident.
billing_mode = "subscription"
# "approved" runs only the MCP servers you approved with `devflow capability approve`
# (Claude Code's --strict-mcp-config). In `claude -p` Claude Code would otherwise
# start every server in a project's .mcp.json without asking.
mcp = "approved"

# Cloud scheduled task (API trigger) profiles. Create the task and its API trigger
# at https://claude.ai/code/routines, then reference the token here.
# [[routines]]
# name = "devflow-cloud"
# routine_id = "trig_..."
# token_ref = "env:DEVFLOW_ROUTINE_TOKEN"
# declared_model = "opus"       # what you selected on claude.ai (not verifiable)
# declared_effort = "high"
# repository = "owner/repo"

[web]
host = "127.0.0.1"
port = 8765

[mobile]
# The Android app: paired on the Phone page. The PC and the phone meet on an ntfy server,
# which sees encrypted messages only; your own server works too (https://docs.ntfy.sh).
enabled = true
relay = "https://ntfy.sh"

[retention]
# `devflow retention prune` (also run when `devflow serve` starts) removes raw
# runtime output (text, tool calls, tool results) of finished tasks older than
# runtime_events_days, and attachment files older than attachments_days. Unset:
# keep. Failed or cancelled tasks keep theirs at least failed_task_recovery_days.
failed_task_recovery_days = 14
# runtime_events_days = 90
# attachments_days = 30

[context]
budget_chars = 24000
recent_messages = 8
max_research_items = 2         # earlier research of the same project that matches the request
research_stale_days = 30       # older earlier research is marked stale in the context
max_file_items = 8             # project files matching the request, named in the context (0: off)
max_index_files = 20000        # files indexed per project
continue_minutes = 55          # go on in the last Claude session of the chat (0: never)
continue_max_tokens = 80000    # but not in one longer than this

[interpretation]
# "Plan first" runs one read-only call that turns a request into a checked brief
# and asks blocking questions before any work starts.
runtime = "claude-cli"
# model = "haiku"              # unset: the runtime's default model
# effort = "low"
timeout_seconds = 0            # 0: no limit

[intake]
# A short call that reads each new request: which area it belongs to, an English version
# for the model (your own words go along with it), and which skills to look for.
enabled = true
runtime = "claude-cli"
model = "haiku"
effort = "low"
timeout_seconds = 90

[advice]
model = "opus"                 # what a message runs with when you chose nothing
effort = "high"
mode = "ask"                   # another model fits better: ask | always (use it) | never
wait_minutes = 3               # without an answer it runs as you chose

[skills]
suggest = true                 # propose published skills that fit a new task
max_proposals = 2
wait_minutes = 20              # how long a task waits for your answer before it goes on
directory = true               # also search skills.sh (needs Node.js); GitHub always
adapt_model = "sonnet"         # rewrites a Blender skill you accept so that it fits Maya

[research]
# One read-only call with WebSearch and WebFetch (no file changes, no commands).
# DevFlow records each cited source and whether the run actually fetched it.
runtime = "claude-cli"
# model = "haiku"
# effort = "low"
timeout_seconds = 0            # 0: no limit
in_plan = true                 # research the brief's research questions before the work

[execution]
# Tasks never run two at once in one work tree; they wait for each other.
max_parallel = 2               # tasks running at once on this DevFlow home (0: no limit)
wait_seconds = 0               # how long a task waits to start (0: as long as it takes)

[planning]
# After "plan first": run several subtasks step by step (one checkpointed runtime
# call each, same session), and/or wait for your "go ahead" before running.
stepwise = false
review = false
fix_cycles = 2                 # with a project check: fix-and-recheck rounds after a failure
max_revisions = 3              # plan review: revisions from answers that ask for changes
# A fix round that leaves the same failure is followed by one round on a stronger
# model and/or effort before DevFlow gives up (unset: give up at once).
# escalate_model = "sonnet"
# escalate_effort = "high"
# Fix rounds may change only the files the task already changed ("task_files"),
# or any file ("any"). Checked in git work trees.
fix_scope = "task_files"

[capabilities]
# Which approved MCP servers a task gets: "approved" (all of the project's approved
# servers) or "needed" (only those the task's brief lists as needs).
mcp_activation = "approved"

# Routing: after "plan first", pick model and effort from the brief. The first
# matching rule wins; a model or effort you chose for the message always wins.
# [[routing.rules]]
# name = "hard art"
# domains = ["3d_art", "animation"]
# complexity = ["high"]
# model = "opus"
# effort = "high"
"""


# Lines of the 1.0 configuration file whose value was only the default of the time.
_UPGRADES_1_1 = {
    'permission_mode = "acceptEdits"': 'permission_mode = "auto"',
    "timeout_seconds = 1800         # waiting for your approval does not count": (
        "timeout_seconds = 0            # 0: a task works as long as it needs"
    ),
    "timeout_seconds = 300": "timeout_seconds = 0            # 0: no limit",
    "timeout_seconds = 600": "timeout_seconds = 0            # 0: no limit",
    "wait_seconds = 1800            # how long a task waits to start before it fails": (
        "wait_seconds = 0               # how long a task waits to start (0: as long as it takes)"
    ),
}


def upgrade_config(path: Path, backup: Path) -> bool:
    """Bring a 1.0 file to the new defaults: no time limits, auto mode. Lines the user
    wrote or changed stay as they are, and the old file is kept as ``backup``."""
    old = path.read_text(encoding="utf-8")
    new = "\n".join(_UPGRADES_1_1.get(line.rstrip(), line) for line in old.split("\n"))
    if new == old:
        return False
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(old, encoding="utf-8")
    path.write_text(new, encoding="utf-8")
    return True


def write_default_config(path: Path) -> bool:
    """Write the default config if none exists. Returns True when a file was written."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DEFAULT_CONFIG_TOML, encoding="utf-8")
    return True
