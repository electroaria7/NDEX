"""Copy selected groups. Keep a durable undo document before each write."""
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4

from ndex_common.i18n import _
from ndex_common.locking import file_lock
from ndex_common.settings import data_dir
from ndex_raw import engine, recipes

GROUPS = {
    "exposure": ("exposure",),
    "tone": ("contrast", "highlights", "shadows", "whites", "blacks"),
    "crop": ("crop",),
    "angle": ("angle",),
    "light": ("exposure", "contrast", "highlights", "shadows", "whites", "blacks"),
    "color": ("warmth", "tint", "saturation"),
    "grading": ("curve", "hsl"),
    "profile": ("profile", "calibration"),
    "lens": ("distortion", "vignetting", "chromatic_aberration", "axial_aberration"),
    "detail": ("denoise", "sharpen", "ai_denoise"),
    "framing": ("crop", "angle"),
    "amount": ("ai_amount",),
}
DEFAULT = ("light", "color", "grading", "profile", "lens", "detail")


def merge(original, copied, groups, camera_key, equipment):
    changes = {name: getattr(copied, name) for group in groups for name in GROUPS[group]}
    notices = []
    if changes.get("calibration") and (not camera_key or equipment.camera_key != camera_key):
        del changes["profile"], changes["calibration"]
        notices.append(_("Reference skipped · different or unknown camera"))
    if changes.get("ai_denoise") and not equipment.bayer:
        del changes["ai_denoise"]
        notices.append(_("AI denoise requires a Bayer RAW file."))
    return replace(original, **changes), notices


@dataclass(frozen=True)
class Change:
    path: Path
    backup: Path | None
    applied: engine.Edit


def apply(paths, copied, groups, camera_key, cancel, progress):
    changes, notices = [], []
    directory = data_dir() / "RAW" / "undo" / uuid4().hex
    seen = set()
    for i, source in enumerate(paths, 1):
        if cancel.is_set():
            break
        progress(i, len(paths), source.name)
        try:
            path = recipes.recipe_path(source)
            if path in seen:
                continue
            equipment = engine.read_equipment(source)
            if recipes.recipe_path(source) != path:
                raise OSError(_("The RAW changed while decoding. Please reopen it."))
            with file_lock(path.parent / "edits.lock"):
                previous = recipes.initial_edit(path, equipment)[0]
                edit, skipped = merge(previous, copied, groups, camera_key, equipment)
                notices.extend(f"{source.name} · {note}" for note in skipped)
                seen.add(path)
                if edit == previous or cancel.is_set():
                    continue
                backup = directory / path.name if path.exists() else None
                if backup:
                    recipes.save_recipe(backup, previous)
                recipes.save_recipe(path, edit)
                changes.append(Change(path, backup, edit))
        except Exception as exc:
            notices.append(f"{source} · {exc}")
    return changes, notices


def undo(changes):
    remaining, notices = [], []
    for change in changes:
        try:
            path = change.path
            with file_lock(path.parent / "edits.lock"):
                if not path.exists() or recipes.read_recipe(path) != change.applied:
                    raise ValueError(_("Later edit preserved"))
                if change.backup:
                    recipes.save_recipe(path, recipes.read_recipe(change.backup))
                else:
                    path.unlink()
        except Exception as exc:
            remaining.append(change)
            notices.append(f"{change.path.name} · {exc}")
    return remaining, notices
