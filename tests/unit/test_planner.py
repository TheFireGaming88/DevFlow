"""Plans built from briefs by code: one runtime step per subtask, in dependency order."""

from __future__ import annotations

from devflow.domain.enums import TaskState
from devflow.domain.models import SubtaskBrief, Task, TaskBrief
from devflow.domain.workflow import StepType
from devflow.orchestrator.interpreter import parse_brief
from devflow.orchestrator.planner import (
    MAX_PLAN_STEPS,
    build_plan,
    is_plan,
    plan_id,
    plan_steps_message,
)
from devflow.orchestrator.workflow_runner import execution_issues, execution_order
from tests.integration.test_interpreter import BRIEF


def _task() -> Task:
    return Task(
        id="task_01ABCDEF",
        title="dog",
        request_text="make a dog",
        state=TaskState.PLANNING,
        created_at="2026-12-20T00:00:00Z",
        updated_at="2026-12-20T00:00:00Z",
    )


def test_subtasks_become_runtime_steps_in_the_executor_order() -> None:
    brief, _ = parse_brief(BRIEF, source="test")
    assert brief is not None
    wf, warnings = build_plan(_task(), brief)
    assert wf is not None and warnings == []
    assert wf.id == plan_id("task_01ABCDEF") == "plan.task_01abcdef" and is_plan(wf.id)
    assert wf.domain == "general"  # "3D_Art" is not a slug
    assert [s.id for s in wf.steps] == ["s_s1", "s_s2", "s_s3"]
    assert all(s.type == StepType.RUNTIME_EXECUTION for s in wf.steps)
    assert wf.step("s_s2").depends_on == ["s_s1"]  # s9 was not a subtask
    assert wf.acceptance == brief.acceptance_criteria
    order = execution_order(wf)
    last = wf.step(order[-1])
    assert "This is the last subtask" in (last.prompt or "")
    assert sum("last subtask" in (s.prompt or "") for s in wf.steps) == 1
    assert execution_issues(wf, inputs={}) == []
    message = plan_steps_message(wf)
    assert message.splitlines()[1] == "1. Block out the body"
    assert len(message.splitlines()) == 4


def test_acceptance_criteria_and_odd_keys() -> None:
    brief = TaskBrief(
        summary="x",
        domain="Roblox UI",
        subtasks=[
            SubtaskBrief(key="Step 1", title="Layout", acceptance_criteria=["fits 390 px"]),
            SubtaskBrief(key="2", title="Wire buttons", depends_on=["Step 1"]),
        ],
    )
    wf, _ = build_plan(_task(), brief)
    assert wf is not None
    assert [s.id for s in wf.steps] == ["s_step_1", "s_2"]
    assert wf.domain == "roblox_ui"
    assert wf.step("s_step_1").success_criteria == ["fits 390 px"]
    assert wf.step("s_2").depends_on == ["s_step_1"]


def test_no_plan_for_one_subtask_too_many_or_a_cycle() -> None:
    one = TaskBrief(summary="x", subtasks=[SubtaskBrief(key="a", title="A")])
    assert build_plan(_task(), one) == (
        None,
        ["the brief has fewer than two subtasks, so it runs as one call"],
    )
    many = TaskBrief(
        summary="x",
        subtasks=[SubtaskBrief(key=f"k{i}", title=str(i)) for i in range(MAX_PLAN_STEPS + 1)],
    )
    assert build_plan(_task(), many)[0] is None
    cycle = TaskBrief(
        summary="x",
        subtasks=[
            SubtaskBrief(key="a", title="A", depends_on=["b"]),
            SubtaskBrief(key="b", title="B", depends_on=["a"]),
        ],
    )
    wf, warnings = build_plan(_task(), cycle)
    assert wf is None and "do not form a plan" in warnings[0] and "cycle" in warnings[0]
