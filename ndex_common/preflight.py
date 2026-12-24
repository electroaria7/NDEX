"""Advisory estimates. Encoded sizes can vary with scene content and crop."""
from pathlib import Path
import shutil

from ndex_common.i18n import _


def space_summary(folder: Path, required: int) -> tuple[str, bool]:
    try:
        probe = next(p for p in (folder, *folder.parents) if p.exists())
        free = shutil.disk_usage(probe).free
    except (OSError, StopIteration):
        return _("Free space unavailable"), False
    text = _("Estimated {size:.1f} MiB · free {free:.1f} MiB").format(
        size=required / 2**20, free=free / 2**20)
    if required > free:
        return text + "\n" + _("The destination may run out of space."), True
    return text, False


def inspect_files(paths, folder, fmt=None):
    """Conservative warning for full-size RAW exports, exact source bytes for copies."""
    total = conflicts = 0
    seen = set()
    for p in paths:
        name = f"{p.stem}_NDEX.{fmt}" if fmt else p.name
        target = folder / name
        if target in seen or target.exists() or target.is_symlink():
            conflicts += 1
        seen.add(target)
        try:
            total += p.stat().st_size
        except OSError:
            pass  # The per-file export records unreadable inputs.
    summary, low = space_summary(folder, total * (5 if fmt == "png" else 1))
    text = _("{count} files · {conflicts} name conflicts").format(count=len(paths), conflicts=conflicts)
    if fmt:
        text += "\n" + _("Existing names receive a number. Original files are preserved.")
    return f"{folder}\n{text}\n{summary}", low, conflicts
