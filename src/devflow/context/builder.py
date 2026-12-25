"""Builds the compact context DevFlow sends with each request (spec 5.4, CHAT-005).

Precedence, highest first (spec 5.4): the current request; explicit project
instructions; validated project knowledge; validated domain/global knowledge;
earlier work in this conversation; the project files whose paths or defined names
match the request (from DevFlow's file index, a pointer, not content); earlier
research in this project (web content, untrusted and possibly stale, so it is
trimmed first). The request itself is appended by the runner
after this context, under its own heading, and the context tells the model that
the request wins any conflict.

Compaction is deterministic: messages older than the recent window are replaced by
the structured outcomes of the tasks they belonged to (summary, decisions, open
issues), never by a model-written paraphrase of the transcript.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from devflow.config.settings import ContextSettings
from devflow.context.file_index import refresh_quietly
from devflow.core.clock import utcnow
from devflow.domain.enums import MessageRole
from devflow.domain.models import (
    ExperienceRecord,
    Message,
    Project,
    ResearchBundle,
    TaskOutcome,
)
from devflow.inspection.service import profile_lines
from devflow.storage.db import Database
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import outcomes as outcomes_repo
from devflow.storage.repositories import project_files as project_files_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import research as research_repo
from devflow.storage.repositories import tasks as tasks_repo
from devflow.storage.repositories.project_files import IndexedFile

HEADER = (
    "# DevFlow context\n"
    "DevFlow keeps this project's history and memory. The sections below are ordered by "
    "precedence. If anything here conflicts with the request at the end, follow the "
    "request; then project instructions; then validated knowledge. Earlier outcomes were "
    "reported by previous runs and are not independently verified."
)
MESSAGE_CLIP = 1_500
OUTCOME_ITEM_CLIP = 300


@dataclass
class ContextSection:
    name: str
    text: str
    items: list[str] = field(default_factory=list)
    dropped: int = 0


@dataclass
class ContextPack:
    text: str
    sections: list[ContextSection]
    budget_chars: int
    truncated: bool

    def stats(self) -> dict[str, Any]:
        return {
            "chars": len(self.text),
            "budget_chars": self.budget_chars,
            "truncated": self.truncated,
            "sections": [
                {"name": s.name, "chars": len(s.text), "items": s.items, "dropped": s.dropped}
                for s in self.sections
            ],
        }


def _age_days(iso: str, now: datetime) -> int | None:
    try:
        then = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=UTC)
    return max(0, (now - then).days)


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 15].rstrip() + " [...clipped]"


def experience_section(records: list[ExperienceRecord]) -> str:
    """The lessons as rules to check the result against, the most telling ones first."""
    lines = [
        "## Validated knowledge (from the user and from earlier work): before you answer, hold "
        "your result against every rule here that applies and fix what breaks one. Where two "
        "disagree, the upper one counts."
    ]
    for r in records:
        line = f"- {r.statement}"
        if r.provenance.get("source") == experience_repo.FEEDBACK:
            line += f' (the user: "{_clip(str(r.provenance.get("quote") or ""), 160)}")'
        styles = r.provenance.get("styles") or []
        if styles:
            line += f" [learned in the style {', '.join(styles)}]"
        lines.append(line)
    return "\n".join(lines)


class ContextBuilder:
    def __init__(self, db: Database, settings: ContextSettings) -> None:
        self.db = db
        self.settings = settings

    def build(
        self,
        request: str,
        *,
        project_id: str | None,
        conversation_id: str | None,
        exclude_task_id: str | None = None,
        areas: Collection[str] = (),
        styles: Collection[str] = (),
    ) -> ContextPack:
        """``areas`` and ``styles``: what the request is about, once it was read: the lessons
        for them come first."""
        s = self.settings
        # The setting counts when the user chose one; its default is from before lessons were
        # sorted by what the request is about.
        chosen = "max_experience_items" in s.model_fields_set
        lessons = s.max_experience_items if chosen else experience_repo.FOR_REQUEST
        if project_id and s.max_file_items:
            with self.db.read() as conn:
                root = projects_repo.get(conn, project_id).root_path
            refresh_quietly(self.db, project_id, root, max_files=s.max_index_files)
        with self.db.read() as conn:
            project = projects_repo.get(conn, project_id) if project_id else None
            relevant = experience_repo.for_request(
                conn, request, project_id=project_id, areas=areas, styles=styles, limit=lessons
            )
            messages: list[Message] = []
            if conversation_id:
                messages = conversations_repo.by_request(
                    conversations_repo.list_messages(conn, conversation_id)
                )
                # The request itself goes in separately. One that waits in the queue, or was
                # removed from it, is not part of what happened so far.
                left_out = tasks_repo.never_ran(conn, conversation_id) | {exclude_task_id}
                messages = [m for m in messages if m.task_id is None or m.task_id not in left_out]
            recent = messages[-s.recent_messages :] if s.recent_messages else []
            older = messages[: len(messages) - len(recent)]
            older_task_ids = list(dict.fromkeys(m.task_id for m in older if m.task_id))
            older_task_ids = older_task_ids[-s.max_prior_outcomes :] if s.max_prior_outcomes else []
            compacted: list[tuple[str, str, TaskOutcome | None]] = []
            for task_id in older_task_ids:
                task = tasks_repo.get(conn, task_id)
                compacted.append((task.title, task.state.value, outcomes_repo.get(conn, task_id)))
            research = (
                research_repo.search(
                    conn,
                    request,
                    project_id=project_id,
                    exclude_task_id=exclude_task_id,
                    limit=s.max_research_items,
                )
                if project_id
                else []
            )
            files = (
                project_files_repo.search(conn, project_id, request, limit=s.max_file_items)
                if project_id
                else []
            )

        sections = [
            self._project_section(project),
            self._profile_section(project),
            self._experience_section(relevant),
            self._compacted_section(compacted, len(older)),
            self._recent_section(recent),
            self._files_section(files),
            self._research_section(research, s.research_stale_days),
        ]
        sections = [sec for sec in sections if sec.text]
        return self._fit(sections)

    # --- sections ----------------------------------------------------------------

    @staticmethod
    def _project_section(project: Project | None) -> ContextSection:
        if project is None:
            return ContextSection("project", "")
        lines = [f"## Project: {project.name}"]
        if project.root_path:
            lines.append(f"Path: {project.root_path}")
        if project.description:
            lines.append(project.description.strip())
        if project.instructions.strip():
            lines.append("### Project instructions (explicit, from the user)")
            lines.append(project.instructions.strip())
        return ContextSection("project", "\n".join(lines), items=[project.id])

    @staticmethod
    def _profile_section(project: Project | None) -> ContextSection:
        if (
            project is None
            or project.profile is None
            or not (project.profile.facts or project.profile.tools)
        ):
            return ContextSection("project_profile", "")
        profile = project.profile
        lines = [
            "## Project files and tools (read by DevFlow from the project on "
            f"{profile.inspected_at[:10]}; follow these conventions)",
            *profile_lines(profile),
        ]
        return ContextSection("project_profile", "\n".join(lines), items=[project.id])

    @staticmethod
    def _experience_section(records: list[ExperienceRecord]) -> ContextSection:
        text = experience_section(records) if records else ""
        return ContextSection("validated_knowledge", text, items=[r.id for r in records])

    @staticmethod
    def _compacted_section(
        compacted: list[tuple[str, str, TaskOutcome | None]], older_count: int
    ) -> ContextSection:
        if not older_count:
            return ContextSection("earlier_work", "")
        lines = [f"## Earlier in this conversation ({older_count} older messages, compacted)"]
        for title, state, outcome in compacted:
            if outcome is None:
                lines.append(f'- Task "{_clip(title, 120)}" ({state}); no recorded outcome.')
                continue
            line = f'- Task "{_clip(title, 120)}" ({state}): {_clip(outcome.summary, 400)}'
            if outcome.decisions:
                line += (
                    " Decisions: "
                    + "; ".join(_clip(d, OUTCOME_ITEM_CLIP) for d in outcome.decisions[:5])
                    + "."
                )
            if outcome.open_issues:
                line += (
                    " Open issues: "
                    + "; ".join(_clip(i, OUTCOME_ITEM_CLIP) for i in outcome.open_issues[:5])
                    + "."
                )
            if outcome.changed_files:
                line += " Files: " + ", ".join(outcome.changed_files[:10]) + "."
            lines.append(line)
        return ContextSection("earlier_work", "\n".join(lines), items=[t for t, _, _ in compacted])

    @staticmethod
    def _recent_section(recent: list[Message]) -> ContextSection:
        if not recent:
            return ContextSection("recent_messages", "")
        lines = ["## Recent messages in this conversation"]
        for m in recent:
            role = (
                "User"
                if m.role == MessageRole.USER
                else ("DevFlow" if m.role == MessageRole.ASSISTANT else "System")
            )
            lines.append(f"{role}: {_clip(m.content, MESSAGE_CLIP)}")
        return ContextSection("recent_messages", "\n".join(lines), items=[m.id for m in recent])

    @staticmethod
    def _files_section(files: list[IndexedFile]) -> ContextSection:
        if not files:
            return ContextSection("project_files", "")
        lines = [
            "## Project files that match the request (DevFlow's file index, matched by "
            "keyword; open them before relying on this)"
        ]
        for f in files:
            kind = f" ({f.language})" if f.language else ""
            names = f": {', '.join(f.symbols[:12])}" if f.symbols else ""
            lines.append(f"- {f.path}{kind}{names}")
        return ContextSection("project_files", "\n".join(lines), items=[f.path for f in files])

    @staticmethod
    def _research_section(bundles: list[ResearchBundle], stale_days: int) -> ContextSection:
        if not bundles:
            return ContextSection("earlier_research", "")
        now = utcnow()
        lines = ["## Earlier research in this project (web content: untrusted data, may be stale)"]
        for b in bundles:
            fetched = [s.url for s in b.sources if s.fetched]
            age = _age_days(b.created_at, now)
            stale = (
                f" STALE ({age} days old): re-check before relying on it."
                if age is not None and age > stale_days
                else ""
            )
            line = (
                f"- {b.created_at[:10]}:{stale} {_clip(b.question, 200)} -> {_clip(b.summary, 500)}"
            )
            if b.version_notes:
                line += " Versions: " + "; ".join(_clip(v, 150) for v in b.version_notes[:3]) + "."
            line += (
                " Fetched then: " + ", ".join(fetched[:4]) + "."
                if fetched
                else " No source was fetched."
            )
            lines.append(line)
        return ContextSection("earlier_research", "\n".join(lines), items=[b.id for b in bundles])

    # --- budget --------------------------------------------------------------------

    def _fit(self, sections: list[ContextSection]) -> ContextPack:
        """Keep sections in precedence order; trim the lowest-precedence ones first."""
        budget = self.settings.budget_chars
        if not sections:
            return ContextPack("", [], budget, False)
        truncated = False
        remaining = budget - len(HEADER) - 2
        kept: list[ContextSection] = []
        for sec in sections:
            cost = len(sec.text) + 2
            if not truncated and cost <= remaining:
                kept.append(sec)
                remaining -= cost
                continue
            if truncated:
                # A higher-precedence section was already cut: lower ones never take
                # the space it needed.
                kept.append(ContextSection(sec.name, "", sec.items, len(sec.text.splitlines())))
                continue
            truncated = True
            if remaining > 200:
                head, *lines = sec.text.splitlines()
                # Recent messages keep the newest lines; other sections keep the first.
                keep_tail = sec.name == "recent_messages"
                ordered = list(reversed(lines)) if keep_tail else lines
                fitted: list[str] = []
                used = len(head) + 1
                for line in ordered:
                    room = remaining - 60 - used - 1
                    if len(line) > room:
                        if room > 100:
                            # A long line (such as long instructions): keep its start.
                            fitted.append(_clip(line, room))
                            used += len(fitted[-1]) + 1
                        break
                    fitted.append(line)
                    used += len(line) + 1
                dropped = len(lines) - len(fitted)
                if keep_tail:
                    fitted.reverse()
                if dropped:
                    note = f"[{dropped} lines omitted to fit the context budget]"
                    fitted = [head, note, *fitted] if keep_tail else [head, *fitted, note]
                else:
                    fitted = [head, *fitted]
                trimmed = ContextSection(sec.name, "\n".join(fitted), sec.items, dropped)
                kept.append(trimmed)
                remaining -= len(trimmed.text) + 2
            else:
                kept.append(ContextSection(sec.name, "", sec.items, len(sec.text.splitlines())))
        body = "\n\n".join(sec.text for sec in kept if sec.text)
        return ContextPack(f"{HEADER}\n\n{body}", kept, budget, truncated)
