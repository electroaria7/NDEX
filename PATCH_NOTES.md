# NDEX Patch Notes

## 0.9.11 Beta

- Image Manager keeps fractions of a second in capture times. Bursts sort in shooting order, and **Compare bursts** (B) offers gaps from 0.3 to 5 seconds. A catalog from an older version has its capture times read once more on the next scan; previews, ratings and picks are kept.
- The compare window loads photos in the background and shows real pixels at **100%**, loading the full resolution when needed. Each pane shows its scale, and RAW files are marked as embedded previews. **Show 4** compares the reference with three candidates. Bursts open four-up.
- Right-click a detail in the compare window to score the sharpness of the same area in each photo, then use **Sort by sharpness** to bring the sharpest candidates to the front. Scores are relative and compare photos of the same size.
- RAW exports include the capture time with its fraction and UTC offset, and the shutter speed.
- Resuming a RAW batch that stopped right after writing a file no longer repeats that photo as `_NDEX_2`.
- Auto AI denoise now tries NVIDIA CUDA, Intel GPU and CPU in that order. **Test AI denoise device** in Launcher Settings runs a test frame on the selected device in a separate process and compares the result and the time with the CPU.
- Frame projects store paths relative to the project file as well. If photos are missing, locate their new folder or open the rest. Projects saved by 0.9.10 still open.
- NVIDIA CUDA was checked on an RTX 3060 Ti under Linux: results match the CPU within one sensor level. On that GPU it was faster than the CPU at 45 MP and slower at 24 MP while other jobs shared the GPU. Windows NVIDIA drivers remain unverified.

## 0.9.10 Beta

- Experimental NVIDIA CUDA inference for RAW AI denoise. The bundled Bayer model runs offline. Adjust tile size to available VRAM and fall back to CPU in Auto mode.
- Open **Job Results** in Launcher to recover interrupted RAW batches. Retry the latest job and locate missing folders if a drive has moved. Check filenames before continuing. Frame receives all available PNGs from that batch, including earlier successes.
- **Save CSV** includes every item reported by new jobs. The on-screen list shows up to 500 successful entries per status. Older sampled reports retain their original limits.
- Use Frame’s **Project** menu to save or open a `.ndexframe` file with source paths, photo layouts, framing and output settings. Keep the photos separately. Direct launch and **Continue** for the same session use the autosave. **Start Fresh** opens an empty workspace.
- Press **B** in Image Manager to compare bursts from the visible list. Shots must have capture times, the same folder and camera model, and gaps of at most one second. Press **C** for a manual comparison.
- Press **Shift+Y** in RAW to cycle before, after and split views. Double-click to center the divider. Sync exposure independently of tones, and crop independently of straightening.
- Use Launcher **Settings → Backup and updates** to check GitHub on demand or transfer language, performance and RAW/Frame presets in JSON. Existing presets are kept. Install optional languages first. Photos, per-photo edits, cache paths and job history are excluded.

## 0.9.9 Beta

- Back up DNG files and send only copied or verified identical RAWs from Auto Selector to the editor.
- Compare photos in Image Manager with linked pan and zoom, independent picks and ratings, and a fixed reference.
- Resume cancelled RAW batches from Launcher Job Results, retry failed items and export recorded results as CSV.
- Back up RAW edits and equipment profiles to a ZIP and restore missing entries without replacing existing edits.
- Check available space and name collisions before batch export. Progress estimates use completed files.

## 0.9.8 Beta — 2026-12-24

- All six apps now ship complete Korean message catalogs, including count-dependent messages. Launcher switches languages immediately and restores the previous choice when a save fails. Restart other running apps to pick up changes.
- Open Settings in Launcher to choose Auto, Power saving, Balanced or High performance. Auto uses logical CPU count and installed RAM. Override the RAW processing thread count, AI denoise device, preview size, thumbnail memory budget and preloading. Auto tries GPU first and falls back to CPU. GPU only reports an error if unavailable.
- Rapid Frame navigation waits for the selection to settle before decoding. Errors from older selections are ignored. Frame prunes generated cache images periodically and can clear them from Settings. Image Manager catalogs and ratings are outside this operation.
- RAW exports remain sequential. Preview size does not change output dimensions or the stored edit recipe.

## 0.9.7 Beta — 2026-12-24

This update adds NDEX RAW, a RAW editor that fits between extraction and framing, and the first Linux package.

### NDEX RAW: develop your RAW files

- Open RAW files or a whole folder and move through them in a filmstrip. Filter by XMP star rating and see which photos already have edits.
- Adjust exposure, contrast, highlights, shadows, whites, blacks, warmth, tint and saturation. Use the tone curve, per-color hue/saturation/luminance, the white-balance eyedropper and your own presets.
- Crop with common ratios, straighten by drawing a line, and undo or redo any step.
- Edit part of a photo with linear gradients, radial gradients and brush masks.
- Correct distortion, vignetting, lateral and axial color fringing automatically. NDEX RAW uses the correction data in Sony ARW files and the Lensfun database for other supported lenses.
- Reduce noise and sharpen automatically based on each photo. For high-ISO photos, optional **AI noise reduction** runs on your computer, with no upload or internet connection.
- Match a Lightroom export of the same photo and reuse the resulting color profile for that camera and lens.
- Check focus at 100%, compare before and after, and use the histogram with clipping warnings.
- Copy, paste or sync edits across photos, then batch-export 16-bit PNG or JPEG. Finished PNGs can open in Frame together.

RAW files and XMP sidecars are never changed. Edits are stored separately on your computer.

### Workflow

- The Launcher now shows five steps: Backup, Select & Rate, Extract, Develop RAW, and Frame & Export. Auto Selector can open the extracted folder in NDEX RAW.
- NDEX RAW is available in Korean. The other apps are translated only in part and show English for the rest.

### Linux (experimental)

- All six apps run from one portable folder on 64-bit distributions with glibc 2.35 or newer, such as Ubuntu 22.04. See [README](README.md) for setup.
- Tested on an X11 test display with Ubuntu 22.04 and 24.04. Real desktops, Wayland, Intel GPU acceleration and SD cards have not been checked on Linux.

### Known limits

- RAW support depends on the camera and compression method. AI noise reduction needs a standard Bayer sensor and is not available for X-Trans files.
- Windows programs are unsigned, so SmartScreen may warn. Uninstall 1.0.1 before installing this beta.
- Lightroom interoperability, mixed-DPI monitors and large RAW/SD-card workloads remain unverified.

[한국어 패치노트](docs/obsidian/NDEX/17_0.9.7_패치노트_2026-12-24.md) · [Validation](docs/Release_Validation_0.9.7.md) · [NDEX RAW guide (Korean)](ndex_raw/README.md)

## 0.9.6 Beta — 2026-10-11

This update focuses on browsing and selecting photos in Image Manager, reusing export settings in Frame, and broader RAW support. It also adds the foundation for choosing the interface language; Korean translations will follow.

### Image Manager: browse and select photos

- View RAW+JPG pairs as one shot row, enabled by default. Pick, Maybe, Reject, and star ratings apply to both files; separate rows remain available from the View menu.
- Undo and redo selection/rating changes with Ctrl+Z and Ctrl+Y (or Ctrl+Shift+Z), up to 100 steps.
- Browse thumbnails in Grid view with **G**, choosing Small, Medium, or Large thumbnails.
- See photos appear while a folder scan runs, cancel with Esc, and reuse unchanged files on rescan.
- Reach Pick, Maybe, Reject, Clear, export, and handoff actions from a compact, single-row toolbar.

### Frame: manage presets and export with clearer feedback

- Identify photos with list thumbnails and an "(edited)" marker.
- Manage Frame and Output presets in one window: create, duplicate, edit, rename, delete, set a default, or use a preset as current. New presets capture the current edits.
- Review output size, format, color space, metadata, destination, and an example filename before exporting. Filename conflicts default to **Skip existing**.
- See import summaries, photo warnings, actionable errors, and completion results with a table of job details. Disabled Export buttons explain what is missing.
- Import with drag and drop or keyboard shortcuts; stop an export after the current photo with Esc or **Stop After This Photo**.
- Keep long output paths and toolbar controls within the window. Distinguish changes to all photos from adjustments to one photo, with confirmation before applying framing to all.
- Add a border, size caption, and drag hint to the preview, clearer output-profile descriptions, and "copy" names for duplicated presets.

### RAW support, language settings, and layout

- Add Canon **CRW** support and enable it by default in One. Use a shared format list for Canon CR3/CR2/CRW, Sony ARW/SRF/SR2, and Nikon NEF/NRW; Auto Selector also matches DNG.
- Use the largest embedded RAW preview and apply the photo's orientation. This improves preview detail where the camera provides a larger JPEG; it does not decode RAW pixels. See the [camera/sample compatibility record](docs/RAW_Compatibility.md).
- Choose **System default**, **English**, or **한국어** in the Launcher, effective on the next app start. **Korean translation text is not included yet**, so selecting Korean still shows English. Custom translation files can be added without reinstalling; see [translation setup](docs/Localization.md).
- Improve small Windows icons, compact app headers, and Launcher cards that adapt to window width and font size.
- Keep One and Auto Selector's main actions and progress visible while options scroll. One supports a 600px minimum height; Auto Selector has clearer match statuses and XMP options.

### Fixes

- Correct Image Manager undo targets after rescanning or adding a RAW partner.
- Save current edits when creating a Frame preset, and retain **Use as current** after closing the preset manager.
- Finish background-worker shutdown before closing Frame and Image Manager windows.
- Restore One's preview-table placement next to its scrollbars.

### Compatibility and checks

The released package was exercised through its visible GUI on a **single 2880×1800 display at 200%**. Two real portrait RAWs (Canon CR2 and Nikon NEF) displayed upright. An existing **0.9.3 → 0.9.6** installation upgraded successfully, preserving the original settings; installed files, shortcuts, and app launches were checked.

**Evoto 7.3.5** read RAW-sidecar star ratings and changes through **Read Metadata From File**. NDEX's custom label/Pick do **not** map to Evoto's native color labels or flags. Lightroom, Evoto keywords and JPEG/DNG sidecars, other upgrade starting versions, other portrait formats, mixed-DPI monitors, and large RAW/SD-card workloads remain unverified.

The original build passed **729 source tests (one skipped)** and packaged smoke checks. The [follow-up record](docs/Release_Validation_0.9.6_Followup.md) contains the additional GUI, XMP, upgrade, and portrait checks; [build validation](docs/Release_Validation_0.9.6.md) contains the original test results and checksums.

Download the portable ZIP or Windows installer from the [0.9.6 Beta release](https://github.com/electroaria7/NDEX/releases/tag/v0.9.6). EXEs remain unsigned. Existing 1.0.1 installs should be removed before installing this beta line. This documentation update does not change the released binaries; bundled documents retain the original release snapshot.

[한국어 패치노트](docs/obsidian/NDEX/16_0.9.6_패치노트_2026-10-11.md) · [Development review](docs/obsidian/NDEX/15_0.9.6_검수_추가작업_2026-10-11.md) · [Review log](docs/logs/2026-10-11-release-0.9.6-review.log)

## 0.9.5 Beta — 2026-10-10

This release makes the backup, culling, and RAW extraction workflow easier to follow and includes four integration-review fixes. Packages: `NDEX_v0.9.5.zip` and `NDEX_Setup_0.9.5.exe`. The channel remains `beta`; previous releases remain available separately.

### Launcher and Job Results

- Fit the four workflow cards in one row at the Launcher's 880×520 minimum size. Show short folder names with full-path tooltips, highlight problem results, and label a new session **Start Fresh**.
- Give secondary buttons clearer borders and backgrounds. Job Results uses separate action rows and a bottom-right Close button; Escape closes it.
- Select the newest problem job by default, while an explicitly requested job takes priority. Show problem filenames and reasons together, with their folders below.
- Preserve details for successful and skipped files, including a manually chosen RAW and the reason an existing RAW/XMP was preserved.

### NDEX One

- Simplify the analysis and backup layout, explain duplicate and verification choices, and make Enter trigger the next main action when appropriate.
- Show source size, destination free space, date range, JPG/RAW counts, and files using modified dates. Warn when the estimated input size exceeds available space; this estimate does not subtract duplicates that may be skipped.
- Confirm the actual analyzed destination before copying. Show concise per-file logs, clearer cancellation/completion status, and next-step buttons after a successful backup.
- When a past job is retried, completion actions open or hand off that job's destination even if the current form shows another folder.

### Image Manager

- Move exactly one photo per arrow key. Pick, Reject, and star shortcuts can advance to the next photo; disable this behavior in **View → Advance after Pick/Reject/Rating**. Multiple selected rows are marked together.
- Add readable file/pick/rating filters, pick symbols, compact dates and file types, blank unrated cells, font-measured list columns, and clearer empty/progress states.
- Improve the preview/details layout and fullscreen position/pick indicators. Confirm backup and handoff actions and provide clearer completion feedback.
- Keep typing and selection shortcuts inside filter/input widgets from changing photos' Pick, star rating, or list selection.

### Auto Selector

- Use English UI text and **RAW** consistently. Show match/copy counts, the relative RAW folder, and the reason each file matched.
- Resolve ambiguous matches with **Choose RAW…**, including candidate folder, filename, size, and modified time. The chosen file is recorded as selected by the user.
- Keep Image Manager's picked-file handoff visible and read-only until **Use a folder instead** is selected.
- Explain duplicate handling, confirm replacement of existing RAW files, and disable XMP options when XMP writing is off.
- Add a completion dialog that opens the work folder or the exact job just recorded, even when older failed jobs exist.

### Validation and scope

- Source review: **552 tests passed** across all five suites; compile checks passed. Tk event-loop and widget-size checks cover the minimum window sizes at 96 DPI.
- NDEX Frame's application behavior is unchanged in this patch; it is rebuilt with the suite version and shared modules.
- Source review and packaged validation are separate. See the [0.9.5 build and validation record](https://github.com/electroaria7/NDEX/blob/v0.9.5/docs/Release_Validation_0.9.5.md) for packaged checks and limitations. Real-camera RAW/SD-card benchmarks and Lightroom/Evoto compatibility remain follow-up work.

## 0.9.4 Beta — 2026-10-10

Release scope: the October 9 audit fixes and October 10 UI/UX and task-safety changes below. `NDEX_VERSION` is `0.9.4`; the channel remains `beta`. Package names: `NDEX_v0.9.4.zip` and `NDEX_Setup_0.9.4.exe`. Existing 0.9.3 downloads are retained separately.

### 2026-10-10 UI/UX and task safety

- Image Manager runs backup, file export, and XMP export in a background worker with progress, cancellation, and saved job results. Folder scans and file jobs run one at a time; changing folders detaches the old catalog. Selection and backup status updates use batch transactions.
- Auto Selector adds cancellation and safe closing, locks job inputs, and rejects stale matching results. Re-running a rename job reuses an identical numbered RAW copy instead of creating another one.
- Frame preserves unprocessed photos in cancelled export results for Retry Failed, closes without blocking the Qt event loop, and ignores superseded imports. Repeated framing changes reuse the same decoded preview.
- NDEX One invalidates analysis when folders or file types change, locks running job inputs, and waits for the worker to save results before closing. Non-overwrite backups preserve a destination claimed by another writer during copying.
- One and Auto Selector keep the window open with a warning if saving results or completing a worker fails during a close request. Image Manager reports closing-time errors before exiting.
- Excluded backup/work/cache directories are pruned before traversal. The Launcher can display Image Manager backup/export results, including XMP write counts.
- Cancellation takes effect at file or metadata-batch boundaries; the current copy, verification, or render is allowed to finish. Closing One during analysis waits for that analysis to finish. Manager keeps cancelled items in Job Results but does not add a Manager-specific Retry Failed action.

### 2026-10-09 audit fixes

- Read ExifTool output as UTF-8 so RAW capture dates are correct for Korean (non-ASCII) folder and file names; these files were previously dated from file modification time. Image Manager metadata reads use the same fix.
- Send to Auto Selector hands off only the JPGs picked in Image Manager (`--handoff`), excluding `.dsb_cache` thumbnails, so rejected RAWs can no longer be selected.
- Auto Selector prefers an exact same-name RAW over suffixed copies and ignores `._` AppleDouble files; camera-ID matching now requires a boundary, so `IMG_1234.jpg` no longer matches `IMG_12345.CR3` or `Trip_IMG_1234.CR3`.
- Auto Selector copies each RAW at most once per run, and under the rename policy skips a destination that is already an identical copy (writing an XMP there only if it has no sidecar yet). The working folder is excluded when it sits inside the RAW source.
- Count an Auto Selector XMP write failure once as a failure, not as both a copy and a failure, so re-runs do not duplicate RAWs.
- Read settings files with a UTF-8 BOM correctly; an unreadable `settings.json` is preserved as `settings.json.corrupt-<timestamp>` and recovered from `.bak` instead of being overwritten with empty settings.
- Frame converts CMYK JPEG/TIFF with embedded ICC from their source profile, falling back to default conversion with a warning; 16-bit grayscale no longer clips to white; a non-UTF-8 user preset no longer prevents startup; a bad background preset no longer fails every file.
- Frame export records the output folder and preset captured at job start, and locks related controls while exporting.
- Image Manager pairs RAW and JPG by folder plus file name; thumbnail cache keys include modification time and size and are written atomically; backup completion resets only when a file has actually changed.
- Image Manager XMP export removes previous NDEX labels and keywords before writing the current pick state, including for images that were un-picked.
- Image Manager removes catalog rows for deleted files, keeps overlapping scans from mixing results, and applies multi-selection Pick to every selected image.
- Record cancelled NDEX One backups in Job Results; files that did not run are listed as "not run: cancelled" so they can be retried. Target folders inside the source are excluded, and a target equal to the source is rejected.
- Behaviour change: RAW files with a prefix before the camera ID (e.g. `20240101_IMG_1234.CR3`) are no longer matched by camera ID and match only the exact file name. Send to Auto Selector shows a message instead of opening Auto Selector when no JPGs are picked.

## 0.9.3 Beta — 2026-09-06

- Mark Image Manager backup completion only for files successfully copied, and record per-file failures in Job Results.
- Stage Manager backup/export and Auto Selector copies in unique temporary files, verify SHA-256 and size, then commit atomically. Non-overwrite operations do not replace a destination created concurrently.
- Preserve both existing RAW and XMP when Auto Selector skips a duplicate. Count overwrites only after a successful copy.
- Consolidate the existing roadmap and post-0.9.2 review into safety, usability, release automation, and real-world compatibility milestones.

## 0.9.2 Beta - 2026-09-05

This release includes the workflow handoff, job history/retry, retention, concurrent recording, build validation, and Launcher layout improvements listed below. All changes previously marked unreleased are included in 0.9.2.

- Continue sessions across Backup, Image Manager, Auto Selector, and Frame; inspect job results and retry from the owning app.
- Protect job history and shared settings during concurrent app use; prune only eligible, unreferenced records.
- Keep Launcher actions reachable with long paths using scrolling, wrapping, and keyboard focus visibility.
- Stop packaging immediately when a build tool fails.

Public beta status is unchanged. Existing 1.0.1 installations should be removed before installing this beta line.

## 2026-09-05 — Launcher overflow (included in 0.9.2)

- Keep workflow cards scrollable when long session paths exceed the window height, with mouse-wheel scrolling and automatic visibility for keyboard-focused controls.
- Keep Refresh Status and Job Results visible below the cards; wrap settings and card text to the available width.
- Verify long sessions at minimum, default, and wide window sizes, including after status refresh.

## 2026-09-05 — Concurrent job recording (included in 0.9.2)

- Serialize manifest creation, session updates, and retention under one reentrant process lock so simultaneous app instances cannot overwrite job records or prune a job before its session points at it.
- Preserve concurrent updates to different fields of the same app session.
- Share the lock implementation with settings and acquire the Windows byte lock before accessing its contents, preventing contention from raising a premature PermissionError.
- Add four spawned-process regression tests covering same-second jobs, session merges, retention ordering, and settings writes.

## 2026-09-05 — Retention review fixes (included in 0.9.2)

- Restrict pruning to complete generated manifest filenames; similarly prefixed JSON files stay untouched.
- Skip pruning when session/settings I/O prevents collecting protected paths.
- Ignore non-object session JSON instead of raising an AttributeError.
- Add regression coverage for filename filtering, unreadable protection records, and malformed session shapes.

## 2026-09-03 — Phase 6 handoff coverage and manifest retention (included in 0.9.2)

This work originally kept `NDEX_VERSION` at `0.9.1`; it is now included in `0.9.2`.

Two things the earlier phases left open: nothing tested the four apps as one chain, and nothing ever removed a manifest.

- The four stages now run end to end in one test against a throwaway data folder — backup, send picks, extract, export — asserting that the Launcher can Continue each app afterwards. It covers the four checks PR #9 left to be done by hand, including Continue falling back to Open Empty when a folder is gone and Frame dropping a handoff whose files have been moved.
- Manifests no longer accumulate without limit. The newest 100 of each job type stay and older ones are removed after each finished job (`ndex_common/retention.py`).
- Nothing is removed while something points at it: a session's `last_manifest`, or the handoff Frame would import. A manifest that will not delete is left alone and the rest still go — pruning never makes a job report a failure.
- `latest-*.json` pointers, and any file in the folder that is not a manifest, are never touched.
- Export manifests count `exported` rather than `copied`, matching the status their own items carry. Job Results reads both, so manifests written before this still display.

## 2026-09-02 — Phase 5 retry from the Launcher (included in 0.9.2)

This work originally kept `NDEX_VERSION` at `0.9.1`; it is now included in `0.9.2`.

Phase 4 put **Retry Failed** in the three apps that run jobs. The Launcher shows every app's jobs but runs none of them, so from there a failed job was a dead end. Now it is a hop.

- The Launcher's Job Results shows **Retry in NDEX One...** (or Auto Selector, or Frame) for a job with failed files. It opens that app at that job; the app's own Retry button takes it from there, with that app's settings in view. The Launcher never runs files itself.
- NDEX One, Auto Selector, and Frame accept `--retry <manifest>`, which opens Job Results at that job. A manifest that has aged out of the recent list is read in on its own.
- Image Manager has no retryable jobs, so it gets neither.
- `--retry` only accepts a manifest from the app it was given to. A backup window handed an extract job would otherwise have run it as a backup.

### Review fixes folded in

- Manifests are ordered by the stamp in their own file name, not by file time, so a manifests folder restored from a backup still lists jobs in the order they ran. Listing no longer stats each file, so one unreadable file cannot blank the whole list.
- The Launcher reads each app's `latest-*` pointer files instead of listing the folder.
- Manifests now record every folder a job used under `folders`, so a retry reads the RAW source from the record instead of a key tucked into `context`.
- Per-file records for files that went fine are capped at 500 per status, with one closing record saying how many more there were. Problem records are always kept in full.
- Auto Selector records a job against the folders and options it started with, not the form as it stands when the job ends, matching NDEX One.
- Frame: a retry whose import fails, or whose export ends without a result, is dropped and the output folder is put back. A preview failing no longer counts as the retry's import failing. Opening a batch with one unreadable file now opens the rest and names the bad one.
- Frame's Job Results explains an empty retry plan in place instead of closing first.
- Retry planning stats each missing folder once instead of every file in it.
- The post-backup warning now points at Job Results and Retry Failed.

## 2026-09-02 — Phase 4 retry failed items (included in 0.9.2)

This work originally kept `NDEX_VERSION` at `0.9.1`; it is now included in `0.9.2`.

Phase 3 showed which files a job failed on but could only copy their paths to the clipboard. Phase 4 runs them again.

- **Retry Failed** in the Job Results window re-runs the files a job failed on, left ambiguous, or could not find. It appears in NDEX One, Auto Selector, and NDEX Frame — the three apps that run jobs.
- Files that have been moved or deleted since the job are counted and left out; the confirmation says how many, and refuses when none of them are still there.
- The folders come from the job's own manifest, not from whatever the window is showing now. Settings (duplicate policy, verification, frame and output presets) come from the app as it stands.
- A retry writes its own manifest, marked with the job it came from.
- NDEX One now records a per-file result for every backup. Backup manifests previously carried only log messages, so Job Results could not list or copy the failed paths at all.
- Extract manifests now record the RAW source folder, which a retry needs in order to match again.
- Auto Selector re-analyzes both folders before retrying, so a RAW that was missing and has since been put back is found.
- Frame reopens exactly the failed files, restores that job's output folder, and exports them again.
- The Launcher's Job Results still runs nothing itself; for a retryable job it now names the app to open.
- NDEX One records a backup against the folders that were analysed, not whatever the form shows when the job ends. A destination edited between **Analyze** and the end of the backup used to be recorded as the job's destination.
- Job Results reads manifests newest-first and stops at the history limit, and the Launcher reads only the newest manifest per app, instead of parsing every manifest ever written on each open.

## 2026-09-02 — Phase 3 job results (included in 0.9.2)

This work originally kept `NDEX_VERSION` at `0.9.1`; it is now included in `0.9.2`.

Phase 2 recorded every finished job to a manifest, but nothing read those files back. Phase 3 is the read side.

- **Job Results** opens a read-only window listing recent jobs, newest first, with what each one copied, skipped, left ambiguous, or failed on. Problem files are listed first, with the reason recorded for each.
- Reachable from the Launcher footer (all apps), NDEX One's button row, Image Manager's **File** menu, Auto Selector's button row, and the NDEX Frame toolbar.
- Each Launcher workflow card shows its app's most recent job outcome under the folder status.
- The window can copy the problem paths to the clipboard and open the source, destination, or manifest folder. It never edits a manifest or a photograph.
- Frame gets a Qt version of the same view; the four Tk apps share one window.

### Phase 2 follow-up fixes

Six defects found reviewing the merged phase 2 code:

- Opening files or a folder in Frame now clears the previous select-handoff. Leaving it set made the Launcher's **Continue** re-import a stale pick list instead of the folder the user just opened.
- **Continue** now checks that a recorded handoff still parses and that its files still exist, instead of only that the file is present. When it does not, Frame reopens the last source folder.
- The Launcher no longer reports "Last folder missing" for a Frame session that has a stale folder but a working handoff.
- NDEX One's **Open Empty** now opens empty. It previously refilled the folders from the last saved session.
- Image Manager's **Send Picks to Frame…** reports an error when the handoff cannot be written, instead of opening Frame with nothing sent.
- Two jobs of the same type finishing in the same second get separate manifest files instead of one overwriting the other.

## 2026-09-02 — Phase 2 sessions and manifests (included in 0.9.2)

This work originally kept `NDEX_VERSION` at `0.9.1`; it is now included in `0.9.2`. This is workflow state, not a GitHub release.

- Each app writes an explicit session document under `%LOCALAPPDATA%\NDEX\sessions\{app}.json`. The latest snapshot is also stored in `settings.json` under `shared.sessions` (add-only; `schema_version` remains 1). Legacy last-folder keys still hydrate Continue.
- Launcher Continue restores last work context: folders when they exist, and Frame `--handoff` when the select-handoff file exists. Missing folders fall back to Open Empty (`--open` only).
- Job manifests live under `%LOCALAPPDATA%\NDEX\manifests\` (backup, extract, export, select_handoff). They record copied / skipped / ambiguous / failed items and do not modify photographs.
- Image Manager **Send Picks to Frame…** writes a select-handoff JSON of picked JPG/PNG/TIFF files. Frame `--handoff` imports that list; `--output` preloads the export folder.
- NDEX One `--open` preloads GUI folders without entering CLI mode.

## 2026-09-01 — 0.9.1 public beta

NDEX is a public beta, not a 1.0 product. `NDEX_VERSION` is `0.9.1` (`NDEX_CHANNEL = "beta"`). Packages: `NDEX_v0.9.1.zip` / `NDEX_Setup_0.9.1.exe`.

GitHub tags `v1.0.0` and `v1.0.1` stay as historical downloads of this same line under a premature stable number.

If `NDEX_Setup_1.0.1.exe` is already installed, uninstall it before installing `0.9.1`. Inno Setup will treat `0.9.1` as older than `1.0.1`.

### Workflow correctness

- Backup copies write to a temp file, then replace the destination so a failed copy does not leave a truncated file.
- Image Manager XMP export: RAW sidecars use `stem.xmp`; JPG sidecars use `file.JPG.xmp`, so a RAW and JPG with the same stem no longer share one sidecar. Existing `stem.xmp` files are still read.
- Image Manager folder scans run on a background queue, so the UI stays responsive on large folders.
- Auto Selector reports ambiguous RAW filename matches instead of picking one silently.
- XMP export records per-file parse errors instead of aborting the whole batch.

### Foundation

- Shared `settings.json` updates take a lock, reload, merge, and write atomically (`schema_version`).
- Packaged apps write crash logs to `%LOCALAPPDATA%\NDEX\logs\`.
- Windows CI runs unit tests on Python 3.10 and 3.12 against `requirements.lock`.
- Release folders include `SHA256SUMS.txt`. The build fails if a git tag does not match `NDEX_VERSION`.
- Frozen launcher lookup stays in the exe directory and `Apps\`.

### UI consistency (published on GitHub as 1.0.1)

- Shared visual theme across Launcher, NDEX One, Image Manager, Auto Selector, and Frame.
- Consistent headers, cards, accent actions, and spacing in the Tk apps.
- NDEX Frame matches the suite chrome (Fusion stylesheet, side panels, primary Export All).
- Frame background color swatches no longer clip; Custom… stays fully visible.
- Those GitHub artifacts were `NDEX_v1.0.1.zip` / `NDEX_Setup_1.0.1.exe`.

### First public zip (published on GitHub as 1.0.0) and source-only main

- Windows users downloaded `NDEX_v1.0.0.zip` from GitHub Releases and ran `NDEX_Launcher.exe`.
- The `main` branch is source only. The extra `distribution` branch was removed.
- `main` is protected: pull requests required, force-push and deletion blocked.
- Rebuilt 1.0.0 with Pillow `>=12.3.0` so the packaged apps pick up current image-decoder fixes.
- English and Korean README/terms now point at Releases instead of cloning source for install.
- Generated per-app PyInstaller `build/` output is no longer tracked on `main`.
- EXEs remain unsigned. An Inno Setup installer is produced only when `ISCC` is installed.

### Quick start and bilingual docs

- Root `README.md` is English. `README.ko.md` has the same sections in Korean.
- Both files open with a **Quick start** for installer, portable folder, and source.
- Packaged copies live in `Docs\` next to the apps.

### Packaged layout

Installer and portable folder now share this layout:

```
NDEX_Launcher.exe
Apps\NDEX_One.exe
Apps\NDEX_Image_Manager.exe
Apps\NDEX_Auto_Selector.exe
Apps\NDEX_Frame.exe
Docs\...
```

- NDEX One is shipped as `Apps\NDEX_One.exe` (built from the one-file EXE).
- Launcher still finds workflow apps in `Apps\` (and still accepts the old `NDEX_One_OneFile.exe` name if present).
- Start Menu shortcuts point at the `Apps\` executables.
- Build with `build_all.ps1` or `build_all.ps1 -Installer`.

### NDEX Frame

See `ndex_frame/PATCH_NOTES.md` (copied to `Docs\FRAME_PATCH_NOTES.md`): ratio/color/size shortcuts, Apply All, export progress bar.

### Installer

- GitHub first shipped the suite installer as `NDEX_Setup_1.0.0.exe`; later beta installers included `NDEX_Setup_0.9.3.exe`. The default installation folder is `C:\Program Files\NDEX`.
- Desktop icon and post-install run launch **NDEX Launcher**.
- MIT `LICENSE` plus English/Korean user agreement (`TERMS.md`, `TERMS.ko.md`). The installer shows the agreement before install. Copies go in `Docs\`. NDEX stays free of charge.
