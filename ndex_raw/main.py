"""NDEX RAW desktop and headless entry point."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QApplication

from ndex_common import i18n, performance
from ndex_common.crashlog import install_crash_logging
from ndex_raw import batch, detail, engine
from ndex_raw.recipes import initial_edit, recipe_path
from ndex_raw.window import Window


def main(argv=None) -> int:
    performance.initialize()
    parser = argparse.ArgumentParser(description="NDEX RAW")
    parser.add_argument("--open", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--retry", type=Path)
    parser.add_argument("--source", type=Path, help="RAW file or folder")
    parser.add_argument("files", type=Path, nargs="*")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--batch", type=Path, metavar="FOLDER", help="Export files or folders sequentially")
    parser.add_argument("--format", choices=("png", "jpg"))
    parser.add_argument("--quality", type=int)
    parser.add_argument("--long-edge", type=int)
    parser.add_argument("--frame", action="store_true", help="Send completed PNGs to Frame")
    output.add_argument("--export", type=Path, help="Develop one file with saved edits into a new .png or .jpg")
    override = parser.add_mutually_exclusive_group()
    override.add_argument("--original", action="store_true", help="Ignore saved edits in headless export")
    override.add_argument("--profile", choices=("neutral", "standard"), help="Override the export profile")
    override.add_argument("--reference", type=Path, help="Match an uncropped rendering of the same RAW for export")
    parser.add_argument("--no-distortion", action="store_true", help="Skip geometric lens correction")
    parser.add_argument("--no-vignetting", action="store_true", help="Skip lens shading correction")
    parser.add_argument("--no-chromatic-aberration", "--no-ca", action="store_true",
                        help="Skip lateral chromatic aberration correction")
    parser.add_argument("--no-axial-aberration", "--no-loca", action="store_true",
                        help="Skip automatic purple and green axial fringe reduction")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--no-denoise", action="store_true", help="Skip all noise reduction")
    mode.add_argument("--ai-denoise", nargs="?", const="auto", metavar="auto|0-100",
                      help="Denoise Bayer sensor data with the local neural network")
    mode.add_argument("--no-ai-denoise", action="store_true", help="Disable AI and use saved regular settings")
    parser.add_argument("--no-sharpen", action="store_true", help="Skip automatic sharpening")
    parser.add_argument("--check-device", choices=performance.DEVICES, metavar="|".join(performance.DEVICES),
                        help="Denoise a test frame on this device, compare it with the CPU and exit")
    parser.add_argument("--check-output", type=Path, metavar="FILE", help="Also write the --check-device result here")
    args = parser.parse_args(argv)
    if args.check_device:
        return _check_device(args.check_device, args.check_output)
    if args.check_output:
        parser.error("--check-output requires --check-device")
    if args.ai_denoise is not None and args.original:
        parser.error("--original cannot be combined with --ai-denoise")
    if args.ai_denoise not in (None, "auto"):
        if not args.ai_denoise.isdecimal() or len(args.ai_denoise) > 3 or int(args.ai_denoise) > 100:
            parser.error("--ai-denoise requires auto or an integer between 0 and 100")
    paths = ([args.source] if args.source else []) + args.files
    if (args.handoff or args.retry) and (paths or args.export or args.batch or (args.retry and args.handoff)):
        parser.error("Open a single handoff or retry job without other inputs")
    skip_lens = args.no_distortion or args.no_vignetting or args.no_chromatic_aberration or args.no_axial_aberration
    if not args.export and (args.original or args.profile or args.reference or skip_lens
                            or args.no_denoise or args.no_sharpen or args.ai_denoise is not None or args.no_ai_denoise):
        parser.error("Rendering overrides require --export")
    if args.batch:
        try:
            photos = batch.sources(paths, explicit=True)
            if not photos:
                parser.error("No supported RAW files")
            options = batch.Options(args.batch, args.format or "png", 97 if args.quality is None else args.quality,
                                    args.long_edge or 0, args.frame)
            def progress(i, total, name):
                if sys.stderr:
                    print(f"{i}/{total} · {name}", file=sys.stderr)
            report = batch.run(photos, options, progress=progress)
            if sys.stderr:
                for error in report.errors:
                    print(error, file=sys.stderr)
            return 130 if report.cancelled else int(bool(report.errors))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    if args.frame or any(v is not None for v in (args.format, args.quality, args.long_edge)):
        parser.error("Batch options require --batch")
    if args.export:
        if len(paths) != 1 or not paths[0].is_file():
            parser.error("--export requires one RAW file")
        try:
            recipe = recipe_path(paths[0])
            pixels, equipment = engine.decode_photo(paths[0])
            if recipe_path(paths[0]) != recipe:
                raise OSError("The RAW changed while decoding. Please reopen it.")
            if args.original:
                edit = engine.Edit(distortion=False, vignetting=False, chromatic_aberration=False,
                                   axial_aberration=False, denoise=False, sharpen=False)
            else:
                edit = initial_edit(recipe, equipment)[0]
            if skip_lens or args.no_denoise or args.no_sharpen:
                edit = replace(edit, distortion=edit.distortion and not args.no_distortion,
                               vignetting=edit.vignetting and not args.no_vignetting,
                               chromatic_aberration=edit.chromatic_aberration and not args.no_chromatic_aberration,
                               axial_aberration=edit.axial_aberration and not args.no_axial_aberration,
                               denoise=edit.denoise and not args.no_denoise,
                               sharpen=edit.sharpen and not args.no_sharpen)
            if args.ai_denoise is not None:
                amount = None if args.ai_denoise == "auto" else int(args.ai_denoise)
                edit = replace(edit, ai_denoise=True, ai_amount=amount)
            elif args.no_ai_denoise or args.no_denoise:
                edit = replace(edit, ai_denoise=False)
            neural = None
            if edit.ai_denoise:
                neural = engine.decode_ai(paths[0], equipment.iso)
                if recipe_path(paths[0]) != recipe:
                    raise OSError("The RAW changed during AI denoising.")
            if args.profile:
                edit = replace(edit, profile=args.profile, calibration=None)
            if args.reference:
                preview = engine.preview_source(pixels)
                scale = max(preview.shape[:2]) / max(pixels.shape[:2])
                noise = detail.measure(pixels, equipment.iso).at_scale(scale)
                small = replace(neural, pixels=engine.preview_source(neural.pixels)) if neural else None
                calibration, _, _ = engine.match_reference(preview, args.reference, equipment.optics, edit, noise, small)
                edit = replace(edit, profile="reference", calibration=calibration)
            engine.export(pixels, edit, args.export, equipment, neural)
        except Exception as exc:
            if sys.stderr:
                print(exc, file=sys.stderr)
            return 1
        return 0

    install_crash_logging("NDEX RAW")
    i18n.init("raw")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    if args.retry:
        from ndex_raw.recovery import retry_dialog

        app.setQuitOnLastWindowClosed(False)
        return retry_dialog(args.retry)
    if args.handoff:
        from ndex_common.manifest import raw_handoff
        from PySide6.QtWidgets import QMessageBox

        paths = raw_handoff(args.handoff)
        if not paths:
            QMessageBox.warning(None, "NDEX RAW", i18n._("No supported RAW files in this selection."))
            return 1
    window = Window()
    window.show()
    if paths:
        if args.handoff:
            window.open_paths(paths, handoff=args.handoff)
        else:
            window.open_paths(paths)
    return app.exec()


def _check_device(device, output) -> int:
    """Report as one line of JSON; 0 when the device matches the CPU, 1 when it cannot run, 2 when it differs."""
    from ndex_raw import ai

    try:
        check = ai.check(device)
        report = dict(ok=check.ok, device=check.device, seconds=round(check.seconds, 3),
                      cpu_seconds=round(check.cpu_seconds, 3), difference=check.difference, limit=check.limit,
                      megapixels=check.megapixels, skipped=list(check.skipped))
    except Exception as exc:  # a driver may fail in ways no list of errors covers
        report = dict(ok=False, error=str(exc) or type(exc).__name__)
    text = json.dumps(report, ensure_ascii=False)
    if output:
        output.write_text(text, encoding="utf-8")
    if sys.stdout:
        print(text)
    return 0 if report["ok"] else 1 if "error" in report else 2


if __name__ == "__main__":
    raise SystemExit(main())
