import itertools

import pytest

from devflow.domain.enums import SessionState, TaskState
from devflow.domain.lifecycle import (
    TASK_TRANSITIONS,
    TERMINAL_TASK_STATES,
    can_transition,
    check_session_transition,
    check_task_transition,
)
from devflow.errors import InvalidTransitionError

EXPECTED_ALLOWED = {
    ("received", "interpreting"),
    ("received", "planning"),
    ("received", "cancelled"),
    ("received", "failed"),
    ("interpreting", "researching"),
    ("interpreting", "planning"),
    ("interpreting", "awaiting_approval"),
    ("interpreting", "cancelled"),
    ("interpreting", "failed"),
    ("researching", "planning"),
    ("researching", "cancelled"),
    ("researching", "failed"),
    ("planning", "interpreting"),
    ("planning", "researching"),
    ("planning", "awaiting_approval"),
    ("planning", "executing"),
    ("planning", "cancelled"),
    ("planning", "failed"),
    ("awaiting_approval", "planning"),
    ("awaiting_approval", "executing"),
    ("awaiting_approval", "cancelled"),
    ("awaiting_approval", "failed"),
    ("executing", "validating"),
    ("executing", "awaiting_approval"),
    ("executing", "cancelled"),
    ("executing", "failed"),
    ("validating", "completed"),
    ("validating", "executing"),
    ("validating", "cancelled"),
    ("validating", "failed"),
}


def test_spec_states_present() -> None:
    assert {s.value for s in TaskState} == {
        "received",
        "interpreting",
        "researching",
        "planning",
        "awaiting_approval",
        "executing",
        "validating",
        "completed",
        "failed",
        "cancelled",
    }
    assert set(TASK_TRANSITIONS) == set(TaskState)


@pytest.mark.parametrize("current,new", list(itertools.product(TaskState, TaskState)))
def test_every_pair(current: TaskState, new: TaskState) -> None:
    allowed = (current.value, new.value) in EXPECTED_ALLOWED
    assert can_transition(current, new) is allowed
    if allowed:
        check_task_transition(current, new)
    else:
        with pytest.raises(InvalidTransitionError):
            check_task_transition(current, new)


def test_terminal_states() -> None:
    assert {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED} == TERMINAL_TASK_STATES


def test_session_transitions() -> None:
    check_session_transition(SessionState.CREATED, SessionState.RUNNING)
    check_session_transition(SessionState.RUNNING, SessionState.COMPLETED)
    with pytest.raises(InvalidTransitionError):
        check_session_transition(SessionState.COMPLETED, SessionState.RUNNING)
