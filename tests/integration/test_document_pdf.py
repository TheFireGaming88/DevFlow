"""A document is one page and one call: the PDF, what does not fit, and one overview."""

import re
from pathlib import Path

import pytest

from devflow.config.settings import load_settings
from devflow.media import tools
from devflow.media.files import Places, _shipped
from devflow.media.render import Shot, render
from devflow.orchestrator.areas import is_paper, without_pictures
from devflow.orchestrator.intake import parse

needs_browser = pytest.mark.skipif(not tools.browsers(), reason="needs a browser")
GDD = "Scrivi il GDD completo in PDF del mio gioco, con tabelle"


def made(root: Path, body: str) -> tuple[list[str], int, bytes]:
    page, out = root / "gdd.html", root / "gdd.pdf"
    page.write_text(f"<!doctype html><meta charset=utf-8>{body}", encoding="utf-8")
    done = render(
        Places(root),
        page,
        out,
        Shot(),
        browsers=tools.browsers(),
        ffmpeg=lambda: pytest.fail("a document needs no FFmpeg"),
    )
    return done.notes, len(done.pictures), out.read_bytes()


@needs_browser
def test_a_document_says_itself_what_does_not_fit(tmp_path: Path) -> None:
    line = "<p>" + "The player blows up a mountain and runs. " * 12 + "</p>"
    sheet = '<section class="page" data-foot="GDD"><h1>Loop</h1>{}</section>'
    body = (
        '<body class="doc"><section class="page cover"><h1>Mountain</h1></section>'
        + sheet.format(line * 6)
        + sheet.format(line * 30)
        + sheet.format("<p>short</p>")
        + sheet.format('<div style="width:400mm">wide</div>' + line * 4)
        + sheet.format("<p>the last one may be short</p>")
    )
    notes, pictures, data = made(tmp_path, body)
    assert data.startswith(b"%PDF") and len(re.findall(rb"/Type\s*/Page\b", data)) == 6
    assert notes[0] == "6 sheets" and pictures == 1
    said = "\n".join(notes[1:])
    assert re.search(r"sheet 3: \d+% too long", said) and re.search(
        r"sheet 4: only \d+% full", said
    )
    assert "sheet 5: something is wider" in said
    assert len(notes) == 4  # the cover, the full sheet and the last one are fine


@needs_browser
def test_a_document_can_show_the_repertoire(tmp_path: Path) -> None:
    image = '<section class="page cover"><img class="back" src="devflow/pictures/{}"><h1>A</h1>'
    notes, _, data = made(tmp_path, '<body class="doc">' + image.format("model-modern-studs.jpg"))
    assert notes == ["1 sheets"] and len(data) > 30_000
    assert _shipped("devflow/pictures/../app.js") is None


@needs_browser
def test_a_page_of_its_own_design_is_printed_as_it_is(tmp_path: Path) -> None:
    notes, pictures, data = made(tmp_path, "<h1>Report</h1>")
    assert data.startswith(b"%PDF") and pictures == 0
    assert notes[0].startswith("1 pages")


def test_a_document_brings_no_picture_maker() -> None:
    areas = ["game_design", "writing", "images"]
    assert without_pictures(areas, GDD) == ["game_design", "writing"]
    assert without_pictures(areas, GDD + " e una miniatura") == areas
    assert without_pictures(["images"], "una miniatura") == ["images"]
    read = parse({"kind": "make", "areas": areas}, GDD, source="x")
    assert read is not None and is_paper(read.areas)
    assert not is_paper(["game_design"]) and not is_paper(["writing", "programming"])


def test_what_an_earlier_version_wrote_is_not_the_users_choice(tmp_path: Path) -> None:
    file = tmp_path / "config.toml"
    file.write_text("[claude_cli]\ncompact_at_tokens = 150000\n[context]\nbudget_chars = 9000\n")
    settings = load_settings(tmp_path, env={})
    assert settings.claude_cli.compact_at_tokens == 100_000
    assert settings.context.budget_chars == 9000
    file.write_text("[claude_cli]\ncompact_at_tokens = 200000\n")
    assert load_settings(tmp_path, env={}).claude_cli.compact_at_tokens == 200_000
