"""``devflow`` entry point."""

from __future__ import annotations

import argparse
import sys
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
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
