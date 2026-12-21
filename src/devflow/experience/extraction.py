"""Filters that decide which proposed lessons may become experience candidates.

Spec 4.3 (selective learning): keep reusable, evidence-backed information; drop
secrets, temporary paths, raw transcripts, chatter, and unverified assertions. A
candidate never influences later work until a person validates it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from devflow.core.redaction import contains_secret

MIN_STATEMENT_CHARS = 15
MAX_STATEMENT_CHARS = 600
MAX_EVIDENCE_CHARS = 1_000

_TEMP_PATH = re.compile(
    r"(/tmp/|/var/folders/|/private/var/|\\AppData\\Local\\Temp\\|%TEMP%|\$TMPDIR)",
    re.IGNORECASE,
)
_SPECULATIVE = re.compile(
    r"\b(might|maybe|perhaps|probably|possibly|could be|i think|i guess|seems to|likely)\b",
    re.IGNORECASE,
)
_TRANSCRIPT = re.compile(r"^\s*(user|assistant|human|system)\s*:", re.IGNORECASE | re.MULTILINE)


def refers_to_temp_path(text: str) -> bool:
    return bool(_TEMP_PATH.search(text))


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reason: str
    kind: str = "lesson"
    confidence: float = 0.0


def assess(statement: str, evidence: str, *, validation_status: str) -> Verdict:
    text = statement.strip()
    if len(text) < MIN_STATEMENT_CHARS:
        return Verdict(False, "too short to be reusable")
    if len(text) > MAX_STATEMENT_CHARS:
        return Verdict(False, "too long; looks like raw output rather than a lesson")
    if contains_secret(text) or contains_secret(evidence):
        return Verdict(False, "contains a secret")
    if _TEMP_PATH.search(text):
        return Verdict(False, "refers to a temporary path")
    if _TRANSCRIPT.search(text):
        return Verdict(False, "looks like a transcript excerpt")
    if not evidence.strip():
        return Verdict(False, "no evidence")
    if validation_status == "failed":
        return Verdict(
            True, "accepted as a hypothesis: the task's validation failed", "hypothesis", 0.3
        )
    if _SPECULATIVE.search(text):
        return Verdict(True, "accepted as a hypothesis: speculative wording", "hypothesis", 0.3)
    confidence = 0.6 if validation_status == "passed" else 0.5
    return Verdict(True, "accepted", "lesson", confidence)
