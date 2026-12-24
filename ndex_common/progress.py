"""Per-job estimates based on completed files, not the file being decoded."""
from time import monotonic

from ndex_common.i18n import _


class Progress:
    def __init__(self):
        self.start = monotonic()

    def suffix(self, done, total):
        if not total or done < 0:
            return ""
        percent = min(100, int(100 * done / total))
        elapsed = monotonic() - self.start
        text = f" · {percent}%"
        if 0 < done < total and elapsed >= 1:
            seconds = max(1, round(elapsed * (total - done) / done))
            text += _(" · ~{minutes}:{seconds:02d} left").format(minutes=seconds // 60, seconds=seconds % 60)
        return text
