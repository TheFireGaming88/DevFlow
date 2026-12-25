"""Web endpoints for the Repertoire page and for what DevFlow learns from the answers."""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from devflow.app_context import AppContext
from devflow.chat.service import LEARNED_EVENT
from devflow.domain.enums import KnowledgeStatus
from devflow.errors import NotFoundError
from devflow.mcp.library_server import SAVED_EVENT
from devflow.repertoire.library import Library
from devflow.repertoire.styles import Style, Styles
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import experience as experience_repo

# A picture somebody made is only ever shown as one, never run in this page's name.
ONLY_SHOWN = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
    "Cache-Control": "no-cache",
}


class RatingIn(BaseModel):
    rating: Literal[-1, 0, 1]
    text: str = Field(default="", max_length=2_000)


def register(app: FastAPI, ctx: AppContext) -> None:
    styles = Styles(ctx.db.path.parent)
    library = Library(ctx.db)
    call = asyncio.to_thread

    def shown(style: Style, own: bool) -> dict[str, Any]:
        base = f"/api/styles/{style.id}/" if own else "/static/styles/"
        out = style.model_dump(exclude={"recipe", "guide"})
        for key in ("picture", "clip", "sound"):
            there = styles.file(style, out[key]) is not None
            out[key] = base + out[key] if there else ""
        return {**out, "own": own}

    @app.get("/api/styles")
    async def list_styles() -> dict[str, Any]:
        def q() -> dict[str, Any]:
            own, notes = styles.own()
            mine = {s.id for s in own}
            return {"styles": [shown(s, s.id in mine) for s in styles.all()], "notes": notes}

        return await call(q)

    @app.get("/api/styles/{style_id}/{name}")
    async def style_file(style_id: str, name: str) -> FileResponse:
        style = await call(styles.get, style_id)
        known = (style.picture, style.clip, style.sound)
        path = styles.file(style, name) if name in known else None
        if path is None:
            raise NotFoundError("this style has no such file")
        return FileResponse(path, headers=ONLY_SHOWN)

    @app.delete("/api/styles/{style_id}")
    async def remove_style(style_id: str) -> dict[str, Any]:
        await call(styles.remove, style_id)
        return {"removed": style_id}

    @app.get("/api/library")
    async def list_library() -> list[dict[str, Any]]:
        return [e.summary() for e in await call(library.search, "", None, limit=1_000)]

    @app.delete("/api/library/{item_id}")
    async def remove_item(item_id: str) -> dict[str, Any]:
        await call(library.remove, item_id)
        return {"removed": item_id}

    @app.post("/api/tasks/{task_id}/rating")
    async def rate(task_id: str, body: RatingIn) -> dict[str, Any]:
        return {"learned": await call(ctx.chat.rate, task_id, body.rating, body.text)}

    @app.post("/api/experience/{record_id}/restore")
    async def restore(record_id: str) -> dict[str, Any]:
        return dict((await call(ctx.experience.restore, record_id)).model_dump(mode="json"))


def learned_in(conn: sqlite3.Connection, task_id: str, said: str) -> list[dict[str, Any]]:
    """The rules taken from a message, or from a rating, that still hold."""
    given = [
        lesson
        for payload in events_repo.payloads(conn, task_id, LEARNED_EVENT)
        if payload.get("from") == said
        for lesson in payload.get("lessons") or []
    ]
    held = {
        r.id
        for r in experience_repo.of_ids(conn, [g["id"] for g in given])
        if r.status == KnowledgeStatus.VALIDATED
    }
    return [g for g in given if g["id"] in held]


def saved_in(conn: sqlite3.Connection, task_id: str) -> list[str]:
    """The titles of what the task kept in the library."""
    kept = events_repo.payloads(conn, task_id, SAVED_EVENT)
    return list(dict.fromkeys(str(p.get("title")) for p in kept))
