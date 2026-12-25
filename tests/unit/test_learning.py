"""When a lesson starts to count, and which ones a request is given."""

from __future__ import annotations

import pytest

from devflow.config.settings import ContextSettings
from devflow.context.builder import ContextBuilder
from devflow.core.clock import utcnow_iso
from devflow.domain.enums import KnowledgeStatus, Scope, ValidationStatus
from devflow.domain.models import ExperienceRecord, Task, TaskOutcome, ValidationRecord
from devflow.errors import InvalidTransitionError
from devflow.experience.service import ExperienceService
from devflow.orchestrator.intake import EVENT, Feedback
from devflow.orchestrator.task_service import TaskService
from devflow.storage.db import Database
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories.experience import same_lesson

RULE = "Anchor every part of a map before the map is saved"


@pytest.fixture
def service(db: Database) -> ExperienceService:
    with db.transaction() as conn:
        projects_repo.create(conn, name="Obby", root_path=None)
    return ExperienceService(db)


def work(db: Database, kind: str = "make", **intake: object) -> Task:
    tasks = TaskService(db)
    task = tasks.submit("do it", project="Obby")
    tasks.add_event(task.id, EVENT, {"kind": kind, **intake})
    return task


def outcome(task: Task, *statements: str, checks: list[str] | None = None) -> TaskOutcome:
    return TaskOutcome(
        task_id=task.id,
        summary="done",
        validation=ValidationRecord(status=ValidationStatus.PARTIAL, checks_passed=checks or []),
        metrics={"lessons": [{"statement": s, "evidence": "it held"} for s in statements]},
        created_at=utcnow_iso(),
    )


def says(statement: str, quote: str = "troppo scuro", lasting: bool = True) -> Feedback:
    return Feedback(statement=statement, quote=quote, lasting=lasting)


@pytest.mark.parametrize(
    ("other", "same"),
    [
        ("Always anchor every part of the map before the map is saved.", True),
        ("Anchor every parts of maps before a map is saved", True),
        ("Do not anchor every part of a map before the map is saved", False),
        ("Anchor every part of a map after the map is saved", False),
        ("Anchor parts", False),
    ],
)
def test_near_identical_means_no_word_that_matters_differs(other: str, same: bool) -> None:
    assert same_lesson(RULE, other) is same and same_lesson(other, RULE) is same


def test_a_lesson_counts_once_a_second_task_finds_it(
    db: Database, service: ExperienceService
) -> None:
    first = work(db, areas=["level_design"], styles=["low-poly"])
    (made,) = service.extract_from_outcome(first, outcome(first, RULE)).created
    assert made.status == KnowledgeStatus.CANDIDATE
    assert made.provenance["areas"] == ["level_design"]
    assert made.provenance["styles"] == ["low-poly"]
    # The same task saying it twice proves nothing.
    again = service.extract_from_outcome(first, outcome(first, RULE))
    assert again.duplicates == [made.id] and not again.validated

    second = work(db)
    report = service.extract_from_outcome(second, outcome(second, f"Always {RULE.lower()}."))
    assert report.validated == [made.id] and not report.created
    held = service.get(made.id)
    assert held.status == KnowledgeStatus.VALIDATED and len(held.evidence) == 2
    assert held.provenance["validated_via"] == "another task found the same"


def test_a_guess_and_a_discarded_lesson_do_not_come_back_by_themselves(
    db: Database, service: ExperienceService
) -> None:
    first, second, third = work(db), work(db), work(db)
    guess = "The physics step probably needs a smaller timestep"
    (made,) = service.extract_from_outcome(first, outcome(first, guess)).created
    assert not service.extract_from_outcome(second, outcome(second, guess)).validated

    service.reject(made.id, reason="no")
    for task in (second, third):
        report = service.extract_from_outcome(task, outcome(task, guess))
        assert not report.created and report.rejected[0]["reason"] == "the user discarded it before"


def test_devflows_own_checks_speak_for_a_lesson(db: Database, service: ExperienceService) -> None:
    task = work(db)
    noted = service.propose(task, "Keep the remote names in one module", "it was a mess")
    report = service.extract_from_outcome(
        task, outcome(task, RULE, checks=["DevFlow check tests: passed"])
    )
    assert set(report.validated) == {noted.created[0].id, report.created[0].id}
    assert report.as_dict()["created"] == []  # nothing is left for the user to look at


def test_a_good_rating_holds_and_can_be_taken_back(
    db: Database, service: ExperienceService
) -> None:
    task = work(db)
    (made,) = service.extract_from_outcome(task, outcome(task, RULE)).created
    assert service.rate(task.id, 1) == [made.id]
    assert service.get(made.id).status == KnowledgeStatus.VALIDATED
    service.rate(task.id, -1, "no")
    assert service.get(made.id).status == KnowledgeStatus.CANDIDATE


def test_what_the_user_says_counts_at_once(db: Database, service: ExperienceService) -> None:
    before = work(db, areas=["modeling_3d"], styles=["anime-ink"])
    assert before.project_id
    learned = service.learn_feedback(
        before,
        [
            says("Keep the outlines of anime models thin", "contorni troppo spessi"),
            says("Make this sword longer", lasting=False),
            says("Models in Obby are never higher than ten studs"),
            says("Put every model into assets/models of the repository"),
            says("The key is sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA for staging"),
        ],
    )
    taste, named, path = learned
    assert taste.status == KnowledgeStatus.VALIDATED and taste.scope == Scope.GLOBAL
    assert taste.project_id is None  # it stays when the project is forgotten
    assert taste.evidence == ["contorni troppo spessi"]
    assert taste.provenance["quote"] == "contorni troppo spessi"
    assert taste.provenance["styles"] == ["anime-ink"]
    assert named.scope == path.scope == Scope.PROJECT and named.project_id == before.project_id

    # Said again it is no second lesson; said again after a removal it holds again.
    again = says("Keep the outlines of anime models thin", "ancora troppo spessi")
    assert service.learn_feedback(before, [again]) == []
    assert service.get(taste.id).evidence == ["contorni troppo spessi", "ancora troppo spessi"]
    service.invalidate(taste.id, reason="removed")
    assert [r.id for r in service.learn_feedback(before, [again])] == [taste.id]


def test_feedback_on_code_stays_in_the_project(db: Database, service: ExperienceService) -> None:
    task = work(db, areas=["programming"])
    (made,) = service.learn_feedback(task, [says("Write comments in Italian in every script")])
    assert made.scope == Scope.PROJECT


def test_a_removal_can_be_taken_back(db: Database, service: ExperienceService) -> None:
    task = work(db)
    (made,) = service.extract_from_outcome(task, outcome(task, RULE)).created
    with pytest.raises(InvalidTransitionError):
        service.restore(made.id)
    service.reject(made.id, reason="x")
    assert service.restore(made.id).status == KnowledgeStatus.CANDIDATE
    service.promote(made.id)
    service.invalidate(made.id, reason="x")
    assert service.restore(made.id).status == KnowledgeStatus.VALIDATED


def lesson(db: Database, statement: str, **provenance: object) -> ExperienceRecord:
    with db.transaction() as conn:
        return experience_repo.create(
            conn,
            project_id=None,
            scope=Scope.GLOBAL,
            kind="lesson",
            statement=statement,
            evidence=["seen"],
            confidence=0.8,
            provenance=dict(provenance),
            status=KnowledgeStatus.VALIDATED,
        )


def test_the_most_telling_lessons_come_first(db: Database) -> None:
    words = lesson(db, "A sword needs a grip that is thinner than its guard")
    lesson(db, "Shop menus close with the escape key", areas=["ui"])
    area = lesson(db, "Freeze every transform", areas=["modeling_3d"])
    style = lesson(db, "Two shades per colour", areas=["modeling_3d"], styles=["ink"])
    other = lesson(db, "Wide bevels everywhere", areas=["modeling_3d"], styles=["toy"])
    user = lesson(db, "No capes", areas=["modeling_3d"], source="user feedback", quote="niente")
    everywhere = lesson(db, "Answer briefly", source="user feedback", quote="corto")
    with db.read() as conn:
        found = experience_repo.for_request(
            conn, "a sword", project_id=None, areas=["modeling_3d"], styles=["ink"]
        )
        few = experience_repo.for_request(
            conn, "a sword", project_id=None, areas=["modeling_3d"], styles=["ink"], limit=2
        )
    assert [r.id for r in found] == [r.id for r in (user, everywhere, style, area, words, other)]
    assert few == found[:2]


def test_twelve_lessons_unless_the_user_chose_a_number(db: Database) -> None:
    for n in range(15):
        lesson(db, f"Rule number {n} for menus", areas=["ui"])

    def given(settings: ContextSettings) -> int:
        pack = ContextBuilder(db, settings).build(
            "x", project_id=None, conversation_id=None, areas=["ui"]
        )
        return sum(len(s.items) for s in pack.sections)

    assert given(ContextSettings()) == 12
    assert given(ContextSettings(max_experience_items=3)) == 3
    assert given(ContextSettings(max_experience_items=0)) == 0


def test_the_section_asks_to_hold_the_result_against_it(db: Database) -> None:
    lesson(db, "No capes", areas=["ui"], source="user feedback", quote="niente mantelli")
    lesson(db, "Two shades per colour", areas=["ui"], styles=["ink"])
    pack = ContextBuilder(db, ContextSettings()).build(
        "x", project_id=None, conversation_id=None, areas=["ui"]
    )
    assert "before you answer, hold your result against every rule here" in pack.text
    assert '- No capes (the user: "niente mantelli")\n' in pack.text
    assert "- Two shades per colour [learned in the style ink]" in pack.text
