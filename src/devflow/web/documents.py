"""The Markdown files of a conversation, to read in the page instead of looking for them.

Only Markdown files (and the pictures they show) can be reached this way, and only inside the
project's folder or the folder the conversation works in, after links and ``..`` are resolved.
A name is checked as text before the disk is asked about it, so that one in an answer cannot
make Windows contact another computer.
"""

from __future__ import annotations

import asyncio
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse

from devflow.app_context import AppContext
from devflow.desktop_help import open_folder
from devflow.domain.lifecycle import is_terminal
from devflow.domain.models import Task
from devflow.errors import DevFlowError, NotFoundError
from devflow.media.files import PICTURES
from devflow.orchestrator.changes import task_changes
from devflow.orchestrator.task_service import TaskService
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import outcomes as outcomes_repo
from devflow.storage.repositories import projects as projects_repo

SUFFIXES = (".md", ".markdown")
MAX_BYTES = 2 * 1024 * 1024
MAX_PICTURE_BYTES = 20 * 1024 * 1024
MAX_NAMES = 40  # asked about at once
MAX_LOOKED_AT = 20_000  # files and folders, when a name comes without its folder
WRITERS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SKIPPED = ("node_modules", "Packages", "__pycache__", "venv")


def folders_of(ctx: AppContext, conversation_id: str) -> list[Path]:
    """The project's folder and the conversation's own one, those that are there."""
    conversation = ctx.chat.get_conversation(conversation_id)
    found = []
    if conversation.project_id:
        with ctx.db.read() as conn:
            root = projects_repo.get(conn, conversation.project_id).root_path
        if root:
            found.append(Path(root))
    if ctx.runner.own_folders:
        found.append(ctx.runner.own_folders / conversation.id)
    return [Path(os.path.abspath(f)) for f in found if f.is_dir()]


def locate(name: str, folders: list[Path], suffixes: tuple[str, ...] = SUFFIXES) -> Path | None:
    """The file that a path or name means, if it is one that may be read."""
    text = name.strip().replace("\\", "/")
    if re.match(r"/[A-Za-z]:/", text):  # as a link writes a Windows path
        text = text[1:]
    if not text or "\0" in text:
        return None
    try:
        allowed = [f.resolve() for f in folders]
        for folder in folders:
            path = Path(os.path.normpath(folder / text))
            if not any(path.is_relative_to(f) for f in (*folders, *allowed)):
                continue
            real = path.resolve()
            if (
                real.suffix.lower() in suffixes
                and any(real.is_relative_to(f) for f in allowed)
                and real.is_file()
            ):
                return real
    except (OSError, ValueError):
        return None
    return None


def search(names: list[str], folders: list[Path]) -> dict[str, Path]:
    """Where files named without their folder are; a name that two files have means none."""
    wanted: dict[str, list[str]] = {}
    for name in names:
        if not re.search(r"[\\/:]", name) and name.lower().endswith(SUFFIXES):
            wanted.setdefault(name.casefold(), []).append(name)
    hits: dict[str, set[str]] = {}
    left = MAX_LOOKED_AT
    for folder in folders if wanted else []:
        for top, inner, files in os.walk(folder):
            inner[:] = [d for d in inner if not d.startswith(".") and d not in SKIPPED]
            for file in files:
                if file.casefold() in wanted:
                    hits.setdefault(file.casefold(), set()).add(os.path.join(top, file))
            left -= len(inner) + len(files)
            if left < 0:
                return {}  # too much to know whether a name is the only one
    found = {}
    for key, paths in hits.items():
        path = locate(min(paths), folders) if len(paths) == 1 else None
        if path:
            found.update(dict.fromkeys(wanted[key], path))
    return found


def _relative(path: Path, folders: list[Path]) -> str:
    for folder in folders:
        if path.is_relative_to(folder.resolve()):
            return path.relative_to(folder.resolve()).as_posix()
    return str(path)


def of_task(ctx: AppContext, task: Task) -> list[dict[str, str]]:
    """The Markdown files the task wrote or changed that are still there, in the order it
    first touched them. ``new`` says that the file was not there before."""
    if task.conversation_id is None:
        return []
    folders = folders_of(ctx, task.conversation_id)
    if not folders:
        return []
    with ctx.db.read() as conn:
        uses = events_repo.payloads(conn, task.id, "runtime.tool_use")
        results = events_repo.payloads(conn, task.id, "runtime.tool_result")
        outcome = outcomes_repo.get(conn, task.id)
    done = {r.get("tool_use_id"): str(r.get("content")) for r in results if not r.get("is_error")}
    found: dict[Path, bool] = {}  # is it new
    for use in uses:
        given = use.get("input") or {}
        name = str(given.get("file_path") or given.get("notebook_path") or "")
        said = done.get(use.get("tool_use_id"))
        if use.get("name") not in WRITERS or said is None:
            continue
        path = locate(name, folders)
        if path:
            found.setdefault(path, said.startswith("File created"))
    # Also what the copies of the folder and the outcome know: files written by a command,
    # and old tasks whose tool calls the retention policy removed.
    changed = _changed(ctx.tasks, task.id) if is_terminal(task.state) else {}
    for name in (*changed, *(outcome.changed_files if outcome else [])):
        path = locate(name, folders)
        if path:
            found.setdefault(path, changed.get(name) == "A")
    return [
        {
            "name": path.name,
            "path": str(path),
            "folder": _relative(path.parent, folders),
            "state": "new" if new else "changed",
        }
        for path, new in found.items()
    ]


@lru_cache(maxsize=256)  # a finished task's copies do not change
def _changed(tasks: TaskService, task_id: str) -> dict[str, str]:
    """Markdown files by their full path, with git's letter for what happened to them."""
    try:
        changes = task_changes(tasks, task_id)
    except (DevFlowError, OSError):  # no copy was made, or it is gone
        return {}
    return {
        os.path.join(changes.repo_root, f.path): f.status
        for f in changes.files
        if f.path.lower().endswith(SUFFIXES)
    }


def register(app: FastAPI, ctx: AppContext) -> None:
    call = asyncio.to_thread

    def find(conversation_id: str, path: str, suffixes: tuple[str, ...] = SUFFIXES) -> Path:
        found = locate(path, folders_of(ctx, conversation_id), suffixes)
        if found is None:
            raise NotFoundError("there is no such file in the folders of this conversation")
        return found

    @app.get("/api/tasks/{task_id}/documents")
    async def task_documents(task_id: str) -> list[dict[str, str]]:
        return await call(lambda: of_task(ctx, ctx.tasks.get(task_id)))

    @app.get("/api/conversations/{conversation_id}/documents")
    async def which_exist(
        conversation_id: str, name: Annotated[list[str] | None, Query()] = None
    ) -> dict[str, str]:
        """Which of the names in an answer are Markdown files that can be read."""

        def q() -> dict[str, str]:
            folders = folders_of(ctx, conversation_id)
            names = (name or [])[:MAX_NAMES]
            found = {n: p for n in names if (p := locate(n, folders))}
            found.update(search([n for n in names if n not in found], folders))
            return {n: str(p) for n, p in found.items()}

        return await call(q)

    @app.get("/api/conversations/{conversation_id}/document")
    async def read_document(
        conversation_id: str, path: str, known: str | None = None
    ) -> dict[str, Any]:
        """The text of a Markdown file; only ``unchanged`` when it is the ``known`` one."""

        def q() -> dict[str, Any]:
            found = find(conversation_id, path)
            info = found.stat()
            version = f"{info.st_mtime_ns}-{info.st_size}"
            if version == known:
                return {"unchanged": True}
            with found.open("rb") as file:
                data = file.read(MAX_BYTES + 1)
            return {
                "name": found.name,
                "path": str(found),
                "relative": _relative(found, folders_of(ctx, conversation_id)),
                "text": data[:MAX_BYTES]
                .decode("utf-8-sig", errors="replace")
                .replace("\r\n", "\n"),
                "truncated": len(data) > MAX_BYTES,
                "version": version,
            }

        return await call(q)

    @app.get("/api/conversations/{conversation_id}/document/picture")
    async def document_picture(conversation_id: str, path: str) -> FileResponse:
        """A picture a Markdown file shows. No SVG: it can carry scripts."""

        def q() -> Path:
            found = find(conversation_id, path, PICTURES)
            if found.stat().st_size > MAX_PICTURE_BYTES:
                raise NotFoundError("the picture is too big to show")
            return found

        return FileResponse(
            await call(q),
            headers={
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Cache-Control": "private, no-cache",
            },
        )

    @app.post("/api/conversations/{conversation_id}/document/folder")
    async def show_document_folder(conversation_id: str, path: str) -> dict[str, str]:
        folder = (await call(find, conversation_id, path)).parent
        await call(open_folder, folder)
        return {"opened": str(folder)}
