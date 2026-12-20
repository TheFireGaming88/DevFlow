"""Run research calls and keep their bundles (spec 5.3, INT-004).

Three entry points share one call:

* ``ask``: research as the task itself (``devflow research ask``). The task runs
  received -> planning -> executing -> validating -> completed, with the bundle as
  its outcome.
* ``for_brief``: after "plan first", research the brief's research questions before
  the work starts: planning -> researching -> planning.
* ``run``: one research call inside a run the caller already holds (a workflow's
  ``research`` step); no state changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from devflow.config.settings import ResearchSettings
from devflow.core.clock import utcnow_iso
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import TaskState, ValidationStatus
from devflow.domain.models import (
    ResearchBundle,
    ResearchSource,
    Task,
    TaskOutcome,
    ValidationRecord,
)
from devflow.errors import InvalidTransitionError, RuntimeUnavailableError, ValidationError
from devflow.orchestrator.runner import EventCallback, ExecutionRunner
from devflow.orchestrator.task_service import TaskService
from devflow.research.bundle import (
    RESEARCH_NOTE,
    RESEARCH_SCHEMA,
    RESEARCH_TOOLS,
    WEB_TOOLS,
    WebObservations,
    build_bundle,
    research_prompt,
)
from devflow.runtimes.base import CancelToken, RunRequest, RunResult, RuntimeEvent
from devflow.storage.db import Database
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import research as research_repo

log = get_logger("research")


@dataclass
class ResearchRun:
    bundle: ResearchBundle | None
    result: RunResult
    warnings: list[str] = field(default_factory=list)


@dataclass
class ResearchSummary:
    task: Task
    run: ResearchRun | None
    outcome: TaskOutcome | None = None


class ResearchService:
    def __init__(
        self,
        db: Database,
        tasks: TaskService,
        runner: ExecutionRunner,
        settings: ResearchSettings | None = None,
    ) -> None:
        self.db = db
        self.tasks = tasks
        self.runner = runner
        self.settings = settings or ResearchSettings()

    # --- queries -----------------------------------------------------------------

    def bundles(self, task_id: str) -> list[ResearchBundle]:
        with self.db.read() as conn:
            return research_repo.list_for_task(conn, task_id)

    def sources(
        self, *, project: str | None = None, url_contains: str | None = None, limit: int = 100
    ) -> list[ResearchSource]:
        with self.db.read() as conn:
            project_id = projects_repo.find(conn, project).id if project else None
            return research_repo.list_sources(
                conn, project_id=project_id, url_contains=url_contains, limit=limit
            )

    # --- the call ------------------------------------------------------------------

    def check_runtime(self) -> None:
        adapter = self.runner.registry.get(self.settings.runtime)
        caps = adapter.capabilities()
        if not caps.structured_output or caps.result_retrieval != "inline":
            raise ValidationError(
                f"runtime {self.settings.runtime} cannot return research results to DevFlow; "
                "set [research] runtime to a local runtime such as claude-cli"
            )

    def run(
        self,
        task_id: str,
        question: str,
        *,
        cwd: Path | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
    ) -> ResearchRun:
        """One research call; the caller holds the task's lease and owns its state."""
        if not question.strip():
            raise ValidationError("the research question is empty")
        self.check_runtime()
        adapter = self.runner.registry.get(self.settings.runtime)
        task = self.tasks.get(task_id)
        observed = WebObservations()

        def sink(event: RuntimeEvent) -> None:
            observed.observe(event)
            if on_event is not None:
                on_event(event)

        request = RunRequest(
            prompt=research_prompt(task, question),
            cwd=cwd or self.runner._project_root(task),
            model=self.settings.model,
            effort=self.settings.effort,
            output_schema=RESEARCH_SCHEMA,
            append_system_prompt=RESEARCH_NOTE.format(task_id=task.id),
            timeout_seconds=self.settings.timeout_seconds,
            tools=RESEARCH_TOOLS,
            extra_allowed_tools=WEB_TOOLS,
        )
        self.tasks.add_event(task_id, "research.started", {"question": question[:2_000]})
        session, validated, result = self.runner.run_session(
            task_id, adapter, request, on_event=sink, cancel=cancel, purpose="research"
        )
        bundle: ResearchBundle | None = None
        warnings: list[str] = []
        if result.status == "succeeded":
            model = ", ".join(result.effective_models) or validated.model
            bundle, warnings = build_bundle(
                result.structured_output,
                observed,
                task=task,
                question=question,
                session_id=session.id,
                runtime=adapter.name,
                model=model,
            )
        else:
            warnings = [result.error or f"research {result.status}"]
        if bundle is not None:
            with self.db.transaction() as conn:
                bundle = research_repo.insert(conn, bundle)
            self.tasks.add_event(
                task_id,
                "research.bundle",
                {
                    "bundle_id": bundle.id,
                    "summary": bundle.summary[:500],
                    "sources": len(bundle.sources),
                    "fetched": sum(s.fetched for s in bundle.sources),
                    "findings": len(bundle.findings),
                    "queries": observed.queries[:10],
                    "warnings": warnings,
                },
                session_id=session.id,
            )
        else:
            self.tasks.add_event(
                task_id, "research.failed", {"reasons": warnings}, session_id=session.id
            )
        return ResearchRun(bundle, result, warnings)

    # --- entry points --------------------------------------------------------------

    def ask(
        self,
        question: str,
        *,
        project: str | None = None,
        cwd: Path | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
    ) -> ResearchSummary:
        """Research as a task of its own; the bundle becomes the task's outcome."""
        self.check_runtime()
        self._check_available()
        task = self.tasks.submit(question, project=project, runtime=self.settings.runtime)
        self.tasks.transition(task.id, TaskState.PLANNING, reason="research request")
        with self.runner.lease(task.id):
            self.tasks.transition(
                task.id, TaskState.EXECUTING, reason=f"researching on {self.settings.runtime}"
            )
            try:
                run = self.run(task.id, question, cwd=cwd, on_event=on_event, cancel=cancel)
            except Exception as exc:
                self.tasks.fail(task.id, f"research error: {exc}")
                raise
            if run.result.status == "cancelled" or (cancel and cancel.cancelled):
                self.tasks.transition(task.id, TaskState.CANCELLED, reason="cancelled")
                return ResearchSummary(self.tasks.get(task.id), run)
            if run.bundle is None:
                self.tasks.fail(
                    task.id, "research returned nothing usable: " + "; ".join(run.warnings)
                )
                return ResearchSummary(self.tasks.get(task.id), run)
            self.tasks.transition(task.id, TaskState.VALIDATING, reason="research finished")
            outcome = self.tasks.record_outcome(bundle_outcome(task.id, run.bundle, run.result))
            self.tasks.transition(task.id, TaskState.COMPLETED, reason="research recorded")
        return ResearchSummary(self.tasks.get(task.id), run, outcome)

    def for_brief(
        self,
        task_id: str,
        *,
        cwd: Path | None = None,
        on_event: EventCallback | None = None,
        cancel: CancelToken | None = None,
        questions: list[str] | None = None,
    ) -> ResearchRun | None:
        """Research the brief's research questions before the work starts (INT-004).

        ``questions`` narrows that to some of them (a revised brief researches only
        the questions the earlier brief did not have). None when there is nothing to
        research. The task returns to planning whatever the research returned; a
        failed research call is recorded, not fatal.
        """
        task = self.tasks.get(task_id)
        if questions is None:
            questions = task.brief.research_questions if task.brief else []
        if not questions:
            return None
        if task.state != TaskState.PLANNING:
            raise InvalidTransitionError(
                f"task {task_id} is {task.state.value}; research runs while planning"
            )
        self.check_runtime()
        self._check_available()
        question = "\n".join(f"- {q}" for q in questions)
        with self.runner.lease(task_id):
            self.tasks.transition(task_id, TaskState.RESEARCHING, reason="research questions")
            try:
                run = self.run(task_id, question, cwd=cwd, on_event=on_event, cancel=cancel)
            except Exception:
                self.tasks.transition(task_id, TaskState.PLANNING, reason="research failed")
                raise
            if run.result.status == "cancelled" or (cancel and cancel.cancelled):
                self.tasks.transition(task_id, TaskState.CANCELLED, reason="cancelled")
                return run
            self.tasks.transition(
                task_id,
                TaskState.PLANNING,
                reason="research recorded" if run.bundle else "research gave nothing usable",
            )
        return run

    def _check_available(self) -> None:
        status = self.runner.registry.get(self.settings.runtime).describe()
        if not status.available:
            raise RuntimeUnavailableError(f"{self.settings.runtime}: {status.detail}")


def bundle_outcome(task_id: str, bundle: ResearchBundle, result: RunResult) -> TaskOutcome:
    """The outcome of a research task: DevFlow's fetch checks apart from the claims."""
    passed = [
        f"cited source fetched in this run: {s.url} (HTTP {s.http_status})"
        for s in bundle.sources
        if s.fetched
    ]
    failed: list[str] = []
    if not bundle.sources:
        failed.append("the research cited no sources")
    unverified = [
        f"finding without a fetched source ({f.basis}): {f.statement}"
        for f in bundle.findings
        if not f.backed_by_fetch
    ]
    unverified += [f"cited but not fetched: {s.url}" for s in bundle.sources if not s.fetched]
    status = (
        ValidationStatus.FAILED
        if failed
        else ValidationStatus.PARTIAL
        if unverified
        else ValidationStatus.PASSED
    )
    return TaskOutcome(
        task_id=task_id,
        summary=bundle.summary,
        validation=ValidationRecord(
            status=status, checks_passed=passed, checks_failed=failed, unverified=unverified
        ),
        artifacts=[f"research bundle {bundle.id}"],
        open_issues=list(bundle.open_questions),
        metrics={
            "runtime": result.runtime,
            "effective_models": result.effective_models,
            "sources": len(bundle.sources),
            "fetched": sum(s.fetched for s in bundle.sources),
            "num_turns": result.metrics.get("num_turns"),
            "duration_ms": result.metrics.get("duration_ms"),
        },
        created_at=utcnow_iso(),
    )
