"""The few places where Windows and Linux differ, shared by every app."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

WINDOWS = os.name == "nt"
EXIFTOOL_NAME = "exiftool.exe" if WINDOWS else "exiftool"
# X11 reports the wheel as mouse buttons before Tk 8.7.
WHEEL_EVENTS = ("<MouseWheel>",) if sys.platform in ("win32", "darwin") else (
    "<MouseWheel>", "<Button-4>", "<Button-5>")


def local_data_candidates() -> list[Path]:
    """Per-user data roots, best first. ``LOCALAPPDATA`` overrides any platform."""
    override = os.environ.get("LOCALAPPDATA")
    roots = [Path(override)] if override else []
    if sys.platform.startswith("linux"):
        xdg = os.environ.get("XDG_DATA_HOME", "")
        # The XDG specification says to ignore a relative value.
        roots.append(Path(xdg) if os.path.isabs(xdg) else Path.home() / ".local" / "share")
    else:
        roots.append(Path.home() / "AppData" / "Local")
    return roots


def executable_name(name: str) -> str:
    return name if WINDOWS else name.removesuffix(".exe")


def open_path(path: Path | str) -> None:
    """Open a file or folder in its default desktop application. Raises OSError."""
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606
    else:
        command = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([command, str(path)], close_fds=True)


def any_case(file_filter: str) -> str:
    """Also list ``IMG.CR3`` for ``*.cr3``: Linux file dialogs may match case."""
    if WINDOWS:
        return file_filter
    return re.sub(r"\*\.(\w+)", lambda match: f"{match[0]} *.{match[1].upper()}", file_filter)


def wheel_delta(event) -> int:
    """Wheel movement in Windows units: 120 per notch, positive upwards."""
    return {4: 120, 5: -120}.get(event.num, 0) or int(event.delta or 0)
