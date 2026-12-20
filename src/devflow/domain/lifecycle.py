"""State machines for tasks and execution sessions (spec ORC-002, CONV-002).

The transition tables are the single authority on which state changes are legal.
Services call :func:`check_task_transition` before persisting a change.
"""

from __future__ import annotations

from devflow.domain.enums import SessionState, TaskState
from devflow.errors import InvalidTransitionError

_T = TaskState

TASK_TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    _T.RECEIVED: frozenset({_T.INTERPRETING, _T.PLANNING, _T.CANCELLED, _T.FAILED}),
    _T.INTERPRETING: frozenset(
        {_T.RESEARCHING, _T.PLANNING, _T.AWAITING_APPROVAL, _T.CANCELLED, _T.FAILED}
    ),
    _T.RESEARCHING: frozenset({_T.PLANNING, _T.CANCELLED, _T.FAILED}),
    # planning -> researching: the brief names questions documentation can answer.
    # planning -> interpreting: a plan review asked for changes, so the brief is revised.
    _T.PLANNING: frozenset(
        {
            _T.INTERPRETING,
            _T.RESEARCHING,
            _T.AWAITING_APPROVAL,
            _T.EXECUTING,
            _T.CANCELLED,
            _T.FAILED,
        }
    ),
    _T.AWAITING_APPROVAL: frozenset({_T.PLANNING, _T.EXECUTING, _T.CANCELLED, _T.FAILED}),
    _T.EXECUTING: frozenset({_T.VALIDATING, _T.AWAITING_APPROVAL, _T.CANCELLED, _T.FAILED}),
    # validating -> executing is a bounded refinement cycle (spec 8.2).
    _T.VALIDATING: frozenset({_T.COMPLETED, _T.EXECUTING, _T.CANCELLED, _T.FAILED}),
    _T.COMPLETED: frozenset(),
    _T.FAILED: frozenset(),
    _T.CANCELLED: frozenset(),
}

TERMINAL_TASK_STATES = frozenset(s for s, nxt in TASK_TRANSITIONS.items() if not nxt)

_S = SessionState

SESSION_TRANSITIONS: dict[SessionState, frozenset[SessionState]] = {
    _S.CREATED: frozenset({_S.RUNNING, _S.FAILED, _S.CANCELLED}),
    _S.RUNNING: frozenset({_S.COMPLETED, _S.FAILED, _S.CANCELLED}),
    _S.COMPLETED: frozenset(),
    _S.FAILED: frozenset(),
    _S.CANCELLED: frozenset(),
}

TERMINAL_SESSION_STATES = frozenset(s for s, nxt in SESSION_TRANSITIONS.items() if not nxt)


def is_terminal(state: TaskState) -> bool:
    return state in TERMINAL_TASK_STATES


def can_transition(current: TaskState, new: TaskState) -> bool:
    return new in TASK_TRANSITIONS[current]


def check_task_transition(current: TaskState, new: TaskState) -> None:
    if not can_transition(current, new):
        allowed = ", ".join(sorted(s.value for s in TASK_TRANSITIONS[current])) or "none"
        raise InvalidTransitionError(
            f"task cannot move from {current.value} to {new.value} (allowed: {allowed})"
        )


def check_session_transition(current: SessionState, new: SessionState) -> None:
    if new not in SESSION_TRANSITIONS[current]:
        raise InvalidTransitionError(
            f"execution session cannot move from {current.value} to {new.value}"
        )
