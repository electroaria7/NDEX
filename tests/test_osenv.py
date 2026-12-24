from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ndex_common import launch, osenv


class PlatformTests(unittest.TestCase):
    def test_linux_data_follows_xdg_and_the_override_wins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.object(osenv.sys, "platform", "linux"):
            with patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
                os.environ.pop("LOCALAPPDATA", None)
                self.assertEqual(osenv.local_data_candidates(), [Path(tmp)])
                os.environ["LOCALAPPDATA"] = str(Path(tmp) / "override")
                self.assertEqual(osenv.local_data_candidates()[0], Path(tmp) / "override")
            with patch.dict(os.environ, {"XDG_DATA_HOME": "relative"}):
                os.environ.pop("LOCALAPPDATA", None)
                self.assertEqual(osenv.local_data_candidates(), [Path.home() / ".local" / "share"])

    def test_linux_packages_find_programs_without_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            launcher, one = Path(tmp) / "NDEX_Launcher", Path(tmp) / "NDEX_One"
            launcher.touch()
            one.touch()
            with patch.object(osenv, "WINDOWS", False), \
                    patch.object(launch.sys, "frozen", True, create=True), \
                    patch.object(launch.sys, "executable", str(launcher)):
                found = launch._find_executable("NDEX_One.exe")
            self.assertTrue(found and found.samefile(one))

    def test_x11_wheel_buttons_match_windows_direction(self) -> None:
        event = lambda num, delta: osenv.wheel_delta(SimpleNamespace(num=num, delta=delta))
        self.assertEqual([event(4, 0), event(5, 0), event("??", 240)], [120, -120, 240])

    def test_linux_file_dialogs_list_uppercase_camera_files(self) -> None:
        with patch.object(osenv, "WINDOWS", False):
            self.assertEqual(osenv.any_case("RAW (*.cr3 *.arw)"), "RAW (*.cr3 *.CR3 *.arw *.ARW)")
