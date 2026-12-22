"""Read a project's Claude Code skills (spec SKL-001, SKL-004, SKL-010).

Layout, per https://code.claude.com/docs/en/skills (read 2026-12-21): a project
skill is ``.claude/skills/<skill-name>/SKILL.md`` with optional YAML frontmatter
(``name`` defaults to the directory name) and optional supporting files such as
scripts; Markdown files in ``.claude/commands/`` are the older form of the same
thing. Claude Code loads these itself; DevFlow only reads them so the user can see
which ones are plain instructions and which can run something.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from devflow.core.redaction import redact_text

SKILLS_DIR = Path(".claude") / "skills"
COMMANDS_DIR = Path(".claude") / "commands"
SKILL_FILE = "SKILL.md"
MAX_SKILLS = 200
MAX_FILES_PER_SKILL = 200
MAX_FILE_BYTES = 1024 * 1024
SCRIPT_SUFFIXES = (".sh", ".bash", ".zsh", ".py", ".js", ".mjs", ".ts", ".ps1", ".rb", ".pl")
# `!` followed by a backquoted command: Claude Code runs it when the skill loads.
_SHELL_INJECTION = re.compile(r"(?<![\w`])!`[^`\n]+`")


@dataclass
class Skill:
    name: str
    source: str  # path relative to the project root
    legacy: bool
    summary: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""


def _frontmatter(text: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """(frontmatter, body, problem)."""
    if not text.startswith("---"):
        return {}, text, None
    end = text.find("\n---", 3)
    if end < 0:
        return None, text, "frontmatter is not closed with ---"
    try:
        data = yaml.safe_load(text[3:end])
    except yaml.YAMLError as exc:
        return None, text[end + 4 :], f"frontmatter is not valid YAML ({str(exc)[:80]})"
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return None, text[end + 4 :], "frontmatter is not a mapping"
    return data, text[end + 4 :], None


def _tools(value: Any) -> list[str]:
    if isinstance(value, str):
        return [t for t in re.split(r"[,\s]+(?![^()]*\))", value) if t]
    if isinstance(value, list):
        return [str(t) for t in value if isinstance(t, (str, int, float))]
    return []


def _files(folder: Path) -> list[Path]:
    out: list[Path] = []
    for current, dirs, names in os.walk(folder, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(names):
            out.append(Path(current) / name)
            if len(out) >= MAX_FILES_PER_SKILL:
                return out
    return out


def _fingerprint(root: Path, files: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        try:
            if path.is_symlink():
                digest.update(b"link:" + os.readlink(path).encode("utf-8"))
            elif path.stat().st_size <= MAX_FILE_BYTES:
                digest.update(hashlib.sha256(path.read_bytes()).digest())
            else:
                digest.update(f"size:{path.stat().st_size}".encode())
        except OSError:
            digest.update(b"unreadable")
    return digest.hexdigest()


def fingerprint(folder: Path) -> str:
    """A digest of a skill folder's file names and contents."""
    return _fingerprint(folder, _files(folder))


def _is_script(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    if path.suffix.lower() in SCRIPT_SUFFIXES:
        return True
    try:
        # The mode bits, not os.access: Windows says every file may be executed.
        return bool(path.stat().st_mode & 0o111)
    except OSError:
        return False


def _describe(
    main: Path, folder: Path | None, root: Path, warnings: list[str]
) -> tuple[str | None, dict[str, Any], str] | None:
    try:
        if main.stat().st_size > MAX_FILE_BYTES:
            warnings.append(f"skipped {main.relative_to(root)}: larger than {MAX_FILE_BYTES} bytes")
            return None
        text = main.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        warnings.append(f"skipped {main.relative_to(root)}: {exc}")
        return None
    meta, body, problem = _frontmatter(text)
    if problem:
        warnings.append(f"{main.relative_to(root)}: {problem}")
    meta = meta or {}
    files = _files(folder) if folder is not None else [main]
    base = folder if folder is not None else main.parent
    scripts = [p.relative_to(base).as_posix() for p in files if p != main and _is_script(p)]
    tools = _tools(meta.get("allowed-tools"))
    summary: dict[str, Any] = {
        "description": redact_text(str(meta.get("description") or "").strip())[:300] or None,
        "files": len(files),
        "scripts": scripts[:20],
        "allowed_tools": [redact_text(t)[:200] for t in tools[:20]],
        "hooks": bool(meta.get("hooks")),
        "shell_commands": bool(_SHELL_INJECTION.search(body)),
        "model_invocation": meta.get("disable-model-invocation") is not True,
    }
    summary["executable"] = bool(
        scripts
        or summary["hooks"]
        or summary["shell_commands"]
        or any(t.split("(")[0] == "Bash" for t in tools)
    )
    name = meta.get("name")
    return (
        str(name).strip()[:100] if isinstance(name, str) and name.strip() else None,
        summary,
        _fingerprint(root, files),
    )


def read_skills(root: Path) -> tuple[list[Skill], list[str]]:
    """Skills in ``root/.claude/skills`` and commands in ``root/.claude/commands``."""
    skills: list[Skill] = []
    warnings: list[str] = []
    skills_dir = root / SKILLS_DIR
    if skills_dir.is_dir():
        for folder in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            main = folder / SKILL_FILE
            if not main.is_file():
                continue
            found = _describe(main, folder, root, warnings)
            if found is None:
                continue
            name, summary, fp = found
            source = main.relative_to(root).as_posix()
            skills.append(Skill(name or folder.name, source, False, summary, fp))
            if len(skills) >= MAX_SKILLS:
                break
    commands_dir = root / COMMANDS_DIR
    if commands_dir.is_dir() and len(skills) < MAX_SKILLS:
        for main in sorted(commands_dir.glob("*.md")):
            found = _describe(main, None, root, warnings)
            if found is None:
                continue
            _, summary, fp = found  # `name` is not read for commands
            skills.append(Skill(main.stem, main.relative_to(root).as_posix(), True, summary, fp))
            if len(skills) >= MAX_SKILLS:
                break
    names: dict[str, str] = {}
    unique: list[Skill] = []
    for skill in skills:
        if skill.name in names:
            warnings.append(
                f"{skill.source} and {names[skill.name]} both define {skill.name!r}; kept the first"
            )
            continue
        names[skill.name] = skill.source
        unique.append(skill)
    return unique, warnings


def executable_parts(summary: dict[str, Any]) -> list[str]:
    """What in a skill can run something, in words."""
    parts: list[str] = []
    if summary.get("scripts"):
        parts.append("scripts: " + ", ".join(summary["scripts"]))
    if summary.get("shell_commands"):
        parts.append("shell commands in its text (!`...`)")
    if summary.get("hooks"):
        parts.append("hooks")
    bash = [t for t in summary.get("allowed_tools", []) if t.split("(")[0] == "Bash"]
    if bash:
        parts.append("declares allowed-tools: " + ", ".join(bash))
    return parts
