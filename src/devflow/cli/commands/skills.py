"""``devflow skill``: find, inspect, install and manage published agent skills."""

from __future__ import annotations

import argparse
import json
from typing import Any

from devflow.app_context import AppContext, open_app
from devflow.cli.output import emit_json, kv, table
from devflow.desktop_help import ask_folder
from devflow.errors import ValidationError
from devflow.skills import advisor
from devflow.skills.models import InstalledSkill, SkillCandidate
from devflow.skills.service import flag_lines
from devflow.storage.repositories import projects as projects_repo


def register(sub: Any) -> None:
    p = sub.add_parser("skill", help="find, install and manage published agent skills")
    ssub = p.add_subparsers(dest="skill_command", metavar="<action>", required=True)

    def add(name: str, handler: Any, text: str) -> argparse.ArgumentParser:
        command: argparse.ArgumentParser = ssub.add_parser(name, help=text)
        command.set_defaults(handler=handler)
        return command

    f = add("find", cmd_find, "search skills.sh and GitHub (installs nothing)")
    f.add_argument("query", nargs="+", help="what it should help with, in English")
    f.add_argument("--json", action="store_true")

    s = add("show", cmd_show, "read a published or an installed skill before you use it")
    s.add_argument("skill", help="owner/repo@skill, or an installed skill's name or id")
    s.add_argument("--json", action="store_true")

    i = add("install", cmd_install, "install one version of a skill")
    i.add_argument("ref", help="owner/repo@skill")
    i.add_argument("--project", help="only for this project (default: every project)")
    i.add_argument("--yes", action="store_true", help="do not ask; you have read it")
    i.add_argument(
        "--accept-danger", action="store_true", help="install although DevFlow marked it dangerous"
    )

    ls = add("list", cmd_list, "installed skills")
    ls.add_argument("--project")
    ls.add_argument("--json", action="store_true")

    pr = add("proposals", cmd_proposals, "skills DevFlow proposed and you did not answer yet")
    pr.add_argument("--json", action="store_true")
    ac = add("accept", cmd_accept, "install a proposed skill")
    ac.add_argument("proposal_id")
    ac.add_argument("--every-project", action="store_true")
    de = add("decline", cmd_decline, "do not propose it again for that project")
    de.add_argument("proposal_id")

    up = add("updates", cmd_updates, "check the installed skills for newer versions")
    up.add_argument("--json", action="store_true")
    ud = add("update", cmd_update, "show what a newer version changes and install it")
    ud.add_argument("skill")
    ud.add_argument("--yes", action="store_true")
    ud.add_argument("--accept-danger", action="store_true")
    rb = add("rollback", cmd_rollback, "go back to an earlier installed version")
    rb.add_argument("skill")
    rb.add_argument("--version", type=int)
    for name, handler, text in (
        ("enable", cmd_enable, "give it to runs again"),
        ("disable", cmd_disable, "keep it, but do not give it to runs"),
        ("remove", cmd_remove, "delete it from this computer"),
    ):
        add(name, handler, text).add_argument("skill")

    pf = sub.add_parser("pick-folder")  # used by the web interface
    pf.set_defaults(handler=cmd_pick_folder)


def _project(ctx: AppContext, name: str | None) -> str | None:
    if name is None:
        return None
    with ctx.db.read() as conn:
        return projects_repo.find(conn, name).id


def _confirm(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes", "s", "si")
    except EOFError:
        return False


def _facts(c: SkillCandidate) -> str:
    parts = [
        f"{c.stars} stars" if c.stars is not None else "",
        f"{c.installs} installs" if c.installs else "",
        c.license or "no license stated",
        "dangerous" if c.dangerous else "",
    ]
    return ", ".join(p for p in parts if p)


def cmd_find(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    found = ctx.skills.find([" ".join(args.query)], progress=None if args.json else print)
    if args.json:
        emit_json(
            {
                "candidates": [c.as_dict() for c in found.candidates],
                "notes": found.notes,
                "sources": found.sources,
            }
        )
        return 0
    for c in found.candidates:
        print(f"\n{c.ref}\n  {c.description[:200]}\n  {_facts(c)}")
    if not found.candidates:
        print("nothing suitable found")
    for note in found.notes:
        print(f"note: {note}")
    return 0


def _print_candidate(c: SkillCandidate) -> None:
    kv(
        [
            ("skill", c.name),
            ("source", c.url),
            ("about", c.description[:500]),
            ("facts", _facts(c)),
            ("files", ", ".join(f.path for f in c.files[:20])),
        ]
    )
    for line in flag_lines(c.flags):
        print(f"  ! {line}")
    for change in c.changes:
        print(f"  changed on install: {change}")


def cmd_show(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    if "/" in args.skill:
        candidate = ctx.skills.look_up(args.skill)
        text = ctx.skills.read_file(candidate)
        if args.json:
            emit_json({"candidate": candidate.as_dict(), "text": text})
            return 0
        _print_candidate(candidate)
    else:
        skill = ctx.skills.resolve(args.skill)
        text = ctx.skills.text(skill.id)
        if args.json:
            emit_json({"skill": skill.as_dict(), "text": text})
            return 0
        _print_skills([skill])
    print(f"\n{text}")
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = _project(ctx, args.project)
    candidate = ctx.skills.look_up(args.ref)
    _print_candidate(candidate)
    if not args.yes and not _confirm("\nInstall it?"):
        print("not installed")
        return 1
    skill = ctx.skills.install(candidate, project_id=project_id, accept_danger=args.accept_danger)
    where = "this project" if project_id else "every project"
    print(f"installed {skill.name} v{skill.version} for {where} ({skill.id})")
    return 0


def _print_skills(skills: list[InstalledSkill]) -> None:
    table(
        ["name", "version", "for", "state", "used", "source"],
        [
            [
                s.name,
                f"v{s.version}{' (update available)' if s.update_available else ''}",
                s.project_id or "every project",
                "on" if s.enabled else "off",
                s.uses,
                s.repo,
            ]
            for s in skills
        ],
    )


def cmd_list(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    project_id = _project(ctx, args.project)
    skills = ctx.skills.installed(project_id, everywhere=project_id is None)
    if args.json:
        emit_json([s.as_dict() for s in skills])
    else:
        _print_skills(skills)
    return 0


def cmd_proposals(args: argparse.Namespace) -> int:
    proposals = open_app(args.home).skills.proposals()
    if args.json:
        emit_json([p.as_dict() for p in proposals])
        return 0
    for p in proposals:
        print(f"{p.id}: {p.candidate.name}\n{advisor.card(p)}\n")
    if not proposals:
        print("(none)")
    return 0


def cmd_accept(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    skill = ctx.assistant.decide(args.proposal_id, True, every_project=args.every_project)
    assert skill is not None
    print(f"installed {skill.name} v{skill.version}")
    return 0


def cmd_decline(args: argparse.Namespace) -> int:
    open_app(args.home).assistant.decide(args.proposal_id, False)
    print("declined; DevFlow will not propose it again for that project")
    return 0


def cmd_updates(args: argparse.Namespace) -> int:
    skills = open_app(args.home).skills.check_updates()
    if args.json:
        emit_json([s.as_dict() for s in skills])
    else:
        _print_skills(skills)
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    skill = ctx.skills.resolve(args.skill)
    preview = ctx.skills.preview_update(skill.id)
    print(preview.diff)
    for line in flag_lines(preview.candidate.flags):
        print(f"  ! {line}")
    if not args.yes and not _confirm(f"\nUpdate {skill.name}?"):
        print("not updated")
        return 1
    done = ctx.skills.update(skill.id, preview.candidate.commit, accept_danger=args.accept_danger)
    print(f"{done.name} is now v{done.version}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    done = ctx.skills.roll_back(ctx.skills.resolve(args.skill).id, args.version)
    print(f"{done.name} is back at v{done.version}")
    return 0


def _switch(args: argparse.Namespace, enabled: bool) -> int:
    ctx = open_app(args.home)
    done = ctx.skills.set_enabled(ctx.skills.resolve(args.skill).id, enabled)
    print(f"{done.name} is {'on' if done.enabled else 'off'}")
    return 0


def cmd_enable(args: argparse.Namespace) -> int:
    return _switch(args, True)


def cmd_disable(args: argparse.Namespace) -> int:
    return _switch(args, False)


def cmd_remove(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    done = ctx.skills.remove(ctx.skills.resolve(args.skill).id)
    print(f"removed {done.name}")
    return 0


def cmd_pick_folder(args: argparse.Namespace) -> int:
    answer = ask_folder()
    print(json.dumps(answer))
    if not answer["available"]:
        raise ValidationError("no folder dialog on this computer")
    return 0
