"""Reading a request before it runs: its area, an English version, skills to look for.

One short call to a small model, without any tools. Its answer only adds: the user's
own words always go to the model that does the work, next to the translation, and when
the call fails the request runs as it was written, with the area guessed from words.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import Field

from devflow.domain.models import Record, TaskBrief
from devflow.orchestrator import areas as areas_mod
from devflow.storage.repositories import events as events_repo

EVENT = "task.intake"
MAX_SEARCHES = 4
MAX_TEXT = 12_000
MAX_ASKED = 20

AIM = (
    "# Aim for the best result\n\n"
    "Before you start, decide as an expert of this field what an excellent result is here, and "
    "three to six things you can see or measure that tell it from an ordinary one. Where the "
    "user left something open, choose what serves their purpose best and say so in the answer. "
    "Then build, hold the result against those things and every point asked for, and fix what "
    "falls short before you answer. Do not add what nobody asked for."
)

LANGUAGES = {
    "it": "Italian", "en": "English", "es": "Spanish", "fr": "French", "de": "German",
    "pt": "Portuguese", "nl": "Dutch", "pl": "Polish", "ru": "Russian", "uk": "Ukrainian",
    "tr": "Turkish", "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "ar": "Arabic",
    "ro": "Romanian", "el": "Greek", "cs": "Czech", "sv": "Swedish",
}  # fmt: skip

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "language": {
            "type": "string",
            "description": "ISO 639-1 code of the language the request is written in, e.g. it.",
        },
        "kind": {
            "type": "string",
            "enum": ["make", "change", "question", "talk"],
            "description": "make: something new; change: alter or fix what exists; question: "
            "wants an answer, nothing is built; talk: a greeting or a remark.",
        },
        "english": {
            "type": "string",
            "description": "The whole request in clear English, nothing added and nothing left "
            "out. Names, paths, code, numbers and quoted text stay as they are. Empty if the "
            "request is already in English.",
        },
        "asked": {
            "type": "array",
            "items": {"type": "string"},
            "description": "What the request wants, as a list to tick off at the end, written in "
            "the language of the request and never translated: one short point for each thing, "
            "in the request's order, concrete enough to check "
            "by looking. Include every wish, quality and limit the user names, and nothing they "
            "did not say. Empty for a question, talk, or a request for one single thing.",
        },
        "areas": {
            "type": "array",
            "items": {"type": "string", "enum": [a.id for a in areas_mod.AREAS]},
            "description": "The areas of the work, main one first, at most three.",
        },
        "searches": {
            "type": "array",
            "description": "What to look up in a public directory of agent skills. A skill is "
            "a page of expert instructions for one kind of work. At most four, each for a "
            "different part of the work. Search whenever an expert's instructions could make "
            "the result better: anything people will look at, hear or play, game balance, "
            "writing, a web page, a slow or unsafe system, work with known traps. Empty for a "
            "question, talk, or a small edit such as a rename, a typo or one value.",
            "items": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Two to four English words: the technology and the kind "
                        "of work, e.g. 'roblox datastore' or 'maya hard surface modeling'. Name "
                        "the engine and the applications this project uses, never a different "
                        "tool; if they are unknown, name only the kind of work.",
                    },
                    "part": {
                        "type": "string",
                        "description": "The part of the request it is for, in the request's "
                        "language, in a few words.",
                    },
                },
                "required": ["query", "part"],
            },
        },
    },
    "required": ["language", "kind", "english", "asked", "areas", "searches"],
}

NOTE = (
    "You sort requests for DevFlow, a tool for making software and games. You do not carry "
    "the request out and you do not answer it; you only fill in the form about it."
)


class SkillSearch(Record):
    query: str
    part: str = ""


class Intake(Record):
    language: str = "en"
    kind: Literal["make", "change", "question", "talk"] = "change"
    english: str = ""
    asked: list[str] = Field(default_factory=list)  # what the request wants, point by point
    areas: list[str] = Field(default_factory=list)
    searches: list[SkillSearch] = Field(default_factory=list)
    programs: list[str] = Field(default_factory=list)  # what this user works with
    source: str = ""  # who read it: the model, or "words" for the fallback

    @property
    def builds(self) -> bool:
        return self.kind in ("make", "change")

    @property
    def language_name(self) -> str:
        return LANGUAGES.get(self.language, self.language)


def prompt(
    request: str,
    *,
    brief: TaskBrief | None = None,
    profile: str | None = None,
    earlier: list[str] | None = None,
    installed: list[str] | None = None,
    programs: list[str] | None = None,
) -> str:
    parts = ["# The areas", "\n".join(f"- {a.id}: {a.about}" for a in areas_mod.AREAS)]
    if profile:
        parts += ["# The project", profile]
    if programs:
        parts += ["# The user's programs", areas_mod.programs_note(programs)]
    if earlier:
        parts += [
            "# What the user asked before in this conversation",
            "\n".join(f"- {e[:400]}" for e in earlier),
        ]
    if installed:
        parts += ["# Skills it already has (do not search for these again)", ", ".join(installed)]
    if brief is not None and brief.subtasks:
        parts += ["# Its parts", "\n".join(f"- {s.title}" for s in brief.subtasks)]
    parts += ["# The request", f"<request>\n{request[:MAX_TEXT]}\n</request>"]
    return "\n\n".join(parts)


def parse(data: Any, request: str, *, source: str) -> Intake | None:
    if not isinstance(data, dict):
        return None
    language = str(data.get("language") or "en").strip().lower()[:2]
    kind = data.get("kind")
    english = str(data.get("english") or "").strip()
    searches: list[SkillSearch] = []
    for item in data.get("searches") or []:
        query = str(item.get("query") or "").strip() if isinstance(item, dict) else ""
        if len(query) > 2 and query.lower() not in [s.query.lower() for s in searches]:
            part = str(item.get("part") or "").strip()[:120]
            searches.append(SkillSearch(query=query[:80], part=part))
    return Intake(
        language=language if re.fullmatch(r"[a-z]{2}", language) else "en",
        kind=kind if kind in ("make", "change", "question", "talk") else "change",
        # A translation much shorter than a long request has lost something.
        english=""
        if language == "en" or len(english) < len(request.strip()) * 0.4
        else english[: MAX_TEXT * 2],
        asked=[p for p in (str(a).strip()[:300] for a in data.get("asked") or []) if p][:MAX_ASKED],
        areas=[a.id for a in areas_mod.known([str(a) for a in data.get("areas") or []])],
        searches=searches[:MAX_SEARCHES],
        source=source,
    )


def fallback(request: str) -> Intake:
    return Intake(areas=areas_mod.guess(request), source="words")


def request_section(request: str, intake: Intake | None) -> str:
    """The request as the working model gets it: in English with the original beside it, what
    it wants point by point, and how high to aim."""
    parts = [_worded(request, intake)]
    if intake is not None and intake.builds:
        if intake.asked:
            points = "\n".join(f"{n}. {point}" for n, point in enumerate(intake.asked, 1))
            parts.append(
                "# What it asks for, point by point\n\n"
                f"{points}\n\nThis list only helps to forget nothing: the request itself counts."
            )
        seen = any(a.seen for a in areas_mod.known(intake.areas))
        if intake.kind == "make" or len(intake.asked) > 2 or seen:
            parts.append(AIM)
    return "\n\n".join(parts)


def _worded(request: str, intake: Intake | None) -> str:
    if intake is None or intake.language == "en":
        return f"# Request\n\n{request}"
    answer = (
        f"Write everything the user reads (your summary, questions, texts they asked for "
        f"without naming a language) in {intake.language_name}. Code, names and files follow "
        "the project's own language."
    )
    if not intake.english:
        return f"# Request\n\n{request}\n\n{answer}"
    return (
        f"# Request\n\n{intake.english}\n\n# The same request in the user's own words "
        f"({intake.language_name})\n\n{request}\n\nThe English text is a translation: where the "
        f"two differ, the user's own words count. {answer}"
    )


def recorded_intake(conn: Any, task_id: str) -> Intake | None:
    payload = events_repo.latest_payload(conn, task_id, EVENT)
    if payload is None:
        return None
    return Intake.model_validate({k: v for k, v in payload.items() if k in Intake.model_fields})
