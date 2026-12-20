"""Rule-based model and effort routing from a task brief (spec MOD-003, MOD-004).

Rules come from ``[[routing.rules]]`` in config.toml. Routing only fills what the
user left open: a model or effort chosen with the message is never replaced. Every
decision carries its reason so it can be recorded and shown.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from devflow.config.settings import RoutingRule
from devflow.domain.models import TaskBrief


@dataclass
class RouteDecision:
    rule: str | None
    model: str | None
    effort: str | None
    reasons: list[str] = field(default_factory=list)

    def payload(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "model": self.model,
            "effort": self.effort,
            "reasons": self.reasons,
        }


def matches(rule: RoutingRule, brief: TaskBrief) -> bool:
    if not rule.domains and not rule.complexity:
        return False
    if rule.domains and (brief.domain or "").lower() not in rule.domains:
        return False
    return not rule.complexity or brief.complexity in rule.complexity


def route(
    rules: list[RoutingRule],
    brief: TaskBrief | None,
    *,
    model: str | None,
    effort: str | None,
) -> RouteDecision:
    """The model and effort to run with; ``model``/``effort`` are the user's choices."""
    if brief is None:
        return RouteDecision(None, model, effort, ["no brief; routing needs one"])
    rule = next((r for r in rules if matches(r, brief)), None)
    if rule is None:
        what = f"domain {brief.domain or 'unknown'}, complexity {brief.complexity or 'unknown'}"
        return RouteDecision(None, model, effort, [f"no rule matched ({what})"])
    reasons = [f"rule {rule.name!r} matched"]
    routed_model, routed_effort = model, effort
    if rule.model is not None:
        if model is None:
            routed_model = rule.model
        else:
            reasons.append(f"kept your model {model} over the rule's {rule.model}")
    if rule.effort is not None:
        if effort is None:
            routed_effort = rule.effort
        else:
            reasons.append(f"kept your effort {effort} over the rule's {rule.effort}")
    return RouteDecision(rule.name, routed_model, routed_effort, reasons)
