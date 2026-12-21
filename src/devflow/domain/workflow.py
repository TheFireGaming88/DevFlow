"""Versioned, machine-readable workflow definitions (spec 5.5 WFE-003, section 13).

A workflow is data: steps with types, dependencies, conditions, retry limits,
checkpoints, and failure handling. This module validates definitions; execution is
the orchestrator's job. Validation guarantees:

* step ids are unique slugs;
* every dependency exists and the dependency graph is acyclic;
* a condition only refers to a step that is a (transitive) dependency;
* retry and budget values are bounded.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from devflow.errors import ValidationError as DevFlowValidationError

SCHEMA_VERSION = 1

_SLUG = r"^[a-z][a-z0-9_]*$"
_DOTTED = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$"


class StepType(StrEnum):
    RESEARCH = "research"
    CAPABILITY_DISCOVERY = "capability_discovery"
    CONTEXT = "context"
    TOOL = "tool"
    MODEL = "model"
    MODEL_AND_TOOL = "model_and_tool"
    RUNTIME_EXECUTION = "runtime_execution"
    DETERMINISTIC_VALIDATION = "deterministic_validation"
    MULTIMODAL_EVALUATION = "multimodal_evaluation"
    CONDITIONAL_REFINEMENT = "conditional_refinement"
    HUMAN_APPROVAL = "human_approval"
    LEARNING = "learning"
    CLEANUP = "cleanup"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WorkflowInput(_Model):
    name: str = Field(pattern=_SLUG)
    required: bool = True
    description: str = ""


class RetryPolicy(_Model):
    max_attempts: int = Field(default=1, ge=1, le=10)
    backoff_seconds: float = Field(default=0.0, ge=0.0, le=3600.0)


class StepCondition(_Model):
    """Run the step only when another step ended in one of ``status``.

    ``step`` names one step; ``steps`` names several, and the condition holds when
    any of them ended in one of ``status`` (for example a fix after any failed check).
    """

    step: str | None = Field(default=None, pattern=_SLUG)
    steps: list[str] = Field(default_factory=list, max_length=20)
    status: list[Literal["completed", "failed", "skipped"]] = Field(min_length=1)

    @model_validator(mode="after")
    def _one_form(self) -> StepCondition:
        if (self.step is None) == (not self.steps):
            raise ValueError("a condition names either step or steps")
        for s in self.steps:
            if not re.match(_SLUG, s):
                raise ValueError(f"condition step {s!r} is not a valid step id")
        return self

    @property
    def targets(self) -> list[str]:
        return [self.step] if self.step is not None else list(self.steps)


class Escalation(_Model):
    """A conditional_refinement's change of strategy (ORC-009): when a round leaves the
    same checks failing with the same output, the next round runs with this model
    and/or effort in the same session; if that also changes nothing, it stops."""

    model: str | None = Field(default=None, min_length=1, max_length=100)
    effort: str | None = Field(default=None, min_length=1, max_length=20)

    @model_validator(mode="after")
    def _something(self) -> Escalation:
        if self.model is None and self.effort is None:
            raise ValueError("an escalation names a model, an effort, or both")
        return self


class WorkflowStep(_Model):
    id: str = Field(pattern=_SLUG)
    type: StepType
    description: str = ""
    required: bool = True
    depends_on: list[str] = Field(default_factory=list)
    integration: str | None = None
    condition: StepCondition | None = None
    retry: RetryPolicy = Field(default_factory=RetryPolicy)
    checkpoint: bool = True
    on_failure: Literal["fail_task", "continue"] = "fail_task"
    success_criteria: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    # runtime_execution / conditional_refinement: instructions for this step;
    # human_approval: the question shown to the user.
    prompt: str | None = Field(default=None, max_length=20_000)
    # deterministic_validation: the program and arguments DevFlow runs itself, in the
    # project folder, without a shell. Exit code 0 passes. "{tmp}" in an argument is
    # replaced by a temporary folder made for that run and removed after it.
    command: list[str] | None = Field(default=None, min_length=1, max_length=100)
    timeout_seconds: int = Field(default=600, ge=1, le=24 * 3600)
    # conditional_refinement: the model/effort for one more round when a round
    # changed nothing in the failure (ORC-009).
    escalate: Escalation | None = None
    # conditional_refinement: "task_files" lets a fix change only the files the task
    # changed before the fix rounds; "any" lets it change others. None: DevFlow's
    # [planning] fix_scope setting decides. Checked in git work trees only.
    fix_scope: Literal["task_files", "any"] | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> WorkflowStep:
        if self.command is not None and self.type != StepType.DETERMINISTIC_VALIDATION:
            raise ValueError(f"step {self.id!r}: only deterministic_validation steps run a command")
        if self.escalate is not None and self.type != StepType.CONDITIONAL_REFINEMENT:
            raise ValueError(f"step {self.id!r}: only conditional_refinement steps escalate")
        if self.fix_scope is not None and self.type != StepType.CONDITIONAL_REFINEMENT:
            raise ValueError(f"step {self.id!r}: only conditional_refinement steps have fix_scope")
        if self.command is not None and not all(a.strip() for a in self.command[:1]):
            raise ValueError(f"step {self.id!r}: the command needs a program name")
        return self


class WorkflowBudgets(_Model):
    max_refinement_cycles: int = Field(default=3, ge=0, le=20)
    max_runtime_calls: int | None = Field(default=None, ge=1, le=1000)
    max_duration_seconds: int | None = Field(default=None, ge=1, le=7 * 24 * 3600)
    require_approval_for_external_install: bool = True


class WorkflowDefinition(_Model):
    schema_version: int = SCHEMA_VERSION
    id: str = Field(pattern=_DOTTED, max_length=128)
    version: int = Field(ge=1)
    domain: str = Field(pattern=_SLUG)
    description: str = ""
    inputs: list[WorkflowInput] = Field(default_factory=list)
    steps: list[WorkflowStep] = Field(min_length=1)
    acceptance: list[str] = Field(default_factory=list)
    budgets: WorkflowBudgets = Field(default_factory=WorkflowBudgets)

    @model_validator(mode="after")
    def _check_graph(self) -> WorkflowDefinition:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version {self.schema_version}")
        ids = [s.id for s in self.steps]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate step ids: {', '.join(dupes)}")
        known = set(ids)
        for step in self.steps:
            missing = [d for d in step.depends_on if d not in known]
            if missing:
                raise ValueError(f"step {step.id!r} depends on unknown steps: {missing}")
            if step.id in step.depends_on:
                raise ValueError(f"step {step.id!r} depends on itself")
        self.topological_order()  # raises on cycles
        ancestors = self._ancestors()
        for step in self.steps:
            for target in step.condition.targets if step.condition else []:
                if target not in ancestors[step.id]:
                    raise ValueError(
                        f"step {step.id!r} has a condition on {target!r}, "
                        "which is not one of its dependencies"
                    )
        input_names = [i.name for i in self.inputs]
        if len(input_names) != len(set(input_names)):
            raise ValueError("duplicate input names")
        return self

    def step(self, step_id: str) -> WorkflowStep:
        for step in self.steps:
            if step.id == step_id:
                return step
        raise KeyError(step_id)

    def topological_order(self) -> list[str]:
        """Return step ids in dependency order, keeping declaration order for ties."""
        remaining = {s.id: set(s.depends_on) for s in self.steps}
        order: list[str] = []
        declared = [s.id for s in self.steps]
        while remaining:
            ready = [sid for sid in declared if sid in remaining and not remaining[sid]]
            if not ready:
                cycle = ", ".join(sorted(remaining))
                raise ValueError(f"dependency cycle among steps: {cycle}")
            for sid in ready:
                order.append(sid)
                del remaining[sid]
            for deps in remaining.values():
                deps.difference_update(ready)
        return order

    def _ancestors(self) -> dict[str, set[str]]:
        by_id = {s.id: s for s in self.steps}
        cache: dict[str, set[str]] = {}

        def visit(sid: str) -> set[str]:
            if sid not in cache:
                result: set[str] = set()
                for dep in by_id[sid].depends_on:
                    result.add(dep)
                    result |= visit(dep)
                cache[sid] = result
            return cache[sid]

        for sid in by_id:
            visit(sid)
        return cache


def parse_workflow(data: Any, source: str = "<data>") -> WorkflowDefinition:
    try:
        return WorkflowDefinition.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'workflow'}: {err['msg']}"
            for err in exc.errors()
        )
        raise DevFlowValidationError(f"{source}: invalid workflow: {problems}") from exc


def load_workflow_file(path: Path) -> WorkflowDefinition:
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise DevFlowValidationError(f"{path}: cannot parse: {exc}") from exc
    return parse_workflow(data, str(path))


def workflow_json_schema() -> dict[str, Any]:
    schema = WorkflowDefinition.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "DevFlow workflow definition"
    return schema
