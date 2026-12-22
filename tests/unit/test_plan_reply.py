"""What the chat says after a plan DevFlow made itself: words, not step ids."""

from __future__ import annotations

from devflow.chat.service import render_workflow_reply
from devflow.domain.enums import TaskState
from devflow.domain.models import Task
from devflow.orchestrator.workflow_runner import StepReport, WorkflowSummary

NOW = "2026-12-22T03:00:00.000+00:00"


def _reply(state: TaskState, *steps: StepReport, workflow: str = "plan.task_1 v1") -> str:
    task = Task(
        id="task_1",
        title="t",
        request_text="r",
        state=state,
        error={"message": "no"},
        created_at=NOW,
        updated_at=NOW,
    )
    return render_workflow_reply(
        WorkflowSummary(task=task, workflow=workflow, steps=list(steps), response="All set.")
    )


WORK = StepReport("s_s1", "runtime_execution", "completed", "runtime finished", "Save coins")
CHECK = StepReport("check", "deterministic_validation", "completed", "`lint` passed", "Check")


def test_a_plan_that_worked_shows_only_the_checks() -> None:
    assert _reply(TaskState.COMPLETED, WORK) == "All set."
    assert _reply(TaskState.COMPLETED, WORK, CHECK) == (
        "All set.\n\nSteps:\n- done: Check (`lint` passed)"
    )


def test_a_plan_that_stopped_says_how_far_it_got() -> None:
    failed = StepReport("s_s2", "runtime_execution", "failed", "timed out", "Show the panel")
    text = _reply(TaskState.FAILED, WORK, failed)
    assert "- done: Save coins\n- failed: Show the panel (timed out)" in text


def test_the_users_own_workflow_keeps_its_step_names() -> None:
    text = _reply(TaskState.COMPLETED, WORK, workflow="my.flow v2")
    assert "Workflow my.flow v2:\n- s_s1 completed: runtime finished" in text
