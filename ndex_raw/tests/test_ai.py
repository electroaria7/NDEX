"""Exercise the actual model and the complete RAW/CLI paths without model downloads."""
from concurrent.futures import CancelledError
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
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

    def test_cuda_auto_retries_on_cpu_and_explicit_errors_preserve_input(self):
        with patch.object(ai.nvidia, "best_device", return_value=object()), rawpy.imread(str(self.source)) as raw:
            original = raw.raw_image_visible.copy()
            with patch.object(ai, "_filter", side_effect=RuntimeError("driver")) as run:
                with self.assertRaises(RuntimeError):
                    ai.apply(raw, 6400, device="CUDA")
                self.assertEqual(run.call_count, 1)
            np.testing.assert_array_equal(raw.raw_image_visible, original)
            with patch.object(ai, "_filter", side_effect=CancelledError) as run:
                with self.assertRaises(CancelledError):
                    ai.apply(raw, 6400, device="auto")
                self.assertEqual(run.call_count, 1)
            with patch.object(ai, "_filter", side_effect=[MemoryError(), RuntimeError("no Intel GPU"), original]) as run:
                self.assertEqual(ai.apply(raw, 6400, device="auto")[1], "CPU")
                self.assertEqual([c.args[4] for c in run.call_args_list], ["CUDA", "GPU", "CPU"])
            with patch.object(ai, "_filter", side_effect=[MemoryError(), original]) as run:
                self.assertEqual(ai.apply(raw, 6400, device="auto")[1], "GPU")

    def test_device_check_compares_with_the_cpu_and_reports_what_auto_would_use(self):
        work = Path(tempfile.mkdtemp(dir=self.source.parent))
        with patch.object(ai.nvidia, "best_device", return_value=None), \
                patch.object(ai, "_compile", side_effect=RuntimeError("unavailable")):
            with self.assertRaisesRegex(RuntimeError, "CPU: unavailable"):
                ai.check("CPU")
        cpu = ai.check("CPU")
        self.assertEqual((cpu.device, cpu.difference, cpu.skipped, cpu.ok), ("CPU", 0, (), True))
        self.assertEqual(cpu.seconds, cpu.cpu_seconds)
        self.assertGreater(cpu.seconds, 0)

        def faulty(drift):  # stands in for the network: only the differences between devices matter here
            def run(mosaic, black, white, gain, device, progress):
                if device == "CUDA":
                    raise MemoryError("out of memory")
                return mosaic + drift if device == "GPU" else mosaic
            return run

        with patch.object(ai.nvidia, "best_device", return_value=object()), redirect_stdout(io.StringIO()) as printed:
            with patch.object(ai, "_filter", side_effect=faulty(1)):
                auto = ai.check("auto")
                self.assertEqual((auto.device, auto.difference, auto.ok), ("GPU", 1, True))
                self.assertEqual(auto.skipped, ("CUDA: out of memory",))
                with self.assertRaisesRegex(RuntimeError, "CUDA: out of memory"):
                    ai.check("CUDA")  # a chosen device is never replaced
                self.assertEqual(main(["--check-device", "CUDA", "--check-output", str(work / "cuda.json")]), 1)
                self.assertEqual(json.loads((work / "cuda.json").read_text(encoding="utf-8")),
                                 {"ok": False, "error": "CUDA: out of memory"})
                self.assertEqual(main(["--check-device", "auto", "--check-output", str(work / "auto.json")]), 0)
                report = json.loads((work / "auto.json").read_text(encoding="utf-8"))
                self.assertEqual([report[key] for key in ("ok", "device", "difference", "skipped")],
                                 [True, "GPU", 1, ["CUDA: out of memory"]])
            with patch.object(ai, "_filter", side_effect=faulty(300)):  # a driver that computes something else
                self.assertFalse(ai.check("GPU").ok)
                self.assertEqual(main(["--check-device", "GPU", "--check-output", str(work / "gpu.json")]), 2)
                self.assertEqual(json.loads((work / "gpu.json").read_text(encoding="utf-8"))["difference"], 300)
        self.assertEqual(json.loads(printed.getvalue().splitlines()[-1])["difference"], 300)  # also on stdout
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            main(["--check-output", str(work / "alone.json")])

    def test_cuda_tile_sizes_have_the_same_boundaries(self):
        from ndex_raw.cuda import tile_size
        data = np.random.default_rng(12).integers(500, 8100, size=(631, 659), dtype=np.uint16)
        def model(inputs):
            return [inputs[0] * .4]
        results = []
        for free, size in [(200, 168), (768, 320), (4096, 624)]:
            self.assertEqual(tile_size(free * 2**20), size)
            results.append(ai._tiles(data, np.zeros(4, np.float32), 16383, 1.5, "CUDA", None, model, size))
        np.testing.assert_array_equal(results[0], results[1])
        np.testing.assert_array_equal(results[0], results[2])

    def test_cuda_context_cleanup_after_allocation_failure(self):
        from ndex_raw import cuda
        def driver_call(symbol, *args):
            if symbol == "cuMemAlloc_v2":
                raise RuntimeError("allocation failed")
        with patch.object(cuda, "best_device", return_value=SimpleNamespace(index=0)), patch.object(
                cuda, "call", side_effect=driver_call) as driver:
            with self.assertRaisesRegex(RuntimeError, "allocation failed"):
                with cuda.compiled():
                    self.fail("unexpected success")
            self.assertEqual(driver.call_args.args[0], "cuCtxDestroy_v2")

    def test_cuda_dispatch_and_buffers_without_hardware(self):
        import ctypes as ct
        from ndex_raw import cuda

        allocations, calls = [], []

        def driver_call(symbol, *args):
            if symbol == "cuMemAlloc_v2":
                allocations.append(len(allocations) + 100)
                args[0]._obj.value = allocations[-1]
            elif symbol == "cuLaunchKernel":
                params = args[-2]
                src, weights, bias, dst = [ct.c_uint64.from_address(p).value for p in params[:4]]
                size, inputs, relu = [ct.c_int.from_address(p).value for p in params[4:]]
                calls.append((src, dst, inputs, args[3], relu))
                self.assertEqual(size, 168)
                self.assertEqual([weights, bias], allocations[len(calls)*2:len(calls)*2+2])
            elif symbol == "cuMemcpyDtoH_v2":
                self.assertEqual(args[1].value, allocations[0])
                ct.memset(args[0], 0, args[2].value)

        with patch.object(cuda, "best_device", return_value=SimpleNamespace(index=0)), patch.object(
                cuda, "call", side_effect=driver_call):
            with cuda.compiled() as model:
                result, = model([np.ones((1, 4, 168, 168), dtype=np.float32)])
                self.assertFalse(result.any())
        self.assertEqual(calls, [(100, 101, 4, 24, 1), (101, 100, 24, 24, 1),
                                 (100, 101, 24, 24, 1), (101, 100, 24, 24, 1),
                                 (100, 101, 24, 24, 1), (101, 100, 24, 4, 0)])

    def test_real_nvidia_inference_when_available(self):
        if not ai.nvidia.best_device():
            self.skipTest("No NVIDIA device")
        with rawpy.imread(str(self.source)) as raw:
            self.assertEqual(ai.apply(raw, 6400, device="CUDA")[1], "CUDA")
            cuda_result = raw.raw_image_visible.copy()
        with rawpy.imread(str(self.source)) as raw:
            ai.apply(raw, 6400, device="CPU")
            np.testing.assert_allclose(cuda_result, raw.raw_image_visible, atol=2)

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

    @patch("ndex_common.nvidia.best_device", return_value=None)
    def test_cpu_fallback_and_cancellation_leave_sensor_source_intact_on_failure(self, _device):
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
