"""Portable RAW edit backup. Only validated recipes are restored, never image files."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from ndex_common.i18n import _
from ndex_common.locking import file_lock
from ndex_common.settings import data_dir
from ndex_raw.recipes import parse_edit


ENTRY = re.compile(r"(edits|profiles)/((?:sha256-)?[0-9a-f]{64}\.json)")
MAX_ENTRY = 16 * 1024 * 1024
MAX_TOTAL = 1024 ** 3


def _check(raw):
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("version") not in (1, 2) or not isinstance(data.get("edit"), dict):
        raise ValueError(_("Invalid RAW edit backup."))
    parse_edit(data["edit"])


def _folder(root, name):
    folder = root / name
    for p in (root, folder):
        if p.is_symlink() or (p.exists() and getattr(p.lstat(), "st_file_attributes", 0) & 0x400):
            raise ValueError(_("Invalid RAW edit backup."))
    return folder


def backup(path: Path):
    root = data_dir() / "RAW"
    count = total = 0
    with path.open("xb") as stream:
        try:
            with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
                for key in ("edits", "profiles"):
                    for p in sorted(_folder(root, key).glob("*.json")):
                        entry = f"{key}/{p.name}"
                        if not ENTRY.fullmatch(entry) or not stat.S_ISREG(p.lstat().st_mode):
                            continue
                        raw = p.read_bytes()
                        total += len(raw)
                        if len(raw) > MAX_ENTRY or total > MAX_TOTAL:
                            raise ValueError(_("RAW edit backup is too large."))
                        _check(raw)
                        archive.writestr(entry, raw)
                        count += 1
                if not count:
                    raise ValueError(_("No saved RAW edits or profiles."))
        except BaseException:
            stream.close()
            path.unlink(missing_ok=True)
            raise
    return count, 0


def restore(path: Path):
    root = data_dir() / "RAW"
    restored = skipped = total = 0
    # Validate every entry before publishing any. Stage on the same volume.
    with TemporaryDirectory(dir=data_dir()) as temp, ZipFile(path) as archive:
        entries = {}
        for info in archive.infolist():
            match = ENTRY.fullmatch(info.filename)
            total += info.file_size
            if not match or info.file_size > MAX_ENTRY or total > MAX_TOTAL or info.filename in entries:
                raise ValueError(_("Invalid RAW edit backup."))
            folder = _folder(root, match[1])
            raw = archive.read(info)
            _check(raw)
            staged = Path(temp) / str(len(entries))
            staged.write_bytes(raw)
            entries[info.filename] = (staged, folder / match[2])
        if not entries:
            raise ValueError(_("Invalid RAW edit backup."))
        for staged, target in entries.values():
            with file_lock(target.parent / "edits.lock"):
                try:
                    os.link(staged, target)
                except FileExistsError:
                    skipped += 1
                else:
                    restored += 1
    return restored, skipped
