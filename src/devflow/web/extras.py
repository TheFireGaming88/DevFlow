"""Web endpoints for skills, areas, preferences and the first setup."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from devflow import desktop_help
from devflow.app_context import AppContext
from devflow.capabilities.skills import read_skills
from devflow.errors import ValidationError
from devflow.mcp import maya_startup
from devflow.media import icons
from devflow.orchestrator.areas import AREAS
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.claude_update import ClaudeUpdate
from devflow.skills.service import flag_lines
from devflow.storage.repositories import projects as projects_repo


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)


class InspectIn(BaseModel):
    ref: str = Field(min_length=3, max_length=400)


class InstallIn(BaseModel):
    ref: str = Field(min_length=3, max_length=400)
    commit: str = Field(min_length=7, max_length=64)  # what the user looked at
    project: str | None = None
    accept_danger: bool = False


class AnswerIn(BaseModel):
    accept: bool
    every_project: bool = False


class EnabledIn(BaseModel):
    enabled: bool


class UpdateIn(BaseModel):
    commit: str = Field(min_length=7, max_length=64)
    accept_danger: bool = False


class RollbackIn(BaseModel):
    version: int | None = Field(default=None, ge=1)


class PreferencesIn(BaseModel):
    icons: str | None = Field(default=None, max_length=1000)
    theme: Literal["system", "light", "dark"] | None = None
    language: Literal["system", "it", "en"] | None = None


class MayaStartupIn(BaseModel):
    version: str = Field(pattern=r"^20\d\d$")
    enabled: bool


class SetupIn(BaseModel):
    action: Literal["install", "login"]


def register(app: FastAPI, ctx: AppContext) -> None:
    skills = ctx.skills
    updater: ClaudeUpdate = app.state.claude_update
    call = asyncio.to_thread

    # --- areas, preferences, setup -----------------------------------------------------

    @app.get("/api/areas")
    async def list_areas() -> list[dict[str, Any]]:
        return [
            {
                "id": a.id,
                "title": a.title,
                "title_it": a.title_it,
                "about": a.about,
                "limit": a.limit,
            }
            for a in AREAS
        ]

    @app.get("/api/preferences")
    async def get_preferences() -> dict[str, Any]:
        return (await call(desktop_help.load_preferences, ctx.settings.home)).model_dump()

    @app.get("/api/icons")
    async def icon_collection() -> dict[str, Any]:
        """The folders of icons that work may choose from, and how many are in each."""

        def look() -> dict[str, Any]:
            chosen = desktop_help.load_preferences(ctx.settings.home).icons
            found = desktop_help.icon_folders(ctx.settings.home)
            return {
                "chosen": chosen,
                "folders": [{"path": str(f), "icons": len(icons.all_in([f]))} for f in found],
            }

        return await call(look)

    @app.put("/api/preferences")
    async def put_preferences(body: PreferencesIn) -> dict[str, Any]:
        changes = body.model_dump(exclude_none=True)
        if body.icons and not Path(body.icons).is_dir():
            raise ValidationError(f"there is no folder {body.icons}")
        saved = await call(desktop_help.save_preferences, ctx.settings.home, changes)
        return saved.model_dump()

    @app.post("/api/setup/claude")
    async def setup_claude(body: SetupIn) -> dict[str, Any]:
        adapter = ctx.runtimes.get(CLAUDE_CLI)
        exe = adapter.resolve_executable() if isinstance(adapter, ClaudeCliAdapter) else None
        return await call(desktop_help.claude_setup, body.action, executable=exe)

    @app.get("/api/claude/update")
    async def claude_update() -> dict[str, Any]:
        return await call(updater.state)

    @app.post("/api/claude/update")
    async def start_claude_update() -> dict[str, Any]:
        await call(updater.start)
        return await call(updater.state)

    @app.get("/api/setup/maya")
    async def maya_startup_state() -> dict[str, Any]:
        return {"versions": [v.as_dict() for v in await call(maya_startup.versions)]}

    @app.post("/api/setup/maya")
    async def maya_startup_set(body: MayaStartupIn) -> dict[str, Any]:
        found = await call(maya_startup.set_startup, body.version, body.enabled)
        await call(maya_startup.remember, ctx.settings.home, body.version, body.enabled)
        return {"versions": [v.as_dict() for v in found]}

    @app.post("/api/pick-folder")
    async def pick_folder() -> dict[str, Any]:
        return await call(desktop_help.pick_folder)

    # --- skills ---------------------------------------------------------------------------

    @app.get("/api/skills")
    async def list_skills(project: str | None = None) -> dict[str, Any]:
        def q() -> dict[str, Any]:
            own: list[dict[str, Any]] = []
            project_id = None
            if project:
                with ctx.db.read() as conn:
                    found = projects_repo.get(conn, project)
                project_id = found.id
                if found.root_path:
                    read, _ = read_skills(Path(found.root_path))
                    own = [
                        {
                            "name": s.name,
                            "description": s.summary.get("description", ""),
                            "source": s.source,
                        }
                        for s in read
                    ]
            return {
                "installed": [
                    s.as_dict() for s in skills.installed(project_id, everywhere=not project_id)
                ],
                "proposals": [
                    p.as_dict()
                    for p in skills.proposals()
                    if project_id is None or p.project_id in (None, project_id)
                ],
                "project_skills": own,
                "directory_ready": skills.catalog.directory_ready,
            }

        return await call(q)

    @app.post("/api/skills/search")
    async def search(body: SearchIn) -> dict[str, Any]:
        found = await call(skills.find, [body.query])
        return {
            "queries": found.queries,
            "candidates": [c.as_dict() for c in found.candidates],
            "notes": found.notes,
            "sources": found.sources,
        }

    @app.post("/api/skills/inspect")
    async def inspect(body: InspectIn) -> dict[str, Any]:
        def q() -> dict[str, Any]:
            candidate = skills.look_up(body.ref)
            return {"candidate": candidate.as_dict(), "text": skills.read_file(candidate)}

        return await call(q)

    @app.post("/api/skills/install", status_code=201)
    async def install(body: InstallIn) -> dict[str, Any]:
        def do() -> dict[str, Any]:
            candidate = skills.look_up(body.ref)
            if candidate.commit != body.commit:
                raise ValidationError(
                    "the repository changed since you looked at it; read the skill again"
                )
            if candidate.dangerous and not body.accept_danger:
                raise ValidationError(
                    "confirm the risk first: " + "; ".join(flag_lines(candidate.flags))
                )
            skill = skills.install(
                candidate, project_id=body.project, accept_danger=body.accept_danger
            )
            return skill.as_dict()

        return await call(do)

    @app.post("/api/skills/proposals/{proposal_id}/decision")
    async def decide(proposal_id: str, body: AnswerIn) -> dict[str, Any]:
        await call(ctx.assistant.decide, proposal_id, body.accept, every_project=body.every_project)
        return (await call(skills.proposal, proposal_id)).as_dict()

    @app.post("/api/skills/check-updates")
    async def check_updates() -> list[dict[str, Any]]:
        return [s.as_dict() for s in await call(skills.check_updates)]

    @app.get("/api/skills/{skill_id}")
    async def get_skill(skill_id: str) -> dict[str, Any]:
        def q() -> dict[str, Any]:
            return {"skill": skills.get(skill_id).as_dict(), "text": skills.text(skill_id)}

        return await call(q)

    @app.post("/api/skills/{skill_id}/enabled")
    async def set_enabled(skill_id: str, body: EnabledIn) -> dict[str, Any]:
        return (await call(skills.set_enabled, skill_id, body.enabled)).as_dict()

    @app.get("/api/skills/{skill_id}/update")
    async def preview(skill_id: str) -> dict[str, Any]:
        found = await call(skills.preview_update, skill_id)
        return {
            "commit": found.candidate.commit,
            "diff": found.diff,
            "flags": [f.model_dump(mode="json") for f in found.candidate.flags],
            "changes": found.candidate.changes,
        }

    @app.post("/api/skills/{skill_id}/update")
    async def update(skill_id: str, body: UpdateIn) -> dict[str, Any]:
        def do() -> dict[str, Any]:
            done = skills.update(skill_id, body.commit, accept_danger=body.accept_danger)
            return done.as_dict()

        return await call(do)

    @app.post("/api/skills/{skill_id}/rollback")
    async def roll_back(skill_id: str, body: RollbackIn) -> dict[str, Any]:
        return (await call(skills.roll_back, skill_id, body.version)).as_dict()

    @app.delete("/api/skills/{skill_id}")
    async def remove(skill_id: str) -> dict[str, Any]:
        return (await call(skills.remove, skill_id)).as_dict()
