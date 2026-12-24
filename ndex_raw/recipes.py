"""Versioned local edits, keyed by source identity. Never write beside a camera RAW."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

from ndex_common.jsonio import write_json_atomic
from ndex_common.settings import data_dir
from ndex_raw.engine import Edit
from ndex_raw.equipment import Equipment
from ndex_raw.profiles import Calibration


def recipe_path(source: Path) -> Path:
    info = source.stat()
    key = f"{os.path.normcase(str(source.resolve()))}\0{info.st_size}\0{info.st_mtime_ns}"
    name = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return data_dir() / "RAW" / "edits" / f"{name}.json"


def read_recipe(path: Path) -> Edit:
    return _read_optional(path) or Edit()


def _read_optional(path: Path) -> Edit | None:
    """An explicit neutral edit takes priority over automatic defaults too."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(data, dict) or data.get("version") not in (1, 2) or not isinstance(data.get("edit"), dict):
        raise ValueError("Invalid NDEX RAW recipe")
    values = data["edit"]
    if "crop" in values:
        values["crop"] = tuple(values["crop"])
    if values.get("calibration") is not None:
        values["calibration"] = Calibration.from_dict(values["calibration"])
    return Edit(**values)


def save_recipe(path: Path, edit: Edit) -> None:
    write_json_atomic(path, {"version": 2, "edit": asdict(edit)})


def camera_profile_path(key: str) -> Path:
    return data_dir() / "RAW" / "profiles" / f"{key}.json"


def profile_only(edit: Edit) -> Edit:
    return Edit(profile=edit.profile, calibration=edit.calibration)


def save_default(key: str, edit: Edit) -> None:
    if not key:
        raise ValueError("Missing equipment identity")
    save_recipe(camera_profile_path(key), profile_only(edit))


def equipment_default(equipment: Equipment) -> tuple[Edit, str]:
    """Use an exact lens combination first. Old sensor keys are read-only."""
    for scope, key in (("lens", equipment.lens_key), ("camera", equipment.camera_key),
                       ("legacy", equipment.legacy_key)):
        if key:
            try:
                candidate = _read_optional(camera_profile_path(key))
            except (ValueError, TypeError, OSError):
                continue  # A damaged shared profile should never block opening a photo.
            if candidate is not None:
                return profile_only(candidate), scope
    return Edit(), ""


def initial_edit(path: Path, equipment: Equipment) -> tuple[Edit, str, Calibration | None]:
    saved = _read_optional(path)
    default, scope = equipment_default(equipment)
    if saved is not None:
        return saved, "photo", saved.calibration or default.calibration
    return default, scope, default.calibration
