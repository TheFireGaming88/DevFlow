import json
from pathlib import Path

import pytest

from devflow.cli.main import main
from tests.conftest import REPO_ROOT


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_status_before_init_reports_not_ready(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "status")
    assert code == 1
    assert "devflow init" in out


def test_full_foundation_flow(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert run(capsys, "init")[0] == 0
    code, out, _ = run(capsys, "status", "--json")
    info = json.loads(out)
    assert code == 0 and info["schema_version"] == info["schema_latest"]

    assert run(capsys, "project", "add", "game", "--path", str(tmp_path))[0] == 0
    code, out, _ = run(
        capsys, "task", "submit", "Make a coin pickup", "--project", "game", "--json"
    )
    task = json.loads(out)
    assert task["state"] == "received"

    code, out, _ = run(capsys, "task", "list", "--json")
    assert [t["id"] for t in json.loads(out)] == [task["id"]]

    code, out, _ = run(capsys, "task", "show", task["id"], "--json")
    shown = json.loads(out)
    assert shown["events"][0]["kind"] == "task.received"

    assert run(capsys, "task", "cancel", task["id"])[0] == 0
    code, _, err = run(capsys, "task", "cancel", task["id"])
    assert code == 5 and "already cancelled" in err


def test_project_path_must_exist(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    run(capsys, "init")
    code, _, err = run(capsys, "project", "add", "x", "--path", str(tmp_path / "missing"))
    assert code == 6 and "not a directory" in err


def test_workflow_commands(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    run(capsys, "init")
    example = str(REPO_ROOT / "examples" / "workflows" / "roblox.organic_character.yaml")
    code, out, _ = run(capsys, "workflow", "validate", example)
    assert code == 0 and "valid: roblox.organic_character v1" in out
    assert run(capsys, "workflow", "register", example)[0] == 0
    code, out, _ = run(capsys, "workflow", "list", "--json")
    assert json.loads(out)[0]["workflow_id"] == "roblox.organic_character"
    schema_path = tmp_path / "schema.json"
    assert run(capsys, "workflow", "schema", "--output", str(schema_path))[0] == 0
    assert json.loads(schema_path.read_text())["title"] == "DevFlow workflow definition"


def test_commands_require_init(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "task", "list")
    assert code == 3 and "devflow init" in err
