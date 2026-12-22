from __future__ import annotations

from devflow.config.settings import ContextSettings
from devflow.context.builder import HEADER, ContextBuilder
from devflow.core.clock import utcnow_iso
from devflow.domain.enums import KnowledgeStatus, MessageRole, Scope, TaskState, ValidationStatus
from devflow.domain.models import TaskOutcome, ValidationRecord
from devflow.orchestrator.task_service import TaskService
from devflow.storage.db import Database
from devflow.storage.repositories import conversations as conv_repo
from devflow.storage.repositories import experience as exp_repo
from devflow.storage.repositories import outcomes as outcomes_repo
from devflow.storage.repositories import projects as projects_repo


def _setup(db: Database, turns: int) -> tuple[str, str]:
    with db.transaction() as conn:
        project = projects_repo.create(conn, name="game", root_path="/work/game")
        projects_repo.update_instructions(conn, project.id, "Always use Luau strict mode.")
        conv = conv_repo.create(conn, title="chat", project_id=project.id)
        exp_repo.create(
            conn,
            project_id=project.id,
            scope=Scope.PROJECT,
            kind="lesson",
            statement="Leaderboard data lives in the PlayerStats DataStore",
            evidence=["e"],
            confidence=0.7,
            provenance={},
            status=KnowledgeStatus.VALIDATED,
        )
        exp_repo.create(
            conn,
            project_id=project.id,
            scope=Scope.PROJECT,
            kind="lesson",
            statement="Leaderboard candidate that nobody approved",
            evidence=["e"],
            confidence=0.5,
            provenance={},
        )
    service = TaskService(db)
    for i in range(turns):
        task = service.submit(f"request number {i}", project="game", conversation_id=conv.id)
        service.transition(task.id, TaskState.PLANNING)
        with db.transaction() as conn:
            conv_repo.add_message(
                conn,
                conversation_id=conv.id,
                role=MessageRole.USER,
                content=f"user message {i}",
                task_id=task.id,
            )
            conv_repo.add_message(
                conn,
                conversation_id=conv.id,
                role=MessageRole.ASSISTANT,
                content=f"reply {i}",
                task_id=task.id,
            )
            outcomes_repo.upsert(
                conn,
                TaskOutcome(
                    task_id=task.id,
                    summary=f"summary of task {i}",
                    validation=ValidationRecord(status=ValidationStatus.PASSED),
                    decisions=[f"decision {i}"],
                    open_issues=[f"issue {i}"],
                    created_at=utcnow_iso(),
                ),
            )
    return project.id, conv.id


def test_precedence_order_and_compaction(db: Database) -> None:
    project_id, conv_id = _setup(db, turns=6)
    builder = ContextBuilder(db, ContextSettings(recent_messages=4))
    pack = builder.build("fix the leaderboard", project_id=project_id, conversation_id=conv_id)
    text = pack.text
    assert text.startswith(HEADER)
    order = [
        text.index(h)
        for h in (
            "## Project: game",
            "Always use Luau strict mode.",
            "## Validated knowledge",
            "## Earlier in this conversation",
            "## Recent messages",
        )
    ]
    assert order == sorted(order)
    assert "PlayerStats DataStore" in text
    assert "nobody approved" not in text  # candidates never reach context
    # Older messages are replaced by their task outcomes; recent ones stay verbatim.
    assert "summary of task 0" in text and "decision 0" in text and "issue 0" in text
    assert "user message 0" not in text
    assert "user message 5" in text and "reply 5" in text
    assert "summary of task 5" not in text
    names = [s["name"] for s in pack.stats()["sections"]]
    assert names == ["project", "validated_knowledge", "earlier_work", "recent_messages"]
    assert not pack.truncated


def test_budget_trims_lowest_precedence_first(db: Database) -> None:
    project_id, conv_id = _setup(db, turns=80)
    builder = ContextBuilder(
        db, ContextSettings(budget_chars=2_000, recent_messages=200, max_prior_outcomes=0)
    )
    pack = builder.build("leaderboard", project_id=project_id, conversation_id=conv_id)
    assert pack.truncated
    assert len(pack.text) <= 2_000
    assert "Always use Luau strict mode." in pack.text
    assert "PlayerStats DataStore" in pack.text
    # The newest messages survive; the oldest are dropped.
    assert "reply 79" in pack.text and "user message 0" not in pack.text
    assert "lines omitted" in pack.text


def test_empty_context_without_project_or_history(db: Database) -> None:
    pack = ContextBuilder(db, ContextSettings()).build(
        "hello", project_id=None, conversation_id=None
    )
    assert pack.text == "" and pack.sections == []
