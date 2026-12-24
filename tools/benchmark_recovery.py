"""Exercise real batch cancellation and retry using generated, small Bayer DNG files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import os
import shutil

from ndex_raw import batch
from ndex_raw.recovery import recovery_plan
from ndex_raw.tests.sensor import write_dng
from src.scanner import collect_supported_files


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ["LOCALAPPDATA"] = tmp
        work = root / "촬영"
        output = root / "output"
        work.mkdir()
        output.mkdir()
        first = work / "0000.dng"
        write_dng(first)
        for i in range(1, 1000):
            shutil.copyfile(first, work / f"{i:04}.DNG")
        photos = collect_supported_files(work, ["dng"])
        assert len(photos) == 1000
        cancel = Event()

        def stop(index, total, name):
            if index == 9:
                cancel.set()

        paths = photos[:24]
        missing = paths[1]
        missing.unlink()
        opts = batch.Options(output, "jpg", 83, 80)
        initial = batch.run(paths, opts, cancel, stop)
        assert initial.cancelled and len(initial.outputs) == 7 and len(initial.errors) == 1
        retry, settings = recovery_plan(initial.manifest)
        assert retry == [missing] + paths[8:] and settings == opts
        shutil.copyfile(first, missing)
        before = {p: p.stat().st_mtime_ns for p in initial.outputs}
        resumed = batch.run(retry, settings, previous=initial.manifest)
        assert len(resumed.outputs) == 17 and not resumed.errors
        assert all(p.stat().st_mtime_ns == stamp for p, stamp in before.items())
        assert len(list(output.glob("*.jpg"))) == len(paths)
        print("DNG scan: 1000. Exported 7, retried 1, resumed 16, final 24, duplicates 0.")


if __name__ == "__main__":
    main()
