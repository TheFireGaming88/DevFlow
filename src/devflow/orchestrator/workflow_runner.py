"""Run registered workflow definitions step by step (spec 5.5: WFE-003, WFE-005, WFE-006).

What runs today, and how:

* ``context``: DevFlow builds the context pack (project, validated experience) that
  the first runtime call receives.
* ``runtime_execution``: a runtime call. The first starts a session with the task's
  request; later ones continue that session with the step's ``prompt``.
* ``deterministic_validation``: DevFlow runs the step's ``command`` itself (an argv
  list, no shell, in the project folder). Exit code 0 passes.
* ``conditional_refinement``: when a check it depends on failed, DevFlow continues
  the session with the failure output and runs the failed checks again, at most
  ``budgets.max_refinement_cycles`` times.
* ``human_approval``: the run pauses on an approval; ``resume`` continues it.
* ``learning``, ``cleanup``: recorded markers for what DevFlow does anyway
  (lesson candidates on completion, cleanup after every runtime session).

Any other step type, and any ``integration``, is refused before anything runs:
nothing is simulated. Each step is checkpointed in ``task_steps`` (key ``wf.<id>``),
so a paused run continues after its last finished step.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from devflow.capabilities.programs import program_found, program_version
from devflow.context.builder import ContextBuilder
from devflow.core.logging_setup import get_logger
from devflow.core.processes import no_window
from devflow.core.redaction import redact_text
from devflow.domain.enums import (
    ActionCategory,
    ApprovalState,
    KnowledgeStatus,
    StepState,
    TaskState,
    ValidationStatus,
)
from devflow.domain.models import (
    Approval,
    Task,
    TaskOutcome,
    ValidationRecord,
    WorkflowVersionRecord,
)
from devflow.domain.workflow import StepType, WorkflowDefinition, WorkflowStep, parse_workflow
from devflow.errors import (
    DevFlowError,
    GitError,
    InvalidTransitionError,
    NotFoundError,
    RuntimeUnavailableError,
    ValidationError,
)
from devflow.orchestrator.changes import SNAPSHOT_EVENT
from devflow.orchestrator.outcome_schema import OUTCOME_SCHEMA
from devflow.orchestrator.runner import (
    INTERRUPTED_RESTART_NOTE,
    INTERRUPTED_RESUME_PROMPT,
    EventCallback,
    ExecutionRunner,
    build_outcome,
    refuse_if_orphan_running,
    resume_prompt,
)
from devflow.orchestrator.task_service import TaskService
from devflow.policy.approvals import ApprovalService
from devflow.research.bundle import research_section
from devflow.research.service import ResearchService
from devflow.runtimes.base import CancelToken, RunRequest, RunResult, RuntimeAdapter
from devflow.storage.db import Database, dumps
from devflow.storage.repositories import approvals as approvals_repo
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import research as research_repo
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import tasks as tasks_repo
from devflow.storage.repositories import workflows as workflows_repo
from devflow.vcs.git import GitRepo

log = get_logger("workflows")

STARTED_EVENT = "workflow.started"
SCOPE_EVENT = "workflow.fix_out_of_scope"
STEP_PREFIX = "wf."
MAX_KNOWN_FAILURES = 5  # validated failure patterns shown next to the checks (EXP-005)
MARKERS = {StepType.LEARNING, StepType.CLEANUP}
EXECUTABLE = MARKERS | {
    StepType.CONTEXT,
    StepType.RESEARCH,
    StepType.RUNTIME_EXECUTION,
    StepType.DETERMINISTIC_VALIDATION,
    StepType.CONDITIONAL_REFINEMENT,
    StepType.HUMAN_APPROVAL,
}
# Ready steps run in this order, so approval gates and runtime work come before checks.
_RANK = {
    StepType.CONTEXT: 0,
    StepType.RESEARCH: 0,
    StepType.HUMAN_APPROVAL: 1,
    StepType.RUNTIME_EXECUTION: 2,
    StepType.DETERMINISTIC_VALIDATION: 3,
    StepType.CONDITIONAL_REFINEMENT: 4,
    StepType.LEARNING: 5,
    StepType.CLEANUP: 6,
}


@dataclass(frozen=True)
class _FixScope:
    """What a fix round may change: the files the task changed before the fix rounds,
    and files it adds. Changing or deleting any other existing file is out of scope."""

    repo: GitRepo
    files: list[str]

    def tree(self) -> str | None:
        try:
            return self.repo.snapshot_tree()
        except (GitError, RuntimeUnavailableError) as exc:
            log.warning("fix scope not checked for this round: %s", exc)
            return None

    def outside(self, before: str | None, after: str | None) -> list[str]:
        """Existing files outside the task's files that changed between two trees."""
        if before is None or after is None:
            return []
        changed = {c.path for c in self.repo.tree_changes(before, after) if c.status != "A"}
        return sorted(changed - set(self.files))


MAX_OUTPUT_CHARS = 4_000
TMP_PLACEHOLDER = "{tmp}"  # in a check argument: a fresh folder for that run
NOT_NEEDED = "condition not met"
UNAVAILABLE = "program not found"  # a check that cannot run here is not verified (WFE-008)


@dataclass
class StepReport:
    id: str
    type: str
    status: str  # completed | failed | skipped | paused | done earlier
    detail: str = ""
    title: str = ""


@dataclass
class WorkflowSummary:
    task: Task
    workflow: str
    steps: list[StepReport] = field(default_factory=list)
    paused: bool = False
    approvals: list[Approval] = field(default_factory=list)
    outcome: TaskOutcome | None = None
    response: str | None = None  # the runtime's latest reply to the user


def execution_order(wf: WorkflowDefinition) -> list[str]:
    """A dependency order that runs ready gates and runtime steps before checks."""
    remaining = {s.id: set(s.depends_on) for s in wf.steps}
    declared = {s.id: i for i, s in enumerate(wf.steps)}
    order: list[str] = []
    while remaining:
        ready = [sid for sid, deps in remaining.items() if not deps]
        sid = min(ready, key=lambda s: (_RANK.get(wf.step(s).type, 9), declared[s]))
        order.append(sid)
        del remaining[sid]
        for deps in remaining.values():
            deps.discard(sid)
    return order


def execution_issues(
    wf: WorkflowDefinition,
    *,
    inputs: dict[str, str],
    can_resume: bool = True,
    can_research: bool = True,
) -> list[str]:
    """Why this workflow cannot run as defined; empty when it can."""
    issues: list[str] = []
    ancestors = wf._ancestors()
    by_id = {s.id: s for s in wf.steps}

    def has_ancestor(step: WorkflowStep, kind: StepType) -> bool:
        return any(by_id[a].type == kind for a in ancestors[step.id])

    for step in wf.steps:
        if step.type not in EXECUTABLE:
            issues.append(f"step {step.id}: type {step.type.value} cannot run yet")
        if step.integration:
            issues.append(f"step {step.id}: integration {step.integration!r} is not available")
        if step.type == StepType.RESEARCH and not can_research:
            issues.append(f"step {step.id}: research is not available ([research] runtime)")
        if step.type == StepType.DETERMINISTIC_VALIDATION:
            if not step.command:
                issues.append(f"step {step.id}: deterministic_validation needs a command")
            if not has_ancestor(step, StepType.RUNTIME_EXECUTION):
                issues.append(f"step {step.id}: a check must come after a runtime_execution step")
        if step.type == StepType.CONDITIONAL_REFINEMENT:
            cond = step.condition
            targets = [by_id.get(t) for t in cond.targets] if cond else []
            if (
                cond is None
                or not targets
                or any(t is None or t.type != StepType.DETERMINISTIC_VALIDATION for t in targets)
                or cond.status != ["failed"]
            ):
                issues.append(
                    f"step {step.id}: conditional_refinement needs a condition on "
                    "deterministic_validation steps with status [failed]"
                )
        if step.type == StepType.HUMAN_APPROVAL and has_ancestor(
            step, StepType.DETERMINISTIC_VALIDATION
        ):
            issues.append(f"step {step.id}: approval gates must come before the checks")
    if not any(s.type == StepType.RUNTIME_EXECUTION for s in wf.steps):
        issues.append("the workflow has no runtime_execution step")
    continuing = sum(
        s.type in (StepType.RUNTIME_EXECUTION, StepType.CONDITIONAL_REFINEMENT) for s in wf.steps
    )
    if continuing > 1 and not can_resume:
        issues.append("later steps continue the runtime session, which this runtime cannot do")
    missing = [i.name for i in wf.inputs if i.required and not inputs.get(i.name)]
    if missing:
        issues.append(f"missing inputs: {', '.join(missing)}")
    unknown = sorted(set(inputs) - {i.name for i in wf.inputs})
    if unknown:
        issues.append(f"unknown inputs: {', '.join(unknown)}")
    return issues


def run_info(db: Database, task_id: str) -> dict[str, Any] | None:
    """The workflow a task runs, from its ``workflow.started`` event."""
    with db.read() as conn:
        row = conn.execute(
            "SELECT payload_json FROM events WHERE task_id = ? AND kind = ? ORDER BY id LIMIT 1",
            (task_id, STARTED_EVENT),
        ).fetchone()
    if row is None:
        return None
    data = json.loads(row["payload_json"])
    return data if isinstance(data, dict) else None


class WorkflowExecutor:
    def __init__(
        self,
        db: Database,
        tasks: TaskService,
        runner: ExecutionRunner,
        approvals: ApprovalService,
        context: ContextBuilder | None = None,
        research: ResearchService | None = None,
        failure_patterns: Callable[[Task], dict[str, Any]] | None = None,
        fix_scope: Literal["task_files", "any"] = "task_files",
    ) -> None:
        self.db = db
        self.fix_scope = fix_scope  # default for refinement steps that do not set one
        self.tasks = tasks
        self.runner = runner
        self.approvals = approvals
        self.context = context
        self.research = research
        self.failure_patterns = failure_patterns  # EXP-005, run when a task with checks ends

    # --- entry points ------------------------------------------------------------

    def check(
        self,
        workflow_id: str,
        *,
        version: int | None = None,
        inputs: dict[str, str] | None = None,
        runtime: str | None = None,
    ) -> tuple[WorkflowVersionRecord, WorkflowDefinition, list[str]]:
        """The registered version and why it cannot run (empty when it can)."""
        record = self._version(workflow_id, version)
        wf = parse_workflow(record.definition, f"{record.workflow_id} v{record.version}")
        can_resume = True
        issues: list[str] = []
        if runtime is not None:
            caps = self.runner.registry.get(runtime).capabilities()
            can_resume = caps.resume
            if caps.result_retrieval != "inline":
                issues.append(f"{runtime} does not return results to DevFlow during the run")
        can_research = self.research is not None
        if can_research and any(s.type == StepType.RESEARCH for s in wf.steps):
            assert self.research is not None
            try:
                self.research.check_runtime()
            except DevFlowError:
                can_research = False
        issues += execution_issues(
            wf, inputs=inputs or {}, can_resume=can_resume, can_research=can_research
        )
        if runtime is not None:
            for step in wf.steps:
                if step.escalate is None:
                    continue
                try:
                    self.runner.check_options(
                        runtime, model=step.escalate.model, effort=step.escalate.effort
                    )
                except DevFlowError as exc:
                    issues.append(f"step {step.id} cannot escalate on {runtime}: {exc}")
        return record, wf, issues

    def start(
        self,
        workflow_id: str,
        request_text: str,
        *,
        version: int | None = None,
        project: str | None = None,
        inputs: dict[str, str] | None = None,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        timeout_seconds: int | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        after: list[str] | None = None,
    ) -> WorkflowSummary:
        record, wf = self._runnable(workflow_id, version, inputs or {}, runtime, model, effort, cwd)
        task = self.tasks.submit(
            request_text,
            project=project,
            runtime=runtime,
            model=model,
            effort=effort,
            after=after,
        )
        return self._begin(
            task.id,
            record,
            wf,
            inputs=inputs or {},
            runtime=runtime,
            model=model,
            effort=effort,
            cwd=cwd,
            timeout_seconds=timeout_seconds,
            context_text=None,
            on_event=on_event,
            cancel=cancel,
        )

    def run_task(
        self,
        task_id: str,
        workflow_id: str,
        *,
        version: int | None = None,
        inputs: dict[str, str] | None = None,
        runtime: str,
        model: str | None = None,
        effort: str | None = None,
        cwd: Path | None = None,
        timeout_seconds: int | None = None,
        context_text: str | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
    ) -> WorkflowSummary:
        """Run a workflow on a task that already exists (a chat turn).

        ``context_text`` is the context the caller built (the conversation's); the
        first runtime call receives it, and a ``context`` step records it instead of
        building its own.
        """
        task = self.tasks.get(task_id)
        if task.state not in (TaskState.RECEIVED, TaskState.PLANNING):
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value}; only new tasks can start a workflow"
            )
        if self.tasks.has_event(task_id, STARTED_EVENT):
            raise InvalidTransitionError(f"task {task_id} already runs a workflow")
        try:
            record, wf = self._runnable(
                workflow_id, version, inputs or {}, runtime, model, effort, cwd
            )
        except DevFlowError as exc:
            self.tasks.fail(task_id, f"workflow {workflow_id} cannot run: {exc}")
            raise
        return self._begin(
            task_id,
            record,
            wf,
            inputs=inputs or {},
            runtime=runtime,
            model=model,
            effort=effort,
            cwd=cwd,
            timeout_seconds=timeout_seconds,
            context_text=context_text,
            on_event=on_event,
            cancel=cancel,
        )

    def _runnable(
        self,
        workflow_id: str,
        version: int | None,
        inputs: dict[str, str],
        runtime: str,
        model: str | None,
        effort: str | None,
        cwd: Path | None,
    ) -> tuple[WorkflowVersionRecord, WorkflowDefinition]:
        """The version to run, after every check that needs no task."""
        record, wf, issues = self.check(
            workflow_id, version=version, inputs=inputs, runtime=runtime
        )
        if issues:
            raise ValidationError(
                f"workflow {wf.id} v{wf.version} cannot run: " + "; ".join(issues)
            )
        if record.status == KnowledgeStatus.REJECTED:
            raise ValidationError(f"workflow {wf.id} v{wf.version} was rejected")
        self.runner.check_options(runtime, model=model, effort=effort, cwd=cwd)
        status = self.runner.registry.get(runtime).describe()
        if not status.available:
            raise RuntimeUnavailableError(f"{runtime}: {status.detail}")
        return record, wf

    def _begin(
        self,
        task_id: str,
        record: WorkflowVersionRecord,
        wf: WorkflowDefinition,
        *,
        inputs: dict[str, str],
        runtime: str,
        model: str | None,
        effort: str | None,
        cwd: Path | None,
        timeout_seconds: int | None,
        context_text: str | None,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
    ) -> WorkflowSummary:
        validated = self.runner.check_options(runtime, model=model, effort=effort, cwd=cwd)
        with self.db.transaction() as conn:
            tasks_repo.set_runtime(conn, task_id, runtime, validated.model, validated.effort)
        self.tasks.add_event(
            task_id,
            STARTED_EVENT,
            {
                "workflow_id": wf.id,
                "version": wf.version,
                "workflow_version_id": record.id,
                "inputs": inputs,
                "runtime": runtime,
                "model": model,
                "effort": effort,
                "cwd": str(cwd) if cwd else None,
                "timeout_seconds": timeout_seconds,
                "order": execution_order(wf),
                "context_text": context_text,
            },
        )
        if self.tasks.get(task_id).state == TaskState.RECEIVED:
            self.tasks.transition(
                task_id, TaskState.PLANNING, reason=f"workflow {wf.id} v{wf.version}"
            )
        return self._run(task_id, on_event, cancel)

    def resume(
        self,
        task_id: str,
        *,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        force: bool = False,
    ) -> WorkflowSummary:
        """Continue after the approvals are decided, or after DevFlow was interrupted.

        Finished steps are not run again. An interrupted step runs again; a runtime step
        is told to check the workspace first, since the stopped call may have left
        partial changes.
        """
        task = self.tasks.get(task_id)
        if run_info(self.db, task_id) is None:
            raise NotFoundError(f"task {task_id} is not a workflow run")
        interrupted = self.tasks.is_interrupted(task_id)
        if task.state != TaskState.AWAITING_APPROVAL and not interrupted:
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value}; only a paused or interrupted "
                "workflow can resume"
            )
        if interrupted and not force:
            with self.db.read() as conn:
                refuse_if_orphan_running(sessions_repo.list_for_task(conn, task_id))
        with self.db.read() as conn:
            pending = approvals_repo.list_approvals(
                conn, task_id=task_id, state=ApprovalState.PENDING
            )
        if pending:
            raise InvalidTransitionError(
                f"decide the pending approvals first: {', '.join(a.id for a in pending)}"
            )
        if interrupted:
            self.tasks.add_event(task_id, "workflow.resumed", {"after": "interruption"})
        return self._run(task_id, on_event, cancel, interrupted=interrupted)

    # --- the run ---------------------------------------------------------------------

    def _run(
        self,
        task_id: str,
        on_event: EventCallback | None,
        cancel: CancelToken | None,
        *,
        interrupted: bool = False,
    ) -> WorkflowSummary:
        info = run_info(self.db, task_id)
        if info is None:
            raise NotFoundError(f"task {task_id} is not a workflow run")
        record = self._version(str(info["workflow_id"]), int(info["version"]))
        wf = parse_workflow(record.definition, f"{record.workflow_id} v{record.version}")
        adapter = self.runner.registry.get(str(info["runtime"]))
        run = _Run(self, task_id, wf, info, adapter, on_event, cancel or CancelToken())
        run.interrupted = interrupted
        with self.runner.lease(task_id) as owner:
            self.runner.take_slot(task_id, owner, run._cwd(), run.cancel, on_event)
            try:
                run.execute()
            except Exception as exc:
                task = self.tasks.get(task_id)
                if task.state not in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED):
                    self.tasks.fail(task_id, f"workflow error: {exc}")
                raise
        task = self.tasks.get(task_id)
        return WorkflowSummary(
            task=task,
            workflow=f"{wf.id} v{wf.version}",
            steps=run.reports,
            paused=task.state == TaskState.AWAITING_APPROVAL,
            approvals=run.new_approvals,
            outcome=self.tasks.outcome(task_id),
            response=_latest_response(self.db, task_id),
        )

    def _version(self, workflow_id: str, version: int | None) -> WorkflowVersionRecord:
        with self.db.read() as conn:
            if version is not None:
                return workflows_repo.get_version(conn, workflow_id, version)
            return workflows_repo.default_version(conn, workflow_id)


class _Run:
    """One pass over the workflow, from its last checkpoint to a pause or the end."""

    def __init__(
        self,
        executor: WorkflowExecutor,
        task_id: str,
        wf: WorkflowDefinition,
        info: dict[str, Any],
        adapter: RuntimeAdapter,
        on_event: EventCallback | None,
        cancel: CancelToken,
    ) -> None:
        self.x = executor
        self.task_id = task_id
        self.wf = wf
        self.info = info
        self.adapter = adapter
        self.on_event = on_event
        self.cancel = cancel
        self.tool_versions: dict[str, str | None] = {}  # program -> "name version"
        self.reports: list[StepReport] = []
        self.new_approvals: list[Approval] = []
        self.status: dict[str, str] = {}  # step id -> completed | failed | skipped | not_needed
        self.session_id: str | None = None  # the runtime's session id, for --resume
        self.session_row: str | None = None  # DevFlow's session record of the last call
        self.outcome: TaskOutcome | None = None  # runtime part of the last call's outcome
        given = info.get("context_text")
        self.context_text: str | None = given if isinstance(given, str) and given else None
        self.context_given = self.context_text is not None
        self.runtime_calls = 0
        self.seconds = 0.0
        self.started = time.monotonic()
        self.interrupted = False
        self.new_research: list[str] = []  # bundles the session has not seen yet
        self.check_outputs: dict[str, dict[str, Any]] = {}  # latest result per check step

    # --- driver ------------------------------------------------------------------

    def execute(self) -> None:
        with self.x.db.read() as conn:
            steps = {s.step_key: s for s in tasks_repo.get_steps(conn, self.task_id)}
        for sid in execution_order(self.wf):
            step = self.wf.step(sid)
            recorded = steps.get(STEP_PREFIX + sid)
            if recorded is not None and recorded.state != StepState.RUNNING:
                self._restore(step, recorded.state, recorded.output or {})
                continue
            if self.cancel.cancelled:
                self._cancel()
                return
            if not self._should_run(step):
                reason = NOT_NEEDED if self._condition_unmet(step) else "dependencies not met"
                self._finish(step, StepState.SKIPPED, {"reason": reason}, detail=reason)
                continue
            if self._over_time():
                self._finish(
                    step,
                    StepState.FAILED,
                    {"error": "max_duration_seconds reached"},
                    detail="max_duration_seconds reached",
                )
            else:
                paused = recorded.output if recorded is not None else None
                outcome = self._step(step, paused or {})
                if outcome in ("paused", "stopped"):
                    return
            if (
                self.status[sid] == "failed"
                and not self._handled(step)
                and step.on_failure == "fail_task"
                and step.required
            ):
                self._settle(failed_step=step)
                return
        self._settle()

    def _condition_unmet(self, step: WorkflowStep) -> bool:
        cond = step.condition
        return cond is not None and not any(self.status.get(t) in cond.status for t in cond.targets)

    def _should_run(self, step: WorkflowStep) -> bool:
        cond = step.condition
        for dep in step.depends_on:
            if cond is not None and dep in cond.targets:
                continue
            if self.status.get(dep) not in ("completed", "not_needed"):
                return False
        return not self._condition_unmet(step)

    def _handled(self, step: WorkflowStep) -> bool:
        """A failure is handled when a later step runs on it (a refinement)."""
        return any(
            s.condition is not None
            and step.id in s.condition.targets
            and "failed" in s.condition.status
            for s in self.wf.steps
        )

    def _restore(self, step: WorkflowStep, state: StepState, output: dict[str, Any]) -> None:
        not_needed = state == StepState.SKIPPED and output.get("reason") == NOT_NEEDED
        self.status[step.id] = "not_needed" if not_needed else state.value
        if output.get("external_session_id"):
            self.session_id = str(output["external_session_id"])
        if output.get("session_row"):
            self.session_row = str(output["session_row"])
        if isinstance(output.get("outcome"), dict):
            self.outcome = TaskOutcome.model_validate(output["outcome"])
        if isinstance(output.get("context_text"), str):
            self.context_text = output["context_text"]
        if output.get("bundle_id"):
            self.new_research.append(str(output["bundle_id"]))
        if output.get("external_session_id") and step.type != StepType.RESEARCH:
            self.new_research = []  # a later runtime call already saw them
        self.runtime_calls += int(output.get("runtime_calls", 0))
        self.seconds += float(output.get("seconds", 0.0))
        if step.type == StepType.DETERMINISTIC_VALIDATION and "passed" in output:
            self.check_outputs[step.id] = output
        self._report(step, "done earlier", state.value)

    def _over_time(self) -> bool:
        limit = self.wf.budgets.max_duration_seconds
        return limit is not None and self.seconds + self._elapsed() >= limit

    def _elapsed(self) -> float:
        return time.monotonic() - self.started

    # --- steps -------------------------------------------------------------------------

    def _step(self, step: WorkflowStep, paused: dict[str, Any]) -> str:
        if step.type == StepType.RESEARCH:
            return self._research(step)
        if step.type == StepType.CONTEXT:
            self._start(step)
            self._finish(step, StepState.COMPLETED, self._build_context(), detail="context built")
            return "done"
        if step.type in MARKERS:
            note = {
                StepType.LEARNING: "lesson candidates are extracted when the run completes",
                StepType.CLEANUP: "each runtime session's cleanup is recorded when it ends",
            }[step.type]
            self._start(step)
            self._finish(step, StepState.COMPLETED, {"note": note}, detail=note)
            return "done"
        if step.type == StepType.HUMAN_APPROVAL:
            return self._gate(step, paused)
        if step.type == StepType.RUNTIME_EXECUTION:
            return self._runtime_step(step, paused)
        if step.type == StepType.DETERMINISTIC_VALIDATION:
            self._enter(TaskState.VALIDATING, f"checking {step.id}")
            self._start(step)
            check = self._check_with_retries(step)
            if check.get("reason") == UNAVAILABLE:
                # No fix round can install a program; report it unverified instead.
                self._finish(step, StepState.SKIPPED, check, detail=_unavailable_line(step))
                return "done"
            state = StepState.COMPLETED if check["passed"] else StepState.FAILED
            self._finish(step, state, check, detail=_check_line(step, check, with_id=False))
            return "done"
        return self._refine(step)

    def _research(self, step: WorkflowStep) -> str:
        """A research call; its bundle goes into the next runtime call's prompt."""
        assert self.x.research is not None
        if not self._budget_ok():
            self._start(step)
            self._finish(step, StepState.FAILED, {"error": "max_runtime_calls reached"})
            return "done"
        task = self.x.tasks.get(self.task_id)
        question = step.prompt or step.description or task.request_text
        planning = task.state == TaskState.PLANNING
        if planning:
            self._enter(TaskState.RESEARCHING, f"workflow step {step.id}")
        self._start(step)
        started = time.monotonic()
        self.runtime_calls += 1
        run = self.x.research.run(
            self.task_id, question, cwd=self._cwd(), on_event=self.on_event, cancel=self.cancel
        )
        if run.result.status == "cancelled" or self.cancel.cancelled:
            self._cancel()
            return "stopped"
        if planning:
            self._enter(TaskState.PLANNING, f"{step.id} finished")
        output: dict[str, Any] = {
            "runtime_calls": 1,
            "seconds": round(time.monotonic() - started, 3),
            "warnings": run.warnings,
        }
        if run.bundle is None:
            self._finish(
                step, StepState.FAILED, output, detail="; ".join(run.warnings) or "no result"
            )
            return "done"
        fetched = sum(s.fetched for s in run.bundle.sources)
        output.update(
            {"bundle_id": run.bundle.id, "sources": len(run.bundle.sources), "fetched": fetched}
        )
        self.new_research.append(run.bundle.id)
        detail = f"{len(run.bundle.sources)} source(s), {fetched} fetched"
        self._finish(step, StepState.COMPLETED, output, detail=detail)
        return "done"

    def _build_context(self) -> dict[str, Any]:
        if self.context_given:
            assert self.context_text is not None
            return {"source": "conversation", "chars": len(self.context_text)}
        if self.x.context is None:
            return {"note": "no context builder configured", "chars": 0}
        task = self.x.tasks.get(self.task_id)
        pack = self.x.context.build(
            task.request_text, project_id=task.project_id, conversation_id=task.conversation_id
        )
        self.context_text = pack.text or None
        return {**pack.stats(), "context_text": pack.text}

    def _gate(self, step: WorkflowStep, paused: dict[str, Any]) -> str:
        approval_id = paused.get("approval_id")
        if approval_id:
            with self.x.db.read() as conn:
                approval = approvals_repo.get(conn, str(approval_id))
            # Continue in the state the work was in before the pause.
            ran = any(
                self.wf.step(s).type == StepType.RUNTIME_EXECUTION and v == "completed"
                for s, v in self.status.items()
            )
            self._enter(TaskState.EXECUTING if ran else TaskState.PLANNING, f"{step.id} decided")
            output = {"approval_id": approval.id, "decision": approval.state.value}
            if approval.state == ApprovalState.APPROVED:
                self._finish(step, StepState.COMPLETED, output, detail="approved")
            else:
                note = f": {approval.decision_note}" if approval.decision_note else ""
                self._finish(step, StepState.FAILED, output, detail=f"not approved{note}")
            return "done"
        self._start(step)
        approval = self.x.approvals.request(
            ActionCategory.WORKFLOW_GATE,
            target=f"{self.wf.id}.{step.id}",
            description=step.prompt or step.description or f"Continue workflow {self.wf.id}?",
            task_id=self.task_id,
        )
        self.new_approvals.append(approval)
        self._pause(step, {"approval_id": approval.id}, f"waiting for approval {approval.id}")
        return "paused"

    def _runtime_step(self, step: WorkflowStep, paused: dict[str, Any]) -> str:
        self._enter(TaskState.EXECUTING, f"workflow step {step.id}")
        self._start(step)
        started = time.monotonic()
        if paused.get("approvals"):
            # Resuming after the user decided on the tool calls the runtime was denied.
            with self.x.db.read() as conn:
                decided = [approvals_repo.get(conn, a) for a in paused["approvals"]]
            prompt = resume_prompt(decided)
            self.session_id = str(paused.get("external_session_id") or "") or self.session_id
        else:
            prompt = self._step_prompt(step)
            if self.interrupted:
                note = (
                    INTERRUPTED_RESTART_NOTE
                    if self.session_id is None
                    else (INTERRUPTED_RESUME_PROMPT)
                )
                prompt = f"{note}\n\n{prompt}"
                self.interrupted = False
        result: RunResult | None = None
        attempt = 0
        while attempt < step.retry.max_attempts:
            if not self._budget_ok():
                break
            attempt += 1
            result = self._call(prompt, self.session_id)
            if result is None:
                return "stopped"
            if result.status == "succeeded":
                break
            if attempt < step.retry.max_attempts and step.retry.backoff_seconds:
                time.sleep(step.retry.backoff_seconds)
        output: dict[str, Any] = {
            "external_session_id": self.session_id,
            "session_row": self.session_row,
            "runtime_calls": attempt,
            "seconds": round(time.monotonic() - started, 3),
        }
        if result is None:
            output["error"] = "max_runtime_calls reached"
            self._finish(step, StepState.FAILED, output, detail="max_runtime_calls reached")
            return "done"
        output["status"] = result.status
        if result.status == "succeeded" and result.permission_denials:
            assert self.session_row is not None
            created = self.x.runner.request_approvals(
                self.task_id, self.session_row, self.adapter, result
            )
            self.new_approvals += created
            output["approvals"] = [a.id for a in created]
            self._pause(step, output, f"{len(created)} blocked action(s) need approval")
            return "paused"
        if result.status == "succeeded":
            assert self.outcome is not None
            output["outcome"] = self.outcome.model_dump(mode="json")
            self._finish(step, StepState.COMPLETED, output, detail="runtime finished")
        else:
            output["error"] = result.error
            self._finish(step, StepState.FAILED, output, detail=result.error or result.status)
        return "done"

    def _refine(self, step: WorkflowStep) -> str:
        """Continue the session with the failed checks until they pass or the budget ends."""
        ancestors = self.wf._ancestors()[step.id]
        checks = [
            self.wf.step(s)
            for s in execution_order(self.wf)
            if s in ancestors and self.wf.step(s).type == StepType.DETERMINISTIC_VALIDATION
        ]
        self._start(step)
        started = time.monotonic()
        cycles = 0
        stop = ""
        failing = [c for c in checks if self.status.get(c.id) == "failed"]
        before = self._failure_signature(failing)
        escalated = False  # ORC-009: the rounds after an unchanged failure use step.escalate
        scope = self._fix_scope(step)  # files a fix may change; None: not limited
        if failing and scope is not None and not scope.files:
            stop = (
                "the checks fail but this task changed no files, and fix rounds may change "
                'only the task\'s files; set fix_scope = "any" to let a fix change others'
            )
        while failing and not stop and cycles < self.wf.budgets.max_refinement_cycles:
            if not self._budget_ok():
                stop = "max_runtime_calls reached"
                break
            if self._over_time():
                stop = "max_duration_seconds reached"
                break
            if self.session_id is None:
                stop = "no runtime session to continue"
                break
            cycles += 1
            self._enter(TaskState.EXECUTING, f"refinement {cycles} of {step.id}")
            esc = step.escalate if escalated else None
            tree_before = scope.tree() if scope else None
            result = self._call(
                self._refine_prompt(step, failing, scope.files if scope else None),
                self.session_id,
                model=esc.model if esc else None,
                effort=esc.effort if esc else None,
            )
            if result is None:
                return "stopped"
            if result.status != "succeeded":
                stop = f"refinement call {result.status}: {result.error or ''}".strip()
                break
            if result.permission_denials:
                stop = "the refinement was denied tool permissions; allow them and run again"
                break
            outside = scope.outside(tree_before, scope.tree()) if scope else []
            if outside:
                self.x.tasks.add_event(
                    self.task_id,
                    SCOPE_EVENT,
                    {"step": step.id, "cycle": cycles, "outside": outside},
                )
                stop = (
                    f"fix round {cycles} changed files outside the task's files "
                    f"({', '.join(outside[:10])}); nothing was reverted: review them with "
                    f"`devflow task changes {self.task_id}`"
                )
                break
            self._enter(TaskState.VALIDATING, f"re-checking after refinement {cycles}")
            for check in failing:
                outcome = self._check_with_retries(check)
                state = StepState.COMPLETED if outcome["passed"] else StepState.FAILED
                self._record_recheck(check, state, outcome)
            failing = [c for c in checks if self.status.get(c.id) == "failed"]
            after = self._failure_signature(failing)
            if failing and before is not None and after == before:
                # ORC-009: the same failure again; another round as before would likely
                # repeat it. Change strategy once if the step says how, else stop.
                rounds_left = cycles < self.wf.budgets.max_refinement_cycles
                if step.escalate is not None and not escalated and rounds_left:
                    escalated = True
                    self.x.tasks.add_event(
                        self.task_id,
                        "workflow.escalated",
                        {
                            "step": step.id,
                            "after_cycle": cycles,
                            "model": step.escalate.model,
                            "effort": step.escalate.effort,
                        },
                    )
                    continue
                stop = "the fix left the same checks failing with the same output; stopped early"
                if escalated:
                    stop += f" (also with {_escalation_text(step)})"
                break
            before = after
        if failing and not stop:
            stop = f"max_refinement_cycles ({self.wf.budgets.max_refinement_cycles}) reached"
        detail = f"{cycles} cycle(s); " + ("checks pass" if not failing else stop)
        if escalated and not failing:
            detail += f" after escalating to {_escalation_text(step)}"
        output: dict[str, Any] = {
            "cycles": cycles,
            "escalated": escalated,
            "still_failing": [c.id for c in failing],
            "external_session_id": self.session_id,
            "session_row": self.session_row,
            "runtime_calls": cycles,
            "seconds": round(time.monotonic() - started, 3),
        }
        if self.outcome is not None:
            output["outcome"] = self.outcome.model_dump(mode="json")
        state = StepState.COMPLETED if not failing else StepState.FAILED
        self._finish(step, state, output, detail=detail)
        return "done"

    # --- runtime calls -----------------------------------------------------------------

    def _cwd(self) -> Path | None:
        if self.info.get("cwd"):
            return Path(str(self.info["cwd"]))
        return self.x.runner.work_folder(self.x.tasks.get(self.task_id))

    def _call(
        self,
        prompt: str,
        session: str | None,
        *,
        model: str | None = None,
        effort: str | None = None,
    ) -> RunResult | None:
        """One runtime call. None when the run must stop (cancelled or a guard fired).

        ``model``/``effort`` override the run's own for this call (an escalation)."""
        task = self.x.tasks.get(self.task_id)
        caps = self.adapter.capabilities()
        timeout = self.info.get("timeout_seconds")
        limit = self.wf.budgets.max_duration_seconds
        if limit is not None:
            left = max(1, int(limit - self.seconds - self._elapsed()))
            timeout = min(int(timeout), left) if timeout else left
        request = RunRequest(
            prompt=prompt,
            cwd=self._cwd(),
            model=model or self.info.get("model"),
            effort=effort or self.info.get("effort"),
            output_schema=OUTCOME_SCHEMA if caps.structured_output else None,
            resume_session_id=session,
            timeout_seconds=timeout,
            **self.x.runner.launch_options(task, self.adapter),
            extra_allowed_tools=self._approved_rules(),
        )
        self.runtime_calls += 1
        session_row, validated, result = self.x.runner.run_session(
            self.task_id, self.adapter, request, on_event=self.on_event, cancel=self.cancel
        )
        self.session_row = session_row.id
        if result.external_session_id:
            self.session_id = result.external_session_id
        if result.status == "succeeded":
            self.outcome = build_outcome(
                self.task_id, validated, result, brief=self.x.tasks.get(self.task_id).brief
            )
        if result.status == "cancelled" or self.cancel.cancelled:
            self._cancel()
            return None
        if result.error_type in ("billing_guard", "mcp_guard"):
            self.x.tasks.fail(self.task_id, result.error or f"stopped by {result.error_type}")
            return None
        return result

    def _approved_rules(self) -> list[str]:
        with self.x.db.read() as conn:
            approved = approvals_repo.list_approvals(
                conn, task_id=self.task_id, state=ApprovalState.APPROVED
            )
        rules = [
            str(a.resolution_hint["allow_rule"])
            for a in approved
            if a.resolution_hint.get("allow_rule")
        ]
        return list(dict.fromkeys(rules))

    def _known_failures(self, checks: list[WorkflowStep]) -> list[str]:
        project_id = self.x.tasks.get(self.task_id).project_id
        if project_id is None:
            return []
        commands = list(dict.fromkeys(" ".join(c.command or []) for c in checks))
        with self.x.db.read() as conn:
            records = experience_repo.validated_patterns(conn, project_id, commands)
        return [r.statement for r in records[:MAX_KNOWN_FAILURES]]

    def _budget_ok(self) -> bool:
        limit = self.wf.budgets.max_runtime_calls
        return limit is None or self.runtime_calls < limit

    def _step_prompt(self, step: WorkflowStep) -> str:
        parts: list[str] = []
        fresh = self.session_id is None
        if fresh:
            task = self.x.tasks.get(self.task_id)
            # The task prompt, with all research and the capability check.
            parts.append(self.x.runner._prompt(task, self.context_text, self.adapter))
            inputs = self.info.get("inputs") or {}
            if inputs:
                parts.append(
                    "# Workflow inputs\n\n" + "\n".join(f"- {k}: {v}" for k, v in inputs.items())
                )
        lines = [f"# Workflow {self.wf.id} v{self.wf.version}, step {step.id}"]
        if step.prompt or step.description:
            lines.append(step.prompt or step.description)
        if step.success_criteria:
            lines.append("Done when:\n" + "\n".join(f"- {c}" for c in step.success_criteria))
        all_checks = [s for s in self.wf.steps if s.type == StepType.DETERMINISTIC_VALIDATION]
        missing = [c for c in all_checks if not program_found(c.command or [], self._cwd())]
        checks = [c for c in all_checks if c not in missing]
        if missing:
            lines.append(
                "These checks cannot run on this machine (program not found), so nothing "
                "will verify that part of the work:\n"
                + "\n".join(f"- `{' '.join(c.command or [])}`" for c in missing)
            )
        if checks:
            lines.append(
                "DevFlow runs these checks itself afterwards and tells you if one fails; "
                "do not run them yourself:\n"
                + "\n".join(f"- `{' '.join(c.command or [])}`" for c in checks)
            )
            known = self._known_failures(checks)
            if known:
                lines.append(
                    "In this project these checks have failed the same way before "
                    "(validated by the user):\n" + "\n".join(f"- {k}" for k in known)
                )
        if not fresh and self.new_research:
            # A continued session has not seen research done after its last call.
            with self.x.db.read() as conn:
                found = [research_repo.get(conn, b) for b in self.new_research]
            section = research_section(found)
            if section:
                parts.append(section)
        self.new_research = []
        parts.append("\n\n".join(lines))
        return "\n\n".join(parts)

    def _fix_scope(self, step: WorkflowStep) -> _FixScope | None:
        """The files a fix round may change, or None when fixes are not limited.

        Limited only in a git work tree, where ignored files (builds, caches) are not
        taken for the project's own: the task's files are those changed between its
        first snapshot and the last one before the fix rounds."""
        if (step.fix_scope or self.x.fix_scope) != "task_files":
            return None
        events = [e.payload for e in self.x.tasks.events(self.task_id) if e.kind == SNAPSHOT_EVENT]
        first = next((p for p in events if p.get("phase") == "before"), None)
        last = next((p for p in reversed(events) if p.get("phase") == "after"), None)
        if first is None or first.get("skipped") or last is None:
            return None
        if first.get("kind") == "folder":
            return None
        repo = GitRepo(Path(first["repo_root"]))
        try:
            files = sorted({c.path for c in repo.tree_changes(first["tree"], last["tree"])})
        except (GitError, RuntimeUnavailableError) as exc:
            log.warning("fix scope for %s not checked: %s", self.task_id, exc)
            return None
        return _FixScope(repo, files)

    def _refine_prompt(
        self, step: WorkflowStep, failing: list[WorkflowStep], scope: list[str] | None = None
    ) -> str:
        lines = ["DevFlow ran these checks and they failed. Fix the cause, not the checks."]
        if step.prompt:
            lines.append(step.prompt)
        if scope:
            lines.append(
                "Change only the files this task already changed, or add new files:\n"
                + "\n".join(f"- {f}" for f in scope[:50])
                + "\nIf the fix needs another existing file changed, do not change it; "
                "say which file and why."
            )
        with self.x.db.read() as conn:
            for check in failing:
                rec = tasks_repo.get_step(conn, self.task_id, STEP_PREFIX + check.id)
                out = (rec.output or {}) if rec else {}
                lines.append(
                    f"$ {' '.join(check.command or [])}\n"
                    f"exit code: {out.get('exit_code')}\n{out.get('output', '')}".rstrip()
                )
        return "\n\n".join(lines)

    # --- checks ------------------------------------------------------------------------

    def _check_with_retries(self, step: WorkflowStep) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for attempt in range(1, step.retry.max_attempts + 1):
            result = self._check(step)
            result["attempt"] = attempt
            if result["passed"] or result.get("reason") == UNAVAILABLE:
                break
            if attempt < step.retry.max_attempts and step.retry.backoff_seconds:
                time.sleep(step.retry.backoff_seconds)
        self.check_outputs[step.id] = result
        return result

    def _failure_signature(self, failing: list[WorkflowStep]) -> tuple[Any, ...] | None:
        """What the failing checks reported, timings aside; None when not all are known."""
        sig: list[tuple[str, Any, str]] = []
        for check in failing:
            out = self.check_outputs.get(check.id)
            if out is None:
                return None
            sig.append((check.id, out.get("exit_code"), _without_timings(out.get("output"))))
        return tuple(sig)

    def _check(self, step: WorkflowStep) -> dict[str, Any]:
        assert step.command
        cwd = self._cwd()
        started = time.monotonic()
        base: dict[str, Any] = {"command": step.command, "cwd": str(cwd) if cwd else None}
        program = step.command[0]
        if program not in self.tool_versions:  # asked once per run (EXP-001)
            self.tool_versions[program] = program_version(program, cwd)
        if self.tool_versions[program]:
            base["tool_version"] = self.tool_versions[program]
        try:
            # "{tmp}" in an argument is a folder made for this run and removed after it,
            # so a build check can write its output without touching the project.
            with tempfile.TemporaryDirectory(prefix="devflow-check-") as tmp:
                proc = subprocess.run(
                    [arg.replace(TMP_PLACEHOLDER, tmp) for arg in step.command],
                    cwd=str(cwd) if cwd else None,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=step.timeout_seconds,
                    check=False,
                    creationflags=no_window(),
                )
                text = ((proc.stdout or "") + (proc.stderr or "")).replace(tmp, TMP_PLACEHOLDER)
        except FileNotFoundError:
            if cwd is not None and not cwd.is_dir():
                output = f"working folder not found: {cwd}"
                return {**base, "passed": False, "exit_code": None, "output": output}
            output = f"program not found: {step.command[0]}"
            return {
                **base,
                "passed": False,
                "exit_code": None,
                "output": output,
                "reason": UNAVAILABLE,
            }
        except subprocess.TimeoutExpired:
            output = f"timed out after {step.timeout_seconds}s"
            return {**base, "passed": False, "exit_code": None, "output": output}
        except OSError as exc:
            return {**base, "passed": False, "exit_code": None, "output": f"could not run: {exc}"}
        output = redact_text(text)
        return {
            **base,
            "passed": proc.returncode == 0,
            "exit_code": proc.returncode,
            "output": output[-MAX_OUTPUT_CHARS:],
            "seconds": round(time.monotonic() - started, 3),
        }

    def _record_recheck(self, step: WorkflowStep, state: StepState, output: dict[str, Any]) -> None:
        with self.x.db.transaction() as conn:
            tasks_repo.start_step(conn, self.task_id, STEP_PREFIX + step.id, step.type.value)
            tasks_repo.finish_step(conn, self.task_id, STEP_PREFIX + step.id, state, output=output)
        self.status[step.id] = state.value
        detail = _check_line(step, output, with_id=False)
        self._report(step, state.value, f"re-run: {detail}")
        self.x.tasks.add_event(
            self.task_id, "workflow.step", _step_payload(step, state, detail, output, rerun=True)
        )

    # --- bookkeeping -------------------------------------------------------------------

    def _enter(self, state: TaskState, reason: str) -> None:
        if self.x.tasks.get(self.task_id).state != state:
            self.x.tasks.transition(self.task_id, state, reason=reason)

    def _start(self, step: WorkflowStep) -> None:
        with self.x.db.transaction() as conn:
            tasks_repo.start_step(conn, self.task_id, STEP_PREFIX + step.id, step.type.value)

    def _report(self, step: WorkflowStep, status: str, detail: str) -> None:
        self.reports.append(
            StepReport(step.id, step.type.value, status, detail, title=step.description)
        )

    def _finish(
        self, step: WorkflowStep, state: StepState, output: dict[str, Any], *, detail: str = ""
    ) -> None:
        key = STEP_PREFIX + step.id
        with self.x.db.transaction() as conn:
            if tasks_repo.get_step(conn, self.task_id, key) is None:
                tasks_repo.start_step(conn, self.task_id, key, step.type.value)
            tasks_repo.finish_step(conn, self.task_id, key, state, output=output)
        not_needed = state == StepState.SKIPPED and output.get("reason") == NOT_NEEDED
        self.status[step.id] = "not_needed" if not_needed else state.value
        self._report(step, state.value, detail)
        self.x.tasks.add_event(
            self.task_id, "workflow.step", _step_payload(step, state, detail, output)
        )

    def _pause(self, step: WorkflowStep, output: dict[str, Any], detail: str) -> None:
        """Keep the step RUNNING with what resume needs, and wait for the user."""
        with self.x.db.transaction() as conn:
            conn.execute(
                "UPDATE task_steps SET output_json = ? WHERE task_id = ? AND step_key = ?",
                (dumps(output), self.task_id, STEP_PREFIX + step.id),
            )
        self._report(step, "paused", detail)
        self.x.tasks.add_event(self.task_id, "workflow.paused", {"step": step.id, "detail": detail})
        self._enter(TaskState.AWAITING_APPROVAL, detail)  # requesting may have moved it

    def _cancel(self) -> None:
        if self.x.tasks.get(self.task_id).state != TaskState.CANCELLED:
            self.x.tasks.transition(
                self.task_id, TaskState.CANCELLED, reason=self.cancel.reason or "cancelled"
            )

    def _settle(self, *, failed_step: WorkflowStep | None = None) -> None:
        """Record the outcome: the last runtime reply plus DevFlow's own check results."""
        task = self.x.tasks.get(self.task_id)
        if task.state in (TaskState.CANCELLED, TaskState.FAILED):
            return
        if self.outcome is None:
            reason = (
                f"workflow step {failed_step.id} failed" if failed_step else "no runtime result"
            )
            self.x.tasks.fail(self.task_id, reason)
            return
        base = self.outcome.validation
        passed, failed = list(base.checks_passed), list(base.checks_failed)
        unverified = list(base.unverified)
        with self.x.db.read() as conn:
            for step in self.wf.steps:
                if step.type != StepType.DETERMINISTIC_VALIDATION:
                    continue
                rec = tasks_repo.get_step(conn, self.task_id, STEP_PREFIX + step.id)
                if rec is not None and (rec.output or {}).get("reason") == UNAVAILABLE:
                    unverified.append("DevFlow check " + _unavailable_line(step, with_id=True))
                    continue
                if rec is None or rec.state not in (StepState.COMPLETED, StepState.FAILED):
                    continue
                line = "DevFlow check " + _check_line(step, rec.output or {})
                if (rec.output or {}).get("tool_version"):
                    line += f" [{rec.output['tool_version']}]"  # type: ignore[index]
                if rec.state == StepState.COMPLETED:
                    passed.append(line)
                elif step.required and step.on_failure == "fail_task":
                    failed.append(line)
                else:
                    unverified.append(line + " (optional check)")
        if failed_step is not None and failed_step.type != StepType.DETERMINISTIC_VALIDATION:
            failed.append(f"workflow step {failed_step.id} failed")
        status = (
            ValidationStatus.FAILED
            if failed
            else ValidationStatus.PARTIAL
            if unverified
            else ValidationStatus.PASSED
        )
        outcome = self.outcome.model_copy(
            update={
                "validation": ValidationRecord(
                    status=status,
                    checks_passed=passed,
                    checks_failed=failed,
                    unverified=unverified,
                ),
                "metrics": {
                    **self.outcome.metrics,
                    "workflow": f"{self.wf.id} v{self.wf.version}",
                    "runtime_calls": self.runtime_calls,
                },
            }
        )
        recorded = self.x.tasks.record_outcome(outcome)
        if failed:
            self.x.tasks.fail(self.task_id, "; ".join(failed)[:2000])
            self._note_failure_patterns()
            return
        self._enter(TaskState.VALIDATING, "workflow finished")
        self.x.tasks.transition(self.task_id, TaskState.COMPLETED, reason="workflow checks passed")
        self._note_failure_patterns()
        if self.session_row is not None:
            self.x.runner.learn(self.task_id, self.session_row, recorded)

    def _note_failure_patterns(self) -> None:
        """Repeated check failures across the project's tasks become candidates (EXP-005)."""
        hook = self.x.failure_patterns
        if hook is None or not any(
            s.type == StepType.DETERMINISTIC_VALIDATION for s in self.wf.steps
        ):
            return
        try:
            report = hook(self.x.tasks.get(self.task_id))
        except Exception as exc:  # never lose the recorded outcome over this
            log.exception("failure-pattern step failed for task %s", self.task_id)
            self.x.tasks.add_event(
                self.task_id, "learning.failed", {"error": redact_text(str(exc))}
            )
            return
        if any(report.values()):
            self.x.tasks.add_event(self.task_id, "learning.patterns", report)


def _latest_response(db: Database, task_id: str) -> str | None:
    with db.read() as conn:
        row = conn.execute(
            "SELECT payload_json FROM events WHERE task_id = ? AND kind = 'task.response'"
            " ORDER BY id DESC LIMIT 1",
            (task_id,),
        ).fetchone()
    if row is None:
        return None
    text = json.loads(row["payload_json"]).get("text")
    return text if isinstance(text, str) and text.strip() else None


def _escalation_text(step: WorkflowStep) -> str:
    esc = step.escalate
    if esc is None:
        return "nothing"
    parts = [
        f"model {esc.model}" if esc.model else "",
        f"effort {esc.effort}" if esc.effort else "",
    ]
    return " and ".join(p for p in parts if p)


def _step_payload(
    step: WorkflowStep,
    state: StepState,
    detail: str,
    output: dict[str, Any],
    *,
    rerun: bool = False,
) -> dict[str, Any]:
    """The workflow.step event; a check also records its command and how it failed (EXP-005)."""
    payload: dict[str, Any] = {
        "step": step.id,
        "type": step.type.value,
        "status": state.value,
        "detail": detail,
    }
    if step.type == StepType.DETERMINISTIC_VALIDATION and "exit_code" in output:
        payload["command"] = " ".join(step.command or [])
        payload["exit_code"] = output.get("exit_code")
        if output.get("tool_version"):
            payload["tool_version"] = output["tool_version"]
        if rerun:
            payload["rerun"] = True
        if state == StepState.FAILED:
            payload["failure"] = telling_line(str(output.get("output") or ""))
    return payload


def _unavailable_line(step: WorkflowStep, *, with_id: bool = False) -> str:
    cmd = " ".join(step.command or [])
    prefix = f"{step.id}: " if with_id else ""
    program = (step.command or ["?"])[0]
    return f"{prefix}`{cmd}` not run: {UNAVAILABLE} ({program}); not verified"


def _check_line(step: WorkflowStep, output: dict[str, Any], *, with_id: bool = True) -> str:
    cmd = " ".join(step.command or [])
    prefix = f"{step.id}: " if with_id else ""
    if output.get("passed"):
        return f"{prefix}`{cmd}` passed"
    line = telling_line(str(output.get("output") or ""))
    last = f": {line[:200]}" if line else ""
    return f"{prefix}`{cmd}` failed (exit {output.get('exit_code')}){last}"


_TIMING = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|secs|seconds)\b|\b0x[0-9a-fA-F]+\b")


def _without_timings(output: object) -> str:
    """Check output with durations and memory addresses blanked, for comparing runs."""
    return _TIMING.sub("#", str(output or "")).strip()


# A line that names the problem: "error: ...", "error[rule]: ...", pytest's "FAILED ...",
# StyLua's "Diff in <file>:". Not counts such as "0 errors" or "1 failed in 0.2s".
_TELLING = re.compile(r"(?i)(^|[\s:])error(\[|:|\b(?!s))|^FAILED\b|^Diff in ")


def telling_line(output: str) -> str | None:
    """The first output line that names an error, else the last line."""
    lines = [ln.strip() for ln in output.strip().splitlines() if ln.strip()]
    if not lines:
        return None
    for ln in lines:
        if _TELLING.search(ln):
            return ln
    return lines[-1]
