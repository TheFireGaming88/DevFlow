"""Opt-in checks against the real, installed Claude Code CLI.

Run with ``DEVFLOW_LIVE_CLAUDE=1 pytest tests/live``. Each test makes one tiny call on
the ``haiku`` alias at effort ``low`` and uses the plan of whoever is signed in to the
CLI on this machine. The child gets a minimal environment so that variables of an
enclosing Claude Code session do not leak into the run.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.config.settings import ClaudeCliSettings
from devflow.domain.enums import TaskState
from devflow.orchestrator.runner import ExecutionRunner
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("DEVFLOW_LIVE_CLAUDE") != "1",
        reason="set DEVFLOW_LIVE_CLAUDE=1 to run live Claude Code checks",
    ),
]

KEEP = [
    "PATH",
    "HOME",
    "LANG",
    "HTTPS_PROXY",
    "https_proxy",
    "NO_PROXY",
    "no_proxy",
    "NODE_EXTRA_CA_CERTS",
    "SSL_CERT_FILE",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "SYSTEMROOT",
]


def _adapter() -> ClaudeCliAdapter:
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    return ClaudeCliAdapter(ClaudeCliSettings(), base_env=env)


def test_live_describe() -> None:
    status = _adapter().describe()
    assert status.available, status.detail
    assert status.auth.get("loggedIn") is True


def test_live_run_end_to_end(home: Path, tmp_path: Path) -> None:
    ctx, _, _ = initialize(home)
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([_adapter()]))
    task = ctx.tasks.submit("Reply with the single word ok. Do not use any tools.")
    summary = runner.run_task(
        task.id,
        runtime="claude-cli",
        model="haiku",
        effort="low",
        cwd=tmp_path,
        timeout_seconds=180,
    )
    assert summary.result.status == "succeeded", summary.result.error
    assert summary.task.state == TaskState.COMPLETED
    assert summary.result.metrics["api_key_source"] == "none"
    assert any("haiku" in m for m in summary.result.effective_models)
    outcome = ctx.tasks.outcome(task.id)
    assert outcome is not None
    assert "structured outcome matches the DevFlow schema" in outcome.validation.checks_passed


def test_live_workflow_with_a_devflow_check(home: Path, tmp_path: Path) -> None:
    """One real runtime step writes a file; DevFlow's own check verifies it."""
    import sys

    from devflow.domain.workflow import parse_workflow
    from devflow.orchestrator.workflow_runner import WorkflowExecutor
    from devflow.storage.repositories import workflows as workflows_repo

    ctx, _, _ = initialize(home)
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([_adapter()]))
    check = "import pathlib,sys; sys.exit(pathlib.Path('ok.txt').read_text().strip() != 'ok')"
    wf = parse_workflow(
        {
            "id": "live.write_ok",
            "version": 1,
            "domain": "general",
            "steps": [
                {
                    "id": "write",
                    "type": "runtime_execution",
                    "prompt": "Create the file ok.txt containing exactly: ok",
                },
                {
                    "id": "check",
                    "type": "deterministic_validation",
                    "depends_on": ["write"],
                    "command": [sys.executable, "-c", check],
                },
            ],
            "budgets": {"max_runtime_calls": 1},
        }
    )
    with ctx.db.transaction() as conn:
        workflows_repo.register_version(conn, wf, provenance={"source": "live test"})
    executor = WorkflowExecutor(ctx.db, ctx.tasks, runner, ctx.approvals)
    summary = executor.start(
        "live.write_ok",
        "Write ok.txt",
        runtime="claude-cli",
        model="haiku",
        effort="low",
        cwd=tmp_path,
        timeout_seconds=180,
    )
    assert summary.task.state == TaskState.COMPLETED, summary.steps
    assert (tmp_path / "ok.txt").read_text().strip() == "ok"
    assert summary.outcome is not None
    assert any(
        p.startswith("DevFlow check check:") for p in summary.outcome.validation.checks_passed
    )


def test_live_research_fetches_and_cites(home: Path, tmp_path: Path) -> None:
    """One real research call: DevFlow sees the fetch itself and keeps a cited bundle."""
    from devflow.config.settings import ResearchSettings
    from devflow.research.service import ResearchService

    ctx, _, _ = initialize(home)
    runner = ExecutionRunner(ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([_adapter()]))
    research = ResearchService(
        ctx.db,
        ctx.tasks,
        runner,
        ResearchSettings(model="haiku", effort="low", timeout_seconds=300),
    )
    summary = research.ask(
        "What is the latest stable Python release listed on https://www.python.org/downloads/ ?"
        " Fetch that page and cite it.",
        cwd=tmp_path,
    )
    assert summary.task.state == TaskState.COMPLETED, summary.task.error
    assert summary.run is not None and summary.run.bundle is not None
    bundle = summary.run.bundle
    assert any(s.fetched and "python.org" in s.url for s in bundle.sources), bundle.sources
    assert summary.outcome is not None and summary.outcome.validation.checks_passed
