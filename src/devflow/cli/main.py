"""``devflow`` entry point."""

from __future__ import annotations

import argparse
import io
import signal
import sys
import threading
from collections.abc import Sequence

from devflow import __version__
from devflow.cli.commands import (
    approvals,
    capabilities,
    chat,
    connect,
    core,
    projects,
    research,
    retention,
    runtimes,
    serve,
    skills,
    tasks,
    workflows,
)
from devflow.core.redaction import redact_text
from devflow.errors import DevFlowError

COMMAND_MODULES = [
    core,
    projects,
    chat,
    tasks,
    runtimes,
    approvals,
    capabilities,
    connect,
    skills,
    workflows,
    research,
    retention,
    serve,
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="devflow",
        description="DevFlow: AI development orchestration (local-first).",
    )
    parser.add_argument("--version", action="version", version=f"devflow {__version__}")
    parser.add_argument(
        "--home",
        help="DevFlow data directory (default: $DEVFLOW_HOME or the platform data dir)",
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    for module in COMMAND_MODULES:
        module.register(sub)
    return parser


def parse_arguments(
    parser: argparse.ArgumentParser, argv: Sequence[str] | None
) -> argparse.Namespace:
    """Parse, giving everything after ``--`` to ``project set-check`` as its command.

    argparse before Python 3.13 rejects a command that follows both a name and options.
    """
    given = list(sys.argv[1:] if argv is None else argv)
    if "--" in given and "set-check" in given[: given.index("--")]:
        at = given.index("--")
        args = parser.parse_args(given[:at])
        args.check_command = given[at + 1 :]
        return args
    return parser.parse_args(given)


def _never_stop_at_a_character() -> None:
    """On Windows, output to a file or another program uses the old code page (cp1252). A
    character it lacks becomes "?" instead of ending the command. Python's own default there
    is "surrogateescape", which fails for such a character just like "strict"."""
    for stream in (sys.stdout, sys.stderr):
        if (
            isinstance(stream, io.TextIOWrapper)
            and stream.encoding.lower().replace("-", "") != "utf8"
            and stream.errors in ("strict", "surrogateescape")
        ):
            stream.reconfigure(errors="replace")


def _ended(*_: object) -> None:
    raise KeyboardInterrupt


def main(argv: Sequence[str] | None = None) -> int:
    _never_stop_at_a_character()
    parser = build_parser()
    args = parse_arguments(parser, argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
    # Claude Code runs in a process group of its own: a command that is ended from outside
    # must stop it, as Ctrl+C does, or it works on alone. The servers end in their own way.
    if (
        args.command not in ("serve", "app", "mcp-server")
        and threading.current_thread() is threading.main_thread()
    ):
        signal.signal(signal.SIGTERM, _ended)
    try:
        result = handler(args)
        return int(result or 0)
    except DevFlowError as exc:
        print(f"devflow: error: {redact_text(str(exc))}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        print("devflow: interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
