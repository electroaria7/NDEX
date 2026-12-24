# NDEX 0.9.7 Beta — build and release validation

Validation date: 2026-12-24. File hashes are published with the release in `SHA256SUMS-0.9.7.txt`.

## Source checks

| Suite | Tests |
| --- | ---: |
| Common / One / integration | 292 |
| Image Manager | 112 |
| Auto Selector | 74 |
| Launcher | 27 |
| RAW | 79 |
| Frame | 230 |
| **Total** | **814** |

One test is skipped on Windows and five on Linux because they cover the other system's behavior. CI runs the suites on Windows with Python 3.10 and 3.12, and on Linux in the container used for packaging (Ubuntu 22.04, Python 3.10).

## Package checks

Both packages use the same checks, with disposable photos, Korean paths and isolated application data.

- `tests/smoke_release.py`: every file matches `SHA256SUMS.txt`, all six programs carry the release version, and the backup → scan → extract → repeated extract → frame sequence keeps originals and user-edited XMP unchanged.
- `ndex_raw/tests/smoke_packaged.py`: 16-bit export, EXIF, lens profile, color fringing, noise, AI noise reduction on the CPU and batch export match the source renderer.
- Linux only, `tests/smoke_gui.py`: each program opens its window on an X11 display. The package also started on a plain Ubuntu 24.04 image without Python packages or ExifTool.

The screen check found that One's options panel stayed blank on Linux although every unit test passed. It was fixed and a regression test was added.

## Limits

- Linux: real desktops, Wayland, file dialogs of specific desktops, Intel GPU acceleration, SD cards and distributions other than Ubuntu were not checked.
- The RAW smoke test uses synthetic sensor data. RAW support varies by camera; see [RAW compatibility](RAW_Compatibility.md) for the metadata and preview samples checked for 0.9.6.
- Korean text is complete in NDEX RAW. 789 of the suite's 979 strings are still untranslated and appear in English in the other apps.
- Lightroom interoperability, mixed-DPI multi-monitor use and large RAW/SD-card workloads remain unverified.
- Windows programs are unsigned.
