"""``devflow app`` and ``devflow serve``: the local web chat, with and without its window."""

from __future__ import annotations

import argparse
import ipaddress
import threading
import time
import webbrowser
from typing import Any

from devflow import desktop
from devflow.app_context import initialize
from devflow.errors import ConfigError
from devflow.storage.retention import describe, prune


def register(sub: Any) -> None:
    a = sub.add_parser("app", help="open DevFlow in its own window")
    desktop.add_arguments(a)
    a.set_defaults(handler=cmd_app)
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


def _open_when_ready(host: str, port: int, url: str) -> None:
    for _ in range(100):
        if desktop.port_in_use(host, port):
            webbrowser.open(url)
            return
        time.sleep(0.1)


def cmd_app(args: argparse.Namespace) -> int:
    if args.close:
        return desktop.close(args.home)
    return desktop.run(args.home, port=args.port, window=not args.no_window)


def cmd_serve(args: argparse.Namespace) -> int:
    # The first start creates the data folder and a start after an update migrates it.
    ctx, applied, created = initialize(args.home)
    if created:
        print(f"DevFlow home: {ctx.settings.home}")
    elif applied:
        print(f"updated the database to schema v{ctx.db.schema_version()}")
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
    if desktop.port_in_use(host, port):
        raise ConfigError(
            f"port {port} is already in use, maybe by another DevFlow; open "
            f"http://{host}:{port}/ or start with --port {port + 1}"
        )
    app = create_app(ctx, allowed_hosts=allowed_hosts_for(host, port))
    url = f"http://{'[' + host + ']' if ':' in host else host}:{port}/"
    print(f"DevFlow chat on {url} (Ctrl+C stops)")
    if args.open:
        threading.Thread(target=_open_when_ready, args=(host, port, url), daemon=True).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0
