"""What DevFlow knows about a published skill and about an installed one (spec 5.7)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from devflow.domain.models import Record


class SkillFile(Record):
    path: str  # relative to the skill's folder
    sha: str  # git's blob id, which DevFlow checks after downloading
    executable: bool = False


class Flag(Record):
    """Something in a skill the user should know before installing it.

    ``danger``: DevFlow never proposes such a skill and installs it only when told that
    the risk is accepted. ``run``: it brings something that can run. ``info``: the rest.
    """

    level: Literal["danger", "run", "info"]
    text: str


class SkillCandidate(Record):
    repo: str  # owner/name on GitHub
    path: str  # the skill's folder in the repository ("" for its root)
    name: str
    description: str = ""
    commit: str
    files: list[SkillFile] = Field(default_factory=list)
    license: str | None = None
    stars: int | None = None
    installs: int | None = None  # as counted by skills.sh
    pushed_at: str | None = None
    archived: bool = False
    copies: list[str] = Field(default_factory=list)  # other repositories with the same text
    flags: list[Flag] = Field(default_factory=list)
    changes: list[str] = Field(default_factory=list)  # what DevFlow alters when installing
    automatic: bool = True  # whether Claude may pick it up by itself
    made_for: str | None = None  # another program than the user's: "Blender"
    adapt_to: str | None = None  # "Maya": DevFlow installs an adapted copy
    score: float = 0.0

    @property
    def ref(self) -> str:
        """Names exactly one folder; "." is a skill in the repository's own root."""
        return f"{self.repo}@{self.path or '.'}"

    @property
    def url(self) -> str:
        folder = f"{self.path}/" if self.path else ""
        return f"https://github.com/{self.repo}/blob/{self.commit}/{folder}SKILL.md"

    @property
    def dangerous(self) -> bool:
        return any(f.level == "danger" for f in self.flags)

    def as_dict(self) -> dict[str, Any]:
        return {**self.model_dump(mode="json"), "ref": self.ref, "url": self.url}


class SkillVersion(Record):
    version: int
    commit: str
    files: list[SkillFile]
    flags: list[Flag]
    changes: list[str]
    fingerprint: str  # of the installed folder, so that a later edit is noticed
    installed_at: str


class InstalledSkill(Record):
    id: str
    project_id: str | None  # None: every project
    name: str
    repo: str
    path: str
    description: str = ""
    license: str | None = None
    enabled: bool = True
    version: int
    reason: str | None = None  # why it was proposed
    latest_commit: str | None = None  # the newest one seen that changes this skill
    checked_at: str | None = None
    uses: int = 0
    last_used_at: str | None = None
    created_at: str
    updated_at: str
    versions: list[SkillVersion] = Field(default_factory=list)

    @property
    def current(self) -> SkillVersion:
        return next(v for v in self.versions if v.version == self.version)

    @property
    def update_available(self) -> bool:
        return self.latest_commit is not None and self.latest_commit != self.current.commit

    @property
    def adapted(self) -> bool:
        """Whether DevFlow changed it from Blender to Maya, or added how to read it there."""
        return any(c.startswith("made for Blender") for c in self.current.changes)

    @property
    def url(self) -> str:
        folder = f"{self.path}/" if self.path else ""
        return f"https://github.com/{self.repo}/blob/{self.current.commit}/{folder}SKILL.md"

    def as_dict(self) -> dict[str, Any]:
        return {
            **self.model_dump(mode="json"),
            "url": self.url,
            "update_available": self.update_available,
            "adapted": self.adapted,
            "current": self.current.model_dump(mode="json"),
        }


class SkillProposal(Record):
    id: str
    task_id: str | None
    project_id: str | None
    candidate: SkillCandidate
    reason: str
    part: str | None = None  # the part of the task it is for
    state: Literal["proposed", "installed", "declined"] = "proposed"
    created_at: str
    decided_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {**self.model_dump(mode="json"), "candidate": self.candidate.as_dict()}
