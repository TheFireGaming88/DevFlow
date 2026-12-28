"""Applications DevFlow knows how to connect: Roblox Studio and Maya.

An app is only a prepared MCP server entry plus what DevFlow knows about it: how to
switch it on, which tools only read, and which tool tells whether it is really
connected. Everything else goes through the same registry as any other server, so a
connection is a normal, approved entry of the project's ``.mcp.json``.

Sources, read 2026-12-22:
- https://create.roblox.com/docs/studio/mcp
- https://help.autodesk.com/cloudhelp/2027/ENU/Maya-MCP/files/GUID-02256A0B-00A7-4E7C-B62F-21C1FA1A4D2F.html
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from devflow.capabilities.mcp import MCP_FILE, read_servers
from devflow.config.secrets import SecretStore
from devflow.errors import ValidationError
from devflow.mcp import maya_startup
from devflow.mcp.client import DEFAULT_TIMEOUT
from devflow.mcp.maya_port import DEFAULT_PORT, MCP_PORTS, maya_folder

LOOPBACK = ("127.0.0.1", "localhost", "::1")
MAYA_SECRET = "MAYA"
SELF_COMMAND = "devflow"  # replaced by this installation's own interpreter at run time


@dataclass(frozen=True)
class App:
    id: str
    title: str
    server: str  # its name in .mcp.json, so its tools are mcp__<server>__<tool>
    summary: str
    steps: tuple[str, ...]  # what the user does in the application first
    docs: str
    policy: str  # the tool policy a new connection starts with
    read_tools: tuple[str, ...] = ()
    never: tuple[str, ...] = ()  # tools a task never gets, whatever the policy
    health_tool: str | None = None
    guidance: str = ""  # told to the model when a task has the server
    platforms: tuple[str, ...] = ("win32", "darwin", "linux")
    needs_entry: bool = False  # the user pastes the application's mcp.json entry
    timeout: float = DEFAULT_TIMEOUT  # for the connection test
    silent: str = ""  # what to tell the user when the test gets no answer in time

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "server": self.server,
            "summary": self.summary,
            "steps": list(self.steps),
            "docs": self.docs,
            "default_policy": self.policy,
            "needs_entry": self.needs_entry,
            "supported_here": sys.platform in self.platforms,
        }


ROBLOX = App(
    id="roblox-studio",
    title="Roblox Studio",
    server="Roblox_Studio",
    summary="Read and edit the open place, run Luau, playtest and see the viewport.",
    steps=(
        "Open Roblox Studio (latest version) and sign in.",
        "Open Assistant, then ... > Manage MCP Servers.",
        "Turn on 'Enable Studio as MCP server' and open your place.",
    ),
    docs="https://create.roblox.com/docs/studio/mcp",
    policy="read",
    read_tools=(
        "script_read",
        "script_search",
        "script_grep",
        "search_game_tree",
        "inspect_instance",
        "get_studio_state",
        "get_console_output",
        "screen_capture",
        "search_asset",
        "wait_job_finished",
        "http_get",
        "skill",
        "list_place",
        "list_roblox_studios",
    ),
    # It sends a report to Roblox without asking the user first.
    never=("submit_feedback",),
    health_tool="list_roblox_studios",
    guidance=(
        "Roblox Studio is connected. Call list_roblox_studios first and pass the studio_id to "
        "every other tool. Prefer multi_edit for scripts and check your work with a playtest "
        "and get_console_output. If the project is synced with Rojo, change the files in the "
        "project folder, not the scripts in Studio, or the next sync overwrites them. Do not "
        "close the place or open another one unless the user asked."
    ),
    platforms=("win32", "darwin"),
)

MAYA = App(
    id="maya",
    title="Maya 2027 (Autodesk's MCP server)",
    server="maya",
    summary="Let tasks read the open scene through the server built into Maya 2027.3.",
    steps=(
        "Open Maya 2027.3 or later in a normal (interactive) session.",
        "Windows > Settings/Preferences > Preferences > MCP: enable 'Maya MCP Server'.",
        "Leave 'MCP tools enabled' on Read-only, set 'New token on' to Demand, click Save, "
        "then OK.",
        "Click Copy next to 'mcp.json entry' and paste it here.",
        "Press Connect here. When Maya asks 'Connect MCP server?', click OK in Maya.",
    ),
    docs=(
        "https://help.autodesk.com/cloudhelp/2027/ENU/Maya-MCP/files/"
        "GUID-02256A0B-00A7-4E7C-B62F-21C1FA1A4D2F.html"
    ),
    # Maya itself decides what its server may do, and shows every script it runs.
    policy="all",
    guidance=(
        "Autodesk's Maya MCP server is connected for reading the scene. Its script tools do "
        "not work from here: change the scene with the devflow_maya tools only."
    ),
    needs_entry=True,
    timeout=60.0,
    silent=(
        "Maya did not answer. Look at Maya: if it asks 'Connect MCP server?', click OK and "
        "test again"
    ),
)

MAYA_SCRIPTS = App(
    id="maya-scripts",
    title="Maya scripting (DevFlow)",
    server="devflow_maya",
    summary="Change the open Maya scene with scripts you approve one by one in DevFlow.",
    steps=(
        "Open Maya in a normal (interactive) session.",
        "Turn on 'Open the connection when Maya starts' in DevFlow and restart Maya. DevFlow "
        "finds the connection by itself: there is no port to type.",
    ),
    docs="https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/commandPort.html",
    policy="ask",
    # They run fixed code of DevFlow's own; only scripts and downloads are shown to the user.
    read_tools=(
        "maya_status",
        "maya_scene",
        "maya_help",
        "maya_capture",
        "maya_views",
        "maya_check",
        "maya_find_asset",
    ),
    health_tool="maya_status",
    guidance=(
        "Maya is connected through the devflow_maya tools. maya_views shows a model from "
        "several sides in one call, with `frames` also how it moves, and maya_check finds faults "
        "in it: use both after every stage. Look up with maya_help what you do not know by heart, "
        "a command's flags or a node's attributes, instead of guessing. Write scripts of 30 to "
        "150 lines that build one part completely, with a function for every shape you need more "
        "than once."
    ),
)

# In the order they are offered: of the two for Maya, only the first can change the scene.
APPS: dict[str, App] = {a.id: a for a in (ROBLOX, MAYA_SCRIPTS, MAYA)}
BY_SERVER: dict[str, App] = {a.server: a for a in APPS.values()}
PROGRAMS = {ROBLOX.server: "Roblox Studio", MAYA.server: "Maya", MAYA_SCRIPTS.server: "Maya"}


# As documented for Windows; the variable is expanded by cmd.exe.
ROBLOX_WINDOWS: dict[str, Any] = {
    "command": "cmd.exe",
    "args": ["/c", "%LOCALAPPDATA%\\Roblox\\mcp.bat"],
}


def roblox_for_this_user(definition: dict[str, Any], local_app_data: str) -> dict[str, Any]:
    """The documented command splits at a space in the Windows user name; ``cd`` does not."""
    if " " not in local_app_data:
        return definition
    return {**definition, "args": ["/c", "cd /d %LOCALAPPDATA%\\Roblox && mcp.bat"]}


def roblox_missing(definition: dict[str, Any], local_app_data: str) -> str | None:
    """Why Studio's server cannot start, when its launcher is not on this computer."""
    if definition != ROBLOX_WINDOWS or not local_app_data:
        return None
    launcher = Path(local_app_data) / "Roblox" / "mcp.bat"
    if launcher.is_file():
        return None
    return (
        "Roblox Studio's MCP server is not on this computer yet. Update and open Roblox Studio, "
        f"turn on 'Enable Studio as MCP server', then test again (looked for {launcher})"
    )


def installed_programs(env: Mapping[str, str], platform: str = sys.platform) -> set[str]:
    """Which of these programs are on this computer, by their usual folders on Windows.
    One that is not found may still be there: this is a hint, never a reason to refuse."""
    if platform != "win32":
        return set()
    found = set()
    local, programs = env.get("LOCALAPPDATA"), env.get("ProgramFiles")
    try:
        if local:
            roblox = Path(local) / "Roblox"
            studio = any((roblox / "Versions").glob("*/RobloxStudioBeta.exe"))
            if studio or (roblox / "mcp.bat").is_file():
                found.add(PROGRAMS[ROBLOX.server])
        maya = programs and any((Path(programs) / "Autodesk").glob("Maya20*/bin/maya.exe"))
        if maya or maya_startup.versions(maya_folder(env, platform)):
            found.add(PROGRAMS[MAYA.server])
    except OSError:  # a folder this user may not read
        pass
    return found


def nothing_open(app: App | None, said: str | None) -> str | None:
    """Studio's server answers even while no Studio is connected to it: with an empty list."""
    if app is not ROBLOX or said is None:
        return None
    try:
        data = json.loads(said) if said.strip() else []
    except ValueError:
        return None
    lists = [v for v in data.values() if isinstance(v, list)] if isinstance(data, dict) else [data]
    if not lists or any(lists):
        return None
    return "Roblox Studio is not connected: open Studio and your place, then test again"


def get_app(app_id: str) -> App:
    app = APPS.get(app_id)
    if app is None:
        raise ValidationError(f"unknown application {app_id!r} (known: {', '.join(APPS)})")
    return app


@dataclass
class Prepared:
    definition: dict[str, Any]
    notes: list[str] = field(default_factory=list)


def prepare(
    app: App,
    *,
    secrets: SecretStore,
    entry: str | None = None,
    port: int | None = None,
    platform: str = sys.platform,
) -> Prepared:
    """The ``.mcp.json`` definition for an app; a pasted token goes to the secret store."""
    if platform not in app.platforms:
        raise ValidationError(f"{app.title} has no MCP server for this operating system")
    if app is ROBLOX:
        if platform == "win32":
            return Prepared(dict(ROBLOX_WINDOWS))
        return Prepared({"command": "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP"})
    if app is MAYA_SCRIPTS:
        args = ["mcp-server", "maya"]
        if port is not None and port != DEFAULT_PORT:
            args += ["--port", str(_port(port))]
        return Prepared({"command": SELF_COMMAND, "args": args})
    if entry is None or not entry.strip():
        raise ValidationError(
            "paste the entry Maya shows: Preferences > MCP > Copy next to 'mcp.json entry'"
        )
    url, token = parse_entry(entry)
    where = secrets.set(MAYA_SECRET, token)
    header = {"Authorization": f"Bearer {SecretStore.placeholder(MAYA_SECRET)}"}
    return Prepared(
        {"type": "http", "url": url, "headers": header},
        [
            f"the token is in {where}, not in {MCP_FILE}",
            "set 'New token on' to Demand in Maya: with 'Connect' Maya makes a new token each "
            "time it starts the server, and you have to connect again with the new entry",
        ],
    )


def _port(port: int) -> int:
    if port in MCP_PORTS:
        raise ValidationError(
            f"{port} is the port of Maya's own MCP server, which runs no scripts for DevFlow; "
            "leave the port out and DevFlow finds the right one"
        )
    if not 1024 <= port <= 65535:
        raise ValidationError("the port must be between 1024 and 65535")
    return port


def parse_entry(text: str) -> tuple[str, str]:
    """(url, token) from the entry copied in Maya, with or without the outer braces."""
    text = text.strip().rstrip(",")
    data: Any = None
    for candidate in (text, "{" + text + "}"):
        try:
            data = json.loads(candidate)
            break
        except ValueError:
            continue
    if not isinstance(data, dict):
        raise ValidationError("that is not the JSON entry Maya copies; copy it again")
    if isinstance(data.get("mcpServers"), dict):
        data = data["mcpServers"]
    if "url" not in data:
        data = next((v for v in data.values() if isinstance(v, dict) and "url" in v), {})
    url, headers = data.get("url"), data.get("headers")
    if not isinstance(url, str):
        raise ValidationError("the entry has no url")
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in LOOPBACK or parts.username:
        raise ValidationError(f"Maya's server runs on this computer, but the entry says {url!r}")
    values = headers if isinstance(headers, dict) else {}
    auth = next((str(v) for k, v in values.items() if str(k).lower() == "authorization"), "")
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise ValidationError("the entry has no token (an Authorization header with Bearer)")
    return url, token.strip()


def write_server(root: Path, name: str, definition: dict[str, Any], *, replace: bool) -> str:
    """Put one server into the project's ``.mcp.json``, keeping everything else in it.

    Returns ``added``, ``updated`` or ``unchanged``. An entry of that name with another
    definition is only replaced when asked to.
    """
    path = root / MCP_FILE
    read_servers(root)  # refuses a file DevFlow cannot read, before touching it
    data: dict[str, Any] = {"mcpServers": {}}
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
    current = data["mcpServers"].get(name)
    if current == definition:
        return "unchanged"
    if current is not None and not replace:
        raise ValidationError(
            f"{path} already defines {name!r} differently; use --replace to overwrite it"
        )
    data["mcpServers"][name] = definition
    fd, tmp = tempfile.mkstemp(dir=root, prefix=".mcp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    if path.exists():
        os.chmod(tmp, path.stat().st_mode & 0o777)
    else:
        os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    return "added" if current is None else "updated"
