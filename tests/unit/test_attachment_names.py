"""Attachment names, types and prompt lines (CHAT-010)."""

from __future__ import annotations

from pathlib import Path

from devflow.chat.attachments import folders, media_type_of, prompt_section, safe_filename
from devflow.domain.models import Attachment


def test_safe_filename_keeps_the_base_name_only() -> None:
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("C:\\Users\\me\\shot 1.png") == "shot 1.png"
    assert safe_filename("a;rm -rf $(x).txt") == "a_rm -rf _x_.txt"
    assert safe_filename("...") == "attachment" and safe_filename("") == "attachment"
    long = safe_filename("x" * 300 + ".png")
    assert len(long) <= 120 and long.endswith(".png")


def test_media_type_from_the_name_then_a_valid_declared_type() -> None:
    assert media_type_of("a.png") == "image/png"
    assert media_type_of("output.log", "text/plain") == "text/plain"
    assert media_type_of("blob", "image/webp") == "image/webp"
    assert media_type_of("blob", "not a type; x=1") == "application/octet-stream"


def _att(i: int) -> Attachment:
    return Attachment(
        id=f"att_{i}",
        conversation_id="conv_1",
        filename=f"f{i}.png",
        media_type="image/png",
        size_bytes=2048,
        sha256="0" * 64,
        stored_path=f"conv_1/att_{i}/f{i}.png",
        created_at="2026-12-21T00:00:00+00:00",
    )


def test_prompt_lists_each_file_with_its_absolute_path(tmp_path: Path) -> None:
    assert prompt_section([], tmp_path) is None
    text = prompt_section([_att(1), _att(2)], tmp_path)
    assert text is not None and text.startswith("# Attached files")
    assert f"- f1.png (image/png, 2 KB): {(tmp_path / 'conv_1/att_1/f1.png').resolve()}" in text
    assert "is the measure for it" in text  # a picture is a reference, a text is not
    words = _att(3).model_copy(update={"media_type": "text/plain"})
    assert "is the measure for it" not in (prompt_section([words], tmp_path) or "")
    assert folders([_att(1), _att(2)], tmp_path) == [
        (tmp_path / "conv_1/att_1").resolve(),
        (tmp_path / "conv_1/att_2").resolve(),
    ]
