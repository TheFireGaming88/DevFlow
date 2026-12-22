"""Which of the published skills found are shown: originals, and something for every part."""

from __future__ import annotations

from devflow.orchestrator.intake import Intake, SkillSearch
from devflow.skills import advisor
from devflow.skills.models import SkillCandidate, SkillFile
from devflow.skills.service import _best, _score, _without_copies


def _found(repo: str, name: str, about: str, *, sha: str = "", stars: int = 0) -> SkillCandidate:
    return SkillCandidate(
        repo=repo,
        path=f"skills/{name}",
        name=name,
        description=about,
        commit="0" * 40,
        files=[SkillFile(path="SKILL.md", sha=sha or f"{repo}{name}", executable=False)],
        stars=stars,
    )


DESIGN = "Create distinctive production grade web pages with high design quality"


def test_the_original_is_kept_and_not_a_better_known_copy() -> None:
    kept = _without_copies(
        [
            _found("someone/collection", "frontend-design", DESIGN + " today", stars=90_000),
            _found("anthropics/skills", "frontend-design", DESIGN, stars=100),
            _found("other/kit", "frontend-design", "Rules for our company portal", stars=5),
        ]
    )
    assert [c.repo for c in kept] == ["anthropics/skills", "other/kit"]
    assert kept[0].copies == ["someone/collection"]


def test_every_part_of_the_work_keeps_a_place() -> None:
    found = [
        _found(f"a/r{n}", f"roblox-combat-{n}", "roblox combat system", stars=9_000)
        for n in range(20)
    ]
    found.append(_found("b/fx", "hit-sparks", "particles for hits"))
    best = _best(found, _score(found, ["roblox combat", "hit particles"]), 6)
    assert len(best) == 6 and "hit-sparks" in [c.name for c in best]
    assert [c.score for c in best] == sorted((c.score for c in best), reverse=True)


def test_reasons_are_asked_for_in_the_users_language() -> None:
    intake = Intake(language="it", searches=[SkillSearch(query="roblox shop", part="negozio")])
    text = advisor.prompt("Fai un negozio", intake, [(_found("a/b", "shop", "x"), "body")])
    assert "in Italian" in text and "negozio" in text
