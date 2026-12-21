"""Repeated check failures across a project's tasks (EXP-005).

DevFlow runs a project's checks itself and records each run as a ``workflow.step``
event with the command, the exit code and the line that names the failure. When the
same check fails the same way in several tasks of one project, that repetition is
evidence worth a person's attention: it becomes one candidate experience record
(kind ``failure_pattern``) that cites every task, and says in how many of them a
DevFlow fix round corrected it. Like any candidate it reaches later prompts only
after the user validates it.

"The same way" is a normalized key of the failure line: a linter rule id such as
``error[undefined_variable]`` when there is one, else the line with quoted names,
file paths and numbers blanked, so two tasks tripping the same rule in different
files count as one pattern.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

from devflow.storage.db import loads

KIND = "failure_pattern"
MIN_TASKS = 2  # distinct tasks with the same failure before a candidate is proposed
SCAN_TASKS = 200  # the project's most recent tasks searched for earlier occurrences

_RULE = re.compile(r"\berror\[([\w./-]+)\]", re.IGNORECASE)
_QUOTED = re.compile(r"`[^`]*`|'[^']*'|\"[^\"]*\"")
_PATH = re.compile(
    r"(?:[\w.{}~-]*[/\\])+[\w.{}-]+(?::\d+)*"
    r"|\b[\w-]+\.(?:luau|lua|py|pyi|js|jsx|ts|tsx|json|toml|ya?ml|rbxlx?|rbxmx?)(?::\d+)*\b"
)
_NUMBER = re.compile(r"(?<![A-Za-z_])\d+(?:\.\d+)?")  # "30s" too, not "luau5"


def failure_key(line: str | None, exit_code: object) -> str:
    """What two failures of one check must share to count as the same pattern."""
    if not line or not line.strip():
        return f"exit {exit_code}"
    rule = _RULE.search(line)
    if rule:
        return f"error[{rule.group(1).lower()}]"
    text = _QUOTED.sub("'_'", line)
    text = _PATH.sub("<path>", text)
    text = _NUMBER.sub("#", text)
    return " ".join(text.lower().split())[:160]


@dataclass
class Occurrence:
    """One task in which a check failed with a given key."""

    task_id: str
    step: str
    failure: str | None
    exit_code: object
    fixed: bool = False  # a later re-run of the same step in the same task passed


@dataclass
class Pattern:
    command: str
    key: str
    occurrences: list[Occurrence] = field(default_factory=list)

    @property
    def task_ids(self) -> list[str]:
        return [o.task_id for o in self.occurrences]

    @property
    def fixed_count(self) -> int:
        return sum(1 for o in self.occurrences if o.fixed)


def check_failures(
    conn: sqlite3.Connection, project_id: str, *, scan_tasks: int = SCAN_TASKS
) -> dict[tuple[str, str], Pattern]:
    """Every (command, key) failure in the project's recent tasks, first failure per task.

    A task's failure counts once per pattern however many fix rounds it took; it is
    marked fixed when a later run of the same step in that task passed.
    """
    rows = conn.execute(
        "SELECT e.task_id, e.payload_json FROM events e"
        " WHERE e.kind = 'workflow.step' AND e.task_id IN"
        " (SELECT id FROM tasks WHERE project_id = ? ORDER BY created_at DESC LIMIT ?)"
        " AND json_extract(e.payload_json, '$.command') IS NOT NULL ORDER BY e.id",
        (project_id, scan_tasks),
    ).fetchall()
    patterns: dict[tuple[str, str], Pattern] = {}
    open_failure: dict[tuple[str, str], Occurrence] = {}  # (task, step) -> failure awaiting re-run
    for row in rows:
        payload = loads(row["payload_json"]) or {}
        task_id = str(row["task_id"])
        step = str(payload.get("step") or "")
        status = payload.get("status")
        if status == "completed":
            pending = open_failure.pop((task_id, step), None)
            if pending is not None:
                pending.fixed = True
            continue
        if status != "failed":
            continue
        failure = payload.get("failure")
        failure = failure if isinstance(failure, str) else None
        command = str(payload["command"])
        key = failure_key(failure, payload.get("exit_code"))
        pattern = patterns.setdefault((command, key), Pattern(command, key))
        if task_id in pattern.task_ids:
            continue
        occurrence = Occurrence(task_id, step, failure, payload.get("exit_code"))
        pattern.occurrences.append(occurrence)
        open_failure[(task_id, step)] = occurrence
    return patterns


def repeated_in_task(
    conn: sqlite3.Connection,
    project_id: str,
    task_id: str,
    *,
    min_tasks: int = MIN_TASKS,
    scan_tasks: int = SCAN_TASKS,
) -> list[Pattern]:
    """The patterns this task took part in that now span at least ``min_tasks`` tasks."""
    return [
        p
        for p in check_failures(conn, project_id, scan_tasks=scan_tasks).values()
        if task_id in p.task_ids and len(p.occurrences) >= min_tasks
    ]


def pattern_statement(pattern: Pattern, example: str) -> str:
    n = len(pattern.occurrences)
    fixed = pattern.fixed_count
    if fixed == n:
        correction = "A DevFlow fix round corrected it each time."
    elif fixed:
        correction = f"A DevFlow fix round corrected it in {fixed} of them."
    else:
        correction = "No fix round corrected it."
    return (
        f"The check `{pattern.command}` failed the same way in {n} tasks of this project: "
        f"{example}. {correction}"
    )


def evidence_line(occurrence: Occurrence) -> str:
    what = occurrence.failure or f"exit {occurrence.exit_code}"
    fixed = "; a fix round corrected it" if occurrence.fixed else ""
    return f"{occurrence.task_id} ({occurrence.step}): {what}{fixed}"


def confidence_for(pattern: Pattern) -> float:
    """More tasks, stronger evidence (EXP-009); capped below certainty."""
    return round(min(0.9, 0.3 + 0.15 * len(pattern.occurrences)), 2)
