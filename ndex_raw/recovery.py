"""Reopen an interrupted batch from Launcher without decoding a photo in the editor."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event

from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressDialog

from ndex_common.i18n import _
from ndex_common.preflight import inspect_files
from ndex_common.progress import Progress
from ndex_common.raw_formats import is_raw_path
from ndex_common.report import iter_reports, read_report
from ndex_common.retry import retryable
from ndex_raw import batch


def recovery_plan(path, choose_folder=None):
    report = read_report(path)
    if not report or report.app != "raw" or not retryable(report):
        raise ValueError(_("No unfinished RAW files in this job."))
    # An older row stays visible in history. Never enqueue it a second time
    # after a newer retry has already accounted for its unfinished files.
    for newer in iter_reports(root=path.parent.parent, apps=("raw",), types=("export",)):
        if newer.manifest_path == path:
            break
        if newer.context.get("continued_from") == str(path):
            raise ValueError(_("Use the latest RAW batch in Launcher Job Results."))
    ctx = report.context
    options = batch.Options(Path(report.destination), ctx["format"], ctx["quality"],
                            ctx["long_edge"], ctx["frame"])
    if type(options.quality) is not int or type(options.edge) is not int or type(options.frame) is not bool:
        raise ValueError(_("Invalid RAW job."))
    if options.folder.is_absolute() and not options.folder.is_dir() and choose_folder:
        options = replace(options, folder=choose_folder(_("Select Output Folder"), options.folder))
    if not options.folder.is_absolute() or not options.folder.is_dir():
        raise ValueError(_("Reconnect the output folder before resuming."))
    paths = [Path(item.path) for item in report.items if item.status in ("pending", "failed")]
    if (not paths or len(set(paths)) != len(paths)
            or any(item.status not in ("pending", "failed", "exported")
                   or (item.status == "exported" and not Path(item.destination).is_absolute())
                   for item in report.items)
            or not all(p.is_absolute() and is_raw_path(p) for p in paths)):
        raise ValueError(_("Invalid RAW job."))
    if choose_folder:
        # Map missing folders individually. Never scan an unrelated directory.
        replacements = {}
        for i, source in enumerate(paths):
            parent = source.parent
            if parent not in replacements:
                replacements[parent] = parent if parent.is_dir() else choose_folder(_("Locate RAW folder"), parent)
            paths[i] = replacements[parent] / source.name
        if len(set(paths)) != len(paths):
            raise ValueError(_("Invalid RAW job."))
    return paths, options


def confirm_export(parent, paths, options):
    text, low, _conflicts = inspect_files(paths, options.folder, options.format)
    info = _("Export {format} · quality {quality} · long edge {edge}").format(
        format=options.format.upper(), quality=options.quality if options.format == "jpg" else "—",
        edge=options.edge or _("Original"))
    if options.frame:
        info += " → NDEX Frame"
    box = QMessageBox(parent)
    box.setTextFormat(Qt.PlainText)
    box.setWindowTitle("NDEX RAW")
    box.setText(info + "\n\n" + text)
    box.setDetailedText("\n".join(map(str, paths)))
    box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
    box.setDefaultButton(QMessageBox.Cancel if low else QMessageBox.Ok)
    return box.exec() == QMessageBox.Ok


def retry_dialog(path):
    def choose_folder(title, old):
        name = QFileDialog.getExistingDirectory(None, f"{title} · {old}")
        if not name:
            raise InterruptedError
        return Path(name)

    try:
        paths, options = recovery_plan(path, choose_folder)
    except InterruptedError:
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        QMessageBox.warning(None, "NDEX RAW", str(exc))
        return 1
    if not confirm_export(None, paths, options):
        return 0
    cancel = Event()
    clock = Progress()
    dialog = QProgressDialog(_("Processing…"), _("Cancel"), 0, len(paths))
    dialog.setWindowTitle("NDEX RAW")
    dialog.setMinimumWidth(440)
    dialog.setAutoClose(False)
    dialog.canceled.connect(cancel.set)
    loop = QEventLoop()
    progress = (0, "")

    def update(index, total, name):
        nonlocal progress
        progress = index - 1, name

    def tick():
        if future.done():
            loop.quit()
        elif not cancel.is_set():
            done, name = progress
            dialog.setValue(done)
            dialog.setLabelText(f"{done}/{len(paths)}{clock.suffix(done, len(paths))} · {name}")

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(batch.run, paths, options, cancel, update, previous=path)
        timer = QTimer()
        timer.timeout.connect(tick)
        timer.start(100)
        dialog.show()
        loop.exec()
        timer.stop()
        dialog.hide()
        result = future.result()
    summary = _("Completed · {count}").format(count=len(result.outputs))
    if result.cancelled:
        summary = _("Canceled") + " · " + summary
    if result.errors:
        QMessageBox.warning(None, "NDEX RAW", summary + "\n" + result.errors[0])
    else:
        QMessageBox.information(None, "NDEX RAW", summary)
    return int(bool(result.errors))
