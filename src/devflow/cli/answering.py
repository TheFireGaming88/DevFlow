"""Answer a waiting run's questions on the terminal that started it."""

from __future__ import annotations

import queue
import sys
import threading

from devflow.app_context import AppContext
from devflow.domain.models import Approval
from devflow.errors import DevFlowError
from devflow.policy.approvals import ApprovalService


def answer_here(ctx: AppContext) -> None:
    """Let runs wait for answers, if someone sits at this terminal."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        ctx.runner.inline_approvals = True
        ctx.runner.on_question = TerminalAnswers(ctx.approvals)


class TerminalAnswers:
    """Asks one question after another on its own thread; the run goes on meanwhile."""

    def __init__(self, approvals: ApprovalService) -> None:
        self.approvals = approvals
        self.questions: queue.Queue[Approval] = queue.Queue()
        self.thread: threading.Thread | None = None

    def __call__(self, approval: Approval) -> None:
        self.questions.put(approval)
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, name="devflow-ask", daemon=True)
            self.thread.start()

    def _loop(self) -> None:
        while True:
            self.ask(self.questions.get())

    def ask(self, approval: Approval) -> None:
        for_task = approval.resolution_hint.get("remember_label")
        print(f"\n=== approval needed: {approval.target}\n{approval.description}\n")
        print(approval.consequences)
        choices = "[y] allow once  " + (f"[a] {for_task}  " if for_task else "") + "[n] refuse"
        while True:
            try:
                answer = input(f"{choices}: ").strip().lower()
            except EOFError:
                print(f"decide with: devflow approvals approve|deny {approval.id}")
                return
            if answer in ("y", "yes", "n", "no") or (for_task and answer == "a"):
                break
        try:
            self.approvals.decide(
                approval.id, approve=answer[0] != "n", for_task=answer == "a", channel="cli"
            )
        except DevFlowError as exc:
            print(f"not recorded: {exc}")
