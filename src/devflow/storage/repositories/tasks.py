from __future__ import annotations

import sqlite3

from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.domain.enums import StepState, TaskState
from devflow.domain.models import Task, TaskBrief, TaskStep
from devflow.errors import NotFoundError
from devflow.storage.db import dumps, loads


def _task(row: sqlite3.Row) -> Task:
    data = dict(row)
    brief = loads(data.pop("brief_json"))
    error = loads(data.pop("error_json"))
    return Task(**data, brief=TaskBrief(**brief) if brief else None, error=error)


def insert(
    conn: sqlite3.Connection,
    *,
    title: str,
    request_text: str,
    project_id: str | None = None,
    conversation_id: str | None = None,
    parent_task_id: str | None = None,
    runtime: str | None = None,
    requested_model: str | None = None,
    requested_effort: str | None = None,
) -> Task:
    now = utcnow_iso()
    task = Task(
        id=new_id("task"),
        project_id=project_id,
        conversation_id=conversation_id,
        parent_task_id=parent_task_id,
        title=title,
        request_text=request_text,
        state=TaskState.RECEIVED,
        runtime=runtime,
        requested_model=requested_model,
        requested_effort=requested_effort,
        created_at=now,
        updated_at=now,
    )
    conn.execute(
        "INSERT INTO tasks(id, project_id, conversation_id, parent_task_id, title, request_text,"
        " state, runtime, requested_model, requested_effort, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            task.id,
            task.project_id,
            task.conversation_id,
            task.parent_task_id,
            task.title,
            task.request_text,
            task.state.value,
            task.runtime,
            task.requested_model,
            task.requested_effort,
            task.created_at,
            task.updated_at,
        ),
    )
    return task


def get(conn: sqlite3.Connection, task_id: str) -> Task:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"task {task_id} not found")
    return _task(row)


def list_tasks(
    conn: sqlite3.Connection,
    *,
    project_id: str | None = None,
    conversation_id: str | None = None,
    states: list[TaskState] | None = None,
    limit: int = 50,
) -> list[Task]:
    sql = "SELECT * FROM tasks WHERE 1=1"
    params: list[object] = []
    if project_id:
        sql += " AND project_id = ?"
        params.append(project_id)
    if conversation_id:
        sql += " AND conversation_id = ?"
        params.append(conversation_id)
    if states:
        sql += f" AND state IN ({','.join('?' for _ in states)})"
        params.extend(s.value for s in states)
    sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
    params.append(limit)
    return [_task(r) for r in conn.execute(sql, params)]


def set_state(
    conn: sqlite3.Connection,
    task_id: str,
    state: TaskState,
    *,
    error: dict[str, object] | None = None,
    completed: bool = False,
) -> None:
    now = utcnow_iso()
    conn.execute(
        "UPDATE tasks SET state = ?, updated_at = ?,"
        " error_json = COALESCE(?, error_json),"
        " completed_at = CASE WHEN ? THEN ? ELSE completed_at END"
        " WHERE id = ?",
        (state.value, now, dumps(error) if error else None, completed, now, task_id),
    )


def set_brief(conn: sqlite3.Connection, task_id: str, brief: TaskBrief) -> None:
    conn.execute(
        "UPDATE tasks SET brief_json = ?, updated_at = ? WHERE id = ?",
        (dumps(brief.model_dump()), utcnow_iso(), task_id),
    )


def set_runtime(
    conn: sqlite3.Connection,
    task_id: str,
    runtime: str | None,
    model: str | None,
    effort: str | None,
) -> None:
    conn.execute(
        "UPDATE tasks SET runtime = ?, requested_model = ?, requested_effort = ?, updated_at = ?"
        " WHERE id = ?",
        (runtime, model, effort, utcnow_iso(), task_id),
    )


# --- steps (checkpoints) -------------------------------------------------------


def _step(row: sqlite3.Row) -> TaskStep:
    data = dict(row)
    return TaskStep(
        **{k: v for k, v in data.items() if k not in {"output_json", "error_json"}},
        output=loads(data["output_json"]),
        error=loads(data["error_json"]),
    )


def get_steps(conn: sqlite3.Connection, task_id: str) -> list[TaskStep]:
    rows = conn.execute(
        "SELECT * FROM task_steps WHERE task_id = ? ORDER BY COALESCE(started_at, ''), rowid",
        (task_id,),
    )
    return [_step(r) for r in rows]


def get_step(conn: sqlite3.Connection, task_id: str, step_key: str) -> TaskStep | None:
    row = conn.execute(
        "SELECT * FROM task_steps WHERE task_id = ? AND step_key = ?", (task_id, step_key)
    ).fetchone()
    return _step(row) if row else None


def start_step(conn: sqlite3.Connection, task_id: str, step_key: str, step_type: str) -> TaskStep:
    existing = get_step(conn, task_id, step_key)
    now = utcnow_iso()
    if existing is None:
        conn.execute(
            "INSERT INTO task_steps(id, task_id, step_key, step_type, state, attempt, started_at)"
            " VALUES (?,?,?,?,?,1,?)",
            (new_id("step"), task_id, step_key, step_type, StepState.RUNNING.value, now),
        )
    else:
        conn.execute(
            "UPDATE task_steps SET state = ?, attempt = attempt + 1, started_at = ?,"
            " finished_at = NULL, error_json = NULL WHERE id = ?",
            (StepState.RUNNING.value, now, existing.id),
        )
    step = get_step(conn, task_id, step_key)
    assert step is not None
    return step


def finish_step(
    conn: sqlite3.Connection,
    task_id: str,
    step_key: str,
    state: StepState,
    *,
    output: dict[str, object] | None = None,
    error: dict[str, object] | None = None,
) -> None:
    conn.execute(
        "UPDATE task_steps SET state = ?, output_json = ?, error_json = ?, finished_at = ?"
        " WHERE task_id = ? AND step_key = ?",
        (
            state.value,
            dumps(output) if output is not None else None,
            dumps(error) if error is not None else None,
            utcnow_iso(),
            task_id,
            step_key,
        ),
    )


# --- execution lease ------------------------------------------------------------


def acquire_lease(conn: sqlite3.Connection, task_id: str, owner: str, expires_at: str) -> bool:
    """Take the lease if it is free, expired, or already ours. Returns success."""
    cursor = conn.execute(
        "UPDATE tasks SET lease_owner = ?, lease_expires_at = ?"
        " WHERE id = ? AND (lease_owner IS NULL OR lease_owner = ? OR lease_expires_at < ?)",
        (owner, expires_at, task_id, owner, utcnow_iso()),
    )
    return cursor.rowcount == 1


def renew_lease(conn: sqlite3.Connection, task_id: str, owner: str, expires_at: str) -> bool:
    cursor = conn.execute(
        "UPDATE tasks SET lease_expires_at = ? WHERE id = ? AND lease_owner = ?",
        (expires_at, task_id, owner),
    )
    return cursor.rowcount == 1


def release_lease(conn: sqlite3.Connection, task_id: str, owner: str) -> None:
    conn.execute(
        "UPDATE tasks SET lease_owner = NULL, lease_expires_at = NULL,"
        " slot_workspace = NULL, slot_at = NULL WHERE id = ? AND lease_owner = ?",
        (task_id, owner),
    )


def free_lease(conn: sqlite3.Connection, task_id: str) -> None:
    """Take the lease from whoever holds it: a run that was given up renews it no more."""
    conn.execute(
        "UPDATE tasks SET lease_owner = NULL, lease_expires_at = NULL,"
        " slot_workspace = NULL, slot_at = NULL WHERE id = ?",
        (task_id,),
    )


def running_slots(conn: sqlite3.Connection, now: str) -> list[tuple[str, str | None]]:
    """(task id, work tree) of the tasks that hold a run slot and a live lease."""
    rows = conn.execute(
        "SELECT id, slot_workspace FROM tasks WHERE slot_at IS NOT NULL"
        " AND lease_owner IS NOT NULL AND lease_expires_at >= ? ORDER BY slot_at",
        (now,),
    ).fetchall()
    return [(r["id"], r["slot_workspace"]) for r in rows]


def slot_rows(conn: sqlite3.Connection, now: str) -> list[sqlite3.Row]:
    """Tasks with a live lease: those running (slot_at set) and those holding the
    lease without a slot (waiting for one, or in a read-only call)."""
    return conn.execute(
        "SELECT id, title, slot_workspace, slot_at FROM tasks"
        " WHERE lease_owner IS NOT NULL AND lease_expires_at >= ? ORDER BY slot_at, created_at",
        (now,),
    ).fetchall()


def take_slot(
    conn: sqlite3.Connection, task_id: str, owner: str, workspace: str | None, now: str
) -> bool:
    cursor = conn.execute(
        "UPDATE tasks SET slot_workspace = ?, slot_at = ? WHERE id = ? AND lease_owner = ?",
        (workspace, now, task_id, owner),
    )
    return cursor.rowcount == 1


def list_unleased_active(
    conn: sqlite3.Connection, active: list[TaskState], *, crashed_only: bool = False
) -> list[Task]:
    """Active tasks nobody runs. ``crashed_only``: only those whose lease ran out, which is
    how a runner that died leaves them; one that is between two calls has none."""
    none = "" if crashed_only else "lease_expires_at IS NULL OR "
    rows = conn.execute(
        f"SELECT * FROM tasks WHERE state IN ({','.join('?' for _ in active)})"
        f" AND ({none}lease_expires_at < ?) ORDER BY created_at",
        [*(s.value for s in active), utcnow_iso()],
    )
    return [_task(r) for r in rows]


def never_ran(conn: sqlite3.Connection, conversation_id: str) -> set[str]:
    """Tasks of the conversation that wait to start, or were removed before they did."""
    rows = conn.execute(
        "SELECT id FROM tasks WHERE conversation_id = ? AND (state = ? OR (state = ? AND NOT"
        " EXISTS (SELECT 1 FROM execution_sessions s WHERE s.task_id = tasks.id)))",
        (conversation_id, TaskState.RECEIVED.value, TaskState.CANCELLED.value),
    )
    return {r["id"] for r in rows}


def leased(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """(task id, lease owner) of every task with a lease, live or not."""
    rows = conn.execute("SELECT id, lease_owner FROM tasks WHERE lease_owner IS NOT NULL")
    return [(r["id"], r["lease_owner"]) for r in rows]


def expire_lease(conn: sqlite3.Connection, task_id: str, owner: str, now: str) -> None:
    conn.execute(
        "UPDATE tasks SET lease_expires_at = ? WHERE id = ? AND lease_owner = ?"
        " AND lease_expires_at > ?",
        (now, task_id, owner, now),
    )


def add_dependencies(conn: sqlite3.Connection, task_id: str, depends_on: list[str]) -> None:
    conn.executemany(
        "INSERT OR IGNORE INTO task_dependencies(task_id, depends_on) VALUES (?, ?)",
        [(task_id, other) for other in depends_on],
    )


def dependencies(conn: sqlite3.Connection, task_id: str) -> list[tuple[str, str]]:
    """(task id, state) of the tasks this task runs after, in the order they were named."""
    rows = conn.execute(
        "SELECT t.id, t.state FROM task_dependencies d JOIN tasks t ON t.id = d.depends_on"
        " WHERE d.task_id = ? ORDER BY d.rowid",
        (task_id,),
    ).fetchall()
    return [(r["id"], r["state"]) for r in rows]


def dependents(conn: sqlite3.Connection, task_id: str) -> list[tuple[str, str]]:
    """(task id, state) of the tasks that run after this task, oldest first."""
    rows = conn.execute(
        "SELECT t.id, t.state FROM task_dependencies d JOIN tasks t ON t.id = d.task_id"
        " WHERE d.depends_on = ? ORDER BY t.created_at, t.id",
        (task_id,),
    ).fetchall()
    return [(r["id"], r["state"]) for r in rows]
