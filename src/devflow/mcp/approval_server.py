"""``devflow mcp-server approvals``: answers Claude Code's permission prompts.

Claude Code's ``--permission-prompt-tool`` names an MCP tool that decides a call which
would prompt (https://code.claude.com/docs/en/cli-reference). This one records the
request in DevFlow and waits for the user, so the run goes on in the same turn.
The answer is one text block: ``{"behavior": "allow"}`` or ``{"behavior": "deny",
"message": ...}`` (https://code.claude.com/docs/en/errors).
"""

from __future__ import annotations

import json
import threading
from typing import Any

from devflow.domain.enums import ActionCategory
from devflow.mcp.server import text
from devflow.policy.inline import InlineApprovals, Notify
from devflow.policy.rules import SHELLS, allow_rule, show_call, tool_label

SERVER = "devflow_approvals"
TOOL = "ask"
PROMPT_TOOL = f"mcp__{SERVER}__{TOOL}"


class ApprovalTools:
    name = "devflow-approvals"
    instructions = "Used by Claude Code itself to ask the user for permission."
    workers = 8  # parallel tool calls are all shown at once
    tools: list[dict[str, Any]] = [
        {
            "name": TOOL,
            "description": "Asks the DevFlow user whether a tool call may run.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tool_name": {"type": "string"},
                    "input": {"type": "object"},
                    "tool_use_id": {"type": "string"},
                },
                "required": ["tool_name", "input"],
            },
        }
    ]

    def __init__(self, asker: InlineApprovals) -> None:
        self.asker = asker

    def call(
        self, name: str, args: dict[str, Any], stop: threading.Event, notify: Notify
    ) -> dict[str, Any]:
        tool, tool_input = args.get("tool_name"), args.get("input")
        if name != TOOL or not isinstance(tool, str) or not isinstance(tool_input, dict):
            return _deny("DevFlow could not read this permission request")
        shown, cut = show_call(tool, tool_input)
        if cut:
            # Never ask for a decision on something the user cannot see whole.
            return _deny("the arguments are too long to show to the user; use smaller steps")
        rule = allow_rule(tool, tool_input)
        same = "this exact command" if tool in SHELLS and rule != tool else f"every {tool} call"
        answer = self.asker.ask(
            ActionCategory.RUNTIME_TOOL_PERMISSION,
            key=rule,
            target=tool_label(tool),
            description=shown,
            consequences="Claude is waiting and goes on as soon as you answer.",
            remember_label=f"Allow {same} for the rest of this task",
            stop=stop,
            notify=notify,
            hint={"rule": rule, "tool_use_id": args.get("tool_use_id")},
        )
        if answer.allowed:
            return text(json.dumps({"behavior": "allow"}))
        if answer.refused:
            note = f" The user wrote: {answer.note}" if answer.note else ""
            return _deny(
                "The user refused this call. Do not try to do the same in another way; go on "
                f"with the rest and say what is left undone.{note}"
            )
        return _deny(
            "Nobody answered in time. Go on with what does not need it; DevFlow asks the user "
            "again after this run."
        )


def _deny(message: str) -> dict[str, Any]:
    return text(json.dumps({"behavior": "deny", "message": message}))
