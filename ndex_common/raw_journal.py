"""Append-only RAW progress. Launcher imports abandoned logs into Job Results."""
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from ndex_common import manifest, workflow
from ndex_common.i18n import _
from ndex_common.report import iter_reports
from ndex_common.settings import data_dir


def _lock(stream):
    # The OS releases this lock even on process termination.
    if sys.platform == "win32":
        import msvcrt
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _append(stream, row):
    stream.seek(0, 2)
    stream.write(json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n")
    stream.flush()
    os.fsync(stream.fileno())


def plan(paths, options, previous):
    pending = [dict(path=str(p.absolute()), status="pending") for p in paths]
    items = pending
    if previous:
        old = manifest.load_manifest(previous)
        if not old or old.get("app") != "raw" or old.get("type") != "export":
            raise ValueError(_("Invalid RAW job."))
        # A retry replaces unfinished slots in order, including after a drive remap.
        remaining = iter(pending)
        items = [item if item["status"] == "exported" else next(remaining, None)
                 for item in old["items"]]
        if None in items or next(remaining, None) is not None:
            raise ValueError(_("Invalid RAW job."))
    source = str(paths[0].absolute().parent) if paths else ""
    dest = str(options.folder.absolute())
    return dict(app="raw", type="export", source=source, destination=dest,
                folders={"source": source, "output": dest}, items=items,
                context=dict(batch=True, format=options.format, quality=options.quality,
                             long_edge=options.edge, frame=options.frame,
                             continued_from=str(previous or ""), journal=uuid4().hex))


def _finish(job, cancelled):
    job["context"]["cancelled"] = cancelled
    counts = dict(exported=0, failed=0, pending=0)
    for item in job["items"]:
        counts[item["status"]] += 1
    return workflow.record_job(**job, counts=counts)


class Journal:
    def __init__(self, job):
        self.job = job
        self.path = data_dir() / "RAW" / "jobs" / (job["context"]["journal"] + ".log")
        self.slots = iter(i for i, item in enumerate(job["items"]) if item["status"] == "pending")
        self.slot = None
        self.saved = False

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = self.path.open("x+b")
        try:
            _lock(self.stream)
            _append(self.stream, self.job)
        except BaseException:
            self.stream.close()
            raise
        return self

    def attempt(self, destination):
        """Name the output before writing it. Exports appear complete or not at all,
        so the file then proves the result if the process ends before complete()."""
        if self.slot is None:
            self.slot = next(self.slots)
        _append(self.stream, [self.slot, dict(attempt=str(destination))])

    def complete(self, item):
        slot = next(self.slots) if self.slot is None else self.slot
        self.slot = None
        self.job["items"][slot].update(item)
        _append(self.stream, [slot, item])

    def finish(self, cancelled):
        path = _finish(self.job, cancelled)
        self.saved = bool(path)
        return path

    def __exit__(self, *exc):
        self.stream.close()
        if self.saved:
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                pass  # A leftover log is matched by journal ID on next launch.


def recover_interrupted():
    """Ignore live workers and incomplete trailing writes. Never start an export."""
    for path in (data_dir() / "RAW" / "jobs").glob("*.log"):
        try:
            with path.open("r+b") as stream:
                _lock(stream)
                stream.seek(0)
                job = json.loads(stream.readline())
                if (job["app"] != "raw" or job["type"] != "export"
                        or job["context"]["journal"] != path.stem):
                    continue
                for line in stream:
                    if line.endswith(b"\n"):
                        slot, item = json.loads(line)
                        job["items"][slot].update(item)
                for item in job["items"]:
                    named = item.pop("attempt", None)
                    if item["status"] == "pending" and named and Path(named).is_file():
                        item.update(status="exported", destination=named)
                if not any(r.context.get("journal") == path.stem
                           for r in iter_reports(apps=("raw",), types=("export",))):
                    if not _finish(job, True):
                        continue
            path.unlink(missing_ok=True)
        except (OSError, ValueError, TypeError, IndexError, KeyError, AttributeError):
            continue
