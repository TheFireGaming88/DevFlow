"""How every run answers and writes code, from the first message on.

The texts are two published skills, unchanged and at a fixed version, so that they apply
without a download and without asking the model to load them:

- caveman ultra: github.com/JuliusBrussee/caveman, skills/ultracave at c5fea1e (Apache-2.0)
- ponytail full: github.com/DietrichGebert/ponytail, skills/ponytail at c018488 (MIT)
"""

from __future__ import annotations

from collections.abc import Iterable
from importlib import resources

FILES = {"caveman": "caveman-ultra.md", "ponytail": "ponytail-full.md"}
NOTE = (
    "The user has these working styles on in every chat: {names}. They are active now, so do "
    "not load, announce or explain them. DevFlow's rules and the user's request come first: "
    "write in the user's language, fill in every field of the result you are asked for, and say "
    "plainly what failed or was not checked. If the user turned a style off in this "
    "conversation, leave it off."
)
LEVELS = {"caveman": "caveman (level ultra)", "ponytail": "ponytail (level full)"}


def guidance(names: Iterable[str]) -> list[str]:
    """What to add to the instructions of a run; nothing when no style is on."""
    chosen = list(dict.fromkeys(names))
    if not chosen:
        return []
    return [NOTE.format(names=", ".join(LEVELS[n] for n in chosen)), *(_text(n) for n in chosen)]


def _text(name: str) -> str:
    text = resources.files(__name__).joinpath(FILES[name]).read_text(encoding="utf-8")
    return text.split("---\n", 2)[2].strip()  # without the front matter
