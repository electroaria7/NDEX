"""Maintenance for generated Frame images only. Never traverse a photo library."""
from __future__ import annotations

from pathlib import Path
import re
import stat
from threading import Lock

from ndex_common import performance, settings


def parent_choice() -> str:
    value = settings.get_section("shared").get("frame_cache_parent")
    return value if isinstance(value, str) and "\0" not in value and Path(value).is_absolute() else ""


def location(parent: str | None = None) -> Path:
    if parent is None:
        parent = parent_choice()
    if parent:
        return Path(parent) / "NDEX-Frame" / "cache"
    return settings.data_dir() / "Frame" / "cache"


def _ordinary(path: Path) -> bool:
    info = path.lstat()
    return not (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400)


def maintain(root: Path, limit: int | None = None) -> tuple[int, int]:
    """Return remaining bytes and skipped entries. None measures, zero clears."""
    entries = []
    skipped = 0
    if not root.exists():
        return 0, 0
    if not all(_ordinary(p) for p in (root.parent.parent, root.parent, root)):
        raise OSError("Linked cache directory")
    for folder, suffix in ((root, ".jpg"), (root / "thumbs", ".png")):
        if not folder.exists() or not _ordinary(folder):
            continue
        for path in folder.iterdir():
            if path.suffix != suffix or not re.fullmatch("[0-9a-f]{64}", path.stem):
                continue
            try:
                info = path.lstat()
                if stat.S_ISREG(info.st_mode) and _ordinary(path):
                    entries.append((info.st_mtime_ns, path, info.st_size))
            except OSError:
                skipped += 1
    size = sum(entry[2] for entry in entries)
    if limit is not None and size > limit:
        for _, path, length in sorted(entries):
            if size <= limit:
                break
            try:
                path.unlink(missing_ok=True)
                size -= length
            except OSError:
                skipped += 1
    return size, skipped


_lock = Lock()
_writes = 0


def on_write(root: Path) -> None:
    """Amortize directory walks across both background decoder pools."""
    global _writes
    if not _lock.acquire(blocking=False):
        return
    try:
        if _writes % 64 == 0:
            maintain(root, performance.current.disk_bytes)
        _writes += 1
    except OSError:
        pass
    finally:
        _lock.release()
