"""Composition root: wires settings, storage, and services for an entry point."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from devflow.capabilities.service import CapabilityService
from devflow.chat.attachments import AttachmentService
from devflow.chat.service import ChatService
from devflow.config.settings import (
    Settings,
    load_settings,
    upgrade_config,
    write_default_config,
)
from devflow.context.builder import ContextBuilder
from devflow.core.logging_setup import configure_logging
from devflow.errors import MigrationError, StorageError
from devflow.experience.service import ExperienceService
from devflow.orchestrator.assistant import Assistant
from devflow.orchestrator.images import ImageService
from devflow.orchestrator.limits import LimitWaits
from devflow.orchestrator.runner import ExecutionRunner
from devflow.orchestrator.task_service import TaskService
from devflow.orchestrator.workflow_runner import WorkflowExecutor
from devflow.policy.approvals import ApprovalService
from devflow.research.service import ResearchService
from devflow.runtimes.registry import RuntimeRegistry
from devflow.skills.service import SkillService
from devflow.skills.sources import Catalog
from devflow.storage.db import Database


@dataclass
class AppContext:
    settings: Settings
    db: Database
    tasks: TaskService
    approvals: ApprovalService
    runtimes: RuntimeRegistry
    runner: ExecutionRunner
    experience: ExperienceService
    context: ContextBuilder
    chat: ChatService
    capabilities: CapabilityService
    workflows: WorkflowExecutor
    research: ResearchService
    attachments: AttachmentService
    skills: SkillService
    assistant: Assistant
    images: ImageService


def initialize(home: str | Path | None = None) -> tuple[AppContext, list[int], bool]:
    """Create the data directory, default config, and schema. Idempotent."""
    settings = load_settings(home)
    settings.home.mkdir(parents=True, exist_ok=True)
    wrote_config = write_default_config(settings.config_path)
    settings = load_settings(settings.home)
    configure_logging(settings.log_level, settings.log_dir)
    db = Database(settings.db_path)
    backup = db.backup_before_migrating(settings.home / "backups")
    try:
        applied = db.migrate()
    except StorageError as exc:
        if backup is None:
            raise
        raise MigrationError(str(exc), backup) from exc
    # Comes from 1.0: the settings follow once, together with the schema.
    old_config = settings.home / "backups" / "config-1.0.toml"
    if 18 in applied and not wrote_config and upgrade_config(settings.config_path, old_config):
        settings = load_settings(settings.home)
    return _context(settings, db), applied, wrote_config


def open_app(home: str | Path | None = None, *, require_ready: bool = True) -> AppContext:
    settings = load_settings(home)
    configure_logging(settings.log_level, settings.log_dir if settings.home.exists() else None)
    db = Database(settings.db_path)
    if require_ready:
        db.check_ready()
    return _context(settings, db)


def _context(settings: Settings, db: Database) -> AppContext:
    tasks = TaskService(db)
    approvals = ApprovalService(db)
    runtimes = RuntimeRegistry.from_settings(settings)
    experience = ExperienceService(db)
    capabilities = CapabilityService(
        db, activation=settings.capabilities.mcp_activation, home=settings.home
    )
    skills = SkillService(
        db,
        settings.home,
        Catalog(settings.home / "cache" / "skills", directory=settings.skills.directory),
    )
    images = ImageService(db)
    limits = LimitWaits(db, tasks, settings.claude_cli.limit_windows)
    runner = ExecutionRunner(
        db,
        tasks,
        approvals,
        runtimes,
        learner=experience.learner,
        routing_rules=settings.routing.rules,
        capabilities=capabilities,
        max_parallel=settings.execution.max_parallel,
        wait_seconds=settings.execution.wait_seconds or math.inf,
        images=images,
        permission_mode=settings.claude_cli.permission_mode,
        workers=settings.claude_cli.workers,
        limits=limits,
        continue_minutes=settings.context.continue_minutes,
        continue_max_tokens=settings.context.continue_max_tokens,
        skills=skills,
        styles=settings.skills.styles,
    )
    assistant = Assistant(
        db,
        tasks,
        approvals,
        runtimes,
        skills,
        intake=settings.intake,
        settings=settings.skills,
        work=settings.home / "empty",
        limits=limits,
    )
    context = ContextBuilder(db, settings.context)
    research = ResearchService(db, tasks, runner, settings.research)
    workflows = WorkflowExecutor(
        db,
        tasks,
        runner,
        approvals,
        context,
        research,
        failure_patterns=experience.note_failure_patterns,
        fix_scope=settings.planning.fix_scope,
    )
    return AppContext(
        settings=settings,
        db=db,
        tasks=tasks,
        approvals=approvals,
        runtimes=runtimes,
        runner=runner,
        experience=experience,
        context=context,
        chat=ChatService(
            db,
            tasks,
            runner,
            context,
            settings.interpretation,
            workflows,
            research,
            settings.planning,
            assistant,
            settings.advice,
            (settings.claude_cli.default_model, settings.claude_cli.default_effort),
        ),
        capabilities=capabilities,
        workflows=workflows,
        research=research,
        attachments=AttachmentService(db),
        skills=skills,
        assistant=assistant,
        images=images,
    )
