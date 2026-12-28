"""Which model and how much effort a request deserves.

The short reading of the request (intake) says how hard it is; the table below says what
that takes. The user is asked before anything but their own choice is used, unless they
said that the advice always counts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from devflow.orchestrator import areas as areas_mod
from devflow.orchestrator.intake import Intake
from devflow.runtimes import model_catalog

EVENT = "model.advice"
Mode = Literal["ask", "always", "never"]

# Tokens are saved with the model first, then with the effort. Work that people look at needs
# judgement more than length, so there the stronger model works with less effort.
TABLE: dict[str, tuple[str, str]] = {
    "light": ("haiku", "medium"),
    "simple": ("sonnet", "medium"),
    "normal": ("sonnet", "high"),
    "hard": ("opus", "high"),
    "extreme": ("opus", "xhigh"),
}
SEEN_NORMAL = ("opus", "medium")

EFFORT_IT = {
    "low": "basso", "medium": "medio", "high": "alto", "xhigh": "molto alto", "max": "massimo",
}  # fmt: skip


@dataclass(frozen=True)
class Advice:
    level: str
    model: str
    effort: str
    why: str = ""

    def payload(self) -> dict[str, Any]:
        return {"level": self.level, "model": self.model, "effort": self.effort, "why": self.why}


def advise(intake: Intake, model: str | None, effort: str | None) -> Advice | None:
    """What fits better than ``model`` with ``effort``; None when these fit already or the
    request could not be judged."""
    if intake.difficulty not in TABLE:
        return None
    name, level = TABLE[intake.difficulty]
    if intake.difficulty == "normal" and any(a.seen for a in areas_mod.known(intake.areas)):
        name, level = SEEN_NORMAL
    if model is not None and model_catalog.lookup(model).family == name and effort == level:
        return None
    return Advice(intake.difficulty, name, level, intake.difficulty_why)


def named(model: str | None, effort: str | None, *, italian: bool) -> str:
    who = (model or ("modello predefinito" if italian else "default model")).capitalize()
    if effort is None:
        return who
    return (
        f"{who}, impegno {EFFORT_IT.get(effort, effort)}" if italian else f"{who}, {effort} effort"
    )


def question(advice: Advice, model: str | None, effort: str | None, *, italian: bool) -> str:
    """The question as the phone and the approvals page show it."""
    better = named(advice.model, advice.effort, italian=italian)
    mine = named(model, effort, italian=italian)
    why = f" {advice.why}" if advice.why else ""
    if italian:
        return (
            f"Per questa richiesta basta o conviene: {better}. La tua scelta: {mine}.{why}\n"
            "Consenti: usa il consiglio, solo per questa richiesta. Rifiuta: tieni la tua scelta."
        )
    return (
        f"Better suited to this request: {better}. Your choice: {mine}.{why}\n"
        "Allow: use the advice, for this request only. Deny: keep your choice."
    )
