"""Roblox and Luau projects: Rojo, toolchain pins, Wally, StyLua, selene, .luaurc.

Formats, as documented by each tool:
- Rojo ``*.project.json`` (rojo.space/docs/v7/project-format): ``name``, ``tree``
  of instance descriptions with ``$className``, ``$path`` (relative to the project
  file's folder), ``$properties``; ``globIgnorePaths``.
- Aftman ``aftman.toml`` and Rokit ``rokit.toml``: ``[tools] name = "owner/repo@1.2.3"``;
  Foreman ``foreman.toml``: ``[tools] name = { github = "owner/repo", version = "1.2.3" }``.
- Wally ``wally.toml``: ``[package]`` (name, realm), ``[dependencies]``,
  ``[server-dependencies]``, ``[dev-dependencies]``.
- StyLua ``stylua.toml`` / ``.stylua.toml`` (column_width, indent_type, ...);
  ``stylua --check <paths>`` exits 1 when files need formatting.
- selene ``selene.toml`` (``std``); ``selene <paths>`` lints.
- ``.luaurc`` (JSON): ``languageMode`` strict / nonstrict / nocheck.
- Lune scripts (lune-org.github.io/docs/getting-started/2-command-line-usage):
  ``lune run <name>`` looks for the script in the current directory, then in ``lune``
  and ``.lune`` there (then the same folders in the home directory); ``.luau`` is the
  recommended extension, ``.lua`` also works; a first-line ``-->`` comment is the
  description ``lune list`` shows. Lune has no test runner of its own, so a project's
  tests run through its own script. Seen with Lune 0.11.2 (not in the docs): a
  ``<name>/init.luau`` folder also matches, a folder without an init file is passed
  over, the first folder with a match wins, and two matches in one folder (``test.luau``
  and ``test.lua``) make ``lune run`` fail; a script that raises an error exits 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.inspection.files import head, read_json, read_toml, walk

TOOLCHAIN_FILES = ("rokit.toml", "aftman.toml", "foreman.toml")
STYLUA_FILES = ("stylua.toml", ".stylua.toml")
# Tools whose presence on the host DevFlow reports for a Roblox project.
ROBLOX_TOOLS = ("rojo", "stylua", "selene", "wally", "lune", "luau-lsp")
STYLUA_KEYS = (
    "syntax",
    "indent_type",
    "indent_width",
    "column_width",
    "quote_style",
    "call_parentheses",
    "line_endings",
)
# Script names taken as the project's test runner, in this order.
LUNE_TEST_NAMES = ("test", "tests", "spec", "specs")
LUNE_DIRS = ("", "lune", ".lune")  # the project-folder part of Lune's lookup order
LUNE_FORMS = ("{}.luau", "{}.lua", "{}/init.luau", "{}/init.lua")
MAX_MAPPINGS = 40
MAX_DEPTH = 12
MAX_HEADERS = 5_000


@dataclass
class RobloxFindings:
    files: list[str] = field(default_factory=list)
    facts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pins: dict[str, str] = field(default_factory=dict)  # tool -> pinned spec
    source_dirs: list[str] = field(default_factory=list)  # relative to the root
    has_stylua_config: bool = False
    has_selene_config: bool = False
    # Rojo project files with a tree, and whether the tree is a whole place (DataModel).
    rojo_projects: list[tuple[str, bool]] = field(default_factory=list)
    missing_paths: list[str] = field(default_factory=list)  # Rojo $path entries not on disk
    spec_files: int = 0  # *.spec.luau / *.spec.lua files
    # The project's Lune test script: (name for `lune run`, its path relative to the root).
    lune_test: tuple[str, str] | None = None


def _rojo_mappings(
    node: Any, instance: str, base: Path, out: list[tuple[str, str]], depth: int = 0
) -> None:
    if not isinstance(node, dict) or depth > MAX_DEPTH or len(out) >= MAX_MAPPINGS:
        return
    path = node.get("$path")
    if isinstance(path, str):
        out.append((instance, path))
    for key, child in node.items():
        if not key.startswith("$"):
            _rojo_mappings(child, f"{instance}.{key}" if instance else key, base, out, depth + 1)


def _rojo(root: Path, found: RobloxFindings) -> bool:
    projects = sorted(root.glob("*.project.json"))
    projects.sort(key=lambda p: p.name != "default.project.json")
    if not projects:
        return False
    for project_file in projects[:3]:
        rel = project_file.name
        found.files.append(rel)
        data = read_json(project_file, found.warnings, rel)
        if not isinstance(data, dict) or not isinstance(data.get("tree"), dict):
            found.warnings.append(f"{rel}: no Rojo tree")
            continue
        name = data.get("name") if isinstance(data.get("name"), str) else None
        mappings: list[tuple[str, str]] = []
        root_name = "DataModel" if data["tree"].get("$className") == "DataModel" else ""
        found.rojo_projects.append((rel, bool(root_name)))
        _rojo_mappings(data["tree"], root_name, project_file.parent, mappings)
        shown = "; ".join(
            f"{path} -> {instance.removeprefix('DataModel.') or name or 'root'}"
            for instance, path in mappings
        )
        title = f' ("{name}")' if name else ""
        found.facts.append(
            f"Rojo project {rel}{title}: {shown or 'no $path mappings'}"
            + (" (first mappings only)" if len(mappings) >= MAX_MAPPINGS else "")
        )
        ignores = data.get("globIgnorePaths")
        if isinstance(ignores, list) and ignores:
            found.facts.append(f"Rojo ignores ({rel}): {', '.join(map(str, ignores[:10]))}")
        missing: list[str] = []
        for _, path in mappings:
            target = project_file.parent / path
            if not target.exists():
                missing.append(path)
                if path not in found.missing_paths:
                    found.missing_paths.append(path)
            rel_dir = target.relative_to(root).as_posix() if target.is_relative_to(root) else None
            if (
                rel_dir
                and target.is_dir()
                and rel_dir not in found.source_dirs
                and not rel_dir.split("/")[0].endswith("Packages")
            ):
                found.source_dirs.append(rel_dir)
        if missing:
            packages = any(Path(m).name.endswith("Packages") for m in missing)
            found.facts.append(
                f"Rojo paths not on disk ({rel}): {', '.join(missing[:10])}"
                + (" (Packages folders come from `wally install`)" if packages else "")
            )
    return True


def _toolchain(root: Path, found: RobloxFindings) -> None:
    for name in TOOLCHAIN_FILES:
        path = root / name
        if not path.is_file():
            continue
        found.files.append(name)
        data = read_toml(path, found.warnings, name)
        tools = data.get("tools") if isinstance(data, dict) else None
        if not isinstance(tools, dict):
            continue
        pins: list[str] = []
        for tool, spec in tools.items():
            if isinstance(spec, str):
                pin = spec
            elif isinstance(spec, dict):
                source = spec.get("github") or spec.get("gitlab") or spec.get("source") or "?"
                pin = f"{source}@{spec.get('version', '?')}"
            else:
                continue
            found.pins.setdefault(str(tool), pin)
            pins.append(f"{tool} {pin}")
        if pins:
            found.facts.append(f"Toolchain ({name}): {', '.join(pins[:15])}")


def _wally(root: Path, found: RobloxFindings) -> None:
    path = root / "wally.toml"
    if not path.is_file():
        return
    found.files.append("wally.toml")
    data = read_toml(path, found.warnings, "wally.toml")
    if not isinstance(data, dict):
        return
    raw_package = data.get("package")
    package: dict[str, Any] = raw_package if isinstance(raw_package, dict) else {}
    parts = []
    if package.get("realm"):
        parts.append(f"realm {package['realm']}")
    for table, label in (
        ("dependencies", "shared"),
        ("server-dependencies", "server"),
        ("dev-dependencies", "dev"),
    ):
        deps = data.get(table)
        if isinstance(deps, dict) and deps:
            listed = ", ".join(f"{alias} {spec}" for alias, spec in list(deps.items())[:12])
            parts.append(f"{label}: {listed}")
    installed = [d for d in ("Packages", "ServerPackages", "DevPackages") if (root / d).is_dir()]
    parts.append(f"installed: {', '.join(installed)}" if installed else "not installed here")
    found.facts.append(f"Wally packages (wally.toml): {'; '.join(parts)}")


def _formatters(root: Path, found: RobloxFindings) -> None:
    for name in STYLUA_FILES:
        path = root / name
        if path.is_file():
            found.files.append(name)
            found.has_stylua_config = True
            data = read_toml(path, found.warnings, name) or {}
            set_keys = [f"{k} {data[k]}" for k in STYLUA_KEYS if k in data]
            found.facts.append(f"StyLua formatting ({name}): {', '.join(set_keys) or 'defaults'}")
            break
    path = root / "selene.toml"
    if path.is_file():
        found.files.append("selene.toml")
        found.has_selene_config = True
        data = read_toml(path, found.warnings, "selene.toml") or {}
        std = data.get("std")
        found.facts.append(f"selene linting (selene.toml): std {std or 'default'}")
    path = root / ".luaurc"
    if path.is_file():
        found.files.append(".luaurc")
        luaurc = read_json(path, found.warnings, ".luaurc")
        if isinstance(luaurc, dict) and luaurc.get("languageMode"):
            mode = luaurc["languageMode"]
            found.facts.append(f"Luau type checking (.luaurc): languageMode {mode}")


def _sources(root: Path, found: RobloxFindings) -> int:
    luau = lua = specs = 0
    modes: dict[str, int] = {}
    for i, path in enumerate(walk(root, (".luau", ".lua"))):
        if path.suffix == ".luau":
            luau += 1
        else:
            lua += 1
        if path.name.endswith((".spec.luau", ".spec.lua")):
            specs += 1
        if i < MAX_HEADERS:
            first = head(path).lstrip("\ufeff").lstrip()
            for mode in ("--!strict", "--!nonstrict", "--!nocheck"):
                if first.startswith(mode):
                    modes[mode] = modes.get(mode, 0) + 1
    total = luau + lua
    if total:
        line = f"Luau sources: {luau} .luau and {lua} .lua files"
        if modes:
            line += "; first line " + ", ".join(f"{m} in {n}" for m, n in sorted(modes.items()))
        found.facts.append(line + " (Packages folders not counted)")
    if specs:
        found.facts.append(f"Tests: {specs} *.spec.luau/*.spec.lua files (TestEZ-style naming)")
    found.spec_files = specs
    return total


def _lune_script(root: Path, name: str) -> list[str]:
    """What ``lune run <name>`` matches in the first project folder that has a match:
    one path, several (Lune refuses the name as ambiguous) or none."""
    for folder in LUNE_DIRS:
        forms = [form.format(name) for form in LUNE_FORMS]
        matches = [f"{folder}/{f}" if folder else f for f in forms]
        matches = [rel for rel in matches if (root / rel).is_file()]
        if matches:
            return matches
    return []


def _lune(root: Path, found: RobloxFindings) -> None:
    for name in LUNE_TEST_NAMES:
        matches = _lune_script(root, name)
        if not matches:
            continue
        if len(matches) > 1:
            found.warnings.append(
                f"`lune run {name}` would fail here: {' and '.join(matches)} both match, "
                "and Lune refuses an ambiguous script name"
            )
            return
        rel = matches[0]
        found.lune_test = (name, rel)
        found.files.append(rel)
        lines = head(root / rel).lstrip("\ufeff").splitlines()
        first = lines[0].strip() if lines else ""
        about = first[3:].strip() if first.startswith("-->") else ""
        line = f"Lune test script: {rel} (`lune run {name}`)"
        found.facts.append(line + (f": {about[:120]}" if about else ""))
        return


def inspect_roblox(root: Path) -> RobloxFindings | None:
    """None unless the folder looks like a Roblox or Luau project."""
    found = RobloxFindings()
    has_rojo = _rojo(root, found)
    _toolchain(root, found)
    _wally(root, found)
    _formatters(root, found)
    sources = _sources(root, found)
    if not (has_rojo or sources or "wally.toml" in found.files):
        return None
    _lune(root, found)
    if not found.source_dirs and (root / "src").is_dir():
        found.source_dirs.append("src")
    return found
