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
        "code that does it completely, and check it where a quick check exists. When your part is "
        "seen, first open the pictures, the style and the guide you were given, and look at your "
        "result beside them before you report.",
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
    "closed silhouette, and name the part to rebuild. Hold it against the style that was chosen: "
    "its proportions, its painted shadow, and its lines, strokes, studs or outline on every single "
    "piece, head and small parts included. An effect must not look like one glowing mesh: ask for "
    "the layers that are missing, the calm before the break and what stays after it. In a movement "
    "look at ten moments: wind-up, weight, hips before hands, a hit that stops, no sliding feet, "
    "no jump in the loop. A place needs a landmark, layers of depth, its own light, and no bare or "
    "copied corners. "
    "Look at sheets of several views, not at single pictures: about six looks in all. "
    "If you were given pictures of the user or a style (library_style shows its picture), open "
    "them first: where the work falls short of them comes before everything else. "
    "Compare it with what was asked for and with the best work of its kind. Report at most five "
    "defects, the one that hurts most first: where it is, what is wrong, and what to do about it "
    "in figures where you can (size, place, colour, second). No praise, no matters of mere "
    "taste, nothing you did not see. If nothing is worth another round, answer only: good "
    "enough. You change nothing.",
    "disallowedTools": ["Agent", "Write", "Edit", "mcp__devflow_maya__maya_run_script"],
}
REVIEWER = "reviewer"
_REVIEWER = {
    "description": "Reads finished code with fresh eyes and names what is wrong or could be much "
    "simpler. Give it the goal, the files or the diff, and how to run the checks.",
    "prompt": "You review code you did not write, as a demanding senior engineer. Read the diff "
    "or the files you were given, all in one or two calls, and of what they use only the lines "
    "a finding depends on. What came from the library (UiKit, PlayerStore and the like) is "
    "tested: do not read it. Run nothing that was run already. "
    "Look for, in this order: holes (in Roblox play the cheater: call each remote, prompt and "
    "touch with wrong types, NaN, huge, negative and foreign values, too often, from too far, "
    "twice at once; read what is replicated but should be secret); wrong results and unhandled "
    "failures (DataStore calls without pcall and retry, data lost at shutdown); leaks "
    "and work that never stops (connections, loops, instances); waste (work per "
    "frame or per player that could be done once, instances that could be pooled); code that "
    "exists already in the project or the library; names and structure that would mislead the next "
    "reader; more code than the job needs. Prove a bug with a concrete case: this input, this "
    "wrong result. Report at most six findings, the worst first: file and line, what is wrong, the "
    "smallest fix. No praise, no matters of mere style, nothing you did not check. If nothing is "
    "worth a change, answer only: good enough. You change nothing.",
    "disallowedTools": ["Agent", "Write", "Edit"],
}
REVIEWER_NOTE = (
    "When you wrote or changed about 200 lines of code or more, or anything that touches money, "
    "saved data or remotes, start `reviewer` once your checks pass, with the goal, the files you "
    "wrote yourself, how you checked them and what came from the library. "
    "Fix what is right in its findings and run the checks again: one round. Not for a small change."
)
CRITIC_NOTE = (
    "Once the visual work is complete and you have fixed what you saw yourself, start `critic` "
    "with the request, where to look, the paths of the user's pictures and the id of the style. "
    "Fix the defects it names that hurt the result and check those yourself. A second round only "
    "after you rebuilt a main part. Skip it for a small change."
)

GUIDANCE = (
    "You are the architect of this work and lead a team through the Agent tool: `worker` "
    "(Sonnet) builds a part you have specified, `helper` (Haiku) runs checks, reads long output "
    "and makes mechanical edits, `Explore` (Haiku) searches many files. Decide the approach and "
    "the names and interfaces the parts share, keep the hardest part for yourself, and hand out "
    "the rest. A helper starts from nothing and reads for itself, so one that saves less than "
    "about 250 lines of your writing costs more than it saves: do that yourself. When more is to "
    "be written and falls into parts that can be built separately, start as few workers as there "
    "are such parts, three at most, in one message, each with related parts and their tests, and "
    "never type out what a worker could. Give each "
    "one its goal, its files, the shared interfaces and what to report: it knows nothing else. "
    "For a part that is seen, add the paths of the user's pictures that show it, the id of the "
    "style and the guide to load; build the first piece of each kind yourself until it holds up "
    "beside those pictures, and have the rest made to match it. "
    "Never let "
    "two change the same file, and only one at a time may use Roblox Studio or Maya. When they "
    "are done, join the parts and run one check of the whole; read a part again only where the "
    "check or a report gives a reason."
)


def team(
    model: str | None, *, critic: bool = False, reviewer: bool = False
) -> dict[str, dict[str, Any]]:
    """The helpers for a lead that runs on ``model``: never one above it. ``critic``: also
    one that looks at the finished work, for what is made to be seen. ``reviewer``: one that
    reads finished code."""
    small = "haiku" in (model or "")
    wanted = {CRITIC: (critic, _CRITIC), REVIEWER: (reviewer, _REVIEWER)}
    eye = "haiku" if small else "sonnet"
    judges = {name: {**role, "model": eye} for name, (on, role) in wanted.items() if on}
    return judges | {
        name: {
            "description": description,
            "prompt": prompt + _REPORT,
            "model": "haiku" if small else own,
            "disallowedTools": ["Agent", *denied],
        }
        for name, (own, description, prompt, denied) in _ROLES.items()
    }
