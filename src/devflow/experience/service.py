"""Experience records: extraction from outcomes, review, promotion, invalidation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from devflow.core.logging_setup import get_logger
from devflow.core.redaction import redact_text
from devflow.domain.enums import KnowledgeStatus, Scope
from devflow.domain.models import ExperienceRecord, Task, TaskOutcome
from devflow.errors import InvalidTransitionError, ValidationError
from devflow.experience.extraction import MAX_EVIDENCE_CHARS, assess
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
