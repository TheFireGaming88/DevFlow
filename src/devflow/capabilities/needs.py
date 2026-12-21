"""What a task needs beyond reading and editing files, and whether it is there.

The interpreter lists the programs, MCP servers, applications and modalities the
work needs (SKL-002). DevFlow checks each with plain code (SKL-003): a program
against this host's PATH when the runtime runs here, an MCP server against the
project's capability registry, a modality against the runtime's documented model
inputs and outputs. An application is never marked available: DevFlow cannot tell
whether any tool really drives it (spec 5.7: installing a skill does not give a
model application control). The result is reported, never acted on: nothing is
installed, approved or enabled from it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.capabilities.programs import find_program
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability, CapabilityNeed
from devflow.runtimes.base import Capabilities

KINDS = ("program", "mcp_server", "application", "modality")
MODALITIES = ("image_input", "audio_input", "video_input", "image_output", "audio_output")
MAX_NEEDS = 12
NEEDS_EVENT = "capability.needs"

_MODALITY_TEXT = {
    "image_input": "take images as input",
    "audio_input": "take audio as input",
    "video_input": "take video as input",
    "image_output": "produce images",
    "audio_output": "produce audio",
}
_PROGRAM_NAME = re.compile(r"^[A-Za-z0-9._+/\\-]{1,100}$")


@dataclass
class NeedContext:
    """What DevFlow can see when it checks a task's needs."""

    runtime: str
    capabilities: Capabilities | None
    project_root: Path | None
    mcp: list[Capability] = field(default_factory=list)
    find: Callable[[str, Path | None], str | None] = find_program


def normalize_modality(name: str) -> str:
    key = re.sub(r"[^a-z]+", "_", name.lower()).strip("_")
    return {"vision": "image_input", "image": "image_input", "audio": "audio_input"}.get(key, key)


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def names_match(need: str, server: str) -> bool:
    """A need names a server when one name contains the other, ignoring case and
    punctuation ("Roblox Studio" names "roblox-studio-mcp")."""
    a, b = _key(need), _key(server)
    return bool(a and b) and (a in b or b in a)


def assess(needs: list[CapabilityNeed], ctx: NeedContext) -> list[CapabilityNeed]:
    """Each need with DevFlow's own status and the reason for it."""
    out: list[CapabilityNeed] = []
    for need in needs:
        status, detail = _check(need, ctx)
        out.append(need.model_copy(update={"status": status, "detail": detail}))
    return out


def _check(need: CapabilityNeed, ctx: NeedContext) -> tuple[Any, str]:
    caps = ctx.capabilities
    if need.kind == "program":
        return _program(need.name, ctx)
    if need.kind == "mcp_server":
        return _mcp(need.name, ctx)
    if need.kind == "modality":
        name = normalize_modality(need.name)
        if name not in MODALITIES:
            return "unverified", f"DevFlow does not know the modality {need.name!r}"
        supported = caps.modalities.get(name) if caps is not None else None
        if supported is None:
            return (
                "unverified",
                f"{ctx.runtime} does not say whether its models {_MODALITY_TEXT[name]}",
            )
        if supported:
            return "available", f"{ctx.runtime}'s models {_MODALITY_TEXT[name]}"
        return "missing", (
            f"{ctx.runtime}'s models do not {_MODALITY_TEXT[name]}; a tool that does would "
            "have to be added"
        )
    if need.kind == "application":
        return _application(need.name, ctx)
    return "unverified", f"DevFlow does not know the kind {need.kind!r}"


def _application(name: str, ctx: NeedContext) -> tuple[Any, str]:
    approved = [c.name for c in ctx.mcp if _usable(c)]
    tools = (
        f"approved MCP servers: {', '.join(approved)}"
        if approved
        else "no MCP server is approved for this project"
    )
    return "unverified", f"DevFlow cannot check that a tool can control {name}; {tools}"


def _program(name: str, ctx: NeedContext) -> tuple[Any, str]:
    caps = ctx.capabilities
    if caps is None or not caps.runs_on_host:
        return "unverified", (
            f"{ctx.runtime} runs its tools on another machine; DevFlow cannot check it there"
        )
    program = name.strip().split()[0] if name.strip() else ""
    if not _PROGRAM_NAME.match(program):
        return "unverified", f"{name!r} is not a program name DevFlow can look up"
    candidates = [program] if program == program.lower() else [program, program.lower()]
    for candidate in candidates:
        found = ctx.find(candidate, ctx.project_root)
        if found:
            return "available", f"found at {found}"
    return "missing", f"`{program}` is not found on this machine (not on PATH)"


def _usable(cap: Capability) -> bool:
    return cap.status == CapabilityStatus.APPROVED and cap.present


def _mcp(name: str, ctx: NeedContext) -> tuple[Any, str]:
    caps = ctx.capabilities
    if caps is not None and caps.mcp == "runtime":
        return "unverified", (
            f"{ctx.runtime} loads MCP servers from its own configuration; DevFlow cannot see "
            "which ones"
        )
    if ctx.project_root is None:
        return "missing", "the task has no project folder, so no project MCP servers"
    key = _key(name)
    matches = [
        c
        for c in ctx.mcp
        if c.kind == CapabilityKind.MCP_SERVER and key and names_match(name, c.name)
    ]
    if not matches:
        return (
            "missing",
            "no such server in the project's .mcp.json (run `devflow capability scan`)",
        )
    best = next((c for c in matches if _usable(c)), matches[0])
    if _usable(best):
        return "available", f"{best.name} is approved for this project"
    if not best.present:
        return "missing", f"{best.name} is no longer in .mcp.json"
    if best.status == CapabilityStatus.DISCOVERED:
        why = f" ({best.status_reason})" if best.status_reason else ""
        return "needs_approval", (
            f"{best.name} is in .mcp.json but not approved{why}; review it with "
            f"`devflow capability show {best.id}`"
        )
    reason = f": {best.status_reason}" if best.status_reason else ""
    return "missing", f"{best.name} is {best.status.value} by you{reason}"


# --- reporting -------------------------------------------------------------------

_LABEL = {
    "missing": "missing",
    "needs_approval": "needs your approval",
    "unverified": "not checked",
    "available": "available",
}


def need_line(need: CapabilityNeed) -> str:
    kind = need.kind.replace("_", " ")
    label = _LABEL.get(need.status or "", "not checked")
    weight = "" if need.required else ", recommended"
    why = f" (needed for: {need.why})" if need.why else ""
    detail = f": {need.detail}" if need.detail else ""
    return f"{need.name} [{kind}{weight}] {label}{detail}{why}"


def gaps(needs: list[CapabilityNeed]) -> list[CapabilityNeed]:
    """Needs that are not known to be available, required ones first."""
    open_ = [n for n in needs if n.status != "available"]
    return sorted(open_, key=lambda n: (not n.required, n.status != "missing"))


def report_lines(needs: list[CapabilityNeed]) -> list[str]:
    """For the plan message: what is missing and why it would help (SKL-003)."""
    missing = gaps(needs)
    if not needs:
        return []
    if not missing:
        return ["Needs: " + ", ".join(n.name for n in needs) + " (all available)"]
    lines = ["Not available for this task:", *[f"- {need_line(n)}" for n in missing]]
    ready = [n.name for n in needs if n.status == "available"]
    if ready:
        lines.append("Available: " + ", ".join(ready))
    return lines


def prompt_section(needs: list[CapabilityNeed]) -> str | None:
    """Tell the runtime what it does not have, so it does not claim work that needs it."""
    missing = gaps(needs)
    if not missing:
        return None
    lines = [
        "# Capabilities this task needs that DevFlow could not confirm",
        "",
        "Do not claim results that depend on these. If part of the work cannot be done "
        "without one, leave that part undone and say so in your result.",
        "",
        *[f"- {need_line(n)}" for n in missing],
    ]
    return "\n".join(lines)


def event_payload(needs: list[CapabilityNeed]) -> dict[str, Any]:
    return {
        "needs": [n.model_dump(mode="json") for n in needs],
        "missing_required": sum(1 for n in needs if n.required and n.status == "missing"),
    }
