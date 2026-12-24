"""Workflow session state for the NDEX Launcher.

Reads explicit session documents (and legacy last-folder keys) to show where
the user left off, and builds Continue handoff arguments. Missing folders
fall back to Start Fresh (``--open`` only). Each step also carries the most
recent finished job for that app, read back from its manifest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ndex_common import session as workflow_session
from ndex_common.i18n import _
from ndex_common.report import JobReport, latest_reports_by_app
from ndex_common.settings import load_all


def folder_display_name(path: str) -> str:
    """The last component of a folder path, or the path itself for a drive root."""
    text = str(path or "").strip()
    if not text:
        return ""
    trimmed = text.rstrip("\\/")
    name = trimmed.replace("\\", "/").rsplit("/", 1)[-1]
    if not name or name.endswith(":"):
        return text
    return name


@dataclass(slots=True)
class StepState:
    key: str
    title: str
    description: str
    last_folder: str = ""
    launch_args: list[str] = field(default_factory=list)
    number: str = ""
    short_title: str = ""
    last_manifest: str = ""
    handoff_ready: bool = False
    last_result: JobReport | None = None

    @property
    def result_text(self) -> str:
        """What the app's most recent finished job did, for the card."""
        if self.last_result is None:
            return _("No job results yet")
        return self.last_result.headline

    @property
    def result_is_problem(self) -> bool:
        """True when the latest job left failed, ambiguous, or missing files."""
        return self.last_result is not None and self.last_result.failed_count > 0

    @property
    def status_tooltip(self) -> str:
        """The full path behind the short ``Last:`` line."""
        folder_ready = bool(self.last_folder) and Path(self.last_folder).is_dir()
        if self.handoff_ready and not folder_ready:
            return self.last_manifest
        return self.last_folder

    @property
    def has_session(self) -> bool:
        return self.launch_args != ["--open"]

    @property
    def status_text(self) -> str:
        folder_ready = bool(self.last_folder) and Path(self.last_folder).is_dir()
        if self.handoff_ready and not folder_ready:
            return _("Last handoff: {name}").format(name=folder_display_name(self.last_manifest))
        if not self.last_folder:
            return _("No previous session")
        if not folder_ready:
            return _("Last folder missing: {name}").format(name=folder_display_name(self.last_folder))
        return _("Last: {name}").format(name=folder_display_name(self.last_folder))


def gather_workflow_state() -> list[StepState]:
    data = load_all()
    documents = workflow_session.latest_from_settings(data)

    steps = [
        StepState(
            key="ndex_one",
            title=_("1. Backup - NDEX One"),
            short_title=_("Backup"),
            number="01",
            description=_("Copy camera or SD files into the date-based library."),
        ),
        StepState(
            key="image_manager",
            title=_("2. Select & Rate - Image Manager"),
            short_title=_("Select & Rate"),
            number="02",
            description=_("Browse pairs, pick, rate, and export XMP sidecars."),
        ),
        StepState(
            key="auto_selector",
            title=_("3. Extract - Auto Selector"),
            short_title=_("Extract"),
            number="03",
            description=_("Match selected JPGs to RAW masters and write XMP."),
        ),
        StepState(
            key="raw",
            title=_("4. Develop - NDEX RAW"),
            short_title=_("Develop RAW"),
            number="04",
            description=_("Adjust light and color, straighten and crop RAW files."),
        ),
        StepState(
            key="frame",
            title=_("5. Frame & Export - NDEX Frame"),
            short_title=_("Frame & Export"),
            number="05",
            description=_("Place masters on a crop-free canvas for Instagram."),
        ),
    ]

    results = latest_reports_by_app(step.key for step in steps)

    for step in steps:
        document = documents[step.key]
        step.last_result = results.get(step.key)
        step.last_folder = workflow_session.preferred_folder(document)
        handoff = workflow_session.usable_handoff(document) if step.key == "frame" else ""
        step.handoff_ready = bool(handoff)
        step.last_manifest = handoff or str(document.get("last_manifest") or "")
        step.launch_args = workflow_session.launch_args(document)
    return steps

