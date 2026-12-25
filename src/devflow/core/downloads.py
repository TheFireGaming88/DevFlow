"""A server that says it is busy for a moment is asked again.

Only for reading: nothing is sent twice. Every other answer is final, and without a
connection nothing is waited for.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

WAITS = (1.0, 3.0)
BUSY = (500, 502, 503, 504)


def open_url(
    opener: Callable[..., Any], request: str | urllib.request.Request, time_limit: float
) -> Any:
    for wait in WAITS:
        try:
            return opener(request, timeout=time_limit)
        except urllib.error.HTTPError as exc:
            if exc.code not in BUSY:
                raise
            exc.close()
        time.sleep(wait)
    return opener(request, timeout=time_limit)
