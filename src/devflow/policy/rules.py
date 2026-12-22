"""Claude Code permission rules for one tool call, and how a call is shown to the user."""

from __future__ import annotations

import json
from typing import Any

SHELLS = ("Bash", "PowerShell")
MAX_SHOWN = 30_000


def allow_rule(tool_name: str, tool_input: dict[str, Any]) -> str:
    """The narrowest rule that allows this call again.

    Shell calls get an exact-command rule. Other tools get the bare tool name, which
    allows every call of that tool.
    """
    command = tool_input.get("command")
    if tool_name in SHELLS and isinstance(command, str) and command.strip():
        return f"{tool_name}({command.strip()})"
    return tool_name


def tool_label(tool_name: str) -> str:
    """``mcp__Roblox_Studio__multi_edit`` as ``Roblox_Studio: multi_edit``."""
    if tool_name.startswith("mcp__"):
        server, _, tool = tool_name[5:].partition("__")
        if tool:
            return f"{server}: {tool}"
    return tool_name


def show_call(tool_name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
    """The whole call as readable text, and whether it had to be cut."""
    lines = []
    for key, value in tool_input.items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1)
        lines.append(f"{key}:\n{text}" if "\n" in text else f"{key}: {text}")
    shown = "\n".join(lines) or "(no arguments)"
    return shown[:MAX_SHOWN], len(shown) > MAX_SHOWN
