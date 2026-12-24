"""Sequential exports for the desktop and CLI. No pixel buffers in the result."""
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from ndex_common import workflow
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


def _one(path, options, cancel):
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
    return engine.export(pixels, edit, dest, gear, neural, quality=options.quality, edge=options.edge, check=check)


def run(paths, options, cancel=None, progress=None, *, previous=None):
    cancel = cancel or Event()
    result = Report()
    items = []
    for i, path in enumerate(paths, 1):
        if cancel.is_set():
            break
        try:
            if progress:
                progress(i, len(paths), path.name)
            output = _one(path, options, cancel)
        except (CancelledError, KeyboardInterrupt):
            cancel.set()
            break
        except Exception as exc:
            items.append(dict(path=str(path), status="failed", detail=str(exc)))
            result.errors.append(f"{path} · {exc}")
        else:
            result.outputs.append(output)
            items.append(dict(path=str(path), status="exported", destination=str(output)))
    result.cancelled = cancel.is_set()
    pending = len(paths) - len(items)
    items.extend(dict(path=str(p), status="pending") for p in paths[len(items):])
    for item in items:
        item["path"] = str(Path(item["path"]).absolute())
    source = str(paths[0].absolute().parent) if paths else ""
    result.manifest = workflow.record_job(
        app="raw", type="export", source=source, destination=str(options.folder.absolute()),
        folders={"source": source, "output": str(options.folder)}, items=items,
        counts={"exported": len(result.outputs), "failed": len(result.errors), "pending": pending},
        context={"batch": True, "cancelled": result.cancelled, "format": options.format,
                 "quality": options.quality, "long_edge": options.edge, "frame": options.frame,
                 "continued_from": str(previous or "")})
    if not result.manifest:
        result.errors.append(_("Could not save job history."))
    if options.frame and result.outputs and not result.cancelled and not open_frame(result.outputs):
        result.errors.append(_("Master saved. Open it in NDEX Frame manually."))
    return result
