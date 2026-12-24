# NDEX — Photo Workflow Suite

[한국어](README.ko.md)

**Public beta · 0.9.7**

Desktop tools for Windows and Linux: backup → select → extract masters → develop RAW → frame & export.

Each app can run alone. Together they share XMP sidecars and one settings file. RAW-sidecar ratings and explicit re-reading were verified in Evoto 7.3.5; NDEX's custom labels/Pick do not become Evoto colors/flags. Lightroom interoperability remains unverified.

This is a **public beta**, not a 1.0 product. EXEs are unsigned, so Windows SmartScreen may warn. Expect more changes before a stable release.

## Public beta

- Current version: **0.9.7 Beta**. Windows: `NDEX_v0.9.7.zip` (portable) and `NDEX_Setup_0.9.7.exe` (installer). Linux (experimental, 64-bit): `NDEX_v0.9.7-linux-x86_64.tar.gz`. See the [0.9.7 Beta release](https://github.com/electroaria7/NDEX/releases/tag/v0.9.7) for downloads.
- GitHub tags `v1.0.0` and `v1.0.1` were this same beta line with a premature stable number. Historical downloads, including `v0.9.6`, remain available separately.
- If `NDEX_Setup_1.0.1.exe` is already installed, uninstall it before installing `0.9.7`. Windows treats `0.9.7` as older than `1.0.1`.
- Changelog: [PATCH_NOTES.md](PATCH_NOTES.md).

## Quick start

**What's new in 0.9.7**

- **NDEX RAW** joins the suite as step 4. Develop RAW files with light, color, curve, HSL and mask controls, automatic lens corrections and local AI noise reduction. Sync edits across photos and batch-export 16-bit PNG or JPEG.
- The workflow now has five steps, and finished RAW exports can go straight to Frame.
- **Linux (experimental):** all six apps run from one portable folder.

The interface is Korean throughout NDEX RAW. The other apps offer Korean only in part and show English for the rest. Lightroom interoperability, mixed-DPI multi-monitor use and large RAW/SD-card workloads remain unverified. See the [validation record](docs/Release_Validation_0.9.7.md) and the [consolidated roadmap](https://github.com/electroaria7/NDEX/blob/main/docs/obsidian/NDEX/Roadmap.md).

Cancellation takes effect after the current file's copy, verification, or render, or the current metadata batch. One waits for analysis to finish when closing during analysis.

**Windows package (recommended)**

1. Download `NDEX_v0.9.7.zip` from the [0.9.7 Beta release](https://github.com/electroaria7/NDEX/releases/tag/v0.9.7).
2. Unzip the folder. Keep `Apps\` together.
3. Double-click `NDEX_Launcher.exe`.
4. Use the five cards: **1. Backup** → **2. Select & Rate** → **3. Extract** → **4. Develop RAW** → **5. Frame & Export**.

**Installed (`NDEX_Setup_0.9.7.exe`)**

1. Run the installer. The verified default path on 64-bit Windows is `C:\Program Files (x86)\NDEX`; you can choose another folder during setup.
2. Open **NDEX Launcher** from the Start menu or the desktop icon.
3. Follow the same five cards.

**Linux package (experimental)**

For 64-bit x86 distributions with glibc 2.35 or newer, such as Ubuntu 22.04 and later.

1. Download and unpack the archive, then start the Launcher:

   ```bash
   tar xzf NDEX_v0.9.7-linux-x86_64.tar.gz
   ./NDEX_v0.9.7-linux-x86_64/NDEX_Launcher
   ```

2. Keep the folder together: the apps share `_internal`.
3. Perl is required to read RAW metadata. Desktop systems normally have it and the graphics libraries. On a minimal Ubuntu or Debian system, run `sudo apt install perl libgl1 libegl1 fonts-noto-cjk`; the last package provides Korean text.

Settings, edits and logs are stored in `~/.local/share/NDEX` (or `$XDG_DATA_HOME/NDEX`). The package was run on an X11 test display with Ubuntu 22.04 and 24.04. Real desktops, Wayland, Intel GPU acceleration and SD-card use on Linux have not been checked. Please report problems on GitHub.

This GitHub `main` branch is **source code**, not the install package.

**From source (developers)**

```powershell
pip install -r requirements.txt
python -m ndex_launcher.main
```

First launch of a one-file EXE can take a few seconds while it unpacks.

## Apps

| App | Role |
| --- | --- |
| **NDEX Launcher** | Five-step dashboard, Continue last session, launch each app |
| **NDEX One** | Camera/SD → date-folder library. Atomic copy, size/SHA-256 verify, hash duplicate skip |
| **NDEX Image Manager** | JPG/RAW pair browse, Pick/stars, select backup, XMP export |
| **NDEX Auto Selector** | Match select JPGs to RAW masters + XMP (can carry JPG star ratings) |
| **NDEX RAW** | Filmstrip, edit sync, native pixel inspection, color and local masks, batch PNG/JPEG export |
| **NDEX Frame** | Place finished Masters on a crop-free canvas and export color-managed Instagram JPEG/PNG/WebP |

Supported RAW: CR3 · CR2 · CRW · ARW · SRF · SR2 · NEF · NRW · DNG (Auto Selector)  
Filename matching: Canon `IMG_0001` · Nikon `DSC_0001`/`_DSC0001` · Sony `DSC00001`. Exact names take priority; a camera ID inside a renamed JPG can match a RAW whose name begins with that ID. Prefixed RAW names require an exact filename match.

NDEX Frame input: JPG/JPEG · PNG · TIFF. Masters and existing outputs are never overwritten.

## Workflow

```
Camera/SD ─▶ NDEX One ─▶ date library
                              │  "Open in Image Manager"
                              ▼
                    NDEX Image Manager ─▶ Pick/stars ─▶ XMP export
                              │  "Send to Auto Selector"
                              ▼
                     NDEX Auto Selector ─▶ work folder (RAW + XMP)
                              ▼
                          NDEX RAW ─▶ PNG / JPEG
                              ▼
                          NDEX Frame ─▶ Instagram deliverables
```

## NDEX RAW

Use **Open in NDEX RAW** after extraction to open the work folder. Previews and full-resolution exports share one linear RGB development pipeline. Edits are saved locally and leave RAW files and XMP sidecars intact. Identical copies share an edit by content. Open previously edited files in their original location once before moving them.

Filter the filmstrip by XMP rating and use Ctrl or Shift to select photos for sync. Inspect native pixels and the RGB histogram, then refine color or paint local masks. **Batch export** saves selected or all photos as 16-bit PNG or JPEG and can send completed PNGs to Frame together. The CLI equivalent is `python -m ndex_raw --source INPUT --batch OUTPUT --frame`. The Korean guide is in `ndex_raw/README.md` in the source tree and `Docs/NDEX_RAW.md` in the packages.

## NDEX Frame

Preview and export use the same crop-free FIT layout. Frame Preset and Output Profile are independent.

Defaults: Frame Preset **White 3:4**, Output Profile **Instagram Feed HQ** (1080×1440 JPEG, Quality 95, 4:4:4, sRGB ICC).

| Control | What it does |
| --- | --- |
| **Ratio** | `3:4` · `4:5` · `1:1`, or type numbers. Applies to **all loaded photos** |
| **Background** | White · Bright Gray · Medium Gray · Black swatches, or **Custom…**. All photos |
| **Photo Size** | Slider or `80%` · `90%` · `95%`. **Selected photo** only |
| **Apply Current Framing to All** | Copies current ratio, background, size, and position to every photo |

Set **Output Folder**, then **Export Selected** or **Export All**. A progress bar shows `filename · current / total`. **Cancel** stops the batch. Existing files are skipped or auto-renamed.

Frame data: `%LOCALAPPDATA%\NDEX\Frame\`  
Shared settings `frame` section: `%LOCALAPPDATA%\NDEX\config\settings.json`

## Package layout

```
NDEX_v0.9.7\                  also installed as C:\Program Files\NDEX\
  NDEX_Launcher.exe           start here
  SHA256SUMS.txt
  Apps\
    NDEX_One.exe
    NDEX_Image_Manager.exe
    NDEX_Auto_Selector.exe
    NDEX_RAW.exe
    NDEX_Frame.exe
  Docs\
    README.md                 this file (English)
    README.ko.md              same content in Korean
    PATCH_NOTES.md
    NDEX_RAW.md               NDEX RAW guide (Korean)
    FRAME_PATCH_NOTES.md
    LICENSE
    TERMS.md
    TERMS.ko.md
    THIRD_PARTY_NOTICES.md
    Licenses\
```

Start Menu **NDEX** has numbered shortcuts 1–5 plus Launcher. The Linux archive has the six programs at the top level next to `_internal/` and `Docs/`. Changelog: [PATCH_NOTES.md](PATCH_NOTES.md).

## Build

Windows, Python 3.10+, `pip install -r requirements.lock` (Pillow, PySide6, NumPy, rawpy, lensfunpy), PyInstaller 6.11.1. Installer also needs Inno Setup (`ISCC`). Use `-Preview` for a separate portable build under `release\NDEX_preview\`.

```powershell
powershell -ExecutionPolicy Bypass -File .\build_all.ps1
powershell -ExecutionPolicy Bypass -File .\build_all.ps1 -Installer
```

Output: `release\NDEX_v0.9.7\` (portable package) and `release\NDEX_Setup_0.9.7.exe`.

The Linux package is built in the container from `build/linux/Dockerfile`; CI does the same on every pull request.

```bash
cp requirements.lock build/linux/ && docker build -t ndex-linux build/linux
docker run --rm -v "$PWD:/work" ndex-linux python3 build/linux/build_linux.py release
```

```powershell
python -m ndex_launcher.main
python main.py
python -m dsb_image_manager.main
python -m ndex_auto_selector.main
python -m ndex_raw
python -m ndex_frame
```

## Tests

```powershell
python -m unittest discover -s tests
python -m unittest discover -s dsb_image_manager\tests
python -m unittest discover -s ndex_auto_selector\tests
python -m unittest discover -s ndex_launcher\tests
python -m unittest discover -s ndex_raw\tests
python -m unittest discover -s ndex_frame\tests
powershell -ExecutionPolicy Bypass -File .\ndex_frame\tests\smoke_packaged.ps1
```

## Repository layout

```
ndex_common/          shared xmp · rating · launch · settings · branding · version
src/ + main.py        NDEX One
dsb_image_manager/    NDEX Image Manager
ndex_auto_selector/   NDEX Auto Selector
ndex_raw/             NDEX RAW
ndex_frame/           NDEX Frame
ndex_launcher/        NDEX Launcher
build/, *_package.ps1 PyInstaller / Inno Setup
vendor/exiftool/      ExifTool (CR3 metadata and previews)
```

## License and user agreement

NDEX is free open-source software under the [MIT License](LICENSE). Installing or running it means you accept the [User Agreement](TERMS.md) ([한국어](TERMS.ko.md)).

Your photographs stay on your computer. There is no warranty. Third-party components (Qt/PySide6, Pillow, ExifTool) keep their own licenses; see `THIRD_PARTY_NOTICES.md`.
