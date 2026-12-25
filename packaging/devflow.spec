# PyInstaller: `pyinstaller --noconfirm packaging/devflow.spec` makes dist/DevFlow with
#   DevFlow.exe      the desktop program, without a console
#   devflow-cli.exe  the `devflow` command and the MCP servers, which need standard
#                    input and output
# Windows file names ignore case, so the two cannot be DevFlow.exe and devflow.exe.
# They share one _internal folder. packaging/devflow.iss makes the setup program from it.
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from devflow import __version__

ICON = str(ROOT / "packaging" / "devflow.ico")


def version_info(program, description):
    if sys.platform != "win32":
        return None
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numbers = tuple(int(n) for n in re.findall(r"\d+", __version__)[:3]) + (0,)
    strings = {
        "FileDescription": description,
        "ProductName": "DevFlow",
        "CompanyName": "DevFlow contributors",
        "FileVersion": __version__,
        "ProductVersion": __version__,
        "InternalName": program,
        "OriginalFilename": f"{program}.exe",
    }
    # 0x0409 US English, 1200 Unicode.
    table = StringTable("040904B0", [StringStruct(k, v) for k, v in strings.items()])
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([table]), VarFileInfo([VarStruct("Translation", [0x0409, 1200])])],
    )


def analysis(script, excludes=(), hidden=()):
    return Analysis(
        [str(ROOT / "packaging" / script)],
        pathex=[str(ROOT / "src")],
        # maya_shapes.py and the scripts of the library are sent to Maya as text, so they go
        # along as files too; PyInstaller leaves .py files out by itself.
        datas=[
            *collect_data_files("devflow"),
            (str(ROOT / "src/devflow/mcp/maya_shapes.py"), "devflow/mcp"),
            *[
                (str(file), file.parent.relative_to(ROOT / "src").as_posix())
                for file in (ROOT / "src/devflow/repertoire/library").rglob("*.py")
            ],
        ],
        hiddenimports=[*collect_submodules("devflow"), *hidden],
        excludes=[*excludes, "pytest", "_pytest", "setuptools", "pip"],
    )


# Tcl/Tk is only for the folder dialog, which the console program shows.
app = analysis("devflow_app.py", excludes=["tkinter", "_tkinter"])
cli = analysis("devflow_cli.py", hidden=["tkinter", "tkinter.filedialog"])

app_exe = EXE(
    PYZ(app.pure),
    app.scripts,
    exclude_binaries=True,
    name="DevFlow",
    console=False,
    icon=ICON,
    version=version_info("DevFlow", "DevFlow"),
    upx=False,
)
cli_exe = EXE(
    PYZ(cli.pure),
    cli.scripts,
    exclude_binaries=True,
    name="devflow-cli",
    console=True,
    icon=ICON,
    version=version_info("devflow-cli", "DevFlow command line"),
    upx=False,
)
COLLECT(
    app_exe, app.binaries, app.datas, cli_exe, cli.binaries, cli.datas, name="DevFlow", upx=False
)
