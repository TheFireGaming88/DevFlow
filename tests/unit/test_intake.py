"""Sorting a request: areas, language, English version, skill searches."""

from __future__ import annotations

from devflow.orchestrator import areas, intake

ITALIAN = "Crea un negozio con interfaccia per vendere spade"


def _answer(**changes: object) -> dict[str, object]:
    base = {
        "language": "it",
        "kind": "make",
        "english": "Create a shop with an interface to sell swords",
        "areas": ["ui", "programming"],
        "searches": [{"query": "roblox ui shop", "part": "interfaccia"}],
    }
    return {**base, **changes}


def test_every_area_is_complete_and_bilingual() -> None:
    for area in areas.AREAS:
        assert area.title and area.title_it and area.about and area.how and area.words
        shown = areas.notices([area], set(), italian=True)
        assert all(text.startswith(area.title_it) for text in shown)
        # An untranslated text would show up in both languages.
        english = {t.split(": ", 1)[1] for t in areas.notices([area], set())}
        assert not english & {t.split(": ", 1)[1] for t in shown}


def test_connected_applications_need_no_hint() -> None:
    modelling = areas.known(["modeling_3d"])
    assert areas.notices(modelling, set())
    assert not areas.notices(modelling, {"devflow_maya"})


def test_areas_without_a_model_come_from_words_in_both_languages() -> None:
    assert areas.guess("modella una sedia in Maya")[0] == "modeling_3d"
    assert areas.guess("fix the bug in this script")[0] == "programming"
    assert areas.guess("ciao") == []


def test_the_answer_is_checked() -> None:
    found = intake.parse(
        _answer(
            areas=["ui", "cooking", "ui"],
            searches=[
                {"query": "roblox ui shop", "part": "x"},
                {"query": "Roblox UI shop", "part": "again"},
                {"query": "", "part": "empty"},
                "not a search",
            ],
        ),
        ITALIAN,
        source="m",
    )
    assert found is not None
    assert found.areas == ["ui"]
    assert [s.query for s in found.searches] == ["roblox ui shop"]
    assert intake.parse("nonsense", ITALIAN, source="m") is None


def test_a_truncated_translation_is_dropped() -> None:
    found = intake.parse(_answer(english="Shop"), ITALIAN, source="m")
    assert found is not None and found.english == ""
    section = intake.request_section(ITALIAN, found)
    assert ITALIAN in section and "Italian" in section


def test_the_model_gets_english_and_the_users_own_words() -> None:
    found = intake.parse(_answer(), ITALIAN, source="m")
    section = intake.request_section(ITALIAN, found)
    assert section.index("Create a shop") < section.index(ITALIAN)
    assert "in Italian" in section
    assert intake.request_section("Fix it", intake.Intake()) == "# Request\n\nFix it"
