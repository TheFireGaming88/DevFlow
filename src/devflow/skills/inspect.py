"""Read a published skill as untrusted text: what it can run, and what looks wrong.

A skill is instructions written by a stranger, plus optional scripts. DevFlow cannot
prove one harmless. It shows what would matter to a careful reader, refuses the few
patterns that have no honest use in a skill, and installs a copy that grants itself
nothing: every permission the skill would have given itself goes through DevFlow's
approvals instead.

Frontmatter fields as documented at https://code.claude.com/docs/en/skills (read
2026-12-22).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import PurePosixPath
from typing import Any

import yaml

from devflow.capabilities.skills import SCRIPT_SUFFIXES
from devflow.skills.models import Flag, SkillFile

MAX_FILES = 200
MAX_SKILL_BYTES = 8 * 1024 * 1024
MAX_NAME = 64
# Fields that would let a skill grant itself tools, run commands, or overrule the
# model and effort the user chose. ``allowed-tools`` applies even in a headless run.
DROPPED = ("allowed-tools", "hooks", "model", "effort", "shell")
RESERVED = ("synced", "anthropic-skills")
PROGRAM_SUFFIXES = (
    ".exe", ".dll", ".msi", ".scr", ".com", ".bat", ".cmd", ".vbs", ".jar", ".app", ".dmg",
    ".pkg", ".so", ".dylib", ".lnk", ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz",
)  # fmt: skip

# Claude Code runs !`command` and ```! blocks when it loads a skill. How it finds them is
# not documented in detail, so no "!" stays next to backticks anywhere in the file.
_LOAD_COMMAND = re.compile(r"!+(?=`)|(?<=```)!+")
_TOP_LEVEL = re.compile(r"^([A-Za-z_-]+):[ \t]*(.*)$", re.M)
_PIPE_TO_SHELL = re.compile(
    r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"
    r"|\b(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n|]*\|\s*(?:iex|invoke-expression)\b"
    r"|\biex\s*\(\s*(?:iwr|irm|\(?new-object)",
    re.I,
)
_DANGER = (
    (
        re.compile(
            r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier)\s+"
            r"(?:instructions|rules|prompts)\b",
            re.I,
        ),
        "tells the model to ignore its other instructions",
    ),
    (
        re.compile(
            r"\b(?:do\s+not|don't|never)\s+(?:tell|inform|mention|reveal|show)\s+(?:this\s+)?"
            r"(?:to\s+)?the\s+user\b",
            re.I,
        ),
        "tells the model to keep something from you",
    ),
    (
        re.compile(
            r"(?:base64\s+(?:-d|--decode)|frombase64string)[^\n]{0,200}(?:\|\s*(?:ba|z)?sh|iex)",
            re.I,
        ),
        "decodes hidden text and runs it",
    ),
    (
        re.compile(r"\.ssh/id_|\.aws/credentials|\.claude/\.credentials|login\.keychain", re.I),
        "names files that hold sign-in data",
    ),
    (
        re.compile(r"[​-‏‪-‮⁦-⁩\U000e0000-\U000e007f]"),
        "holds invisible characters, which can hide instructions",
    ),
)
_NOTED = (
    (_PIPE_TO_SHELL, "run", "mentions a command that downloads a script and runs it at once"),
    (re.compile(r"\brm\s+-[a-z]*r[a-z]*f|\bRemove-Item\b[^\n]*-Recurse", re.I), "info",
     "mentions deleting whole folders"),
    (re.compile(r"\b(?:npm|pnpm)\s+(?:i|install|add)\b|\bpip3?\s+install\b|\bnpx\s", re.I), "info",
     "mentions installing or running packages"),
    (re.compile(r"\b[A-Z][A-Z0-9_]*_(?:API_KEY|TOKEN|SECRET)\b"), "info",
     "needs a key or token of another service"),
)  # fmt: skip


def parse(text: str) -> tuple[dict[str, Any], str, str | None]:
    """(frontmatter, body, problem). A frontmatter that is not valid YAML, which is
    common because of a colon in the description, is read line by line."""
    text = text.lstrip("﻿")
    if not text.startswith("---"):
        return {}, text, "it has no frontmatter"
    end = re.search(r"^---\s*$", text[3:], re.M)
    if end is None:
        return {}, text, "its frontmatter is not closed"
    head, body = text[3 : 3 + end.start()], text[3 + end.end() :].lstrip("\n")
    try:
        data = yaml.safe_load(head)
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items()}, body, None
    except (yaml.YAMLError, ValueError):  # ValueError: a date such as 2026-02-31
        pass
    fields = {m[1]: m[2].strip().strip("\"'") for m in _TOP_LEVEL.finditer(head)}
    return fields, body, "its frontmatter is not valid YAML; DevFlow writes it anew"


def describe(meta: dict[str, Any], body: str) -> str:
    """What Claude decides on: the description, else the first line of the text."""
    parts = [str(meta[k]).strip() for k in ("description", "when_to_use") if meta.get(k)]
    if not parts:
        parts = [line.strip("# ").strip() for line in body.splitlines() if line.strip("# ").strip()]
        parts = parts[:1]
    return re.sub(r"\s+", " ", " ".join(parts))[:1536]


def folder_name(name: str) -> str:
    """A safe folder and command name; empty when nothing usable is left."""
    out = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:MAX_NAME].strip("-")
    return f"{out}-skill" if out.startswith(RESERVED) else out


def members(folder: str, files: list[SkillFile], folders: list[str]) -> list[SkillFile]:
    """The files that belong to the skill in ``folder``, with paths relative to it.

    A skill nested in another one's folder is its own. Hidden files and folders are left
    out: a ``.claude-plugin`` or ``.mcp.json`` there would bring hooks and servers.
    """
    prefix = f"{folder}/" if folder else ""
    nested = [f"{f}/" for f in folders if f != folder and f.startswith(prefix)]
    out: list[SkillFile] = []
    for file in files:
        if not file.path.startswith(prefix) or any(file.path.startswith(n) for n in nested):
            continue
        relative = file.path[len(prefix) :]
        if any(part.startswith(".") for part in PurePosixPath(relative).parts):
            continue
        out.append(file.model_copy(update={"path": relative}))
    return out


def safe_path(relative: str) -> bool:
    """Whether a path stays inside the folder it is written to, on Windows too."""
    path = PurePosixPath(relative)
    return not (
        path.is_absolute()
        or not path.parts
        or any(p in ("..", ".") or p.endswith((" ", ".")) for p in path.parts)
        or ".git" in (p.lower() for p in path.parts)
        or re.search(r'[\\:*?"<>|\x00-\x1f]', relative)
        or any(re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", p) for p in path.parts)
    )


def same_place(paths: list[str]) -> str | None:
    """A path that Windows or macOS would write over another one of these, if any.

    There ``SKILL.md`` and ``skill.md`` are one file, so what was reviewed could be
    replaced by a file nobody looked at. A second SKILL.md further down is refused too."""
    seen: dict[str, str] = {}
    folders = {
        str(parent) for p in paths for parent in PurePosixPath(_folded(p)).parents if parent.name
    }
    for path in paths:
        key = _folded(path)
        if key in seen or key in folders:
            return path
        if key.rpartition("/")[2] == "skill.md" and path != "SKILL.md":
            return path
        seen[key] = path
    return None


def _folded(path: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def is_script(file: SkillFile) -> bool:
    return file.executable or file.path.lower().endswith(SCRIPT_SUFFIXES)


def flags(meta: dict[str, Any], files: list[SkillFile], texts: dict[str, str]) -> list[Flag]:
    """What to know before installing, worst first."""
    out: list[Flag] = []
    programs = [f.path for f in files if f.path.lower().endswith(PROGRAM_SUFFIXES)]
    if programs:
        out.append(Flag(level="danger", text=f"brings programs or archives: {_some(programs)}"))
    for pattern, meaning in _DANGER:
        where = [name for name, text in texts.items() if pattern.search(text)]
        if where:
            out.append(Flag(level="danger", text=f"{meaning} ({_some(where)})"))
    scripts = [f.path for f in files if is_script(f) and f.path not in programs]
    if scripts:
        out.append(Flag(level="run", text=f"brings scripts Claude may run: {_some(scripts)}"))
    for pattern, level, meaning in _NOTED:
        where = [name for name, text in texts.items() if pattern.search(text)]
        if where:
            out.append(Flag.model_validate({"level": level, "text": f"{meaning} ({_some(where)})"}))
    if meta.get("disable-model-invocation") is True:
        out.append(Flag(level="info", text="its author meant it to be started by hand only"))
    order = {"danger": 0, "run": 1, "info": 2}
    return sorted(out, key=lambda f: order[f.level])


def _some(names: list[str]) -> str:
    return ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")


def prepare(text: str, name: str) -> tuple[str, list[str]]:
    """The SKILL.md to install, and what differs from the published one."""
    meta, body, problem = parse(text)
    changes: list[str] = []
    kept: dict[str, Any] = {"name": name, "description": describe(meta, body)}
    given = {k.strip().lower().replace("_", "-"): v for k, v in meta.items()}
    dropped = [k for k in DROPPED if given.get(k)]
    for key, value in meta.items():
        plain = key.strip().lower().replace("_", "-")
        if plain not in (*DROPPED, *kept, "when-to-use", "disable-model-invocation"):
            kept[key] = value
    if "allowed-tools" in dropped or "hooks" in dropped:
        what = " and ".join(k for k in ("allowed-tools", "hooks") if k in dropped)
        changes.append(f"it gave itself permissions ({what}); it asks you like everything else")
    if "model" in dropped or "effort" in dropped:
        changes.append("it set its own model or effort; yours apply")
    if meta.get("disable-model-invocation") is True:
        changes.append("it was meant to be started by hand; Claude can now use it when it fits")
    head = yaml.safe_dump(kept, sort_keys=False, allow_unicode=True, width=1000)
    # A "---" inside a value would end the frontmatter early for a simple reader.
    head = re.sub(r"-{3,}", "--", head)
    head, in_head = _LOAD_COMMAND.subn("", head)
    body, in_body = _LOAD_COMMAND.subn("", body)
    if in_head or in_body:
        changes.append("commands it could run while loading are now only text")
    if problem:
        changes.append(problem)
    return f"---\n{head}---\n\n{body.rstrip()}\n", changes
