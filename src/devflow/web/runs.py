"""Background execution of chat turns for the web server."""

from __future__ import annotations

import threading
from collections.abc import Callable

from devflow.core.logging_setup import get_logger
from devflow.runtimes.base import CancelToken

log = get_logger("web.runs")


class RunManager:
    """Runs one worker thread per task and keeps its cancel token."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, tuple[threading.Thread, CancelToken]] = {}
        # Told about a run that ended with an error, so that the user hears about it.
        self.on_error: Callable[[str, Exception], None] | None = None

    def start(self, task_id: str, work: Callable[[CancelToken], object]) -> None:
        token = CancelToken()

        def target() -> None:
            try:
                work(token)
            except Exception as exc:
                log.exception("background run for task %s failed", task_id)
                if self.on_error is not None:
                    try:
                        self.on_error(task_id, exc)
                    except Exception:
                        log.exception("could not report the failed run of task %s", task_id)
            finally:
                with self._lock:
                    self._runs.pop(task_id, None)

        thread = threading.Thread(target=target, name=f"devflow-run-{task_id}", daemon=True)
        with self._lock:
            if task_id in self._runs:
                raise RuntimeError(f"task {task_id} is already running")
            self._runs[task_id] = (thread, token)
        thread.start()

    def cancel(self, task_id: str, reason: str = "cancelled by user") -> bool:
        with self._lock:
            entry = self._runs.get(task_id)
        if entry is None:
            return False
        entry[1].cancel(reason)
        return True

    def token(self, task_id: str) -> CancelToken | None:
        with self._lock:
            entry = self._runs.get(task_id)
        return entry[1] if entry else None

    def active(self) -> list[str]:
        with self._lock:
            return list(self._runs)

    def wait(self, task_id: str, timeout: float | None = None) -> None:
        with self._lock:
            entry = self._runs.get(task_id)
        if entry is not None:
            entry[0].join(timeout)

    def shutdown(self, timeout: float = 20.0) -> None:
        with self._lock:
            entries = list(self._runs.values())
        for _, token in entries:
            token.cancel("DevFlow server is shutting down")
        for thread, _ in entries:
            thread.join(timeout)
