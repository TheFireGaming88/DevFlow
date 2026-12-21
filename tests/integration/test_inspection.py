"""Project inspection: conventions and tools read from a project's files (M8a)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from devflow.app_context import initialize
from devflow.context.builder import ContextBuilder
from devflow.inspection.service import inspect_project
from devflow.storage.repositories import projects as projects_repo
from tests.integration.test_cli_runtimes import run
from tests.integration.test_web import H, client_factory  # noqa: F401

ROJO = {
    "name": "Sample Game",
    "globIgnorePaths": ["**/*.spec.luau"],
    "tree": {
        "$className": "DataModel",
        "ReplicatedStorage": {
            "Shared": {"$path": "src/shared"},
            "Packages": {"$path": "Packages"},
        },
        "ServerScriptService": {"Server": {"$path": "src/server"}},
        "StarterPlayer": {"StarterPlayerScripts": {"Client": {"$path": "src/client"}}},
    },
}
MATH = (
    "--!strict\nlocal M = {}\n\n"
    "function M.add(a: number, b: number): number\n\treturn a + b\nend\n\nreturn M\n"
)


def roblox_project(root: Path) -> Path:
    for d in ("src/shared", "src/server", "src/client", "Packages"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "default.project.json").write_text(json.dumps(ROJO))
    (root / "rokit.toml").write_text(
        '[tools]\nrojo = "rojo-rbx/rojo@7.5.1"\nstylua = "JohnnyMorganz/StyLua@2.7.0"\n'
    )
    (root / "wally.toml").write_text(
        '[package]\nname = "me/sample"\nversion = "0.1.0"\nrealm = "shared"\n\n'
        '[dependencies]\nPromise = "evaera/promise@4.0.0"\n'
    )
    (root / ".stylua.toml").write_text('indent_type = "Tabs"\ncolumn_width = 100\n')
    (root / "selene.toml").write_text('std = "roblox"\n')
    (root / ".luaurc").write_text('{"languageMode": "strict"}')
    (root / "src/shared/Math.luau").write_text(MATH)
    (root / "src/server/Main.server.luau").write_text('--!strict\nprint("server")\n')
    (root / "src/client/Main.client.luau").write_text('print("client")\n')
    (root / "src/shared/Math.spec.luau").write_text("return function() end\n")
    (root / "Packages/Promise.lua").write_text("--!strict\nreturn {}\n")
    return root


def _fake_tools(*present: str):  # type: ignore[no-untyped-def]
    def which(name: str) -> str | None:
        return f"/opt/tools/{name}" if name in present else None

    def version(path: str, cwd: Path) -> str | None:
        return f"{Path(path).name} 9.9.9"

    return which, version


def test_roblox_project_facts_tools_and_checks(tmp_path: Path) -> None:
    root = roblox_project(tmp_path / "game")
    which, version = _fake_tools("stylua", "selene")
    profile = inspect_project(root, which=which, version=version)

    assert profile.kinds == ["roblox", "luau"]
    assert profile.files == [
        "default.project.json",
        "rokit.toml",
        "wally.toml",
        ".stylua.toml",
        "selene.toml",
        ".luaurc",
    ]
    facts = "\n".join(profile.facts)
    assert (
        'Rojo project default.project.json ("Sample Game"): src/shared -> '
        "ReplicatedStorage.Shared; Packages -> ReplicatedStorage.Packages; "
        "src/server -> ServerScriptService.Server; "
        "src/client -> StarterPlayer.StarterPlayerScripts.Client"
    ) in facts
    assert "Rojo ignores (default.project.json): **/*.spec.luau" in facts
    assert (
        "Toolchain (rokit.toml): rojo rojo-rbx/rojo@7.5.1, stylua JohnnyMorganz/StyLua@2.7.0"
        in facts
    )
    assert (
        "Wally packages (wally.toml): realm shared; shared: Promise evaera/promise@4.0.0; "
        "installed: Packages"
    ) in facts
    assert "StyLua formatting (.stylua.toml): indent_type Tabs, column_width 100" in facts
    assert "selene linting (selene.toml): std roblox" in facts
    assert "Luau type checking (.luaurc): languageMode strict" in facts
    # Packages are installed code, not the project's: not counted, not checked.
    assert "Luau sources: 4 .luau and 0 .lua files; first line --!strict in 2" in facts
    assert "Tests: 1 *.spec.luau/*.spec.lua files" in facts
    assert "Luau source folders: src/shared, src/server, src/client" in facts

    tools = {t.name: t for t in profile.tools}
    assert tools["stylua"].version == "stylua 9.9.9"
    assert tools["stylua"].pinned == "JohnnyMorganz/StyLua@2.7.0"
    assert tools["rojo"].path is None and tools["rojo"].pinned == "rojo-rbx/rojo@7.5.1"
    checks = {c.name: c.command for c in profile.suggested_checks}
    assert checks == {
        "stylua": ["stylua", "--check", "src/shared", "src/server", "src/client"],
        "selene": ["selene", "src/shared", "src/server", "src/client"],
    }

    which, version = _fake_tools()
    assert inspect_project(root, which=which, version=version).suggested_checks == []


def test_foreman_tables_bad_files_and_other_projects(tmp_path: Path) -> None:
    root = tmp_path / "lib"
    (root / "lib").mkdir(parents=True)
    (root / "default.project.json").write_text('{"name": "Lib", "tree": {"$path": "lib"},}')
    (root / "foreman.toml").write_text(
        '[tools]\nrojo = { github = "rojo-rbx/rojo", version = "7.0.0" }\n'
    )
    (root / "lib" / "init.lua").write_text("return {}\n")
    which, version = _fake_tools()
    profile = inspect_project(root, which=which, version=version)
    assert "Toolchain (foreman.toml): rojo rojo-rbx/rojo@7.0.0" in profile.facts
    assert any("default.project.json: not readable as JSON" in w for w in profile.warnings)

    plain = tmp_path / "py"
    plain.mkdir()
    (plain / "pyproject.toml").write_text("[project]\nname = 'x'\n")
    (plain / ".git").mkdir()
    profile = inspect_project(plain, which=which, version=version)
    assert profile.kinds == ["git", "python"] and profile.tools == []
    assert profile.facts == ["Manifests: pyproject.toml"]


def test_cli_add_inspect_show_and_context(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, home: Path
) -> None:
    root = roblox_project(tmp_path / "game")
    assert run(capsys, "init")[0] == 0
    code, out, err = run(capsys, "project", "add", "game", "--path", str(root))
    assert code == 0, err
    assert "found: roblox, luau" in out
    code, out, _ = run(capsys, "project", "show", "game")
    assert "Rojo project default.project.json" in out and "Tools on the DevFlow host" in out

    (root / "aftman.toml").write_text('[tools]\nselene = "Kampfkarren/selene@0.33.0"\n')
    code, out, _ = run(capsys, "project", "inspect", "game", "--json")
    assert code == 0
    data = json.loads(out)
    assert "aftman.toml" in data["files"]

    ctx = initialize(home)[0]
    with ctx.db.read() as conn:
        project = projects_repo.find(conn, "game")
    pack = ContextBuilder(ctx.db, ctx.settings.context).build(
        "add a sprint button", project_id=project.id, conversation_id=None
    )
    names = [s.name for s in pack.sections]
    assert names[:2] == ["project", "project_profile"]
    section = pack.sections[1].text
    assert section.startswith("## Project files and tools (read by DevFlow from the project on")
    assert "- Luau type checking (.luaurc): languageMode strict" in section

    code, _, err = run(capsys, "project", "add", "nopath")
    assert code == 0
    code, _, err = run(capsys, "project", "inspect", "nopath")
    assert code != 0 and "has no path to inspect" in err


def test_api_inspect(client_factory, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    root = roblox_project(tmp_path / "game")
    client, _, _ = client_factory("structured_success.jsonl")
    made = client.post("/api/projects", json={"name": "g", "path": str(root)}, headers=H)
    assert made.status_code == 201
    assert made.json()["profile"]["kinds"] == ["roblox", "luau"]
    (root / "selene.toml").unlink()
    again = client.post(f"/api/projects/{made.json()['id']}/inspect", json={}, headers=H)
    assert again.status_code == 200
    assert "selene.toml" not in again.json()["profile"]["files"]


@pytest.mark.skipif(
    not (shutil.which("stylua") and shutil.which("selene")),
    reason="StyLua and selene are not on PATH",
)
def test_suggested_checks_run_with_the_real_tools(tmp_path: Path) -> None:
    root = roblox_project(tmp_path / "game")
    (root / "selene.toml").write_text('std = "lua51"\n')  # roblox std needs a download
    profile = inspect_project(root)
    tools = {t.name: t for t in profile.tools}
    assert tools["stylua"].version and tools["stylua"].version.startswith("stylua ")
    checks = {c.name: c.command for c in profile.suggested_checks}
    env = {**os.environ}
    ok = subprocess.run(checks["stylua"], cwd=root, env=env, capture_output=True, check=False)
    assert ok.returncode == 0, ok.stdout
    (root / "src/client/Main.client.luau").write_text('print(  "client" )\n')
    bad = subprocess.run(checks["stylua"], cwd=root, env=env, capture_output=True, check=False)
    assert bad.returncode == 1
    (root / "src/client/Main.client.luau").write_text("print(undefined_global)\n")
    lint = subprocess.run(checks["selene"], cwd=root, env=env, capture_output=True, check=False)
    assert lint.returncode == 1 and b"undefined_global" in lint.stdout


def test_rojo_build_check_and_missing_paths(tmp_path: Path) -> None:
    root = roblox_project(tmp_path / "game")
    which, version = _fake_tools("rojo")
    profile = inspect_project(root, which=which, version=version)
    (check,) = profile.suggested_checks
    assert check.name == "rojo_build"
    assert check.command == [
        "rojo",
        "build",
        "default.project.json",
        "--output",
        "{tmp}/build.rbxl",  # a place: the tree is a DataModel
    ]
    assert "never the project" in check.reason and "missing" not in check.reason
    assert not any("not on disk" in f for f in profile.facts)

    shutil.rmtree(root / "Packages")  # not installed yet
    profile = inspect_project(root, which=which, version=version)
    assert (
        "Rojo paths not on disk (default.project.json): Packages "
        "(Packages folders come from `wally install`)"
    ) in profile.facts
    assert "Packages is missing here, so it fails" in profile.suggested_checks[0].reason

    lib = tmp_path / "lib"
    (lib / "src").mkdir(parents=True)
    (lib / "default.project.json").write_text(json.dumps({"name": "lib", "tree": {"$path": "src"}}))
    (check,) = inspect_project(lib, which=which, version=version).suggested_checks
    assert check.command[-1] == "{tmp}/build.rbxm"  # a model


@pytest.mark.skipif(not shutil.which("rojo"), reason="Rojo is not on PATH")
def test_rojo_build_check_runs_with_the_real_tool(
    home: Path,
    fake_claude: object,
    tmp_path: Path,
) -> None:
    from devflow.domain.enums import TaskState
    from tests.integration.test_workflow_runner import RUN, Env, flow

    env = Env(home, fake_claude, tmp_path)  # type: ignore[arg-type]
    root = roblox_project(env.workdir)
    (check,) = [c for c in inspect_project(root).suggested_checks if c.name == "rojo_build"]
    step = {"id": "rojo", "type": "deterministic_validation", "depends_on": ["build"]}
    env.register(flow(RUN, {**step, "command": check.command}))
    summary = env.start()
    assert summary.task.state == TaskState.COMPLETED, summary.steps
    out = env.steps(summary.task.id)["rojo"].output
    assert out["exit_code"] == 0 and "Built project to build.rbxl" in out["output"]
    assert sorted(p.name for p in root.iterdir() if p.suffix.startswith(".rbx")) == []

    (root / "src/shared/Thing.model.json").write_text('{ "className": "Part", bad }')
    summary = env.start()
    assert summary.task.state == TaskState.FAILED
    out = env.steps(summary.task.id)["rojo"].output
    assert out["exit_code"] == 1 and "not a valid JSON model" in out["output"]


def test_lune_test_script_is_found_where_lune_run_looks(tmp_path: Path) -> None:
    root = roblox_project(tmp_path / "game")
    (root / ".lune").mkdir()
    (root / ".lune/test.luau").write_text("--> Runs the specs\nprint('ok')\n")
    which, version = _fake_tools("lune")
    profile = inspect_project(root, which=which, version=version)

    assert ".lune/test.luau" in profile.files
    assert "Lune test script: .lune/test.luau (`lune run test`): Runs the specs" in profile.facts
    (check,) = profile.suggested_checks
    assert check.name == "tests" and check.command == ["lune", "run", "test"]
    assert "1 *.spec files" in check.reason and "exit non-zero" in check.reason

    # Lune looks in the project folder before lune/ and .lune/: a test.luau there wins.
    (root / "test.luau").write_text("print('root')\n")
    facts = inspect_project(root, which=which, version=version).facts
    assert "Lune test script: test.luau (`lune run test`)" in facts

    # Without Lune on this machine: the script is reported, no check suggested.
    which, version = _fake_tools()
    profile = inspect_project(root, which=which, version=version)
    assert profile.suggested_checks == []
    assert any(f.startswith("Lune test script: test.luau") for f in profile.facts)


def test_other_lune_test_names_and_folders(tmp_path: Path) -> None:
    root = roblox_project(tmp_path / "game")
    (root / "lune").mkdir()
    (root / "lune/tests.lua").write_text("print('ok')\n")
    (root / "lune/build.luau").write_text("print('not a test')\n")
    which, version = _fake_tools("lune")
    (check,) = inspect_project(root, which=which, version=version).suggested_checks
    assert check.command == ["lune", "run", "tests"]
    assert "lune/tests.lua is the project's Lune test script" in check.reason

    (root / "lune/tests.lua").unlink()
    assert inspect_project(root, which=which, version=version).suggested_checks == []

    # A folder with an init file is a script; a folder without one is passed over.
    (root / "spec").mkdir()  # specs kept in a root folder: not a script
    (root / ".lune/spec").mkdir(parents=True)
    (root / ".lune/spec/init.luau").write_text("print('ok')\n")
    (check,) = inspect_project(root, which=which, version=version).suggested_checks
    assert check.command == ["lune", "run", "spec"]
    assert ".lune/spec/init.luau is the project's Lune test script" in check.reason

    # Two matches in one folder: Lune refuses the name, so nothing is suggested.
    (root / ".lune/spec.lua").write_text("print('also')\n")
    profile = inspect_project(root, which=which, version=version)
    assert profile.suggested_checks == []
    assert (
        "`lune run spec` would fail here: .lune/spec.lua and .lune/spec/init.luau both match"
        in profile.warnings[0]
    )


LUNE_TEST = (
    "--> Runs the specs\n"
    'local Math = require("../src/shared/Math")\n'
    'assert(Math.add(1, 2) == 3, "add failed")\n'
    'print("1 test passed")\n'
)


@pytest.mark.skipif(not shutil.which("lune"), reason="Lune is not on PATH")
def test_lune_test_check_runs_with_the_real_tool(
    home: Path,
    fake_claude: object,
    tmp_path: Path,
) -> None:
    from devflow.domain.enums import TaskState
    from tests.integration.test_workflow_runner import RUN, Env, flow

    env = Env(home, fake_claude, tmp_path)  # type: ignore[arg-type]
    root = roblox_project(env.workdir)
    (root / ".lune").mkdir()
    (root / ".lune/test.luau").write_text(LUNE_TEST)
    profile = inspect_project(root)
    assert any(t.name == "lune" and t.version for t in profile.tools)
    (check,) = [c for c in profile.suggested_checks if c.name == "tests"]
    step = {"id": "tests", "type": "deterministic_validation", "depends_on": ["build"]}
    env.register(flow(RUN, {**step, "command": check.command}))
    summary = env.start()
    assert summary.task.state == TaskState.COMPLETED, summary.steps
    out = env.steps(summary.task.id)["tests"].output
    assert out["exit_code"] == 0 and "1 test passed" in out["output"]

    math = root / "src/shared/Math.luau"
    math.write_text(math.read_text().replace("a + b", "a - b"))
    summary = env.start()
    assert summary.task.state == TaskState.FAILED
    out = env.steps(summary.task.id)["tests"].output
    assert out["exit_code"] == 1 and "add failed" in out["output"]
