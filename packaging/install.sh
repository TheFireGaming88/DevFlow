#!/bin/sh
# Installs or updates DevFlow for the current user on macOS or Linux.
# Program files: ~/.local/opt/devflow, command: ~/.local/bin/devflow.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
app="${DEVFLOW_APP_DIR:-$HOME/.local/opt/devflow}"
bin="${DEVFLOW_BIN_DIR:-$HOME/.local/bin}"
wheel=$(ls "$here"/devflow-*.whl 2>/dev/null | head -n 1)
[ -n "$wheel" ] || { echo "The devflow-*.whl file is not next to this script." >&2; exit 1; }

python=""
for candidate in python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
        "$candidate" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
        python=$(command -v "$candidate")
        break
    fi
done
[ -n "$python" ] || {
    echo "DevFlow needs Python 3.11 or newer with venv: https://www.python.org/downloads/" >&2
    exit 1
}
echo "Installing $(basename "$wheel") with $python"
mkdir -p "$app" "$bin"
"$python" -m venv "$app/venv"
"$app/venv/bin/python" -m pip install --disable-pip-version-check --quiet \
    --upgrade --force-reinstall "$wheel[web,keyring]"
[ -d "$here/examples" ] && cp -R "$here/examples" "$app/"
ln -sf "$app/venv/bin/devflow" "$bin/devflow"
"$bin/devflow" init
echo
"$bin/devflow" doctor || true
echo
echo "Installed. Correct what doctor reports, then start it with: devflow serve --open"
case ":$PATH:" in
    *":$bin:"*) ;;
    *) echo "Add $bin to your PATH first." ;;
esac
