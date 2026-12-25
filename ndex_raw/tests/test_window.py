from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image
from PySide6.QtWidgets import QApplication, QPushButton

from ndex_common.manifest import handoff_files, load_manifest
from ndex_raw.canvas import drag_crop, fit_crop
from ndex_raw.engine import Edit, decode_ai, export
from ndex_raw.inspect_detail import DetailDialog
from ndex_raw.recipes import read_recipe, recipe_path, save_recipe
from ndex_raw.tests.sensor import needs_exiftool, write_dng
from ndex_raw.window import Window


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        warnings = patch("ndex_raw.window.QMessageBox.warning")
        self.warning = warnings.start()
        self.addCleanup(warnings.stop)
        self.first = self.root / "a.dng"
        write_dng(self.first, lens="Zoom 24-70mm", focal=24)
        write_dng(self.root / "b.dng", lens="Zoom 24-70mm", focal=56, aperture=8)
        (self.root / "a.jpg").write_bytes(b"ignored")
        self.w = Window()
        self.addCleanup(self.w.close)
        self.w.open_paths([self.root, self.first])
        self.settle()

    def settle(self):
        deadline = time.monotonic() + 15
        while self.w.task and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.005)
        self.assertIsNone(self.w.task)
        self.warning.assert_not_called()

    def test_edit_panel_shows_every_tab_and_correction_button(self):
        self.w.show()
        self.app.processEvents()
        bar = self.w.tabs.tabBar()
        self.assertLessEqual(bar.tabRect(bar.count() - 1).right(), self.w.tabs.width())
        first, second = (self.w.lens_buttons[key] for key in ("distortion", "chromatic_aberration"))
        self.assertGreaterEqual(second.y(), first.y() + first.height())
        presets = [button.text() for button in self.w.findChildren(QPushButton, "preset")]
        self.assertFalse([text for text in presets if "&" in text.replace("&&", "")])

    def test_compare_cycle_keeps_edit_and_switches_to_split(self):
        before = self.w.edit
        for divider in (1., 0., .5):
            self.w.cycle_compare()
            self.settle()
            self.assertFalse(self.w.canvas.before.isNull())
            self.assertEqual(self.w.canvas.divider, divider)
            self.assertEqual(self.w.edit, before)

    def test_multi_sync_filter_and_recovery(self):
        w = self.w
        w.sliders["exposure"].setValue(20)
        w.strip.item(1).setSelected(True)
        self.assertEqual(w.strip.selected_paths(), w.paths)
        with patch("ndex_raw.dialogs.groups", return_value=["light"]):
            w.sync_button.click()
        self.settle()
        other = recipe_path(w.paths[1])
        self.assertEqual(read_recipe(other), Edit(exposure=1))
        self.assertEqual(w.strip.selected_paths(), w.paths)
        w.revert_button.click()
        self.settle()
        self.assertFalse(other.exists())
        self.assertEqual(w.edit, Edit(exposure=1))
        w.strip.ratings = {1: (4, True)}
        w.rating.setCurrentIndex(4)
        self.assertEqual(w.strip.selected_paths(), [w.paths[1]])

    def test_native_histogram_pan_and_overlays(self):
        from PySide6.QtCore import QPointF
        import numpy as np
        from ndex_raw import engine, inspection

        w = self.w
        w.commit(Edit(angle=5, crop=(.1, .1, .8, .8), warmth=12))
        w.zoom.click()
        self.settle()
        self.assertTrue(w.canvas.native)
        expected = engine.render(w.original, w.edit, lens=w.equipment.optics, iso=w.equipment.iso)
        self.assertEqual(w.canvas.after, engine.as_qimage(expected))
        for c, curve in enumerate(w.histogram.counts):
            np.testing.assert_array_equal(curve, np.bincount(expected[..., c].ravel(), minlength=256))
        w.show_light.click()
        w.show_dark.click()
        self.settle()
        self.assertEqual(w.canvas.after, inspection.inspect_pixels(expected.copy(), True, True)[0])
        w.canvas.after = engine.as_qimage(np.zeros((1800, 2400, 3), np.uint8))
        w.canvas.pan = QPointF(5000, -5000)
        area = w.canvas.area()
        self.assertAlmostEqual(area.left(), 0)
        self.assertAlmostEqual(area.bottom(), w.canvas.height())
        self.assertEqual(area.width()*w.canvas.devicePixelRatioF(), 2400)
        w.tabs.setCurrentIndex(1)
        self.settle()
        self.assertFalse(w.canvas.native or w.zoom.isChecked())

    def test_grading_undo_and_band_switch(self):
        w = self.w
        w.tabs.setCurrentIndex(2)
        w.grading.curve[1][0].setValue(18)
        w.grading.band.setCurrentIndex(3)
        w.grading.hsl[0][0].setValue(30)
        self.settle()
        self.assertEqual(w.edit.hsl[3], (30, 0, 0))
        w.undo.click()
        self.settle()
        self.assertEqual(w.edit, Edit(curve=(0, 18, 0)))
        w.switch_crop()
        self.assertTrue(w.canvas.cropping)
        self.settle()

    def test_mask_draw_adjust_and_reopen(self):
        w = self.w
        w.tabs.setCurrentIndex(3)
        self.settle()
        w.canvas.drawn.emit("linear", ((.2, .1), (.5, .8)))
        w.local.controls["exposure"][0].setValue(22)
        self.settle()
        self.assertEqual(w.edit.masks[0].exposure, 1.1)
        w.next.click()
        self.settle()
        self.assertFalse(w.edit.masks)
        w.prev.click()
        self.settle()
        self.assertEqual(w.edit.masks[0].exposure, 1.1)
        w.local.remove.click()
        self.assertFalse(w.edit.masks)
        w.undo.click()
        self.settle()
        self.assertEqual(len(w.edit.masks), 1)

    def test_change_photo_undo_comparison_and_restore(self):
        w = self.w
        self.assertEqual(len(w.paths), 2)
        self.assertEqual(w.canvas.after.width(), 128)
        slider = w.sliders["exposure"]
        slider.setSliderDown(True)
        for value in (5, 8, 20):
            slider.setValue(value)
        slider.setSliderDown(False)
        self.assertEqual(w.edit.exposure, 1)
        w.undo.click()
        self.assertEqual(w.edit, Edit())
        w.redo.click()
        w.compare.click()
        self.settle()
        self.assertNotEqual(w.canvas.before, w.canvas.after)
        w.tabs.setCurrentIndex(1)
        w.ratios.setCurrentIndex(3)
        w.apply_ratio(3)
        w.straighten(2.4)
        w.tabs.setCurrentIndex(0)
        self.settle()
        self.assertEqual(w.canvas.after.width(), 77)
        edited = w.edit
        w.reset.click()
        self.assertFalse(w.canvas.locked)
        self.assertEqual(w.edit, Edit())
        w.undo.click()
        w.next.click()
        self.settle()
        self.assertEqual(w.edit, Edit())
        self.assertEqual(read_recipe(recipe_path(self.first)), edited)
        w.prev.click()
        self.settle()
        self.assertEqual(w.edit, edited)
        self.assertEqual(w.canvas.after.width(), 77)

    @patch("ndex_raw.window.launch_app", return_value=True)
    def test_frame_receives_only_rendered_master(self, launch):
        self.w.sliders["saturation"].setValue(-100)
        target = self.root / "corrected.png"
        self.w.save_to(target, frame=True)
        self.settle()
        launch.assert_called_once()
        name, args = launch.call_args.args
        self.assertEqual(name, "frame")
        self.assertEqual(args[:2], ["--open", "--handoff"])
        self.assertEqual(handoff_files(load_manifest(Path(args[2]))), [target])
        with Image.open(target) as output:
            self.assertEqual(output.size, (128, 96))
            self.assertEqual(len(set(output.convert("RGB").getpixel((10, 20)))), 1)

    def test_fixed_ratio_crop_stays_inside_source(self):
        area = fit_crop(4/5, 3/2)
        for corner in ("ne", "nw", "se", "sw", None):
            for delta in (-2, .1, 3):
                crop = drag_crop(area, corner, delta, -delta, locked=True)
                Edit(crop=crop)
                self.assertAlmostEqual(crop[2] / crop[3] * 1.5, .8)

    @needs_exiftool
    def test_lens_switches_compare_undo_and_reopen_are_photo_specific(self):
        w = self.w
        distortion = w.lens_buttons["distortion"]
        vignetting = w.lens_buttons["vignetting"]
        ca = w.lens_buttons["chromatic_aberration"]
        self.assertFalse(distortion.isEnabled() or vignetting.isEnabled() or ca.isEnabled())
        path = self.root / "optics.dng"
        write_dng(path, make="Canon", model="Canon EOS R", lens="EF24-70mm f/2.8L II USM", focal=24)
        w.open_paths([path])
        self.settle()
        self.assertEqual(w.lens_source.text(), "Lensfun")
        self.assertTrue(distortion.isChecked() and vignetting.isChecked() and ca.isChecked())
        for button in w.detail_buttons.values():
            button.click()
        w.compare.click()
        self.settle()
        self.assertNotEqual(w.canvas.after, w.canvas.before)
        distortion.click()
        ca.click()
        vignetting.click()
        self.settle()
        self.assertEqual(w.canvas.after, w.canvas.before)
        w.undo.click()
        self.settle()
        self.assertTrue(vignetting.isChecked())
        self.assertFalse(distortion.isChecked())
        self.assertFalse(ca.isChecked())
        w.open_paths([self.first])
        self.settle()
        self.assertFalse(vignetting.isEnabled())
        w.open_paths([path])
        self.settle()
        self.assertEqual(w.edit, Edit(distortion=False, chromatic_aberration=False, denoise=False, sharpen=False))
        self.assertTrue(vignetting.isChecked())
        self.assertFalse(distortion.isChecked())
        self.assertFalse(ca.isChecked())
        w.reset.click()
        self.settle()
        self.assertTrue(ca.isChecked())

    def test_axial_correction_without_lens_profile_toggle_undo_and_reopen(self):
        path = self.root / "fringes.dng"
        write_dng(path, fringes=True)
        w = self.w
        w.open_paths([path, self.first])
        self.settle()
        button = w.lens_buttons["axial_aberration"]
        self.assertTrue(button.isEnabled() and button.isChecked())
        self.assertFalse(w.lens_buttons["chromatic_aberration"].isEnabled())
        for switch in w.detail_buttons.values():
            switch.click()
        w.compare.click()
        self.settle()
        self.assertNotEqual(w.canvas.after, w.canvas.before)
        button.click()
        self.settle()
        self.assertEqual(w.canvas.after, w.canvas.before)
        w.undo.click()
        self.settle()
        self.assertTrue(button.isChecked())
        w.redo.click()
        self.settle()
        w.next.click()
        self.settle()
        self.assertTrue(button.isChecked())
        w.prev.click()
        self.settle()
        self.assertFalse(button.isChecked())
        w.reset.click()
        self.settle()
        self.assertTrue(button.isChecked())

    def test_auto_detail_iso_original_compare_undo_presets_and_photo_switch(self):
        source = self.root / "high-iso.dng"
        write_dng(source, iso=6400, noisy=True)
        w = self.w
        w.open_paths([source, self.first])
        self.settle()
        self.assertEqual(w.detail_source.text(), "ISO 6400")
        denoise, sharpen = w.detail_buttons["denoise"], w.detail_buttons["sharpen"]
        self.assertTrue(denoise.isChecked() and sharpen.isChecked())
        w.compare.click()
        self.settle()
        automatic = w.canvas.after
        self.assertNotEqual(automatic, w.canvas.before)
        # The demosaiced step also has some colour fringing. Isolate detail.
        w.lens_buttons["axial_aberration"].click()
        self.settle()
        detail_only = w.canvas.after
        denoise.click()
        self.settle()
        self.assertNotEqual(detail_only, w.canvas.after)
        self.assertNotEqual(w.canvas.before, w.canvas.after)
        sharpen.click()
        self.settle()
        self.assertEqual(w.canvas.before, w.canvas.after)
        w.undo.click()
        self.settle()
        self.assertTrue(sharpen.isChecked())
        self.assertFalse(denoise.isChecked())
        w.redo.click()
        self.settle()
        w.findChildren(QPushButton, "preset")[1].click()
        self.settle()
        self.assertFalse(w.edit.sharpen or w.edit.denoise)
        w.next.click()
        self.settle()
        self.assertNotIn("6400", w.detail_source.text())
        self.assertTrue(denoise.isChecked() and sharpen.isChecked())
        w.prev.click()
        self.settle()
        self.assertFalse(denoise.isChecked() or sharpen.isChecked())
        w.reset.click()
        self.settle()
        self.assertEqual(w.canvas.after, automatic)

    def test_ai_run_once_adjust_compare_and_reopen(self):
        path = self.root / "sensor.dng"
        write_dng(path, noisy=True, iso=6400)
        w = self.w
        w.open_paths([path, self.first])
        self.settle()
        with patch("ndex_raw.window.engine.decode_ai", wraps=decode_ai) as run:
            self.assertFalse(w.ai_button.isChecked() or w.ai_compare.isEnabled())
            w.ai_button.click()
            self.settle()
            self.assertTrue(w.ai_button.isChecked() and w.ai_compare.isEnabled())
            self.assertFalse(w.detail_buttons["denoise"].isEnabled())
            self.assertEqual(w.ai_slider.value(), w.neural.amount)
            automatic = w.canvas.after
            w.ai_slider.setValue(15)
            self.settle()
            self.assertEqual(w.edit.ai_amount, 15)
            self.assertNotEqual(automatic, w.canvas.after)
            w.undo.click()
            self.settle()
            self.assertTrue(w.ai_auto.isChecked())
            self.assertEqual(w.canvas.after, automatic)
            w.ai_button.click()
            self.settle()
            self.assertTrue(w.detail_buttons["denoise"].isChecked())
            w.ai_button.click()
            self.settle()
            self.assertEqual(run.call_count, 1)
            dialog = DetailDialog(w.original, w.neural, w.edit, w)
            dialog.slider.setValue(82)
            self.assertEqual(dialog.amount, 82)
            self.assertFalse(dialog.grab().isNull())
            dialog.auto.click()
            self.assertIsNone(dialog.amount)
            dialog.reject()
            w.ai_slider.setValue(82)
            self.settle()
            w.next.click()
            self.settle()
            self.assertFalse(w.edit.ai_denoise)
            self.assertIsNone(w.neural)
            w.prev.click()
            self.settle()
            self.assertEqual(run.call_count, 2)
            self.assertEqual(w.edit, Edit(ai_denoise=True, ai_amount=82))
            w.reset.click()
            self.settle()
            self.assertEqual(w.edit, Edit())

    def test_cancel_ai_and_reopen_do_not_discard_saved_parameters(self):
        from concurrent.futures import CancelledError

        w = self.w
        w.ai_button.click()
        w.cancel_button.click()
        self.settle()
        self.assertFalse(w.edit.ai_denoise)
        self.assertTrue(w.export_button.isEnabled())
        self.assertIsNone(w.neural)
        path = recipe_path(self.first)
        edit = Edit(ai_denoise=True, ai_amount=45)
        save_recipe(path, edit)
        with patch("ndex_raw.window.engine.decode_ai", side_effect=CancelledError):
            w.open_paths([self.first])
            self.settle()
            w.persist()
            self.assertEqual(read_recipe(path), edit)
            self.assertFalse(w.edit.ai_denoise)

    @needs_exiftool
    def test_remove_lens_override_and_reapply_camera_without_losing_photo_edits(self):
        w = self.w
        w.apply_profile(1)
        w.camera_action.trigger()
        w.apply_profile(0)
        w.lens_action.trigger()
        self.assertTrue(w.follow_camera.isEnabled())
        w.next.click()
        self.settle()
        self.assertEqual(w.edit, Edit())
        w.sliders["exposure"].setValue(20)
        w.follow_camera.trigger()
        self.assertFalse(w.follow_camera.isEnabled())
        self.assertEqual(w.edit, Edit(exposure=1))
        w.use_default.trigger()
        self.settle()
        self.assertEqual(w.edit, Edit(profile="standard", exposure=1))
        w.prev.click()
        self.settle()
        self.assertEqual(w.edit, Edit(profile="standard"))
        self.assertFalse(recipe_path(self.first).exists())

    @needs_exiftool
    def test_matches_automatically_reuse_only_profile_on_same_zoom_lens(self):
        w = self.w
        reference = export(w.original, Edit(profile="standard", exposure=-.6), self.root / "match.png")
        w.apply_profile(1)
        w.sliders["exposure"].setValue(4)
        w.apply_ratio(3)
        self.settle()
        previous = w.edit
        with patch("ndex_raw.window.QFileDialog.getOpenFileName", return_value=(str(reference), "")):
            w.match_button.click()
        self.settle()
        self.assertEqual(w.edit.profile, "reference")
        self.assertEqual(w.edit.crop, previous.crop)
        self.assertEqual(w.edit.exposure, previous.exposure)
        matched = w.edit.calibration
        w.undo.click()
        self.assertEqual(w.edit, previous)
        w.redo.click()
        self.settle()
        w.next.click()
        self.settle()
        self.assertEqual(w.edit, Edit(profile="reference", calibration=matched))
        self.assertEqual(w.profile.currentData(), "reference")
        self.assertIn("56 mm", w.equipment_label.text())
        self.assertIn("f/8", w.equipment_label.text())
        w.reset.click()
        w.prev.click()
        self.settle()
        self.assertEqual(w.edit.calibration, matched)
        self.assertEqual(w.edit.crop, previous.crop)
        w.next.click()
        self.settle()
        self.assertEqual(w.edit, Edit())
        w.use_default.trigger()
        self.settle()
        self.assertEqual(w.edit.calibration, matched)
