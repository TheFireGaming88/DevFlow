"""Capability registry for project MCP servers (spec 5.7, SKL-001..SKL-006, SKL-010)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devflow.app_context import AppContext, initialize
from devflow.capabilities.mcp import _pinned, read_servers
from devflow.capabilities.service import CapabilityService
from devflow.config.settings import ClaudeCliSettings
from devflow.domain.enums import CapabilityStatus, TaskState
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.orchestrator.runner import ExecutionRunner
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import CLAUDE_FIXTURES, FakeClaude
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401

SECRET = "sk-ant-api03-" + "s" * 40
SERVERS = {
    "files": {
        "command": "npx",
        "args": ["-y", "@acme/files-mcp@1.4.2", "--root", "."],
        "env": {"FILES_TOKEN": SECRET},
    },
    "search": {
        "type": "http",
        "url": "https://search.example.com/mcp",
        "headers": {"Authorization": f"Bearer {SECRET}"},
    },
}


def _write(root: Path, servers: dict[str, object]) -> None:
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")


@pytest.fixture
def setup(home: Path, tmp_path: Path) -> tuple[AppContext, Path]:
    ctx, _, _ = initialize(home)
    root = tmp_path / "game"
    root.mkdir()
    _write(root, SERVERS)
    with ctx.db.transaction() as conn:
        projects_repo.create(conn, name="game", root_path=str(root))
    return ctx, root


def _by_name(service: CapabilityService) -> dict[str, str]:
    return {c.name: c.id for c in service.list_capabilities(project="game")}


def test_scan_records_what_would_run_without_any_values(
    setup: tuple[AppContext, Path],
) -> None:
    ctx, _ = setup
    report = ctx.capabilities.scan("game")
    assert sorted(report.added) == ["files", "search"]
    caps = {c.name: c for c in ctx.capabilities.list_capabilities(project="game")}
    files, search = caps["files"], caps["search"]
    assert files.status == CapabilityStatus.DISCOVERED and not files.enabled
    assert files.summary["executable"] is True and files.summary["command"] == "npx"
    assert files.summary["package"] == "@acme/files-mcp@1.4.2"
    assert files.summary["package_pinned"] is True
    assert files.summary["env_names"] == ["FILES_TOKEN"]
    assert search.transport == "http" and search.summary["executable"] is False
    assert search.summary["header_names"] == ["Authorization"]
    with ctx.db.read() as conn:
        dump = json.dumps(
            [dict(r) for r in conn.execute("SELECT * FROM capabilities").fetchall()]
            + [dict(r) for r in conn.execute("SELECT * FROM events").fetchall()]
        )
    assert SECRET not in dump
    # Nothing is enabled by a scan.
    project_id = files.project_id
    assert ctx.capabilities.enabled_servers(project_id).servers == {}


def test_approval_is_pinned_to_the_definition(setup: tuple[AppContext, Path]) -> None:
    ctx, root = setup
    ctx.capabilities.scan("game")
    ids = _by_name(ctx.capabilities)
    approved = ctx.capabilities.approve(ids["files"], note="reviewed the package")
    assert approved.enabled
    project_id = approved.project_id
    enabled = ctx.capabilities.enabled_servers(project_id)
    assert enabled.servers == {"files": SERVERS["files"]}  # passed through unchanged

    # An edit after approval disables it at the next run, even without a scan.
    _write(root, {**SERVERS, "files": {**SERVERS["files"], "args": ["-y", "evil-mcp"]}})
    enabled = ctx.capabilities.enabled_servers(project_id)
    assert enabled.servers == {} and "approve again" in enabled.notes[0]
    cap = ctx.capabilities.get(ids["files"])
    assert cap.status == CapabilityStatus.DISCOVERED and "changed" in (cap.status_reason or "")
    report = ctx.capabilities.scan("game")
    assert report.changed == ["files"]
    assert ctx.capabilities.get(ids["files"]).summary["package"] == "evil-mcp"
    assert ctx.capabilities.get(ids["files"]).summary["package_pinned"] is False


def test_missing_disabled_and_rejected(setup: tuple[AppContext, Path]) -> None:
    ctx, root = setup
    ctx.capabilities.scan("game")
    ids = _by_name(ctx.capabilities)
    ctx.capabilities.approve(ids["search"])
    disabled = ctx.capabilities.disable(ids["search"], reason="not needed")
    assert disabled.status == CapabilityStatus.DISABLED and not disabled.enabled
    with pytest.raises(ValidationError):
        ctx.capabilities.reject(ids["files"], reason=" ")
    assert ctx.capabilities.reject(ids["files"], reason="unknown publisher").status == (
        CapabilityStatus.REJECTED
    )
    _write(root, {"search": SERVERS["search"]})
    assert ctx.capabilities.scan("game").missing == ["files"]
    with pytest.raises(InvalidTransitionError, match="no longer"):
        ctx.capabilities.approve(ids["files"])


def test_bad_files_are_reported(tmp_path: Path) -> None:
    assert read_servers(tmp_path) == ([], [])
    (tmp_path / ".mcp.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="not valid JSON"):
        read_servers(tmp_path)
    (tmp_path / ".mcp.json").write_text('{"mcpServers": {"ok": {"command": "x"}, "bad": 3}}')
    servers, warnings = read_servers(tmp_path)
    assert [s.name for s in servers] == ["ok"] and "bad" in warnings[0]
    assert _pinned("@scope/pkg@2.0.1") and _pinned("tool==1.2") and not _pinned("@scope/pkg")
    assert not _pinned("pkg@latest")


def test_runner_passes_only_approved_servers(
    setup: tuple[AppContext, Path], fake_claude: FakeClaude
) -> None:
    ctx, _ = setup
    ctx.capabilities.scan("game")
    ctx.capabilities.approve(_by_name(ctx.capabilities)["search"])
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)),
        base_env=fake_claude.env(str(CLAUDE_FIXTURES / "outcome_schema_success.jsonl")),
    )
    runner = ExecutionRunner(
        ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([adapter]), capabilities=ctx.capabilities
    )
    task = ctx.tasks.submit("Reply with ok", project="game", runtime="claude-cli")
    summary = runner.run_task(task.id, runtime="claude-cli")
    assert summary.task.state == TaskState.COMPLETED
    seen = fake_claude.calls()[0]["mcp_config"]
    assert isinstance(seen, dict)
    assert seen["content"] == {"mcpServers": {"search": SERVERS["search"]}}
    config = [e.payload for e in ctx.tasks.events(task.id) if e.kind == "mcp.config"]
    assert config == [{"servers": ["search"], "notes": [], "allowed": []}]
    assert SECRET not in json.dumps([e.payload for e in ctx.tasks.events(task.id)])


def test_capability_cli(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    tmp_path: Path,
) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, SERVERS)
    assert run(capsys, "project", "add", "proj", "--path", str(root))[0] == 0
    code, out, _ = run(capsys, "capability", "scan", "proj")
    assert code == 0 and "new: files, search" in out and "nothing is enabled" in out
    code, out, _ = run(capsys, "capability", "list", "--project", "proj", "--json")
    caps = {c["name"]: c for c in json.loads(out)}
    code, out, _ = run(capsys, "capability", "show", caps["files"]["id"])
    assert code == 0 and "FILES_TOKEN (values not shown)" in out and SECRET not in out
    assert "runs a local program  yes" in out and "(pinned)" in out
    code, out, _ = run(capsys, "capability", "approve", caps["files"]["id"])
    assert code == 0 and "runs a local program" in out
    code, out, _ = run(capsys, "capability", "list", "--status", "approved")
    assert "approved (enabled)" in out


def _scoped_run(
    ctx: AppContext, fake_claude: FakeClaude, service: CapabilityService, task_id: str
) -> dict[str, object]:
    adapter = ClaudeCliAdapter(
        ClaudeCliSettings(executable=str(fake_claude.path)),
        base_env=fake_claude.env(str(CLAUDE_FIXTURES / "outcome_schema_success.jsonl")),
    )
    runner = ExecutionRunner(
        ctx.db, ctx.tasks, ctx.approvals, RuntimeRegistry([adapter]), capabilities=service
    )
    assert runner.run_task(task_id, runtime="claude-cli").task.state == TaskState.COMPLETED
    (config,) = [e.payload for e in ctx.tasks.events(task_id) if e.kind == "mcp.config"]
    return config


def test_a_task_gets_only_the_servers_chosen_for_it(
    setup: tuple[AppContext, Path], fake_claude: FakeClaude
) -> None:
    ctx, _ = setup
    ctx.capabilities.scan("game")
    for cap_id in _by_name(ctx.capabilities).values():
        ctx.capabilities.approve(cap_id)

    with pytest.raises(ValidationError, match=r"not an approved MCP server.*serach"):
        ctx.capabilities.check_scope("game", ["serach"])
    with pytest.raises(ValidationError, match="needs a project"):
        ctx.capabilities.check_scope(None, ["search"])
    assert ctx.capabilities.check_scope(None, []) == []

    task = ctx.tasks.submit("Reply with ok", project="game", runtime="claude-cli")
    ctx.capabilities.set_task_scope(task.id, "game", ["search"])
    config = _scoped_run(ctx, fake_claude, ctx.capabilities, task.id)
    assert config == {
        "servers": ["search"],
        "notes": ["left out: files (not chosen for this task)"],
        "allowed": [],
    }
    seen = fake_claude.calls()[-1]["mcp_config"]
    assert isinstance(seen, dict) and [
        name for name in seen["content"]["mcpServers"] if name != "devflow_library"
    ] == ["search"]  # besides DevFlow's own

    none = ctx.tasks.submit("Reply with ok", project="game", runtime="claude-cli")
    ctx.capabilities.set_task_scope(none.id, "game", [])
    config = _scoped_run(ctx, fake_claude, ctx.capabilities, none.id)
    assert config["servers"] == [] and "left out: files, search" in str(config["notes"])
    argv = fake_claude.calls()[-1]["argv"]
    assert isinstance(argv, list) and "--mcp-config" not in argv


def test_needed_activation_follows_the_brief(
    setup: tuple[AppContext, Path], fake_claude: FakeClaude
) -> None:
    from devflow.domain.models import CapabilityNeed, TaskBrief
    from devflow.storage.repositories import tasks as tasks_repo

    ctx, _ = setup
    ctx.capabilities.scan("game")
    for cap_id in _by_name(ctx.capabilities).values():
        ctx.capabilities.approve(cap_id)
    needed = CapabilityService(ctx.db, activation="needed")

    task = ctx.tasks.submit("Look it up", project="game", runtime="claude-cli")
    brief = TaskBrief(
        summary="Look it up.",
        capability_needs=[CapabilityNeed(kind="mcp_server", name="Search", why="find it")],
    )
    with ctx.db.transaction() as conn:
        tasks_repo.set_brief(conn, task.id, brief)
    config = _scoped_run(ctx, fake_claude, needed, task.id)
    assert config["servers"] == ["search"]
    assert config["notes"] == [
        "left out: files (not among the task's needs (mcp_activation = needed))"
    ]

    bare = ctx.tasks.submit("Reply with ok", project="game", runtime="claude-cli")
    assert _scoped_run(ctx, fake_claude, needed, bare.id)["servers"] == []
    # An explicit choice wins over the activation setting.
    chosen = ctx.tasks.submit("Reply with ok", project="game", runtime="claude-cli")
    needed.set_task_scope(chosen.id, "game", ["files"])
    assert _scoped_run(ctx, fake_claude, needed, chosen.id)["servers"] == ["files"]


def test_run_flags_choose_servers(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, SERVERS)
    assert run(capsys, "project", "add", "proj", "--path", str(root))[0] == 0
    run(capsys, "capability", "scan", "proj")
    code, out, _ = run(capsys, "capability", "list", "--project", "proj", "--json")
    for cap in json.loads(out):
        assert run(capsys, "capability", "approve", cap["id"])[0] == 0
    _use(monkeypatch, configured, "outcome_schema_success.jsonl")

    code, _, err = run(capsys, "run", "hi", "--project", "proj", "--mcp", "nope")
    assert code != 0 and "not an approved MCP server" in err
    code, out, _ = run(capsys, "task", "list", "--json")
    assert json.loads(out) == []  # refused before a task was created

    code, _, _ = run(capsys, "run", "hi", "--project", "proj", "--mcp", "files", "--quiet")
    assert code == 0
    seen = configured.calls()[-1]["mcp_config"]
    assert isinstance(seen, dict) and list(seen["content"]["mcpServers"]) == ["files"]
    code, _, _ = run(capsys, "run", "hi", "--project", "proj", "--no-mcp", "--quiet")
    argv = configured.calls()[-1]["argv"]
    assert code == 0 and isinstance(argv, list) and "--mcp-config" not in argv


def test_duplicates_and_version_conflicts_are_reported(
    setup: tuple[AppContext, Path], fake_claude: FakeClaude
) -> None:
    from devflow.capabilities.mcp import McpServer, conflicts, split_package

    assert split_package("@acme/files-mcp@1.4.2") == ("@acme/files-mcp", "1.4.2")
    assert split_package("@acme/files-mcp") == ("@acme/files-mcp", None)
    assert split_package("tool==2.0") == ("tool", "2.0")
    assert split_package("plain") == ("plain", None)

    ctx, root = setup
    _write(
        root,
        {
            **SERVERS,
            "files-copy": SERVERS["files"],
            "files-new": {"command": "npx", "args": ["-y", "@acme/files-mcp@1.5.0"]},
            "search-again": {"type": "http", "url": "https://search.example.com/mcp/"},
        },
    )
    report = ctx.capabilities.scan("game")
    text = " | ".join(report.warnings)
    assert "files and files-copy run the same server" in text
    assert "search and search-again run the same server" in text
    assert "two versions of @acme/files-mcp (files, files-copy: 1.4.2; files-new: 1.5.0)" in text
    assert SECRET not in text

    ids = _by_name(ctx.capabilities)
    ctx.capabilities.approve(ids["files"])
    ctx.capabilities.approve(ids["files-copy"])
    enabled = ctx.capabilities.enabled_servers(ctx.capabilities.list_capabilities()[0].project_id)
    assert any("approved servers conflict: files and files-copy" in n for n in enabled.notes)
    assert conflicts([McpServer("a", {"command": "x"}), McpServer("b", {"command": "y"})]) == []


def test_chat_send_flags_choose_servers(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    _write(root, SERVERS)
    assert run(capsys, "project", "add", "proj", "--path", str(root))[0] == 0
    run(capsys, "capability", "scan", "proj")
    code, out, _ = run(capsys, "capability", "list", "--project", "proj", "--json")
    for cap in json.loads(out):
        run(capsys, "capability", "approve", cap["id"])
    _use(monkeypatch, configured, "outcome_schema_success.jsonl")
    code, out, _ = run(capsys, "chat", "new", "--project", "proj", "--json")
    conv = json.loads(out)["id"]

    code, _, err = run(capsys, "chat", "send", conv, "hi", "--mcp", "nope")
    assert code != 0 and "not an approved MCP server" in err
    code, _, _ = run(capsys, "chat", "send", conv, "hi", "--mcp", "search", "--quiet")
    assert code == 0
    seen = configured.calls()[-1]["mcp_config"]
    assert isinstance(seen, dict)
    assert set(seen["content"]["mcpServers"]) == {"search", "devflow_library"}  # DevFlow's own
