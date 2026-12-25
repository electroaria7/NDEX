from __future__ import annotations

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtWidgets import QApplication

from ndex_common import manifest
from ndex_common import settings as shared_settings
from ndex_frame.core.models import SourceItem
from ndex_frame.services.cache import PreviewCache
from ndex_frame.services.export_job import ExportItemResult, ExportResult
from ndex_frame.services.presets import PresetStore
from ndex_frame.ui.main_window import MainWindow
from ndex_frame.ui.preset_dialog import ExportCompletionDialog
from ndex_frame.ui.workspace import WorkspaceController, WorkspaceState


class AppFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.temporary.name)
        self.settings: dict[str, dict[str, str]] = {}
        self.store = PresetStore(self.root / "presets-root", self._read_settings, self._write_settings)
        state = WorkspaceState(
            working_frame=self.store.default_frame(),
            output_profile=self.store.default_output(),
        )
        self.controller = WorkspaceController(
            state, preview_cache=PreviewCache(self.root / "cache"),
            settings_writer=lambda _section, _values: None,
        )
        self.window = MainWindow(self.controller, preset_store=self.store)
        self.window.set_interactive_dialogs(False)
        self.addCleanup(self.window.teardown)

    def tearDown(self) -> None:
        self.controller.cancel_export()
        thread = self.controller._export_thread
        if thread is not None:
            thread.wait(5000)
        self.window.teardown()
        self.controller.thread_pool.waitForDone(5000)
        QApplication.processEvents()
        self.temporary.cleanup()

    def _read_settings(self, section: str, defaults: dict[str, str]) -> dict[str, str]:
        values = dict(defaults)
        values.update(self.settings.get(section, {}))
        return values

    def _write_settings(self, section: str, values: dict[str, str]) -> None:
        self.settings.setdefault(section, {}).update(values)

    def _wait_until(self, predicate, *, timeout: float = 20.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            QApplication.processEvents()
            if predicate():
                return
            time.sleep(0.02)
        self.fail("Timed out waiting for application state.")

    def _wait_idle(self) -> None:
        self.controller.thread_pool.waitForDone(5000)
        QApplication.processEvents()

    def test_restore_autosave_updates_selection_and_framing_controls(self):
        saved = self.root / "last.ndexframe"
        self.window.enable_projects(saved)
        for name in ("a.png", "b.png"):
            Image.new("RGB", (72, 48), "red").save(self.root / name)
        self.controller.import_paths([self.root])
        state = self.controller.state
        self._wait_until(lambda: len(state.sources) == 2)
        self.controller.select(state.sources[1].path)
        self.window.scale_spin.setValue(72)
        self.window.x_spin.setValue(.25)
        self._wait_until(lambda: saved.exists() and not self.window._save_timer.isActive())
        self.window.scale_spin.setValue(96)
        self.window.restore_project(saved)
        self._wait_until(lambda: self.window.scale_spin.value() == 72)
        self.assertEqual(self.window.x_spin.value(), .25)
        self.assertEqual(state.selected_path, state.sources[1].path)
        self.assertEqual(self.window.thumbnail_view.currentRow(), 1)

    def test_project_with_a_deleted_photo_opens_the_rest(self):
        folder = self.root / "shoot"
        folder.mkdir()
        for name in ("a.png", "b.png", "c.png"):
            Image.new("RGB", (72, 48), "red").save(folder / name)
        self.controller.import_paths([folder])
        state = self.controller.state
        self._wait_until(lambda: len(state.sources) == 3)
        self.controller.select(state.sources[2].path)
        self.window.scale_spin.setValue(72)
        saved = folder / "layout.ndexframe"
        self.window._save_project(saved)
        (folder / "a.png").unlink()
        self.window.scale_spin.setValue(96)
        self.window.restore_project(saved)
        self.assertIn("1", self.window.statusBar().currentMessage())
        self._wait_until(lambda: len(state.sources) == 2 and self.window.scale_spin.value() == 72)
        self.assertEqual([s.path.name for s in state.sources], ["b.png", "c.png"])
        self.assertEqual(state.selected_path.name, "c.png")
        # The whole folder moved together with its project file.
        moved = self.root / "moved"
        folder.rename(moved)
        self.window.scale_spin.setValue(96)
        self.window.restore_project(moved / "layout.ndexframe")
        self._wait_until(lambda: state.sources and state.sources[0].path.parent.name == "moved"
                         and self.window.scale_spin.value() == 72)
        self.assertEqual([s.path.name for s in state.sources], ["b.png", "c.png"])

    def test_missing_project_photos_can_be_located_left_out_or_cancelled(self):
        from PySide6.QtWidgets import QMessageBox

        class Box:
            Icon, ButtonRole, StandardButton = QMessageBox.Icon, QMessageBox.ButtonRole, QMessageBox.StandardButton
            answers, texts, offered = [], [], []

            def __init__(self, parent):
                self.buttons = {}

            def addButton(self, label, role=None):
                self.buttons[label] = object()
                return self.buttons[label]

            def setText(self, text):
                Box.texts.append(text)

            def exec(self):
                Box.offered.append([k for k in self.buttons if isinstance(k, str)])

            def clickedButton(self):
                return self.buttons.get(Box.answers.pop(0))

            setIcon = setWindowTitle = setInformativeText = lambda self, value: None

        old, new = self.root.resolve() / "old", self.root.resolve() / "new"  # as the importer spells them
        chosen = new / ".." / "new"  # a dialog may spell the folder another way, as on a mapped drive
        old.mkdir()
        for name in ("a.png", "b.png"):
            Image.new("RGB", (72, 48), "red").save(old / name)
        self.controller.import_paths([old])
        state = self.controller.state
        self._wait_until(lambda: len(state.sources) == 2)
        saved = self.root / "layout.ndexframe"
        self.window._save_project(saved)
        old.rename(new)
        self.window.set_interactive_dialogs(True)
        with patch("ndex_frame.ui.main_window.QMessageBox", Box), \
                patch("ndex_frame.ui.main_window.QFileDialog.getExistingDirectory", return_value=str(chosen)) as ask:
            Box.answers = [QMessageBox.StandardButton.Cancel]
            self.window.restore_project(saved)
            self.assertEqual(state.sources[0].path.parent, old)
            self.assertEqual(Box.offered, [["Locate folder…"]])  # nothing left to open without them
            Box.answers = ["Locate folder…"]
            self.window.restore_project(saved)
            self._wait_until(lambda: state.sources and state.sources[0].path.parent == new)
            self.assertEqual(ask.call_count, 1)
            (new / "a.png").unlink()
            Box.answers = ["Locate folder…", "Open the rest"]
            self.window.restore_project(saved)
            self._wait_until(lambda: [s.path.name for s in state.sources] == ["b.png"])
            self.assertEqual(Box.offered[-1], ["Locate folder…", "Open the rest"])
        self.assertIn("2 of 2", Box.texts[0])
        self.assertIn("1 of 2", Box.texts[-1])
        self.window.set_interactive_dialogs(False)

    def test_import_override_preflight_rename_and_export_all(self) -> None:
        source_dir = self.root / "masters"
        output_dir = self.root / "output"
        source_dir.mkdir()
        output_dir.mkdir()
        Image.new("RGB", (60, 80), (12, 34, 56)).save(source_dir / "one.jpg")
        Image.new("RGB", (60, 80), (78, 90, 12)).save(source_dir / "two.jpg")

        self.controller.import_paths([source_dir])
        self._wait_until(lambda: len(self.controller.state.sources) == 2)
        self._wait_idle()

        second = self.controller.state.sources[1]
        self.controller.select(second.path)
        self.window.scale_spin.setValue(90)
        self.window.y_spin.setValue(0.5)

        self.assertTrue(self.controller.state.is_modified(second.path))
        self.assertFalse(self.controller.state.is_modified(self.controller.state.sources[0].path))
        statuses = [self.window.thumbnail_view.item(index).text() for index in range(self.window.thumbnail_view.count())]
        self.assertTrue(any(text.endswith("Modified") or "\nModified" in text for text in statuses))
        self.assertEqual(sum("Modified" in text for text in statuses), 1)

        self.controller.state.output_directory = output_dir
        self.window.sync_output_folder_label()
        counts = self.window.preflight()
        self.assertEqual(counts.exportable, 2)
        self.assertEqual(counts.conflicted, 0)
        self.assertEqual(counts.invalid, 0)

        self.window.confirm_export(collision_policy="rename")
        self._wait_until(lambda: self.window.last_export_result is not None)

        outputs = sorted(output_dir.glob("*.jpg"))
        self.assertEqual([path.name for path in outputs], ["one.jpg", "two.jpg"])
        for path in outputs:
            with Image.open(path) as image:
                self.assertEqual(image.size, (1080, 1440))

        self.assertTrue(self.controller.state.is_modified(second.path))
        statuses = [self.window.thumbnail_view.item(index).text() for index in range(self.window.thumbnail_view.count())]
        self.assertEqual(sum("Exported" in text for text in statuses), 2)
        self.assertFalse(any("Modified" in text for text in statuses))

    def test_preflight_reports_existing_files_as_conflicted_without_overwrite(self) -> None:
        source_dir = self.root / "conflict-masters"
        output_dir = self.root / "conflict-output"
        source_dir.mkdir()
        output_dir.mkdir()
        Image.new("RGB", (60, 80), (9, 8, 7)).save(source_dir / "shot.jpg")
        existing = output_dir / "shot.jpg"
        existing.write_bytes(b"keep-me")

        self.controller.import_paths([source_dir])
        self._wait_until(lambda: len(self.controller.state.sources) == 1)
        self._wait_idle()
        self.controller.state.output_directory = output_dir
        counts = self.window.preflight()

        self.assertEqual(counts.exportable, 0)
        self.assertEqual(counts.conflicted, 1)
        self.assertEqual(counts.invalid, 0)
        self.assertEqual(existing.read_bytes(), b"keep-me")

    def test_preset_combos_load_store_defaults(self) -> None:
        self.assertEqual(self.window.frame_preset_combo.currentText(), "White 3:4")
        self.assertEqual(self.window.output_profile_combo.currentText(), "Instagram Feed HQ")

    def test_export_stays_disabled_without_output_folder(self) -> None:
        self.controller.state.replace_sources(
            [SourceItem(self.root / "one.jpg", 60, 80, True)]
        )
        self.window.refresh_thumbnails()
        self.assertFalse(self.window.export_all_button.isEnabled())
        self.assertFalse(self.window.export_selected_button.isEnabled())

    def test_exported_status_wins_over_modified_after_successful_export(self) -> None:
        source = SourceItem(self.root / "tweaked.jpg", 60, 80, True)
        self.controller.state.replace_sources([source])
        self.controller.select(source.path)
        self.window.scale_spin.setValue(90)
        self.assertTrue(self.controller.state.is_modified(source.path))
        self.assertIn("Modified", self.window.thumbnail_view.item(0).text())
        self.window._export_finished(
            ExportResult(
                1,
                0,
                0,
                False,
                (ExportItemResult(source.path, source.path, "exported"),),
            )
        )
        text = self.window.thumbnail_view.item(0).text()
        self.assertTrue(text.endswith("Exported") or "\nExported" in text)
        self.assertNotIn("Modified", text)
        self.assertTrue(self.controller.state.is_modified(source.path))

    def test_thumbnails_show_exported_and_error_status(self) -> None:
        first = SourceItem(self.root / "one.jpg", 60, 80, True)
        second = SourceItem(self.root / "two.jpg", 60, 80, True)
        self.controller.state.replace_sources([first, second])
        self.window.refresh_thumbnails()
        self.window._export_finished(
            ExportResult(
                1,
                0,
                1,
                False,
                (
                    ExportItemResult(first.path, first.path, "exported"),
                    ExportItemResult(second.path, second.path, "failed", "encode failed"),
                ),
            )
        )
        texts = [self.window.thumbnail_view.item(index).text() for index in range(self.window.thumbnail_view.count())]
        self.assertTrue(any(text.endswith("Exported") or "\nExported" in text for text in texts))
        self.assertTrue(any(text.endswith("Error") or "\nError" in text for text in texts))

    def test_cancel_button_shows_cancelling_ellipsis(self) -> None:
        self.window.cancel_button.show()
        self.window.request_cancel()
        self.assertEqual(self.window.cancel_button.text(), "Stopping…")

    def test_queue_handoff_imports_manifest_files(self) -> None:
        source_dir = self.root / "handoff-masters"
        source_dir.mkdir()
        Image.new("RGB", (32, 32), (10, 20, 30)).save(source_dir / "pick.jpg")
        Image.new("RGB", (32, 32), (40, 50, 60)).save(source_dir / "skip-raw-not-used.jpg")
        handoff = manifest.write_manifest(
            type="select_handoff",
            app="image_manager",
            source=str(source_dir),
            items=[{"path": str(source_dir / "pick.jpg"), "status": "selected"}],
            root=self.root,
        )
        self.window.queue_handoff(handoff)
        self._wait_until(lambda: len(self.controller.state.sources) == 1)
        self._wait_idle()
        self.assertEqual(self.window.handoff_path, handoff)
        self.assertEqual(self.controller.state.sources[0].path.name, "pick.jpg")

    def test_successful_folder_import_writes_frame_last_source(self) -> None:
        source_dir = self.root / "remember-masters"
        source_dir.mkdir()
        Image.new("RGB", (32, 32), (10, 20, 30)).save(source_dir / "shot.jpg")
        local = self.root / "localappdata"
        local.mkdir()
        with patch.dict(os.environ, {"LOCALAPPDATA": str(local)}):
            state = WorkspaceState(
                working_frame=self.store.default_frame(),
                output_profile=self.store.default_output(),
            )
            controller = WorkspaceController(
                state, preview_cache=PreviewCache(self.root / "cache-last-source")
            )
            self.addCleanup(lambda: controller.thread_pool.waitForDone(5000))
            controller.import_paths([source_dir])
            self._wait_until(lambda: len(controller.state.sources) == 1)
            controller.thread_pool.waitForDone(5000)
            QApplication.processEvents()
            stored = shared_settings.get_section("frame")
        self.assertEqual(stored.get("last_source"), str(source_dir.resolve()))

    def test_closing_window_waits_without_blocking_and_delivers_result(self) -> None:
        from ndex_common.report import read_report
        from ndex_common.retry import plan_retry
        from ndex_common.workflow import record_export
        from ndex_frame.services.export_job import run_export

        source_dir = self.root / "close-masters"
        output_dir = self.root / "close-output"
        source_dir.mkdir()
        output_dir.mkdir()
        Image.new("RGB", (20, 20), (1, 2, 3)).save(source_dir / "one.jpg")
        self.controller.import_paths([source_dir])
        self._wait_until(lambda: len(self.controller.state.sources) == 1)
        self._wait_idle()
        self.controller.state.output_directory = output_dir
        self.window.sync_output_folder_label()

        started = threading.Event()
        release = threading.Event()
        recorded = []
        manifests = []
        self.controller.exportFinished.connect(recorded.append)
        self.controller.exportFinished.connect(
            lambda result: manifests.append(record_export(result.source_dir, result.output_dir, result))
        )

        def blocking_export(snapshot, progress, cancel):
            started.set()
            while not cancel.is_cancelled():
                time.sleep(0.02)
            release.wait(5)
            return run_export(snapshot, progress, cancel)

        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "appdata")}), \
                patch("ndex_frame.ui.workspace.run_export", side_effect=blocking_export):
            self.window.confirm_export(collision_policy="rename")
            self._wait_until(started.is_set)
            thread = self.controller._export_thread
            self.assertIsNotNone(thread)
            self.assertTrue(thread.isRunning())
            self.window.show()
            before = time.monotonic()
            try:
                self.window.close()
                self.assertLess(time.monotonic() - before, 0.5)
                self.assertTrue(self.window.isVisible())
                self.assertTrue(thread.isRunning())
            finally:
                release.set()
            self._wait_until(lambda: not self.window.isVisible())
            self.assertEqual(len(recorded), 1)
            self.assertTrue(recorded[0].cancelled)
            self.assertIsNone(self.controller._export_thread)
            self.assertTrue(manifests[0].is_file())
            report = read_report(manifests[0])
            self.assertTrue(report.cancelled)
            self.assertEqual(plan_retry(report).paths, ((source_dir / "one.jpg").resolve(),))

    def test_completion_dialog_lists_counts_and_open_folder(self) -> None:
        dialog = ExportCompletionDialog(ExportResult(2, 1, 3, True, ()), 4, self.root / "output")
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.summary_label.text(), "Export stopped — 2 of 10 exported")
        self.assertEqual(dialog.windowTitle(), "Export stopped — 2 of 10 exported")
        self.assertEqual(dialog.open_folder_button.text(), "Open Output Folder")
        self.assertTrue(dialog.job_results_button.isHidden())

    def test_export_worker_exception_releases_thread_and_reports_failure(self) -> None:
        self.controller.state.sources = [SourceItem(self.root / "a.jpg", 20, 20, True)]
        self.controller.state.output_directory = self.root
        failures = []
        self.controller.exportAborted.connect(failures.append)
        with patch("ndex_frame.ui.workspace.run_export", side_effect=RuntimeError("worker interrupted")):
            self.controller.start_export()
            self._wait_until(lambda: self.controller._export_thread is None)
        self.assertEqual(failures, ["worker interrupted"])

    def test_cancelled_files_are_not_counted_twice_in_completion_summary(self) -> None:
        result = ExportResult(0, 0, 1, True, (
            ExportItemResult(self.root / "a.jpg", self.root / "output.jpg", "failed", "not run: cancelled"),
        ))
        self.window._export_finished(result)
        self.assertEqual(self.window._last_completion_dialog.summary_label.text(),
                         "Export stopped — 0 of 1 exported")
        self.assertEqual(self.window._source_export_status[self.root / "a.jpg"], "Cancelled")
        self.assertEqual(self.window._status_for(self.root / "a.jpg"), "Cancelled")


if __name__ == "__main__":
    unittest.main()
