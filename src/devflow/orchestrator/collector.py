"""Collect the result of a dispatched cloud run from the branch it pushed.

A Claude Code cloud session started through a routine has no supported API for
reading its output. What DevFlow can rely on is the repository: the fire text asks
the session to commit its work to ``claude/devflow-<task id>`` and to include a
structured outcome file. Collection fetches that branch with the user's own git
setup, reads the commits and the diff against the remote's default branch, and
records a TaskOutcome.

What DevFlow verifies itself (the branch exists, its commits, the files it changes)
is kept apart from what the cloud session claims in the outcome file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from devflow.core.clock import utcnow_iso
from devflow.core.redaction import redact, redact_text
from devflow.domain.enums import ValidationStatus
from devflow.domain.models import TaskOutcome, ValidationRecord
from devflow.errors import GitError, ValidationError
from devflow.orchestrator.outcome_schema import (
    OUTCOME_SCHEMA,
    check_outcome_shape,
    claimed_checks,
    proposed_lessons,
    str_list,
)
from devflow.vcs.git import Commit, FileChange, GitRepo, RefNotFoundError

RESULT_BRANCH_PREFIX = "claude/devflow-"
OUTCOME_DIR = ".devflow/outcomes"
MAX_OUTCOME_BYTES = 256 * 1024
MAX_COMMITS = 200
MAX_LISTED = 20


def result_branch(task_id: str) -> str:
    return f"{RESULT_BRANCH_PREFIX}{task_id}"


def outcome_path(task_id: str) -> str:
    return f"{OUTCOME_DIR}/{task_id}.json"


def delivery_instructions(task_id: str) -> str:
    """Appended to the fire text so the cloud session leaves a collectable result."""
    schema = json.dumps(OUTCOME_SCHEMA, separators=(",", ":"))
    return (
        "# Delivery (DevFlow)\n\n"
        f"Commit your work to a new branch named `{result_branch(task_id)}`, created from "
        "the repository's default branch, and push it. In the same branch, commit a JSON "
        f"file at `{outcome_path(task_id)}` that matches this JSON Schema: {schema}\n"
        "List in `checks` only commands you actually ran, with their real result. Never "
        "put secrets in commits or in that file."
    )


@dataclass
class BranchResult:
    remote: str
    branch: str
    base_branch: str
    head_sha: str
    base_sha: str
    commit_count: int
    commits: list[Commit]
    files: list[FileChange]
    shortstat: str
    outcome: dict[str, Any] | None = None
    outcome_problems: list[str] = field(default_factory=list)


def fetch_branch_result(
    repo: GitRepo, task_id: str, *, remote: str = "origin", base_branch: str | None = None
) -> BranchResult | None:
    """Fetch and read the task's result branch; None if the remote does not have it yet."""
    base = base_branch or repo.remote_default_branch(remote)
    branch = result_branch(task_id)
    try:
        refs = repo.fetch_branches(remote, [branch, base])
    except RefNotFoundError:
        # Tell a missing result branch apart from a wrong base branch name.
        try:
            repo.fetch_branches(remote, [base])
        except RefNotFoundError as exc:
            raise ValidationError(f"remote {remote} has no branch {base!r}") from exc
        return None
    head = repo.resolve(refs[branch])
    base_tip = repo.resolve(refs[base])
    if head is None or base_tip is None:
        raise GitError(f"fetched {branch} and {base} but could not resolve them")
    merge_base = repo.merge_base(base_tip, head)
    if merge_base is None:
        raise GitError(f"{branch} shares no history with {base}")
    result = BranchResult(
        remote=remote,
        branch=branch,
        base_branch=base,
        head_sha=head,
        base_sha=merge_base,
        commit_count=repo.count_commits(merge_base, head),
        commits=repo.commits(merge_base, head, limit=MAX_COMMITS),
        files=repo.changed_files(merge_base, head),
        shortstat=repo.shortstat(merge_base, head),
    )
    try:
        raw = repo.read_file(head, outcome_path(task_id), max_bytes=MAX_OUTCOME_BYTES)
    except GitError as exc:
        result.outcome_problems.append(str(exc))
        return result
    if raw is not None:
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            result.outcome_problems.append(f"not valid JSON ({exc.__class__.__name__})")
        else:
            if isinstance(data, dict):
                result.outcome = data
                result.outcome_problems.extend(check_outcome_shape(data))
            else:
                result.outcome_problems.append("not a JSON object")
    return result


def build_branch_outcome(
    task_id: str,
    found: BranchResult,
    *,
    runtime: str,
    declared_model: str | None = None,
    declared_effort: str | None = None,
    session_url: str | None = None,
) -> TaskOutcome:
    path = outcome_path(task_id)
    passed = [
        f"result branch {found.branch} found on {found.remote} at {found.head_sha[:12]}",
    ]
    failed: list[str] = []
    unverified: list[str] = []
    if found.commit_count:
        passed.append(
            f"{found.commit_count} commit(s) on top of {found.base_branch}"
            + (f": {found.shortstat}" if found.shortstat else "")
        )
    else:
        failed.append(f"the branch has no commits beyond {found.base_branch}")
    data = found.outcome or {}
    if found.outcome is None and not found.outcome_problems:
        unverified.append(f"no outcome file at {path}; summary taken from commit messages")
    elif found.outcome_problems:
        failed.append(f"outcome file {path}: " + "; ".join(found.outcome_problems))
    else:
        passed.append("outcome file matches the DevFlow schema")

    changed = [c.path for c in found.files if c.path != path]
    claimed = str_list(data.get("changed_files"))
    not_in_diff = [f for f in claimed if f not in changed]
    if not_in_diff:
        failed.append(
            "outcome lists files the branch does not change: " + ", ".join(not_in_diff[:10])
        )
    claimed_failed, claimed_passed = claimed_checks(data)
    failed += claimed_failed
    unverified += claimed_passed
    for label, value in (("model", declared_model), ("effort", declared_effort)):
        if value:
            unverified.append(
                f"{label} {value} (declared in the routine profile; the cloud session does "
                "not report it to DevFlow)"
            )

    if failed:
        status = ValidationStatus.FAILED
    elif unverified:
        status = ValidationStatus.PARTIAL
    else:
        status = ValidationStatus.PASSED
    summary = data.get("summary") if isinstance(data.get("summary"), str) else None
    if not summary:
        subjects = [c.subject for c in reversed(found.commits)]
        summary = "; ".join(subjects)[:500] or "(no commits)"
    metrics: dict[str, Any] = {
        "runtime": runtime,
        "source": "git",
        "remote": found.remote,
        "branch": found.branch,
        "base_branch": found.base_branch,
        "head_sha": found.head_sha,
        "base_sha": found.base_sha,
        "commit_count": found.commit_count,
        "shortstat": found.shortstat,
        "commits": [f"{c.sha[:12]} {c.subject}" for c in found.commits[:MAX_LISTED]],
        "session_url": session_url,
        "lessons": proposed_lessons(data),
    }
    return TaskOutcome(
        task_id=task_id,
        summary=redact_text(summary),
        validation=ValidationRecord(
            status=status, checks_passed=passed, checks_failed=failed, unverified=unverified
        ),
        changed_files=changed,
        decisions=str_list(data.get("decisions")),
        open_issues=str_list(data.get("open_issues")),
        metrics=redact(metrics),
        created_at=utcnow_iso(),
    )


def response_text(found: BranchResult) -> str:
    """The reply shown to the user: the session's own answer, else the git facts."""
    data = found.outcome or {}
    response = data.get("response")
    if isinstance(response, str) and response.strip():
        text = response.strip()
    else:
        lines = [f"The cloud session pushed {found.branch} ({found.commit_count} commit(s))."]
        lines += [f"- {c.sha[:12]} {c.subject}" for c in found.commits[:MAX_LISTED]]
        files = [c for c in found.files if c.path != outcome_path_from(found)]
        if files:
            lines.append("Changed files:")
            lines += [f"- {c.status} {c.path}" for c in files[:MAX_LISTED]]
            if len(files) > MAX_LISTED:
                lines.append(f"- ... and {len(files) - MAX_LISTED} more")
        text = "\n".join(lines)
    return redact_text(text)


def outcome_path_from(found: BranchResult) -> str:
    return outcome_path(found.branch.removeprefix(RESULT_BRANCH_PREFIX))
