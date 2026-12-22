"""What the phone link uses of parts that are written at the same time as it: sending
into a running task, the permission mode of a message, and the images Claude captured.

Only here, so that the final calls are one small change after the merge.
"""

from __future__ import annotations

from pathlib import Path

from devflow.app_context import AppContext
from devflow.chat.service import PreparedTurn, QueuedTurn
from devflow.errors import NotFoundError
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI
from devflow.web.turns import Turns


def send(
    turns: Turns,
    conversation_id: str,
    text: str,
    *,
    model: str | None,
    permission_mode: str | None,
    live: bool,
) -> tuple[str, str]:
    """The task that got the message, and "started", "queued" or "live"."""
    # after merge: pass permission_mode=permission_mode and live=live to turns.send
    turn = turns.send(conversation_id, text, runtime=CLAUDE_CLI, model=model)
    # after merge: if isinstance(turn, LiveTurn): return turn.task.id, "live"
    assert isinstance(turn, PreparedTurn | QueuedTurn)
    return turn.task.id, "queued" if isinstance(turn, QueuedTurn) else "started"


# The phone gives back only an image's id, so that carries its task too.


def image_ids(ctx: AppContext, task_id: str) -> list[str]:
    # after merge: return [f"{task_id}/{image.id}" for image in ctx.images.for_task(task_id)]
    return []


def image(ctx: AppContext, image_id: str) -> tuple[str, Path]:
    """The media type and the file of an image Claude captured."""
    # after merge, instead of nothing:
    # task_id, _, wanted = image_id.partition("/")
    # for found in ctx.images.for_task(task_id):
    #     if found.id == wanted:
    #         return found.media_type, ctx.images.path_of(found)
    raise NotFoundError(f"image {image_id} not found")
