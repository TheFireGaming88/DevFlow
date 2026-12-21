"""Terminal rendering of runtime events and run summaries."""

from __future__ import annotations

import sys
from typing import Any, TextIO

from devflow.capabilities.needs import report_lines
from devflow.domain.enums import TaskState
from devflow.domain.models import Task
from devflow.orchestrator.collector import result_branch
from devflow.orchestrator.interpreter import brief_section, questions_message
from devflow.orchestrator.runner import InterpretSummary, RunSummary
from devflow.runtimes.base import EventKind, RuntimeEvent

# Exit codes for `devflow run` / `devflow task resume`.
EXIT_COMPLETED = 0
EXIT_FAILED = 1
EXIT_AWAITING_APPROVAL = 75
# Nothing to collect yet: try again later (EX_TEMPFAIL, like awaiting approval).
EXIT_NOT_READY = 75
# The task asked questions and waits for the user's answers.
EXIT_AWAITING_INPUT = 75
EXIT_CANCELLED = 130


def _tool_detail(data: dict[str, Any]) -> str:
    tool_input = data.get("input") or data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        return ""
    for key in ("command", "file_path", "path", "pattern", "url", "query", "description"):
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            first = value.splitlines()[0] if value.splitlines() else value
            return first[:160]
    return ""


class EventPrinter:
    def __init__(self, out: TextIO | None = None) -> None:
        self.out = out or sys.stdout
        self.streamed_text: list[str] = []

    def __call__(self, event: RuntimeEvent) -> None:
        d = event.data
        k = event.kind
        line: str | None = None
        if k == EventKind.STARTED:
            line = (
                f"[session {d.get('external_session_id')}] model {d.get('model')}, "
                f"Claude Code {d.get('claude_code_version')}, mode {d.get('permission_mode')}"
            )
        elif k == EventKind.TEXT:
            text = str(d.get("text", ""))
            self.streamed_text.append(text)
            line = text
        elif k == EventKind.TOOL_USE:
            if d.get("name") == "StructuredOutput":
                return
            line = f"  > {d.get('name')}: {_tool_detail(d)}"
        elif k == EventKind.TOOL_RESULT and d.get("is_error"):
            content = str(d.get("content") or "").strip().splitlines()
            line = f"  ! tool error: {content[0][:200] if content else ''}"
        elif k == EventKind.PERMISSION_DENIED:
            line = f"  ! blocked, needs approval: {d.get('tool_name')}: {_tool_detail(d)}"
        elif k == EventKind.API_RETRY:
            line = f"  ~ API retry (attempt {d.get('attempt')}): {d.get('error') or ''}"
        elif k == EventKind.RATE_LIMIT and d.get("status") not in (None, "allowed"):
            line = f"  ! usage limit status: {d.get('status')}"
        elif k == EventKind.WARNING:
            line = f"  warning: {d.get('message') or d.get('code')}"
        elif k == EventKind.ERROR:
            line = f"  error: {d.get('message') or d.get('error')}"
        elif k == EventKind.DISPATCHED:
            line = f"dispatched to cloud session {d.get('external_session_id')}: {d.get('url')}"
        if line is not None:
            print(line, file=self.out, flush=True)


def print_summary(
    summary: RunSummary, printer: EventPrinter | None, out: TextIO | None = None
) -> int:
    out = out or sys.stdout
    result = summary.result
    task = summary.task
    response = (result.structured_output or {}).get("response") or result.text or ""
    streamed = "\n\n".join(printer.streamed_text).strip() if printer else ""
    if response and response.strip() != streamed:
        print("\n--- response ---", file=out)
        print(response.strip(), file=out)
    print("\n--- result ---", file=out)
    print(f"task      {task.id}  {task.state.value}", file=out)
    print(f"runtime   {result.runtime}  ({result.status})", file=out)
    if result.external_session_id:
        print(f"session   {result.external_session_id}", file=out)
    if result.external_url:
        print(f"url       {result.external_url}", file=out)
    if result.requested_model or result.effective_models:
        print(
            f"model     requested {result.requested_model or 'default'}, "
            f"reported {', '.join(result.effective_models) or 'unknown'}",
            file=out,
        )
    if result.requested_effort:
        print(f"effort    requested {result.requested_effort} (not reported by runtime)", file=out)
    for warning in result.warnings:
        print(f"warning   {warning}", file=out)
    if summary.outcome:
        v = summary.outcome.validation
        print(f"validation {v.status.value}", file=out)
        for item in v.checks_failed:
            print(f"  failed: {item}", file=out)
        for item in v.unverified:
            print(f"  unverified: {item}", file=out)
    if result.error:
        print(f"error     {result.error}", file=out)
    for approval in summary.approvals:
        print(f"approval  {approval.id}: {approval.description}", file=out)
    if summary.approvals:
        print(
            "decide with `devflow approvals approve|deny <id>`, then "
            f"`devflow task resume {task.id}`",
            file=out,
        )
    if result.status == "dispatched":
        print(
            f"once the cloud session has pushed {result_branch(task.id)}, collect its "
            f"result with `devflow task collect {task.id}`",
            file=out,
        )
    if task.state == TaskState.COMPLETED or result.status == "dispatched":
        return EXIT_COMPLETED
    if task.state == TaskState.AWAITING_APPROVAL:
        return EXIT_AWAITING_APPROVAL
    if task.state == TaskState.CANCELLED:
        return EXIT_CANCELLED
    return EXIT_FAILED


def report_interpretation(interpreted: InterpretSummary, out: TextIO | None = None) -> bool:
    """Print what interpretation produced. Returns True when it asked blocking questions."""
    out = out or sys.stdout
    task: Task = interpreted.task
    brief = interpreted.brief
    for warning in interpreted.warnings:
        print(f"note: {warning}", file=out)
    if task.state == TaskState.CANCELLED:
        print(f"task {task.id} cancelled during interpretation", file=out)
        return False
    if brief is None:
        print("no usable brief; the request runs as written", file=out)
        return False
    if brief.blocking_questions:
        print(questions_message(brief), file=out)
        return True
    print(brief_section(brief), file=out)
    needs = report_lines(brief.capability_needs)
    if needs:
        print("", *needs, sep="\n", file=out)
    return False
