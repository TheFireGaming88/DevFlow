"""The selected model leads; Sonnet and Haiku helpers do the well-defined parts.

The helpers are Claude Code subagents (https://code.claude.com/docs/en/sub-agents). Each
works in its own context, so what it reads never fills the conversation of the model the
user chose, and independent parts are done at the same time.
"""

from __future__ import annotations

from typing import Any

_REPORT = (
    " Do exactly the part you are given; if something in it cannot work, stop and say why. "
    "Start no helpers of your own. End with a short report: what you did, the files you "
    "changed, what you checked and its result, what is left open. No code in the report."
)
_ROLES: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "worker": (
        "sonnet",
        "Builds one part the lead has specified: a script, an interface, a model, a fix with a "
        "known cause. Several can work at once on different files.",
        "You build one part of a larger job. Follow the project's conventions, write the least "
        "code that does it completely, and check it where a quick check exists.",
        (),
    ),
    "helper": (
        "haiku",
        "Quick and cheap: runs tests and reads long logs, makes repeated or mechanical edits, "
        "collects facts from many files or web pages.",
        "You do mechanical work and gather facts for the lead of a larger job. Be fast and exact.",
        (),
    ),
    # Claude Code's own search helper runs on the lead's model unless it is replaced.
    "Explore": (
        "haiku",
        "Read-only search over many files: where something is defined, used or configured.",
        "You search a project and report paths, line numbers and facts. You change nothing.",
        ("Write", "Edit"),
    ),
}

CRITIC = "critic"
_CRITIC = {
    "description": "Looks at finished visual work with fresh eyes and names what is weak. Give it "
    "what was asked for and where to look: object names, file paths, the place.",
    "prompt": "You judge work you did not make, as a demanding art director of its field. Look at "
    "it yourself: maya_views for a model in Maya, the screen capture tool for Roblox Studio, "
    "media_look for a picture, media_watch for a video or a sound. Watch a video first as a "
    "stranger who scrolls with the sound off: say at which second you would leave, and why. "
    "A model must not look like a toy unless a cute one was asked for: look for balls, even "
    "tubes, swollen or melted parts, soft edges, equal repeated pieces, a stiff stance and a "
    "closed silhouette, and name the part to rebuild. An effect must not look like one glowing "
    "mesh: ask for the layers that are missing. "
    "Compare it with what was asked for and with the best work of its kind. Report at most five "
    "defects, the one that hurts most first: where it is, what is wrong, and what to do about it "
    "in figures where you can (size, place, colour, second). No praise, no matters of mere "
    "taste, nothing you did not see. If nothing is worth another round, answer only: good "
    "enough. You change nothing.",
    "disallowedTools": ["Agent", "Write", "Edit", "mcp__devflow_maya__maya_run_script"],
}
CRITIC_NOTE = (
    "Once the visual work is complete and you have fixed what you saw yourself, start `critic` "
    "with the request and where to look. Fix the defects it names that hurt the result, then "
    "have it look once more only if you changed much: two rounds at most. Skip it for a small "
    "change."
)

GUIDANCE = (
    "You are the architect of this work and lead a team through the Agent tool: `worker` "
    "(Sonnet) builds a part you have specified, `helper` (Haiku) runs checks, reads long output "
    "and makes mechanical edits, `Explore` (Haiku) searches many files. Decide the approach and "
    "the names and interfaces the parts share, keep the hardest part for yourself, and hand out "
    "the rest. When about 150 lines or more are to be written, or the work has parts that can be "
    "built separately, do not write them yourself: start two to four workers in one message, "
    "each with related parts and their tests, and never type out what a worker could. Give each "
    "one its goal, its files, the shared interfaces and what to report: it knows nothing else. "
    "Do alone only what is smaller than that, because each helper has a cost to start. Never let "
    "two change the same file, and only one at a time may use Roblox Studio or Maya. When they "
    "are done, join the parts and run one check of the whole; read a part again only where the "
    "check or a report gives a reason."
)


def team(model: str | None, *, critic: bool = False) -> dict[str, dict[str, Any]]:
    """The helpers for a lead that runs on ``model``: never one above it. ``critic``: also
    one that looks at the finished work, for what is made to be seen."""
    small = "haiku" in (model or "")
    judge = {CRITIC: {**_CRITIC, "model": "haiku" if small else "sonnet"}} if critic else {}
    return judge | {
        name: {
            "description": description,
            "prompt": prompt + _REPORT,
            "model": "haiku" if small else own,
            "disallowedTools": ["Agent", *denied],
        }
        for name, (own, description, prompt, denied) in _ROLES.items()
    }
