"""Exercise the actual model and the complete RAW/CLI paths without model downloads."""
from concurrent.futures import CancelledError
from dataclasses import replace
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage
import rawpy

from ndex_raw import ai, engine, detail
from ndex_raw.engine import Edit
from ndex_raw.main import main
from ndex_raw.recipes import profile_only, recipe_path, save_recipe
from ndex_raw.tests.sensor import write_dng
from ndex_raw.window import _Preview


class AITests(unittest.TestCase):
    def test_explicit_device_setting_does_not_retry_on_another_device(self):
        from ndex_common import performance
        for device in ("CPU", "GPU"):
            with patch.object(performance, "current", replace(performance.current, device=device)), \
                    patch.object(ai, "_compile", side_effect=RuntimeError("unavailable")) as compile_model, \
                    rawpy.imread(str(self.source)) as raw:
                with self.assertRaises(RuntimeError):
                    ai.apply(raw, 6400)
                compile_model.assert_called_once_with(device)

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        env = patch.dict(os.environ, LOCALAPPDATA=work.name)
        env.start()
        self.addCleanup(env.stop)
        self.source = self.root / "고감도.dng"
        write_dng(self.source, iso=6400, noisy=True)

    def test_sensor_network_on_cpu_reduces_grain_without_washing_out_the_edge(self):
        original = self.source.read_bytes()
        with rawpy.imread(str(self.source)) as raw:
            before = raw.raw_image_visible.copy()
            amount, device = ai.apply(raw, 6400, device="CPU")
            self.assertEqual(device, "CPU")
            self.assertTrue(0 < amount <= 100)
            after = raw.raw_image_visible
            self.assertLess(after[:, :44].std(), .75 * before[:, :44].std())
            self.assertAlmostEqual(after[:, :44].mean(), before[:, :44].mean(), delta=12)
            self.assertGreater(np.diff(after.mean(0))[63], .85 * np.diff(before.mean(0))[63])
        self.assertEqual(self.source.read_bytes(), original)
        with rawpy.imread(str(self.source)) as raw:
            np.testing.assert_array_equal(raw.raw_image_visible, before)

    def test_tile_boundaries_and_odd_dimensions_match_a_shifted_single_tile(self):
        samples = np.random.default_rng(6).normal(3200, 92, (671, 699)).astype(np.uint16)
        samples[608, 608] = 16383
        black = np.full(4, 128, dtype=np.float32)

        def run(data):
            return ai._filter(data, black, 16383, 1.6, "CPU", None)

        out = run(samples)
        self.assertEqual(out.shape, samples.shape)
        self.assertEqual(out[608, 608], 16383)
        ref = run(samples[480:, 480:])
        np.testing.assert_allclose(out[514:, 514:], ref[34:, 34:], atol=1)

    def test_noiseless_and_unsupported_raw_and_validation(self):
        self.assertFalse(ai.supported(SimpleNamespace(raw_pattern=np.zeros((6, 6), int))))
        with self.assertRaises(ValueError):
            ai.apply(SimpleNamespace(raw_pattern=None), 100)
        with rawpy.imread(str(self.source)) as raw, patch("ndex_raw.ai._compile") as load:
            raw.raw_image_visible[:] = 3000
            self.assertEqual(ai.apply(raw, 6400), (0, ""))
            load.assert_not_called()
        for value in (-1, 101, True, "auto", 10.2):
            with self.assertRaises(ValueError):
                Edit(ai_amount=value)
        with self.assertRaises(ValueError):
            Edit(ai_denoise=1)
        self.assertEqual(profile_only(Edit(ai_denoise=True, ai_amount=40)), Edit())

    def test_cpu_fallback_and_cancellation_leave_sensor_source_intact_on_failure(self):
        def cancel(*args):
            raise CancelledError()

        with rawpy.imread(str(self.source)) as raw:
            orig = raw.raw_image_visible.copy()
            with self.assertRaises(CancelledError):
                ai.apply(raw, 400, cancel, device="CPU")
            np.testing.assert_array_equal(raw.raw_image_visible, orig)
            with patch("ndex_raw.ai._compile", side_effect=RuntimeError("no runtime")):
                with self.assertRaises(RuntimeError):
                    ai.apply(raw, 400)
            np.testing.assert_array_equal(raw.raw_image_visible, orig)
            cpu = ai._compile("CPU")
            with patch("ndex_raw.ai._compile", side_effect=[RuntimeError("no GPU"), cpu]) as load:
                self.assertEqual(ai.apply(raw, 400)[1], "CPU")
                self.assertEqual([c.args for c in load.call_args_list], [("GPU",), ("CPU",)])

    def test_preview_full_resolution_strength_match_reference_and_no_double_filtering(self):
        data, gear = engine.decode_photo(self.source)
        self.assertTrue(gear.bayer)
        result = engine.decode_ai(self.source, gear.iso)
        base = Edit(ai_denoise=True, sharpen=False)
        preview = _Preview(data, gear.optics, detail.measure(data, gear.iso))
        preview.neural = result
        off = engine.render(data, Edit(denoise=False, sharpen=False))
        full = engine.render(result.pixels, Edit(denoise=False, sharpen=False))
        with patch("ndex_raw.detail._shrink", side_effect=AssertionError("double denoise")):
            for amount in (0, 100, None, 41):
                edit = replace(base, ai_amount=amount)
                rendered = engine.render(data, edit, neural=result)
                if amount in (0, 100):
                    np.testing.assert_array_equal(rendered, off if amount == 0 else full)
                after, before = preview.render(edit, True)
                self.assertEqual(after, engine.as_qimage(rendered))
                self.assertEqual(before, engine.as_qimage(engine.render_corrected(data, Edit())))
            self.assertFalse(np.array_equal(off, full))
            with patch("ndex_raw.engine.profiles.fit_reference") as fit:
                engine.match_reference(data, Path("reference.png"), edit=base, neural=result)
                expected = engine.render(data, replace(base, profile="standard"), bits=16, neural=result)
                np.testing.assert_array_equal(fit.call_args.args[0], expected)
        with self.assertRaises(ValueError):
            engine.render(data, base)

    def test_command_line_automatic_manual_saved_original_and_bypass(self):
        data, gear = engine.decode_photo(self.source)
        master = engine.decode_ai(self.source, gear.iso)
        edit = Edit(ai_denoise=True, ai_amount=86, exposure=.5)
        path = recipe_path(self.source)
        save_recipe(path, edit)
        before = path.read_bytes()
        for name, args, expected in (
            ("restore", [], edit),
            ("auto", ["--ai-denoise"], replace(edit, ai_amount=None)),
            ("manual", ["--ai-denoise", "25"], replace(edit, ai_amount=25)),
            ("normal", ["--no-ai-denoise"], replace(edit, ai_denoise=False)),
            ("neither", ["--no-denoise"], replace(edit, ai_denoise=False, denoise=False)),
            ("original", ["--original"], Edit(denoise=False, sharpen=False, axial_aberration=False)),
        ):
            dest = self.root / (name + ".png")
            with patch("ndex_raw.engine.decode_ai", return_value=master) as run:
                self.assertEqual(main(["--source", str(self.source), "--export", str(dest), *args]), 0)
                self.assertEqual(run.call_count, int(expected.ai_denoise))
            image = QImage(str(dest)).convertToFormat(QImage.Format_RGBA64)
            actual = np.frombuffer(image.bits(), np.uint16).reshape(96, 128, 4)[..., :3]
            target = engine.render(data, expected, bits=16, iso=gear.iso, neural=master)
            np.testing.assert_array_equal(actual, target)
        self.assertEqual(before, path.read_bytes())
