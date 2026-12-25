from __future__ import annotations

import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import MagicMock, patch

from ndex_common.report import JobItem, JobReport
from ndex_launcher.main import COMPACT_LAYOUT_WIDTH, LauncherApp, uses_compact_card_layout
from ndex_launcher.state import StepState


class LauncherLayoutTests(unittest.TestCase):
    def _steps(self, **overrides):
        fields = {
            "description": "Copy camera files into the date-based library.",
            "last_folder": "C:/" + "long photo folder/" * 25,
            "launch_args": ["--continue"],
        }
        fields.update(overrides)
        return [StepState(key=str(i), title=f"{i}. Backup", **fields) for i in range(5)]

    def _assert_cards_fit(self, app) -> None:
        canvas_height = app._canvas.winfo_height()
        overflow = app._body.winfo_reqheight() > canvas_height
        self.assertEqual(bool(app._scrollbar.winfo_manager()), overflow)
        for card in app._cards.values():
            for button in (w for w in card.winfo_children()[-1].winfo_children() if isinstance(w, ttk.Button)):
                app._reveal_focused_control(SimpleNamespace(widget=button))
                app.update_idletasks()
                self.assertTrue(button.winfo_ismapped())
                self.assertGreaterEqual(button.winfo_rooty(), app._canvas.winfo_rooty())
                self.assertLessEqual(
                    button.winfo_rooty() + button.winfo_height(),
                    app._canvas.winfo_rooty() + canvas_height,
                )

    def test_every_card_action_is_reachable_at_default_and_minimum_size(self) -> None:
        with patch("ndex_launcher.main.gather_workflow_state", return_value=self._steps()):
            app = LauncherApp()
            self.addCleanup(app.destroy)
            for size in ("880x520", "1040x620", "1200x560"):
                with self.subTest(size=size):
                    app.geometry(size)
                    app.refresh_status()
                    app.update()
                    self._assert_cards_fit(app)
                    footer = app.grid_slaves(row=2)[0]
                    self.assertLessEqual(footer.winfo_y() + footer.winfo_height(), app.winfo_height())
                    self.assertGreater(footer.winfo_height(), 1)

    def test_scrolling_remains_a_fallback_when_the_window_is_too_short(self) -> None:
        with patch("ndex_launcher.main.gather_workflow_state", return_value=self._steps()):
            app = LauncherApp()
            self.addCleanup(app.destroy)
            app.minsize(300, 200)
            app.geometry("880x300")
            app.refresh_status()
            app.update()
            self.assertGreater(app._body.winfo_reqheight(), app._canvas.winfo_height())
            self.assertTrue(app._scrollbar.winfo_manager())
            button = list(app._cards.values())[-1].winfo_children()[-1].winfo_children()[-1]
            app._reveal_focused_control(SimpleNamespace(widget=button))
            app.update()
            self.assertGreaterEqual(button.winfo_rooty(), app._canvas.winfo_rooty())

    def test_refreshing_shorter_cards_restores_them_from_an_old_scroll_position(self) -> None:
        with patch("ndex_launcher.main.gather_workflow_state", return_value=self._steps(
            description="A longer workflow explanation. " * 40,
        )) as gather:
            app = LauncherApp()
            self.addCleanup(app.destroy)
            app.geometry("880x520")
            app.update()
            app._canvas.yview_moveto(1.0)
            app.update()
            self.assertGreater(app._canvas.canvasy(0), app._canvas.winfo_height())
            gather.return_value = self._steps(description="Short", last_folder="", launch_args=["--open"])
            app.refresh_status()
            app.update()
            self.assertTrue(app._body.winfo_ismapped())
            scrollregion = tuple(float(value) for value in app._canvas.cget("scrollregion").split())
            self.assertEqual(scrollregion[3], max(app._body.winfo_reqheight(), app._canvas.winfo_height()))
            self._assert_cards_fit(app)

    def test_compact_layout_accounts_for_the_available_heading_width(self) -> None:
        self.assertGreater(COMPACT_LAYOUT_WIDTH, 880)
        self.assertTrue(uses_compact_card_layout(COMPACT_LAYOUT_WIDTH - 1))
        self.assertFalse(uses_compact_card_layout(COMPACT_LAYOUT_WIDTH))
        self.assertFalse(uses_compact_card_layout(1040))
        self.assertTrue(uses_compact_card_layout(1040, required_width=1200))

    def test_creates_five_workflow_cards(self) -> None:
        app = LauncherApp()
        self.addCleanup(app.destroy)
        app.update_idletasks()

        self.assertEqual(
            list(app._cards),
            ["ndex_one", "image_manager", "auto_selector", "raw", "frame"],
        )

    def test_one_row_layout_is_used_when_all_headings_fit(self) -> None:
        app = LauncherApp()
        self.addCleanup(app.destroy)
        # Windows caps a window near the screen size unless maxsize says otherwise.
        app.maxsize(1600, 900)
        for size in ("1280x620", "1440x680"):
            with self.subTest(size=size):
                app.geometry(size)
                app.update()
                self.assertEqual(app.winfo_width(), int(size.split("x")[0]))
                rows = {int(card.grid_info()["row"]) for card in app._cards.values()}
                columns = [int(app._cards[key].grid_info()["column"]) for key in app._cards]
                self.assertEqual(rows, {0})
                self.assertEqual(columns, [0, 2, 4, 6, 8])
                self.assertEqual(len(app._arrows), 4)

    def test_below_the_threshold_uses_compact_grid_without_arrows(self) -> None:
        app = LauncherApp()
        self.addCleanup(app.destroy)
        app.update_idletasks()
        app._apply_card_layout(COMPACT_LAYOUT_WIDTH - 1)

        positions = [
            (int(app._cards[key].grid_info()["row"]), int(app._cards[key].grid_info()["column"]))
            for key in app._cards
        ]
        self.assertEqual(positions, [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1)])
        self.assertEqual(app._arrows, [])

    def test_large_fonts_reflow_cards_and_keep_titles_and_actions_reachable(self) -> None:
        original_init = tk.Tk.__init__

        def scaled_init(root, *args, **kwargs):
            original_init(root, *args, **kwargs)
            root.original_scaling = root.tk.call("tk", "scaling")
            root.tk.call("tk", "scaling", 2.0)

        with patch.object(tk.Tk, "__init__", scaled_init):
            app = LauncherApp()

        def cleanup():
            app.tk.call("tk", "scaling", app.original_scaling)
            app.destroy()

        self.addCleanup(cleanup)
        app.geometry("880x520")
        app.update()
        self.assertTrue(app._compact_layout)
        for number, title in app._card_headings.values():
            self.assertGreaterEqual(number.winfo_width(), number.winfo_reqwidth())
            self.assertGreaterEqual(title.winfo_width(), title.winfo_reqwidth())
        self._assert_cards_fit(app)

    def test_wide_window_does_not_stretch_card_content_apart(self) -> None:
        app = LauncherApp()
        self.addCleanup(app.destroy)
        app.geometry("1200x800")
        app.update()
        for card in app._cards.values():
            self.assertLess(card.winfo_height(), app._canvas.winfo_height() - 100)


class CardWordingTests(unittest.TestCase):
    def _labels(self, widget):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, ttk.Label):
                found.append(child)
            found.extend(self._labels(child))
        return found

    def _app_with(self, steps):
        with patch("ndex_launcher.main.gather_workflow_state", return_value=steps):
            app = LauncherApp()
        self.addCleanup(app.destroy)
        app.update()
        return app

    def test_card_shows_the_folder_name_and_keeps_the_path_for_the_tooltip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "2026-10-10 Trip"
            folder.mkdir()
            step = StepState(key="ndex_one", title="1. Backup", description="d",
                             last_folder=str(folder), launch_args=["--continue"])
            app = self._app_with([step])
            texts = [label.cget("text") for label in self._labels(app._cards["ndex_one"])]
        self.assertIn("Last: 2026-10-10 Trip", texts)
        self.assertFalse(any(tmp in text for text in texts))
        self.assertEqual(step.status_tooltip, str(folder))

    def test_continue_cards_offer_start_fresh(self) -> None:
        step = StepState(key="ndex_one", title="1. Backup", description="d", launch_args=["--continue"])
        app = self._app_with([step])
        buttons = [w.cget("text") for w in app._cards["ndex_one"].winfo_children()[-1].winfo_children()]
        self.assertEqual(buttons, ["Continue", "Start Fresh"])

    def test_problem_results_use_the_danger_style(self) -> None:
        bad = JobReport(manifest_path=Path("b.json"), type="backup", app="ndex_one",
                        created_at="2026-10-10T08:30:00Z", counts={"copied": 2, "failed": 1})
        good = JobReport(manifest_path=Path("g.json"), type="backup", app="ndex_one",
                         created_at="2026-10-10T08:30:00Z", counts={"copied": 2})
        for report, style in ((bad, "CardDanger.TLabel"), (good, "CardMuted.TLabel")):
            with self.subTest(style=style):
                step = StepState(key="ndex_one", title="1. Backup", description="d", last_result=report)
                app = self._app_with([step])
                styles = {str(l.cget("style")): l.cget("text") for l in self._labels(app._cards["ndex_one"])}
                self.assertIn(style, styles)
                self.assertEqual(styles[style].startswith("\u26a0"), report is bad)

    def test_tagline_and_settings_footer_wording(self) -> None:
        app = self._app_with([])
        texts = [label.cget("text") for label in self._labels(app)]
        self.assertIn("Start with 01 Backup. Each step hands its folder to the next.", texts)
        footer = app.grid_slaves(row=2)[0]
        self.assertIn("Settings", [w.cget("text") for w in footer.winfo_children() if isinstance(w, ttk.Button)])
        self.assertFalse(any(text.startswith("Shared settings:") for text in texts))


class RetryInAppTests(unittest.TestCase):
    def test_the_launcher_opens_the_owning_app_at_that_job(self) -> None:
        app = LauncherApp()
        self.addCleanup(app.destroy)
        report = JobReport(
            manifest_path=Path("C:/m/backup-1.json"),
            type="backup",
            app="ndex_one",
            created_at="2026-09-02T10:15:00Z",
            items=(JobItem(path="E:/DCIM/a.CR3", status="failed"),),
        )
        with patch("ndex_launcher.main.launch_app", return_value=True) as launch:
            app.retry_in_app(report)
        launch.assert_called_once_with("ndex_one", ["--open", "--retry", str(Path("C:/m/backup-1.json"))])



if __name__ == "__main__":
    unittest.main()


class LauncherLanguageTests(unittest.TestCase):
    def test_preferences_save_snapshot_and_preserve_other_sections(self):
        from ndex_common import i18n, performance, settings, preview_cache
        from ndex_launcher.preferences import Preferences
        self.addCleanup(i18n.init, "test", "en")
        self.addCleanup(setattr, performance, "current", performance.current)
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"LOCALAPPDATA": tmp}):
            settings.update_section("image_manager", {"grid_size": "large"})
            settings.update_section("shared", {"other": 7})
            app = LauncherApp()
            self.addCleanup(app.destroy)
            app.update()
            dialog = Preferences(app, app._settings_saved)
            app.update()
            dialog.fill(dict(performance.DEFAULTS, mode="eco", edge=2048, threads=1,
                             device="CPU", prefetch=False, fine=True))
            dialog.parent_choice = tmp
            dialog.cache_path = preview_cache.location(tmp)
            dialog.save()
            performance.initialize()
            self.assertEqual(preview_cache.location(), preview_cache.location(tmp))
            self.assertEqual(performance.current.threads, 1)
            self.assertEqual(performance.current.edge, 2048)
            self.assertEqual(performance.current.device, "CPU")
            self.assertFalse(performance.current.prefetch)
            self.assertTrue(performance.current.fine)
            self.assertEqual(settings.get_section("image_manager")["grid_size"], "large")
            self.assertEqual(settings.get_section("shared")["other"], 7)

    def test_device_test_runs_raw_apart_and_explains_every_outcome(self):
        import subprocess
        import sys
        from ndex_common import i18n, launch
        from ndex_launcher import maintenance
        from ndex_launcher.preferences import Preferences, describe_check
        self.addCleanup(i18n.init, "test", "en")
        report = {"ok": True, "device": "GPU", "seconds": .31, "cpu_seconds": .54, "difference": 1,
                  "skipped": ["CUDA: out of memory"]}
        self.assertEqual(describe_check(report),
                         "Intel GPU: OK · test frame 0.31 s, CPU 0.54 s\nNot available: NVIDIA CUDA")
        self.assertEqual(describe_check({"ok": True, "device": "CPU", "seconds": .25}), "CPU: OK · test frame 0.25 s")
        self.assertIn("up to 300 levels", describe_check({"ok": False, "device": "CUDA", "difference": 300}))
        self.assertIn("NVIDIA CUDA", describe_check({"ok": False, "device": "CUDA", "difference": 300}))
        self.assertEqual(describe_check({"ok": False, "error": "CUDA: no device"}), "Test failed · CUDA: no device")
        self.assertIn("exit code 132", describe_check({"ok": False, "exit": 132}))

        def stand_in(script):  # a process in place of NDEX RAW; its last argument is the report file
            return lambda app, arguments: ([sys.executable, "-c", script, *arguments], None)
        write = "import json, pathlib, sys; pathlib.Path(sys.argv[-1]).write_text(json.dumps(%r))"
        started = []
        with patch.object(launch, "command", stand_in(write % {"ok": True, "device": "CPU", "seconds": .2})):
            self.assertEqual(maintenance.check_device("CPU", started.append)["device"], "CPU")
        self.assertEqual(len(started), 1)
        with patch.object(launch, "command", stand_in("import sys; sys.exit(7)")):  # ended without a report
            self.assertEqual(maintenance.check_device("GPU"), {"ok": False, "exit": 7})
        with patch.object(launch, "command", stand_in(write % ["not", "a", "report"])):
            self.assertEqual(maintenance.check_device("GPU"), {"ok": False, "exit": 0})
        with patch.object(launch, "command", stand_in("import time; time.sleep(60)")):
            with self.assertRaises(subprocess.TimeoutExpired):
                maintenance.check_device("GPU", started.append, timeout=.5)
        self.assertIsNotNone(started[-1].returncode)  # the stuck process was ended
        with patch.object(launch, "command", return_value=None), self.assertRaises(FileNotFoundError):
            maintenance.check_device("GPU")

        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"LOCALAPPDATA": tmp}):
            app = LauncherApp()
            self.addCleanup(app.destroy)
            app.update()
            dialog = Preferences(app, app._settings_saved)
            box, devices = dialog.inputs["device"]
            box.current(devices.index("GPU"))  # tested as shown, without saving

            def wait():
                deadline = time.time() + 10
                while dialog.test_poll is not None and time.time() < deadline:
                    app.update()
                    time.sleep(.01)
                return dialog.test_result.cget("text")
            with patch.object(maintenance, "check_device", return_value=report) as check:
                dialog.test.invoke()
                self.assertTrue(dialog.test.instate(["disabled"]))
                self.assertIn("Intel GPU: OK", wait())
            self.assertEqual(check.call_args.args[0], "GPU")
            self.assertTrue(dialog.test.instate(["!disabled"]))
            for error, text in ((FileNotFoundError("NDEX RAW"), "NDEX RAW was not found."),
                                (subprocess.TimeoutExpired("raw", 180), "The test did not finish in time.")):
                with patch.object(maintenance, "check_device", side_effect=error):
                    dialog.test.invoke()
                    self.assertEqual(wait(), text)
            process = SimpleNamespace(kill=MagicMock())
            dialog.test_process = process
            dialog.destroy()
            process.kill.assert_called_once()

    def test_selector_lists_system_default_first_and_saves_choice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"LOCALAPPDATA": tmp}):
            app = LauncherApp()
            self.addCleanup(app.destroy)
            codes = [code for code, _label in app._language_choices()]
            self.assertEqual(codes[:2], ["system", "en"])
            self.assertIn("ko", codes)
            self.assertEqual(app.language_combo.current(), 0)
            app.language_combo.current(codes.index("ko"))
            app._on_language_selected()
            from ndex_common import i18n

            self.assertEqual(i18n.configured_language(), "ko")
            self.addCleanup(i18n.init, "test", "en")
            self.assertEqual(i18n.current_language(), "ko")
            self.assertIn("다시", app._language_note.get())
            self.assertEqual(app.language_combo.get(), "한국어")
            app.language_combo.current(codes.index("en"))
            with patch("ndex_launcher.main.i18n.set_language", side_effect=OSError("full")), \
                    patch("ndex_launcher.main.messagebox.showerror") as error:
                app._on_language_selected()
                error.assert_called_once()
            self.assertEqual(app.language_combo.get(), "한국어")
            app._on_language_selected()
            app.language_combo.current(codes.index("en"))
            app._on_language_selected()
            self.assertEqual(i18n.current_language(), "en")
            self.assertEqual(len(app._cards), 5)
