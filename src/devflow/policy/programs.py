"""Ask the user to bring back an application the work needs, instead of working around it.

A model that cannot reach Maya builds its creature from blocks, and the user finds out at
the end. So whoever notices that the application is gone (the run before it starts, or
DevFlow's own server in the middle of the work) asks here and waits; the question goes away
by itself as soon as the application answers.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from devflow.domain.enums import ActionCategory
from devflow.domain.models import Approval
from devflow.policy.inline import Answer, InlineApprovals, Notify

LOOK_AGAIN = 5.0
MAYA, STUDIO = "Maya", "Roblox Studio"
# What to do about it, in the words the page translates (i18n.js, SERVER_TEXTS_IT).
HELP = {
    (MAYA, "silent"): (
        "Open Maya. If it is open, restart it once: it opens its connection to DevFlow while it "
        "starts, as long as 'Open the connection when Maya starts' is on in DevFlow's Projects "
        "page. There is no port to type."
    ),
    (MAYA, "busy"): (
        "Maya is open but busy: look whether it shows a window that waits for an answer, or is "
        "still working."
    ),
    (MAYA, "not_connected"): (
        "Maya's own server only lets Claude look at the scene. To build models DevFlow needs its "
        "Maya scripting connection, which is not in this project yet."
    ),
    (STUDIO, "silent"): (
        "Open Roblox Studio and your place, and look in Assistant > Manage MCP Servers that "
        "'Enable Studio as MCP server' is on."
    ),
    (STUDIO, "nothing_open"): "Roblox Studio answers, but no place is open. Open your place.",
    (STUDIO, "unpublished"): (
        "Roblox only stores meshes and pictures for a published game. In Studio choose File > "
        "Publish to Roblox once; it can stay private."
    ),
    (STUDIO, "no_uploads"): (
        "Studio does not let Claude store meshes and pictures. In Studio open Assistant > ... > "
        "Settings > MCP Permissions and allow 'Publish & manage assets' for this game."
    ),
    (STUDIO, "not_connected"): (
        "Claude cannot build in your place, because Roblox Studio is not connected to this project."
    ),
}


@dataclass(frozen=True)
class Missing:
    program: str
    state: str  # one of those above
    said: str = ""  # what the connection reported

    def as_hint(self) -> dict[str, str]:
        return {"name": self.program, "state": self.state, "said": self.said[:600]}


def ask_for(
    asker: InlineApprovals,
    missing: Missing,
    *,
    back: Callable[[], bool] | None,
    stop: threading.Event,
    notify: Notify,
    on_asked: Callable[[Approval], None] | None = None,
) -> Answer:
    """``back`` looks whether the application answers now. An allowed answer means: look
    again (or connect it), not that it is there."""
    connect = missing.state == "not_connected"
    looked = time.monotonic()

    def answers() -> bool:
        nonlocal looked
        if back is None or time.monotonic() - looked < LOOK_AGAIN:
            return False
        found = back()
        looked = time.monotonic()
        return found

    allow = "Allow: DevFlow connects it now." if connect else "Allow: DevFlow looks again."
    return asker.ask(
        ActionCategory.RUNTIME_TOOL_PERMISSION,
        key=f"program:{missing.program}",
        target=missing.program,
        description="\n".join(
            [
                HELP[missing.program, missing.state],
                allow,
                f"Refuse: Claude goes on without {missing.program}.",
            ]
        ),
        consequences="Nothing is built until you answer, or until the program answers by itself.",
        remember_label=None,
        stop=stop,
        notify=notify,
        hint={"program": missing.as_hint()},
        on_asked=on_asked,
        until=answers,
    )
