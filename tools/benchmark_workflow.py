"""Run with python -m tools.benchmark_workflow. Uses only generated images."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import numpy as np
from PIL import Image
from PySide6.QtCore import QCoreApplication

from ndex_common import performance
from ndex_frame.services.cache import PreviewCache
from ndex_frame.services.importer import analyze_source
from ndex_frame.services.presets import PresetStore
from ndex_frame.ui.workspace import WorkspaceController, WorkspaceState
from ndex_raw import detail


def navigation(root, count):
    app = QCoreApplication.instance() or QCoreApplication([])
    store = PresetStore(root)
    sources = []
    for i in range(count):
        path = root / f"photo_{i}.jpg"
        Image.new("RGB", (1000, 750), (i % 256, 80, 170)).save(path)
        sources.append(analyze_source(path))
    state = WorkspaceState(sources, working_frame=store.default_frame(), output_profile=store.default_output())
    cache = PreviewCache(root / "cache")
    controller = WorkspaceController(state, preview_cache=cache)
    shown, errors = [], []
    controller.previewReady.connect(lambda path, *_: shown.append(path))
    controller.errorOccurred.connect(errors.append)
    start = time.perf_counter()
    try:
        for photo in sources:
            controller.select(photo.path)
        while not shown and not errors and time.perf_counter() - start < 20:
            app.processEvents()
            time.sleep(.002)
        if not controller.thread_pool.waitForDone(20000):
            raise RuntimeError("Preview worker timed out")
        app.processEvents()
        if errors or shown != [sources[-1].path]:
            raise RuntimeError((errors, shown))
        return dict(selections=count, previews_written=len(list(cache.root.glob("*.jpg"))),
                    last_photo_ms=round(1000*(time.perf_counter() - start)))
    finally:
        controller.shutdown_and_wait()


def processing():
    data = np.random.default_rng(98).integers(2000, 9000, size=(2000, 3000, 3), dtype=np.uint16)
    noise = detail.measure(data, iso=3200)
    runs = []
    original = performance.current
    try:
        for mode in ("eco", "balanced", "high"):
            profile = performance.resolve(dict(performance.DEFAULTS, mode=mode), os.cpu_count() or 1, 0)
            performance.current = profile
            start = time.perf_counter()
            pixels = detail.apply(data, denoise=True, sharpen=True, noise=noise)
            elapsed = round(time.perf_counter() - start, 3)
            runs.append(dict(mode=mode, threads=profile.threads, seconds=elapsed,
                             sha256=hashlib.sha256(pixels).hexdigest()))
            del pixels
    finally:
        performance.current = original
    if len({run["sha256"] for run in runs}) != 1:
        raise RuntimeError("Processing profiles produced different pixels")
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos", type=int, default=200)
    args = parser.parse_args()
    if not 1 <= args.photos <= 10000:
        parser.error("Use 1 to 10000 photos")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["LOCALAPPDATA"] = tmp
        print(json.dumps({"frame": navigation(Path(tmp), args.photos), "detail_6MP": processing()}, indent=2))


if __name__ == "__main__":
    main()
