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
from dataclasses import asdict, dataclass, field
from typing import Any

from devflow.domain.enums import TaskState
from devflow.domain.lifecycle import is_terminal
from devflow.domain.workflow import StepType
from devflow.storage.db import Database
from devflow.storage.repositories import tasks as tasks_repo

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
        if step.step_type == StepType.CONDITIONAL_REFINEMENT.value and step.output:
            record.fix_cycles += int(step.output.get("cycles") or 0)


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
