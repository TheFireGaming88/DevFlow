"""What happened in each run of a workflow, per version (spec EXP-004).

Nothing new is stored: every run already keeps its ``workflow.started`` event (the
workflow and version), one ``workflow.step`` event per step result (re-runs after a
fix round are marked ``rerun``) and its checkpoints in ``task_steps``. This module
reads them back as one record per run (which checks failed on their first run,
which a fix round then fixed, which stayed failing or could not run) and sums them
per version, so the successful and unsuccessful patterns of a workflow can be
compared before it is changed or reused.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from devflow.domain.enums import KnowledgeStatus, TaskState
from devflow.domain.lifecycle import is_terminal
from devflow.domain.workflow import StepType
from devflow.errors import NotFoundError, ValidationError
from devflow.storage.db import Database
from devflow.storage.repositories import tasks as tasks_repo
from devflow.storage.repositories import workflows as workflows_repo

STARTED_EVENT = "workflow.started"
STEP_EVENT = "workflow.step"
STEP_PREFIX = "wf."
MAX_RUNS = 200


@dataclass
class RunRecord:
    task_id: str
    title: str
    version: int
    state: str
    created_at: str
    project_id: str | None
    failed_first: list[str] = field(default_factory=list)  # checks failing on their first run
    fixed: list[str] = field(default_factory=list)  # of those, passing after a fix round
    still_failing: list[str] = field(default_factory=list)
    unverified: list[str] = field(default_factory=list)  # program missing on the host
    fix_cycles: int = 0
    error: str | None = None
    first_failures: dict[str, str] = field(default_factory=dict)  # check -> how it failed first
    runtime_calls: int = 0  # runtime calls of its runtime and fix steps (WFE-009)
    active_seconds: float = 0.0  # time inside its steps, not waiting or paused between them
    budget_stop: str | None = None  # "max_runtime_calls" or "max_duration_seconds" if hit

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VersionSummary:
    version: int
    runs: int = 0
    completed: int = 0
    failed: int = 0
    cancelled: int = 0
    unfinished: int = 0  # running, paused or interrupted
    fix_cycles: int = 0
    failed_first: dict[str, int] = field(default_factory=dict)
    fixed: dict[str, int] = field(default_factory=dict)
    still_failing: dict[str, int] = field(default_factory=dict)
    unverified: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def line(self) -> str:
        parts = [f"{self.completed} completed", f"{self.failed} failed"]
        if self.cancelled:
            parts.append(f"{self.cancelled} cancelled")
        if self.unfinished:
            parts.append(f"{self.unfinished} not finished")
        text = f"v{self.version}: {self.runs} run(s), " + ", ".join(parts)
        if self.failed_first:
            checks = ", ".join(
                f"{name} in {n}" + (f" (fixed in {self.fixed[name]})" if name in self.fixed else "")
                for name, n in sorted(self.failed_first.items(), key=lambda kv: (-kv[1], kv[0]))
            )
            text += f"; failed on first run: {checks}"
        if self.unverified:
            text += "; could not run: " + ", ".join(
                f"{name} in {n}" for name, n in sorted(self.unverified.items())
            )
        if self.fix_cycles:
            text += f"; {self.fix_cycles} fix round(s) in all"
        return text


def workflow_runs(
    db: Database,
    workflow_id: str,
    *,
    version: int | None = None,
    project_id: str | None = None,
    limit: int = MAX_RUNS,
) -> list[RunRecord]:
    """The runs of a workflow, newest first."""
    sql = (
        "SELECT e.task_id, e.payload_json FROM events e JOIN tasks t ON t.id = e.task_id"
        " WHERE e.kind = ? AND json_extract(e.payload_json, '$.workflow_id') = ?"
    )
    params: list[Any] = [STARTED_EVENT, workflow_id]
    if version is not None:
        sql += " AND json_extract(e.payload_json, '$.version') = ?"
        params.append(version)
    if project_id is not None:
        sql += " AND t.project_id = ?"
        params.append(project_id)
    sql += " ORDER BY e.id DESC LIMIT ?"
    params.append(max(1, min(limit, MAX_RUNS)))
    records: list[RunRecord] = []
    with db.read() as conn:
        for row in conn.execute(sql, params).fetchall():
            task = tasks_repo.get(conn, row["task_id"])
            info = json.loads(row["payload_json"])
            record = RunRecord(
                task_id=task.id,
                title=task.title,
                version=int(info.get("version") or 0),
                state=task.state.value,
                created_at=task.created_at,
                project_id=task.project_id,
                error=(task.error or {}).get("message") if task.error else None,
            )
            _read_steps(conn, record)
            records.append(record)
    return records


def _read_steps(conn: Any, record: RunRecord) -> None:
    first: dict[str, str] = {}
    last: dict[str, str] = {}
    rows = conn.execute(
        "SELECT payload_json FROM events WHERE task_id = ? AND kind = ? ORDER BY id",
        (record.task_id, STEP_EVENT),
    ).fetchall()
    for row in rows:
        p = json.loads(row["payload_json"])
        stop = BUDGET_STOP.search(str(p.get("detail") or ""))
        if stop:
            record.budget_stop = stop.group(1)
        if p.get("type") != StepType.DETERMINISTIC_VALIDATION.value:
            continue
        name, status = str(p.get("step")), str(p.get("status"))
        if not p.get("rerun") and name not in first:
            first[name] = status
            if status == "failed" and p.get("failure"):
                record.first_failures[name] = str(p["failure"])
        last[name] = status
    for name, status in first.items():
        if status == "skipped" and last.get(name) == "skipped":
            record.unverified.append(name)
        elif status == "failed":
            record.failed_first.append(name)
            (record.fixed if last.get(name) == "completed" else record.still_failing).append(name)
    for step in tasks_repo.get_steps(conn, record.task_id):
        if not step.step_key.startswith(STEP_PREFIX):
            continue
        if step.step_type == StepType.CONDITIONAL_REFINEMENT.value and step.output:
            record.fix_cycles += int(step.output.get("cycles") or 0)
        if step.output:
            record.runtime_calls += int(step.output.get("runtime_calls") or 0)
        record.active_seconds += _seconds(step.started_at, step.finished_at)
        stop = BUDGET_STOP.search(json.dumps(step.output or {}) + json.dumps(step.error or {}))
        if stop:
            record.budget_stop = stop.group(1)
    record.active_seconds = round(record.active_seconds, 1)


# "max_runtime_calls reached", "max_refinement_cycles (3) reached", ...
BUDGET_STOP = re.compile(
    r"\b(max_runtime_calls|max_duration_seconds|max_refinement_cycles)"
    r"(?: \(\d+\))? reached"
)


def _seconds(start: str | None, end: str | None) -> float:
    if not start or not end:
        return 0.0
    try:
        delta = datetime.fromisoformat(end) - datetime.fromisoformat(start)
    except ValueError:
        return 0.0
    return max(0.0, delta.total_seconds())


@dataclass
class BudgetReport:
    """A version's planned budgets next to what its finished runs used (WFE-009)."""

    version: int
    runs: int  # finished runs
    planned: dict[str, int | None]
    used_max: dict[str, float]
    used_mean: dict[str, float]
    stopped_by: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def line(self) -> str:
        if not self.runs:
            return f"v{self.version} budgets: no finished runs"
        labels = {
            "max_runtime_calls": ("runtime calls", ""),
            "max_duration_seconds": ("seconds in steps", "s"),
            "max_refinement_cycles": ("fix rounds", ""),
        }
        parts = []
        for key, (label, unit) in labels.items():
            planned = self.planned.get(key)
            limit = f"planned at most {planned}{unit}" if planned is not None else "no limit set"
            parts.append(
                f"{label} {self.used_mean[key]:g}{unit} on average, "
                f"{self.used_max[key]:g}{unit} at most ({limit})"
            )
        text = f"v{self.version} budgets over {self.runs} finished run(s): " + "; ".join(parts)
        if self.stopped_by:
            text += "; stopped by " + ", ".join(
                f"{k} in {v}" for k, v in sorted(self.stopped_by.items())
            )
        return text


def budget_report(budgets: dict[str, Any], version: int, runs: list[RunRecord]) -> BudgetReport:
    """Compare the ``budgets`` of a version's definition with its finished runs."""
    done = [r for r in runs if r.version == version and r.state in FINISHED]
    used = {
        "max_runtime_calls": [float(r.runtime_calls) for r in done],
        "max_duration_seconds": [r.active_seconds for r in done],
        "max_refinement_cycles": [float(r.fix_cycles) for r in done],
    }
    report = BudgetReport(
        version=version,
        runs=len(done),
        planned={k: budgets.get(k) for k in used},
        used_max={k: max(v, default=0.0) for k, v in used.items()},
        used_mean={k: round(sum(v) / len(v), 1) if v else 0.0 for k, v in used.items()},
    )
    for r in done:
        if r.budget_stop:
            report.stopped_by[r.budget_stop] = report.stopped_by.get(r.budget_stop, 0) + 1
    return report


def summarize(runs: list[RunRecord]) -> list[VersionSummary]:
    """One summary per version, newest version first."""
    by_version: dict[int, VersionSummary] = {}
    for run in runs:
        s = by_version.setdefault(run.version, VersionSummary(run.version))
        s.runs += 1
        state = TaskState(run.state)
        if state == TaskState.COMPLETED:
            s.completed += 1
        elif state == TaskState.FAILED:
            s.failed += 1
        elif state == TaskState.CANCELLED:
            s.cancelled += 1
        elif not is_terminal(state):
            s.unfinished += 1
        s.fix_cycles += run.fix_cycles
        for counts, names in (
            (s.failed_first, run.failed_first),
            (s.fixed, run.fixed),
            (s.still_failing, run.still_failing),
            (s.unverified, run.unverified),
        ):
            for name in names:
                counts[name] = counts.get(name, 0) + 1
    return [by_version[v] for v in sorted(by_version, reverse=True)]


# --- comparing two versions (EXP-007) ----------------------------------------------

FINISHED = (TaskState.COMPLETED.value, TaskState.FAILED.value)
MIN_COMPARE_RUNS = 2


@dataclass
class VersionStats:
    version: int
    status: str
    finished: int = 0  # completed or failed runs
    completed: int = 0
    first_pass: int = 0  # finished runs in which no check failed on its first run
    fix_cycles: int = 0
    failed_first: dict[str, int] = field(default_factory=dict)

    def rates(self) -> dict[str, float]:
        n = self.finished or 1
        return {
            "completed": self.completed / n,
            "first_pass": self.first_pass / n,
            "fix_rounds_per_run": self.fix_cycles / n,
        }

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "rates": self.rates()}


@dataclass
class Comparison:
    workflow_id: str
    new: VersionStats
    old: VersionStats
    min_runs: int
    verdict: str  # better | worse | mixed | same | not_enough_runs
    findings: list[dict[str, str]] = field(default_factory=list)  # {measure, change, text}

    def as_dict(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id,
            "new": self.new.as_dict(),
            "old": self.old.as_dict(),
            "min_runs": self.min_runs,
            "verdict": self.verdict,
            "findings": self.findings,
        }


def compare(
    db: Database,
    workflow_id: str,
    *,
    version: int | None = None,
    against: int | None = None,
    project_id: str | None = None,
    min_runs: int = MIN_COMPARE_RUNS,
) -> Comparison:
    """Compare the finished runs of two versions (default: the version runs use now,
    against the newest earlier validated version, else the one before it).

    The runs were on different requests, so this is evidence, not a controlled
    benchmark: a version is "better" when no measure got worse and one improved.
    """
    min_runs = max(1, min_runs)
    with db.read() as conn:
        versions = {v.version: v for v in workflows_repo.list_versions(conn, workflow_id)}
        if not versions:
            raise NotFoundError(f"workflow {workflow_id} is not registered")
        if version is None:
            version = workflows_repo.default_version(conn, workflow_id).version
    if version not in versions:
        raise NotFoundError(f"workflow {workflow_id} v{version} not found")
    if against is None:
        earlier = [v for v in versions.values() if v.version < version]
        validated = [v for v in earlier if v.status == KnowledgeStatus.VALIDATED]
        usable = validated or [v for v in earlier if v.status != KnowledgeStatus.REJECTED]
        if not usable:
            raise NotFoundError(f"workflow {workflow_id} has no earlier version than v{version}")
        against = max(v.version for v in usable)
    if against not in versions:
        raise NotFoundError(f"workflow {workflow_id} v{against} not found")
    if against == version:
        raise ValidationError("compare two different versions")
    new = _stats(db, workflow_id, versions[version].status.value, version, project_id)
    old = _stats(db, workflow_id, versions[against].status.value, against, project_id)
    result = Comparison(workflow_id, new, old, min_runs, "same")
    if new.finished < min_runs or old.finished < min_runs:
        result.verdict = "not_enough_runs"
        result.findings.append(
            {
                "measure": "runs",
                "change": "unknown",
                "text": f"v{version} has {new.finished} finished run(s) and v{against} "
                f"{old.finished}; a comparison needs {min_runs} of each",
            }
        )
        return result
    a, b = old.rates(), new.rates()
    labels = {
        "completed": "runs completed",
        "first_pass": "runs with every check passing on its first run",
    }
    for key, label in labels.items():
        result.findings.append(
            {
                "measure": key,
                "change": _change(b[key] - a[key], higher_is_better=True),
                "text": f"{label}: {_pct(a[key])} in v{against} -> {_pct(b[key])} in v{version}",
            }
        )
    result.findings.append(
        {
            "measure": "fix_rounds_per_run",
            "change": _change(
                b["fix_rounds_per_run"] - a["fix_rounds_per_run"], higher_is_better=False
            ),
            "text": f"fix rounds per run: {a['fix_rounds_per_run']:.2f} in v{against} -> "
            f"{b['fix_rounds_per_run']:.2f} in v{version}",
        }
    )
    for check in sorted(set(old.failed_first) | set(new.failed_first)):
        x, y = old.failed_first.get(check, 0), new.failed_first.get(check, 0)
        result.findings.append(
            {
                "measure": f"check:{check}",
                "change": _change(y / new.finished - x / old.finished, higher_is_better=False),
                "text": f"`{check}` failed on its first run in {x} of {old.finished} runs of "
                f"v{against} -> {y} of {new.finished} of v{version}",
            }
        )
    changes = {f["change"] for f in result.findings}
    if "better" in changes and "worse" in changes:
        result.verdict = "mixed"
    elif "better" in changes:
        result.verdict = "better"
    elif "worse" in changes:
        result.verdict = "worse"
    return result


def _stats(
    db: Database, workflow_id: str, status: str, version: int, project_id: str | None
) -> VersionStats:
    stats = VersionStats(version, status)
    for run in workflow_runs(db, workflow_id, version=version, project_id=project_id):
        if run.state not in FINISHED:
            continue
        stats.finished += 1
        stats.completed += run.state == TaskState.COMPLETED.value
        stats.first_pass += not run.failed_first
        stats.fix_cycles += run.fix_cycles
        for name in run.failed_first:
            stats.failed_first[name] = stats.failed_first.get(name, 0) + 1
    return stats


def _change(delta: float, *, higher_is_better: bool) -> str:
    if abs(delta) < 1e-9:
        return "same"
    return "better" if (delta > 0) == higher_is_better else "worse"


def _pct(value: float) -> str:
    return f"{round(value * 100)}%"


def budget_reports(db: Database, workflow_id: str, runs: list[RunRecord]) -> list[BudgetReport]:
    """One budget report per version that has runs, newest version first."""
    with db.read() as conn:
        definitions = {
            v.version: v.definition for v in workflows_repo.list_versions(conn, workflow_id)
        }
    versions = sorted({r.version for r in runs}, reverse=True)
    return [
        budget_report(dict(definitions.get(v, {}).get("budgets") or {}), v, runs) for v in versions
    ]
