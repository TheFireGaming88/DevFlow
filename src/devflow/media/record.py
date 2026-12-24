"""Filming the window of Roblox Studio, Roblox or Maya on Windows.

FFmpeg's gdigrab (https://ffmpeg.org/ffmpeg-devices.html#gdigrab) films a part of the
screen, which also holds what the graphics card draws. So the window has to be open, in
front and uncovered. Only these programs can be chosen: nothing else on the screen is
anybody's business.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devflow.core.processes import never
from devflow.errors import DevFlowError
from devflow.media.look import call
from devflow.media.render import TAGS

PROGRAMS = {
    "roblox_studio": ("Roblox Studio", "robloxstudiobeta.exe"),
    "roblox": ("Roblox", "robloxplayerbeta.exe"),
    "maya": ("Maya", "maya.exe"),
}
MAX_SECONDS = 180.0


@dataclass(frozen=True)
class Area:
    x: int
    y: int
    width: int
    height: int

    def part(self, crop: dict[str, float]) -> Area:
        """A part of it, given as fractions from its left and upper edge; even sides."""
        left, top = crop.get("left", 0.0), crop.get("top", 0.0)
        right, bottom = crop.get("right", 1.0), crop.get("bottom", 1.0)
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise DevFlowError("crop: left < right and top < bottom, each between 0 and 1")
        return Area(
            self.x + round(self.width * left),
            self.y + round(self.height * top),
            max(int(self.width * (right - left)) // 2 * 2, 16),
            max(int(self.height * (bottom - top)) // 2 * 2, 16),
        )


def record(
    ffmpeg: Path,
    program: str,
    out: Path,
    *,
    seconds: float,
    fps: int,
    crop: dict[str, float] | None = None,
    stopped: Callable[[], bool] = never,
    find: Callable[[str], Area] | None = None,
) -> Area:
    """Film the window into ``out``; with 0 seconds take one picture of it."""
    if program not in PROGRAMS:
        raise DevFlowError(f"window must be one of {', '.join(PROGRAMS)}")
    if not 0 <= seconds <= MAX_SECONDS:
        raise DevFlowError(f"seconds must be between 0 and {MAX_SECONDS:.0f}")
    if find is None and sys.platform != "win32":
        raise DevFlowError("filming a window works on Windows only")
    area = (find or window_area)(program).part(crop or {})
    command = [
        "-loglevel", "error", "-y", "-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", "0",
        "-offset_x", str(area.x), "-offset_y", str(area.y),
        "-video_size", f"{area.width}x{area.height}", "-i", "desktop",
    ]  # fmt: skip
    if seconds:
        command += [
            "-t", f"{seconds}", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", *TAGS,
        ]  # fmt: skip
    else:
        command += ["-frames:v", "1"]
    code, said = call(ffmpeg, *command, str(out), stopped=stopped, limit=seconds * 3 + 60)
    if code:
        raise DevFlowError(f"the window could not be filmed: {said.strip()[-600:]}")
    return area


def window_area(program: str) -> Area:
    """Where the program's main window is, once it is in front with nothing over it."""
    if sys.platform != "win32":
        raise DevFlowError("filming a window works on Windows only")
    import ctypes
    from ctypes import wintypes

    title, exe = PROGRAMS[program]
    user32: Any = ctypes.WinDLL("user32", use_last_error=True)
    kernel32: Any = ctypes.WinDLL("kernel32", use_last_error=True)
    dwmapi: Any = ctypes.WinDLL("dwmapi")
    for name in ("WindowFromPoint", "GetAncestor", "OpenProcess"):
        library = kernel32 if name == "OpenProcess" else user32
        getattr(library, name).restype = ctypes.c_void_p
    # Real pixels, also when Windows shows everything at 150%.
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    found: list[tuple[int, int, wintypes.RECT]] = []

    def owner(window: int) -> str:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(window), ctypes.byref(pid))
        process = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
        if not process:
            return ""
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        kernel32.QueryFullProcessImageNameW(ctypes.c_void_p(process), 0, path, ctypes.byref(size))
        kernel32.CloseHandle(ctypes.c_void_p(process))
        return path.value.rpartition("\\")[2].lower()

    def each(window: int, _: int) -> bool:
        handle = ctypes.c_void_p(window)
        if user32.IsWindowVisible(handle) and not user32.IsIconic(handle) and owner(window) == exe:
            rect = wintypes.RECT()
            # DWMWA_EXTENDED_FRAME_BOUNDS: without the invisible border for resizing.
            if dwmapi.DwmGetWindowAttribute(handle, 9, ctypes.byref(rect), ctypes.sizeof(rect)):
                user32.GetWindowRect(handle, ctypes.byref(rect))
            size = (rect.right - rect.left) * (rect.bottom - rect.top)
            found.append((size, window, rect))
        return True

    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows(kind(lambda w, p: each(w or 0, p or 0)), None)
    if not found:
        raise DevFlowError(f"no open window of {title}: ask the user to open it, not minimised")
    _, window, rect = max(found, key=lambda f: f[0])
    user32.SetForegroundWindow(ctypes.c_void_p(window))
    time.sleep(0.4)
    left, top = (
        max(rect.left, user32.GetSystemMetrics(76)),
        max(rect.top, user32.GetSystemMetrics(77)),
    )
    right = min(rect.right, user32.GetSystemMetrics(76) + user32.GetSystemMetrics(78))
    bottom = min(rect.bottom, user32.GetSystemMetrics(77) + user32.GetSystemMetrics(79))
    width, height = right - left, bottom - top
    for across in (0.25, 0.5, 0.75):
        for down in (0.25, 0.5, 0.75):
            point = wintypes.POINT(int(left + width * across), int(top + height * down))
            above = user32.WindowFromPoint(point)
            if above is None or owner(user32.GetAncestor(ctypes.c_void_p(above), 2)) != exe:
                raise DevFlowError(
                    f"another window covers {title}: ask the user to bring it to the front"
                )
    return Area(left, top, width, height)
