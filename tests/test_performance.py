"""Profile selection and maintenance must never touch the image catalog."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ndex_common import performance as perf, preview_cache, settings


class ProfileTests(unittest.TestCase):
    def test_auto_uses_both_cpu_and_memory(self):
        for cpus, ram, expected in [(2, 32768, "eco"), (16, 4096, "eco"),
                                    (16, 0, "balanced"), (8, 16000, "balanced"), (16, 32000, "high")]:
            self.assertEqual(perf.resolve(perf.DEFAULTS, cpus, ram).mode, expected)

    def test_invalid_values_fall_back_and_explicit_limits_win(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            settings.update_section("shared", {"performance": dict(mode="high", device="CPU", threads=16,
                                    prefetch=False, fine=True, edge=True, disk=-1, memory="max")})
            p = perf.resolve(perf.preferences(), 3, 4096)
            self.assertEqual((p.device, p.threads, p.thumbnail_workers, p.edge), ("CPU", 3, 3, 2048))
            self.assertFalse(p.prefetch)
            self.assertTrue(p.fine)
            self.assertEqual((p.memory_bytes, p.disk_bytes), (128 * 2**20, 5 * 2**30))

    def test_cache_limit_oldest_first_and_clear_preserve_everything_else(self):
        with TemporaryDirectory() as tmp:
            root = preview_cache.location(tmp)
            (root / "thumbs").mkdir(parents=True)
            old = root / ("b" * 64 + ".jpg")
            new = root / "thumbs" / ("c" * 64 + ".png")
            for f in (old, new):
                f.write_bytes(b"image")
            os.utime(old, (100, 100))
            keep = [root / "catalog.sqlite", root / "IMG_0001.jpg", root / "job.tmp",
                    root / "thumbs" / "x.png", Path(tmp) / ("a" * 64 + ".jpg")]
            for f in keep:
                f.write_bytes(b"keep")
            self.assertEqual(preview_cache.maintain(root), (10, 0))
            self.assertEqual(preview_cache.maintain(root, 5), (5, 0))
            self.assertTrue(new.is_file())
            self.assertFalse(old.exists())
            self.assertEqual(preview_cache.maintain(root, 0), (0, 0))
            self.assertFalse(new.exists())
            for f in keep:
                self.assertEqual(f.read_bytes(), b"keep")

    def test_cache_does_not_follow_linked_thumbnail_directory(self):
        with TemporaryDirectory() as tmp:
            root = preview_cache.location(tmp)
            root.mkdir(parents=True)
            photo = Path(tmp) / ("a" * 64 + ".png")
            photo.write_bytes(b"keep")
            try:
                (root / "thumbs").symlink_to(Path(tmp), target_is_directory=True)
            except OSError:
                self.skipTest("Directory symlinks are unavailable")
            self.assertEqual(preview_cache.maintain(root, 0), (0, 0))
            self.assertTrue(photo.exists())
