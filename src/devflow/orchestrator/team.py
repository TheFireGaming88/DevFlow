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


def team(model: str | None) -> dict[str, dict[str, Any]]:
    """The helpers for a lead that runs on ``model``: never one above it."""
    small = "haiku" in (model or "")
    return {
        name: {
            "description": description,
            "prompt": prompt + _REPORT,
            "model": "haiku" if small else own,
            "disallowedTools": ["Agent", *denied],
        }
        for name, (own, description, prompt, denied) in _ROLES.items()
    }
