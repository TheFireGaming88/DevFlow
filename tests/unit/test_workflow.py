import json
from pathlib import Path
from typing import Any

import pytest

from devflow.domain.workflow import (
    load_workflow_file,
    parse_workflow,
    workflow_json_schema,
)
from devflow.errors import ValidationError
from tests.conftest import REPO_ROOT


def wf(steps: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {"id": "test.flow", "version": 1, "domain": "programming", "steps": steps, **extra}


def test_spec_example_validates() -> None:
    definition = load_workflow_file(
        REPO_ROOT / "examples" / "workflows" / "roblox.organic_character.yaml"
    )
    assert definition.topological_order()[0] == "research"
    assert definition.topological_order()[-1] == "export"
    assert definition.step("refine").condition is not None


def test_duplicate_step_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate step ids"):
        parse_workflow(wf([{"id": "a", "type": "tool"}, {"id": "a", "type": "tool"}]))


def test_unknown_dependency() -> None:
    with pytest.raises(ValidationError, match="unknown steps"):
        parse_workflow(wf([{"id": "a", "type": "tool", "depends_on": ["zzz"]}]))


def test_cycle_detected() -> None:
    steps = [
        {"id": "a", "type": "tool", "depends_on": ["b"]},
        {"id": "b", "type": "tool", "depends_on": ["a"]},
    ]
    with pytest.raises(ValidationError, match="cycle"):
        parse_workflow(wf(steps))


def test_condition_must_reference_ancestor() -> None:
    steps = [
        {"id": "a", "type": "tool"},
        {"id": "b", "type": "tool", "condition": {"step": "a", "status": ["failed"]}},
    ]
    with pytest.raises(ValidationError, match="not one of its dependencies"):
        parse_workflow(wf(steps))


def test_retry_bounds_and_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        parse_workflow(wf([{"id": "a", "type": "tool", "retry": {"max_attempts": 99}}]))
    with pytest.raises(ValidationError):
        parse_workflow(wf([{"id": "a", "type": "tool", "surprise": True}]))
    with pytest.raises(ValidationError):
        parse_workflow(wf([{"id": "a", "type": "not_a_type"}]))


def test_order_keeps_declaration_for_ties() -> None:
    steps = [
        {"id": "x", "type": "tool"},
        {"id": "y", "type": "tool"},
        {"id": "z", "type": "tool", "depends_on": ["x", "y"]},
    ]
    assert parse_workflow(wf(steps)).topological_order() == ["x", "y", "z"]


def test_json_file_and_schema(tmp_path: Path) -> None:
    path = tmp_path / "flow.json"
    path.write_text(json.dumps(wf([{"id": "a", "type": "research"}])))
    assert load_workflow_file(path).id == "test.flow"
    schema = workflow_json_schema()
    assert schema["title"] == "DevFlow workflow definition"
    assert "steps" in schema["properties"]


def test_unparseable_file(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("steps: [unclosed")
    with pytest.raises(ValidationError, match="cannot parse"):
        load_workflow_file(path)


def test_only_a_refinement_escalates_and_it_names_something() -> None:
    import pytest

    from devflow.domain.workflow import parse_workflow
    from devflow.errors import ValidationError

    base = {"id": "x.flow", "version": 1, "domain": "general"}
    run = {"id": "run", "type": "runtime_execution", "escalate": {"model": "sonnet"}}
    with pytest.raises(ValidationError, match="only conditional_refinement steps escalate"):
        parse_workflow({**base, "steps": [run]})
    fix = {
        "id": "fix",
        "type": "conditional_refinement",
        "depends_on": ["run"],
        "condition": {"step": "run", "status": ["failed"]},
        "escalate": {},
    }
    with pytest.raises(ValidationError, match="names a model, an effort, or both"):
        parse_workflow({**base, "steps": [{"id": "run", "type": "runtime_execution"}, fix]})
