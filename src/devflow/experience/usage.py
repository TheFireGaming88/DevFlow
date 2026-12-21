"""In which tasks each validated lesson was put into the context, and how they ended
(spec CTX-009, in part).

The context a task was given is already recorded: ``context.built`` events (chat
turns) and the output of a workflow's context step both carry the context
sections with the ids of what each holds. This reads the ``validated_knowledge``
section of each (only when it was not left out for the budget) and counts, per
lesson, the tasks it reached and their outcomes. That shows where a lesson was
present, not that it helped: whether the runtime used it is not recorded.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from devflow.domain.enums import KnowledgeStatus, TaskState
from devflow.errors import NotFoundError
from devflow.storage.db import Database
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import outcomes as outcomes_repo

SECTION = "validated_knowledge"
CONTEXT_EVENT = "context.built"
MAX_TASKS = 1000


@dataclass
class LessonUse:
    record_id: str
    statement: str
    scope: str
    status: str
    tasks: int = 0
    completed: int = 0
    failed: int = 0
    validation: dict[str, int] = field(default_factory=dict)
    task_ids: list[str] = field(default_factory=list)  # newest first

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def line(self) -> str:
        text = self.statement if len(self.statement) <= 80 else self.statement[:77] + "..."
        head = f"{self.record_id} ({self.scope}, {self.status}): {text}"
        if not self.tasks:
            return f"{head}\n  not in any task's context yet"
        detail = f"in the context of {self.tasks} task(s): {self.completed} completed, "
        detail += f"{self.failed} failed"
        if self.validation:
            detail += "; validation " + ", ".join(
                f"{k} {v}" for k, v in sorted(self.validation.items())
            )
        return f"{head}\n  {detail}"


def lesson_usage(
    db: Database, *, project_id: str | None = None, limit: int = MAX_TASKS
) -> list[LessonUse]:
    """Every validated lesson (of the project and global ones, if a project is given)
    with the tasks whose context held it, most used first."""
    with db.read() as conn:
        records = experience_repo.list_records(conn, status=KnowledgeStatus.VALIDATED, limit=10_000)
        if project_id is not None:
            records = [r for r in records if r.project_id in (None, project_id)]
        uses = {r.id: LessonUse(r.id, r.statement, r.scope.value, r.status.value) for r in records}
        for task_id, state, ids in _contexts(conn, project_id, limit):
            outcome = outcomes_repo.get(conn, task_id)
            for record_id in ids:
                use = uses.get(record_id)
                if use is None:
                    try:  # a lesson invalidated since: still worth showing
                        r = experience_repo.get(conn, record_id)
                    except NotFoundError:
                        continue
                    use = uses[record_id] = LessonUse(
                        r.id, r.statement, r.scope.value, r.status.value
                    )
                use.tasks += 1
                use.task_ids.append(task_id)
                use.completed += state == TaskState.COMPLETED.value
                use.failed += state == TaskState.FAILED.value
                if outcome is not None:
                    key = outcome.validation.status.value
                    use.validation[key] = use.validation.get(key, 0) + 1
    return sorted(uses.values(), key=lambda u: (-u.tasks, u.record_id))


def _contexts(conn: Any, project_id: str | None, limit: int) -> list[tuple[str, str, set[str]]]:
    """(task id, state, lesson ids in its context) for the newest tasks with a context."""
    where = " AND t.project_id = ?" if project_id is not None else ""
    params: list[Any] = [CONTEXT_EVENT, *([project_id] if project_id is not None else [])]
    rows = conn.execute(
        "SELECT t.id, t.state, t.created_at, e.payload_json AS stats FROM events e"
        " JOIN tasks t ON t.id = e.task_id WHERE e.kind = ?" + where,
        params,
    ).fetchall()
    rows += conn.execute(
        "SELECT t.id, t.state, t.created_at, s.output_json AS stats FROM task_steps s"
        " JOIN tasks t ON t.id = s.task_id WHERE s.output_json LIKE '%validated_knowledge%'"
        + where,
        params[1:],
    ).fetchall()
    found: dict[str, tuple[str, str, set[str]]] = {}
    for row in rows:
        try:
            stats = json.loads(row["stats"] or "{}")
        except ValueError:
            continue
        ids = {
            str(item)
            for section in stats.get("sections") or []
            if section.get("name") == SECTION and section.get("chars")
            for item in section.get("items") or []
        }
        entry = found.setdefault(row["id"], (row["created_at"], row["state"], set()))
        entry[2].update(ids)
    newest = sorted(found.items(), key=lambda kv: kv[1][0], reverse=True)[: max(1, limit)]
    return [(task_id, state, ids) for task_id, (_, state, ids) in newest if ids]
