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
    "You lead this work. Decide the approach, do the hard and risky parts yourself, and give "
    "the rest to helpers with the Agent tool: `worker` (Sonnet) builds a part you have "
    "specified, `helper` (Haiku) runs checks, reads long output and makes mechanical edits, "
    "`Explore` (Haiku) searches. Start independent parts together, in one message. Tell each "
    "helper its goal, the files, the decisions already made and what to report: it knows "
    "nothing else. A helper costs about as much as five steps of your own, so do small jobs "
    "yourself. Never let two change the same file, and only one at a time may use Roblox "
    "Studio or Maya. Check what they did before you rely on it."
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
