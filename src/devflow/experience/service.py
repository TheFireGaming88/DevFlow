"""Experience records: extraction from outcomes, review, promotion, invalidation."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.core.redaction import contains_secret, redact_text
from devflow.domain.enums import KnowledgeStatus, Scope
from devflow.domain.models import ExperienceRecord, Task, TaskOutcome
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.experience import patterns
from devflow.experience.extraction import MAX_EVIDENCE_CHARS, assess, refers_to_temp_path
from devflow.orchestrator.areas import BY_ID
from devflow.orchestrator.intake import Feedback, work_tags
from devflow.storage.db import Database
from devflow.storage.repositories import experience as experience_repo
from devflow.storage.repositories import library as library_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import tasks as tasks_repo
from devflow.storage.repositories.experience import normalize

log = get_logger("experience")


RATING = "the answer was rated good"
# What only holds in one project: a file, a path or a name out of its code.
_PROJECTS_OWN = re.compile(r"[/\\]|\b\w+\.[a-z]\w{1,5}\b|\w_\w|[a-z][A-Z]")


@dataclass
class ExtractionReport:
    created: list[ExperienceRecord] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    validated: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "created": [r.id for r in self.created if r.id not in self.validated],
            "rejected": self.rejected,
            "duplicates": self.duplicates,
            "validated": self.validated,
        }


def really_passed(outcome: TaskOutcome) -> bool:
    """Whether DevFlow itself ran checks for the work and all of them passed. What a run only
    says about itself proves nothing about its lessons."""
    checks = outcome.validation
    return not checks.checks_failed and any(
        c.startswith("DevFlow check") for c in checks.checks_passed
    )


class ExperienceService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def extract_from_outcome(
        self, task: Task, outcome: TaskOutcome, *, session_id: str | None = None
    ) -> ExtractionReport:
        """Store the lessons proposed in a structured outcome.

        They are project-scoped (or task-scoped without a project) whatever scope the
        runtime proposed; widening to global needs an explicit promotion (10.3). They stay
        candidates until something speaks for them: DevFlow's checks passed, another task
        found the same, or the user liked the answer.
        """
        report = ExtractionReport()
        lessons = outcome.metrics.get("lessons") or []
        with self.db.transaction() as conn:
            for item in lessons:
                if isinstance(item, dict):
                    self._propose(
                        conn,
                        task,
                        str(item.get("statement") or ""),
                        str(item.get("evidence") or ""),
                        report,
                        validation=outcome.validation.status.value,
                        facts={
                            "session_id": session_id,
                            "models": outcome.metrics.get("effective_models"),
                            "proposed_scope": item.get("scope") or "project",
                            "source": "runtime-proposed lesson",
                        },
                    )
            if really_passed(outcome):
                for record in experience_repo.of_task(conn, task.id, KnowledgeStatus.CANDIDATE):
                    if record.kind == "lesson":
                        self._confirm(conn, record, "DevFlow's checks passed", task.id)
                        report.validated.append(record.id)
        log.info(
            "task %s: %d candidates, %d rejected, %d duplicates, %d validated",
            task.id,
            len(report.created),
            len(report.rejected),
            len(report.duplicates),
            len(report.validated),
        )
        return report

    def _propose(
        self,
        conn: sqlite3.Connection,
        task: Task,
        statement: str,
        evidence: str,
        report: ExtractionReport,
        *,
        validation: str,
        facts: dict[str, Any],
        area: str | None = None,
        style: str | None = None,
    ) -> None:
        statement, evidence = statement.strip(), evidence.strip()[:MAX_EVIDENCE_CHARS]
        verdict = assess(statement, evidence, validation_status=validation)
        known = experience_repo.find_similar(conn, statement, task.project_id)
        reason = "" if verdict.accepted else verdict.reason
        if known is not None and known.status == KnowledgeStatus.REJECTED:
            reason = reason or "the user discarded it before"
        if reason:
            report.rejected.append({"statement": redact_text(statement)[:200], "reason": reason})
            return
        if known is not None:
            report.duplicates.append(known.id)
            again = known.provenance.get("task_id") not in (None, task.id)
            if (
                again
                and known.status == KnowledgeStatus.CANDIDATE
                and "hypothesis" not in (known.kind, verdict.kind)
            ):
                experience_repo.revise(conn, known.id, evidence=[*known.evidence, evidence])
                self._confirm(conn, known, "another task found the same", task.id)
                report.validated.append(known.id)
            return
        areas, styles = work_tags(conn, task)
        record = experience_repo.create(
            conn,
            project_id=task.project_id,
            scope=Scope.PROJECT if task.project_id else Scope.TASK,
            kind=verdict.kind,
            statement=statement,
            evidence=[evidence],
            confidence=verdict.confidence,
            provenance={
                "task_id": task.id,
                "conversation_id": task.conversation_id,
                "runtime": task.runtime,
                "validation": validation,
                "assessment": verdict.reason,
                "areas": [area] if area else areas,
                "styles": [style] if style else styles,
                **facts,
            },
        )
        report.created.append(record)

    @staticmethod
    def _confirm(
        conn: sqlite3.Connection, record: ExperienceRecord, why: str, task_id: str
    ) -> ExperienceRecord:
        """Validate a lesson for a reason DevFlow saw, without asking the user."""
        return experience_repo.update_status(
            conn,
            record.id,
            KnowledgeStatus.VALIDATED,
            confidence=max(record.confidence, 0.75),
            provenance_update={
                "validated_by": "devflow",
                "validated_via": why,
                "validated_task": task_id,
            },
        )

    def propose(
        self,
        task: Task,
        statement: str,
        evidence: str,
        *,
        area: str | None = None,
        style: str | None = None,
    ) -> ExtractionReport:
        """A lesson written down while the work runs."""
        report = ExtractionReport()
        with self.db.transaction() as conn:
            self._propose(
                conn,
                task,
                statement,
                evidence,
                report,
                validation="partial",
                facts={"source": "lesson noted during the work"},
                area=area,
                style=style,
            )
        return report

    # --- what the user says -----------------------------------------------------------------

    def learn_feedback(
        self, task: Task, feedback: list[Feedback], *, earlier: bool = False
    ) -> list[ExperienceRecord]:
        """Keep what the user said about a result as lessons that hold at once: their own word
        is the validation. ``earlier``: they said it in ``task`` about the work before it.
        Returns what is new."""
        learned: list[ExperienceRecord] = []
        with self.db.transaction() as conn:
            areas, styles = work_tags(conn, task, earlier=earlier)
            for item in feedback:
                quote = item.quote.strip()[:MAX_EVIDENCE_CHARS]
                verdict = assess(item.statement, quote, validation_status="passed")
                if not item.lasting or not verdict.accepted:
                    continue
                facts = {
                    "source": experience_repo.FEEDBACK,
                    "quote": quote,
                    "areas": areas,
                    "styles": styles,
                    "validated_by": "user",
                    "validated_via": experience_repo.FEEDBACK,
                }
                known = experience_repo.find_duplicate(conn, item.statement, task.project_id)
                if known is not None:  # said again: it counts again, also after a removal
                    if quote not in known.evidence:
                        experience_repo.revise(conn, known.id, evidence=[*known.evidence, quote])
                    record = experience_repo.update_status(
                        conn, known.id, KnowledgeStatus.VALIDATED, provenance_update=facts
                    )
                    if known.status != KnowledgeStatus.VALIDATED:
                        learned.append(record)
                    continue
                scope = self._reach(conn, task, item.statement, areas, styles)
                learned.append(
                    experience_repo.create(
                        conn,
                        # Taste belongs to the user: it stays when the project is forgotten.
                        project_id=None if scope == Scope.GLOBAL else task.project_id,
                        scope=scope,
                        kind="lesson",
                        statement=item.statement.strip(),
                        evidence=[quote],
                        confidence=0.9,
                        provenance={
                            "task_id": task.id,
                            "conversation_id": task.conversation_id,
                            **facts,
                        },
                        status=KnowledgeStatus.VALIDATED,
                    )
                )
        return learned

    @staticmethod
    def _reach(
        conn: sqlite3.Connection,
        task: Task,
        statement: str,
        areas: list[str],
        styles: list[str],
    ) -> Scope:
        """Taste holds in every project; what names something of this one, only here."""
        project = projects_repo.get(conn, task.project_id) if task.project_id else None
        said = f" {normalize(statement)} "
        named = project is not None and f" {normalize(project.name)} " in said
        taste = bool(styles) or any(BY_ID[a].seen or BY_ID[a].media for a in areas if a in BY_ID)
        if taste and not named and not _PROJECTS_OWN.search(statement):
            return Scope.GLOBAL
        return Scope.PROJECT if project is not None else Scope.TASK

    def rate(self, task_id: str, rating: int, note: str = "") -> list[str]:
        """Keep what the user thinks of an answer: 1 good, -1 not good, 0 neither. A good one
        speaks for the lessons its task proposed. Returns the lessons that hold now."""
        with self.db.transaction() as conn:
            tasks_repo.get(conn, task_id)
            library_repo.rate_task(conn, task_id, rating, redact_text(note)[:MAX_EVIDENCE_CHARS])
            if rating > 0:
                proposed = experience_repo.of_task(conn, task_id, KnowledgeStatus.CANDIDATE)
                return [self._confirm(conn, r, RATING, task_id).id for r in proposed]
            for record in experience_repo.of_task(conn, task_id, KnowledgeStatus.VALIDATED):
                if record.provenance.get("validated_via") == RATING:  # the opinion changed
                    experience_repo.update_status(conn, record.id, KnowledgeStatus.CANDIDATE)
        return []

    def learner(self, task: Task, outcome: TaskOutcome, session_id: str) -> dict[str, Any]:
        """Adapter for ExecutionRunner's learning hook."""
        return self.extract_from_outcome(task, outcome, session_id=session_id).as_dict()

    def note_failure_patterns(self, task: Task) -> dict[str, Any]:
        """Propose or extend a candidate for each check failure this task repeated (EXP-005).

        A pattern still under review is rewritten with the new count and evidence; a
        validated one only gains the evidence (its text is what the user approved); a
        rejected or retired one is left alone, so a declined pattern is not proposed again.
        """
        report: dict[str, Any] = {"created": [], "updated": [], "declined": []}
        if task.project_id is None:
            return report
        with self.db.transaction() as conn:
            for pattern in patterns.repeated_in_task(conn, task.project_id, task.id):
                example = self._example(pattern)
                statement = patterns.pattern_statement(pattern, example)
                evidence = [
                    redact_text(patterns.evidence_line(o))[:MAX_EVIDENCE_CHARS]
                    for o in pattern.occurrences
                ]
                facts = {
                    "source": "repeated check failure",
                    "command": pattern.command,
                    "pattern_key": pattern.key,
                    "tasks": pattern.task_ids,
                    "fixed_in": [o.task_id for o in pattern.occurrences if o.fixed],
                }
                existing = experience_repo.find_by_pattern(
                    conn, task.project_id, pattern.command, pattern.key
                )
                if existing is None:
                    record = experience_repo.create(
                        conn,
                        project_id=task.project_id,
                        scope=Scope.PROJECT,
                        kind=patterns.KIND,
                        statement=statement,
                        evidence=evidence,
                        confidence=patterns.confidence_for(pattern),
                        provenance={**facts, "task_id": task.id, "runtime": task.runtime},
                    )
                    report["created"].append(record.id)
                elif existing.status == KnowledgeStatus.CANDIDATE:
                    experience_repo.revise(
                        conn,
                        existing.id,
                        statement=statement,
                        evidence=evidence,
                        confidence=patterns.confidence_for(pattern),
                        provenance_update=facts,
                    )
                    report["updated"].append(existing.id)
                elif existing.status == KnowledgeStatus.VALIDATED:
                    experience_repo.revise(
                        conn, existing.id, evidence=evidence, provenance_update=facts
                    )
                    report["updated"].append(existing.id)
                else:
                    report["declined"].append(existing.id)
        if any(report.values()):
            log.info("task %s: failure patterns %s", task.id, report)
        return report

    @staticmethod
    def _example(pattern: patterns.Pattern) -> str:
        """The latest failure line, unless it holds a secret or a temporary path."""
        line = pattern.occurrences[-1].failure or ""
        if not line or contains_secret(line) or refers_to_temp_path(line):
            return pattern.key
        return redact_text(line)[:200]

    def get(self, record_id: str) -> ExperienceRecord:
        with self.db.read() as conn:
            return experience_repo.get(conn, record_id)

    def list_records(
        self, *, status: KnowledgeStatus | None = None, project_id: str | None = None
    ) -> list[ExperienceRecord]:
        with self.db.read() as conn:
            return experience_repo.list_records(conn, status=status, project_id=project_id)

    def promote(
        self,
        record_id: str,
        *,
        scope: Scope | None = None,
        confidence: float | None = None,
        decided_by: str = "user",
        channel: str = "cli",
        note: str | None = None,
    ) -> ExperienceRecord:
        if confidence is not None and not 0.0 <= confidence <= 1.0:
            raise ValidationError("confidence must be between 0 and 1")
        with self.db.transaction() as conn:
            current = experience_repo.get(conn, record_id)
            if current.status != KnowledgeStatus.CANDIDATE:
                raise InvalidTransitionError(
                    f"{record_id} is {current.status.value}; only candidates can be promoted"
                )
            if scope == Scope.PROJECT and current.project_id is None:
                raise ValidationError("this record has no project; choose task, domain or global")
            return experience_repo.update_status(
                conn,
                record_id,
                KnowledgeStatus.VALIDATED,
                scope=scope,
                confidence=confidence,
                provenance_update={
                    "validated_by": decided_by,
                    "validated_via": channel,
                    "validation_note": note,
                },
            )

    def reject(
        self, record_id: str, *, reason: str, decided_by: str = "user", channel: str = "cli"
    ) -> ExperienceRecord:
        with self.db.transaction() as conn:
            current = experience_repo.get(conn, record_id)
            if current.status != KnowledgeStatus.CANDIDATE:
                raise InvalidTransitionError(
                    f"{record_id} is {current.status.value}; only candidates can be rejected"
                )
            return experience_repo.update_status(
                conn,
                record_id,
                KnowledgeStatus.REJECTED,
                reason=reason,
                provenance_update={"rejected_by": decided_by, "rejected_via": channel},
            )

    def invalidate(
        self, record_id: str, *, reason: str, decided_by: str = "user", channel: str = "cli"
    ) -> ExperienceRecord:
        """Retire a validated record; it stays for audit but no longer reaches context."""
        with self.db.transaction() as conn:
            current = experience_repo.get(conn, record_id)
            if current.status != KnowledgeStatus.VALIDATED:
                raise InvalidTransitionError(
                    f"{record_id} is {current.status.value}; only validated records can be "
                    "invalidated"
                )
            return experience_repo.update_status(
                conn,
                record_id,
                KnowledgeStatus.SUPERSEDED,
                reason=reason,
                provenance_update={"invalidated_by": decided_by, "invalidated_via": channel},
            )

    def restore(self, record_id: str) -> ExperienceRecord:
        """Take a removal back: the lesson is again what it was before."""
        before = {
            KnowledgeStatus.REJECTED: KnowledgeStatus.CANDIDATE,
            KnowledgeStatus.SUPERSEDED: KnowledgeStatus.VALIDATED,
        }
        with self.db.transaction() as conn:
            current = experience_repo.get(conn, record_id)
            if current.status not in before:
                raise InvalidTransitionError(f"{record_id} was not removed")
            return experience_repo.update_status(conn, record_id, before[current.status])
