"""Rule-based routing from the task brief (spec MOD-003, MOD-004)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devflow.config.settings import RoutingRule
from devflow.domain.models import TaskBrief
from devflow.orchestrator.routing import matches, route

ART = RoutingRule(name="art", domains=["3D_Art"], complexity=["high"], model="opus", effort="high")
CODE = RoutingRule(name="code", domains=["code"], model="sonnet")


def _brief(domain: str | None, complexity: str | None) -> TaskBrief:
    return TaskBrief(summary="s", domain=domain, complexity=complexity)  # type: ignore[arg-type]


def test_rules_match_on_every_condition_they_set() -> None:
    assert ART.domains == ["3d_art"]
    assert matches(ART, _brief("3d_art", "high"))
    assert not matches(ART, _brief("3d_art", "low"))
    assert not matches(ART, _brief("code", "high"))
    assert matches(CODE, _brief("code", None))
    assert not matches(RoutingRule(name="empty", model="opus"), _brief("code", "low"))


def test_first_match_fills_only_what_the_user_left_open() -> None:
    decision = route([ART, CODE], _brief("3d_art", "high"), model=None, effort=None)
    assert (decision.rule, decision.model, decision.effort) == ("art", "opus", "high")

    kept = route([ART], _brief("3d_art", "high"), model="haiku", effort=None)
    assert (kept.model, kept.effort) == ("haiku", "high")
    assert any("kept your model haiku" in r for r in kept.reasons)

    none = route([ART], _brief("audio", "low"), model=None, effort="low")
    assert none.rule is None and (none.model, none.effort) == (None, "low")
    assert "no rule matched" in none.reasons[0]
    assert route([ART], None, model=None, effort=None).rule is None


def test_rule_effort_is_checked_by_settings() -> None:
    with pytest.raises(ValidationError):
        RoutingRule(name="bad", domains=["x"], effort="extreme")  # type: ignore[arg-type]
