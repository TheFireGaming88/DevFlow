"""Chat attachments: stored in the DevFlow home, readable by the task's runtime (CHAT-010)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from devflow.chat.attachments import AttachmentService
from devflow.chat.service import ChatService, PreparedTurn
from devflow.config.settings import PlanningSettings, RoutineProfile
from devflow.context.builder import ContextBuilder
from devflow.domain.enums import TaskState
from devflow.errors import NotFoundError, UnsupportedOptionError, ValidationError
from devflow.orchestrator.runner import ExecutionRunner
from devflow.orchestrator.workflow_runner import WorkflowExecutor
from devflow.runtimes.base import RunRequest
from devflow.runtimes.claude_routine import ClaudeRoutineAdapter
from devflow.runtimes.registry import RuntimeRegistry
from devflow.storage.repositories import projects as projects_repo
from tests.conftest import FakeClaude
from tests.integration.test_chat_service import GOOD, Env, _fixture
from tests.integration.test_cli_runtimes import _use, configured, run  # noqa: F401
from tests.integration.test_workflow_runner import HAS_OK

PNG = bytes.fromhex("89504e470d0a1a0a") + b"not really a png, the fake runtime never decodes it"


@pytest.fixture
def env(home: Path, fake_claude: FakeClaude, tmp_path: Path) -> Env:
    e = Env(home, fake_claude, _fixture(tmp_path, GOOD))
    e.work = tmp_path / "game"  # type: ignore[attr-defined]
    e.work.mkdir()  # type: ignore[attr-defined]
    with e.ctx.db.transaction() as conn:
        projects_repo.create(conn, name="game", root_path=str(e.work))  # type: ignore[attr-defined]
    e.files = AttachmentService(e.ctx.db)  # type: ignore[attr-defined]
    return e


def _argv_dirs(call: dict[str, object]) -> list[str]:
    argv = [str(a) for a in call["argv"]]  # type: ignore[attr-defined]
    at = argv.index("--add-dir")
    end = next(i for i in range(at + 1, len(argv)) if argv[i].startswith("--"))
    return argv[at + 1 : end]


def test_an_attached_file_reaches_the_runtime_and_stays_out_of_the_project(env: Env) -> None:
    conv = env.chat.create_conversation(project="game")
    shot = env.files.add_bytes(conv.id, "../../error shot.png", PNG)  # type: ignore[attr-defined]
    assert shot.filename == "error shot.png" and shot.media_type == "image/png"
    assert shot.sha256 == hashlib.sha256(PNG).hexdigest() and shot.size_bytes == len(PNG)
    stored = env.files.path_of(shot)  # type: ignore[attr-defined]
    assert stored.read_bytes() == PNG
    assert env.work not in stored.parents  # type: ignore[attr-defined]

    turn = env.chat.submit(
        conv.id, "Why does this error happen?", runtime="claude-cli", attachments=[shot.id]
    )
    assert isinstance(turn, PreparedTurn)
    done = env.chat.execute(turn)
    assert done.task.state == TaskState.COMPLETED

    (call,) = env.fake.calls()
    stdin = str(call["stdin"])
    assert "# Attached files" in stdin
    assert f"- error shot.png (image/png, {len(PNG)} B): {stored.resolve()}" in stdin
    assert stdin.rstrip().endswith("Why does this error happen?")
    # The conversation's folder: earlier files stay readable, and so do later ones.
    assert _argv_dirs(call) == [str(stored.resolve().parent.parent)]
    bound = env.files.get(shot.id)  # type: ignore[attr-defined]
    assert bound.task_id == turn.task.id and bound.message_id == turn.user_message.id
    (event,) = [e for e in env.ctx.tasks.events(turn.task.id) if e.kind == "chat.attachments"]
    assert event.payload["files"] == [
        {"id": shot.id, "name": "error shot.png", "type": "image/png", "bytes": len(PNG)}
    ]


def test_a_message_without_attachments_names_no_file(env: Env) -> None:
    conv = env.chat.create_conversation(project="game")
    env.chat.send(conv.id, "hello", runtime="claude-cli")

    (call,) = env.fake.calls()
    assert "# Attached files" not in str(call["stdin"])


def test_an_attachment_goes_with_one_message_of_its_own_conversation(env: Env) -> None:
    conv = env.chat.create_conversation(project="game")
    other = env.chat.create_conversation(project="game")
    log = env.files.add_bytes(conv.id, "output.log", b"error: boom\n")  # type: ignore[attr-defined]
    with pytest.raises(ValidationError, match="another conversation"):
        env.chat.submit(other.id, "look", runtime="claude-cli", attachments=[log.id])
    env.chat.submit(conv.id, "look", runtime="claude-cli", attachments=[log.id, log.id])
    with pytest.raises(ValidationError, match="already sent"):
        env.chat.submit(conv.id, "again", runtime="claude-cli", attachments=[log.id])
    with pytest.raises(ValidationError, match="stays with it"):
        env.files.discard(log.id)  # type: ignore[attr-defined]
    with pytest.raises(NotFoundError):
        env.chat.submit(conv.id, "x", runtime="claude-cli", attachments=["att_missing"])


def test_limits_and_discard(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    import devflow.chat.attachments as attachments

    conv = env.chat.create_conversation(project="game")
    with pytest.raises(ValidationError, match="empty"):
        env.files.add_bytes(conv.id, "a.txt", b"")  # type: ignore[attr-defined]
    monkeypatch.setattr(attachments, "MAX_BYTES", 10)
    with pytest.raises(ValidationError, match="the limit is 10 B"):
        env.files.add_bytes(conv.id, "a.txt", b"x" * 11)  # type: ignore[attr-defined]
    with pytest.raises(ValidationError, match="at most 10 attachments"):
        env.chat.submit(
            conv.id, "x", runtime="claude-cli", attachments=[f"att_{i}" for i in range(11)]
        )
    with pytest.raises(NotFoundError):
        env.files.add_bytes("conv_missing", "a.txt", b"x")  # type: ignore[attr-defined]
    kept = env.files.add_bytes(conv.id, "a.txt", b"x")  # type: ignore[attr-defined]
    folder = env.files.path_of(kept).parent  # type: ignore[attr-defined]
    env.files.discard(kept.id)  # type: ignore[attr-defined]
    assert not folder.exists()
    with pytest.raises(NotFoundError):
        env.files.get(kept.id)  # type: ignore[attr-defined]


def test_a_cloud_routine_refuses_attachments(env: Env) -> None:
    routine = ClaudeRoutineAdapter(
        RoutineProfile(name="nightly", routine_id="trig_01ABCDEF", token_ref="env:UNUSED"),
        secret_resolver=lambda ref: "unused",
    )
    cli = env.runner.registry.get("claude-cli")
    env.runner = ExecutionRunner(
        env.ctx.db, env.ctx.tasks, env.ctx.approvals, RuntimeRegistry([cli, routine])
    )
    env.chat = ChatService(
        env.ctx.db,
        env.ctx.tasks,
        env.runner,
        ContextBuilder(env.ctx.db, env.ctx.settings.context),
    )
    conv = env.chat.create_conversation(project="game")
    shot = env.files.add_bytes(conv.id, "a.png", PNG)  # type: ignore[attr-defined]
    with pytest.raises(ValidationError, match="cannot read files on this machine"):
        env.chat.submit(conv.id, "look", runtime=routine.name, attachments=[shot.id])
    assert env.files.get(shot.id).message_id is None  # type: ignore[attr-defined]
    with pytest.raises(UnsupportedOptionError, match="cannot read files on this machine"):
        routine.validate(RunRequest(prompt="x", add_dirs=[Path("/somewhere")]))


def test_a_planned_turn_with_a_check_passes_the_folder_to_every_call(
    env: Env, fake_claude: FakeClaude, tmp_path: Path
) -> None:
    # The work call does not create ok.txt; the fix call (the second) does.
    env.use(_fixture(tmp_path, GOOD), FAKE_CLAUDE_WRITES=json.dumps({"2": {"ok.txt": "x"}}))
    context = ContextBuilder(env.ctx.db, env.ctx.settings.context)
    workflows = WorkflowExecutor(env.ctx.db, env.ctx.tasks, env.runner, env.ctx.approvals, context)
    env.chat = ChatService(
        env.ctx.db,
        env.ctx.tasks,
        env.runner,
        context,
        workflows=workflows,
        planning=PlanningSettings(fix_cycles=1),
    )
    with env.ctx.db.transaction() as conn:
        project = projects_repo.find(conn, "game")
        projects_repo.set_check(conn, project.id, HAS_OK, timeout_seconds=30)
    conv = env.chat.create_conversation(project="game")
    shot = env.files.add_bytes(conv.id, "a.png", PNG)  # type: ignore[attr-defined]
    turn = env.chat.submit(conv.id, "make ok.txt", runtime="claude-cli", attachments=[shot.id])
    assert isinstance(turn, PreparedTurn)
    done = env.chat.execute(turn)
    assert done.task.state == TaskState.COMPLETED

    folder = str(env.files.path_of(shot).resolve().parent.parent)  # type: ignore[attr-defined]
    work, fix = env.fake.calls()
    assert _argv_dirs(work) == [folder] and _argv_dirs(fix) == [folder]
    assert "# Attached files" in str(work["stdin"])


def test_cli_attach(
    capsys: pytest.CaptureFixture[str],
    configured: FakeClaude,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    home: Path,
) -> None:
    from devflow.app_context import open_app

    _use(monkeypatch, configured, _fixture(tmp_path, GOOD))
    assert run(capsys, "project", "add", "game", "--path", str(tmp_path))[0] == 0
    code, out, _ = run(capsys, "chat", "new", "--project", "game", "--json")
    conv_id = json.loads(out)["id"]
    shot = tmp_path / "shot.png"
    shot.write_bytes(PNG)
    code, out, err = run(
        capsys, "chat", "send", conv_id, "what is this?", "--attach", str(shot), "--quiet"
    )
    assert code == 0, err
    (call,) = configured.calls()
    assert "- shot.png (image/png" in str(call["stdin"])
    assert "--add-dir" in call["argv"]  # type: ignore[operator]
    # A message that is refused does not keep its copies.
    code, _, err = run(
        capsys, "chat", "send", conv_id, "x", "--attach", str(shot), "--runtime", "nope"
    )
    assert code != 0
    code, _, err = run(capsys, "chat", "send", conv_id, "x", "--attach", str(tmp_path / "gone"))
    assert code != 0 and "not a file" in err
    kept = open_app(home).attachments.for_conversation(conv_id)
    assert [a.filename for a in kept] == ["shot.png"] and kept[0].message_id is not None
