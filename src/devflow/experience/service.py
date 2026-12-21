"""Experience records: extraction from outcomes, review, promotion, invalidation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.core.redaction import contains_secret, redact_text
from devflow.domain.enums import KnowledgeStatus, Scope
from devflow.domain.models import ExperienceRecord, Task, TaskOutcome
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.experience import patterns
from devflow.experience.extraction import MAX_EVIDENCE_CHARS, assess, refers_to_temp_path
from devflow.storage.db import Database
from devflow.storage.repositories import experience as experience_repo

log = get_logger("experience")


@dataclass
class ExtractionReport:
    created: list[ExperienceRecord] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "created": [r.id for r in self.created],
            "rejected": self.rejected,
            "duplicates": self.duplicates,
        }


class ExperienceService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def extract_from_outcome(
        self, task: Task, outcome: TaskOutcome, *, session_id: str | None = None
    ) -> ExtractionReport:
        """Store candidate lessons proposed in a structured outcome.

        Candidates are project-scoped (or task-scoped without a project) whatever scope
        the runtime proposed; widening to global needs an explicit promotion (10.3).
        """
        report = ExtractionReport()
        lessons = outcome.metrics.get("lessons") or []
        with self.db.transaction() as conn:
            for item in lessons:
                if not isinstance(item, dict):
                    continue
                statement = str(item.get("statement") or "").strip()
                evidence = str(item.get("evidence") or "").strip()[:MAX_EVIDENCE_CHARS]
                verdict = assess(
                    statement, evidence, validation_status=outcome.validation.status.value
                )
                if not verdict.accepted:
                    report.rejected.append(
                        {"statement": redact_text(statement)[:200], "reason": verdict.reason}
                    )
                    continue
                duplicate = experience_repo.find_duplicate(conn, statement, task.project_id)
                if duplicate is not None:
                    report.duplicates.append(duplicate.id)
                    continue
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
                        "session_id": session_id,
                        "conversation_id": task.conversation_id,
                        "runtime": task.runtime,
                        "models": outcome.metrics.get("effective_models"),
                        "validation": outcome.validation.status.value,
                        "proposed_scope": item.get("scope") or "project",
                        "assessment": verdict.reason,
                        "source": "runtime-proposed lesson",
                    },
                )
                report.created.append(record)
        log.info(
            "task %s: %d candidates, %d rejected, %d duplicates",
            task.id,
            len(report.created),
            len(report.rejected),
            len(report.duplicates),
        )
        return report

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
