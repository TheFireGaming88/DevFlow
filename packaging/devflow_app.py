"""DevFlow.exe: the desktop program (packaging/devflow.spec)."""

from devflow import frozen

frozen.prepare()

from devflow.desktop import main  # noqa: E402 - after the process is prepared

if __name__ == "__main__":
    raise SystemExit(main())
