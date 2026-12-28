"""Reading a request before it runs: its area, an English version, skills to look for, the
styles it names, and what it says about earlier results that should hold from now on.

One short call to a small model, without any tools. Its answer only adds: the user's
own words always go to the model that does the work, next to the translation, and when
the call fails the request runs as it was written, with the area guessed from words.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, Literal

from pydantic import Field

from devflow.domain.models import Record, Task, TaskBrief
from devflow.orchestrator import areas as areas_mod
from devflow.repertoire.styles import KINDS, Style, folded, named_in
from devflow.storage.repositories import events as events_repo

EVENT = "task.intake"
MAX_SEARCHES = 4
MAX_TEXT = 12_000
MAX_ASKED = 20
MAX_FEEDBACK = 5
MAX_RESULT = 800  # of the last answer, so that a remark about it can be understood
BUILDING = ("make", "change")
# Which work a kind of style is for. A word such as "anime" can name a style of every kind.
KIND_AREAS = {
    "model": {"modeling_3d", "sculpting", "materials"},
    "vfx": {"vfx"},
    "animation": {"animation"},
    "world": {"level_design"},
    "light": {"lighting", "level_design"},
    "ui": {"ui"},
    "sound": {"audio"},
}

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
        "difficulty": {
            "type": "string",
            "enum": ["light", "simple", "normal", "hard", "extreme"],
            "description": "How hard it is to do this well. light: a remark, a short question, one "
            "value, a rename. simple: one clear thing in one or two places, a plain text, an "
            "ordinary question about the project. normal: a feature, a screen, a model or a "
            "document of ordinary size with a known way to do it. hard: several systems that must "
            "fit together, a whole game or map, a detailed creature, a fault whose cause is "
            "unknown, money, purchases, trading or saved data. extreme: hard, large and new, where "
            "an error costs days. Judge the work, not the length of the text; in doubt the "
            "higher one.",
        },
        "difficulty_why": {
            "type": "string",
            "description": "Why, for the user: one sentence of at most 15 words about this work, "
            "in the language of 'language', so in Italian for an Italian request.",
        },
        "feedback": {
            "type": "array",
            "description": "What the user says here about results they got before, when it should "
            "hold for later work too: a correction, a dislike, a preference, praise. Only what "
            "they really say. Empty for a plain new request.",
            "items": {
                "type": "object",
                "properties": {
                    "statement": {
                        "type": "string",
                        "description": "A general rule in English that helps someone who has not "
                        "seen this conversation, e.g. 'Keep the outlines of anime models thin'.",
                    },
                    "quote": {
                        "type": "string",
                        "description": "The user's own words it comes from, copied exactly.",
                    },
                    "lasting": {
                        "type": "boolean",
                        "description": "true: a rule for later work; false: only this result.",
                    },
                },
                "required": ["statement", "quote", "lasting"],
            },
        },
    },
    "required": ["language", "kind", "english", "asked", "areas", "searches", "difficulty",
                 "difficulty_why", "feedback"],
}  # fmt: skip

NOTE = (
    "You sort requests for DevFlow, a tool for making software and games. You do not carry "
    "the request out and you do not answer it; you only fill in the form about it."
)

FEEDBACK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"feedback": SCHEMA["properties"]["feedback"]},
    "required": ["feedback"],
}


def schema(styles: Iterable[Style]) -> dict[str, Any]:
    """The form with the styles this user has."""
    ids = [s.id for s in styles]
    if not ids:
        return SCHEMA
    field = {
        "type": "array",
        "items": {"type": "string", "enum": ids},
        "description": "Only styles the request names or clearly describes, usually at most one "
        "of a kind. Empty when it asks for none.",
    }
    return {
        "type": "object",
        "properties": {**SCHEMA["properties"], "styles": field},
        "required": [*SCHEMA["required"], "styles"],
    }


class SkillSearch(Record):
    query: str
    part: str = ""


class Feedback(Record):
    """What the user said about a result."""

    statement: str
    quote: str
    lasting: bool = False


class Intake(Record):
    language: str = "en"
    kind: Literal["make", "change", "question", "talk"] = "change"
    english: str = ""
    asked: list[str] = Field(default_factory=list)  # what the request wants, point by point
    areas: list[str] = Field(default_factory=list)
    searches: list[SkillSearch] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)  # named here; keywords first
    feedback: list[Feedback] = Field(default_factory=list)
    difficulty: str = ""  # how hard the work is; "" when nobody judged it
    difficulty_why: str = ""  # in the request's language
    programs: list[str] = Field(default_factory=list)  # what this user works with
    source: str = ""  # who read it: the model, or "words" for the fallback

    @property
    def builds(self) -> bool:
        return self.kind in BUILDING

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
    styles: Iterable[Style] = (),
    result: str | None = None,
) -> str:
    """``result``: the last answer the user got, which this request may speak about."""
    parts = ["# The areas", "\n".join(f"- {a.id}: {a.about}" for a in areas_mod.AREAS)]
    known = "\n".join(f"- {s.id}: {s.title.en}. {s.about.en[:120]}" for s in styles)
    if known:
        parts += ["# The styles", known]
    if profile:
        parts += ["# The project", profile]
    if programs:
        parts += ["# The user's programs", areas_mod.programs_note(programs)]
    if earlier:
        parts += [
            "# What the user asked before in this conversation",
            "\n".join(f"- {e[:400]}" for e in earlier),
        ]
    if result:
        parts += ["# The last answer they got", result[:MAX_RESULT]]
    if installed:
        parts += ["# Skills it already has (do not search for these again)", ", ".join(installed)]
    if brief is not None and brief.subtasks:
        parts += ["# Its parts", "\n".join(f"- {s.title}" for s in brief.subtasks)]
    parts += ["# The request", f"<request>\n{request[:MAX_TEXT]}\n</request>"]
    return "\n\n".join(parts)


def parse(data: Any, request: str, *, source: str, styles: Iterable[Style] = ()) -> Intake | None:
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
    areas = [a.id for a in areas_mod.known([str(a) for a in data.get("areas") or []])]
    areas = areas_mod.without_pictures(areas, request)
    return Intake(
        language=language if re.fullmatch(r"[a-z]{2}", language) else "en",
        kind=kind if kind in ("make", "change", "question", "talk") else "change",
        # A translation much shorter than a long request has lost something.
        english=""
        if language == "en" or len(english) < len(request.strip()) * 0.4
        else english[: MAX_TEXT * 2],
        asked=[p for p in (str(a).strip()[:300] for a in data.get("asked") or []) if p][:MAX_ASKED],
        areas=areas,
        searches=searches[:MAX_SEARCHES],
        styles=_styles(request, areas, list(styles), data.get("styles")),
        feedback=feedback_in(request, data.get("feedback")),
        difficulty=str(data.get("difficulty") or ""),
        difficulty_why=str(data.get("difficulty_why") or "").strip()[:200],
        source=source,
    )


def _styles(request: str, areas: list[str], styles: list[Style], chosen: Any = None) -> list[str]:
    """The styles the request names word for word, then the ones the model saw in it."""
    fitting = {kind for kind, those in KIND_AREAS.items() if those & set(areas)}
    ids = [s.id for s in named_in(request, styles, fitting=fitting)]
    known = {s.id for s in styles}
    seen = [i for i in chosen if i in known] if isinstance(chosen, list) else []
    return list(dict.fromkeys([*ids, *seen]))


def feedback_prompt(request: str, answer: str, remark: str) -> str:
    """For what the user writes when they rate an answer as not good."""
    return "\n\n".join(
        [
            "Fill in only what the user says about the result.",
            f"# What they had asked for\n\n{request[:2_000]}",
            f"# The answer they got\n\n{answer[:MAX_RESULT]}",
            f"# What they say was wrong\n\n<request>\n{remark[:2_000]}\n</request>",
        ]
    )


def feedback_in(request: str, given: Any) -> list[Feedback]:
    """What the user said, and nothing the model made up: nearly every word of the quote must
    be in the message."""
    said = set(folded(request).split())
    out: list[Feedback] = []
    for item in given if isinstance(given, list) else []:
        if not isinstance(item, dict):
            continue
        statement, quote = (str(item.get(k) or "").strip() for k in ("statement", "quote"))
        words = folded(quote).split()
        if statement and words and sum(w in said for w in words) >= 0.8 * len(words):
            out.append(
                Feedback(
                    statement=statement, quote=quote[:500], lasting=item.get("lasting") is True
                )
            )
    return out[:MAX_FEEDBACK]


def fallback(request: str, styles: Iterable[Style] = ()) -> Intake:
    areas = areas_mod.without_pictures(areas_mod.guess(request), request)
    return Intake(areas=areas, styles=_styles(request, areas, list(styles)), source="words")


def styles_of(payloads: list[dict[str, Any]], styles: Iterable[Style]) -> list[Style]:
    """The styles that hold after these requests, in the order of the kinds: a kind keeps its
    last ones until a request names others."""
    known = {s.id: s for s in styles}
    now: dict[str, list[Style]] = {}
    for payload in payloads:
        named = [known[i] for i in payload.get("styles") or [] if i in known]
        if payload.get("kind") in BUILDING:
            now.update({k: [s for s in named if s.kind == k] for k in {s.kind for s in named}})
    return [s for kind in KINDS for s in now.get(kind, [])]


def request_section(
    request: str,
    intake: Intake | None,
    *,
    recipes: Iterable[Style] = (),
    going_on: Iterable[Style] = (),
) -> str:
    """The request as the working model gets it: in English with the original beside it, what
    it wants point by point, in which style, and how high to aim.

    ``going_on``: styles of the conversation whose recipe the session has read already."""
    parts = [_worded(request, intake)]
    if intake is not None and intake.builds:
        parts += _style_parts(list(recipes), list(going_on))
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


def _style_parts(recipes: list[Style], going_on: list[Style]) -> list[str]:
    parts = []
    if recipes:
        parts.append(
            "# The style\n\nThe work has this style. Where its recipe and general advice "
            "differ, the recipe decides; the request decides over both."
        )
        parts += [
            f"## {s.heading}\n\n{s.recipe.strip()}"
            + (f"\n\nMethods for it: the {s.guide} skill." if s.guide else "")
            for s in recipes
        ]
    if going_on:
        parts.append(
            f"The style of this conversation so far: {', '.join(s.heading for s in going_on)} "
            "(library_style gives the recipe)."
        )
    return parts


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


def work_tags(conn: Any, task: Task, *, earlier: bool = False) -> tuple[list[str], list[str]]:
    """The areas and styles of the work a task is about: its own, or for a question or a
    remark those of the work before it. ``earlier``: of the work before it, if there is any."""
    found = events_repo.payloads_of_conversation(conn, task, EVENT)
    before = [p for p in found[:-1] if p.get("kind") in BUILDING]
    built = [p for p in found if p.get("kind") in BUILDING]
    work = before if earlier and before else built

    def last(key: str) -> list[str]:
        return next((list(p[key]) for p in reversed(work) if p.get(key)), [])

    return last("areas"), last("styles")
