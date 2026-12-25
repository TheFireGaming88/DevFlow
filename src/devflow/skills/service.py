"""Find, install and manage published skills (SKL-001, SKL-004 to SKL-008).

Installed skills live in ``<home>/skills``, not in the user's project: each run gets a
copy of the enabled ones in a folder of its own, passed with ``--add-dir``
(https://code.claude.com/docs/en/skills, "Load skills from a directory outside the
project"). So switching one off, updating it or going back to an earlier version
changes nothing in the project, and a run cannot alter the stored copy.
"""

from __future__ import annotations

import difflib
import math
import re
import shutil
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from devflow.capabilities.skills import fingerprint
from devflow.core.clock import utcnow_iso
from devflow.core.ids import new_id
from devflow.core.logging_setup import get_logger
from devflow.domain.models import Task
from devflow.errors import DevFlowError, InvalidTransitionError, NotFoundError, ValidationError
from devflow.skills import adapt, inspect
from devflow.skills.models import (
    Flag,
    InstalledSkill,
    SkillCandidate,
    SkillFile,
    SkillProposal,
    SkillVersion,
)
from devflow.skills.sources import (
    SKILL_FILE,
    Catalog,
    Hit,
    RepoInfo,
    RepoTree,
    SourceError,
    check_repo,
)
from devflow.storage.db import Database
from devflow.storage.repositories import events as events_repo
from devflow.storage.repositories import projects as projects_repo
from devflow.storage.repositories import skills as skills_repo

log = get_logger("skills")

MAX_QUERIES = 6  # GitHub answers ten searches a minute to somebody without an account
MAX_REPOS = 12
MAX_PER_REPO = 5
MAX_READ = 48
KEEP_VERSIONS = 5
ORIGINAL = "_original"  # beside an adapted skill: what was published. No skill has such a name.
MAX_DIFF = 200_000  # characters of an update shown to the user
GUIDES = Path(__file__).parents[1] / "guides"  # DevFlow's own, one folder for each
RUN_FOLDER = "devflow-skills"  # Claude Code uses it as a prefix when two names clash
# The makers of the products DevFlow connects to, and of the skill format.
MAKERS = ("anthropics", "roblox", "autodesk")
ALWAYS = ("anthropics/skills",)
_TOKEN = re.compile(r"[a-z0-9]+")
_COMMON = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "build",
        "by",
        "can",
        "create",
        "do",
        "for",
        "from",
        "game",
        "how",
        "i",
        "in",
        "into",
        "is",
        "it",
        "make",
        "my",
        "of",
        "on",
        "or",
        "skill",
        "skills",
        "that",
        "the",
        "this",
        "to",
        "use",
        "used",
        "using",
        "want",
        "when",
        "with",
        "write",
        "you",
        "your",
    ]
)

Progress = Callable[[str], None]


@dataclass
class SearchResult:
    queries: list[str]
    candidates: list[SkillCandidate] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # sources that did not answer
    sources: list[str] = field(default_factory=list)


@dataclass
class RunSkills:
    """What one run gets: the folder to add, and what to tell the model."""

    folder: Path | None = None
    names: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class UpdatePreview:
    skill: InstalledSkill
    candidate: SkillCandidate
    diff: str


class SkillService:
    def __init__(self, db: Database, home: Path, catalog: Catalog | None = None) -> None:
        self.db = db
        self.root = home / "skills"
        self.runs = home / "skill-runs"
        self.catalog = catalog or Catalog(home / "cache" / "skills")
        # One short call to a model, set by the one who has it. Without it a skill for
        # Blender keeps its own words, behind a note for Maya.
        self.ask: adapt.Ask | None = None

    # --- finding -------------------------------------------------------------------

    def find(
        self,
        queries: list[str],
        *,
        limit: int = 12,
        progress: Progress | None = None,
        stop: Callable[[], bool] = lambda: False,
    ) -> SearchResult:
        """Search the public sources and read what they point at. Installs nothing.

        ``stop`` is asked between requests; the result is then incomplete."""
        tell = progress or (lambda _: None)
        wanted = list(dict.fromkeys(q.strip() for q in queries if q.strip()))[:MAX_QUERIES]
        if not wanted:
            raise ValidationError("say what the skill should help with")
        result = SearchResult(wanted)
        tell("searching skills.sh and GitHub")
        hits, infos = self._search(wanted, result, stop)
        repos = _rank_repos(hits, infos)
        if not repos or stop():
            return result
        missing = [r for r in repos if r.lower() not in infos]
        try:
            infos |= self.catalog.describe(missing)
        except SourceError as exc:
            result.notes.append(f"stars and licenses are missing: {exc}")
        repos = [*repos, *(r for r in ALWAYS if r not in repos)]
        tell(f"reading {len(repos)} repositories")
        with ThreadPoolExecutor(6) as pool:
            trees = list(pool.map(lambda r: self._tree(r, result), repos))
            chosen = _choose(wanted, hits, [t for t in trees if t is not None])
            read = pool.map(lambda c: self._read(c[0], c[1], infos.get(c[0].repo.lower())), chosen)
            found = [c for c in read if c is not None]
        installs = {(h.repo.lower(), inspect.folder_name(h.skill or "")): h.installs for h in hits}
        for candidate in found:
            names = {inspect.folder_name(candidate.name), _last(candidate.path)}
            known = [installs.get((candidate.repo.lower(), n)) for n in names]
            candidate.installs = max((k for k in known if k is not None), default=None)
        found = _without_copies(found)
        result.candidates = _best(found, _score(found, wanted), limit)
        self.catalog.prune()
        return result

    def _search(
        self, queries: list[str], result: SearchResult, stop: Callable[[], bool]
    ) -> tuple[list[Hit], dict[str, RepoInfo]]:
        hits: list[Hit] = []
        infos: dict[str, RepoInfo] = {}
        if self.catalog.directory_ready:
            result.sources.append("skills.sh")
        elif self.catalog.directory:
            result.notes.append(
                "skills.sh was not searched: it needs Node.js (https://nodejs.org) on this machine"
            )
        result.sources.append("GitHub")
        with ThreadPoolExecutor(4) as pool:
            # npm unpacks the command on its first use, which must not happen twice at once.
            listed = pool.submit(
                lambda: [self._directory(q, result) for q in queries if not stop()]
            )
            searched = list(pool.map(lambda q: self._github(q, result), queries))
            for some in listed.result():
                hits += some
        for some, described in searched:
            hits += some
            infos |= {i.repo.lower(): i for i in described}
        return hits, infos

    def _directory(self, query: str, result: SearchResult) -> list[Hit]:
        try:
            return self.catalog.search_directory(query)[:20]
        except SourceError as exc:
            _once(result.notes, f"skills.sh: {exc}")
            return []

    def _github(self, query: str, result: SearchResult) -> tuple[list[Hit], list[RepoInfo]]:
        try:
            return self.catalog.search_github(query)
        except SourceError as exc:
            _once(result.notes, f"GitHub search: {exc}")
            return [], []

    def _tree(self, repo: str, result: SearchResult) -> RepoTree | None:
        try:
            return self.catalog.tree(repo)
        except (SourceError, ValidationError) as exc:
            _once(result.notes, f"{repo} could not be read: {exc}")
            return None

    def _read(self, tree: RepoTree, folder: str, info: RepoInfo | None) -> SkillCandidate | None:
        main = f"{folder}/{SKILL_FILE}" if folder else SKILL_FILE
        file = next(f for f in tree.files if f.path == main)
        try:
            text = self.catalog.blob(tree.repo, tree.commit, main, file.sha).decode("utf-8")
        except (SourceError, UnicodeDecodeError):
            return None
        meta, body, _ = inspect.parse(text)
        description = inspect.describe(meta, body)
        if not description:
            return None
        files = inspect.members(folder, tree.files, tree.skill_folders())
        license_ = meta.get("license")
        return SkillCandidate(
            repo=info.repo if info else tree.repo,
            path=folder,
            name=str(meta.get("name") or _last(folder) or tree.repo.split("/")[1])[:100],
            description=description,
            commit=tree.commit,
            files=files,
            license=(info.license if info else None)
            or (str(license_)[:80] if isinstance(license_, str) else None),
            stars=info.stars if info else None,
            pushed_at=info.pushed_at if info else None,
            archived=bool(info and info.archived),
            flags=inspect.flags(meta, files, {SKILL_FILE: text}),
            changes=inspect.prepare(text, inspect.folder_name(str(meta.get("name") or "x")))[1],
            automatic=meta.get("disable-model-invocation") is not True,
            made_for=adapt.made_for(str(meta.get("name") or ""), folder, text),
        )

    def look_up(self, ref: str, *, fresh: bool = False) -> SkillCandidate:
        """``owner/repo`` or ``owner/repo@skill`` (a folder or a name), read in full."""
        name, _, wanted = ref.strip().partition("@")
        repo = check_repo(name)
        tree = self.catalog.tree(repo, fresh=fresh)
        folders = tree.skill_folders()
        if not folders:
            raise NotFoundError(f"{repo} holds no skill (no SKILL.md)")
        wanted = wanted.strip().strip("/").removesuffix(f"/{SKILL_FILE}")
        if wanted:
            # The exact folder first: another one may end in the same name.
            matching = [f for f in folders if (f or ".") == wanted]
            if not matching:
                matching = [f for f in folders if _last(f) == wanted]
            if not matching:
                matching = [f for f in folders if inspect.folder_name(wanted) == _last(f)]
            if not matching:
                matching = self._by_name(tree, folders, wanted)
        else:
            matching = folders
        if not matching:
            raise NotFoundError(f"{repo} has no skill {wanted!r}; it has: {_list(folders)}")
        if len(matching) > 1 and not (wanted and _same(tree, matching)):
            raise ValidationError(
                f"{repo} has several; name one, for example {repo}@{matching[0]}. "
                f"It has: {_list(matching)}"
            )
        infos: dict[str, RepoInfo] = {}
        try:
            infos = self.catalog.describe([repo])
        except SourceError as exc:
            log.info("no repository details for %s: %s", repo, exc)
        candidate = self._read(tree, matching[0], infos.get(repo.lower()))
        if candidate is None:
            raise SourceError(f"{repo}@{matching[0]} could not be read")
        return self.inspect(candidate)

    def _by_name(self, tree: RepoTree, folders: list[str], wanted: str) -> list[str]:
        """Skills whose frontmatter name differs from their folder's."""
        with ThreadPoolExecutor(6) as pool:
            read = list(pool.map(lambda f: self._read(tree, f, None), folders[:200]))
        key = inspect.folder_name(wanted)
        return [c.path for c in read if c and inspect.folder_name(c.name) == key]

    def inspect(self, candidate: SkillCandidate) -> SkillCandidate:
        """The candidate with every one of its text files checked, not only SKILL.md."""
        contents = self._contents(candidate)
        texts = {n: t for n, d in contents.items() if (t := _text(d)) is not None}
        meta, _, _ = inspect.parse(texts.get(SKILL_FILE, ""))
        return candidate.model_copy(update={"flags": inspect.flags(meta, candidate.files, texts)})

    def read_file(self, candidate: SkillCandidate, name: str = SKILL_FILE) -> str:
        file = next((f for f in candidate.files if f.path == name), None)
        if file is None:
            raise NotFoundError(f"{candidate.ref} has no file {name}")
        text = _text(self._blob(candidate, file))
        if text is None:
            raise ValidationError(f"{name} is not a text file")
        return text

    def _blob(self, candidate: SkillCandidate, file: SkillFile) -> bytes:
        full = f"{candidate.path}/{file.path}" if candidate.path else file.path
        return self.catalog.blob(candidate.repo, candidate.commit, full, file.sha)

    def _contents(self, candidate: SkillCandidate) -> dict[str, bytes]:
        if len(candidate.files) > inspect.MAX_FILES:
            raise ValidationError(
                f"{candidate.ref} has {len(candidate.files)} files; DevFlow installs skills of "
                f"up to {inspect.MAX_FILES}"
            )
        unsafe = [f.path for f in candidate.files if not inspect.safe_path(f.path)]
        if unsafe:
            raise ValidationError(f"{candidate.ref} has a file name DevFlow refuses: {unsafe[0]!r}")
        twin = inspect.same_place([f.path for f in candidate.files])
        if twin is not None:
            raise ValidationError(
                f"{candidate.ref} has a file that would replace another one on Windows: {twin!r}"
            )
        with ThreadPoolExecutor(8) as pool:
            data = list(pool.map(lambda f: self._blob(candidate, f), candidate.files))
        if sum(len(d) for d in data) > inspect.MAX_SKILL_BYTES:
            raise ValidationError(f"{candidate.ref} is larger than DevFlow installs")
        return {f.path: d for f, d in zip(candidate.files, data, strict=True)}

    # --- proposals -------------------------------------------------------------------

    def propose(
        self,
        candidate: SkillCandidate,
        *,
        reason: str,
        part: str | None = None,
        task_id: str | None = None,
        project_id: str | None = None,
    ) -> SkillProposal:
        with self.db.transaction() as conn:
            proposal = skills_repo.add_proposal(
                conn, candidate, task_id=task_id, project_id=project_id, reason=reason, part=part
            )
            events_repo.append(
                conn,
                "skill.proposed",
                {"proposal_id": proposal.id, "skill": candidate.ref, "reason": reason},
                task_id=task_id,
            )
        return proposal

    def proposals(self, *, state: str | None = "proposed") -> list[SkillProposal]:
        with self.db.read() as conn:
            return skills_repo.list_proposals(conn, state=state)

    def proposal(self, proposal_id: str) -> SkillProposal:
        with self.db.read() as conn:
            return skills_repo.get_proposal(conn, proposal_id)

    def decline(self, proposal_id: str) -> SkillProposal:
        """The user said no: DevFlow does not propose it again for this project."""
        with self.db.transaction() as conn:
            if skills_repo.get_proposal(conn, proposal_id).state != "proposed":
                raise InvalidTransitionError("that proposal is already decided")
            skills_repo.decide_proposal(conn, proposal_id, "declined")
            return skills_repo.get_proposal(conn, proposal_id)

    def accept(self, proposal_id: str, *, every_project: bool = False) -> InstalledSkill:
        proposal = self.proposal(proposal_id)
        if proposal.state != "proposed":
            raise InvalidTransitionError("that proposal is already decided")
        skill = self.install(
            proposal.candidate,
            project_id=None if every_project else proposal.project_id,
            reason=proposal.reason,
            task_id=proposal.task_id,
        )
        with self.db.transaction() as conn:
            skills_repo.decide_proposal(conn, proposal_id, "installed")
        return skill

    def unwanted(self, project_id: str | None) -> set[tuple[str, str]]:
        """What needs no proposal: declined before, or installed already."""
        with self.db.read() as conn:
            known = {(s.repo, s.path) for s in skills_repo.for_project(conn, project_id)}
            return known | skills_repo.declined(conn, project_id)

    # --- installing ------------------------------------------------------------------

    def install(
        self,
        candidate: SkillCandidate,
        *,
        project_id: str | None = None,
        reason: str | None = None,
        accept_danger: bool = False,
        task_id: str | None = None,
    ) -> InstalledSkill:
        """Install exactly this version. The caller has the user's yes (SKL-005)."""
        checked = self.inspect(candidate)
        self._refuse_danger(checked, accept_danger)
        name = inspect.folder_name(candidate.name) or inspect.folder_name(_last(candidate.path))
        if not name:
            raise ValidationError(f"{candidate.ref} has no usable name")
        with self.db.read() as conn:
            if project_id is not None:
                projects_repo.get(conn, project_id)
            existing = skills_repo.find(conn, project_id, name)
        if existing is not None:
            same = (existing.repo, existing.path) == (candidate.repo, candidate.path)
            if same:
                if existing.adapted:
                    checked = checked.model_copy(update={"adapt_to": adapt.MAYA})
                kept = self._folder(existing.id, existing.version, existing.name)
                sound = kept.is_dir() and fingerprint(kept) == existing.current.fingerprint
                if existing.current.commit != candidate.commit or not sound:
                    self._add_version(existing, checked, replaces=not sound)
                return self.set_enabled(existing.id, True)
            raise ValidationError(
                f"a skill named {name} is already installed from {existing.repo}; remove it first"
            )
        skill_id = new_id("skl")
        version = self._write(skill_id, name, 1, checked)
        with self.db.transaction() as conn:
            skills_repo.insert(
                conn, skill_id, checked, project_id=project_id, name=name, reason=reason
            )
            skills_repo.add_version(conn, skill_id, version)
            events_repo.append(
                conn,
                "skill.installed",
                {
                    "skill_id": skill_id,
                    "name": name,
                    "source": checked.ref,
                    "commit": checked.commit,
                    "project_id": project_id,
                },
                task_id=task_id,
            )
        return self.get(skill_id)

    @staticmethod
    def _refuse_danger(candidate: SkillCandidate, accepted: bool) -> None:
        bad = [f.text for f in candidate.flags if f.level == "danger"]
        if bad and not accepted:
            raise ValidationError(f"not installed: {candidate.ref} {'; '.join(bad)}")

    def _write(
        self, skill_id: str, name: str, version: int, candidate: SkillCandidate
    ) -> SkillVersion:
        contents = self._contents(candidate)
        text = _text(contents[SKILL_FILE])
        if text is None:
            raise ValidationError(f"{candidate.ref}: its SKILL.md is not text")
        target = self._folder(skill_id, version, name)
        found, original, adapted = candidate.flags, {}, []
        if candidate.adapt_to:
            made = adapt.adapt(candidate, contents, self.ask)
            original, contents, adapted = contents, made.contents, made.changes
            text = contents[SKILL_FILE].decode("utf-8")
            texts = {n: t for n, d in contents.items() if (t := _text(d)) is not None}
            found = inspect.flags(inspect.parse(text)[0], made.files, texts)
        ready, changes = inspect.prepare(text, name)
        contents = {**contents, SKILL_FILE: ready.encode("utf-8")}
        try:
            shutil.rmtree(target.parent, ignore_errors=True)
            for folder, files in ((target, contents), (target.parent / ORIGINAL, original)):
                for relative, data in files.items():
                    path = folder / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
            for file in candidate.files:
                if file.executable and file.path in contents:
                    (target / file.path).chmod(0o755)
            written = fingerprint(target)
        except OSError as exc:  # a full disk, or a path too long for Windows
            shutil.rmtree(target.parent, ignore_errors=True)
            raise DevFlowError(f"{candidate.ref} could not be written: {exc}") from exc
        return SkillVersion(
            version=version,
            commit=candidate.commit,
            files=candidate.files,  # the published ones, by which an update is noticed
            flags=found,
            changes=[*adapted, *changes],
            fingerprint=written,
            installed_at=utcnow_iso(),
        )

    def _folder(self, skill_id: str, version: int, name: str) -> Path:
        return self.root / skill_id / f"v{version}" / name

    def _add_version(
        self, skill: InstalledSkill, candidate: SkillCandidate, *, replaces: bool = False
    ) -> InstalledSkill:
        """``replaces``: the version in use is damaged, so it is not kept to go back to."""
        number = max(v.version for v in skill.versions) + 1
        version = self._write(skill.id, skill.name, number, candidate)
        good = [v.version for v in skill.versions if not (replaces and v.version == skill.version)]
        kept = good[-(KEEP_VERSIONS - 1) :]
        old = [v.version for v in skill.versions if v.version not in kept]
        with self.db.transaction() as conn:
            skills_repo.add_version(conn, skill.id, version)
            skills_repo.update(
                conn,
                skill.id,
                version=number,
                description=candidate.description,
                license=candidate.license,
                latest_commit=None,
                checked_at=utcnow_iso(),
            )
            for gone in old:
                skills_repo.drop_version(conn, skill.id, gone)
            events_repo.append(
                conn,
                "skill.updated",
                {"skill_id": skill.id, "name": skill.name, "commit": candidate.commit},
            )
        for gone in old:
            shutil.rmtree(self.root / skill.id / f"v{gone}", ignore_errors=True)
        return self.get(skill.id)

    # --- managing --------------------------------------------------------------------

    def get(self, skill_id: str) -> InstalledSkill:
        with self.db.read() as conn:
            return skills_repo.get(conn, skill_id)

    def resolve(self, name_or_id: str, project_id: str | None = None) -> InstalledSkill:
        """An installed skill by its id, or by its name in the project."""
        with self.db.read() as conn:
            if name_or_id.startswith("skl_"):
                return skills_repo.get(conn, name_or_id)
            named = [s for s in skills_repo.list_all(conn) if s.name == name_or_id]
        mine = [s for s in named if project_id is None or s.project_id in (project_id, None)]
        if not mine:
            raise NotFoundError(f"no installed skill named {name_or_id}")
        if len(mine) > 1 and project_id is not None:
            mine = [s for s in mine if s.project_id == project_id]
        if len(mine) > 1:
            raise ValidationError(f"{name_or_id} is installed more than once; use its id")
        return mine[0]

    def installed(
        self, project_id: str | None = None, *, everywhere: bool = True
    ) -> list[InstalledSkill]:
        """Every installed skill, or only the ones a project's runs would get."""
        with self.db.read() as conn:
            if everywhere:
                return skills_repo.list_all(conn)
            return skills_repo.for_project(conn, project_id)

    def set_enabled(self, skill_id: str, enabled: bool) -> InstalledSkill:
        with self.db.transaction() as conn:
            skill = skills_repo.get(conn, skill_id)
            if skill.enabled != enabled:
                skills_repo.update(conn, skill_id, enabled=int(enabled))
                events_repo.append(
                    conn,
                    "skill.enabled" if enabled else "skill.disabled",
                    {"skill_id": skill_id, "name": skill.name},
                )
            return skills_repo.get(conn, skill_id)

    def remove(self, skill_id: str) -> InstalledSkill:
        with self.db.transaction() as conn:
            skill = skills_repo.get(conn, skill_id)
            skills_repo.delete(conn, skill_id)
            events_repo.append(conn, "skill.removed", {"skill_id": skill_id, "name": skill.name})
        shutil.rmtree(self.root / skill_id, ignore_errors=True)
        return skill

    def text(self, skill_id: str) -> str:
        """The installed SKILL.md, as a run gets it."""
        skill = self.get(skill_id)
        path = self._folder(skill.id, skill.version, skill.name) / SKILL_FILE
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise NotFoundError(f"{skill.name}: its files are missing; install it again") from exc

    def check_updates(self, skill_ids: Iterable[str] | None = None) -> list[InstalledSkill]:
        """Compare with the newest commit. A change elsewhere in the repository does not
        count: only the skill's own files do. Nothing is changed."""
        skills = self.installed() if skill_ids is None else [self.get(i) for i in skill_ids]
        trees: dict[str, RepoTree | SourceError] = {}

        def tree(repo: str) -> None:
            try:
                trees[repo] = self.catalog.tree(repo, fresh=True)
            except SourceError as exc:
                trees[repo] = exc

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(tree, {s.repo for s in skills}))
        for skill in skills:
            found = trees[skill.repo]
            if isinstance(found, SourceError):
                log.warning("no update check for %s: %s", skill.name, found)
                continue
            files = inspect.members(skill.path, found.files, found.skill_folders())
            changed = _ids(files) != _ids(skill.current.files) and bool(files)
            with self.db.transaction() as conn:
                skills_repo.update(
                    conn,
                    skill.id,
                    latest_commit=found.commit if changed else None,
                    checked_at=utcnow_iso(),
                )
        return [self.get(s.id) for s in skills]

    def preview_update(self, skill_id: str) -> UpdatePreview:
        """What an update would change, to show before the user agrees."""
        skill = self.get(skill_id)
        candidate = self.look_up(f"{skill.repo}@{skill.path or '.'}", fresh=True)
        if _ids(candidate.files) == _ids(skill.current.files):
            raise ValidationError(f"{skill.name} is up to date")
        old = {f.path: f for f in skill.current.files}
        new = {f.path: f for f in candidate.files}
        parts: list[str] = []
        installed = candidate.model_copy(update={"commit": skill.current.commit})
        for path in sorted({*old, *new}, key=lambda p: (p != SKILL_FILE, p)):
            before, after = old.get(path), new.get(path)
            if before and after and before.sha == after.sha:
                continue
            a = _text(self._blob(installed, before)) if before else ""
            b = _text(self._blob(candidate, after)) if after else ""
            if a is None or b is None:
                parts.append(f"{path}: not a text file, changed")
                continue
            lines = difflib.unified_diff(
                a.splitlines(), b.splitlines(), f"{path} (installed)", f"{path} (new)", lineterm=""
            )
            parts.append("\n".join(lines))
        diff = "\n\n".join(parts)
        if len(diff) > MAX_DIFF:
            diff = (
                f"{diff[:MAX_DIFF]}\n\n[Cut here: the rest of this change is too long to show. "
                f"See {candidate.url}]"
            )
        return UpdatePreview(skill, candidate, diff)

    def update(
        self, skill_id: str, commit: str | None = None, *, accept_danger: bool = False
    ) -> InstalledSkill:
        """Install the newest version; ``commit`` is the one the user looked at."""
        skill = self.get(skill_id)
        candidate = self.look_up(f"{skill.repo}@{skill.path or '.'}", fresh=commit is None)
        if commit is not None and candidate.commit != commit:
            raise ValidationError(
                f"{skill.name} changed again after you looked at it; look at the update again"
            )
        if _ids(candidate.files) == _ids(skill.current.files):
            raise ValidationError(f"{skill.name} is up to date")
        self._refuse_danger(candidate, accept_danger)
        if skill.adapted:
            candidate = candidate.model_copy(update={"adapt_to": adapt.MAYA})
        return self._add_version(skill, candidate)

    def roll_back(self, skill_id: str, version: int | None = None) -> InstalledSkill:
        """Go back to an earlier installed version, kept on this machine (SKL-008)."""
        skill = self.get(skill_id)
        earlier = [v.version for v in skill.versions if v.version < skill.version]
        target = version if version is not None else (earlier[-1] if earlier else None)
        if target is None:
            raise ValidationError(f"{skill.name} has no earlier version")
        if target not in [v.version for v in skill.versions]:
            raise NotFoundError(f"{skill.name} has no version {target}")
        with self.db.transaction() as conn:
            skills_repo.update(conn, skill_id, version=target)
            events_repo.append(
                conn,
                "skill.rolled_back",
                {"skill_id": skill_id, "name": skill.name, "version": target},
            )
        return self.get(skill_id)

    # --- runs --------------------------------------------------------------------------

    def for_run(self, task: Task, guides: Sequence[str] = ()) -> RunSkills:
        """A fresh copy of the enabled skills for this task's next run (SKL-006), with
        ``guides``, DevFlow's own, beside them."""
        out = RunSkills()
        with self.db.read() as conn:
            skills = [s for s in skills_repo.for_project(conn, task.project_id) if s.enabled]
        self.release(task)
        base = self.runs / _run_name(task) / RUN_FOLDER
        if any(s.adapted for s in skills):
            guides = list(dict.fromkeys([*guides, adapt.GUIDE]))
        for name in guides:
            shutil.copytree(GUIDES / name, base / ".claude" / "skills" / name)
            out.folder = base
        for skill in skills:
            source = self._folder(skill.id, skill.version, skill.name)
            if not source.is_dir():
                out.notes.append(f"skill {skill.name}: left out, its files are missing")
                continue
            if fingerprint(source) != skill.current.fingerprint:
                out.notes.append(
                    f"skill {skill.name}: left out, its files changed since you installed it"
                )
                continue
            copy = base / ".claude" / "skills" / skill.name
            try:
                shutil.copytree(source, copy)
            except OSError as exc:  # shutil.Error is one
                shutil.rmtree(copy, ignore_errors=True)
                log.warning("skill %s could not be copied: %s", skill.name, exc)
                out.notes.append(f"skill {skill.name}: left out, it could not be copied")
                continue
            out.names.append(skill.name)
        if out.names:
            out.folder = base
        return out

    def release(self, task: Task) -> None:
        shutil.rmtree(self.runs / _run_name(task), ignore_errors=True)

    def note_uses(self, task: Task, names: Iterable[str]) -> list[str]:
        """Count the installed skills a run really used, by the names Claude called."""
        called = {n.rpartition(":")[2] for n in names}
        with self.db.transaction() as conn:
            used = [s for s in skills_repo.for_project(conn, task.project_id) if s.name in called]
            for skill in used:
                skills_repo.note_use(conn, skill.id)
        return [s.name for s in used]


# --- helpers -------------------------------------------------------------------------


def _run_name(task: Task) -> str:
    """One folder per conversation: a session that goes on finds its skills where they were."""
    return task.conversation_id or task.id


def _once(notes: list[str], text: str) -> None:
    if text not in notes:
        notes.append(text)


def _last(path: str) -> str:
    return inspect.folder_name(path.rpartition("/")[2])


def _list(folders: list[str]) -> str:
    names = [f or "(the repository itself)" for f in folders]
    return ", ".join(names[:12]) + (f" and {len(names) - 12} more" if len(names) > 12 else "")


def _same(tree: RepoTree, folders: list[str]) -> bool:
    """Whether these folders hold the same skill, as repositories for several agents do."""
    ids = {f.path: f.sha for f in tree.files}
    return len({ids[f"{f}/{SKILL_FILE}" if f else SKILL_FILE] for f in folders}) == 1


def _text(data: bytes) -> str | None:
    if b"\0" in data[:8000]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _ids(files: list[SkillFile]) -> dict[str, tuple[str, bool]]:
    return {f.path: (f.sha, f.executable) for f in files}


def tokens(text: str) -> list[str]:
    """Lower-case words without a plural s, and with compound names taken apart."""
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text).lower()
    out: list[str] = []
    for word in _TOKEN.findall(split):
        short = word[:-1] if len(word) > 3 and word.endswith("s") and word[-2] != "s" else word
        if short not in _COMMON and word not in _COMMON:
            out.append(short)
    return out


def _rank_repos(hits: list[Hit], infos: dict[str, RepoInfo]) -> list[str]:
    """The repositories worth reading: often found, high in the lists, well known."""
    points: dict[str, float] = {}
    seen: dict[str, str] = {}
    for hit in hits:
        key = hit.repo.lower()
        seen.setdefault(key, hit.repo)
        points[key] = points.get(key, 0.0) + 1.0 + math.log10(1 + (hit.installs or 0)) / 2
    for key in points:
        info = infos.get(key)
        points[key] += math.log10(1 + (info.stars or 0)) / 2 if info else 0.0
        points[key] += 2.0 if key.split("/")[0] in MAKERS else 0.0
    best = sorted(points, key=lambda k: -points[k])[:MAX_REPOS]
    return [infos[k].repo if k in infos else seen[k] for k in best]


def _choose(
    queries: list[str], hits: list[Hit], trees: list[RepoTree]
) -> list[tuple[RepoTree, str]]:
    """Which SKILL.md files to read: the ones a source named, then likely folder names."""
    wanted = set(tokens(" ".join(queries)))
    named = {(h.repo.lower(), inspect.folder_name(h.skill)) for h in hits if h.skill}
    out: list[tuple[float, RepoTree, str]] = []
    for tree in trees:
        folders = tree.skill_folders()
        ids = {f.path: f.sha for f in tree.files}
        rated: list[tuple[float, str]] = []
        taken: set[str] = set()
        for folder in folders:
            sha = ids[f"{folder}/{SKILL_FILE}" if folder else SKILL_FILE]
            if sha in taken:
                continue  # the same skill again, laid out for another agent
            taken.add(sha)
            rate = float(len(wanted & set(tokens(folder))))
            rate += 3.0 if (tree.repo.lower(), _last(folder)) in named else 0.0
            rate += 1.0 if len(folders) <= 3 else 0.0
            if rate > 0:
                rated.append((rate, folder))
        rated.sort(key=lambda r: (-r[0], len(r[1])))
        out += [(rate, tree, folder) for rate, folder in rated[:MAX_PER_REPO]]
    out.sort(key=lambda r: -r[0])
    return [(tree, folder) for _, tree, folder in out[:MAX_READ]]


def _without_copies(found: list[SkillCandidate]) -> list[SkillCandidate]:
    """One entry per skill: they get copied a lot. Kept is the one of the product's own
    makers, else the best known one."""
    groups: list[tuple[str, str, set[str], list[SkillCandidate]]] = []
    for candidate in found:
        sha = next(f.sha for f in candidate.files if f.path == SKILL_FILE)
        name, about = inspect.folder_name(candidate.name), set(tokens(candidate.description))
        for known, title, words, group in groups:
            # An older or slightly changed copy still has the name and the description.
            alike = name == title and len(words & about) >= 0.8 * len(words | about)
            if sha == known or alike:
                group.append(candidate)
                break
        else:
            groups.append((sha, name, about, [candidate]))
    out: list[SkillCandidate] = []
    for _, _, _, group in groups:
        group.sort(key=lambda c: (not _by_maker(c.repo), -(c.stars or 0), -(c.installs or 0)))
        group[0].copies = [c.repo for c in group[1:]]
        out.append(group[0])
    return out


def _by_maker(repo: str) -> bool:
    return repo.split("/")[0].lower() in MAKERS


def _best(found: list[SkillCandidate], searches: list[int], limit: int) -> list[SkillCandidate]:
    """The highest scores, but at least two for each search: one part of the work with many
    published skills must not push out the others."""
    rated = sorted(
        ((c, s) for c, s in zip(found, searches, strict=True) if c.score > 0),
        key=lambda r: -r[0].score,
    )
    kept: list[SkillCandidate] = []
    for search in dict.fromkeys(s for _, s in rated):
        kept += [c for c, s in rated if s == search][:2]
    kept = kept[:limit]
    kept += [c for c, _ in rated if not any(c is k for k in kept)][: limit - len(kept)]
    return sorted(kept, key=lambda c: -c.score)


def _score(found: list[SkillCandidate], queries: list[str]) -> list[int]:
    """Fit first, then how known, licensed and maintained the source is. Returns the search
    each one fits best."""
    best: list[int] = []
    docs = [(set(tokens(c.name + " " + _last(c.path))), set(tokens(c.description))) for c in found]
    searches = [set(tokens(q)) for q in queries]
    rarity = {
        t: math.log(1 + len(docs) / (1 + sum(t in n or t in d for n, d in docs)))
        for t in set().union(*searches)
    }
    for candidate, (name, about) in zip(found, docs, strict=True):
        fits = []
        for terms in searches:
            whole = sum(rarity[t] for t in terms) or 1.0
            got = sum(rarity[t] * (1.0 if t in name else 0.7 if t in about else 0) for t in terms)
            fits.append(got / whole)
        fit = max(fits, default=0.0)
        best.append(fits.index(fit) if fits else 0)
        if fit == 0:
            candidate.score = 0.0
            continue
        known = math.log10(1 + (candidate.stars or 0)) / 10
        known += math.log10(1 + (candidate.installs or 0)) / 20
        known += 0.2 if _by_maker(candidate.repo) else 0.0
        known -= 0.05 if candidate.license is None else 0.0
        known -= 0.3 if candidate.archived else 0.0
        known -= 2.0 if candidate.dangerous else 0.0
        candidate.score = round(max(0.01, fit + known), 3)
    return best


def flag_lines(flags: list[Flag]) -> list[str]:
    return [f"{'WARNING: ' if f.level == 'danger' else ''}{f.text}" for f in flags]
