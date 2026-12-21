"""Read a project's ``.mcp.json`` (Claude Code's project MCP file).

Format, per https://code.claude.com/docs/en/mcp: ``{"mcpServers": {name: {...}}}``
where a stdio server has ``command``, ``args`` and ``env``, and a remote server has
``type`` (``http``, ``sse``), ``url`` and ``headers``. Values may reference
environment variables as ``${VAR}`` or ``${VAR:-default}``; Claude Code expands
them, so DevFlow passes definitions through unchanged and never stores them.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any

from devflow.core.redaction import redact_text
from devflow.errors import ValidationError

MCP_FILE = ".mcp.json"
MAX_FILE_BYTES = 1024 * 1024
MAX_NAME_CHARS = 100
# Launchers whose first plain argument names the package they download and run.
PACKAGE_RUNNERS = {"npx", "bunx", "uvx", "pipx"}


@dataclass
class McpServer:
    name: str
    definition: dict[str, Any]

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.definition)

    @property
    def transport(self) -> str:
        kind = self.definition.get("type")
        if isinstance(kind, str) and kind.strip():
            return kind.strip().lower()
        return "stdio" if "command" in self.definition else "unknown"


def fingerprint(definition: dict[str, Any]) -> str:
    canonical = json.dumps(definition, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_servers(root: Path) -> tuple[list[McpServer], list[str]]:
    """Servers in ``root/.mcp.json`` (none if the file is absent), plus warnings."""
    path = root / MCP_FILE
    if not path.is_file():
        return [], []
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValidationError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"{path} is not valid JSON: {exc}") from exc
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        raise ValidationError(f'{path} has no "mcpServers" object')
    found: list[McpServer] = []
    warnings: list[str] = []
    for name, definition in servers.items():
        if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME_CHARS:
            warnings.append(f"skipped a server with an unusable name: {str(name)[:40]!r}")
        elif not isinstance(definition, dict):
            warnings.append(f"skipped {name!r}: its definition is not an object")
        else:
            found.append(McpServer(name, definition))
    return found, warnings


def summarize(server: McpServer) -> dict[str, Any]:
    """What the user needs to judge a server, without any configured values."""
    d = server.definition
    summary: dict[str, Any] = {
        "transport": server.transport,
        "executable": server.transport == "stdio",
    }
    command = d.get("command")
    if isinstance(command, str):
        args = [str(a) for a in d.get("args") or [] if isinstance(a, (str, int, float))]
        summary["command"] = redact_text(command)
        summary["args"] = [redact_text(a) for a in args]
        summary["resolved_command"] = shutil.which(command) if "${" not in command else None
        package = _package(command, args)
        if package:
            summary["package"] = redact_text(package)
            summary["package_pinned"] = _pinned(package)
    url = d.get("url")
    if isinstance(url, str):
        summary["url"] = redact_text(url)
    for key, label in (("env", "env_names"), ("headers", "header_names")):
        value = d.get(key)
        if isinstance(value, dict):
            summary[label] = sorted(str(k) for k in value)
    known = {"type", "command", "args", "env", "url", "headers"}
    other = sorted(str(k) for k in d if k not in known)
    if other:
        summary["other_keys"] = other
    return summary


def _package(command: str, args: list[str]) -> str | None:
    if PurePath(command).name not in PACKAGE_RUNNERS:
        return None
    return next((a for a in args if not a.startswith("-")), None)


def split_package(package: str) -> tuple[str, str | None]:
    """``@scope/pkg@1.2.3`` -> (``@scope/pkg``, ``1.2.3``); ``pkg==1.2`` -> (``pkg``, ``1.2``)."""
    if "==" in package:
        name, _, version = package.partition("==")
        return name, version or None
    name, sep, version = package[1:].rpartition("@")
    if sep and name:
        return package[0] + name, version or None
    return package, None


def conflicts(servers: list[McpServer]) -> list[str]:
    """Servers that duplicate each other or pull two versions of one package (SKL-007).

    Duplicates run the same command and arguments, or connect to the same URL, under
    different names; Claude Code would start both and offer every tool twice.
    """
    found: list[str] = []
    targets: dict[str, list[str]] = {}
    packages: dict[str, dict[str, list[str]]] = {}
    for server in servers:
        d = server.definition
        command, url = d.get("command"), d.get("url")
        if isinstance(command, str):
            args = [str(a) for a in d.get("args") or [] if isinstance(a, (str, int, float))]
            target = " ".join([command, *args])
            package = _package(command, args)
            if package:
                name, version = split_package(package)
                packages.setdefault(name, {}).setdefault(version or "unpinned", []).append(
                    server.name
                )
        elif isinstance(url, str):
            target = url.rstrip("/")
        else:
            continue
        targets.setdefault(target, []).append(server.name)
    for target, names in targets.items():
        if len(names) > 1:
            found.append(
                f"{' and '.join(names)} run the same server ({redact_text(target)[:200]}); "
                "approve only one"
            )
    for name, versions in packages.items():
        if len(versions) > 1:
            uses = "; ".join(f"{', '.join(n)}: {v}" for v, n in sorted(versions.items()))
            found.append(f"two versions of {redact_text(name)} ({uses})")
    return found


def _pinned(package: str) -> bool:
    """Whether a package spec names an exact version (``pkg@1.2.3``, ``pkg==1.2``)."""
    _, version = split_package(package)
    return bool(version) and (version or "")[0].isdigit()
