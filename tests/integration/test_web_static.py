"""The web UI's scripts: served, in order, and never parsing message text as HTML."""

from __future__ import annotations

from devflow.web.app import STATIC_DIR
from tests.integration.test_web import client_factory  # noqa: F401

UNSAFE = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(")


def test_markdown_renderer_is_served_before_the_app(
    client_factory,  # type: ignore[no-untyped-def]  # noqa: F811
) -> None:
    client, _, _ = client_factory("")
    page = client.get("/").text
    assert page.index("/static/markdown.js") < page.index("/static/app.js")
    assert client.get("/static/markdown.js").status_code == 200


def test_scripts_build_dom_nodes_only() -> None:
    for name in ("markdown.js", "app.js"):
        source = (STATIC_DIR / name).read_text(encoding="utf-8")
        assert not [u for u in UNSAFE if u in source], name
    # Links are made only for http(s) URLs.
    assert "https?:\\/\\/" in (STATIC_DIR / "markdown.js").read_text(encoding="utf-8")
