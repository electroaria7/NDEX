"""Named global looks. No filenames, gear, local masks or framing in a preset."""
from dataclasses import replace
import json

from ndex_common.i18n import _
from ndex_common.jsonio import write_json_atomic
from ndex_common.locking import file_lock
from ndex_common.settings import data_dir
from ndex_raw import recipes, sync
from ndex_raw.engine import Edit

FIELDS = sync.GROUPS["light"] + sync.GROUPS["color"] + sync.GROUPS["grading"]


def path():
    return data_dir() / "RAW" / "presets.json"


def load():
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError(_("Invalid preset file."))
    return data


def save(name, edit):
    name = name.strip()
    with file_lock(path().with_suffix(".lock")):
        data = load()
        if not name or len(name) > 80 or any(k.casefold() == name.casefold() for k in data):
            raise ValueError(_("Choose a new preset name (1–80 characters)."))
        data[name] = {key: getattr(edit, key) for key in FIELDS}
        write_json_atomic(path(), data)


def apply(name, edit):
    saved = recipes.parse_edit(load()[name])
    return replace(edit, **{key: getattr(saved, key) for key in FIELDS})
