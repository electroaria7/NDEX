import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ndex_common import manifest, report, session
from ndex_common.preflight import inspect_files
from ndex_common.progress import Progress
from src.config import DEFAULT_SETTINGS
from src.file_types import get_visible_file_types
from src.scanner import collect_supported_files


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_dng_is_visible_and_scanned(self):
        paths = [self.root / name for name in ("A.dng", "B.DNG")]
        for p in paths:
            p.touch()
        visible = get_visible_file_types(DEFAULT_SETTINGS["raw_brands"])
        self.assertIn("dng", visible)
        self.assertEqual(collect_supported_files(self.root, visible), paths)

    def test_exact_raw_handoff_and_continue(self):
        work = self.root / "work"
        work.mkdir()
        chosen, extra, outside = work / "선택.dng", work / "old.dng", self.root / "other.nef"
        for p in (chosen, extra, outside):
            p.touch()
        handoff = manifest.write_manifest(
            type="select_handoff", app="auto_selector", source=str(work), context={"target": "raw"},
            items=[dict(path=str(path), status=status) for path, status in
                   [(chosen, "selected"), (extra, "failed"), (chosen, "selected"), (outside, "selected")]])
        self.assertEqual(manifest.raw_handoff(handoff), [chosen])
        doc = session.remember("raw", folders={"source": str(work)}, context={"raw_handoff": str(handoff)})
        self.assertEqual(session.launch_args(doc), ["--open", "--handoff", str(handoff)])
        chosen.unlink()
        self.assertEqual(session.launch_args(doc), ["--open"])

    def test_csv_counts_paths_and_spreadsheet_cells(self):
        item = report.JobItem("한글,1.jpg", "failed", "=1+1")
        job = report.JobReport(Path("a.json"), "export", "raw", "", counts={"failed": 1}, items=(item,))
        output = self.root / "test.csv"
        report.save_csv(job, output)
        with output.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[0]["count"], "1")
        self.assertEqual(rows[1]["path"], item.path)
        self.assertEqual(rows[1]["detail"], "'=1+1")
        with self.assertRaises(FileExistsError):
            report.save_csv(job, output)

    def test_progress_and_space(self):
        with patch("ndex_common.progress.monotonic", side_effect=[0, 10]):
            self.assertIn("50%", Progress().suffix(2, 4))
        source = self.root / "one.dng"
        source.write_bytes(b"xx")
        (self.root / "one_NDEX.png").touch()
        with patch("ndex_common.preflight.shutil.disk_usage") as usage:
            usage.return_value.free = 1
            _, low, conflicts = inspect_files([source], self.root, "png")
        self.assertTrue(low)
        self.assertEqual(conflicts, 1)
