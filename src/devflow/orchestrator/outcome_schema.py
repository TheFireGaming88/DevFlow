"""The structured outcome DevFlow asks a runtime for (shared by runs and collection)."""

from __future__ import annotations

import json
import re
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


# What DevFlow asks of its own runs: the answer as plain text, and this block only when
# there is something to record. A schema for the whole answer makes the model write it twice
# and takes extra requests even for one word (measured).
REPORT_NOTE = (
    "Write your answer for the user as normal text. When you changed or checked something, "
    "end with one block that only DevFlow reads:\n"
    "```devflow\n"
    '{"summary": "one or two sentences", "checks": [{"name": "...", "status": '
    '"passed|failed|not_run"}], "decisions": ["..."], "open_issues": ["..."], "lessons": '
    '[{"statement": "...", "evidence": "..."}], "unfinished": [{"point": "...", "why": "...", '
    '"blocked": false}]}\n'
    "```\n"
    "Leave out empty keys. List only checks you really ran, and a lesson only when this task "
    "gave evidence for it. `unfinished` names, honestly, every point of the request that is not "
    "done or that you could not see working; `blocked` is true when only the user can clear it. "
    "DevFlow then lets you go on with the others."
)
MADE_NOTE = (
    "Name in the same block the finished pictures, videos and sounds the user asked for, best "
    'first: `"made": ["media/trailer.mp4"]`. DevFlow shows them under your answer. Leave out '
    "drafts, checks and parts of another file."
)
_REPORT_RE = re.compile(r"\n*```devflow[ \t]*\n(.*?)(?:\n?```[ \t]*|\Z)", re.DOTALL)
_LISTS = ("changed_files", "decisions", "open_issues", "checks", "lessons", "made")


def split_report(text: str) -> tuple[str, dict[str, Any] | None]:
    """The answer without DevFlow's blocks, and what the blocks said (None: no block)."""
    report: dict[str, Any] | None = None
    for match in _REPORT_RE.finditer(text):
        report = report or {}
        try:
            data = json.loads(match.group(1))
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if isinstance(data.get("summary"), str):
            report["summary"] = data["summary"]
        for key in _LISTS:
            if isinstance(data.get(key), list):
                report[key] = [*report.get(key, []), *data[key]]
        report["unfinished"] = data.get("unfinished")  # as it stands at the end
    return (text if report is None else _REPORT_RE.sub("\n\n", text)).strip(), report


def check_outcome_shape(structured: dict[str, Any] | None) -> list[str]:
    """Minimal structural check of the outcome against OUTCOME_SCHEMA."""
    if structured is None:
        return ["missing"]
    problems = []
    for key in OUTCOME_SCHEMA["required"]:
        if not isinstance(structured.get(key), str) or not structured[key].strip():
            problems.append(f"'{key}' must be a non-empty string")
    for key in _LISTS:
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


def unfinished(data: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The points of the request the runtime says are not done: point, why, blocked."""
    found = (data or {}).get("unfinished")
    return [
        {
            "point": str(item["point"]).strip()[:400],
            "why": str(item.get("why") or "").strip()[:400],
            "blocked": item.get("blocked") is True,
        }
        for item in (found if isinstance(found, list) else [])
        if isinstance(item, dict) and str(item.get("point") or "").strip()
    ]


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
