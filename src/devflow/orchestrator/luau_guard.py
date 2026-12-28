"""Finds holes in Roblox code that a cheater can use, and secrets that players can read.

It reads the text of scripts and costs no tokens. It only names what is wrong for certain
or almost: whether a server checks enough is judged by the reviewer, not here. Roblox's
rule behind it: the client can send, change and read everything it gets.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

SUFFIXES = (".luau", ".lua")
SKIP = {".git", "node_modules", "Packages", "ServerPackages", "DevPackages", ".devflow", ".venv"}
MAX_FILES = 3000
MAX_BYTES = 400_000
MAX_SECONDS = 5.0  # the folder may be large and hold no Luau at all

_CLIENT = re.compile(
    r"\.client\.luau?$|(^|[/.])(client|starterplayer|starterplayerscripts|startercharacterscripts"
    r"|startergui|replicatedfirst|starterpack)([/.]|$)", re.I)  # fmt: skip
_SERVER = re.compile(
    r"\.server\.luau?$|(^|[/.])(server|serverscriptservice|serverstorage)([/.]|$)", re.I
)
_SHARED = re.compile(r"(^|[/.])(shared|replicatedstorage)([/.]|$)", re.I)
_TEST = re.compile(r"(^|/)(tests?|spec)/|\.(spec|test)\.luau?$", re.I)

_SECRETS = (
    re.compile(r"discord(?:app)?\.com/api/webhooks/\d+/[\w-]{20,}", re.I),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16})"),
    re.compile(r"[\"'`]Bearer [A-Za-z0-9._~+/-]{20,}"),
    re.compile(
        r"\b\w*(?:api_?key|secret|password|access_?token)\w*\s*=\s*[\"'`][A-Za-z0-9._~+/=-]{16,}"
        r"[\"'`]", re.I),
)  # fmt: skip
_BACKDOOR = re.compile(r"(?<![\w.:])(loadstring|getfenv|setfenv)\s*\(|\brequire\s*\(\s*\d{5,}\s*\)")
_SERVER_ONLY = re.compile(
    r"GetService\(\s*[\"'](DataStoreService|MemoryStoreService|ServerStorage|ServerScriptService)"
    r"[\"']\s*\)|\bProcessReceipt\s*=|:(?:RequestAsync|PostAsync|GetSecret)\s*\("
)
_ASKS_CLIENT = re.compile(r":InvokeClient\s*\(")
_SENDS = re.compile(r":(?:FireServer|InvokeServer)\s*\(([^\n]*)")
_RESULT = re.compile(
    r"(?<![\w.:])(\w*(?:damage|price|cost|reward|coins|cash|money|gems|payout))\b(?!\s*[:(.\[])",
    re.I,
)
_CLIENT_MONEY = re.compile(r"leaderstats[^\n]*\.Value\s*[-+*/]?=(?!=)")
_HANDLER = re.compile(
    r"^(?P<pad>[ \t]*)[^\n]*(?:\.OnServerEvent\s*:\s*(?:Connect|Once)\s*\(\s*function"
    r"|\.OnServerInvoke\s*=\s*function)\s*\((?P<args>[^)\n]*)\)(?P<rest>[^\n]*)$",
    re.M,
)


@dataclass(frozen=True)
class Finding:
    where: str
    line: int
    what: str
    fix: str

    @property
    def text(self) -> str:
        return f"{self.where}:{self.line}: {self.what}. {self.fix}"


def side(where: str) -> str:
    """client, shared (players can read it) or server; "" when the place does not say."""
    path = where.replace("\\", "/")
    for name, pattern in (("client", _CLIENT), ("server", _SERVER), ("shared", _SHARED)):
        if pattern.search(path):
            return name
    return ""


def _without_comments(source: str) -> str:
    """The code with its comments blanked, so that positions stay."""

    def blank(match: re.Match[str]) -> str:
        text = match.group(0)
        return re.sub(r"[^\n]", " ", text) if text.startswith("--") else text

    return re.sub(
        r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`",
        blank, source, flags=re.S)  # fmt: skip


def _handlers(code: str) -> Iterator[tuple[int, list[str], str]]:
    """The functions remotes call on the server: position, what the client sends, body."""
    for match in _HANDLER.finditer(code):
        sent = [a.split(":")[0].strip() for a in match["args"].split(",")][1:]
        end = re.compile(rf"^{re.escape(match['pad'])}end\b", re.M).search(code, match.end())
        yield match.start(), sent, match["rest"] + code[match.end() : end.start() if end else None]


def _decides(body: str, name: str) -> bool:
    """Whether a value the client sent becomes money, health or a saved number unchecked."""
    n = re.escape(name)
    if re.search(rf"\btype(?:of)?\s*\(\s*{n}\s*\)|\bmath\.clamp\s*\(\s*{n}\b", body):
        return False
    return bool(
        re.search(rf"[-+*/]?=\s*(?:tonumber\s*\(\s*)?{n}\b(?!\s*[.\[(:])", _targets(body))
        or re.search(rf":(?:TakeDamage|SetAsync|SetAttribute)\s*\([^\n]*\b{n}\b", body)
    )


def _targets(body: str) -> str:
    """Only the assignments to something that outlives the handler: a.b = x, a += x."""
    return "\n".join(
        line for line in body.splitlines()
        if re.search(r"[\w\])]\s*[-+*/]=|[.\]]\s*\w*\s*=(?!=)", line)
        and not re.match(r"\s*(local|if|elseif|while|return)\b", line)
    )  # fmt: skip


def check(where: str, source: str) -> list[Finding]:
    code = _without_comments(source)
    place = side(where)
    found: list[Finding] = []

    def add(at: int, what: str, fix: str) -> None:
        line = code.count("\n", 0, at) + 1
        if not any(f.what == what for f in found):  # one of a kind for each script
            found.append(Finding(where, line, what, fix))

    for pattern in _SECRETS:
        if match := pattern.search(code):
            add(
                match.start(),
                "a key, token or webhook address stands in the code",
                "Take it out, use HttpService:GetSecret in a server script, and tell the user to "
                "replace the key, because it may have been read already",
            )
    if match := _BACKDOOR.search(code):
        add(
            match.start(),
            f"`{match.group(0).strip()}` runs code nobody has read",
            "Use a ModuleScript of the project instead",
        )
    if place in ("client", "shared") and (match := _SERVER_ONLY.search(code)):
        add(
            match.start(),
            f"`{match.group(0)}` stands in a script players can read",
            "Move it to a server script in ServerScriptService",
        )
    if match := _ASKS_CLIENT.search(code):
        add(
            match.start(),
            "InvokeClient waits for an answer a cheater never sends and can invent",
            "Send with FireClient and let the server decide by itself",
        )
    if place != "server":
        for match in _SENDS.finditer(code):
            sent = re.sub(r"\"[^\"]*\"|'[^']*'", "", match[1])
            if name := _RESULT.search(sent):
                add(
                    match.start(),
                    f"the client tells the server `{name[1]}`",
                    "Send only what the player wants to do; the server works out the value",
                )
    if place == "client" and (match := _CLIENT_MONEY.search(code)):
        add(
            match.start(),
            "the client changes leaderstats",
            "Only the server may change them; the client shows them",
        )
    for at, sent_names, body in _handlers(code):
        for arg in sent_names:
            if arg and not arg.startswith("_") and arg != "..." and _decides(body, arg):
                add(
                    at,
                    f"the server takes `{arg}` from the client as it is",
                    "Check type, range (also NaN) and right, or work it out on the server",
                )
    return found


def check_folder(root: Path, since: float | None = None) -> list[Finding]:
    """The scripts under ``root``, or only those written after ``since``."""
    found: list[Finding] = []
    for path in _scripts(root, since):
        try:
            text = path.read_text("utf-8", errors="replace")
        except OSError:
            continue
        where = path.relative_to(root).as_posix()
        if not _TEST.search(where):
            found += check(where, text)
    return found


def _scripts(root: Path, since: float | None) -> Iterable[Path]:
    seen, until = 0, time.monotonic() + MAX_SECONDS
    for folder, folders, names in os.walk(root):
        if time.monotonic() > until:
            return
        folders[:] = [f for f in folders if f not in SKIP]
        for name in names:
            if not name.endswith(SUFFIXES):
                continue
            seen += 1
            if seen > MAX_FILES:
                return
            path = Path(folder, name)
            try:
                stat = path.stat()
            except OSError:
                continue
            if stat.st_size <= MAX_BYTES and (since is None or stat.st_mtime >= since):
                yield path
