"""Intent interpretation: a request becomes a structured task brief (spec 5.2).

The interpretation is one read-only runtime call that returns a JSON object matching
BRIEF_SCHEMA. DevFlow then checks it with plain code: lists are cleaned, subtask
dependencies must name existing subtasks and form no cycle, and anything that does
not fit is dropped with a warning instead of being trusted.
"""

from __future__ import annotations

from typing import Any

from devflow.capabilities.needs import (
    KINDS,
    MAX_NEEDS,
    MODALITIES,
    normalize_modality,
    report_lines,
)
from devflow.core.redaction import redact_text
from devflow.domain.models import CapabilityNeed, SubtaskBrief, Task, TaskBrief

# Read-only tools for the interpretation call: it may look at the project to avoid
# asking questions the files answer (INT-004), but it cannot change anything.
READ_ONLY_TOOLS = ["Read", "Glob", "Grep"]
MAX_ITEMS = 30
MAX_ITEM_CHARS = 1_000
MAX_SUBTASKS = 20
MAX_RESEARCH_QUESTIONS = 3
# Recorded for every attempt to revise a brief after a plan review (see review.py).
REVISED_EVENT = "plan.revised"

_STR_LIST: dict[str, Any] = {"type": "array", "items": {"type": "string"}}

BRIEF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "One or two sentences: what is wanted."},
        "domain": {
            "type": "string",
            "description": "Main area, e.g. code, 3d_art, level_design, ui, animation, vfx, "
            "audio, qa, game_design, docs, other.",
        },
        "intended_output": {"type": "string", "description": "What should exist at the end."},
        "style": {"type": "string", "description": "Style the user asked for, in their words."},
        "complexity": {"type": "string", "enum": ["low", "medium", "high"]},
        "constraints": _STR_LIST,
        "likely_tools": _STR_LIST,
        "explicit_requirements": {
            **_STR_LIST,
            "description": "Only what the user actually asked for, in their own words.",
        },
        "inferred_assumptions": {
            **_STR_LIST,
            "description": "Everything you filled in yourself.",
        },
        "blocking_questions": {
            **_STR_LIST,
            "description": "Only questions only the user can answer (their preferences, "
            "their private context) that block the work and cannot be found in the project "
            "or reasonably assumed. Usually empty.",
        },
        "research_questions": {
            **_STR_LIST,
            "description": "Technical questions that official documentation or the web can "
            "answer (API behaviour, versions, compatibility). DevFlow researches these "
            "instead of asking the user. At most three; usually empty.",
        },
        "acceptance_criteria": {
            **_STR_LIST,
            "description": "Checkable conditions for the whole request.",
        },
        "capability_needs": {
            "type": "array",
            "description": "What the work needs beyond reading and editing files and "
            "running ordinary shell commands: programs (by executable name, e.g. rojo), "
            "MCP servers, desktop applications it must control (e.g. Roblox Studio), and "
            f"modalities ({', '.join(MODALITIES)}). Usually short or empty.",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "name": {"type": "string"},
                    "why": {"type": "string", "description": "What it is needed for."},
                    "required": {
                        "type": "boolean",
                        "description": "false when it only helps (e.g. a formatter).",
                    },
                },
                "required": ["kind", "name", "why"],
            },
        },
        "subtasks": {
            "type": "array",
            "description": "Separable parts, only when the request has them.",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Short id such as s1."},
                    "title": {"type": "string"},
                    "domain": {"type": "string"},
                    "depends_on": {**_STR_LIST, "description": "Keys of earlier subtasks."},
                    "acceptance_criteria": _STR_LIST,
                },
                "required": ["key", "title"],
            },
        },
    },
    "required": [
        "summary",
        "domain",
        "complexity",
        "explicit_requirements",
        "inferred_assumptions",
        "blocking_questions",
        "acceptance_criteria",
    ],
}

INTERPRETER_NOTE = (
    "You are DevFlow's intent interpreter for task {task_id}. Do not change files or run "
    "commands; you may read project files to avoid asking questions they answer. Return "
    "the structured brief only. Keep the user's own terminology and style words exactly. "
    "Put in explicit_requirements only what the user said; put anything you filled in "
    "under inferred_assumptions. Ask a blocking question only when the work cannot "
    "sensibly start without the answer and only the user knows it; put questions that "
    "documentation can answer in research_questions instead. Otherwise assume and say "
    "so. List in capability_needs only what the work really depends on beyond files and "
    "the shell, with why; do not list a program just because it would be convenient. "
    "Split into "
    "subtasks only when the request has separable parts, each with measurable "
    "acceptance criteria and dependencies by key."
)


REVISION_NOTE = INTERPRETER_NOTE + (
    " The user reviewed the plan from an earlier brief and asked for changes: return "
    "the whole revised brief. Apply the requested changes, keep everything they did "
    "not ask to change, and put the changes they asked for under explicit_requirements."
)


def interpretation_prompt(task: Task, context_text: str | None) -> str:
    request = f"# Request to interpret\n\n{task.request_text}"
    return f"{context_text}\n\n{request}" if context_text else request


def revision_prompt(task: Task, brief: TaskBrief, feedback: str, context_text: str | None) -> str:
    """The request, the brief the user reviewed, and the changes they asked for."""
    parts = [context_text] if context_text else []
    parts += [
        f"# Request to interpret\n\n{task.request_text}",
        "# The brief the user reviewed\n\n" + brief_section(brief),
        f"# Changes the user asked for\n\n{feedback}",
    ]
    return "\n\n".join(parts)


def _clean_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, (str, int, float)):
            text = redact_text(str(item).strip())[:MAX_ITEM_CHARS]
            if text and text not in out:
                out.append(text)
        if len(out) >= MAX_ITEMS:
            break
    return out


def _clean_text(value: Any, limit: int = MAX_ITEM_CHARS) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return redact_text(value.strip())[:limit]


def parse_brief(data: dict[str, Any] | None, *, source: str) -> tuple[TaskBrief | None, list[str]]:
    """Turn the runtime's structured output into a checked TaskBrief."""
    if not isinstance(data, dict):
        return None, ["the runtime returned no structured brief"]
    warnings: list[str] = []
    summary = _clean_text(data.get("summary"), 2_000)
    if summary is None:
        return None, ["the brief has no summary"]
    complexity = data.get("complexity")
    if complexity not in ("low", "medium", "high"):
        if complexity is not None:
            warnings.append(f"ignored unknown complexity {str(complexity)[:40]!r}")
        complexity = None
    domain = _clean_text(data.get("domain"), 60)

    subtasks: list[SubtaskBrief] = []
    keys: list[str] = []
    value = data.get("subtasks")
    raw_subtasks: list[Any] = value if isinstance(value, list) else []
    for raw in raw_subtasks[:MAX_SUBTASKS]:
        if not isinstance(raw, dict):
            continue
        key = _clean_text(raw.get("key"), 40)
        title = _clean_text(raw.get("title"), 300)
        if key is None or title is None or key in keys:
            warnings.append("dropped a subtask without a unique key and a title")
            continue
        deps = []
        for dep in _clean_list(raw.get("depends_on")):
            if dep in keys:  # only earlier subtasks: this also rules out cycles
                deps.append(dep)
            else:
                warnings.append(f"subtask {key}: dropped dependency {dep!r} (not an earlier key)")
        subtasks.append(
            SubtaskBrief(
                key=key,
                title=title,
                domain=_clean_text(raw.get("domain"), 60),
                depends_on=deps,
                acceptance_criteria=_clean_list(raw.get("acceptance_criteria")),
            )
        )
        keys.append(key)
    if len(raw_subtasks) > MAX_SUBTASKS:
        warnings.append(f"kept the first {MAX_SUBTASKS} subtasks")
    needs = _parse_needs(data.get("capability_needs"), warnings)

    brief = TaskBrief(
        summary=summary,
        domain=domain.lower() if domain else None,
        intended_output=_clean_text(data.get("intended_output")),
        style=_clean_text(data.get("style")),
        complexity=complexity,
        constraints=_clean_list(data.get("constraints")),
        likely_tools=_clean_list(data.get("likely_tools")),
        explicit_requirements=_clean_list(data.get("explicit_requirements")),
        inferred_assumptions=_clean_list(data.get("inferred_assumptions")),
        blocking_questions=_clean_list(data.get("blocking_questions")),
        research_questions=_clean_list(data.get("research_questions"))[:MAX_RESEARCH_QUESTIONS],
        acceptance_criteria=_clean_list(data.get("acceptance_criteria")),
        subtasks=subtasks,
        capability_needs=needs,
        source=source,
    )
    return brief, warnings


def _parse_needs(value: Any, warnings: list[str]) -> list[CapabilityNeed]:
    raw_needs: list[Any] = value if isinstance(value, list) else []
    needs: list[CapabilityNeed] = []
    seen: set[tuple[str, str]] = set()
    for raw in raw_needs:
        if not isinstance(raw, dict):
            continue
        kind = raw.get("kind")
        name = _clean_text(raw.get("name"), 100)
        if kind not in KINDS or name is None:
            warnings.append("dropped a capability need without a known kind and a name")
            continue
        if kind == "modality":
            name = normalize_modality(name)
        if (kind, name.lower()) in seen:
            continue
        seen.add((kind, name.lower()))
        required = raw.get("required")
        needs.append(
            CapabilityNeed(
                kind=kind,
                name=name,
                why=_clean_text(raw.get("why"), 300),
                required=required if isinstance(required, bool) else True,
            )
        )
        if len(needs) >= MAX_NEEDS:
            if len(raw_needs) > MAX_NEEDS:
                warnings.append(f"kept the first {MAX_NEEDS} capability needs")
            break
    return needs


def brief_section(brief: TaskBrief) -> str:
    """The brief as context for the execution run."""
    lines = ["# Task brief (from DevFlow's interpretation)", "", brief.summary]

    def block(title: str, items: list[str]) -> None:
        if items:
            lines.extend(["", f"{title}:", *[f"- {i}" for i in items]])

    if brief.intended_output:
        lines.extend(["", f"Intended output: {brief.intended_output}"])
    if brief.style:
        lines.append(f"Style: {brief.style}")
    block("Requirements stated by the user", brief.explicit_requirements)
    block("Assumptions (inferred, not stated by the user)", brief.inferred_assumptions)
    block("Constraints", brief.constraints)
    block("Answers from the user", brief.clarifications)
    block("Acceptance criteria", brief.acceptance_criteria)
    if brief.subtasks:
        lines.extend(["", "Subtasks:"])
        for s in brief.subtasks:
            after = f" (after {', '.join(s.depends_on)})" if s.depends_on else ""
            lines.append(f"- {s.key}: {s.title}{after}")
            lines.extend(f"  - done when: {c}" for c in s.acceptance_criteria)
    return "\n".join(lines)


def questions_message(brief: TaskBrief) -> str:
    lines = [brief.summary, "", "Before I start, I need to know:"]
    lines += [f"- {q}" for q in brief.blocking_questions]
    if brief.inferred_assumptions:
        lines += ["", "What I would assume otherwise:"]
        lines += [f"- {a}" for a in brief.inferred_assumptions]
    lines += [
        "",
        "Reply in this conversation; your reply goes to this task. To continue with the "
        "assumptions, reply that I should go ahead.",
    ]
    return "\n".join(lines)


def plan_message(brief: TaskBrief) -> str:
    """A short note for the conversation: what DevFlow understood, before the run."""
    lines = [f"Plan: {brief.summary}"]
    if brief.inferred_assumptions:
        lines += ["", "Assuming:", *[f"- {a}" for a in brief.inferred_assumptions]]
    if brief.acceptance_criteria:
        lines += ["", "Done when:", *[f"- {c}" for c in brief.acceptance_criteria]]
    if brief.subtasks:
        lines += [
            "",
            f"{len(brief.subtasks)} subtasks: " + ", ".join(s.title for s in brief.subtasks),
        ]
    needs = report_lines(brief.capability_needs)
    if needs:
        lines += ["", *needs]
    return "\n".join(lines)
