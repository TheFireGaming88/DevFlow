"""What a phone does with the rest of DevFlow: send a message, see the pictures of a task."""

from __future__ import annotations

from pathlib import Path

from devflow.app_context import AppContext
from devflow.chat.service import LiveTurn, QueuedTurn
from devflow.errors import NotFoundError
from devflow.media import results
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI
from devflow.web.turns import Turns

MAX_PICTURE = 1024 * 1024  # the most a picture sent to a phone may have


def send(
    turns: Turns,
    conversation_id: str,
    text: str,
    *,
    model: str | None,
    permission_mode: str | None,
    live: bool,
    effort: str | None = None,
    limit_windows: int | None = None,
) -> tuple[str, str]:
    """The task that got the message, and "started", "queued" or "live"."""
    turn = turns.send(
        conversation_id,
        text,
        live=live,
        runtime=CLAUDE_CLI,
        model=model,
        permission_mode=permission_mode,
        effort=effort,
        limit_windows=limit_windows,
    )
    if isinstance(turn, LiveTurn):
        return turn.task.id, "live"
    return turn.task.id, "queued" if isinstance(turn, QueuedTurn) else "started"


# The phone gives back only an image's id, so that carries its task too.


def _made(ctx: AppContext, task_id: str) -> list[results.Made]:
    """The pictures the task made. Videos and sounds are too heavy for this way."""
    task = ctx.tasks.get(task_id)
    with ctx.db.read() as conn:
        found = results.of_task(conn, task, ctx.runner.work_folder(task))
    return [f for f in found if f.kind == "picture" and f.size <= MAX_PICTURE]


def image_ids(ctx: AppContext, task_id: str) -> list[str]:
    captured = [f"{task_id}/{image.id}" for image in ctx.images.for_task(task_id)]
    return [*captured, *(f"{task_id}/{file.id}" for file in _made(ctx, task_id))]


def image(ctx: AppContext, image_id: str) -> tuple[str, Path]:
    """The media type and the file of an image Claude captured."""
    task_id, _, wanted = image_id.partition("/")
    for found in ctx.images.for_task(task_id):
        if found.id == wanted:
            return found.media_type, ctx.images.path_of(found)
    for file in _made(ctx, task_id):
        if file.id == wanted:
            return file.media_type, file.path
    raise NotFoundError(f"image {image_id} not found")
