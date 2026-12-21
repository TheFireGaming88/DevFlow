"""Capability needs: parsing the interpreter's list and checking it (SKL-002, SKL-003)."""

from __future__ import annotations

from pathlib import Path

from devflow.capabilities.needs import (
    NeedContext,
    assess,
    gaps,
    prompt_section,
    report_lines,
)
from devflow.domain.enums import CapabilityKind, CapabilityStatus
from devflow.domain.models import Capability, CapabilityNeed
from devflow.orchestrator.interpreter import BRIEF_SCHEMA, parse_brief, plan_message
from devflow.runtimes.base import Capabilities
from devflow.runtimes.model_catalog import CLAUDE_MODALITIES


def _caps(*, on_host: bool = True, mcp: str = "devflow") -> Capabilities:
    return Capabilities(
        streaming=True,
        model_selection="per_run",
        effort_selection="per_run",
        structured_output=True,
        approvals="deny_and_resume",
        resume=True,
        cancel=True,
        result_retrieval="inline",
        billing="test",
        mcp=mcp,  # type: ignore[arg-type]
        runs_on_host=on_host,
        modalities=dict(CLAUDE_MODALITIES),
    )


def _server(name: str, status: CapabilityStatus, *, present: bool = True) -> Capability:
    return Capability(
        id=f"cap_{name}",
        project_id="prj_1",
        kind=CapabilityKind.MCP_SERVER,
        name=name,
        source=".mcp.json",
        transport="stdio",
        fingerprint="f" * 64,
        status=status,
        status_reason=None,
        present=present,
        created_at="2026-12-21T00:00:00Z",
        updated_at="2026-12-21T00:00:00Z",
    )


def _need(kind: str, name: str, *, required: bool = True) -> CapabilityNeed:
    return CapabilityNeed(kind=kind, name=name, why="the work", required=required)  # type: ignore[arg-type]


def _found(*names: str) -> object:
    def find(program: str, cwd: Path | None) -> str | None:
        return f"/usr/bin/{program}" if program in names else None

    return find


def test_parse_keeps_known_kinds_and_normalizes_modalities() -> None:
    assert "capability_needs" in BRIEF_SCHEMA["properties"]
    brief, warnings = parse_brief(
        {
            "summary": "s",
            "capability_needs": [
                {"kind": "program", "name": "rojo", "why": "build the place"},
                {"kind": "program", "name": "rojo", "why": "duplicate"},
                {"kind": "modality", "name": "Vision", "why": "read the sketch"},
                {"kind": "skill", "name": "x"},
                {"kind": "mcp_server", "name": "studio", "why": "drive Studio", "required": False},
                "not an object",
            ],
        },
        source="t",
    )
    assert brief is not None
    needs = brief.capability_needs
    assert [(n.kind, n.name, n.required) for n in needs] == [
        ("program", "rojo", True),
        ("modality", "image_input", True),
        ("mcp_server", "studio", False),
    ]
    assert needs[0].status is None
    assert any("known kind" in w for w in warnings)


def test_programs_are_found_on_this_host_only() -> None:
    ctx = NeedContext("claude-cli", _caps(), Path("/p"), find=_found("rojo"))  # type: ignore[arg-type]
    rojo, selene, odd = assess(
        [_need("program", "Rojo"), _need("program", "selene"), _need("program", "a;b")],
        ctx,
    )
    assert (rojo.status, rojo.detail) == ("available", "found at /usr/bin/rojo")
    assert selene.status == "missing" and "not found on this machine" in (selene.detail or "")
    assert odd.status == "unverified" and "not a program name" in (odd.detail or "")

    remote = NeedContext("claude-routine", _caps(on_host=False), None, find=_found("rojo"))  # type: ignore[arg-type]
    (cloud,) = assess([_need("program", "rojo")], remote)
    assert cloud.status == "unverified" and "another machine" in (cloud.detail or "")


def test_mcp_servers_follow_the_project_registry() -> None:
    servers = [
        _server("roblox-studio", CapabilityStatus.DISCOVERED),
        _server("docs", CapabilityStatus.APPROVED),
        _server("old", CapabilityStatus.APPROVED, present=False),
        _server("blocked", CapabilityStatus.REJECTED),
    ]
    ctx = NeedContext("claude-cli", _caps(), Path("/p"), servers)
    studio, docs, old, blocked, none = assess(
        [
            _need("mcp_server", "Roblox Studio"),
            _need("mcp_server", "docs"),
            _need("mcp_server", "old"),
            _need("mcp_server", "blocked"),
            _need("mcp_server", "figma"),
        ],
        ctx,
    )
    assert studio.status == "needs_approval" and "cap_roblox-studio" in (studio.detail or "")
    assert docs.status == "available"
    assert old.status == "missing" and "no longer" in (old.detail or "")
    assert blocked.status == "missing" and "rejected by you" in (blocked.detail or "")
    assert none.status == "missing" and "capability scan" in (none.detail or "")

    own = NeedContext("claude-cli", _caps(mcp="runtime"), Path("/p"), servers)
    (seen,) = assess([_need("mcp_server", "docs")], own)
    assert seen.status == "unverified" and "own configuration" in (seen.detail or "")
    (no_root,) = assess([_need("mcp_server", "docs")], NeedContext("c", _caps(), None))
    assert no_root.status == "missing"


def test_modalities_and_applications_are_never_assumed() -> None:
    ctx = NeedContext(
        "claude-cli", _caps(), Path("/p"), [_server("docs", CapabilityStatus.APPROVED)]
    )
    image, audio, out, odd, app = assess(
        [
            _need("modality", "image_input"),
            _need("modality", "audio_input"),
            _need("modality", "image_output"),
            _need("modality", "smell"),
            _need("application", "Roblox Studio"),
        ],
        ctx,
    )
    assert image.status == "available"
    assert audio.status == "missing" and "do not take audio" in (audio.detail or "")
    assert out.status == "missing"
    assert odd.status == "unverified"
    assert app.status == "unverified" and "approved MCP servers: docs" in (app.detail or "")
    (unknown,) = assess([_need("modality", "image_input")], NeedContext("x", None, None))
    assert unknown.status == "unverified"


def test_reports_put_required_gaps_first_and_skip_what_is_there() -> None:
    ctx = NeedContext("claude-cli", _caps(), Path("/p"), find=_found("rojo"))  # type: ignore[arg-type]
    needs = assess(
        [
            _need("program", "stylua", required=False),
            _need("program", "rojo"),
            _need("application", "Roblox Studio"),
            _need("program", "selene"),
        ],
        ctx,
    )
    assert [n.name for n in gaps(needs)] == ["selene", "Roblox Studio", "stylua"]
    lines = report_lines(needs)
    assert lines[0] == "Not available for this task:"
    assert lines[1].startswith("- selene [program] missing")
    assert "recommended" in lines[3] and lines[-1] == "Available: rojo"
    section = prompt_section(needs)
    assert section is not None and "Do not claim results" in section and "rojo" not in section

    ready = assess([_need("program", "rojo")], ctx)
    assert report_lines(ready) == ["Needs: rojo (all available)"]
    assert prompt_section(ready) is None and report_lines([]) == []

    brief, _ = parse_brief({"summary": "Build it."}, source="t")
    assert brief is not None
    text = plan_message(brief.model_copy(update={"capability_needs": needs}))
    assert "Not available for this task:" in text
