"""Helpers for SQLite FTS5 keyword search."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"[\w]+", re.UNICODE)
_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "from",
        "has",
        "have",
        "i",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "will",
        "with",
        "you",
        "your",
        "me",
        "my",
        "we",
        "our",
        "can",
        "could",
        "should",
        "would",
        "please",
        "il",
        "lo",
        "la",
        "le",
        "gli",
        "i",
        "un",
        "una",
        "e",
        "di",
        "da",
        "in",
        "con",
        "su",
        "per",
        "tra",
        "fra",
        "che",
        "non",
    ]
)


def match_query(text: str, *, max_terms: int = 12) -> str | None:
    """Build a safe FTS5 MATCH expression (OR of quoted terms) from free text.

    User text is never passed to MATCH directly, so FTS syntax characters in a
    request cannot cause errors or change the query.
    """
    terms: list[str] = []
    for token in _TOKEN.findall(text.lower()):
        if len(token) < 3 or token in _STOPWORDS or token in terms:
            continue
        terms.append(token)
        if len(terms) >= max_terms:
            break
    if not terms:
        return None
    return " OR ".join(f'"{t}"' for t in terms)
