"""Workflow changes proposed from a version's recorded runs (spec EXP-006).

The evidence is what ``workflow_history`` reads back from each finished run of one
version. Only one kind of change is proposed: when a check failed on its first run
in at least half of the runs (and in at least ``min_runs`` of them), the runtime
step that comes before it gets a sentence in its prompt naming the check, how
often it failed first and the failure seen most often. Nothing else in the
definition changes, so the proposal can be compared with the version it came from.

What has no safe automatic change is reported as a note for a person: a check that
stayed failing after the fix rounds, a check that could not run because its
program is missing, a check with no runtime step before it.

A proposal is never applied on its own: it is printed, written to a file, or
registered as the next version (candidate) when the user asks, with the runs it
is based on in the version's provenance.
"""

from __future__ import annotations

import copy
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

import yaml

from devflow.domain.enums import TaskState
from devflow.domain.models import WorkflowVersionRecord
from devflow.domain.workflow import StepType, WorkflowDefinition, WorkflowStep, parse_workflow
from devflow.errors import NotFoundError, ValidationError
from devflow.orchestrator.workflow_history import RunRecord, workflow_runs
from devflow.storage.db import Database
from devflow.storage.repositories import workflows as workflows_repo

MIN_RUNS = 2
MAX_PROMPT = 20_000  # WorkflowStep.prompt max_length
FINISHED = (TaskState.COMPLETED.value, TaskState.FAILED.value)
CHANGE = "warn_step"
NOTE = "note"


@dataclass
class Proposal:
    kind: str  # CHANGE: the definition changes; NOTE: a person has to decide
    check: str
    text: str
    step: str | None = None  # the step whose prompt changes
    addition: str | None = None  # the text added to that prompt
    evidence: list[str] = field(default_factory=list)  # task ids of the runs it rests on

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProposalSet:
    workflow_id: str
    base_version: int
    runs: int  # finished runs of the base version that were read
    proposals: list[Proposal] = field(default_factory=list)
    definition: dict[str, Any] | None = None  # the proposed next version
    reason: str | None = None  # why nothing changes

    @property
    def changes(self) -> list[Proposal]:
        return [p for p in self.proposals if p.kind == CHANGE]

    @property
    def notes(self) -> list[Proposal]:
        return [p for p in self.proposals if p.kind == NOTE]

    def as_dict(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id,
            "base_version": self.base_version,
            "runs": self.runs,
            "proposals": [p.as_dict() for p in self.proposals],
            "definition": self.definition,
            "reason": self.reason,
        }

    def provenance(self) -> dict[str, Any]:
        return {
            "source": "proposal",
            "based_on": self.base_version,
            "runs": self.runs,
            "changes": [p.as_dict() for p in self.changes],
        }

    def yaml_text(self) -> str:
        """The proposed definition, with the evidence as comments above it."""
        if self.definition is None:
            raise ValidationError(self.reason or "nothing to propose")
        head = [
            f"# Proposed by `devflow workflow propose` from {self.workflow_id} "
            f"v{self.base_version} ({self.runs} finished run(s)). Review it, then register",
            "# it with `devflow workflow register FILE`.",
        ]
        for p in self.changes:
            head.append(f"# - {p.text} (tasks: {', '.join(p.evidence)})")
        for p in self.notes:
            head.append(f"# - note: {p.text}")
        body = yaml.safe_dump(self.definition, sort_keys=False, allow_unicode=True)
        return "\n".join(head) + "\n" + body


def propose(
    db: Database,
    workflow_id: str,
    *,
    version: int | None = None,
    project_id: str | None = None,
    min_runs: int = MIN_RUNS,
) -> ProposalSet:
    """What the finished runs of one version (default: the latest) suggest changing."""
    min_runs = max(1, min_runs)
    with db.read() as conn:
        versions = workflows_repo.list_versions(conn, workflow_id)
    if not versions:
        raise NotFoundError(f"workflow {workflow_id} is not registered")
    by_number = {v.version: v for v in versions}
    if version is not None and version not in by_number:
        raise NotFoundError(f"workflow {workflow_id} v{version} not found")
    if version is None:
        with db.read() as conn:
            version = workflows_repo.default_version(conn, workflow_id).version
    base = by_number[version]
    wf = parse_workflow(base.definition, f"{workflow_id} v{base.version}")
    runs = [
        r
        for r in workflow_runs(db, workflow_id, version=base.version, project_id=project_id)
        if r.state in FINISHED
    ]
    result = ProposalSet(workflow_id, base.version, len(runs))
    if len(runs) < min_runs:
        result.reason = (
            f"{len(runs)} finished run(s) of v{base.version}; a proposal needs at least {min_runs}"
        )
        return result

    additions: dict[str, list[str]] = {}
    for check in (s for s in _ordered(wf) if s.type == StepType.DETERMINISTIC_VALIDATION):
        result.proposals += _for_check(wf, check, runs, min_runs, additions)
    stopped: dict[str, list[str]] = {}
    for r in runs:
        if r.budget_stop:
            stopped.setdefault(r.budget_stop, []).append(r.task_id)
    for budget, task_ids in sorted(stopped.items()):
        if len(task_ids) >= min_runs:
            planned = getattr(wf.budgets, budget)
            result.proposals.append(
                Proposal(
                    NOTE,
                    f"budgets.{budget}",
                    f"budgets.{budget} (now {planned}) stopped {len(task_ids)} of {len(runs)} "
                    "runs; see `devflow workflow runs` for what the runs used before raising it",
                    evidence=task_ids,
                )
            )
    if not additions:
        result.reason = "no check failed on its first run in at least half of the runs"
        return result
    definition = _apply(base, additions, max(by_number) + 1)
    same = _same_as(definition, versions)
    if same is not None:
        result.reason = f"these changes are already registered as v{same}"
        return result
    result.definition = definition
    return result


def register_proposal(db: Database, proposal: ProposalSet) -> WorkflowVersionRecord:
    """Store the proposed definition as the next version (candidate), with its evidence."""
    if proposal.definition is None:
        raise ValidationError(proposal.reason or "nothing to propose")
    wf = parse_workflow(proposal.definition, f"{proposal.workflow_id} proposal")
    with db.transaction() as conn:
        return workflows_repo.register_version(conn, wf, provenance=proposal.provenance())


def _for_check(
    wf: WorkflowDefinition,
    check: WorkflowStep,
    runs: list[RunRecord],
    min_runs: int,
    additions: dict[str, list[str]],
) -> list[Proposal]:
    n = len(runs)
    cmd = " ".join(check.command or [])
    found: list[Proposal] = []

    missing = [r for r in runs if check.id in r.unverified]
    if len(missing) >= min_runs and 2 * len(missing) >= n:
        program = (check.command or ["?"])[0]
        found.append(
            Proposal(
                NOTE,
                check.id,
                f"`{check.id}` could not run in {len(missing)} of {n} runs ({program} was not "
                "found), so it verified nothing; install it on the host or remove the check",
                evidence=[r.task_id for r in missing],
            )
        )

    stuck = [r for r in runs if check.id in r.still_failing]
    if len(stuck) >= min_runs:
        found.append(
            Proposal(
                NOTE,
                check.id,
                f"`{check.id}` was still failing after the fix rounds in {len(stuck)} of {n} "
                "runs; read those runs (`devflow workflow steps TASK`) before raising "
                f"budgets.max_refinement_cycles (now {wf.budgets.max_refinement_cycles})",
                evidence=[r.task_id for r in stuck],
            )
        )

    failed = [r for r in runs if check.id in r.failed_first]
    if len(failed) < min_runs or 2 * len(failed) < n:
        return found
    fixed = sum(1 for r in failed if check.id in r.fixed)
    targets = _runtime_before(wf, check)
    evidence = [r.task_id for r in failed]
    if not targets:
        found.append(
            Proposal(
                NOTE,
                check.id,
                f"`{check.id}` failed on its first run in {len(failed)} of {n} runs, but no "
                "runtime step comes before it to warn",
                evidence=evidence,
            )
        )
        return found
    addition = (
        f"Earlier runs: in {len(failed)} of {n} runs of v{wf.version}, the check "
        f"`{check.id}` (`{cmd}`) failed after this step on its first run"
        f"{_how(check.id, failed)}. Make sure the work passes it the first time."
    )
    summary = f"failed on its first run in {len(failed)} of {n} runs" + (
        f", fixed by a fix round in {fixed}" if fixed else ""
    )
    for step in targets:
        if f"the check `{check.id}`" in (step.prompt or ""):
            found.append(
                Proposal(
                    NOTE,
                    check.id,
                    f"`{check.id}` {summary}; step {step.id} already warns about it",
                    evidence=evidence,
                )
            )
            continue
        current = step.prompt or step.description or ""
        planned = "\n\n".join([current, *additions.get(step.id, []), addition]).strip()
        if len(planned) > MAX_PROMPT:
            found.append(
                Proposal(
                    NOTE,
                    check.id,
                    f"`{check.id}` {summary}; the prompt of step {step.id} has no room left",
                    evidence=evidence,
                )
            )
            continue
        additions.setdefault(step.id, []).append(addition)
        found.append(
            Proposal(
                CHANGE,
                check.id,
                f"warn step {step.id} about `{check.id}`: it {summary}",
                step=step.id,
                addition=addition,
                evidence=evidence,
            )
        )
    return found


def _how(check_id: str, failed: list[RunRecord]) -> str:
    lines = Counter(r.first_failures[check_id] for r in failed if r.first_failures.get(check_id))
    if not lines:
        return ""
    line, count = lines.most_common(1)[0]
    line = line.strip().replace("`", "'")[:200]
    return f", most often with: {line}" if count > 1 else f", for example with: {line}"


def _ordered(wf: WorkflowDefinition) -> list[WorkflowStep]:
    by_id = {s.id: s for s in wf.steps}
    return [by_id[i] for i in wf.topological_order()]


def _runtime_before(wf: WorkflowDefinition, check: WorkflowStep) -> list[WorkflowStep]:
    """The nearest runtime steps the check depends on (directly or through other steps)."""
    by_id = {s.id: s for s in wf.steps}
    found: list[WorkflowStep] = []
    seen: set[str] = set()
    todo = list(check.depends_on)
    while todo:
        step = by_id[todo.pop(0)]
        if step.id in seen:
            continue
        seen.add(step.id)
        if step.type == StepType.RUNTIME_EXECUTION:
            found.append(step)
        else:
            todo += step.depends_on
    return sorted(found, key=lambda s: wf.topological_order().index(s.id))


def _apply(
    base: WorkflowVersionRecord, additions: dict[str, list[str]], version: int
) -> dict[str, Any]:
    definition = copy.deepcopy(base.definition)
    definition["version"] = version
    for step in definition["steps"]:
        extra = additions.get(step["id"])
        if extra:
            current = step.get("prompt") or step.get("description") or ""
            step["prompt"] = "\n\n".join([current, *extra]).strip()
    parse_workflow(definition, f"{base.workflow_id} v{version} (proposed)")
    return definition


def _same_as(definition: dict[str, Any], versions: list[WorkflowVersionRecord]) -> int | None:
    plain = {k: v for k, v in definition.items() if k != "version"}
    for record in versions:
        if {k: v for k, v in record.definition.items() if k != "version"} == plain:
            return record.version
    return None
