"""The catalogue of styles: reading it, naming a style in a request, keeping one's own."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from devflow.errors import NotFoundError, ValidationError
from devflow.orchestrator import intake
from devflow.repertoire.styles import KINDS, PICTURES, Style, Styles, built_in, named_in
from devflow.skills.service import GUIDES


def style(style_id: str, kind: str = "model", *keywords: str, **changes: Any) -> Style:
    title = style_id.replace("-", " ")
    given = {
        "id": style_id,
        "kind": kind,
        "title": {"en": title, "it": title},
        "about": {"en": "How it looks.", "it": "Come appare."},
        "keywords": list(keywords),
        "say": {"en": f"in the {title} style", "it": f"in stile {title}"},
        "recipe": f"The recipe of {style_id}.",
        **changes,
    }
    return Style.model_validate(given)


INK = style("anime-ink", "model", "anime ink", "anime", "anime a inchiostro", "caffè")
SOFT = style("soft-toon", "model", "toon", "morbido")
SMOKE = style("toon-smoke", "vfx", "toon", "fumo da cartone")
STYLES = [INK, SOFT, SMOKE]


def test_the_catalogue_that_ships_is_whole() -> None:
    styles = built_in()
    assert {s.kind for s in styles} == set(KINDS)
    assert max(Counter(s.id for s in styles).values()) == 1
    for s in styles:
        assert s.keywords and s.picture, s.id
        for name in filter(None, (s.picture, s.clip, s.sound)):
            assert (PICTURES / name).is_file(), f"{s.id}: {name} is missing"
        assert not s.guide or (GUIDES / s.guide).is_dir(), f"{s.id}: no guide {s.guide}"
        # Its own words find it, in both languages.
        for said in (s.say.en, s.say.it):
            assert s in named_in(said, list(styles)), f"{s.id}: {said!r} does not name it"


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Fammi una spada ANIME a Inchiòstro", ["anime-ink"]),
        ("a sword, anime-ink look", ["anime-ink"]),
        ("un tavolo color caffe", ["anime-ink"]),
        ("un'esplosione con fumo da cartone", ["toon-smoke"]),
        ("animeink cartoon", []),  # only whole words
        ("Correggi il negozio", []),
    ],
)
def test_a_style_is_found_by_its_words(text: str, ids: list[str]) -> None:
    assert [s.id for s in named_in(text, STYLES)] == ids


def test_the_longest_words_win_and_two_of_a_kind_are_enough() -> None:
    plain = style("anime-plain", "model", "anime")
    assert [s.id for s in named_in("an anime ink sword", [plain, INK])] == ["anime-ink"]
    many = [style(f"look-{n}", "model", word) for n, word in enumerate(("red", "blue", "green"))]
    assert len(named_in("red blue green", many)) == 2


def test_a_word_shared_by_kinds_names_the_kind_the_work_is_about() -> None:
    assert {s.id for s in named_in("a toon tree", STYLES)} == {"soft-toon", "toon-smoke"}
    only = named_in("a toon tree", STYLES, fitting={"model"})
    assert [s.id for s in only] == ["soft-toon"]


def test_own_styles_are_kept_replaced_and_removed(tmp_path: Path) -> None:
    styles = Styles(tmp_path / "home")
    picture = tmp_path / "look.PNG"
    picture.write_bytes(b"\x89PNG")
    saved = styles.save(INK, picture)
    assert saved.picture == "picture.png"
    path = styles.file(saved, saved.picture)
    assert path is not None and path.read_bytes() == b"\x89PNG"
    assert styles.all()[0] == saved and len(styles.all()) == len(built_in()) + 1

    styles.save(INK.model_copy(update={"recipe": "Better."}))
    assert styles.get("anime-ink").recipe == "Better."
    styles.remove("anime-ink")
    with pytest.raises(NotFoundError):
        styles.get("anime-ink")
    # Nothing is gone: both are in the trash.
    assert len(list((tmp_path / "home" / "repertoire" / "trash").glob("style-anime-ink-*"))) == 2
    with pytest.raises(NotFoundError):
        styles.remove("../../anything")


def test_an_own_style_takes_the_place_of_a_shipped_one(tmp_path: Path) -> None:
    shipped = built_in()[0]
    styles = Styles(tmp_path)
    styles.save(shipped.model_copy(update={"recipe": "Mine.", "picture": ""}))
    assert styles.get(shipped.id).recipe == "Mine."
    assert len(styles.all()) == len(built_in())
    styles.remove(shipped.id)
    assert styles.get(shipped.id) == shipped


def test_a_broken_own_style_is_left_out_with_a_note(tmp_path: Path) -> None:
    styles = Styles(tmp_path)
    styles.save(INK)
    for name, content in (("broken", "{"), ("half", '{"id": "half"}'), ("moved", "")):
        folder = styles.root / name
        folder.mkdir()
        (folder / "style.json").write_text(content or INK.model_dump_json(), encoding="utf-8")
    own, notes = styles.own()
    assert [s.id for s in own] == ["anime-ink"]
    assert [n.split(":")[0] for n in notes] == ["broken", "half", "moved"]


def test_what_a_style_may_not_hold(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="letters, digits"):
        style("con")
    with pytest.raises(ValueError, match="plain name"):
        style("a", picture="../secret.png")
    secret = INK.model_copy(update={"recipe": "Use sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAA"})
    with pytest.raises(ValidationError, match="password or key"):
        Styles(tmp_path).save(secret)


# --- the request ------------------------------------------------------------------------


def _read(request: str, **answer: Any) -> intake.Intake:
    base = {"language": "it", "kind": "make", "english": "", "areas": ["modeling_3d"]}
    found = intake.parse({**base, **answer}, request, source="m", styles=STYLES)
    assert found is not None
    return found


def test_the_form_and_the_prompt_name_the_styles() -> None:
    form = intake.schema(STYLES)
    assert form["properties"]["styles"]["items"]["enum"] == [s.id for s in STYLES]
    assert "styles" in form["required"] and "styles" not in intake.SCHEMA["properties"]
    assert "enum" not in str(intake.schema([]).get("properties", {}).get("styles"))
    text = intake.prompt("x", styles=STYLES, result="Ecco la spada.")
    assert "- anime-ink: anime ink. How it looks." in text and "Ecco la spada." in text


def test_words_come_before_what_the_model_saw() -> None:
    found = _read("Una spada anime a inchiostro", styles=["soft-toon", "made-up", "anime-ink"])
    assert found.styles == ["anime-ink", "soft-toon"]
    assert _read("Un albero toon").styles == ["soft-toon"]  # the area is modelling, not effects
    assert intake.fallback("Una spada anime a inchiostro", STYLES).styles == ["anime-ink"]


def test_the_recipe_goes_with_requests_that_build() -> None:
    made = intake.Intake(kind="make", styles=["anime-ink"])
    section = intake.request_section("A sword", made, recipes=[INK], going_on=[SMOKE])
    assert "# The style" in section and "the recipe decides" in section
    assert "## anime ink (anime-ink)\n\nThe recipe of anime-ink." in section
    assert "so far: toon smoke (toon-smoke) (library_style gives the recipe)" in section
    assert "The recipe of toon-smoke" not in section
    asked = intake.Intake(kind="question")
    assert "style" not in intake.request_section("What is it?", asked, recipes=[INK])


def test_a_style_goes_on_until_another_of_its_kind_is_named() -> None:
    first = {"kind": "make", "styles": ["anime-ink", "toon-smoke"]}
    assert intake.styles_of([first, {"kind": "change", "styles": []}], STYLES) == [INK, SMOKE]
    other = {"kind": "make", "styles": ["soft-toon"]}
    assert intake.styles_of([first, other], STYLES) == [SOFT, SMOKE]
    question = {"kind": "question", "styles": ["soft-toon"]}
    assert intake.styles_of([first, question], STYLES) == [INK, SMOKE]


def test_only_what_the_user_really_said_is_feedback() -> None:
    request = "I contorni sono troppo spessi, rifallo"
    found = _read(
        request,
        feedback=[
            {"statement": "Keep outlines thin", "quote": "troppo spessi", "lasting": True},
            {"statement": "Use fewer colours", "quote": "troppi colori ovunque", "lasting": True},
            {"statement": "", "quote": "rifallo", "lasting": True},
            {"statement": "Do it again", "quote": "rifallo", "lasting": "yes"},
            "nonsense",
        ],
    )
    assert [(f.statement, f.lasting) for f in found.feedback] == [
        ("Keep outlines thin", True),
        ("Do it again", False),
    ]
    assert _read(request, feedback="none").feedback == []


def test_every_item_that_comes_with_devflow_can_be_found() -> None:
    """One that breaks a rule is left out with a line in the log, and Claude works without it."""
    from devflow.repertoire.library import FILE, SHIPPED, shipped

    folders = {f.parent.name for f in SHIPPED.glob(f"*/{FILE}")}
    assert {entry.item.id for entry in shipped()} == folders
