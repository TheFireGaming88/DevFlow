"""Inspect a project folder: what it is, its conventions, and the tools it needs.

Detectors read files only. The one thing that runs is ``<tool> --version`` for tools
the project names, found on PATH, in the project folder (so toolchain shims such as
Rokit or Aftman report the pinned version), with a short timeout.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from devflow.core.clock import utcnow_iso
from devflow.core.redaction import redact_text
from devflow.domain.models import Project, ProjectProfile, SuggestedCheck, ToolStatus
from devflow.errors import ValidationError
from devflow.inspection.roblox import ROBLOX_TOOLS, RobloxFindings, inspect_roblox
from devflow.storage.db import Database
from devflow.storage.repositories import projects as projects_repo

MANIFESTS = {
    "pyproject.toml": "python",
    "package.json": "node",
    "Cargo.toml": "rust",
    "go.mod": "go",
}
MAX_FACTS = 40
MAX_FACT_CHARS = 400
VERSION_TIMEOUT = 5

Which = Callable[[str], str | None]


def tool_version(path: str, cwd: Path) -> str | None:
    try:
        done = subprocess.run(
            [path, "--version"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = (done.stdout or done.stderr or "").strip().splitlines()
    return lines[0][:80] if done.returncode == 0 and lines else None


def _checks(found: RobloxFindings, tools: dict[str, ToolStatus]) -> list[SuggestedCheck]:
    dirs = found.source_dirs or ["."]
    checks: list[SuggestedCheck] = []
    stylua = tools.get("stylua")
    if stylua and stylua.path and (found.has_stylua_config or "stylua" in found.pins):
        checks.append(
            SuggestedCheck(
                name="stylua",
                command=["stylua", "--check", *dirs],
                reason="StyLua is configured here; --check fails when files need formatting",
            )
        )
    selene = tools.get("selene")
    if selene and selene.path and found.has_selene_config:
        checks.append(
            SuggestedCheck(
                name="selene",
                command=["selene", *dirs],
                reason="selene.toml is present; selene lints the Luau sources",
            )
        )
    lune = tools.get("lune")
    if lune and lune.path and found.lune_test:
        name, rel = found.lune_test
        specs = f"; the project has {found.spec_files} *.spec files" if found.spec_files else ""
        checks.append(
            SuggestedCheck(
                name="tests",
                command=["lune", "run", name],
                reason=f"{rel} is the project's Lune test script{specs}. It passes when the "
                "script exits 0, so make sure a failing test makes it exit non-zero",
            )
        )
    rojo = tools.get("rojo")
    if rojo and rojo.path and found.rojo_projects:
        project_file, is_place = found.rojo_projects[0]
        output = "{tmp}/build." + ("rbxl" if is_place else "rbxm")
        gone = found.missing_paths[:3]
        missing = (
            f"; {', '.join(gone)} {'is' if len(gone) == 1 else 'are'} missing here, so it fails"
        )
        checks.append(
            SuggestedCheck(
                name="rojo_build",
                command=["rojo", "build", project_file, "--output", output],
                reason=f"{project_file} builds with Rojo; the file goes to a temporary folder,"
                " never the project" + (missing if found.missing_paths else ""),
            )
        )
    return checks


def inspect_project(
    root: Path,
    *,
    which: Which = shutil.which,
    version: Callable[[str, Path], str | None] = tool_version,
) -> ProjectProfile:
    """Inspect ``root`` (read-only apart from ``--version`` calls)."""
    if not root.is_dir():
        raise ValidationError(f"project path {root} is not a directory")
    kinds: list[str] = []
    files: list[str] = []
    facts: list[str] = []
    warnings: list[str] = []
    if (root / ".git").exists():
        kinds.append("git")
    manifests = [name for name in MANIFESTS if (root / name).is_file()]
    for name in manifests:
        kinds.append(MANIFESTS[name])
    files += manifests
    if manifests:
        facts.append(f"Manifests: {', '.join(manifests)}")
    tools: dict[str, ToolStatus] = {}
    checks: list[SuggestedCheck] = []
    roblox = inspect_roblox(root)
    if roblox is not None:
        kinds += ["roblox", "luau"]
        files += roblox.files
        facts += roblox.facts
        warnings += roblox.warnings
        if roblox.source_dirs:
            facts.append(f"Luau source folders: {', '.join(roblox.source_dirs)}")
        names = list(dict.fromkeys([*ROBLOX_TOOLS, *roblox.pins]))
        for name in names:
            path = which(name)
            tools[name] = ToolStatus(
                name=name,
                path=path,
                version=version(path, root) if path else None,
                pinned=roblox.pins.get(name),
            )
        checks = _checks(roblox, tools)
    clipped = [redact_text(f)[:MAX_FACT_CHARS] for f in facts[:MAX_FACTS]]
    return ProjectProfile(
        kinds=list(dict.fromkeys(kinds)),
        files=files[:50],
        facts=clipped,
        tools=list(tools.values()),
        suggested_checks=checks,
        warnings=[w[:300] for w in warnings[:20]],
        inspected_at=utcnow_iso(),
    )


def refresh_profile(db: Database, project_ref: str) -> Project:
    """Inspect the project's folder and store the result on the project."""
    with db.read() as conn:
        project = projects_repo.find(conn, project_ref)
    if not project.root_path:
        raise ValidationError(f"project {project.name} has no path to inspect")
    profile = inspect_project(Path(project.root_path))
    with db.transaction() as conn:
        return projects_repo.set_profile(conn, project.id, profile)


def profile_lines(profile: ProjectProfile) -> list[str]:
    """The profile as context lines: facts, then the tools on this machine."""
    lines = [f"- {f}" for f in profile.facts]
    if profile.tools:
        shown = []
        for t in profile.tools:
            if t.version and t.version.lower().startswith(t.name):
                state = t.version  # "stylua 2.7.0"
            else:
                state = f"{t.name} {t.version or ('installed' if t.path else 'not installed')}"
            pin = f" (project pins {t.pinned})" if t.pinned else ""
            shown.append(f"{state}{pin}")
        lines.append("- Tools on the DevFlow host: " + "; ".join(shown))
    return lines
