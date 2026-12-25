"""Cross-app checks for NDEX 0.9.10, with isolated photos and preferences."""
import csv
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from dsb_image_manager.dsb_image_manager.core.models import burst_groups
from ndex_common import manifest, performance, raw_journal, report, settings, workflow
from ndex_frame.core.models import SourceItem
from ndex_frame.services import project
from ndex_frame.services.presets import PresetStore
from ndex_frame.ui.workspace import WorkspaceState
from ndex_launcher import maintenance
from ndex_raw import batch, engine, presets, sync
from ndex_raw.recovery import recovery_plan
from ndex_raw.tests.sensor import write_dng


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_resumed_frame_includes_all_outputs_in_order(self):
        photos = [self.root / f"연사{i}.dng" for i in range(4)]
        for photo in photos:
            write_dng(photo)
        (self.root / "unrelated.png").touch()
        cancel = Event()
        with patch.object(batch, "launch_app", return_value=True) as launch:
            first = batch.run(photos, batch.Options(self.root, frame=True), cancel,
                              lambda i, *_: cancel.set() if i == 3 else None)
            launch.assert_not_called()
            self.assertEqual(len(first.outputs), 2)
            resumed = batch.run(*recovery_plan(first.manifest), previous=first.manifest)
            self.assertEqual(resumed.errors, [])
            self.assertEqual(len(resumed.outputs), 2)
            files = manifest.handoff_files(manifest.load_manifest(Path(launch.call_args.args[1][-1])))
            self.assertEqual(files, first.outputs + resumed.outputs)
            self.assertEqual(len(list(self.root.glob("*.png"))), 5)

    def test_process_exit_recovers_only_unfinished_work(self):
        photos = [self.root / f"test{i}.dng" for i in range(3)]
        for photo in photos:
            write_dng(photo)
        script = """
from pathlib import Path
import os
from ndex_raw import batch
root = Path(os.environ["LOCALAPPDATA"])
batch.run(sorted(root.glob("*.dng")), batch.Options(root),
          progress=lambda i, *_: os._exit(17) if i == 2 else None)
"""
        process = subprocess.run([sys.executable, "-c", script], timeout=45)
        self.assertEqual(process.returncode, 17)
        self.assertEqual(len(list(self.root.glob("*.png"))), 1)
        raw_journal.recover_interrupted()
        raw_journal.recover_interrupted()
        recovered, = report.recent_reports()
        self.assertEqual(recovered.counts, {"exported": 1, "failed": 0, "pending": 2})
        self.assertEqual(recovery_plan(recovered.manifest_path)[0], photos[1:])
        result = batch.run(*recovery_plan(recovered.manifest_path), previous=recovered.manifest_path)
        self.assertFalse(result.errors)
        self.assertEqual(len(list(self.root.glob("*.png"))), 3)

    def test_live_job_ignored_and_partial_tail_discarded(self):
        job = raw_journal.plan([self.root / "x.dng"], batch.Options(self.root), None)
        with raw_journal.Journal(job) as journal:
            raw_journal.recover_interrupted()
            self.assertEqual(report.recent_reports(), [])
            journal.stream.write(b'[0,{"status":')
        raw_journal.recover_interrupted()
        recovered, = report.recent_reports()
        self.assertEqual(recovered.counts["pending"], 1)

    def test_drive_mapping_uses_only_listed_inputs(self):
        old = self.root / "missing"
        cancel = Event()
        cancel.set()
        job = batch.run([old / "a.dng", old / "b.dng"], batch.Options(old), cancel)
        names = []
        def folder(title, path):
            names.append(path)
            return self.root
        paths, options = recovery_plan(job.manifest, folder)
        self.assertEqual(paths, [self.root / "a.dng", self.root / "b.dng"])
        self.assertEqual(options.folder, self.root)
        self.assertEqual(names, [old, old])

    def test_full_csv_beyond_history_limit(self):
        path = workflow.record_job(app="ndex_one", type="backup", counts={"copied": 1001},
                                   items=({"path": f"{i}.jpg", "status": "copied"} for i in range(1001)))
        dest = self.root / "result.csv"
        report.save_csv(report.read_report(path), dest)
        with dest.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 1002)
        self.assertEqual(rows[-1]["path"], "1000.jpg")

    def test_frame_project_preserves_order_and_layout(self):
        store = PresetStore(self.root)
        photos = [SourceItem(self.root / f"{n}.png", 200, 100, False) for n in [2, 1]]
        state = WorkspaceState(photos, working_frame=store.default_frame(),
                               output_profile=store.default_output(), output_directory=self.root)
        state.select(photos[1].path)
        state.set_selected_framing(.6, .3, -.2)
        path = self.root / "작업.ndexframe"
        project.save(path, state)
        loaded = project.load(path)
        state.replace_sources([])
        self.assertFalse(loaded.apply(state, []))
        self.assertFalse(loaded.apply(state, [SourceItem(self.root / "other.png", 200, 100, False)]))
        self.assertFalse(state.sources)
        self.assertTrue(loaded.apply(state, photos[::-1]))
        self.assertEqual(state.sources, photos)
        self.assertEqual(state.selected_path, photos[1].path)
        self.assertEqual(state.effective_framing(state.selected_path), (.6, .3, -.2))
        self.assertEqual(state.output_directory, self.root)

    def test_preferences_keep_existing_presets_and_machine_paths(self):
        presets.save("Portrait", engine.Edit(exposure=1))
        path = self.root / "prefs.json"
        maintenance.backup(path, "ko", dict(performance.DEFAULTS, mode="eco"))
        presets.save("Second", engine.Edit(exposure=2))
        settings.update_section("shared", {"frame_cache_parent": "local"})
        self.assertEqual(maintenance.restore(path, ["ko"]), 0)
        self.assertEqual(len(presets.load()), 2)
        self.assertEqual(settings.get_section("shared")["frame_cache_parent"], "local")
        self.assertEqual(performance.preferences()["mode"], "eco")
        data = json.loads(path.read_text(encoding="utf-8"))
        data["frame"]["../alien"] = {}
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            maintenance.restore(path, ["ko"])

    def test_update_check_uses_numeric_versions_and_skips_archived_tags(self):
        releases = [{"tag_name": t} for t in ("v0.9.9", "v1.0.1", "v0.9.10", "v0.9.10/other")]
        releases.append({"tag_name": "v1.2.0", "draft": True})
        self.assertEqual(maintenance.newer_release(releases, "0.9.9"), "v0.9.10")
        self.assertIsNone(maintenance.newer_release(releases, "0.9.10"))

    def test_exposure_can_be_synced_without_other_adjustments(self):
        edit, notices = sync.merge(engine.Edit(contrast=10), engine.Edit(exposure=1, contrast=20),
                                   ["exposure"], "", None)
        self.assertEqual((edit.exposure, edit.contrast, notices), (1, 10, []))

    def test_bursts_skip_unknown_times_and_keep_pairs_together(self):
        def row(n, sec, camera="A", ext="jpg"):
            return SimpleNamespace(pair_group_id=n, file_path=self.root / f"{n}.{ext}", camera_model=camera,
                                   capture_datetime=datetime(2026, 1, 1) + timedelta(seconds=sec)
                                   if sec is not None else None, media_type=ext)
        items = [row(1, 1, ext="raw"), row(1, 1), row(2, 2), row(3, 4), row(4, 2, "B"), row(5, None)]
        self.assertEqual(burst_groups(items), [items[1:3]])
