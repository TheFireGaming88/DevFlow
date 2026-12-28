"""What DevFlow does with a request before the work starts.

It reads the request (area, language, English version), looks for published skills that
would help with it, and asks the user about the good ones while the task waits. Every
part may fail without stopping the task: the request then runs as it was written.
"""

from __future__ import annotations

import contextlib
import json
import os
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devflow.capabilities.apps import BY_SERVER, PROGRAMS, installed_programs
from devflow.capabilities.service import MCP
from devflow.config.settings import IntakeSettings, SkillSettings
from devflow.core.logging_setup import get_logger
from devflow.domain.enums import ActionCategory, ApprovalState, MessageRole
from devflow.domain.models import Approval, Task
from devflow.errors import DevFlowError, InvalidTransitionError
from devflow.inspection.service import profile_lines
from devflow.orchestrator import areas as areas_mod
from devflow.orchestrator import intake as intake_mod
from devflow.orchestrator.intake import Intake, recorded_intake
from devflow.orchestrator.limits import LimitWaits, UsageLimitError
from devflow.orchestrator.task_service import TaskService
from devflow.policy.approvals import ApprovalService
from devflow.policy.inline import Closed, InlineApprovals
from devflow.repertoire.styles import Styles
from devflow.runtimes.base import CancelToken, RunRequest, RunResult
from devflow.runtimes.registry import RuntimeRegistry
from devflow.skills import advisor
from devflow.skills.inspect import folder_name
from devflow.skills.models import InstalledSkill, SkillCandidate, SkillProposal
from devflow.skills.service import SearchResult, SkillService
from devflow.storage.db import Database
from devflow.storage.repositories import capabilities as capabilities_repo
from devflow.storage.repositories import conversations as conversations_repo
from devflow.storage.repositories import projects as projects_repo

log = get_logger("assistant")

SEARCH_EVENT = "skills.search"
FOUND_EVENT = "skills.found"
ADAPT_SECONDS = 300  # a long skill rewritten for Maya takes one to two minutes


@dataclass
class Offer:
    """How the user answered the proposals made for a task."""

    installed: list[InstalledSkill] = field(default_factory=list)
    declined: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)  # nobody answered; they stay proposed
    failed: list[str] = field(default_factory=list)


# Asking for the form in words takes one short request; a schema given to Claude Code brings
# its whole working instructions along and takes two (measured: 1,800 tokens against 5,500).
FORM = (
    "Answer with one JSON object and nothing else, without a code block. Its shape, as a JSON "
    "Schema: "
)
SHORT_REPLY_WORDS = 3  # "yes, go on": there is nothing in it to sort or translate


def _json_in(text: str) -> dict[str, Any] | None:
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


class Assistant:
    def __init__(
        self,
        db: Database,
        tasks: TaskService,
        approvals: ApprovalService,
        registry: RuntimeRegistry,
        skills: SkillService,
        *,
        intake: IntakeSettings,
        settings: SkillSettings,
        work: Path,
        limits: LimitWaits | None = None,
    ) -> None:
        self.db = db
        self.tasks = tasks
        self.approvals = approvals
        self.registry = registry
        self.skills = skills
        self.intake = intake
        self.settings = settings
        self.limits = limits or LimitWaits(db, tasks)
        self.work = work  # an empty folder: the small calls see no project
        self.styles = Styles(db.path.parent)
        self.limits.look = self.usage_now
        self.skills.ask = lambda text, schema, note: self.ask_model(
            text,
            schema=schema,
            note=note,
            cancel=None,
            model=settings.adapt_model,
            timeout_seconds=ADAPT_SECONDS,
        )[0]

    # --- the model ---------------------------------------------------------------------

    def ask_model(
        self,
        text: str,
        *,
        schema: dict[str, Any],
        note: str,
        cancel: CancelToken | None,
        model: str | None = None,
        timeout_seconds: int | None = None,
    ) -> tuple[Any, str]:
        """One short structured call without tools: (answer, which model gave it)."""
        result = self._small_call(
            text,
            f"{note}\n\n{FORM}{json.dumps(schema, separators=(',', ':'))}",
            cancel=cancel,
            model=model,
            timeout_seconds=timeout_seconds,
        )
        if result.error_type == "usage_limit":
            raise UsageLimitError(result.error or "", result.metrics.get("rate_limit"))
        answer = _json_in(result.text or "") if result.status == "succeeded" else None
        if answer is None:
            raise DevFlowError(result.error or f"no usable answer ({result.status})")
        return answer, ", ".join(result.effective_models) or "default"

    def usage_now(self) -> dict[str, Any] | None:
        """How full the plan's windows are now, from the smallest call there is."""
        try:
            result = self._small_call("ok?", "Reply with the single word ok.", cancel=None)
        except DevFlowError as exc:
            log.warning("could not ask for the plan's usage: %s", exc)
            return None
        limit: dict[str, Any] | None = result.metrics.get("rate_limit")
        if result.error_type == "usage_limit":
            return {**(limit or {}), "status": "rejected"}
        return limit

    def _small_call(
        self,
        text: str,
        system_prompt: str,
        *,
        cancel: CancelToken | None,
        model: str | None = None,
        timeout_seconds: int | None = None,
    ) -> RunResult:
        adapter = self.registry.get(self.intake.runtime)
        caps = adapter.capabilities()
        if not caps.structured_output or caps.result_retrieval != "inline":
            raise DevFlowError(f"runtime {self.intake.runtime} gives no structured answers")
        self.work.mkdir(parents=True, exist_ok=True)
        run = adapter.validate(
            RunRequest(
                prompt=text,
                cwd=self.work,
                model=model or self.intake.model,
                effort=self.intake.effort,
                system_prompt=system_prompt,
                timeout_seconds=timeout_seconds or self.intake.timeout_seconds,
                tools=[],
            )
        )
        # A token of its own: the adapter's billing guard cancels the token it is given, and
        # that must end this call, not the user's task, whose own run then says why.
        own, done = CancelToken(), threading.Event()

        def follow() -> None:
            while cancel is not None and not done.wait(0.2):
                if cancel.cancelled:
                    own.cancel(cancel.reason or "cancelled")
                    return

        watcher = threading.Thread(target=follow, name="devflow-helper", daemon=True)
        watcher.start()
        try:
            return adapter.execute(run, lambda _: None, own)
        finally:
            done.set()
            watcher.join(timeout=2)

    # --- reading -------------------------------------------------------------------------

    def recorded(self, task_id: str) -> Intake | None:
        with self.db.read() as conn:
            return recorded_intake(conn, task_id)

    def read(
        self, task: Task, *, areas: list[str] | None = None, cancel: CancelToken | None = None
    ) -> Intake:
        """Read the request once per task and record what was understood.

        ``areas``: the user's own choice, which wins over the reading."""
        known = self.recorded(task.id)
        if known is not None:
            return known
        found = self._short_reply(task)
        problem = ""
        if found is None and self.intake.enabled:
            try:
                answer, model = self._reading(task, cancel or CancelToken())
                found = intake_mod.parse(
                    answer, task.request_text, source=model, styles=self.styles.all()
                )
            except DevFlowError as exc:
                problem = str(exc)
                log.warning("could not read request of %s with a model: %s", task.id, exc)
        if found is None:
            found = intake_mod.fallback(task.request_text, self.styles.all())
        if areas:
            found = found.model_copy(update={"areas": [a.id for a in areas_mod.known(areas)]})
        found = found.model_copy(update={"programs": self._programs()})
        notices = self._notices(task, found)
        self.tasks.add_event(
            task.id,
            intake_mod.EVENT,
            {
                **found.model_dump(mode="json"),
                "notices": notices,
                **({"problem": problem} if problem else {}),
            },
        )
        return found

    def _reading(self, task: Task, cancel: CancelToken) -> tuple[Any, str]:
        """At the usage limit the reading waits like the work itself: without it the work
        would start without its guides and tools."""
        self.limits.finish_wait(task.id, cancel)
        while True:
            try:
                return self.ask_model(
                    self._prompt(task),
                    schema=intake_mod.schema(self.styles.all()),
                    note=intake_mod.NOTE,
                    cancel=cancel,
                )
            except UsageLimitError as exc:
                if self.limits.go_on(task.id, exc.limit, cancel) is not None:
                    raise

    def _short_reply(self, task: Task) -> Intake | None:
        """A few words that go on with the conversation, read like the request before."""
        if task.conversation_id is None or len(task.request_text.split()) > SHORT_REPLY_WORDS:
            return None
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT e.task_id FROM events e JOIN tasks t ON t.id = e.task_id"
                " WHERE t.conversation_id = ? AND t.id != ? AND e.kind = ?"
                " ORDER BY e.id DESC LIMIT 1",
                (task.conversation_id, task.id, intake_mod.EVENT),
            ).fetchone()
            before = recorded_intake(conn, row["task_id"]) if row else None
        if before is None:
            return None
        nothing: dict[str, Any] = {"english": "", "searches": [], "styles": [], "feedback": []}
        return before.model_copy(update={**nothing, "source": "before"})

    def _prompt(self, task: Task) -> str:
        profile = result = None
        earlier: list[str] = []
        with self.db.read() as conn:
            project = projects_repo.get(conn, task.project_id) if task.project_id else None
            if task.conversation_id:
                messages = conversations_repo.list_messages(conn, task.conversation_id)
                earlier = [
                    m.content
                    for m in messages
                    if m.role == MessageRole.USER and m.task_id != task.id
                ][-3:]
                answers = [m.content for m in messages if m.role == MessageRole.ASSISTANT]
                result = answers[-1] if answers else None
        if project is not None:
            lines = profile_lines(project.profile) if project.profile else []
            if project.instructions.strip():
                lines.append(f"The user's instructions: {project.instructions.strip()[:600]}")
            profile = "\n".join([f"Name: {project.name}", *lines[:12]])
            apps = [BY_SERVER[n].title for n in sorted(self._connected(task)) if n in BY_SERVER]
            if apps:
                profile += f"\nConnected applications: {', '.join(apps)}"
        return intake_mod.prompt(
            task.request_text,
            brief=task.brief,
            profile=profile,
            earlier=earlier,
            installed=[s.name for s in self.skills.installed(task.project_id, everywhere=False)],
            programs=self._programs(),
            styles=self.styles.all(),
            result=result,
        )

    def _programs(self) -> list[str]:
        """Roblox Studio and Maya, when this user has or connected them: what an empty
        project cannot tell."""
        with self.db.read() as conn:
            caps = capabilities_repo.list_all(conn)
        connected = {PROGRAMS[c.name] for c in caps if c.kind == MCP and c.name in PROGRAMS}
        return sorted(connected | installed_programs(os.environ))

    def _notices(self, task: Task, found: Intake) -> list[str]:
        if not found.builds:
            return []
        return areas_mod.notices(
            areas_mod.known(found.areas), self._connected(task), italian=found.language == "it"
        )

    def _connected(self, task: Task) -> set[str]:
        """The names of the MCP servers that are on in the task's project."""
        if not task.project_id:
            return set()
        with self.db.read() as conn:
            caps = capabilities_repo.list_all(conn, project_id=task.project_id)
        return {c.name for c in caps if c.kind == MCP and c.enabled}

    # --- skills --------------------------------------------------------------------------

    def ask_choice(
        self,
        task: Task,
        *,
        target: str,
        description: str,
        hint: dict[str, Any],
        wait: float,
        cancel: CancelToken | None = None,
        on_question: Callable[[Approval], None] | None = None,
    ) -> bool | None:
        """Yes or no from the user; None when nobody answered in time."""
        asker = InlineApprovals(self.approvals, task_id=task.id, wait=wait)

        def cancelled() -> bool:
            return cancel is not None and cancel.cancelled

        answer = asker.ask(
            ActionCategory.CHOICE,
            key="choice",
            target=target,
            description=description,
            consequences="",  # the category's own words
            remember_label=None,
            stop=threading.Event(),
            notify=lambda _: None,
            hint=hint,
            on_asked=on_question,
            until=cancelled,
        )
        if cancelled():
            return None
        return True if answer.allowed else False if answer.refused else None

    def suggest(
        self, task: Task, intake: Intake, *, cancel: CancelToken | None = None
    ) -> list[SkillProposal]:
        """Search for what the reading asked for and keep the few that really help."""
        if not intake.builds or not intake.searches:
            return []
        queries = advisor.queries(task.request_text, intake)
        self.tasks.add_event(task.id, SEARCH_EVENT, {"queries": queries})
        found = self._find(queries, cancel)
        if found is None:
            return []
        chosen: list[tuple[SkillCandidate, str, str]] = []
        problem = ""
        unwanted = self.skills.unwanted(task.project_id)
        usable = advisor.shortlist(
            [c for c in found.candidates if (c.repo, c.path) not in unwanted],
            advisor.adapts_to(task.request_text, intake),
        )
        if usable and not (cancel and cancel.cancelled):
            texts = [(c, self.skills.read_file(c)) for c in usable]
            limit = self.settings.max_proposals
            try:
                answer, _ = self.ask_model(
                    advisor.prompt(task.request_text, intake, texts),
                    schema=advisor.schema(limit),
                    note=advisor.NOTE,
                    cancel=cancel,
                )
                chosen = advisor.picks(answer, texts, limit)
            except DevFlowError as exc:
                problem = f"the candidates could not be compared: {exc}"
                log.warning("skill comparison for %s failed: %s", task.id, exc)
        proposals: list[SkillProposal] = []
        for candidate, reason, part in chosen:
            try:
                checked = self.skills.inspect(candidate)
            except DevFlowError as exc:
                found.notes.append(str(exc))
                continue
            if checked.dangerous:
                found.notes.append(f"{checked.ref} left out: {checked.flags[0].text}")
                continue
            proposals.append(
                self.skills.propose(
                    checked,
                    reason=reason,
                    part=part or None,
                    task_id=task.id,
                    project_id=task.project_id,
                )
            )
        self.tasks.add_event(
            task.id,
            FOUND_EVENT,
            {
                "found": len(found.candidates),
                "proposed": [p.candidate.name for p in proposals],
                "sources": found.sources,
                "notes": [*found.notes, *([problem] if problem else [])],
            },
        )
        return proposals

    def _find(self, queries: list[str], cancel: CancelToken | None) -> SearchResult | None:
        """Search on a thread of its own, so that a cancel need not wait for a slow source."""
        if cancel is None:
            return self.skills.find(queries, limit=2 * advisor.SHORTLIST)
        out: list[SearchResult] = []
        failed: list[Exception] = []
        done = threading.Event()

        def work() -> None:
            try:
                limit = 2 * advisor.SHORTLIST
                out.append(self.skills.find(queries, limit=limit, stop=lambda: cancel.cancelled))
            except Exception as exc:  # raised again below, on the task's own thread
                failed.append(exc)
            finally:
                done.set()

        threading.Thread(target=work, name="devflow-skill-search", daemon=True).start()
        while not done.wait(0.2):
            if cancel.cancelled:
                return None
        if failed:
            raise failed[0]
        return out[0]

    def offer(
        self,
        task: Task,
        proposals: list[SkillProposal],
        *,
        cancel: CancelToken | None = None,
        on_question: Callable[[Approval], None] | None = None,
    ) -> Offer:
        """Ask about all of them at once and wait; installs the ones the user accepts."""
        out = Offer()
        stop, done = threading.Event(), threading.Event()
        asker = InlineApprovals(
            self.approvals, task_id=task.id, wait=self.settings.wait_minutes * 60.0
        )

        def follow_cancel() -> None:
            while cancel is not None and not done.wait(0.3):
                if cancel.cancelled:
                    stop.set()
                    return

        def one(proposal: SkillProposal) -> None:
            c = proposal.candidate
            hint = {**c.as_dict(), "reason": proposal.reason, "part": proposal.part}
            hint.pop("files", None)
            try:
                answer = asker.ask(
                    ActionCategory.INSTALL_CAPABILITY,
                    key=f"skill:{proposal.id}",
                    target=f"skill {c.name}",
                    description=advisor.card(proposal),
                    consequences=(
                        "DevFlow keeps this exact version and gives it to Claude in "
                        + ("this project's tasks. " if task.project_id else "every task. ")
                        + "What it asks Claude to do still needs your approval like everything "
                        "else. You can switch it off or remove it in Skills."
                    ),
                    remember_label=None,
                    stop=stop,
                    notify=lambda _: None,
                    hint={"skill": hint, "proposal_id": proposal.id},
                    on_asked=on_question,
                )
            except Closed:
                out.open.append(c.name)
                return
            decided = self.skills.proposal(proposal.id).state != "proposed"
            if answer.allowed:
                try:
                    if decided:  # on the Skills page, which also answered this question
                        name = folder_name(c.name)
                        out.installed.append(self.skills.resolve(name, task.project_id))
                    else:
                        out.installed.append(self.skills.accept(proposal.id))
                except Exception as exc:  # the work goes on without the skill
                    log.warning("skill %s was not installed", c.ref, exc_info=True)
                    out.failed.append(f"{c.name}: {exc}")
            elif answer.refused:
                if not decided:
                    self.skills.decline(proposal.id)
                out.declined.append(c.name)
            else:
                out.open.append(c.name)

        watcher = threading.Thread(target=follow_cancel, name="devflow-offer", daemon=True)
        watcher.start()
        try:
            with ThreadPoolExecutor(max(1, len(proposals))) as pool:
                list(pool.map(one, proposals))
        finally:
            done.set()
            watcher.join(timeout=2)
        return out

    def decide(
        self, proposal_id: str, accept: bool, *, every_project: bool = False
    ) -> InstalledSkill | None:
        """An answer given outside the task, which may be waiting for the same one."""
        skill = None
        if accept:
            skill = self.skills.accept(proposal_id, every_project=every_project)
        else:
            self.skills.decline(proposal_id)
        for approval in self.approvals.list_approvals(state=ApprovalState.PENDING):
            if approval.resolution_hint.get("proposal_id") == proposal_id:
                with contextlib.suppress(InvalidTransitionError):
                    self.approvals.decide(approval.id, approve=accept, channel="skills")
        return skill


def offer_message(offer: Offer, *, italian: bool = False) -> str:
    """What happened with the proposals, for the conversation, in the request's language."""
    lines: list[str] = []
    if offer.installed:
        origin = "da" if italian else "from"
        names = ", ".join(f"{s.name} ({origin} {s.repo})" for s in offer.installed)
        start = "Installate per questo lavoro" if italian else "Installed for this work"
        lines.append(f"{start}: {names}.")
    if offer.failed:
        start = "Non è stato possibile installare " if italian else "Could not install "
        lines.append(start + "; ".join(offer.failed) + ".")
    if offer.open:
        start = "Ancora da decidere nella pagina Skill" if italian else "Still open in Skills"
        lines.append(f"{start}: {', '.join(offer.open)}.")
    return " ".join(lines)
