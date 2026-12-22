"""What the packaged Windows programs do before anything else (see ``packaging/``)."""

from __future__ import annotations

import os
import sys

# The setup program refuses to install or remove DevFlow while this mutex exists
# (``AppMutex`` in packaging/devflow.iss).
MUTEX = "DevFlowRunning"

_held: list[int] = []


def prepare() -> None:
    if not getattr(sys, "frozen", False):
        return
    if "pick-folder" not in sys.argv:
        # Set by PyInstaller for the bundled Tcl/Tk, and inherited by every program
        # DevFlow starts: a project's own Python would look for its Tcl/Tk in here.
        for name in ("TCL_LIBRARY", "TK_LIBRARY"):
            os.environ.pop(name, None)
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # PyInstaller puts its folder on the DLL search path, which child processes
        # inherit: git or a project's Python could load this program's DLLs.
        os.add_dll_directory(os.path.join(os.path.dirname(sys.executable), "_internal"))
        kernel32.SetDllDirectoryW(None)
        # Kept until the process ends, when Windows drops it.
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        _held.append(kernel32.CreateMutexW(None, False, MUTEX) or 0)
