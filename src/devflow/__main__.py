"""Allow ``python -m devflow``."""

from devflow.cli.main import main

if __name__ == "__main__":
    raise SystemExit(main())
