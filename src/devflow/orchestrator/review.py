"""Plan review: the user approves the plan, or says what to change (spec 5.2, 5.5).

With review on, DevFlow shows the brief and the steps it would run and waits. The
answer is read with plain code, never by a model: only a short approval such as
"go ahead" (the whole answer, ignoring case and punctuation) runs the plan. Any
other answer is a change request: DevFlow revises the brief with it (one read-only
runtime call, :meth:`TaskRunner.revise_task`) and shows the revised plan again, at
most ``[planning] max_revisions`` times per task. A task whose blocking questions
were answered is reviewed before it runs, too.

Every decision is an event (``plan.approved``, ``plan.revised``), so the CLI, the
chat and a later client reach the same answer from the same records.
"""

from __future__ import annotations

import re
from enum import StrEnum

from devflow.domain.workflow import Escalation
from devflow.orchestrator.interpreter import REVISED_EVENT, plan_message
from devflow.orchestrator.planner import (
    REVIEW_QUESTION,
    plan_options,
    plan_preview,
    plan_steps_message,
)
from devflow.orchestrator.task_service import TaskService
from devflow.storage.db import Database

APPROVED_EVENT = "plan.approved"
REVIEW_HINT = (
    'answer with `devflow task answer {task_id} "go ahead"`, or say what to change '
    'with `devflow task answer {task_id} "..."`'
)
_WAIT_EVENT = "task.awaiting_input"

# Whole answers that approve the plan as shown. English and Italian; anything else,
# including "go ahead but ...", asks for changes.
GO_AHEAD = frozenset(
    {
        "go ahead",
        "go",
        "go for it",
        "yes",
        "y",
        "ok",
        "okay",
        "approve",
        "approved",
        "run it",
        "do it",
        "proceed",
        "lgtm",
        "looks good",
        "sounds good",
        "procedi",
        "vai",
        "va bene",
        "si",
        "sì",
        "ok procedi",
    }
)


class ReviewStep(StrEnum):
    """What to do with a planning task after the user's answer."""

    RUN = "run"  # approved, or no review: run the plan
    REVIEW = "review"  # show the plan and wait for the user's review
    REVISE = "revise"  # the review answer asks for changes: revise the brief
    LIMIT = "limit"  # the answer asks for changes, but the revisions are used up


def is_go_ahead(answer: str) -> bool:
    words = re.sub(r"[^\w\s]", " ", answer.lower()).split()
    return " ".join(words) in GO_AHEAD


def review_pending(tasks: TaskService, task_id: str) -> bool:
    """Whether the task's last wait was a plan review (not blocking questions)."""
    waits = [e for e in tasks.events(task_id) if e.kind == _WAIT_EVENT]
    if not waits:
        return False
    last = waits[-1].payload
    # Events from before the review flag existed carry only the question.
    return bool(last.get("review")) or last.get("questions") == [REVIEW_QUESTION]


def approved(tasks: TaskService, task_id: str) -> bool:
    return tasks.has_event(task_id, APPROVED_EVENT)


def revisions(tasks: TaskService, task_id: str) -> int:
    return sum(1 for e in tasks.events(task_id) if e.kind == REVISED_EVENT)


def after_answer(
    tasks: TaskService, task_id: str, answer: str, *, max_revisions: int
) -> ReviewStep:
    """Decide the next step once the user's answer is recorded; records an approval."""
    if review_pending(tasks, task_id):
        if is_go_ahead(answer):
            tasks.add_event(task_id, APPROVED_EVENT, {"answer": answer.strip()[:200]})
            return ReviewStep.RUN
        if revisions(tasks, task_id) >= max_revisions:
            return ReviewStep.LIMIT
        return ReviewStep.REVISE
    if plan_options(tasks, task_id).review and not approved(tasks, task_id):
        return ReviewStep.REVIEW  # blocking questions answered: review before running
    return ReviewStep.RUN


def request_review(
    db: Database,
    tasks: TaskService,
    task_id: str,
    *,
    fix_cycles: int,
    with_brief: bool = True,
    escalate: Escalation | None = None,
) -> str:
    """Mark the task as waiting for a plan review; returns the review text to show.

    ``with_brief`` False leaves out the short brief, for a caller that printed it.
    """
    task = tasks.get(task_id)
    assert task.brief is not None  # only a task with a brief is reviewed
    options = plan_options(tasks, task_id)
    parts = [plan_message(task.brief)] if with_brief else []
    definition = plan_preview(
        db, task, stepwise=options.stepwise, fix_cycles=fix_cycles, escalate=escalate
    )
    if definition is not None:
        parts.append(plan_steps_message(definition))
    parts.append(REVIEW_QUESTION)
    tasks.mark_awaiting_input(task_id, [REVIEW_QUESTION], review=True)
    return "\n\n".join(parts)


def limit_message(max_revisions: int) -> str:
    return (
        f"The plan was revised {max_revisions} times, the limit for one task "
        "(`[planning] max_revisions`). Reply 'go ahead' to run it as shown, or cancel "
        "the task and send a new request."
    )
