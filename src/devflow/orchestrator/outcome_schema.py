"""The structured outcome DevFlow asks a runtime for (shared by runs and collection)."""

from __future__ import annotations

from typing import Any

OUTCOME_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "response": {
            "type": "string",
            "description": "The complete answer for the user, in Markdown.",
        },
        "summary": {
            "type": "string",
            "description": "One to three sentences: what was done and the result.",
        },
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "decisions": {"type": "array", "items": {"type": "string"}},
        "open_issues": {"type": "array", "items": {"type": "string"}},
        "checks": {
            "type": "array",
            "description": "Checks you actually ran (tests, builds, commands) and their result.",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "status": {"type": "string", "enum": ["passed", "failed", "not_run"]},
                    "evidence": {"type": "string"},
                },
                "required": ["name", "status"],
            },
        },
        "lessons": {
            "type": "array",
            "description": (
                "Reusable lessons from this task that would help future work, each backed "
                "by evidence from this task. Leave empty when there is none."
            ),
            "items": {
                "type": "object",
                "properties": {
                    "statement": {"type": "string"},
                    "evidence": {"type": "string"},
                    "scope": {"type": "string", "enum": ["project", "domain", "global"]},
                },
                "required": ["statement", "evidence"],
            },
        },
    },
    "required": ["response", "summary"],
}


def check_outcome_shape(structured: dict[str, Any] | None) -> list[str]:
    """Minimal structural check of the outcome against OUTCOME_SCHEMA."""
    if structured is None:
        return ["missing"]
    problems = []
    for key in OUTCOME_SCHEMA["required"]:
        if not isinstance(structured.get(key), str) or not structured[key].strip():
            problems.append(f"'{key}' must be a non-empty string")
    for key in ("changed_files", "decisions", "open_issues", "checks", "lessons"):
        if key in structured and not isinstance(structured[key], list):
            problems.append(f"'{key}' must be a list")
    return problems


def claimed_checks(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Checks the runtime says it ran: (reported failed, reported passed).

    Reported passes are claims, so callers file them as unverified.
    """
    failed: list[str] = []
    passed: list[str] = []
    for check in data.get("checks") or []:
        if not isinstance(check, dict) or not check.get("name"):
            continue
        name = str(check["name"])[:200]
        status = str(check.get("status") or "not_run")
        if status == "failed":
            failed.append(f"runtime reported failed: {name}")
        elif status == "passed":
            passed.append(f"runtime reported passed: {name}")
    return failed, passed


def proposed_lessons(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "statement": str(item.get("statement"))[:1000],
            "evidence": str(item.get("evidence") or "")[:1000],
            "scope": item.get("scope") or "project",
        }
        for item in data.get("lessons") or []
        if isinstance(item, dict) and item.get("statement")
    ]


def str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(v) for v in value if isinstance(v, (str, int, float)) and str(v).strip()]
