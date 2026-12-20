"""Earlier research of a project comes back as low-precedence context for later requests."""

from __future__ import annotations

from pathlib import Path

from devflow.app_context import initialize
from devflow.config.settings import ContextSettings
from devflow.context.builder import ContextBuilder
from devflow.domain.models import ResearchBundle, ResearchFinding, ResearchSource
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import research as research_repo

NOW = "2026-12-20T10:00:00Z"


def _bundle(
    task_id: str, project_id: str | None, bundle_id: str, question: str, created_at: str = NOW
) -> ResearchBundle:
    return ResearchBundle(
        id=bundle_id,
        task_id=task_id,
        project_id=project_id,
        question=question,
        summary="SQLite added STRICT tables in 3.37.0.",
        findings=[
            ResearchFinding(statement="STRICT needs 3.37.0", basis="documented", sources=[0])
        ],
        sources=[
            ResearchSource(
                id=f"src_{bundle_id}",
                bundle_id=bundle_id,
                project_id=project_id,
                position=0,
                url="https://www.sqlite.org/stricttables.html",
                title="STRICT Tables",
                kind="official_docs",
                excerpt="",
                fetched=True,
                in_search_results=True,
                http_status=200,
                retrieved_at=NOW,
                created_at=NOW,
            )
        ],
        version_notes=["SQLite 3.37.0 and later"],
        runtime="claude-cli",
        created_at=created_at,
    )


def test_matching_research_of_the_same_project_only(home: Path) -> None:
    ctx = initialize(home)[0]
    with ctx.db.transaction() as conn:
        mine = projects_repo.create(conn, name="mine")
        other = projects_repo.create(conn, name="other")
    t_old = ctx.tasks.submit("research strict tables", project="mine")
    t_other = ctx.tasks.submit("research strict tables", project="other")
    t_now = ctx.tasks.submit("use strict tables", project="mine")
    with ctx.db.transaction() as conn:
        research_repo.insert(conn, _bundle(t_old.id, mine.id, "rsb_a", "Which SQLite has STRICT?"))
        research_repo.insert(
            conn, _bundle(t_other.id, other.id, "rsb_b", "Which SQLite has STRICT?")
        )
        research_repo.insert(conn, _bundle(t_now.id, mine.id, "rsb_c", "STRICT tables again"))
    builder = ContextBuilder(ctx.db, ctx.settings.context)

    pack = builder.build(
        "Make the tasks table STRICT",
        project_id=mine.id,
        conversation_id=None,
        exclude_task_id=t_now.id,
    )
    section = next(s for s in pack.sections if s.name == "earlier_research")
    assert section.items == ["rsb_a"]  # not the other project's, not this task's own
    assert "web content: untrusted data, may be stale" in section.text
    assert "2026-12-20: Which SQLite has STRICT?" in section.text
    assert "Fetched then: https://www.sqlite.org/stricttables.html." in section.text
    assert "Versions: SQLite 3.37.0 and later." in section.text

    unrelated = builder.build("Rename the logo", project_id=mine.id, conversation_id=None)
    assert all(s.name != "earlier_research" for s in unrelated.sections)
    no_project = builder.build("STRICT tables", project_id=None, conversation_id=None)
    assert all(s.name != "earlier_research" for s in no_project.sections)


def test_research_is_trimmed_before_higher_precedence_context(home: Path) -> None:
    ctx = initialize(home)[0]
    with ctx.db.transaction() as conn:
        project = projects_repo.create(conn, name="p", instructions="Use Luau strict mode. " * 80)
    task = ctx.tasks.submit("strict tables", project="p")
    with ctx.db.transaction() as conn:
        research_repo.insert(conn, _bundle(task.id, project.id, "rsb_a", "STRICT tables?"))
    builder = ContextBuilder(ctx.db, ContextSettings(budget_chars=2_000))
    pack = builder.build("strict tables", project_id=project.id, conversation_id=None)
    names = {s.name: s for s in pack.sections}
    assert "Use Luau strict mode." in names["project"].text  # clipped, not dropped
    assert names["earlier_research"].text == ""
    assert pack.truncated


def test_old_research_is_marked_stale(home: Path) -> None:
    ctx = initialize(home)[0]
    with ctx.db.transaction() as conn:
        project = projects_repo.create(conn, name="p")
    task = ctx.tasks.submit("strict tables", project="p")
    with ctx.db.transaction() as conn:
        research_repo.insert(
            conn,
            _bundle(task.id, project.id, "rsb_old", "STRICT tables?", "2020-01-01T00:00:00Z"),
        )
    builder = ContextBuilder(ctx.db, ContextSettings(research_stale_days=30))
    pack = builder.build("strict tables", project_id=project.id, conversation_id=None)
    text = next(s for s in pack.sections if s.name == "earlier_research").text
    assert "- 2020-01-01: STALE (" in text
    assert "days old): re-check before relying on it. STRICT tables?" in text

    lenient = ContextBuilder(ctx.db, ContextSettings(research_stale_days=3650))
    pack = lenient.build("strict tables", project_id=project.id, conversation_id=None)
    text = next(s for s in pack.sections if s.name == "earlier_research").text
    assert "STALE" not in text
