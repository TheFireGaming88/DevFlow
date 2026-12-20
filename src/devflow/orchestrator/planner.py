"""Plans from task briefs (spec 5.5, WFE-001).

A brief with several subtasks becomes a workflow definition, built by code, not by a
model (MOD-004): one ``runtime_execution`` step per subtask, in the brief's
dependency order, each with the subtask's acceptance criteria as its success
criteria. The definition is registered as an ordinary, versioned workflow
(``plan.<task id>``, provenance ``brief``), so the workflow executor runs it with
checkpoints, budgets and resume, and it can be inspected like any other workflow.

The per-task choices ("run step by step", "review before running") are recorded as
a ``plan.options`` event when the request is sent, so a later answer or resume
follows them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import ValidationError as PydanticValidationError

from devflow.domain.models import Task, TaskBrief, WorkflowVersionRecord
from devflow.domain.workflow import StepType, WorkflowDefinition, WorkflowStep
from devflow.orchestrator.task_service import TaskService
from devflow.orchestrator.workflow_runner import execution_order
from devflow.storage.db import Database
from devflow.storage.repositories import workflows as workflows_repo

PLAN_PREFIX = "plan."
PLAN_EVENT = "plan.created"
OPTIONS_EVENT = "plan.options"
MAX_PLAN_STEPS = 12
REVIEW_QUESTION = (
    "Review the plan above. Reply 'go ahead' to run it as planned, or say what to change."
)
_STEP_NOTE = (
    "Do this subtask now and stop when it is done; the other subtasks are separate "
    "steps in this session."
)
_LAST_NOTE = "This is the last subtask: your response reports on the whole task."


@dataclass(frozen=True)
class PlanOptions:
    stepwise: bool = False
    review: bool = False


def plan_id(task_id: str) -> str:
    return PLAN_PREFIX + task_id.lower()


def is_plan(workflow_id: str) -> bool:
    return workflow_id.startswith(PLAN_PREFIX)


def _slug(text: str | None, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", (text or "").lower()).strip("_")
    return slug if slug and slug[0].isalpha() else fallback


def build_plan(task: Task, brief: TaskBrief) -> tuple[WorkflowDefinition | None, list[str]]:
    """The brief's subtasks as a workflow; None (with the reason) when it has fewer
    than two, too many, or dependencies that do not form an order."""
    subtasks = brief.subtasks
    if len(subtasks) < 2:
        return None, ["the brief has fewer than two subtasks, so it runs as one call"]
    if len(subtasks) > MAX_PLAN_STEPS:
        return None, [f"the brief has more than {MAX_PLAN_STEPS} subtasks"]
    ids: dict[str, str] = {}
    for i, sub in enumerate(subtasks, start=1):
        base = "s_" + (re.sub(r"[^a-z0-9_]+", "_", sub.key.lower()).strip("_") or str(i))
        step_id = base if base not in ids.values() else f"{base}_{i}"
        ids[sub.key] = step_id

    def definition_with(last: str | None) -> WorkflowDefinition:
        steps = [
            WorkflowStep(
                id=ids[sub.key],
                type=StepType.RUNTIME_EXECUTION,
                description=sub.title,
                prompt=f"Subtask {sub.key}: {sub.title}\n\n{_STEP_NOTE}"
                + (f" {_LAST_NOTE}" if ids[sub.key] == last else ""),
                success_criteria=list(sub.acceptance_criteria),
                depends_on=[ids[d] for d in sub.depends_on if d in ids],
            )
            for sub in subtasks
        ]
        return WorkflowDefinition(
            id=plan_id(task.id),
            version=1,
            domain=_slug(brief.domain, "general"),
            description=f"Plan for task {task.id}: {brief.summary}"[:500],
            steps=steps,
            acceptance=list(brief.acceptance_criteria),
        )

    try:
        draft = definition_with(None)
    except PydanticValidationError as exc:
        reason = exc.errors()[0].get("msg", str(exc)) if exc.errors() else str(exc)
        return None, [f"the subtasks do not form a plan: {reason}"]
    # The step that runs last reports on the whole task.
    definition = definition_with(execution_order(draft)[-1])
    return definition, []


def ensure_plan(
    db: Database, tasks: TaskService, task_id: str
) -> tuple[WorkflowVersionRecord | None, list[str]]:
    """Build and register the task's plan (the same version if it already exists)."""
    task = tasks.get(task_id)
    if task.brief is None:
        return None, ["the task has no brief"]
    definition, warnings = build_plan(task, task.brief)
    if definition is None:
        return None, warnings
    with db.transaction() as conn:
        record = workflows_repo.register_version(
            conn, definition, provenance={"source": "brief", "task_id": task.id}
        )
    tasks.add_event(
        task_id,
        PLAN_EVENT,
        {
            "workflow_id": definition.id,
            "version": record.version,
            "steps": [s.id for s in definition.steps],
        },
    )
    return record, warnings


def plan_steps_message(definition: dict[str, object] | WorkflowDefinition) -> str:
    wf = (
        definition
        if isinstance(definition, WorkflowDefinition)
        else WorkflowDefinition.model_validate(definition)
    )
    order = execution_order(wf)
    titles = {s.id: s.description for s in wf.steps}
    lines = [f"Runs step by step ({wf.id} v{wf.version}):"]
    lines += [f"{n}. {titles[i]}" for n, i in enumerate(order, start=1)]
    return "\n".join(lines)


def record_options(tasks: TaskService, task_id: str, options: PlanOptions) -> None:
    tasks.add_event(
        task_id, OPTIONS_EVENT, {"stepwise": options.stepwise, "review": options.review}
    )


def plan_options(tasks: TaskService, task_id: str) -> PlanOptions:
    found = [e for e in tasks.events(task_id) if e.kind == OPTIONS_EVENT]
    if not found:
        return PlanOptions()
    payload = found[-1].payload
    return PlanOptions(stepwise=bool(payload.get("stepwise")), review=bool(payload.get("review")))
