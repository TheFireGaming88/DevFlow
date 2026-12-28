"""FastAPI application for the local DevFlow chat (spec CHAT-001, CHAT-007, CONV-004).

Security model for this milestone: the server binds to a loopback address only and
has no user authentication. Two checks protect it from other websites the user
visits: requests must carry an allowed Host header (defeats DNS rebinding), and
every state-changing request must carry the ``X-DevFlow-Client`` header, which a
cross-site form or simple request cannot set without a CORS preflight that this
server never approves. A phone never reaches this server: it is paired and talks to
:mod:`devflow.mobile` over a relay, in encrypted messages (docs/mobile-protocol.md).
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal, ParamSpec, TypeVar, cast

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from devflow import __version__
from devflow.app_context import AppContext
from devflow.capabilities.apps import APPS
from devflow.capabilities.keeper import Keeper
from devflow.capabilities.usage import capability_map
from devflow.chat.attachments import MAX_PER_MESSAGE, limit_for
from devflow.chat.service import LiveTurn, QueuedTurn
from devflow.core.logging_setup import get_logger
from devflow.desktop_help import open_folder
from devflow.doctor import run_checks
from devflow.domain.enums import ApprovalState, KnowledgeStatus, Scope, TaskState
from devflow.domain.lifecycle import is_terminal
from devflow.domain.models import Conversation
from devflow.domain.workflow import parse_workflow
from devflow.errors import (
    DevFlowError,
    GitError,
    InvalidTransitionError,
    NotFoundError,
    PolicyError,
    RuntimeUnavailableError,
    UnsupportedOptionError,
    ValidationError,
)
from devflow.inspection.service import refresh_profile
from devflow.media import results
from devflow.mobile.service import MobileService
from devflow.orchestrator.changes import revert_task, store_dir, task_changes, task_patch
from devflow.orchestrator.collector import result_branch
from devflow.orchestrator.intake import BUILDING
from devflow.orchestrator.intake import EVENT as INTAKE_EVENT
from devflow.orchestrator.limits import MAX_WINDOWS
from devflow.orchestrator.notices import latest_event_id, notices_after
from devflow.orchestrator.planner import is_plan
from devflow.orchestrator.workflow_history import (
    budget_reports,
    compare,
    summarize,
    workflow_runs,
)
from devflow.orchestrator.workflow_proposals import MIN_RUNS, propose
from devflow.runtimes import model_catalog
from devflow.runtimes.claude_cli import NAME as CLAUDE_CLI
from devflow.runtimes.claude_cli import ClaudeCliAdapter
from devflow.runtimes.claude_update import ClaudeUpdate
from devflow.runtimes.usage import last_reading
from devflow.storage.deletion import delete_conversation, remove_project
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import library as library_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import sessions as sessions_repo
from devflow.storage.repositories import workflows as workflows_repo
from devflow.vcs.folder import clean_up as clean_up_snapshots
from devflow.web import documents, extras, phone, repertoire
from devflow.web.runs import RunManager
from devflow.web.turns import Turns

log = get_logger("web")

STATIC_DIR = Path(__file__).resolve().parent / "static"
CLIENT_HEADER = "x-devflow-client"
SSE_POLL_SECONDS = 0.4
SSE_HEARTBEAT_SECONDS = 15.0
RECOVERY_SECONDS = 10.0  # how often to look for tasks whose runner died

P = ParamSpec("P")
T = TypeVar("T")

_STATUS_BY_ERROR: list[tuple[type[DevFlowError], int]] = [
    (NotFoundError, 404),
    (InvalidTransitionError, 409),
    (UnsupportedOptionError, 422),
    (ValidationError, 422),
    (PolicyError, 403),
    (RuntimeUnavailableError, 503),
    (GitError, 502),
]


INLINE_IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


def _made_json(task_id: str, file: results.Made) -> dict[str, Any]:
    return {
        "name": file.name,
        "kind": file.kind,
        "size_bytes": file.size,
        "url": f"/api/tasks/{task_id}/made/{file.id}",
    }


def _attachment_json(a: Any) -> dict[str, Any]:
    return {
        "id": a.id,
        "filename": a.filename,
        "media_type": a.media_type,
        "size_bytes": a.size_bytes,
        "url": f"/api/attachments/{a.id}",
        "image": a.media_type in INLINE_IMAGES and not a.removed_at,
        "removed_at": a.removed_at,
    }


class _Static(StaticFiles):
    """The page's own files, checked again each time: an update must not mix old and new."""

    async def get_response(self, path: str, scope: Any) -> Any:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


class _Guard:
    """ASGI middleware: Host allow-list and client header on mutating requests."""

    def __init__(self, app: Any, allowed_hosts: set[str]) -> None:
        self.app = app
        self.allowed_hosts = allowed_hosts

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "")
        if host not in self.allowed_hosts:
            await _reject(send, 421, "host not allowed")
            return
        if scope["method"] not in ("GET", "HEAD", "OPTIONS") and not headers.get(CLIENT_HEADER):
            await _reject(send, 403, f"missing {CLIENT_HEADER} header")
            return
        await self.app(scope, receive, send)


async def _reject(send: Any, status: int, message: str) -> None:
    body = json.dumps({"error": message}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": body})


# --- request bodies ---------------------------------------------------------------


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    path: str | None = None
    description: str = ""
    instructions: str = ""


class ProjectChange(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    path: str | None = None
    instructions: str | None = None


class ConversationIn(BaseModel):
    title: str | None = None
    project: str | None = None


class ConversationChange(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    limit_windows: int | None = Field(default=None, ge=1, le=MAX_WINDOWS)
    permission_mode: str | None = Field(default=None, max_length=30)


class FolderIn(BaseModel):
    project_id: str | None = None
    conversation_id: str | None = None
    undone_task_id: str | None = None


class RevertIn(BaseModel):
    overwrite: bool = False


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    runtime: str = CLAUDE_CLI
    model: str | None = None
    effort: str | None = None
    queue: bool = True  # queue behind a busy conversation instead of refusing
    live: bool = False  # give it to the work that is running instead
    permission_mode: str | None = Field(default=None, max_length=30)  # None: as it was
    limit_windows: int | None = Field(default=None, ge=1, le=MAX_WINDOWS)  # None: as it was
    plan: bool = False  # interpret into a brief first; may stop to ask questions
    workflow: str | None = Field(default=None, max_length=128)  # a registered workflow id
    workflow_version: int | None = Field(default=None, ge=1)
    inputs: dict[str, str] = Field(default_factory=dict)
    # With plan: run the brief's subtasks step by step / wait for a plan review.
    # None uses the [planning] defaults.
    stepwise: bool | None = None
    review: bool | None = None
    # Ids of files uploaded to the conversation first (POST .../attachments).
    attachments: list[str] = Field(default_factory=list, max_length=MAX_PER_MESSAGE)
    # Only these approved MCP servers for the new task ([] for none); None: the
    # [capabilities] setting decides.
    mcp_servers: list[str] | None = Field(default=None, max_length=50)
    after: list[str] | None = Field(default=None, max_length=20)  # task ids (ORC-007)
    areas: list[str] | None = Field(default=None, max_length=3)  # None: DevFlow decides
    skills: bool | None = None  # look for skills that fit; None: the [skills] setting
    advice: Literal["ask", "always", "never"] | None = None  # None: the [advice] setting
    answer_to: str | None = Field(default=None, max_length=128)  # the task this answers


class CollectIn(BaseModel):
    remote: str = Field(default="origin", min_length=1, max_length=100)
    base: str | None = Field(default=None, max_length=250)


class DecisionIn(BaseModel):
    approve: bool
    for_task: bool = False  # also the same kind of call for the rest of the task
    note: str | None = None
    resume: bool = False  # go on with the task when this was its last open question


class PromoteIn(BaseModel):
    scope: Scope | None = None
    confidence: float | None = None
    note: str | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2_000)


class ConnectIn(BaseModel):
    app: str = Field(min_length=1, max_length=100)
    entry: str | None = Field(default=None, max_length=20_000)
    port: int | None = None
    replace: bool = False


class PolicyIn(BaseModel):
    policy: str = Field(min_length=1, max_length=20)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=2_000)


def allowed_hosts_for(host: str, port: int) -> set[str]:
    names = {host, "127.0.0.1", "localhost", "[::1]"}
    return {f"{n}:{port}" for n in names} | names


def create_app(
    ctx: AppContext,
    *,
    allowed_hosts: set[str],
    runs: RunManager | None = None,
    keep_connected: bool = True,
) -> FastAPI:
    runs = runs or RunManager()
    keeper = Keeper(ctx.capabilities, ctx.settings.home)
    runs.on_error = ctx.chat.could_not_run
    runs.on_stuck = ctx.chat.give_up

    async def look_after() -> None:
        """Remove old copies of files; then notice, while the page is open, a runner that
        died."""
        try:
            await asyncio.to_thread(clean_up_snapshots, store_dir(ctx.tasks))
        except Exception:
            log.exception("could not clean up the old copies of files")
        while True:
            await asyncio.sleep(RECOVERY_SECONDS)
            try:
                for task in await asyncio.to_thread(
                    ctx.tasks.recover_interrupted, crashed_only=True
                ):
                    log.warning("task %s was interrupted: nothing runs it any more", task.id)
                    await asyncio.to_thread(ctx.approvals.expire_inline, task.id)
            except Exception:
                log.exception("could not look for interrupted tasks")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        recovered = await asyncio.to_thread(ctx.tasks.recover_interrupted)
        for task in recovered:  # nothing waits for these answers any more
            await asyncio.to_thread(ctx.approvals.expire_inline, task.id)
        if recovered:
            log.warning("marked %d interrupted tasks on startup", len(recovered))
            await asyncio.to_thread(turns.go_on_waiting, recovered)
        watch = asyncio.create_task(look_after())
        await asyncio.to_thread(mobile.start)
        if keep_connected:
            keeper.start()
        # Not asyncio.to_thread, which would hold up the end until the network answers.
        threading.Thread(target=update.watch, name="devflow-updates", daemon=True).start()
        yield
        watch.cancel()
        update.stop()
        await asyncio.to_thread(keeper.stop)
        await asyncio.to_thread(runs.shutdown)
        await asyncio.to_thread(mobile.stop)

    app = FastAPI(
        title="DevFlow", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.add_middleware(_Guard, allowed_hosts=allowed_hosts)
    app.state.ctx = ctx
    # Someone is at the web chat, so a run may wait there for an answer.
    ctx.runner.inline_approvals = True
    # The program's own folder is no place for a request without a project.
    ctx.runner.own_folders = ctx.settings.home / "work"
    app.state.runs = runs
    update = ClaudeUpdate(
        cast(ClaudeCliAdapter, ctx.runtimes.get(CLAUDE_CLI)),
        # Runs of this page, and those of a `devflow` in a terminal.
        busy=lambda: bool(runs.active() or ctx.tasks.run_slots(0)["running"]),
    )
    app.state.claude_update = update
    turns = Turns(ctx, runs)
    app.state.turns = turns
    mobile = MobileService(ctx, turns, lambda: keeper.state)
    app.state.mobile = mobile

    @app.exception_handler(DevFlowError)
    async def _devflow_error(_: Request, exc: DevFlowError) -> JSONResponse:
        status = next((code for cls, code in _STATUS_BY_ERROR if isinstance(exc, cls)), 400)
        return JSONResponse({"error": str(exc), "type": type(exc).__name__}, status_code=status)

    async def call(fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        return await asyncio.to_thread(fn, *args, **kwargs)

    # --- status --------------------------------------------------------------------

    def _usage() -> dict[str, Any] | None:
        with ctx.db.read() as conn:
            return last_reading(conn)

    @app.get("/api/programs")
    async def programs_now() -> dict[str, str]:
        return keeper.state

    @app.get("/api/status")
    async def status(refresh: bool = False) -> dict[str, Any]:
        def collect() -> list[dict[str, Any]]:
            return [
                ctx.runtimes.get(name).describe(refresh=refresh).model_dump(mode="json")
                for name in ctx.runtimes.names()
            ]

        return {
            "version": __version__,
            "home": str(ctx.settings.home),
            "runtimes": await call(collect),
            "models": {
                "aliases": list(model_catalog.ALIASES),
                "effort_levels": list(model_catalog.EFFORT_LEVELS),
                "source": model_catalog.CATALOG_SOURCE,
                "date": model_catalog.CATALOG_DATE,
                "default_model": ctx.chat.default_model,
                "default_effort": ctx.chat.default_effort,
                "advice": ctx.settings.advice.mode,
                "advice_minutes": ctx.settings.advice.wait_minutes,
            },
            "permission_mode": ctx.settings.claude_cli.permission_mode,
            "limit_windows": ctx.settings.claude_cli.limit_windows,
            "active_tasks": runs.active(),
            "planning": ctx.settings.planning.model_dump(mode="json"),
            "plan_usage": await call(_usage),
            "execution": await call(ctx.tasks.run_slots, ctx.settings.execution.max_parallel),
        }

    @app.get("/api/models/check")
    async def check_model(
        runtime: str = CLAUDE_CLI, model: str | None = None, effort: str | None = None
    ) -> dict[str, Any]:
        run = await call(
            ctx.runner.check_options, runtime, model=model or None, effort=effort or None
        )
        return {
            "model": run.model,
            "effort": run.effort,
            "model_status": run.model_status,
            "effort_status": run.effort_status,
            "warnings": run.warnings,
        }

    # --- projects --------------------------------------------------------------------

    @app.get("/api/projects")
    async def list_projects() -> list[dict[str, Any]]:
        def q() -> list[dict[str, Any]]:
            with ctx.db.read() as conn:
                return [p.model_dump(mode="json") for p in projects_repo.list_all(conn)]

        return await call(q)

    @app.post("/api/projects", status_code=201)
    async def create_project(body: ProjectIn) -> dict[str, Any]:
        def create() -> dict[str, Any]:
            path = existing_folder(body.path)
            with ctx.db.transaction() as conn:
                project = projects_repo.create(
                    conn,
                    body.name,
                    root_path=path,
                    description=body.description,
                    instructions=body.instructions,
                )
            if path:
                project = refresh_profile(ctx.db, project.id)
            return project.model_dump(mode="json")

        return await call(create)

    def existing_folder(text: str | None) -> str | None:
        if not text:
            return None
        resolved = Path(text).expanduser().resolve()
        if not resolved.is_dir():
            raise ValidationError(f"this folder does not exist: {resolved}")
        return str(resolved)

    @app.patch("/api/projects/{project_id}")
    async def change_project(project_id: str, body: ProjectChange) -> dict[str, Any]:
        def change() -> dict[str, Any]:
            path = existing_folder(body.path)
            with ctx.db.transaction() as conn:
                before = projects_repo.get(conn, project_id)
                project = projects_repo.update(
                    conn,
                    project_id,
                    name=body.name,
                    root_path=path,
                    instructions=body.instructions,
                )
            if path and path != before.root_path:
                project = refresh_profile(ctx.db, project.id)
            return project.model_dump(mode="json")

        return await call(change)

    @app.delete("/api/projects/{project_id}", status_code=204)
    async def forget_project(project_id: str) -> None:
        """Remove the project from DevFlow; the files in its folder stay."""
        await call(remove_project, ctx.db, project_id)

    @app.post("/api/folders/open")
    async def show_folder(body: FolderIn) -> dict[str, Any]:
        """Open a project's folder, the one a conversation without a project works in, or
        the one with what an undo took away."""

        def find() -> Path:
            if body.undone_task_id:
                taken = task_changes(ctx.tasks, body.undone_task_id).taken_away
                if taken is None:
                    raise NotFoundError("the files this undo took away are no longer kept")
                return taken
            project_id = body.project_id
            if body.conversation_id:
                project_id = ctx.chat.get_conversation(body.conversation_id).project_id
            with ctx.db.read() as conn:
                root = projects_repo.get(conn, project_id).root_path if project_id else None
            if root:
                return Path(root)
            if body.conversation_id and ctx.runner.own_folders:
                return ctx.runner.own_folders / body.conversation_id
            raise ValidationError("this project has no folder")

        folder = await call(find)
        await call(open_folder, folder)
        return {"opened": str(folder)}

    @app.post("/api/projects/{project}/inspect")
    async def inspect(project: str) -> dict[str, Any]:
        """Re-read the project's files for conventions and tools (spec 6.4)."""
        updated = await call(refresh_profile, ctx.db, project)
        return updated.model_dump(mode="json")

    # --- capabilities (MCP servers) ------------------------------------------------------

    @app.post("/api/projects/{project}/capabilities/scan")
    async def scan_capabilities(project: str) -> dict[str, Any]:
        report = await call(ctx.capabilities.scan, project)
        return dict(report.__dict__)

    @app.get("/api/capabilities/map")
    async def capability_usage(project: str | None = None) -> dict[str, Any]:
        """Which MCP servers tasks had and used, and how those tasks ended (SKL-009)."""

        def q() -> dict[str, Any]:
            project_id = None
            if project:
                with ctx.db.read() as conn:
                    project_id = projects_repo.find(conn, project).id
            return capability_map(ctx.db, project_id=project_id).as_dict()

        return await call(q)

    @app.get("/api/capabilities")
    async def list_capabilities(project: str | None = None) -> list[dict[str, Any]]:
        caps = await call(ctx.capabilities.list_capabilities, project=project)
        return [{**c.model_dump(mode="json"), "enabled": c.enabled} for c in caps]

    @app.post("/api/capabilities/{capability_id}/approve")
    async def approve_capability(capability_id: str, body: NoteIn | None = None) -> dict[str, Any]:
        cap = await call(ctx.capabilities.approve, capability_id, note=body.note if body else None)
        return {**cap.model_dump(mode="json"), "enabled": cap.enabled}

    @app.post("/api/capabilities/{capability_id}/disable")
    async def disable_capability(capability_id: str, body: NoteIn | None = None) -> dict[str, Any]:
        cap = await call(
            ctx.capabilities.disable, capability_id, reason=body.note if body else None
        )
        return {**cap.model_dump(mode="json"), "enabled": cap.enabled}

    @app.post("/api/capabilities/{capability_id}/reject")
    async def reject_capability(capability_id: str, body: ReasonIn) -> dict[str, Any]:
        cap = await call(ctx.capabilities.reject, capability_id, reason=body.reason)
        return {**cap.model_dump(mode="json"), "enabled": cap.enabled}

    @app.post("/api/capabilities/{capability_id}/test")
    async def test_capability(capability_id: str) -> dict[str, Any]:
        """Connect to an approved server now and record its tools."""
        return (await call(ctx.capabilities.test, capability_id)).as_dict()

    @app.post("/api/capabilities/{capability_id}/policy")
    async def set_tool_policy(capability_id: str, body: PolicyIn) -> dict[str, Any]:
        cap = await call(ctx.capabilities.set_tool_policy, capability_id, body.policy)
        return {**cap.model_dump(mode="json"), "enabled": cap.enabled}

    @app.get("/api/apps")
    async def list_apps() -> list[dict[str, Any]]:
        """Applications DevFlow can connect to a project: Roblox Studio and Maya."""
        return [a.as_dict() for a in APPS.values()]

    @app.post("/api/projects/{project}/connect")
    async def connect_app(project: str, body: ConnectIn) -> dict[str, Any]:
        done = await call(
            ctx.capabilities.connect_app,
            project,
            body.app,
            entry=body.entry,
            port=body.port,
            replace=body.replace,
        )
        return {
            "capability": {**done.capability.model_dump(mode="json"), "enabled": True},
            "change": done.change,
            "file": done.file,
            "notes": done.notes,
            "test": done.probe.as_dict() if done.probe else None,
        }

    @app.get("/api/doctor")
    async def doctor(connect: bool = False) -> list[dict[str, Any]]:
        checks = await call(run_checks, ctx.settings.home, connect=connect)
        return [c.as_dict() for c in checks]

    extras.register(app, ctx)
    phone.register(app, mobile)
    repertoire.register(app, ctx)
    documents.register(app, ctx)

    # --- conversations ----------------------------------------------------------------

    @app.get("/api/conversations")
    async def list_conversations(project: str | None = None) -> list[dict[str, Any]]:
        items = await call(ctx.chat.list_conversations, project=project)
        return [c.model_dump(mode="json") for c in items]

    @app.post("/api/conversations", status_code=201)
    async def create_conversation(body: ConversationIn) -> dict[str, Any]:
        conv = await call(ctx.chat.create_conversation, title=body.title, project=body.project)
        return dict(conv.model_dump(mode="json"))

    @app.patch("/api/conversations/{conversation_id}")
    async def change_conversation(conversation_id: str, body: ConversationChange) -> dict[str, Any]:
        def change() -> dict[str, Any]:
            if body.permission_mode is not None:
                ctx.chat.set_permission_mode(conversation_id, body.permission_mode)
            if body.limit_windows is not None:
                ctx.chat.set_limit_windows(conversation_id, body.limit_windows)
            if body.title is not None:
                title = " ".join(body.title.split())
                if not title:
                    raise ValidationError("the title is empty")
                with ctx.db.transaction() as conn:
                    conversations_repo.get(conn, conversation_id)
                    conversations_repo.rename(conn, conversation_id, title)
            return _conversation_json(ctx.chat.get_conversation(conversation_id))

        return await call(change)

    def _conversation_json(conversation: Conversation) -> dict[str, Any]:
        mode = ctx.chat.permission_mode_of(conversation)
        windows = ctx.chat.limit_windows_of(conversation)
        shown = {"permission_mode": mode, "limit_windows": windows}
        return {**conversation.model_dump(mode="json"), **shown}

    @app.delete("/api/conversations/{conversation_id}", status_code=204)
    async def remove_conversation(conversation_id: str) -> None:
        """Delete the conversation with its messages and tasks; files and lessons stay."""
        await call(delete_conversation, ctx.db, conversation_id)

    @app.get("/api/conversations/{conversation_id}")
    async def get_conversation(conversation_id: str) -> dict[str, Any]:
        def q() -> dict[str, Any]:
            conv = ctx.chat.get_conversation(conversation_id)
            active = ctx.chat.active_task(conversation_id)
            ordered = conversations_repo.by_request(ctx.chat.messages(conv.id))
            messages = [m.model_dump(mode="json") for m in ordered]
            with ctx.db.read() as conn:
                last_event = events_repo.latest_id(conn)
                rated = library_repo.ratings(conn, conv.id)
                built: set[str] = set()
                seen: set[str] = set()
                for m in messages:
                    if m["role"] == "user" and m["task_id"]:
                        read = events_repo.latest_payload(conn, m["task_id"], INTAKE_EVENT)
                        if read:
                            m["metadata"]["areas"] = read.get("areas", [])
                            m["metadata"]["asked"] = read.get("asked", [])
                            if read.get("kind") in BUILDING:
                                built.add(m["task_id"])
                        if m["task_id"] not in seen:  # under the message that asked for it
                            seen.add(m["task_id"])
                            m["learned"] = repertoire.learned_in(conn, m["task_id"], "message")
            shown = {
                task_id: [i.id for i in ctx.images.for_task(task_id)]
                for task_id in {m["task_id"] for m in messages if m["role"] == "assistant"}
                if task_id
            }
            answered: set[str] = set()
            for m in reversed(messages):  # under the last answer of their task
                task_id = m["task_id"]
                if m["role"] == "assistant" and task_id not in answered:
                    answered.add(task_id)
                    m["images"] = shown.get(task_id, [])
                    m["made"] = [_made_json(task_id, f) for f in made_by(task_id)]
                    m["documents"] = (
                        documents.of_task(ctx, ctx.tasks.get(task_id)) if task_id else []
                    )
                    if task_id in built and m["metadata"].get("task_state") == "completed":
                        m["rating"] = rated.get(task_id, 0)
                        with ctx.db.read() as conn:
                            m["learned"] = repertoire.learned_in(conn, task_id, "rating")
                            m["saved"] = repertoire.saved_in(conn, task_id)
            attached: dict[str, list[dict[str, Any]]] = {}
            for a in ctx.attachments.for_conversation(conv.id):
                if a.message_id:
                    attached.setdefault(a.message_id, []).append(_attachment_json(a))
            return {
                "conversation": _conversation_json(conv),
                "messages": [{**m, "attachments": attached.get(m["id"], [])} for m in messages],
                "active_task": active.model_dump(mode="json") if active else None,
                "active_task_interrupted": bool(active and ctx.tasks.is_interrupted(active.id)),
                "active_task_awaiting_input": bool(
                    active and ctx.tasks.is_awaiting_input(active.id)
                ),
                "active_task_limit": ctx.runner.limits.waits_now(active.id) if active else None,
                "queued_task_ids": [t.id for t in ctx.chat.queued_tasks(conv.id)],
                "last_event_id": last_event,
            }

        return await call(q)

    @app.post("/api/conversations/{conversation_id}/messages", status_code=202)
    async def send_message(conversation_id: str, body: MessageIn) -> dict[str, Any]:
        turn = await call(
            turns.send,
            conversation_id,
            body.text,
            runtime=body.runtime,
            model=body.model or None,
            effort=body.effort or None,
            queue_if_busy=body.queue,
            plan=body.plan,
            workflow=body.workflow or None,
            workflow_version=body.workflow_version,
            inputs=body.inputs or None,
            stepwise=body.stepwise,
            review=body.review,
            attachments=body.attachments,
            mcp_servers=body.mcp_servers,
            after=body.after,
            areas=body.areas,
            skills=body.skills,
            advice=body.advice,
            answer_to=body.answer_to,
            permission_mode=body.permission_mode,
            limit_windows=body.limit_windows,
            live=body.live,
        )
        out: dict[str, Any] = {
            "task": turn.task.model_dump(mode="json"),
            "user_message": turn.user_message.model_dump(mode="json"),
        }
        if isinstance(turn, QueuedTurn):
            return {**out, "queued": True, "position": turn.position, "behind": turn.behind}
        if isinstance(turn, LiveTurn):
            return {**out, "queued": False, "live": True}
        return {
            **out,
            "queued": False,
            "answer": turn.answer,
            "plan": turn.plan,
            "workflow": turn.workflow,
            "context": turn.context.stats(),
        }

    @app.post("/api/conversations/{conversation_id}/attachments", status_code=201)
    async def upload_attachment(
        conversation_id: str, request: Request, filename: str
    ) -> dict[str, Any]:
        """The request body is the file itself; send its id with the message (CHAT-010)."""
        limit = limit_for(filename)
        too_big = f"the file is too big: at most {limit // 1024**2} MB"
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            raise ValidationError(too_big)
        root = ctx.attachments.root
        root.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=root, prefix=".new-")
        got = 0
        try:
            with os.fdopen(fd, "wb") as out:
                async for chunk in request.stream():
                    got += len(chunk)
                    if got > limit:
                        raise ValidationError(too_big)
                    await asyncio.to_thread(out.write, chunk)
            attachment = await call(
                ctx.attachments.take,
                conversation_id,
                filename,
                Path(name),
                media_type=request.headers.get("content-type"),
            )
        finally:
            Path(name).unlink(missing_ok=True)
        return _attachment_json(attachment)

    @app.delete("/api/attachments/{attachment_id}", status_code=204)
    async def discard_attachment(attachment_id: str) -> None:
        await call(ctx.attachments.discard, attachment_id)

    @app.get("/api/attachments/{attachment_id}")
    async def get_attachment(attachment_id: str) -> FileResponse:
        attachment = await call(ctx.attachments.get, attachment_id)
        path = ctx.attachments.path_of(attachment)
        if attachment.removed_at:
            raise NotFoundError(
                f"attachment {attachment_id} was removed by the retention policy on "
                f"{attachment.removed_at[:10]}"
            )
        if not path.is_file():
            raise NotFoundError(f"the file of attachment {attachment_id} is gone")
        # Only raster images are shown in the page; anything else is a download, so an
        # uploaded HTML or SVG file never runs in DevFlow's origin.
        inline = attachment.media_type in INLINE_IMAGES
        return FileResponse(
            path,
            media_type=attachment.media_type if inline else "application/octet-stream",
            filename=attachment.filename,
            content_disposition_type="inline" if inline else "attachment",
            headers={
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Cache-Control": "private, max-age=3600",
            },
        )

    def made_by(task_id: str | None) -> list[results.Made]:
        if not task_id:
            return []
        task = ctx.tasks.get(task_id)
        with ctx.db.read() as conn:
            return results.of_task(conn, task, ctx.runner.work_folder(task))

    @app.get("/api/tasks/{task_id}/made/{file_id}")
    async def get_made(task_id: str, file_id: str) -> FileResponse:
        """A picture, video or sound the task made, in parts when a player asks for them."""
        found = next((f for f in await call(made_by, task_id) if f.id == file_id), None)
        if found is None:
            raise NotFoundError(f"task {task_id} made no such file, or it is gone")
        return FileResponse(
            found.path,
            media_type=found.media_type,
            filename=found.path.name,
            content_disposition_type="inline",
            headers={
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Cache-Control": "private, no-cache",
            },
        )

    @app.get("/api/images/{image_id}")
    async def get_image(image_id: str) -> FileResponse:
        """A picture one of a task's tools returned; checked to be one when it was kept."""
        image = await call(ctx.images.get, image_id)
        path = ctx.images.path_of(image)
        if image.removed_at or not path.is_file():
            raise NotFoundError(f"image {image_id} was removed")
        return FileResponse(
            path,
            media_type=image.media_type,
            headers={
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Cache-Control": "private, max-age=86400, immutable",
            },
        )

    @app.post("/api/conversations/{conversation_id}/queue/run")
    async def run_queue(conversation_id: str) -> dict[str, Any]:
        started = await call(turns.start_next, conversation_id)
        if started is None:
            active = await call(ctx.chat.active_task, conversation_id)
            if active is not None:
                raise InvalidTransitionError(
                    f"task {active.id} is still {active.state.value}; the queue runs after it"
                )
        return {"conversation_id": conversation_id, "started": started}

    @app.get("/api/workflows/{workflow_id}/runs")
    async def workflow_run_history(
        workflow_id: str, version: int | None = None, limit: int = 50
    ) -> dict[str, Any]:
        """The runs of a workflow per version (EXP-004)."""

        def q() -> dict[str, Any]:
            runs = workflow_runs(ctx.db, workflow_id, version=version, limit=limit)
            return {
                "workflow_id": workflow_id,
                "versions": [v.as_dict() for v in summarize(runs)],
                "budgets": [b.as_dict() for b in budget_reports(ctx.db, workflow_id, runs)],
                "runs": [r.as_dict() for r in runs],
            }

        return await call(q)

    @app.get("/api/workflows/{workflow_id}/compare")
    async def workflow_compare(
        workflow_id: str, version: int | None = None, against: int | None = None
    ) -> dict[str, Any]:
        """Two versions' recorded runs side by side (EXP-007)."""
        return (
            await call(lambda: compare(ctx.db, workflow_id, version=version, against=against))
        ).as_dict()

    @app.get("/api/workflows/{workflow_id}/proposals")
    async def workflow_proposals(
        workflow_id: str, version: int | None = None, min_runs: int = MIN_RUNS
    ) -> dict[str, Any]:
        """The next version the recorded runs suggest (EXP-006); nothing is stored."""
        return (
            await call(lambda: propose(ctx.db, workflow_id, version=version, min_runs=min_runs))
        ).as_dict()

    @app.get("/api/workflows")
    async def list_workflows(runtime: str = CLAUDE_CLI) -> list[dict[str, Any]]:
        """The latest version of each registered workflow and whether it can run here."""

        def q() -> list[dict[str, Any]]:
            with ctx.db.read() as conn:
                versions = workflows_repo.list_versions(conn)
            latest: dict[str, Any] = {}
            for record in versions:  # the version a run uses by default: not rejected
                if record.status != KnowledgeStatus.REJECTED:
                    latest[record.workflow_id] = record
            out = []
            for record in latest.values():
                if is_plan(record.workflow_id):
                    continue  # generated from one task's brief; not offered for new requests
                # Inputs are supplied in the composer, so check with placeholders.
                wf = parse_workflow(record.definition, record.workflow_id)
                placeholders = {i.name: "x" for i in wf.inputs}
                _, _, issues = ctx.workflows.check(
                    record.workflow_id,
                    version=record.version,
                    inputs=placeholders,
                    runtime=runtime,
                )
                out.append(
                    {
                        "id": wf.id,
                        "version": wf.version,
                        "status": record.status.value,
                        "description": wf.description,
                        "inputs": [i.model_dump() for i in wf.inputs],
                        "steps": [{"id": s.id, "type": s.type.value} for s in wf.steps],
                        "runnable": not issues,
                        "issues": issues,
                    }
                )
            return out

        return await call(q)

    @app.get("/api/search")
    async def search(
        q: str, conversation_id: str | None = None, project: str | None = None
    ) -> list[dict[str, Any]]:
        hits = await call(ctx.chat.search, q, conversation_id=conversation_id, project=project)
        return [m.model_dump(mode="json") for m in hits]

    @app.get("/api/search/tasks")
    async def search_tasks(
        q: str, conversation_id: str | None = None, project: str | None = None
    ) -> list[dict[str, Any]]:
        """Finished tasks whose title, request or result summary match (CHAT-009)."""
        return await call(
            ctx.chat.search_tasks, q, conversation_id=conversation_id, project=project
        )

    # --- tasks -----------------------------------------------------------------------

    @app.get("/api/tasks/{task_id}")
    async def get_task(task_id: str) -> dict[str, Any]:
        def q() -> dict[str, Any]:
            task = ctx.tasks.get(task_id)
            outcome = ctx.tasks.outcome(task_id)
            with ctx.db.read() as conn:
                sessions = sessions_repo.list_for_task(conn, task_id)
            return {
                "task": task.model_dump(mode="json"),
                "outcome": outcome.model_dump(mode="json") if outcome else None,
                "approvals": [
                    a.model_dump(mode="json") for a in ctx.approvals.list_approvals(task_id=task_id)
                ],
                "sessions": [s.model_dump(mode="json") for s in sessions],
                "running_here": task_id in runs.active(),
            }

        return await call(q)

    @app.get("/api/tasks/{task_id}/changes")
    async def get_changes(task_id: str) -> dict[str, Any]:
        """The files the task changed in its folder, with the diff (capped)."""

        def q() -> dict[str, Any]:
            changes = task_changes(ctx.tasks, task_id)
            patch, cut = task_patch(ctx.tasks, task_id)
            return {
                "repo_root": changes.repo_root,
                "stat": changes.stat,
                "reverted": changes.reverted,
                "kept": changes.kept,
                "taken_away": changes.taken_away is not None,
                "files": [{"status": f.status, "path": f.path} for f in changes.files],
                "patch": patch,
                "patch_cut": cut,
            }

        return await call(q)

    @app.post("/api/tasks/{task_id}/revert")
    async def revert(task_id: str, body: RevertIn | None = None) -> dict[str, Any]:
        """Put the task's files back; refused when they changed again since, unless the user
        was asked about that (``overwrite``)."""
        overwrite = body is not None and body.overwrite
        undone = await call(revert_task, ctx.tasks, task_id, overwrite=overwrite)
        return {"task_id": task_id, "restored": undone.restored, "kept": undone.kept}

    @app.post("/api/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str) -> dict[str, Any]:
        return await call(turns.cancel, task_id)

    @app.post("/api/tasks/{task_id}/resume", status_code=202)
    async def resume_task(task_id: str) -> dict[str, Any]:
        await call(turns.start_again, task_id)
        return {"task_id": task_id, "resume": "started"}

    @app.post("/api/tasks/{task_id}/collect")
    async def collect_task(task_id: str, body: CollectIn | None = None) -> dict[str, Any]:
        options = body or CollectIn()

        def run() -> dict[str, Any]:
            task = ctx.tasks.get(task_id)
            if task.conversation_id:
                turn = ctx.chat.collect(task_id, remote=options.remote, base_branch=options.base)
                summary = turn.summary if turn else None
                if summary is not None and summary.task.state == TaskState.COMPLETED:
                    turns.start_next(task.conversation_id)
            else:
                summary = ctx.runner.collect_result(
                    task_id, remote=options.remote, base_branch=options.base
                )
            if summary is None:
                return {"task_id": task_id, "status": "not_ready", "branch": result_branch(task_id)}
            return {
                "task_id": task_id,
                "status": "collected",
                "state": summary.task.state.value,
                "validation": summary.outcome.validation.status.value if summary.outcome else None,
            }

        return await call(run)

    # --- approvals ---------------------------------------------------------------------

    @app.get("/api/approvals")
    async def list_approvals(
        state: ApprovalState | None = ApprovalState.PENDING, task_id: str | None = None
    ) -> list[dict[str, Any]]:
        items = await call(ctx.approvals.list_approvals, state=state, task_id=task_id)
        return [a.model_dump(mode="json") for a in items]

    @app.post("/api/approvals/{approval_id}/decision")
    async def decide(approval_id: str, body: DecisionIn) -> dict[str, Any]:
        approval, resumed = await call(
            turns.decide,
            approval_id,
            approve=body.approve,
            for_task=body.for_task,
            note=body.note,
            resume=body.resume,
        )
        return {**approval.model_dump(mode="json"), "resumed": resumed}

    # --- experience ----------------------------------------------------------------------

    @app.get("/api/experience")
    async def list_experience(
        status: KnowledgeStatus = KnowledgeStatus.CANDIDATE,
    ) -> list[dict[str, Any]]:
        items = await call(ctx.experience.list_records, status=status)
        return [r.model_dump(mode="json") for r in items]

    @app.post("/api/experience/{record_id}/promote")
    async def promote(record_id: str, body: PromoteIn) -> dict[str, Any]:
        r = await call(
            ctx.experience.promote,
            record_id,
            scope=body.scope,
            confidence=body.confidence,
            note=body.note,
            channel="web",
        )
        return dict(r.model_dump(mode="json"))

    @app.post("/api/experience/{record_id}/reject")
    async def reject(record_id: str, body: ReasonIn) -> dict[str, Any]:
        r = await call(ctx.experience.reject, record_id, reason=body.reason, channel="web")
        return dict(r.model_dump(mode="json"))

    @app.post("/api/experience/{record_id}/invalidate")
    async def invalidate(record_id: str, body: ReasonIn) -> dict[str, Any]:
        r = await call(ctx.experience.invalidate, record_id, reason=body.reason, channel="web")
        return dict(r.model_dump(mode="json"))

    # --- events ---------------------------------------------------------------------------

    def fetch_events(
        after: int, task_id: str | None, conversation_id: str | None
    ) -> list[dict[str, Any]]:
        with ctx.db.read() as conn:
            if task_id:
                items = events_repo.list_for_task(conn, task_id, after_id=after, limit=500)
            elif conversation_id:
                items = events_repo.list_for_conversation(
                    conn, conversation_id, after_id=after, limit=500
                )
            else:
                items = events_repo.list_after(conn, after, limit=500)
        return [e.model_dump(mode="json") for e in items]

    @app.get("/api/events")
    async def list_events(
        after: int = 0, task_id: str | None = None, conversation_id: str | None = None
    ) -> list[dict[str, Any]]:
        return await call(fetch_events, after, task_id, conversation_id)

    @app.get("/api/stream")
    async def stream(
        request: Request,
        after: int = 0,
        task_id: str | None = None,
        conversation_id: str | None = None,
        once: bool = False,
    ) -> StreamingResponse:
        """Server-sent events, replayable with ``after`` or ``Last-Event-ID`` (CONV-007)."""
        last_header = request.headers.get("last-event-id")
        start = int(last_header) if last_header and last_header.isdigit() else after

        async def gen() -> AsyncIterator[str]:
            last = start
            quiet = 0.0
            yield "retry: 2000\n\n"
            while True:
                batch = await call(fetch_events, last, task_id, conversation_id)
                for event in batch:
                    last = event["id"]
                    yield f"id: {last}\ndata: {json.dumps(event)}\n\n"
                if batch:
                    quiet = 0.0
                    continue
                if once:
                    return
                if task_id:
                    finished: bool = await call(_task_finished, task_id)
                    if finished:
                        yield 'data: {"kind": "stream.end"}\n\n'
                        return
                if await request.is_disconnected():
                    return
                await asyncio.sleep(SSE_POLL_SECONDS)
                quiet += SSE_POLL_SECONDS
                if quiet >= SSE_HEARTBEAT_SECONDS:
                    quiet = 0.0
                    yield ": keep-alive\n\n"

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    def fetch_notices(after: int | None) -> tuple[list[dict[str, Any]], int]:
        with ctx.db.read() as conn:
            if after is None:  # from now on
                return [], latest_event_id(conn)
            return notices_after(conn, after)

    @app.get("/api/notices")
    async def list_notices(after: int | None = None) -> dict[str, Any]:
        """Finished tasks, approvals, questions and pauses after an event id (MOB-003).
        Without ``after``: none, and the id to start from."""
        items, last = await call(fetch_notices, after)
        return {"notices": items, "last_id": last}

    @app.get("/api/notices/stream")
    async def notice_stream(
        request: Request, after: int | None = None, once: bool = False
    ) -> StreamingResponse:
        """The same notices as server-sent events, for a client that notifies."""
        last_header = request.headers.get("last-event-id")

        async def gen() -> AsyncIterator[str]:
            start = int(last_header) if last_header and last_header.isdigit() else after
            _, last = await call(fetch_notices, None) if start is None else ([], start)
            quiet = 0.0
            yield "retry: 2000\n\n"
            while True:
                batch, top = await call(fetch_notices, last)
                for notice in batch:
                    yield f"id: {notice['id']}\ndata: {json.dumps(notice)}\n\n"
                last = top
                if once or await request.is_disconnected():
                    return
                await asyncio.sleep(SSE_POLL_SECONDS)
                quiet += SSE_POLL_SECONDS
                if quiet >= SSE_HEARTBEAT_SECONDS:
                    quiet = 0.0
                    yield ": keep-alive\n\n"

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    def _task_finished(task_id: str) -> bool:
        return is_terminal(ctx.tasks.get(task_id).state) and task_id not in runs.active()

    # --- UI ----------------------------------------------------------------------------

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", _Static(directory=STATIC_DIR), name="static")
    return app
