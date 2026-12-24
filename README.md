# NDEX — Photo Workflow Suite

[한국어](README.ko.md)

**0.9.10 Beta · development build**

Desktop tools for Windows and Linux: backup → select → extract masters → develop RAW → frame & export.

Each app can run alone. Together they share XMP sidecars and one settings file. RAW-sidecar ratings and explicit re-reading were verified in Evoto 7.3.5; NDEX's custom labels/Pick do not become Evoto colors/flags. Lightroom interoperability remains unverified.

This is a **public beta**, not a 1.0 product. EXEs are unsigned, so Windows SmartScreen may warn. Expect more changes before a stable release.

## Public beta

- Build targets include a Windows installer, portable ZIP and experimental Linux x86-64 archive. [Published releases](https://github.com/electroaria7/NDEX/releases)
- GitHub tags `v1.0.0` and `v1.0.1` were this same beta line with a premature stable number. Historical downloads, including `v0.9.6`, remain available separately.
- If `NDEX_Setup_1.0.1.exe` is already installed, uninstall it before installing `0.9.10`. Windows treats `0.9.10` as older than `1.0.1`.
- Changelog: [PATCH_NOTES.md](PATCH_NOTES.md).

## Quick start

**What's new in 0.9.10**

- Experimental NVIDIA CUDA for RAW AI denoising on Windows and Linux. Launcher settings show the detected NVIDIA device and VRAM. Auto tries CUDA when available, otherwise Intel GPU, then retries on CPU if the GPU fails. Explicit selections never switch devices. Requires compute capability 6.0+ and a driver that can load PTX 8.2 generated with CUDA 12.2.
- Open **Job Results** in Launcher to recover interrupted RAW batches. Retry the latest job and locate missing folders if a drive has moved. Check filenames before continuing. Frame receives all available PNGs from that batch, including earlier successes.
- **Save CSV** includes every item reported by new jobs. The on-screen list shows up to 500 successful entries per status. Older sampled reports retain their original limits.
- Use Frame’s **Project** menu to save or open a `.ndexframe` file with source paths, photo layouts, framing and output settings. Keep the photos separately. Direct launch and **Continue** for the same session use the autosave. **Start Fresh** opens an empty workspace.
- Press **B** in Image Manager to compare bursts from the visible list. Shots must have capture times, the same folder and camera model, and gaps of at most one second. Press **C** for a manual comparison.
- Press **Shift+Y** in RAW to cycle before, after and split views. Double-click to center the divider. Sync exposure independently of tones, and crop independently of straightening.
- Use Launcher **Settings → Backup and updates** to check GitHub on demand or transfer language, performance and RAW/Frame presets in JSON. Existing presets are kept. Install optional languages first. Photos, per-photo edits, cache paths and job history are excluded.

**Language and performance**

- Open **Settings** in Launcher to choose English or Korean. Launcher updates immediately. Restart other apps after saving changes.
- **Auto** selects Power saving, Balanced or High performance based on CPU and RAM. Override RAW detail and CPU inference threads, AI device and preview dimensions for RAW and Frame. Automatic AI processing falls back to CPU if the GPU is unavailable.
- Set thumbnail quality and a per-app memory budget for Image Manager, RAW and Frame. Choose a cache folder and size limit for Frame in **Storage and diagnostics**. Clearing generated previews and thumbnails leaves ratings and originals intact. Changing folders preserves the old cache.

Linux support is experimental. Real desktop and SD card workflows need further verification.

Cancellation takes effect after the current file's copy, verification, or render, or the current metadata batch. One waits for analysis to finish when closing during analysis.

**Windows package (recommended)**

1. Locate the Windows portable package `NDEX_v0.9.10.zip`.
2. Unzip the folder. Keep `Apps\` together.
3. Double-click `NDEX_Launcher.exe`.
4. Use the five cards: **1. Backup** → **2. Select & Rate** → **3. Extract** → **4. Develop RAW** → **5. Frame & Export**.

**Installed (`NDEX_Setup_0.9.10.exe`)**

1. Run the installer. The verified default path on 64-bit Windows is `C:\Program Files (x86)\NDEX`; you can choose another folder during setup.
2. Open **NDEX Launcher** from the Start menu or the desktop icon.
3. Follow the same five cards.

**Linux package (experimental)**

For 64-bit x86 distributions with glibc 2.35 or newer, such as Ubuntu 22.04 and later.

1. Download and unpack the archive, then start the Launcher:

   ```bash
   tar xzf NDEX_v0.9.10-linux-x86_64.tar.gz
   ./NDEX_v0.9.10-linux-x86_64/NDEX_Launcher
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

Supported RAW: CR3 · CR2 · CRW · ARW · SRF · SR2 · NEF · NRW · DNG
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

After extraction, **Edit n RAW files** opens copied and verified identical files only. **Open all in RAW** opens the entire work folder. Previews and full-resolution exports share one linear RGB development pipeline. Edits are saved locally and leave RAW files and XMP sidecars intact. Identical copies share an edit by content. Open previously edited files in their original location once before moving them.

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
NDEX_v0.9.10\                  also installed as C:\Program Files\NDEX\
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

Output: `release\NDEX_v0.9.10\` (portable package) and `release\NDEX_Setup_0.9.10.exe`.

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
