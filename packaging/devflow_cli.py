"""devflow-cli.exe: the ``devflow`` command and its MCP servers (packaging/devflow.spec)."""

from devflow import frozen

frozen.prepare()

from devflow.cli.main import main  # noqa: E402 - after the process is prepared

if __name__ == "__main__":
    raise SystemExit(main())
