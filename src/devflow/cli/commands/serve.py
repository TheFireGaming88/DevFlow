"""``devflow serve``: the local web chat."""

from __future__ import annotations

import argparse
import ipaddress
import webbrowser
from typing import Any

from devflow.app_context import open_app
from devflow.errors import ConfigError
from devflow.storage.retention import describe, prune


def register(sub: Any) -> None:
    p = sub.add_parser("serve", help="start the local web chat (loopback only)")
    p.add_argument("--host", help="loopback address to bind (default from config: 127.0.0.1)")
    p.add_argument("--port", type=int, help="port (default from config: 8765)")
    p.add_argument("--open", action="store_true", help="open the chat in a browser")
    p.set_defaults(handler=cmd_serve)


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def cmd_serve(args: argparse.Namespace) -> int:
    ctx = open_app(args.home)
    host = args.host or ctx.settings.web.host
    port = args.port or ctx.settings.web.port
    if not is_loopback(host):
        raise ConfigError(
            f"refusing to bind {host}: the web chat has no authentication yet, so it only "
            "listens on loopback addresses. Remote and phone access need device pairing first."
        )
    try:
        import uvicorn

        from devflow.web.app import allowed_hosts_for, create_app
    except ImportError as exc:
        raise ConfigError(
            "the web chat needs the optional web dependencies: pip install 'devflow[web]'"
        ) from exc
    policy = ctx.settings.retention
    if policy.runtime_events_days is not None or policy.attachments_days is not None:
        print(f"retention: {describe(prune(ctx.db, policy))}")
    app = create_app(ctx, allowed_hosts=allowed_hosts_for(host, port))
    url = f"http://{'[' + host + ']' if ':' in host else host}:{port}/"
    print(f"DevFlow chat on {url} (Ctrl+C stops)")
    if args.open:
        webbrowser.open(url)
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0
