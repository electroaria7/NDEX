"""Read job manifests back so the apps can show what a job actually did.

Phase 2 writes manifests under ``%LOCALAPPDATA%/NDEX/manifests/``. This module
is the read side: it finds them, summarizes them, and groups their items by
status. Nothing here touches photographs or rewrites a manifest.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import cached_property
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from ndex_common.i18n import _
from ndex_common.manifest import TYPES, load_manifest, manifests_dir

# Internal keys -> English source text. Display goes through type_text() and
# app_text() so the active language applies; the keys are what manifests hold.
TYPE_LABELS = {
    "backup": "Backup",
    "extract": "Extract",
    "export": "Export",
    "select_handoff": "Send to Frame",
}

APP_LABELS = {
    "ndex_one": "NDEX One",
    "image_manager": "Image Manager",
    "auto_selector": "Auto Selector",
    "raw": "NDEX RAW",
    "frame": "NDEX Frame",
}


def type_text(job_type: str) -> str:
    """Translated name of a job type (the key itself when unknown)."""
    names = {
        "backup": _("Backup"),
        "extract": _("Extract"),
        "export": _("Export"),
        "select_handoff": _("Send to Frame"),
    }
    return names.get(job_type, job_type)


def app_text(app: str) -> str:
    """Translated name of an app (the key itself when unknown)."""
    names = {
        "ndex_one": _("NDEX One"),
        "image_manager": _("Image Manager"),
        "auto_selector": _("Auto Selector"),
        "raw": "NDEX RAW",
        "frame": _("NDEX Frame"),
    }
    return names.get(app, app)


def count_text(key: str) -> str:
    """Translated word for a manifest count key such as ``copied``."""
    names = {
        "copied": _("copied"),
        "exported": _("exported"),
        "written": _("written"),
        "selected": _("selected"),
        "overwritten": _("overwritten"),
        "skipped": _("skipped"),
        "pending": _("pending"),
        "ambiguous": _("ambiguous"),
        "missing": _("missing"),
        "failed": _("failed"),
    }
    return names.get(key, key)

# The job types each app writes, so "latest per app" can read the
# latest-{app}-{type}.json pointers instead of listing the whole folder.
APP_TYPES = {
    "ndex_one": ("backup",),
    "image_manager": ("select_handoff", "backup", "export"),
    "auto_selector": ("extract",),
    "raw": ("export",),
    "frame": ("export",),
}

# Manifest names carry their own UTC stamp: {type}-{stamp}[-n].json.
_STAMP = re.compile(r"-(" + chr(92) + "d{8}T" + chr(92) + "d{6}Z)(?:-(" + chr(92) + "d+))?" + chr(92) + ".json$")

# Counts worth showing, in the order a reader cares about them.
COUNT_ORDER = ("copied", "exported", "written", "selected", "overwritten", "skipped", "pending", "ambiguous", "missing", "failed")

# Item statuses that mean the file did not make it.
PROBLEM_STATUSES = frozenset({"failed", "error", "ambiguous", "missing"})


@dataclass(frozen=True)
class JobItem:
    path: str
    status: str
    detail: str = ""
    destination: str = ""

    @property
    def is_problem(self) -> bool:
        return self.status.casefold() in PROBLEM_STATUSES

    @property
    def name(self) -> str:
        """The file name alone, for either kind of path separator."""
        text = self.path.replace(chr(92), "/").rstrip("/")
        return text.rsplit("/", 1)[-1] if text else _("(no path)")

    @property
    def folder(self) -> str:
        """The folder the file lives in, or an empty string."""
        text = self.path.replace(chr(92), "/").rstrip("/")
        if "/" not in text:
            return ""
        head = text.rsplit("/", 1)[0]
        return head.replace("/", chr(92)) if chr(92) in self.path else head

    @property
    def problem_line(self) -> str:
        """``name — reason`` for a results list; just the name without a reason."""
        return f"{self.name} — {self.detail}" if self.detail else self.name


@dataclass(frozen=True)
class JobReport:
    """One manifest, parsed into what a results view needs."""

    manifest_path: Path
    type: str
    app: str
    created_at: str
    source: str = ""
    destination: str = ""
    counts: Mapping[str, int] = field(default_factory=dict)
    items: tuple[JobItem, ...] = ()
    context: Mapping[str, Any] = field(default_factory=dict)
    folders: Mapping[str, str] = field(default_factory=dict)

    @property
    def type_label(self) -> str:
        if self.type == "export" and self.context.get("operation") == "xmp":
            return _("XMP Export")
        if self.type == "select_handoff" and self.context.get("target") == "auto_selector":
            return _("Send to Auto Selector")
        if self.type == "select_handoff" and self.context.get("target") == "raw":
            return _("Edit in RAW")
        return type_text(self.type)

    @property
    def app_label(self) -> str:
        return app_text(self.app)

    @property
    def cancelled(self) -> bool:
        return bool(self.context.get("cancelled"))

    @cached_property
    def problems(self) -> tuple[JobItem, ...]:
        # Cached: a results window asks several times per selection, and a
        # backup manifest can carry thousands of items.
        return tuple(item for item in self.items if item.is_problem)

    @property
    def has_problems(self) -> bool:
        return self.failed_count > 0

    @property
    def list_label(self) -> str:
        """A short row for the job list: marker, type, time, and the outcome."""
        outcome = (
            _("{count} failed").format(count=self.failed_count) if self.has_problems else self.count_summary
        )
        label = f"{self.type_label} {_('(cancelled)')}" if self.cancelled else self.type_label
        # Outcome before time: a narrow list truncates the tail, and the
        # outcome is the part worth seeing.
        text = f"{label} - {outcome} - {self.display_time}"
        return f"⚠ {text}" if self.has_problems else text

    @property
    def failed_count(self) -> int:
        """Problems the manifest counted, falling back to counting items."""
        counted = sum(int(self.counts.get(key, 0)) for key in ("failed", "ambiguous", "missing"))
        return counted or len(self.problems)

    @property
    def display_time(self) -> str:
        """``created_at`` as local time, or the raw value when it will not parse."""
        try:
            stamp = datetime.strptime(self.created_at, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            return self.created_at
        local = stamp.replace(tzinfo=timezone.utc).astimezone()
        return local.strftime(_("%Y-%m-%d %H:%M"))

    @property
    def count_summary(self) -> str:
        """``42 copied, 3 skipped, 1 failed`` — only non-zero counts."""
        parts = [
            _("{count} {label}").format(count=int(self.counts[key]), label=count_text(key))
            for key in COUNT_ORDER
            if int(self.counts.get(key, 0)) > 0
        ]
        if not parts:
            return _("nothing recorded")
        return ", ".join(parts)

    @property
    def headline(self) -> str:
        """One line for a card or list row."""
        text = f"{self.type_label} - {self.display_time} - {self.count_summary}"
        if self.cancelled:
            text = f"{text} {_('(cancelled)')}"
        return text

    def items_by_status(self) -> dict[str, tuple[JobItem, ...]]:
        """Items grouped by status, problems first, then alphabetical."""
        grouped: dict[str, list[JobItem]] = {}
        for item in self.items:
            grouped.setdefault(item.status or "unknown", []).append(item)
        ordered = sorted(
            grouped,
            key=lambda status: (status.casefold() not in PROBLEM_STATUSES, status.casefold()),
        )
        return {status: tuple(grouped[status]) for status in ordered}

    def problem_paths(self) -> list[str]:
        return [item.path for item in self.problems if item.path]


def read_report(path: Path) -> JobReport | None:
    """Parse one manifest file, or None when it is missing or not a manifest."""
    payload = load_manifest(Path(path))
    if payload is None:
        return None
    return _from_payload(Path(path), payload)


def latest_report(app: str, type: str, root: Path | None = None) -> JobReport | None:
    """The ``latest-{app}-{type}.json`` pointer a finished job leaves behind."""
    if type not in TYPES:
        raise ValueError(f"Unknown manifest type: {type}")
    return read_report(manifests_dir(root) / f"latest-{app}-{type}.json")


def iter_reports(
    *,
    root: Path | None = None,
    apps: Iterable[str] | None = None,
    types: Iterable[str] | None = None,
) -> Iterator[JobReport]:
    """Timestamped manifests, newest first, parsed one at a time.

    The order comes from the stamp in each file name, which the writer
    chose from the job's own clock. File times would do until the folder
    is restored from a backup, when they say when the copy happened.
    Ordering by name costs one directory listing and no stat, and callers
    that want a few stop early.
    """
    wanted_apps = set(apps) if apps is not None else None
    wanted_types = set(types) if types is not None else None

    try:
        candidates = [
            path
            for path in manifests_dir(root).glob("*.json")
            # latest-* files duplicate a timestamped manifest; skip them here.
            if not path.name.startswith("latest-")
        ]
    except OSError:
        return
    candidates.sort(key=name_order, reverse=True)
    for candidate in candidates:
        report = read_report(candidate)
        if report is None:
            continue
        if wanted_apps is not None and report.app not in wanted_apps:
            continue
        if wanted_types is not None and report.type not in wanted_types:
            continue
        yield report


def recent_reports(
    *,
    root: Path | None = None,
    apps: Iterable[str] | None = None,
    types: Iterable[str] | None = None,
    limit: int = 20,
) -> list[JobReport]:
    """Timestamped manifests, newest first. ``limit=0`` returns all of them."""
    reports: list[JobReport] = []
    for report in iter_reports(root=root, apps=apps, types=types):
        reports.append(report)
        if limit > 0 and len(reports) >= limit:
            break
    # The name stamp decided which to read; the recorded time decides the
    # order, with the name stamp breaking ties the same way.
    reports.sort(key=lambda report: (report.created_at, name_order(report.manifest_path)), reverse=True)
    return reports


def name_order(path: Path) -> tuple[str, int, str]:
    """Sort key from the stamp in a manifest name; unstamped names sort last."""
    match = _STAMP.search(path.name)
    if match is None:
        return ("", 0, path.name)
    return (match.group(1), int(match.group(2) or 0), path.name)


def path_key(path: Path | str) -> str:
    """One spelling of a path for set membership and equality.

    Case-folded on Windows, otherwise as given. It does not resolve
    symlinks or short names: a retry compares what a manifest recorded with
    what the app has open, and both came from the same file dialogs.
    """
    return os.path.normcase(str(path))


def same_path(left: Path | str, right: Path | str) -> bool:
    return path_key(left) == path_key(right)


def index_of(reports: Sequence[JobReport], manifest: Path | None) -> int:
    """Row of the report for ``manifest``, or 0 when it is not listed."""
    if manifest is None:
        return 0
    for index, report in enumerate(reports):
        if same_path(report.manifest_path, manifest):
            return index
    return 0


def default_index(reports: Sequence[JobReport], manifest: Path | None = None) -> int:
    """Row to select on open.

    A named job wins. Otherwise the newest job that has problems, since that
    is what someone opening the window is most likely looking for; with no
    problems anywhere, the newest job. ``reports`` is newest first.
    """
    if manifest is not None:
        for index, report in enumerate(reports):
            if same_path(report.manifest_path, manifest):
                return index
    for index, report in enumerate(reports):
        if report.has_problems:
            return index
    return 0


def including(
    reports: list[JobReport], manifest: Path | None, *, apps: Iterable[str] | None = None
) -> list[JobReport]:
    """``reports`` with the job for ``manifest`` read in when it is not listed.

    A --retry can name a job that has aged out of the recent list. Reading
    it in keeps the hop landing on the job it was about. ``apps`` is the
    same filter the list was built with: a window whose Retry button runs
    backups must not be handed an extract job to run.
    """
    if manifest is None:
        return reports
    if any(same_path(report.manifest_path, manifest) for report in reports):
        return reports
    selected = read_report(manifest)
    if selected is None or (apps is not None and selected.app not in set(apps)):
        return reports
    return [selected, *reports]


def latest_reports_by_app(apps: Iterable[str], *, root: Path | None = None) -> dict[str, JobReport]:
    """The newest finished job of each app, from the latest-* pointer files.

    Every write refreshes ``latest-{app}-{type}.json``, so this reads at
    most a few small files per app and never lists the folder. An app that
    has never run a job is simply absent.
    """
    latest: dict[str, JobReport] = {}
    for app in apps:
        for type in APP_TYPES.get(app, ()):
            report = latest_report(app, type, root=root)
            if report is None:
                continue
            if app not in latest or report.created_at > latest[app].created_at:
                latest[app] = report
    return latest


def _from_payload(path: Path, payload: Mapping[str, Any]) -> JobReport:
    counts = payload.get("counts")
    counts = {str(key): _as_int(value) for key, value in counts.items()} if isinstance(counts, dict) else {}
    context = payload.get("context")
    context = dict(context) if isinstance(context, dict) else {}
    folders = payload.get("folders")
    folders = {str(key): str(value) for key, value in folders.items()} if isinstance(folders, dict) else {}
    return JobReport(
        manifest_path=path,
        type=str(payload.get("type") or ""),
        app=str(payload.get("app") or ""),
        created_at=str(payload.get("created_at") or ""),
        source=str(payload.get("source") or ""),
        destination=str(payload.get("destination") or ""),
        counts=counts,
        items=tuple(_read_items(payload.get("items"))),
        context=context,
        folders=folders,
    )


def _read_items(raw: Any) -> Iterable[JobItem]:
    if not isinstance(raw, (list, tuple)):
        return ()
    items: list[JobItem] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        items.append(
            JobItem(
                path=str(entry.get("path") or ""),
                status=str(entry.get("status") or "unknown"),
                detail=str(entry.get("detail") or entry.get("message") or ""),
                destination=str(entry.get("destination") or ""),
            )
        )
    return items


def save_csv(report: JobReport, path: Path) -> None:
    """Export the recorded counts and rows. Never infer missing rows from a sampled history."""
    import csv

    def safe(value):
        text = str(value)
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text

    if path.suffix.lower() != ".csv":
        raise ValueError(_("Choose a new CSV file."))
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["app", "job", "utc", "row", "status", "count", "path", "destination", "detail"])
        prefix = [safe(report.app), safe(report.type), safe(report.created_at)]
        for status, count in report.counts.items():
            writer.writerow([*prefix, "total", safe(status), count, safe(report.source),
                             safe(report.destination), "cancelled" if report.cancelled else ""])
        for item in report.items:
            writer.writerow([*prefix, "file" if item.path else "summary", safe(item.status), "",
                             safe(item.path), safe(item.destination), safe(item.detail)])


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
