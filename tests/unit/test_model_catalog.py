from __future__ import annotations

import pytest

from devflow.runtimes import model_catalog as mc


def test_aliases_have_full_effort_range() -> None:
    for alias in mc.ALIASES:
        info = mc.lookup(alias)
        assert info.is_alias
        assert info.effort_levels == mc.EFFORT_LEVELS


@pytest.mark.parametrize(
    ("model", "family", "version"),
    [
        ("claude-haiku-5-5", "haiku", "5.5"),
        ("claude-opus-5-5[1m]", "opus", "5.5"),
        ("claude-fable-5-2", "fable", "5.2"),
        ("claude-opus-5", "opus", "5"),
        ("claude-sonnet-4-6", "sonnet", "4.6"),
        ("claude-sonnet-4-5-20250929", "sonnet", "4.5"),
    ],
)
def test_parse_model_id(model: str, family: str, version: str) -> None:
    assert mc.parse_model_id(model) == (family, version)


def test_parse_model_id_rejects_other_strings() -> None:
    assert mc.parse_model_id("gpt-4o") is None
    assert mc.parse_model_id("not-a-real-model-xyz") is None


def test_effort_support_by_model() -> None:
    assert mc.lookup("claude-opus-4-6").effort_levels == ("low", "medium", "high", "max")
    assert mc.lookup("claude-haiku-5-5").effort_levels == mc.EFFORT_LEVELS
    # Known family, version not in the table: support is unknown, not assumed.
    assert mc.lookup("claude-haiku-4-5").effort_levels is None
    assert mc.lookup("something-else").effort_levels is None


def test_model_matches() -> None:
    assert mc.model_matches("haiku", "claude-haiku-5-5") is True
    assert mc.model_matches("haiku", "claude-sonnet-5-5") is False
    assert mc.model_matches("opus[1m]", "claude-opus-5-5[1m]") is True
    assert mc.model_matches("default", "claude-opus-5-5") is None
    assert mc.model_matches("claude-haiku-5-5", "claude-haiku-5-5") is True
    assert mc.model_matches("claude-haiku-5-5", "claude-opus-5-5") is False
    assert mc.model_matches("custom-model", "custom-model") is True
