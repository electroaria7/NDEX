"""Sequential exports for the desktop and CLI. No pixel buffers in the result."""
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from ndex_common import raw_journal, workflow
from ndex_common.i18n import _
from ndex_common.launch import launch_app
from ndex_common.raw_formats import is_raw_path
from ndex_raw import engine, recipes


def sources(paths, *, explicit=False):
    found = {}
    for path in paths:
        if explicit and not path.is_dir() and is_raw_path(path):
            # A missing explicit input must appear in the failure manifest.
            found[path.resolve()] = None
            continue
        for item in sorted(path.iterdir(), key=lambda item: item.name.casefold()) if path.is_dir() else [path]:
            if is_raw_path(item) and item.is_file():
                found[item.resolve()] = None
    return list(found)


@dataclass(frozen=True)
class Options:
    folder: Path
    format: str = "png"
    quality: int = 97
    edge: int = 0
    frame: bool = False

    def __post_init__(self):
        if (self.format not in ("jpg", "png") or self.frame and self.format != "png"
                or not 1 <= self.quality <= 100 or self.edge < 0):
            raise ValueError(_("Check format, quality and size. Frame requires PNG."))


@dataclass
class Report:
    outputs: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False
    manifest: Path | None = None


def open_frame(outputs, launch=None):
    launch = launch or launch_app
    handoff = workflow.record_job(
        app="raw", type="select_handoff", source=str(outputs[0].parent), counts={"selected": len(outputs)},
        items=[{"path": str(path), "status": "selected"} for path in outputs], context={"target": "frame"})
    try:
        return bool(handoff and launch("frame", ["--open", "--handoff", str(handoff)]))
    except OSError:
        return False


def _one(path, options, cancel, attempt=None):
    def check(*args):
        if cancel.is_set():
            raise CancelledError()

    recipe = recipes.recipe_path(path)
    pixels, gear = engine.decode_photo(path)
    check()
    edit = recipes.initial_edit(recipe, gear)[0]
    neural = engine.decode_ai(path, gear.iso, check) if edit.ai_denoise else None
    if recipes.recipe_path(path) != recipe:
        raise OSError(_("The RAW changed while decoding. Please reopen it."))
    check()
    folder = options.folder.resolve()
    dest = folder / f"{path.stem}_NDEX.{options.format}"
    number = 1
    while dest.exists() or dest.is_symlink():
        number += 1
        dest = folder / f"{path.stem}_NDEX_{number}.{options.format}"
    if attempt:
        attempt(dest)
    return engine.export(pixels, edit, dest, gear, neural, quality=options.quality, edge=options.edge, check=check)


def run(paths, options, cancel=None, progress=None, *, previous=None):
    cancel = cancel or Event()
    result = Report()
    try:
        job = raw_journal.plan(paths, options, previous)
    except (ValueError, TypeError, KeyError):
        result.errors.append(_("Invalid RAW job."))
        return result
    try:
        with raw_journal.Journal(job) as journal:
            for i, path in enumerate(paths, 1):
                if cancel.is_set():
                    break
                try:
                    if progress:
                        progress(i, len(paths), path.name)
                    output = _one(path, options, cancel, journal.attempt)
                except (CancelledError, KeyboardInterrupt):
                    cancel.set()
                    break
                except Exception as exc:
                    journal.complete(dict(status="failed", detail=str(exc)))
                    result.errors.append(f"{path} · {exc}")
                else:
                    result.outputs.append(output)
                    journal.complete(dict(status="exported", destination=str(output)))
            result.cancelled = cancel.is_set()
            result.manifest = journal.finish(result.cancelled)
    except OSError:
        result.cancelled = True
    if not result.manifest:
        result.errors.append(_("Could not save job history."))
    if options.frame and result.outputs and not result.cancelled:
        masters = [Path(item["destination"]) for item in job["items"] if item["status"] == "exported"]
        ready = [p for p in masters if p.suffix.lower() == ".png" and p.is_file()]
        if len(ready) != len(masters):
            result.errors.append(_("Some previous exports are missing. Check the output folder."))
        if ready and not open_frame(ready):
            result.errors.append(_("Master saved. Open it in NDEX Frame manually."))
    return result
