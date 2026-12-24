"""Background execution of chat turns for the web server."""

from __future__ import annotations

import sys
import threading
import traceback
from collections.abc import Callable

from devflow.core.logging_setup import get_logger
from devflow.core.processes import keep_awake
from devflow.runtimes.base import AbandonedError, CancelToken

log = get_logger("web.runs")

# How long a run may take to react to a stop: Claude Code ends within 5 seconds, what it
# changed is recorded within 10. One that is still there then hangs in something.
STOP_SECONDS = 30.0


class RunManager:
    """Runs one worker thread per task and keeps its cancel token."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, tuple[threading.Thread, CancelToken]] = {}
        # Told about a run that ended with an error, so that the user hears about it.
        self.on_error: Callable[[str, Exception], None] | None = None
        # Told about a run that did not react to a stop and was given up.
        self.on_stuck: Callable[[str, str], None] | None = None

    def start(self, task_id: str, work: Callable[[CancelToken], object]) -> None:
        token = CancelToken()

        def target() -> None:
            keep_awake()
            try:
                work(token)
            except AbandonedError:
                log.warning("the run of task %s, given up before, came to its end", task_id)
            except Exception as exc:
                if token.abandoned:
                    log.warning("the run of task %s, given up before, failed: %r", task_id, exc)
                    return
                log.exception("background run for task %s failed", task_id)
                if self.on_error is not None:
                    try:
                        self.on_error(task_id, exc)
                    except Exception:
                        log.exception("could not report the failed run of task %s", task_id)
            finally:
                with self._lock:
                    if self._runs.get(task_id, (None, None))[1] is token:
                        del self._runs[task_id]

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
        thread, token = entry
        first = not token.cancelled
        token.cancel(reason)
        if first:
            log.info("stopping task %s: %s", task_id, reason)
            threading.Thread(
                target=self._see_it_stop,
                args=(task_id, thread, token),
                name=f"devflow-stop-{task_id}",
                daemon=True,
            ).start()
        return True

    def _see_it_stop(self, task_id: str, thread: threading.Thread, token: CancelToken) -> None:
        """A stop always works: a run that does not react is left behind."""
        thread.join(STOP_SECONDS)
        with self._lock:
            entry = self._runs.get(task_id)
            if entry is None or entry[1] is not token:
                return
            token.abandoned = True
            del self._runs[task_id]
        frame = sys._current_frames().get(thread.ident or 0)
        stack = traceback.extract_stack(frame) if frame else []
        log.error(
            "task %s did not react to the stop within %.0f s; it hangs here:\n%s",
            *(task_id, STOP_SECONDS, "".join(traceback.format_list(list(stack)))),
        )
        own = [f for f in stack if "devflow" in f.filename.replace("\\", "/").split("/")]
        where = " > ".join(f.name for f in own[-3:])
        if self.on_stuck is not None:
            try:
                self.on_stuck(task_id, where)
            except Exception:
                log.exception("could not end task %s, whose run was given up", task_id)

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
            token.cancel("DevFlow server is shutting down", closing=True)
        for thread, _ in entries:
            thread.join(timeout)
