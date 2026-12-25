"""Explicit update checks and portable preferences, without machine-specific paths."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import Request, urlopen

from ndex_common import launch, performance, settings
from ndex_common.i18n import _
from ndex_common.jsonio import write_json_atomic
from ndex_common.locking import file_lock
from ndex_common.version import NDEX_VERSION

RELEASES = "https://github.com/electroaria7/NDEX/releases"


def newer_release(entries, current=NDEX_VERSION):
    versions = []
    for entry in entries:
        tag = entry.get("tag_name", "")
        if entry.get("draft") or not re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", tag):
            continue
        # Historical stable tags predate the current beta series.
        if tag in ("v1.0.0", "v1.0.1"):
            continue
        version = tuple(map(int, tag[1:].split(".")))
        if version > tuple(map(int, current.split("."))):
            versions.append((version, tag))
    return max(versions)[1] if versions else None


def check_updates():
    request = Request("https://api.github.com/repos/electroaria7/NDEX/releases?per_page=30",
                      headers={"User-Agent": "NDEX/" + NDEX_VERSION})
    with urlopen(request, timeout=8) as response:
        return newer_release(json.loads(response.read(4_000_000)))


def check_device(device, started=None, timeout=180):
    """Let NDEX RAW denoise a test frame on a device and compare it with the CPU.

    RAW runs as its own process: a faulty GPU driver can end it, not the Launcher.
    Returns RAW's report, or {"ok": False, "exit": code} when it ended without one."""
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "check.json"
        found = launch.command("raw", ["--check-device", device, "--check-output", str(output)])
        if found is None:
            raise FileNotFoundError("NDEX RAW")
        arguments, working = found
        process = subprocess.Popen(arguments, cwd=working, close_fds=True, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if started:
            started(process)
        try:
            code = process.wait(timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
        try:
            report = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            report = None
    if isinstance(report, dict) and isinstance(report.get("ok"), bool):
        return report
    return {"ok": False, "exit": code}


def _raw_presets():
    file = settings.data_dir() / "RAW" / "presets.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def backup(path, language, values):
    root = settings.data_dir() / "Frame" / "presets"
    document = dict(kind="ndex.preferences", version=1, language=language, performance=values,
                    raw=_raw_presets(), frame={}, output={})
    for kind in ("frame", "output"):
        for file in (root / kind).glob("*.json"):
            document[kind][file.stem] = json.loads(file.read_text(encoding="utf-8"))
    with path.open("x", encoding="utf-8") as stream:
        json.dump(document, stream, ensure_ascii=False, indent=2)


def _valid_look(look):
    # Keep Launcher independent of the image-processing runtime.
    if not isinstance(look, dict):
        return False
    sliders = {"exposure", "contrast", "highlights", "shadows", "whites", "blacks",
               "warmth", "tint", "saturation"}
    if not set(look) <= sliders | {"curve", "hsl"}:
        return False
    for key in sliders & look.keys():
        if type(look[key]) not in (int, float) or not abs(look[key]) <= (4 if key == "exposure" else 100):
            return False
    mix = look.get("hsl", [[0, 0, 0]] * 6)
    return isinstance(mix, list) and len(mix) == 6 and all(
        isinstance(row, list) and len(row) == 3 and all(type(x) is int and abs(x) <= 100 for x in row)
        for row in [look.get("curve", [0, 0, 0]), *mix])


def restore(path, languages):
    from ndex_frame.services import presets

    data = json.loads(path.read_text(encoding="utf-8"))
    if data["kind"] != "ndex.preferences" or data["version"] != 1 or data["language"] not in languages:
        raise ValueError(_("Invalid backup or missing language pack."))
    values = data["performance"]
    if set(values) != set(performance.OPTIONS) or any(
        type(values[k]) is not type(performance.DEFAULTS[k]) or values[k] not in choices
        for k, choices in performance.OPTIONS.items()
    ):
        raise ValueError(_("Invalid backup or missing language pack."))
    raw = data["raw"]
    if not isinstance(raw, dict) or any(not name.strip() or len(name) > 80 or not _valid_look(edit)
                                        for name, edit in raw.items()):
        raise ValueError(_("Invalid preset file."))
    root = settings.data_dir()
    files = {}
    for kind, parse in (("frame", presets._frame_from_dict), ("output", presets._output_from_dict)):
        for key, item in data[kind].items():
            presets.PresetStore._validate_id(key)
            if key.startswith("builtin.") or parse(item, False).id != key:
                raise ValueError(_("Invalid preset file."))
            files[root / "Frame" / "presets" / kind / (key + ".json")] = item
    added = 0
    if raw:
        raw_path = root / "RAW" / "presets.json"
        with file_lock(raw_path.with_suffix(".lock")):
            existing = _raw_presets()
            names = {key.casefold() for key in existing}
            for name, edit in raw.items():
                if name.casefold() not in names:
                    existing[name] = edit
                    names.add(name.casefold())
                    added += 1
            if added:
                write_json_atomic(raw_path, existing)
    for file, item in files.items():
        file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with file.open("x", encoding="utf-8") as stream:
                json.dump(item, stream, ensure_ascii=False)
            added += 1
        except FileExistsError:
            pass
    settings.update_section("shared", {"language": data["language"], "performance": values})
    return added
