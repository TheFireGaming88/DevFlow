"""Work inside Roblox Studio through Studio's own MCP server.

DevFlow is one more client of that server (it takes several at once) and uses one tool of it,
``execute_luau``, with the fixed jobs in ``studio.luau``. Files go over in pieces.
https://create.roblox.com/docs/studio/mcp
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import time
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from devflow.core.processes import programs
from devflow.errors import DevFlowError
from devflow.mcp.client import Connection, McpError, McpTimeoutError

TIMEOUT = 30.0
# Studio looks for the server's program every few seconds, so one that has just started knows
# of no Studio yet. After RESTART seconds it is started afresh: one that runs since before the
# place was opened may never notice it (https://devforum.roblox.com/t/4729586).
PATIENCE, RESTART, AGAIN = 24.0, 12.0, 1.5
WORK = 240.0  # a large picture is unpacked in Luau
# How many letters go in one call. Studio does not say what it takes, so a call that fails is
# tried again with less.
PIECES = (120_000, 40_000, 12_000)
_ANSWER = re.compile(r"<<df:([A-Za-z0-9+/=]*):df>>")


class StudioError(DevFlowError):
    """``state``: silent or nothing_open (Studio is not there), unpublished or no_uploads (it
    does not let assets be stored), slow (try again later), else wrong."""

    def __init__(self, message: str, state: str = "wrong", *, after: float | None = None) -> None:
        super().__init__(message)
        self.state = state
        self.after = after


@lru_cache(maxsize=1)
def _jobs() -> str:
    text = (Path(__file__).parent / "studio.luau").read_text(encoding="utf-8")
    lines = (line.strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line and not line.startswith("--"))


def lua(value: Any) -> str:
    """A value as Luau source."""
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(round(value, 6)) if isinstance(value, float) else str(value)
    if isinstance(value, str):
        out = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return '"' + out.replace("\r", "\\r").replace("\0", "\\0") + '"'
    if isinstance(value, dict):
        return "{" + ",".join(f"[{lua(k)}]={lua(v)}" for k, v in value.items()) + "}"
    return "{" + ",".join(lua(v) for v in value) + "}"


def studios(said: str) -> list[dict[str, str]]:
    """The open Studios in what ``list_roblox_studios`` said: id and name."""
    try:
        data = json.loads(said) if said.strip() else []
    except ValueError:
        # Not JSON: an id is still recognised by its form.
        found = re.findall(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", said)
        return [{"id": i, "name": ""} for i in dict.fromkeys(found)]
    out: list[dict[str, str]] = []

    def look(value: Any) -> None:
        if isinstance(value, list):
            for one in value:
                look(one)
        elif isinstance(value, dict):
            known = next((k for k in ("studio_id", "studioId", "id") if value.get(k)), None)
            if known:
                name = next((value[k] for k in ("name", "place_name", "placeName", "title")
                             if value.get(k)), "")  # fmt: skip
                out.append({"id": str(value[known]), "name": str(name)})
            else:
                for one in value.values():
                    look(one)

    look(data)
    return out


_NOBODY = re.compile(r"\b(no|not)\b[^.\n]{0,40}\b(studio|instance|connect)", re.IGNORECASE)


def anyone(said: str) -> bool:
    """Whether the answer of ``list_roblox_studios`` names an open Studio. An answer in a form
    that is not known counts as one, unless it says no."""
    if studios(said):
        return True
    try:
        json.loads(said or "[]")
    except ValueError:
        return _NOBODY.search(said) is None
    return False


def studio_open() -> bool:
    """Whether Roblox Studio runs here; True as well when that cannot be told."""
    found = programs()
    return not found or any(is_studio(p.name) for p in found)


def is_studio(name: str) -> bool:
    return name.removesuffix(".exe") in ("robloxstudiobeta", "robloxstudio")


def wait_for_studio(
    ask: Callable[[], list[dict[str, str]]],
    restart: Callable[[], None],
    *,
    stopped: Callable[[], bool] = lambda: False,
) -> list[dict[str, str]]:
    """The open Studios, once there are any: Studio gets the time it needs to come back.
    ``ask`` raises StudioError when the server's program does not answer."""
    began, fresh = time.monotonic(), False
    while True:
        found = []
        try:
            found = ask()
        except StudioError:
            restart()
        waited = time.monotonic() - began
        if found or stopped() or waited >= PATIENCE or not studio_open():
            return found
        if waited >= RESTART and not fresh:
            fresh = True
            restart()
        time.sleep(AGAIN)


class Studio:
    def __init__(self, definition: dict[str, Any]) -> None:
        self.definition = definition
        self._link: Connection | None = None
        self._id: str | None = None  # of the Studio in use
        self._piece = 0  # which of PIECES works here

    def close(self) -> None:
        if self._link is not None:
            self._link.close()
        self._link = self._id = None

    def choose(self, wanted: str | None) -> None:
        """Take this Studio, or the only one that is open."""
        if wanted is None and self._id is not None:
            return
        found = wait_for_studio(self._open_studios, self.close)
        if not found:
            raise StudioError("Roblox Studio has no place open", "nothing_open")
        ids = [s["id"] for s in found]
        if wanted is not None and wanted not in ids:
            raise StudioError(f"there is no open Studio {wanted}; open are {json.dumps(found)}")
        if wanted is None and len(ids) > 1:
            raise StudioError(f"several places are open, pass studio_id: {json.dumps(found)}")
        self._id = wanted or ids[0]

    def _open_studios(self) -> list[dict[str, str]]:
        return studios(self._tool("list_roblox_studios", {}, TIMEOUT))

    def look(self, wanted: str | None = None) -> Any:
        """The open place. A connection that was lost since the last call is made again."""
        try:
            self.choose(wanted)
            return self.job("look")
        except StudioError as exc:
            if exc.state not in ("silent", "nothing_open"):
                raise
        self.close()
        self.choose(wanted)
        return self.job("look")

    def _tool(self, name: str, args: dict[str, Any], timeout: float) -> str:
        try:
            if self._link is None:
                self._link = Connection(self.definition)
            said, failed = self._link.call(name, args, timeout)
        except McpTimeoutError as exc:
            self.close()
            raise StudioError(f"Roblox Studio does not answer: {exc}", "silent") from exc
        except McpError as exc:
            self.close()  # its program ended; the next call starts it again
            raise StudioError(f"Roblox Studio does not answer: {exc}", "silent") from exc
        if failed:
            raise StudioError(said.strip()[:1500] or f"{name} failed")
        return said

    def job(
        self,
        name: str,
        given: dict[str, Any] | None = None,
        timeout: float = TIMEOUT,
        model: str = "Edit",
    ) -> Any:
        """Run one job of studio.luau and return its answer. ``model``: Edit, or Server or
        Client while the game is played."""
        code = f"local run = (function()\n{_jobs()}\nend)()\nreturn run({lua(name)}, {lua(given)})"
        args = {"code": code, "datamodel_type": model, "studio_id": self._id}
        try:
            said = self._tool("execute_luau", args, timeout)
        except StudioError as exc:
            if exc.state == "wrong" and re.search(r"studio.{0,40}(not found|no longer|closed|disc)",
                                                  str(exc), re.I):  # fmt: skip
                self._id = None  # another place was opened in between
                raise StudioError(str(exc), "nothing_open") from exc
            raise
        found = _ANSWER.search(said)
        if found is None:
            raise StudioError(f"Studio did not finish {name}: {said.strip()[:1500]}")
        try:
            answer = json.loads(base64.b64decode(found[1]))
        except (binascii.Error, ValueError) as exc:
            raise StudioError(f"Studio's answer to {name} was cut off") from exc
        if answer.get("ok"):
            return answer.get("value")
        raise _refused(answer)

    def send(self, data: bytes) -> str:
        """Bring bytes into the place; the name they are found under there."""
        name = hashlib.sha256(data).hexdigest()[:24]
        whole = base64.b64encode(data).decode("ascii")
        while True:
            size = PIECES[self._piece]
            pieces = [whole[i : i + size] for i in range(0, len(whole), size)] or [""]
            try:
                for number, piece in enumerate(pieces, 1):
                    given = {"name": name, "piece": number, "pieces": len(pieces), "data": piece}
                    came = self.job("put", given, WORK)
                    if came["length"] != len(piece):
                        raise StudioError(f"Studio took {came['length']} of {len(piece)} letters")
                return name
            except StudioError as exc:
                if exc.state in ("silent", "nothing_open") and self._piece == 0:
                    raise
                if self._piece + 1 >= len(PIECES) or len(whole) <= PIECES[self._piece + 1]:
                    raise
                self._piece += 1


def _refused(answer: dict[str, Any]) -> StudioError:
    code, said = str(answer.get("code") or ""), str(answer.get("message") or "")
    if code == "NotAllowed":
        return StudioError(
            "Studio does not let DevFlow store meshes and pictures as assets of this game "
            f"({answer.get('reason') or 'not allowed'})",
            "no_uploads",
        )
    if code == "AssetGone":
        return StudioError(f"Roblox does not find what was stored before: {said}", "gone")
    if code == "RateLimited" or (code == "UploadFailed" and answer.get("retry")):
        after = answer.get("after")
        wait = float(after) if isinstance(after, int | float) else 20.0
        return StudioError(f"Roblox takes no more uploads right now: {said}", "slow", after=wait)
    reasons = {
        "PermissionDenied": "the signed-in account may not add assets for the owner of this game",
        "ContentRejected": "Roblox's review rejected it",
        "TooLarge": "it is too large for Roblox",
        "UnsupportedContext": "this Studio cannot store assets from a connected program; update "
        "Roblox Studio",
    }
    why = reasons.get(code)
    return StudioError(f"{why} ({said})" if why else said or code or "Studio gave no reason")
