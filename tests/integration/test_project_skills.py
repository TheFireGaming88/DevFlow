"""Project skills in the capability registry (spec SKL-001, SKL-004, SKL-010)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.capabilities.skills import executable_parts, read_skills
from devflow.domain.enums import CapabilityKind
from devflow.errors import InvalidTransitionError
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude
from tests.integration.test_cli_runtimes import configured, run  # noqa: F401

SECRET = "sk-ant-api03-" + "q" * 40


def _skill(root: Path, folder: str, text: str, **files: str) -> Path:
    path = root / ".claude" / "skills" / folder
    path.mkdir(parents=True, exist_ok=True)
    (path / "SKILL.md").write_text(text, encoding="utf-8")
    for name, content in files.items():
        target = path / name.replace("__", "/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "game"
    root.mkdir()
    _skill(
        root,
        "style-guide",
        f"---\ndescription: House Luau style. Token {SECRET}\n---\nUse tabs.\n",
    )
    _skill(
        root,
        "deploy",
        "---\nname: ship-it\nallowed-tools: Bash(./scripts/deploy.sh *) Read\n"
        "disable-model-invocation: true\n---\nRun the deploy.\nBranch: !`git branch`\n",
        scripts__deploy="#!/bin/sh\necho deploy\n",
        **{"scripts__check.py": "print('ok')\n"},
    )
    _skill(root, "broken", "---\nname: [unclosed\n---\nbody\n")
    (root / ".claude" / "skills" / "no-file").mkdir()
    commands = root / ".claude" / "commands"
    commands.mkdir(parents=True)
    (commands / "review.md").write_text("Review the diff.\n", encoding="utf-8")
    (commands / "style-guide.md").write_text("Older copy.\n", encoding="utf-8")
    return root


def test_read_skills_tells_instructions_from_executable_parts(project: Path) -> None:
    skills, warnings = read_skills(project)
    by_name = {s.name: s for s in skills}
    assert sorted(by_name) == ["broken", "review", "ship-it", "style-guide"]
    guide, ship = by_name["style-guide"], by_name["ship-it"]
    assert guide.summary["executable"] is False and executable_parts(guide.summary) == []
    assert SECRET not in json.dumps(guide.summary) and guide.summary["description"]
    assert ship.source == ".claude/skills/deploy/SKILL.md" and not ship.legacy
    # A .py file counts as a script; a file without a script suffix only if executable.
    assert ship.summary["scripts"] == ["scripts/check.py"]
    assert ship.summary["allowed_tools"] == ["Bash(./scripts/deploy.sh *)", "Read"]
    assert ship.summary["shell_commands"] is True
    assert ship.summary["model_invocation"] is False
    parts = " | ".join(executable_parts(ship.summary))
    assert "scripts/check.py" in parts and "Bash(./scripts/deploy.sh *)" in parts
    assert by_name["review"].legacy is True
    assert any("not valid YAML" in w for w in warnings)
    assert any("both define 'style-guide'" in w for w in warnings)


def _ctx(home: Path, root: Path) -> AppContext:
    ctx, _, _ = initialize(home)
    with ctx.db.transaction() as conn:
        projects_repo.create(conn, name="game", root_path=str(root))
    return ctx


def test_scan_lists_skills_and_tracks_changes(home: Path, project: Path) -> None:
    ctx = _ctx(home, project)
    report = ctx.capabilities.scan("game")
    assert "skill ship-it" in report.added and "skill review" in report.added
    assert any("skill ship-it" in w and "can run things" in w for w in report.warnings)
    skills = [
        c
        for c in ctx.capabilities.list_capabilities(project="game")
        if c.kind == CapabilityKind.SKILL
    ]
    assert {c.transport for c in skills} == {"skill", "command"}
    ship = next(c for c in skills if c.name == "ship-it")
    for decide in (
        lambda: ctx.capabilities.approve(ship.id),
        lambda: ctx.capabilities.disable(ship.id),
        lambda: ctx.capabilities.reject(ship.id, reason="no"),
    ):
        with pytest.raises(InvalidTransitionError, match="loads a project's skills itself"):
            decide()

    (project / ".claude" / "skills" / "deploy" / "scripts" / "check.py").write_text("print(2)\n")
    (project / ".claude" / "commands" / "review.md").unlink()
    again = ctx.capabilities.scan("game")
    assert "skill ship-it" in again.changed and "skill review" in again.missing
    assert "skill style-guide" in again.unchanged
    # Skills never reach a run's MCP configuration.
    assert ctx.capabilities.enabled_servers(ship.project_id).servers == {}


def test_capability_cli_shows_skills(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    project: Path,
) -> None:
    assert run(capsys, "project", "add", "game", "--path", str(project))[0] == 0
    code, out, _ = run(capsys, "capability", "scan", "game")
    assert code == 0 and "skill ship-it" in out and "listed for review" in out
    code, out, _ = run(capsys, "capability", "list", "--project", "game")
    assert "listed (Claude Code loads it)" in out
    code, out, _ = run(capsys, "capability", "list", "--project", "game", "--json")
    ship = next(c for c in json.loads(out) if c["name"] == "ship-it")
    code, out, _ = run(capsys, "capability", "show", ship["id"])
    assert code == 0 and "skill (skill)" in out and "scripts/check.py" in out
    assert "only when asked" in out
    code, _, err = run(capsys, "capability", "approve", ship["id"])
    assert code != 0 and "nothing to approve" in err
