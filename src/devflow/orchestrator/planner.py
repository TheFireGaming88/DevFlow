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
import shlex
from dataclasses import dataclass

from pydantic import ValidationError as PydanticValidationError

from devflow.config.settings import PlanningSettings
from devflow.domain.enums import KnowledgeStatus
from devflow.domain.models import Project, Task, TaskBrief, WorkflowVersionRecord
from devflow.domain.workflow import (
    Escalation,
    StepCondition,
    StepType,
    WorkflowBudgets,
    WorkflowDefinition,
    WorkflowStep,
)
from devflow.orchestrator.task_service import TaskService
from devflow.orchestrator.workflow_runner import execution_order
from devflow.storage.db import Database
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import workflows as workflows_repo

PLAN_PREFIX = "plan."
WORK_STEP = "work"
CHECK_STEP = "project_check"
FIX_STEP = "fix"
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


@dataclass(frozen=True)
class ProjectCheck:
    """The project's own check command, run by DevFlow (never by the runtime)."""

    command: list[str]
    timeout_seconds: int = 600
    name: str = "check"

    @property
    def step_id(self) -> str:
        # The unnamed check keeps the step id plans had before checks had names.
        return CHECK_STEP if self.name == "check" else f"check_{self.name}"

    @classmethod
    def all_of(cls, project: Project | None) -> list[ProjectCheck]:
        if project is None:
            return []
        return [cls(list(c.command), c.timeout_seconds, c.name) for c in project.checks]


def build_plan(
    task: Task,
    brief: TaskBrief | None,
    *,
    stepwise: bool = True,
    checks: list[ProjectCheck] | None = None,
    fix_cycles: int = 2,
    escalate: Escalation | None = None,
) -> tuple[WorkflowDefinition | None, list[str]]:
    """The task as a workflow, or None with the reasons.

    ``stepwise``: one runtime step per subtask (2 to ``MAX_PLAN_STEPS`` subtasks);
    otherwise a single runtime step for the whole task. ``checks``: DevFlow runs the
    project's checks after the work, and when any fails the session fixes and the
    failing checks run again, at most ``fix_cycles`` times. Without a split and
    without checks there is nothing to plan.
    """
    checks = list(checks or [])
    subtasks = brief.subtasks if brief else []
    reasons: list[str] = []
    split = stepwise and 2 <= len(subtasks) <= MAX_PLAN_STEPS
    if stepwise and len(subtasks) < 2:
        reasons.append("the brief has fewer than two subtasks, so it runs as one call")
    elif stepwise and len(subtasks) > MAX_PLAN_STEPS:
        reasons.append(f"the brief has more than {MAX_PLAN_STEPS} subtasks")
    if not split and not checks:
        return None, reasons or ["there is nothing to plan"]
    ids: dict[str, str] = {}
    for i, sub in enumerate(subtasks if split else [], start=1):
        base = "s_" + (re.sub(r"[^a-z0-9_]+", "_", sub.key.lower()).strip("_") or str(i))
        ids[sub.key] = base if base not in ids.values() else f"{base}_{i}"

    def definition_with(last: str | None) -> WorkflowDefinition:
        if split:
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
        else:
            steps = [
                WorkflowStep(
                    id=WORK_STEP,
                    type=StepType.RUNTIME_EXECUTION,
                    description="The task",
                    prompt="Do the task described above.",
                    success_criteria=list(brief.acceptance_criteria) if brief else [],
                )
            ]
        if checks:
            work = [s.id for s in steps]
            for check in checks:
                label = "" if check.name == "check" else f" {check.name}"
                steps.append(
                    WorkflowStep(
                        id=check.step_id,
                        type=StepType.DETERMINISTIC_VALIDATION,
                        description=f"DevFlow runs the project check{label} "
                        f"`{shlex.join(check.command)}`",
                        depends_on=work,
                        command=list(check.command),
                        timeout_seconds=check.timeout_seconds,
                    )
                )
            check_ids = [c.step_id for c in checks]
            condition = (
                StepCondition(step=check_ids[0], status=["failed"])
                if len(check_ids) == 1
                else StepCondition(steps=check_ids, status=["failed"])
            )
            which = "it fails" if len(check_ids) == 1 else "any fails"
            steps.append(
                WorkflowStep(
                    id=FIX_STEP,
                    type=StepType.CONDITIONAL_REFINEMENT,
                    description=f"If {which}: fix and check again (at most {fix_cycles} times)",
                    depends_on=check_ids,
                    condition=condition,
                    escalate=escalate,
                )
            )
        summary = brief.summary if brief else task.title
        return WorkflowDefinition(
            id=plan_id(task.id),
            version=1,
            domain=_slug(brief.domain if brief else None, "general"),
            description=f"Plan for task {task.id}: {summary}"[:500],
            steps=steps,
            acceptance=list(brief.acceptance_criteria) if brief else [],
            budgets=WorkflowBudgets(max_refinement_cycles=fix_cycles),
        )

    try:
        draft = definition_with(None)
    except PydanticValidationError as exc:
        reason = exc.errors()[0].get("msg", str(exc)) if exc.errors() else str(exc)
        return None, [f"the subtasks do not form a plan: {reason}"]
    if not split:
        return draft, reasons
    # The runtime step that runs last reports on the whole task.
    runtime = [i for i in execution_order(draft) if i in ids.values()]
    return definition_with(runtime[-1]), reasons


def ensure_plan(
    db: Database,
    tasks: TaskService,
    task_id: str,
    *,
    stepwise: bool,
    fix_cycles: int = 2,
    escalate: Escalation | None = None,
) -> tuple[WorkflowVersionRecord | None, list[str]]:
    """Build and register the task's plan, with the project's checks if it has any.

    The same version is reused when nothing changed; a changed plan (for example a
    new project check) becomes the next version.
    """
    task = tasks.get(task_id)
    checks = project_checks_for(db, task)
    definition, warnings = build_plan(
        task,
        task.brief,
        stepwise=stepwise,
        checks=checks,
        fix_cycles=fix_cycles,
        escalate=escalate,
    )
    if definition is None:
        return None, warnings
    with db.transaction() as conn:
        versions = workflows_repo.list_versions(conn, workflow_id=definition.id)
        payload = definition.model_dump(mode="json")
        same = next((v for v in versions if {**v.definition, "version": 1} == payload), None)
        if same is not None:
            record = same
        else:
            if versions:
                definition = definition.model_copy(
                    update={"version": max(v.version for v in versions) + 1}
                )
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
            "check": bool(checks),
            "checks": [c.name for c in checks],
            "reusable": [
                {"workflow_id": r.workflow_id, "version": r.version}
                for r in reusable_workflows(db, task.brief.domain if task.brief else None)
            ],
        },
    )
    return record, warnings


def reusable_workflows(db: Database, domain: str | None) -> list[WorkflowVersionRecord]:
    """The newest validated version of each registered workflow (not a generated plan)
    whose domain is the brief's domain (WFE-004). Domains match exactly, ignoring case
    and the difference between spaces, ``-`` and ``_``."""
    key = _domain_key(domain)
    if not key:
        return []
    with db.read() as conn:
        versions = workflows_repo.list_versions(conn)
    best: dict[str, WorkflowVersionRecord] = {}
    for v in versions:
        if is_plan(v.workflow_id) or v.status != KnowledgeStatus.VALIDATED:
            continue
        if _domain_key(str(v.definition.get("domain") or "")) != key:
            continue
        if v.workflow_id not in best or v.version > best[v.workflow_id].version:
            best[v.workflow_id] = v
    return [best[k] for k in sorted(best)]


def reuse_note(records: list[WorkflowVersionRecord]) -> str | None:
    """One line naming the validated workflows a plan could have been instead."""
    if not records:
        return None
    names = ", ".join(f"{r.workflow_id} v{r.version}" for r in records)
    return (
        f"validated workflow(s) for this domain: {names}; to use one instead of a generated "
        "plan, run it by name (`devflow workflow run ID`, or --workflow ID in the chat)"
    )


def _domain_key(domain: str | None) -> str:
    return "_".join((domain or "").strip().lower().replace("-", " ").replace("_", " ").split())


def escalation_of(planning: PlanningSettings) -> Escalation | None:
    """The fix step's escalation from ``[planning]``, if one is set (ORC-009)."""
    if planning.escalate_model is None and planning.escalate_effort is None:
        return None
    return Escalation(model=planning.escalate_model, effort=planning.escalate_effort)


def project_checks_for(db: Database, task: Task) -> list[ProjectCheck]:
    if not task.project_id:
        return []
    with db.read() as conn:
        return ProjectCheck.all_of(projects_repo.get(conn, task.project_id))


def wants_plan(db: Database, tasks: TaskService, task_id: str) -> bool:
    """Whether the task runs as a generated plan: step by step, or project checks."""
    if plan_options(tasks, task_id).stepwise:
        return True
    return bool(project_checks_for(db, tasks.get(task_id)))


def plan_preview(
    db: Database,
    task: Task,
    *,
    stepwise: bool,
    fix_cycles: int = 2,
    escalate: Escalation | None = None,
) -> WorkflowDefinition | None:
    """The plan the task would run, without registering it (for a plan review)."""
    definition, _ = build_plan(
        task,
        task.brief,
        stepwise=stepwise,
        checks=project_checks_for(db, task),
        fix_cycles=fix_cycles,
        escalate=escalate,
    )
    return definition


def plan_steps_message(definition: dict[str, object] | WorkflowDefinition) -> str:
    wf = (
        definition
        if isinstance(definition, WorkflowDefinition)
        else WorkflowDefinition.model_validate(definition)
    )
    order = execution_order(wf)
    titles = {s.id: s.description for s in wf.steps}
    lines = ["Steps:"]  # its id is a made-up name that says nothing to the user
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
