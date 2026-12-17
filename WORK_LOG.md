# Work Log

## 2026-08-04 - Local CPU and full portable builders

- Added local-only `build_cpu_exe.bat` and `build_full_exe.bat`. They are
  explicitly ignored by Git so the cleaned user-facing repository remains free
  of release manufacturing tools.
- `build_cpu_exe.bat` recreates the CPU core under `dist\NewLight_Analysis`.
  `build_full_exe.bat` rebuilds that core, embeds the verified unified
  `GPU_Addon`, and writes `full_diss\NewLight_Analysis`.
- Full frozen verification passed for CPU imports, CaImAn motion/ROI, NeuSuite
  Fast ROI GPU Worker, and DeepCAD CUDA Worker on NVIDIA GeForce RTX 4080.
- The full portable folder contains `8,347` files and `4,955,190,890` bytes.
  Main EXE SHA-256 is
  `293160f3a718f3a7e959881237b120bfdac055bd041bf039c26b693a813a7d81`.
  DeepCAD and NeuSuite model files are present. No NewLight user manual is
  included; the only filename containing `manual` is an internal Torch module.

## 2026-08-04 - Removed packaging toolchain from the user repository

- Removed PyInstaller specs, Inno Setup scripts, portable/installer/GPU addon
  build batches, build-only Conda environment files, packaging documentation,
  frozen OpenCV patch tooling, and the packaging-only contract test from the
  GitHub default branch.
- Kept application source, runtime workers, `gpu_addon_manifest.json`,
  `check_backends.bat`, source-environment setup, retained functional tests,
  and the NVIDIA driver helper. These are needed to run, maintain, or diagnose
  the application rather than to manufacture release artifacts.
- Simplified `README.md` to user operation and direct Release download links.
  The already published core installer and GPU addon Release assets are not
  affected by deleting build files from the source tree.
- Full remaining source regression passed: `301 passed, 15 subtests passed`.

## 2026-08-04 - User-facing core installer release cleanup

- Promoted `codex/unified-gpu-addon` to the GitHub default branch and deleted
  the obsolete remote `codex/dual-roi-engines` branch without force-pushing or
  rewriting either branch history.
- Changed the core installer version to `1.0.1`, removed the installer password,
  and renamed the output to `NewLight_Analysis_Core_Setup_v1.0.1.exe` so users
  can distinguish it from the optional GPU addon.
- Release staging now includes only the executable, `_internal` runtime, and
  required `check_backends.bat`. PDF, DOCX, Markdown, source launchers, and
  build scripts are not copied into `dist` or the user installation. Manuals
  are maintained and distributed separately.
- Added the locally installed `D:\Inno Setup 6\ISCC.exe` lookup to the full
  release builder.
- Rebuilt and verified the user-facing core package. The portable directory is
  `1,088,505,217` bytes with zero GPU artifacts and zero manual files. The
  installer is `335,482,844` bytes with SHA-256
  `b1d727e161e10a9c922ea0401ed6f311548d4c7d0ec80ada41f4973252de5538`.
- Frozen CPU/CaImAn backend verification passed, and the focused packaging,
  setup, GPU-routing, and short-movie suite passed `66` tests.

## 2026-08-04 - GPU setup is optional and rechecked on every launch

- Removed CUDA, NVIDIA driver installation, adapter detection, and pending
  restart as GUI startup gates. A user who declines installation, encounters a
  Windows Update failure, has an unsupported GPU such as GTX 960, or receives
  no WMI adapter result now enters the application in CPU mode.
- Kept the first frozen administrator launch and bundled CPU backend check as
  hard requirements. A broken core backend still blocks startup because the
  ordinary analysis application cannot run reliably in that state.
- Added `inspect_gpu_addon()` and invoke it for every completed frozen startup.
  It verifies the complete addon layout and, when installed, runs the GPU
  worker CUDA check. A missing addon is retried for `complete_cuda` machines;
  all GPU failures remain nonfatal.
- `pending_restart` is now a launchable state. The application reminds the user
  that GPU capability awaits restart, then continues in CPU mode.
- Added regression coverage for installation cancellation/failure, unknown
  adapters, pending restart, and GTX 960-style CPU-mode addon inspection.

## 2026-08-04 - Unified GPU addon naming and completeness contract

- Confirmed that `GPU_Addon_CUDA.zip` is one package containing CUDA Torch,
  DeepCAD-RT source/model, NeuSuite Fast ROI runtime/model, and
  `NewLight_GPU_Worker.exe`; DeepCAD is not a separate downloadable package.
- Renamed the active manifest to `gpu_addon_manifest.json` and the active
  installer entry point to `ensure_gpu_addon()`. Older names remain read-only
  compatibility aliases so an upgraded executable can still recognize an old
  release layout.
- Strengthened addon readiness checks to require both DeepCAD and NeuSuite
  payloads. A partial DeepCAD-only directory can no longer be reported as a
  complete GPU extension.

## 2026-08-03

### Release Folder Legacy BAT Removal

- Removed publication of `setup_caiman_latest.bat` and
  `run_NewLight_Analysis.bat` from both `build_exe.bat` and
  `build_full_release.bat`. Portable and installer staging folders now expose
  `NewLight_Analysis.exe` as the only application launcher.
- Kept the project-root `run_NewLight_Analysis.bat` unchanged as a source-only
  development launcher. Kept root `setup_caiman_latest.bat` only as a legacy
  compatibility redirect for source environment setup; neither file is a
  compiled-runtime dependency.
- Added a packaging contract test that rejects either legacy BAT name in both
  release builders. Updated the user manual and handoff so future builds do
  not reintroduce them.

### First-Run Administrator and Automatic NVIDIA Driver Setup

- Added a frozen-only, versioned first-run gate in `machine_setup.py` and
  connected it in `launch.py` after Worker dispatch but before GUI imports.
  Source launches bypass this gate. A missing machine record requires an
  administrator launch; non-admin first runs show a blocking Chinese message
  and exit without self-elevating.
- Machine state is written atomically to
  `%ProgramData%\NewLight_Analysis\machine_setup_v1.json`. Current states are
  `complete_cuda`, `complete_cpu_only`, and `pending_restart`; the file contains
  capability/setup metadata only and no remote-control, licensing, identity,
  or expiry fields.
- Display adapters are detected by both display name and PNP vendor ID. NVIDIA
  `VEN_10DE` is recognized even when Windows shows a basic display adapter;
  mixed Intel/AMD plus NVIDIA systems follow the NVIDIA path. Explicit
  AMD/Intel-only systems record CPU mode and warn that DeepCAD-RT and other
  CUDA-only paths are unavailable. An empty WMI result blocks initialization
  rather than permanently misclassifying the machine.
- Added `tools\install_nvidia_driver.ps1`. Its Windows Update Agent COM flow
  requires administrator rights, searches only applicable uninstalled driver
  updates, filters NVIDIA display-class updates, accepts their EULA, downloads
  and installs them, and writes diagnostics under ProgramData. It does not
  install the full CUDA Toolkit because the portable package includes its
  CUDA/cuDNN runtime.
- Split `check_backends.bat` into explicit modes: no argument runs the machine
  setup UI, `/verify-only` performs non-mutating backend checks, and
  `/install-gpu-driver` is the only driver-install path. Both portable build
  scripts use `/verify-only`, so building and testing cannot install a driver
  or restart Windows accidentally. Source checks now locate the actual
  `caiman_latest` Python; frozen checks continue preferring the bundled Worker.
- Successful driver installation records the current Windows boot marker as
  `pending_restart`. The user gets a yes/no restart dialog with no countdown;
  a declined restart leaves the system running. Re-launching during the same
  boot only reminds the user to restart and never repeats installation. After
  a real reboot, an elevated launch rechecks CUDA before completing setup.
- Added state-machine, packaging-contract, and retained-example tests. Final
  serial source regression passed `269 passed`. A new read-only smoke uses
  only `example\twophone.avi`; source and frozen reads returned three preview
  frames at shape `(3, 195, 410)` and 40 FPS, with SHA-256 unchanged.
- Rebuilt `dist\NewLight_Analysis\NewLight_Analysis.exe` with Python 3.11.15
  and PyInstaller 6.20.0. The build returned code 0 and passed frozen NeuSuite,
  CaImAn, DeepCAD-RT, CUDA 13.0, and cuDNN 92101 verification. Frozen resources
  include `_internal\machine_setup.py` and
  `_internal\tools\install_nvidia_driver.ps1`. No live driver installation,
  ProgramData setup record, or restart was performed on the development host.

### Frozen NeuSuite Dependency and Worker Multiprocessing Repair

- Reproduced the packaged Fast ROI failure from the user screenshot as
  `ModuleNotFoundError: No module named 'timm.models.layers'`. The source
  `caiman_latest` environment contains the deprecated compatibility modules
  `timm.models.layers`, `timm.models.helpers`, and `timm.models.registry`, but
  PyInstaller had omitted all three from the frozen Worker.
- Added those three compatibility entry points to the explicit hidden imports
  in `NewLight_Analysis.spec`. This preserves the authorized NeuSuite custom
  runtime without changing its model code or checkpoint.
- Strengthened `check_backends.bat`: it now imports the actual NeuSuite YOLO
  runtime, checks the Fast ROI model/runtime, CaImAn motion and ROI workers,
  CaImAn CNN resource, DeepCAD-RT worker/model, and returns a nonzero exit code
  if any check fails. `build_exe.bat` runs this check before reporting build
  completion, so a package with a missing frozen backend can no longer be
  published as successful.
- During a real frozen Fast ROI inference, reproduced
  `Worker script not found: --multiprocessing-fork`; a minimal frozen
  `multiprocessing.Process` exited with code 2. The root cause was the shared
  PyInstaller entry point not calling `multiprocessing.freeze_support()`.
  Added that call at the earliest executable entry in `launch.py`; the same
  frozen process smoke now prints `child-ok` and exits with code 0.
- Added packaging contract coverage for the timm compatibility modules, real
  backend verification, post-build verification, and multiprocessing freeze
  support. Focused packaging/ROI worker verification passed `21` tests.
- Rebuilt the portable release with Python 3.11.15 and PyInstaller 6.20.0.
  The final build returned code 0, copied all release files, and passed its
  automatic NeuSuite, CaImAn, DeepCAD-RT, CUDA 13.0, and cuDNN 92101 checks.
  The final EXE is `dist\NewLight_Analysis\NewLight_Analysis.exe`, built at
  2026-08-03 13:14.
- Ran the frozen NeuSuite model on one read-only frame from
  `eye\data\2\A01\result.avi` using CPU inference. It completed in the
  packaged Worker and produced 15 ROI instances plus NPZ/JSON artifacts in a
  temporary smoke directory. The source sample was not modified or removed.
- PyInstaller still emits optional/deprecation warnings for old timm imports,
  DCNv3 AMP decorators, Intel/MS MPI libraries, and the local Conda OpenCL
  exit hook. They did not affect the verified application backends or real
  Fast ROI inference. The timm warnings can only be removed cleanly by later
  migrating the authorized NeuSuite source to current timm APIs.

## 2026-07-31

### DeepCAD-RT CUDA Manual Requirement

- Confirmed DeepCAD-RT inference is a CUDA-only workflow in the current
  application. It has no CPU fallback even though several other NewLight
  operations can run on CPU.
- Added a prominent warning to the README CUDA section: a CUDA-capable NVIDIA
  GPU and compatible NVIDIA driver are mandatory; bundling the `.pth` model,
  worker, and CUDA runtime files is not sufficient on a CPU-only computer.
- Added a permanent user-manual rule to `PROJECT_HANDOFF.md`. Every future
  manual revision must repeat the warning in system requirements, the
  DeepCAD-RT feature description, troubleshooting, and the backend
  compatibility table.
- Recorded that the warning must live outside generated `dist` output because
  `build_exe.bat` deletes `dist` before rebuilding. No application code or EXE
  was changed for this documentation-only update.

### Detailed Current User Manual

- Replaced reliance on the deleted/outdated generated manual with a durable,
  source-controlled manual at `docs\NewLight_Analysis_User_Manual.md`.
- Documented the current Chinese four-tab UI, parameter sidebar, image/ROI
  toolbars, two-photon TDMS conversion, 8/16-bit import, five-channel
  grayscale/pseudocolor behavior, protocol baseline rules, stimulus mapping,
  DeepCAD blending, all preprocessing controls, manual/adaptive ROI workflows,
  Fast ROI and CaImAn parameters, Atlas Builder, three-stage NeuroAlign,
  dF/F/peak/correlation/event-average/heatmap analysis, all exports, FIFO task
  states, and reusable `.nlworkflow.json` behavior.
- Added formulas and publication-method templates, a 20-row troubleshooting
  table, compatibility guidance, and 15 numbered screenshot placeholders with
  exact suggestions for images the user can add later.
- Added `tools\build_user_manual.py` to generate a consistently styled DOCX.
  The generated manual contains 314 body paragraphs, 72 headings, 52 tables,
  and all 15 placeholders.
- Exported the DOCX through Microsoft Word as a 26-page PDF. Raster review of
  every page and full-size checks of the cover, long tables, method callouts,
  formulas, and final glossary found no clipping, overlap, or blank pages.
- Updated `build_exe.bat` to copy the durable Markdown, DOCX, and PDF manuals
  into `dist\NewLight_Analysis` after every portable build. The current copies
  were also placed in the existing dist release without rebuilding the EXE.

## 2026-07-27

### DeepCAD-RT Short-Movie Temporal Stitching Repair

- Diagnosed a real DeepCAD-RT upstream stitching defect with the 19-frame
  `eye\data\20260723_A04\bin10.tif` validation movie. With the old worker,
  `patch_t` was reduced to 19 and the single temporal patch wrote only frames
  0-12; output frames 13-18 were all zero even though their inputs were not
  empty.
- Updated `workers\run_deepcadrt.py` to retain the configured temporal patch
  length and edge-pad movies no longer than one patch to one patch plus one
  temporal stride. DeepCAD-RT therefore has a leading and trailing temporal
  stitch window, then its result is cropped back to the original length.
- Added a second safety net in `analysis_core.preserve_invalid_denoised_frames`:
  a zero DeepCAD-RT output for a nonempty input frame falls back to that source
  frame rather than contaminating preview or export through raw/denoised
  blending.
- Real GPU validation on the 19-frame sample produced no zero output frames.
  Its high-pass standard deviation decreased from `383.65` to `9.21`
  (`2.4%` of the raw value); all former tail frames now have nonzero output.
- The short-stack repair performs two temporal stitch passes (128 patches for
  this sample instead of 64), increasing the test runtime to about 18 seconds.
  This is intentional and required for valid coverage of every frame.
- Added `tests\test_deepcadrt_short_movie.py`; full regression suite passed:
  `59 passed`.

## 2026-07-19

### TIFF Import Bit Depth Control

- Added an `Import depth` selector in the Data tab with `Auto`, `16-bit`, and `8-bit` options.
- Updated `analysis_core.load_movie` so TIFF imports can preserve native 16-bit values in `Auto` / `16-bit` mode, or be intentionally quantized to 8-bit on request.
- Kept the analysis pipeline in `float32`; only explicit 8-bit import or export paths quantize the data.
- Extended `analysis_core.save_movie_tiff` and `analysis_core.save_movie` with a `bit_depth` option so TIFF output can be written as `uint8`, `uint16`, or float stack when needed.
- Added regression tests for TIFF import preservation, TIFF 8-bit conversion, TIFF 16-bit output, and the Data-tab import-depth selector.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_bit_depth tests.test_gui_static`.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_two_photon_converter tests.test_baseline tests.test_stimulus_input tests.test_interlacing_shift tests.test_background_image`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py tests\test_bit_depth.py tests\test_gui_static.py`.

## 2026-07-20

### Embedded Parameter Panel Layout

- Added a fixed-width `Parameters` panel between the left function tabs and the main image workspace, matching the left control column width.
- Moved the image canvas, Matplotlib toolbar, ROI action row, frame slider, and Run Log into the workspace column to the right of the new parameter panel.
- Kept image fitting based on the remaining workspace canvas size, so the image stays centered and aspect-preserved after resize/maximize.
- Changed simple parameter prompts to render inside the new parameter panel instead of opening small modal popups.
- Updated Preprocess buttons so clicking a tool loads its parameters into the panel and `Run` executes it.
- Expanded exposed Preprocess parameters: Image Shift row parity, Enhance Contrast clip limit, Detect Vessels overlay alpha, and Remove Vessel Artifact threshold.
- Added static GUI tests for the parameter side panel and embedded Preprocess parameter workflow.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_gui_static`.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_bit_depth tests.test_background_image tests.test_interlacing_shift`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py tests\test_gui_static.py`.
- Smoke-tested hidden Tk construction and confirmed `Image Shift` loads `range,row_parity` into the parameter panel while the canvas occupies the workspace column.

## 2026-06-30

### Window Background Image

- Added a full-window background layer using `background.png` at the project root.
- The background now fills the entire application window using centered cover-crop resizing, so the image preserves aspect ratio while filling the available space.
- Added a dedicated `ui_background.py` helper to keep the resize/crop logic isolated from the main GUI file.
- Bundling now includes `background.png` in `NewLight_Analysis.spec` so the packaged EXE keeps the same window background.
- Added regression coverage in `tests\test_background_image.py` for cover-crop behavior and background-path lookup.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_background_image tests.test_gui_static`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py ui_background.py tests\test_background_image.py`.

### Two-Photon Image Shift

- Added automatic interlacing image-shift correction to two-photon folder / `.tdms` conversion.
- The converter estimates the horizontal odd-line correction shift from Ch1 using a default `+/-10 px` search range and applies the same shift to all loaded channels.
- Rebuilds the grayscale analysis movie from corrected channels so ROI, dF/F, heatmaps, and save/export use the corrected data.
- Added a manual `Image Shift` button in the Preprocess tab for rerunning the correction on normal movies or already loaded channel movies.
- Manual multi-channel correction also estimates from Ch1 and applies the same shift to all channels to avoid weak-channel noise causing inconsistent geometry.
- Added `tests\test_interlacing_shift.py` for shift estimation, movie correction, and automatic two-photon conversion correction.
- Added `tests\test_gui_static.py` to guard the Preprocess-tab `Image Shift` button.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_interlacing_shift tests.test_two_photon_converter tests.test_baseline tests.test_stimulus_input tests.test_gui_static`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py tests\test_interlacing_shift.py tests\test_gui_static.py`.
- Fixed the first-pass edge fill behavior: exposed pixels after horizontal odd-line shifting now use the nearest valid row-edge value instead of `0`, preventing the two-photon `+32768` display range from being crushed and making the image look washed out.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_interlacing_shift tests.test_two_photon_converter`.
- Verified `conda run -n caiman_latest python -m py_compile analysis_core.py tests\test_interlacing_shift.py`.

### Workspace Cleanup

- Removed local generated/build/cache/sample-data items from the project root:
  - `build` (~414 MB)
  - `build_release` (~4.2 GB)
  - root/source `__pycache__` folders
  - `.codegraph`
  - local sample dataset folder `2` (~4.9 GB)
  - local sample archive `Example.zip` (~106 MB)
- Preserved source files, tests, workers, packaging scripts, DeepCADRT model files, git metadata, and the current portable release at `dist\NewLight_Analysis`.
- Left `dist\NewLight_Analysis` intact because it is the latest portable build for other-computer testing.
- Updated `.gitignore` to ignore `.codegraph`, the local sample dataset folder `2`, and `Example.zip` if they reappear.
- Left the pre-existing tracked deletion state for old `dist\NewLight_Analysis` manual files unchanged.
- Correction after user feedback: validation sample data must be treated as protected. Future cleanup must not delete or move any validation samples, even when they are untracked or large, unless the user explicitly names them for removal.

### Portable EXE Rebuild

- Rebuilt the portable app with `cmd /c build_exe.bat /nopause`.
- Output folder: `E:\WorkSpace\NewLight_Analysis\dist\NewLight_Analysis`.
- Verified `dist\NewLight_Analysis\check_backends.bat`: bundled Python imports OK; NeuroSeg3 real model smoke OK; CaImAn and DeepCAD-RT backend entry checks OK.
- Confirmed bundled runtime resources include `_internal\NewLight_Worker.exe`, `DeepCADRT_Model\E_02_Iter_6416.pth`, NeuroSeg3 `yolov8s-seg.pt`, DeepCAD-RT source, NeuroAlign source, and worker scripts.

### External Stimulus Input Sampling Rate

- Inspected `E:\WorkSpace\NewLight_Analysis\2\data_user input.txt`: it has four tab-separated columns (`E-phys`, `Respiration`, `Stim. Marker`, `(empty)`) and 3,120,000 numeric samples.
- Read the same folder's protocol recording time as 130 s, so the external input sampling rate is inferred as 24,000 Hz for this dataset.
- Updated stimulus loading to handle multi-column text/CSV files with headers, automatically select the most pulse-like TTL column, and infer `Stim Hz` from the folder protocol when possible.
- For the inspected dataset, the selected column is `E-phys`; trigger detection finds 30 pulses starting at sample 53,029, mapping to video frames 88, 208, 329, ... at 40 Hz.
- Added regression coverage for multi-column `data_user input.txt`-style files, column selection, inferred stimulus sampling rate, and trigger detection.
- Verified Python compilation and `python -m unittest tests.test_stimulus_input tests.test_two_photon_converter tests.test_baseline`.

## 2026-05-29

### Source Launcher And Dist-Only EXE Build

- Restored root `run_NewLight_Analysis.bat` to a source-only launcher: it runs `launch.py` from the project root, preferring `conda run -n caiman_latest python`, and no longer probes for packaged EXEs.
- Updated `build_exe.bat` so portable build output is prepared directly under `dist\NewLight_Analysis`; packaged launchers are generated only inside `dist`, and `build_release` is no longer deleted/recreated by this build path.
- Updated `build_full_release.bat` so full release launchers are generated separately instead of copying the root source launcher.
- Rebuilt with `cmd /c build_exe.bat /nopause`; output is `dist\NewLight_Analysis\NewLight_Analysis.exe`.
- Verified root launcher content is source-only, dist launcher content starts the packaged EXE, and `dist\NewLight_Analysis\check_backends.bat` passes bundled Python, NeuroSeg3, CaImAn, and DeepCAD-RT checks.

### Multi-Channel Grayscale Default And Optional Pseudocolor

- Changed channel handling so loaded channels stay as grayscale channel movies by default; RGB pseudocolor is composed only for display or save when the user selects a non-gray channel color.
- Added `Add Channel Data` in the Data tab for appending movie files, two-photon folders, or direct `.tdms` files into Ch1-Ch5 channel slots.
- Added five square channel color buttons in the View panel. Loaded channels default to gray, unloaded slots are black, and each loaded slot can be set to green/red/yellow/blue/purple/gray or deleted from its color popup. The popup `Delete` button uses the main UI button color instead of a red warning style.
- Changed two-photon conversion to stop generating default `converted_pseudocolor.avi` / channel AVI files; it now keeps temporary grayscale memmaps and lets `Save Current Movie` stream the selected grayscale or pseudocolor output on demand.
- Verified Python compilation, channel pseudocolor RGB composition, pseudocolor AVI saving, and a Tk GUI channel-render smoke test.

### NeuroSeg3 Packaged Runtime Fix

- Reproduced the packaged NeuroSeg3 failure with a real smoke image and bundled `NewLight_Worker.exe`; the error was PyTorch 2.6+ rejecting the older YOLO `.pt` checkpoint because `torch.load()` now defaults to `weights_only=True`.
- Updated `workers/run_neuroseg3.py` to load trusted NeuroSeg3 YOLO checkpoints with the legacy `weights_only=False` behavior when that PyTorch argument exists.
- Strengthened `check_backends.bat` so NeuroSeg3 validation creates a temporary image, loads the bundled `yolov8s-seg.pt`, runs prediction, and verifies a `.npz` mask output instead of only checking `--help`.
- Rebuilt the portable release with `conda run -n caiman_latest cmd /c build_exe.bat /nopause`.
- Verified `build_release\NewLight_Analysis\check_backends.bat`: bundled Python imports OK; NeuroSeg3 real model smoke OK; CaImAn and DeepCAD-RT help checks OK.

## 2026-05-14

### Portable EXE Build Script Refresh

- Updated `NewLight_Analysis.spec` so the portable EXE bundle includes recent runtime resources: `PACKAGING.md`, `NeuroAlign_atlas_registration_help.txt`, `NeuroAlign_atlas_registration_summary.json`, and `neuroalign_step_worker.py`.
- Added `/nopause` / `--no-pause` support to `build_exe.bat` and `build_full_release.bat` for unattended Codex builds.
- Updated `check_backends.bat` to locate bundled backend workers and the DeepCAD-RT model under PyInstaller's `_internal` runtime resource folder.
- Rebuilt the portable EXE with `conda run -n caiman_latest cmd /c build_exe.bat /nopause`.
- Output: `build_release\NewLight_Analysis\NewLight_Analysis.exe` and `build_release\Run_NewLight_Analysis.bat`.
- Verified Python compilation, release resource layout, and EXE startup smoke test. Release backend check found CaImAn and DeepCAD-RT OK; NeuroSeg3 still fails in the external `neuroseg3` conda environment because its `ultralytics` install is missing `cfg\default.yaml`.

### Save Current Movie Dialog

- Changed `Save Current Movie` from silent `result.<ext>` output to a standard Save As dialog.
- The dialog opens in the loaded movie's folder, suggests `result.avi`, `result.tif`, or `result.tiff` from the input type, and lets the user change both folder and filename.
- Canceling the dialog now exits without running DeepCAD-RT or writing any output; confirmed save behavior still uses the current processed movie and the DeepCAD blend when enabled.

## 2026-05-11

### Built-in Auto ROI Seed Estimate

- Made the toolbar coordinate readout white for better contrast on the dark canvas background.
- Added cursor-seeded area estimation to `Built-in Auto ROI` so the current image pixel position can prefill a rough `Min area` / `Max area` suggestion.
- The area suggestion uses the connected component around the mouse position as a heuristic, then lets the dialog remain editable.

### NeuroSeg3 Confidence Manual Input

- Replaced the NeuroSeg3 detection-confidence slider with a plain numeric input so sub-0.01 values such as `0.002` can be entered directly.
- Kept the mask pixel cutoff fixed at `0.50` and left the weights chooser / fallback toggle in place.
- Updated the project notes to reflect that this ROI backend may need unusually low confidence values on the current dataset.

### NeuroSeg3 ROI Dialog Simplification

- Replaced the plain-text NeuroSeg3 ROI parameter prompt with a dedicated dialog that uses a detection-confidence slider and quick preset buttons.
- Kept the mask pixel cutoff fixed at `0.50` in the GUI so users only tune the primary model confidence during ordinary ROI runs.
- Added a weight-path chooser and a checkbox-style fallback toggle to make the workflow less error-prone than the original yes/no text entry.

### Display Resize Binding Fix

- Restored TkAgg's native canvas resize handling by moving the app-specific redraw hook to Matplotlib `resize_event`.
- Kept the main image auto-fit and centering logic on top of the backend resize path, so the display now follows the actual visible canvas instead of only changing the rendered buffer.
- Documented the resize binding rule in the project handoff to avoid replacing the backend `<Configure>` handler again.

## 2026-05-10

### Portable Application Build

- Rebuilt the portable application from the current `main` branch using the `caiman_latest` conda environment:

  ```bash
  conda run -n caiman_latest cmd /c build_exe.bat
  ```

- Pre-build checks passed:

  ```bash
  python -m py_compile E:\WorkSpace\NewLight_Analysis\NewLight_Analysis.py E:\WorkSpace\NewLight_Analysis\analysis_core.py
  conda run -n caiman_latest python -c "import PyInstaller, openpyxl; print('build deps ok')"
  ```

- Generated portable app entry points:

  ```text
  E:\WorkSpace\NewLight_Analysis\build_release\Run_NewLight_Analysis.bat
  E:\WorkSpace\NewLight_Analysis\build_release\NewLight_Analysis\NewLight_Analysis.exe
  ```

- Build note: this run generated the portable application folder only; no Inno Setup installer was rebuilt in this step.

## 2026-05-09

### Context Safety And New Chat Handoff

- Added a task-completion context-safety self-check to `PROJECT_HANDOFF.md`.
- Documented the 80% background/context threshold for proactive handoff refresh.
- Documented the 70% post-compression distortion threshold for recommending a new chat.
- Added a new-chat startup checklist that tells the next assistant which project files, git commands, and records to inspect first.

### Heatmap Colorbar Placement

- Changed heatmap preview/AVI colorbar rendering from an overlay on the right edge of the image to a separate appended right-side panel.
- Updated AVI writing to infer output dimensions from the rendered first frame, so videos with a colorbar can be wider without cropping or covering image data.

### Heatmap Only AVI Mode

- Added a `Heatmap only` option to the heatmap AVI dialog.
- When enabled, preview and exported AVI frames remove the raw grayscale background and render heatmap values on a white background.
- `ROI only` continues to mask the heatmap region when both options are enabled; ROI-excluded pixels remain white.

## 2026-05-08

### Repository Initialization And Project Records

- Initialized Git tracking for the NewLight_Analysis project root.
- Added `.gitignore` to avoid committing generated build artifacts, IDE state, Python caches, temporary files, and large imaging data.
- Added `PROJECT_HANDOFF.md` as the standing handoff summary for future continuation.
- Added this `WORK_LOG.md` as the running project record.

### Display / Toolbar Cleanup

- Restored Matplotlib's interactive navigation toolbar under the main canvas.
- Removed the duplicate custom `Fit View / Zoom In / Zoom Out` row because the navigation toolbar covers those interactions.
- Kept ROI-specific controls in their own row.
- Verified Python syntax with:

  ```bash
  python -m py_compile E:\WorkSpace\NewLight_Analysis\NewLight_Analysis.py E:\WorkSpace\NewLight_Analysis\analysis_core.py
  ```

### Current Known Focus

- Main image display must remain fully visible, centered, and correct for non-square or mixed-resolution videos.
- Display-related behavior should be tested carefully after future preprocessing or ROI interaction changes.

### Packaging Build

- Installed build-time dependencies into the `caiman_latest` conda environment:

  ```bash
  conda run -n caiman_latest python -m pip install pyinstaller openpyxl
  ```

- Built the portable folder distribution with:

  ```bash
  conda run -n caiman_latest cmd /c build_exe.bat
  ```

- Generated portable app entry points:

  ```text
  E:\WorkSpace\NewLight_Analysis\build_release\Run_NewLight_Analysis.bat
  E:\WorkSpace\NewLight_Analysis\build_release\NewLight_Analysis\NewLight_Analysis.exe
  ```

- Generated the Inno Setup installer with:

  ```bash
  "D:\Inno Setup 6\ISCC.exe" "E:\WorkSpace\NewLight_Analysis\NewLight_Analysis_setup.iss"
  ```

- Installer output:

  ```text
  E:\WorkSpace\NewLight_Analysis\Output\NewLight_Analysis安装程序.exe
  ```

- Build note: this package was built from the `caiman_latest` environment, so the generated bundle is large because that environment includes heavy scientific and GPU-related dependencies.

### Heatmap AVI Controls

- Restored the heatmap AVI maximum display intensity control that mirrors the older `2cafe_analysis` `caxis_range` upper threshold behavior.
- Added `Max display` to the heatmap AVI dialog. `auto` keeps percentile-based scaling; a numeric value fixes the heatmap/colorbar upper limit.
- Restored a visible `dF/F` colorbar for heatmap preview and saved AVI frames.
- Added `Show colorbar` toggle to the heatmap AVI dialog.

### Cursor Readout / Built-in Auto ROI

- Forced the Matplotlib toolbar cursor readout to render in white on the dark theme so the live `x / y` coordinate display stays readable.
- Updated `Built-in Auto ROI` to present `Min area` and `Max area` explicitly as pixel-area values (`px^2`).
- When the mouse is hovering on image content, the app now logs both the estimated ROI area range and an equivalent cell diameter so users can convert a rough visual cell-size estimate into area bounds more easily.

### Built-in Auto ROI Sample Fill

- Added a dedicated `Built-in Auto ROI` dialog with a `Use last 2 ROIs` helper.
- The helper reads the last two drawn ROIs, treats them as size samples, and fills `Min area` / `Max area` from those sample areas.
- This is meant to replace brittle single-point seed estimates on noisy or ring-like images where the thresholded connected-component size can be misleading.

### NeuroAlign Atlas Notes

- Added `NeuroAlign_atlas_registration_summary.json` in the repo root as a handoff note for `build_atlas_from_lines_autocomplete.py` and `atlas_registration_merged_bilateral_midline.py`.
- The summary records the effective registration defaults, the README-recommended trial config, and the first tuning order to try for better accuracy.
- It also notes a stale docstring command in the atlas builder (`build_atlas_from_lines_final.py`) so the entry-point text can be cleaned up later.

### NeuroAlign ROI Integration

- Added ROI-panel buttons for `Atlas Reference Builder` and `NeuroAlign`, placed below the two automatic ROI buttons.
- Added focused parameter dialogs for both workflows, each with a `Help` button that opens a user-friendly NeuroAlign parameter guide.
- Added `NeuroAlign_atlas_registration_help.txt` because the previous JSON handoff was useful for developers but too dense for end users.
- Added atlas JSON loading via `analysis_core.process_atlas_json`, so generated or warped atlas JSON files can become current ROIs directly.
- Updated `Load ROI .npz` to `Load ROI / Atlas` because the loader now accepts `.npz`, atlas image files, and atlas JSON files.
- NeuroAlign runs through the `caiman_latest` backend environment; installed `python-igraph` and `leidenalg` there for the Leiden graph clustering step.
- Added `NeuroAlign_runs/` to `.gitignore` for generated registration outputs.
- Updated the shared conda worker runner to force UTF-8 text capture so NeuroAlign's Chinese/status output does not trip Windows GBK encoding.

### NeuroAlign ROI Integration Validation

- Continued the interrupted integration pass and rechecked the final GUI/backend contract before committing.
- Verified `NewLight_Analysis.py` and `analysis_core.py` compile with `python -m py_compile`.
- Verified `analysis_core.process_atlas_json` imports `2cafe_analysis/NeuroAlign/atlas_regions_raw.json` into 26 ROI masks at a 500 x 500 target shape.
- Verified the `caiman_latest` backend can import `cv2`, `numpy`, `scipy`, `skimage`, `matplotlib`, `sklearn`, `igraph`, and `leidenalg`.
- Smoke-tested main Tk GUI construction after adding the new ROI controls.
- Ran the Atlas Reference Builder through the same backend wrapper and confirmed it created `NeuroAlign_runs/test_builder_final/atlas_regions_raw.json`.

### NeuroAlign Atlas Path / Error Display Fix

- Fixed NeuroAlign launch so the GUI passes `--video`, `--atlas_json`, and `--outdir` explicitly alongside the generated config file.
- This avoids the registration script's argparse default `output/atlas_regions_raw.json` overriding the atlas path saved in the config bundle.
- Shortened the bottom status label to a one-line summary so long worker errors no longer stretch into the main image display area.
- Worker failure popups now show a concise summary and leave the full traceback/details in the bottom `Run Log`.
- Re-ran `python -m py_compile NewLight_Analysis.py analysis_core.py` and confirmed the registration parser receives the explicit atlas path.

### NeuroAlign Preview Wizard

- Replaced the one-shot NeuroAlign dialog with a three-step preview wizard: outer contour preview, clustering preview, and final atlas preview.
- The wizard keeps the selected video, atlas JSON, output directory, and tunable parameters in `NewLight_user_settings.json`; this file is ignored by git.
- `Rebuild` reruns NeuroAlign with the current parameters and refreshes the active preview. `Next` moves through the stages, and `Use Result` imports `warped_atlas_regions.json` into the main video ROI overlay.
- Added a custom outer fitting preview `outer_fit_preview.png` with the current mean/projection image rendered at 30% opacity, plus subject outer contour, affine atlas outer contour, and atlas midline.
- Added a custom clustering preview `cluster_on_affine_preview.png` that overlays Leiden clusters with the affine atlas boundary and intentionally hides the mean image.
- Exposed more stage-specific tuning controls for mask/outer/midline fit, clustering, and final TPS/adaptive search.

### NeuroAlign True Step Worker

- Added `neuroalign_step_worker.py` so NeuroAlign rebuilds are truly staged instead of running the full registration pipeline for every preview.
- Step 1 / `outer` now runs video preprocessing, subject mask extraction, outer affine fitting, and saves cached intermediates such as `preprocessed_video.npy`, `mean_img.npy`, `subject_mask.npy`, `affine_atlas_regions.json`, and `affine_atlas_label_map.npy`.
- Step 2 / `cluster` now reuses the cached preprocessed video and subject mask, computes only the Leiden label map, and saves `leiden_label_map.npy` plus clustering preview inputs.
- Step 3 / `final` now reuses the cached label map and subject mask, then runs only inner matching / TPS / final atlas export.
- The GUI now calls the step worker with `--stage outer`, `--stage cluster`, or `--stage final` depending on the active wizard page.
- Added missing defaults for clustering parameters so Step 2 no longer opens with blank parameter fields.
- The wizard now replaces blank values from older saved settings with current defaults so stale local settings cannot keep Step 2 empty.
- Rebuilding Step 1 clears stale downstream cluster/final outputs, and rebuilding Step 2 clears stale final outputs, so old files no longer make a partial rebuild look like a full pipeline run.
- Verified Python compilation, Tk wizard construction, cluster default values, and `caiman_latest` worker import/help.

### NeuroAlign Step 2 Preview Fallback

- Fixed the Step 2 preview fallback so it no longer searches for `subject_inner_boundaries.png` before clustering has been rebuilt.
- When Step 2 opens immediately after Step 1, the wizard now reuses generated Step 1 previews such as `outer_fit_preview.png` until the user clicks `Rebuild` for clustering.
- If no clustering preview exists yet, the caption now says to rebuild Step 2 instead of showing a misleading missing-file path.

### NeuroAlign Step 3 Preview Fallback

- Fixed the Step 3 preview fallback so it no longer reports missing `final_warp_overlay.png` before the final stage has been rebuilt.
- When Step 3 opens immediately after Step 2, the wizard now shows `cluster_on_affine_preview.png` until the user clicks `Rebuild` for final atlas generation.
- If Step 2 output is also unavailable, Step 3 falls back to Step 1 previews such as `outer_fit_preview.png`.

### NeuroAlign Wizard Navigation / Log Cleanup

- Added a `Back` button to the NeuroAlign wizard. It is disabled on Step 1 and moves Step 3 -> Step 2 or Step 2 -> Step 1.
- Suppressed `FutureWarning` output inside `neuroalign_step_worker.py` so skimage deprecation messages no longer clutter the Run Log.
- Added GUI-side backend log cleanup for known OpenCL vendor `temp.txt` noise and FutureWarning blocks while preserving real error lines.

### NeuroAlign Midline-Locked Outer Affine

- Investigated the case where `midline_profile_overlay.png` correctly identified the bilateral fissure, but the Step 1 red atlas contour still appeared slanted or off-midline.
- Found that the old outer affine stage only received one averaged subject midline x value; the full detected midline/fissure profile did not stay active during the contour-refinement loop.
- Added a NewLight-side runtime patch in `neuroalign_step_worker.py` that replaces NeuroAlign's outer affine estimator with a weighted fit using landmark, contour, and detected midline anchor points.
- The new fit reports contour error, midline error, rotation, shear, and midline-anchor count in the Run Log, making Step 1 easier to debug.
- Kept the rejected preview-TPS experiment out of the final code path because it over-deformed internal atlas polygons and would be misleading in the Step 1 preview.
- Validation on `NeuroAlign_runs/neuroalign_20260513_105405` Step 1: `mean contour error = 13.672 px`, `midline error = 3.998 px`, `rotation = -0.95 deg`, `shear = 0.000`, `midline anchors = 12`.

### View Panel Cleanup

- Removed the `Corr` projection option from the Data tab `View` panel.
- Removed the `Show dF/F Heatmap` button from the same `View` panel.
- Kept the underlying correlation / heatmap code and Analysis-tab heatmap AVI workflow intact.
- Verified with `python -m py_compile NewLight_Analysis.py analysis_core.py neuroalign_step_worker.py`.
- Smoke-tested Tk GUI construction and confirmed `Corr` / `Show dF/F Heatmap` are no longer present in widget text.

### DeepCAD-RT View Denoise Integration

- Continued the interrupted DeepCAD-RT integration in the Data tab `View` panel.
- Added a `DeepCAD-RT` toggle and `Weight` field that blend the current raw display with a cached DeepCAD-RT denoised movie/projection.
- Added async preview denoising so the UI can keep working while the backend runs.
- Added DeepCAD-aware saving: when the toggle is enabled, `Save Current Movie` writes the blended raw/denoised movie.
- Added `workers/run_deepcadrt.py` to call `DeepCAD-RT/DeepCAD_RT_pytorch/deepcad.test_collection.testing_class` through the `deepcadrt` conda environment.
- Added model-path validation before writing temporary input data. The default `.pth` model download folder is `E:\WorkSpace\DeepCAD-RT\DeepCAD_RT_pytorch\pth\ModelForPytorch\DownloadedModel`.
- If `DownloadedModel` exists as a file or has no `.pth` files, the app now reports that it must be replaced with a folder containing downloaded `.pth` models.
- Verified `python -m py_compile NewLight_Analysis.py analysis_core.py workers/run_deepcadrt.py`.
- Verified `workers/run_deepcadrt.py --help` and a GUI smoke test with `DeepCAD-RT` present while `Corr` / `Show dF/F Heatmap` remain absent.

### DeepCAD-RT Project Model / Packaging Prep

- Switched NewLight's default DeepCAD-RT model from the external DeepCAD download/cache path to the project-local model file `DeepCADRT_Model\E_02_Iter_6416.pth`.
- Kept the external DeepCAD-RT code/env at `E:\WorkSpace\DeepCAD-RT\DeepCAD_RT_pytorch`; only the default `.pth` model is now carried by the NewLight project for easier packaging.
- Updated `workers/run_deepcadrt.py` so an explicit single `.pth` path is accepted and converted to DeepCAD-RT's required model-folder contract.
- Updated `NewLight_Analysis.spec` to include `DeepCADRT_Model` in the PyInstaller onedir bundle.
- Updated `build_exe.bat` to fail early if the project-local `.pth` model is missing.
- Added `build_full_release.bat` for a future full portable + optional Inno Setup installer build. This script was written but not executed.

### DeepCAD-RT Overlap / Result Output Fix

- Fixed a Windows `WinError 123` failure in `workers/run_deepcadrt.py`. DeepCAD-RT builds an internal output folder name from `datasets_path`; passing an absolute Windows path such as `C:\Users\...` put an illegal `:` into that folder name. The worker now runs inside its temporary directory and passes relative `datasets` / `results` paths to DeepCAD-RT.
- `analysis_core.run_deepcadrt_denoise(..., overlap=...)` passes the backend DeepCAD-RT patch `overlap_factor`; the GUI keeps the user-facing `Weight` field as a raw/denoised display and export blend ratio.
- Added stale-result protection for async DeepCAD preview runs: if the movie changes while a worker is running, the old worker result is ignored when it returns.
- Changed `Save Current Movie` output behavior to write `result.tif`, `result.tiff`, or `result.avi` into the same folder as the loaded source when the source is TIF/TIFF/AVI. Unsupported source video extensions fall back to `result.tif`.
- Added `analysis_core.save_movie`, including AVI writing through OpenCV MJPG at the current Movie Hz. TIFF output preserves float stacks; AVI output is scaled to 8-bit using a 1-99 percentile display range.
- Verified `python -m py_compile NewLight_Analysis.py analysis_core.py workers\run_deepcadrt.py`, `conda run -n deepcadrt python workers\run_deepcadrt.py --help`, Tk GUI construction, and a small TIFF/AVI save-read smoke test.

### DeepCAD-RT Model Fmap Auto-Match

- Investigated the `size mismatch for Network_3D_Unet` error when loading `DeepCADRT_Model\E_02_Iter_6416.pth`.
- Confirmed the checkpoint's first convolution has shape `[16, 1, 3, 3, 3]`, while DeepCAD-RT builds only `[8, 1, 3, 3, 3]` when `fmap=16` because its `DoubleConv` halves the first encoder channel count.
- Updated `workers/run_deepcadrt.py` to inspect the selected `.pth` file and infer the required DeepCAD `fmap` automatically. The project-local model now infers `fmap=32`.
- Restored the Data tab `Weight` field to the original raw/denoised blend behavior with default `0.5`; `Weight` is not the backend `overlap_factor`.
- Verified `python -m py_compile NewLight_Analysis.py analysis_core.py workers\run_deepcadrt.py`, `conda run -n deepcadrt python workers\run_deepcadrt.py --help`, direct `infer_required_fmap(...) == 32`, and Tk GUI construction showing `Weight` but not `Overlap`.

### Session Temp Preview Outputs

- Added a per-run session temp directory created under the OS temp folder and deleted on app close.
- Moved DeepCAD-RT preview/save intermediates, NeuroSeg3 worker inputs/masks, and CaImAn worker TIFFs into that session temp directory instead of writing `NewLight_temp` beside the source movie.
- DeepCAD-RT preview remains a display/save overlay only. It no longer temporarily replaces `state.movie`, because large movies made that approach too heavy and it confused later preprocessing.
- Kept formal output tied to Data -> `Save Current Movie`: without that button, DeepCAD preview files remain temporary and are cleaned up with the app session.
- Weight edits are now monitored while typing; if the value changes, the current view redraws immediately without rerunning DeepCAD.
- Current preprocessing buttons are still destructive/stacking operations on `state.movie`: `Save Current Movie` saves the processed current movie, and multiple preprocessing operations do stack in order. A future non-destructive pipeline/config refactor should convert these into recorded operations that are reapplied for preview and full-movie export.
- Verified Python compilation, session temp cleanup on close, and a small GUI smoke test for DeepCAD display overlay / Weight redraw / save blending.

### Full Bundled Backend Release

- Continued the interrupted packaging pass and converted the PyInstaller build from a GUI-only app plus external conda/workspace assumptions into a bundled runtime with `NewLight_Analysis.exe` and console `NewLight_Worker.exe`.
- `analysis_core.py` now resolves runtime resources through PyInstaller `_MEIPASS` when frozen and falls back to the source workspace during development.
- Bundled runtime resources now include `workers`, `DeepCADRT_Model\E_02_Iter_6416.pth`, NeuroSeg3 local source/weights/config/utils, DeepCAD-RT `deepcad` source, NeuroAlign source, NeuroAlign help/summary files, and `PACKAGING.md`.
- Added `worker_launcher.py`; frozen backend jobs now run through `NewLight_Worker.exe` instead of requiring `conda run` on target machines.
- Added a minimal project-local `csbdeep.utils.normalize` compatibility module because DeepCAD-RT imports it from display helpers, but the full `csbdeep` dependency is unnecessary for NewLight's inference path.
- Added PyInstaller data fixes for CaImAn dependencies: `hdmf` / `pynwb` schema files and `ipyparallel\cluster\shellcmd_receive.py`, which is read from disk at runtime.
- Updated `check_backends.bat` so release validation uses bundled `NewLight_Worker.exe` when present.
- Built the full portable release with `conda run -n caiman_latest cmd /c build_exe.bat /nopause`.
- Final output folder: `E:\WorkSpace\NewLight_Analysis\build_release\NewLight_Analysis`.
- Verified `check_backends.bat`: bundled Python imports OK; NeuroSeg3, CaImAn, and DeepCAD-RT worker help checks OK.
- Verified deep frozen backend imports through `NewLight_Worker.exe`: `ultralytics`, `caiman`, `igraph`, `leidenalg`, `deepcad.test_collection`, `atlas_registration_merged_bilateral_midline`, and `csbdeep.utils.normalize`.
- Verified frozen GUI-side backend dispatch by importing `analysis_core` through `NewLight_Worker.exe -c` and calling `run_conda_worker(...)`; it resolved `APP_EXEC_DIR` to the release folder, `APP_RESOURCE_DIR` to `_internal`, and successfully launched a bundled worker help command.
- Verified GUI startup smoke: `NewLight_Analysis.exe` stayed alive for 8 seconds and was then closed.
- Confirmed bundled model/resource files include the DeepCAD-RT `.pth` and NeuroSeg3 `.pt/.onnx/.engine` weights under `_internal`.
- Inno Setup `ISCC.exe` was not found on this machine, so an installer `.exe` was not generated; the complete portable folder is ready, and `build_full_release.bat` will build the installer automatically once Inno Setup is installed.

### Worker Layout Polish

- Moved the bundled backend executable from the release root into `_internal\NewLight_Worker.exe` so the top-level folder exposes only `NewLight_Analysis.exe` to users.
- Changed the worker executable icon from the app icon to PyInstaller's console/tool icon, making it visually distinct if a user opens `_internal`.
- Updated frozen worker discovery in `analysis_core.run_conda_worker(...)` and `check_backends.bat` to prefer `_internal\NewLight_Worker.exe`.
- Rebuilt with `conda run -n caiman_latest cmd /c build_exe.bat /nopause`.
- Verified the top-level release folder contains `NewLight_Analysis.exe`, `_internal`, `check_backends.bat`, and `setup_caiman_latest.bat`, with no top-level `NewLight_Worker.exe`.
- Verified `_internal\NewLight_Worker.exe` runs backend help checks, deep backend imports still pass, GUI startup smoke still passes, and bundled model/resource files remain present under `_internal`.

### Packaged User Manual

- Added a complete Chinese user manual to the packaged output folder `dist\NewLight_Analysis`.
- Generated six real UI screenshots from the Tk application with synthetic example data: Data, Preprocess, ROI, Analysis, Heatmap AVI, and NeuroAlign wizard.
- Wrote the manual in Markdown, DOCX, and PDF formats:
  - `dist\NewLight_Analysis\NewLight_Analysis_User_Manual.md`
  - `dist\NewLight_Analysis\NewLight_Analysis_User_Manual.docx`
  - `dist\NewLight_Analysis\NewLight_Analysis_User_Manual.pdf`
  - screenshots in `dist\NewLight_Analysis\manual_assets\`
- Documented daily workflow, installation/runtime notes, Data/Preprocess/ROI/Analysis controls, export files, troubleshooting, and paper-methods wording.
- Included formulas for projection, DeepCAD-RT blending, trigger mapping, preprocessing, dF/F extraction, ROI trace averaging, trace baseline correction, peak detection, correlation, heatmap rendering, atlas-image ROI, atlas reference building, and NeuroAlign scoring.
- Verified the DOCX structure with `python-docx`: 103 non-empty paragraphs, 5 tables, and 6 embedded images.
- Converted the DOCX to PDF with local Microsoft Word COM automation and verified the PDF has 9 pages with extractable text.

### Stimulus Event Average / Split Analysis Exports

- Removed the Data-tab `Export Analysis` one-shot report button from the GUI.
- Removed the Data-tab `Trial Average` button so stimulus-response analysis lives in the Analysis tab.
- Added `Stimulus Event Average` to the Analysis tab. It asks for pre-event seconds, post-event seconds, event-heatmap window start/end seconds, and optional top fluorescence percent.
- The new event analysis uses current ROI traces and detected/generated stimulus frames, then exports:
  - one per-ROI stimulus-aligned response plot with individual trials in gray, the mean in black, and the stimulus onset as a red dashed line
  - a mean trace CSV for all ROIs
  - a compressed NPZ containing all aligned trial traces
  - a whole-brain stimulus-aligned mean dF/F heatmap
  - an optional top x% fluorescence heatmap when the user enters a positive top-percent value
  - a JSON summary with timing, trigger count, ROI count, movie shape, and output paths
- Added Analysis-tab export buttons that split the old report behavior into user-selectable actions:
  - `Export Traces CSV`
  - `Export Trace Plot PNG`
  - `Export ROI Statistics`
  - `Export Correlation`
  - `Export dF/F Heatmap PNG`
  - `Export ROI Snapshot`
  - `Export Summary JSON`
- Added reusable core helpers for event-aligned blocks/means, per-ROI event plots, event heatmaps, trace CSV export, ROI statistics export, correlation export, ROI snapshot export, and summary JSON export.
- `extract_traces` now accepts `show_window=False` so export actions can compute traces without forcing a trace-preview popup.
- Verified `python -m py_compile NewLight_Analysis.py analysis_core.py`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py neuroalign_step_worker.py workers\run_deepcadrt.py`.
- Smoke-tested the core event exporter on synthetic data: it generated 7 files including 2 ROI plots, full heatmap, top 10% heatmap, mean CSV, trials NPZ, and summary JSON.
- Smoke-tested GUI construction and confirmed `Export Analysis` / `Trial Average` are absent while the new Analysis export buttons are present.

### Packaged Manual Refresh After Rebuild

- Updated `dist\NewLight_Analysis\NewLight_Analysis_User_Manual.docx` after the latest rebuild so it matches the new Analysis-tab workflow.
- Refreshed the manual text to remove old `Export Analysis` and `Trial Average` references.
- Added documentation for `Stimulus Event Average`, including pre/post event windows, event heatmap start/end seconds, optional `Top fluorescence %`, skipped edge events, and generated output files.
- Added documentation for the split Analysis export buttons, including `Export Trace Plot PNG`.
- Re-exported `dist\NewLight_Analysis\NewLight_Analysis_User_Manual.pdf` from the updated DOCX with Microsoft Word COM automation.
- Verified the updated DOCX contains 112 non-empty paragraphs, 5 tables, and 6 embedded images; the PDF has 11 pages and contains the new stimulus-event section.

### Hidden Backend Console Windows

- Added `analysis_core.hidden_subprocess_kwargs()` to hide Windows console windows for backend subprocess calls.
- Applied the hidden subprocess settings to `analysis_core.run_conda_worker(...)`, which is the shared launch path for DeepCAD-RT, NeuroSeg3, CaImAn, NeuroAlign, and frozen `NewLight_Worker.exe` jobs.
- Applied the same hidden settings to the NeuroSeg3 CUDA status probe.
- This addresses the black console window appearing when enabling DeepCAD-RT preview from the GUI.
- Verified `python -m py_compile analysis_core.py NewLight_Analysis.py`.
- Verified a lightweight `run_conda_worker('caiman_latest', '-c', ...)` call returns successfully with hidden-window kwargs active.

### Workspace Cleanup

- Performed a conservative workspace cleanup without permanent deletion.
- Moved generated/cache/runtime output folders to the recoverable quarantine folder `E:\WorkSpace_cleanup_20260521_145153`.
- Moved items:
  - `NewLight_Analysis\build`
  - `NewLight_Analysis\build_release`
  - `NewLight_Analysis\Output`
  - `NewLight_Analysis\NewLight_temp`
  - `NewLight_Analysis\NeuroAlign_runs`
  - `NewLight_Analysis\__pycache__`
  - `NewLight_Analysis\csbdeep\__pycache__`
  - `NewLight_Analysis\workers\__pycache__`
  - `logs`
- Preserved core source, model, packaging scripts, handoff records, and the current `dist\NewLight_Analysis` portable release/manual folder.
- Post-cleanup size check: `E:\WorkSpace\NewLight_Analysis` is about 3.65 GB, mostly from the preserved `dist` release folder; the quarantine folder is about 5.89 GB.

### dF/F Baseline Frame Window

- Changed Protocol baseline inputs from seconds to frame units in the GUI: `Base start frame` and `Base dur frames`.
- Added `analysis_core.baseline_from_frames(...)`.
- dF/F baseline behavior is now:
  - `Base dur frames = 0`: use the full-movie 25th percentile baseline.
  - `Base dur frames > 0`: use the mean image over frames `[Base start frame, Base start frame + Base dur frames)`, clipped to the movie length.
- Invalidated cached baseline/dF/F/traces when baseline frame parameters change, so trace extraction, dF/F heatmaps, heatmap AVI generation, and exports use the current Protocol settings.
- Added `tests\test_baseline.py` to lock the two baseline behaviors.
- Verified `conda run -n caiman_latest python -m unittest tests.test_baseline`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py`.

### Two-Photon Folder Converter

- Changed the Data-tab open action from `Open Movie` to `Open Source`.
- `Open Source` now lets the user choose either a movie file or a two-photon data folder.
- Added built-in conversion for folders containing `protocol*.txt` and `*.tdms` files.
- The converter reads the protocol for frame size, frame rate, recording time, and recorded channels, then streams TDMS `int16` image frames into a temporary analysis movie.
- TDMS image values are shifted by `+32768` to match the LabVIEW thumbnail/TIFF convention and keep dF/F baselines positive.
- Ch1 is mapped to green and Ch2 to red in a temporary pseudocolor AVI. If a dataset only contains Ch1, the red channel remains blank.
- The GUI displays temporary pseudocolor AVI frames for converted folders while preserving a grayscale analysis movie for ROI, dF/F, heatmaps, and exports.
- `Save Current Movie` now defaults to `result.avi` and enforces AVI output. For an unmodified converted folder movie, it copies the temporary pseudocolor AVI to the chosen save path.
- Added regression coverage in `tests\test_two_photon_converter.py` for protocol parsing, Ch1-green/Ch2-red mapping, synthetic TDMS restoration, and AVI writing.
- Verified the real sample folder `E:\WorkSpace\Image format converter Folder （new）\20260424_A04` is recognized as a two-photon folder with 600x600 frames, 40 Hz, 2400 expected frames, Ch1 only, and 2400 TDMS image slots.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_baseline tests.test_two_photon_converter`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py`.

### Frozen OpenCV Loader Portability

- Diagnosed the target-machine OpenCV failure:
  `ImportError: ERROR: recursion is detected during loading of "cv2" binary extensions`.
- Root cause: the PyInstaller bundle copied conda OpenCV's `cv2\config.py` and `cv2\config-3.11.py` with build-machine absolute paths such as `D:/anaconda3/envs/caiman_latest/...`; this worked on the build PC but failed on other computers and made the OpenCV loader re-import `cv2` recursively.
- Added `tools\patch_frozen_cv2.py` to rewrite frozen OpenCV config files to self-contained paths under the bundle's `_internal` folder.
- Updated `NewLight_Analysis.spec`, `build_exe.bat`, and `build_full_release.bat` so future builds automatically patch those frozen OpenCV loader paths.
- Patched the current `dist\NewLight_Analysis` portable folder in place.
- Verified the current frozen worker imports `numpy`, `scipy`, `cv2`, `tifffile`, `pandas`, and `matplotlib`; `cv2.__version__` reports `4.13.0`.
- Verified bundled backend help entry points for NeuroSeg3, CaImAn, and DeepCAD-RT still launch through `_internal\NewLight_Worker.exe`.
- Verified `conda run -n caiman_latest python -m py_compile tools\patch_frozen_cv2.py NewLight_Analysis.py analysis_core.py`.

### Build Script Python Selection Fix

- Diagnosed a direct `build_exe.bat` failure where the script used the PATH Python (`Python312`) instead of the project build environment, causing PyInstaller to fail before project analysis with `ModuleNotFoundError: No module named 'pkg_resources'`.
- Updated `build_exe.bat` and `build_full_release.bat` to prefer `conda run -n caiman_latest python` automatically, while still falling back to PATH Python if conda is unavailable.
- Fixed Windows batch control flow by using `call conda ...`; direct `conda` calls inside another `.bat` transfer control and can make the script end after the environment probe.
- Added a build preflight that installs `setuptools<81` when `pkg_resources` is missing, because newer setuptools builds can omit that compatibility module while PyInstaller/altgraph still imports it.
- Added a dependency preflight for the selected build Python before cleaning/building.
- Re-ran `cmd /c build_exe.bat /nopause`; build succeeded and produced `build_release\NewLight_Analysis\NewLight_Analysis.exe`.
- Verified the release worker imports `numpy`, `scipy`, `cv2`, `tifffile`, `pandas`, and `matplotlib`, with OpenCV `4.13.0`.
- Verified `build_release\NewLight_Analysis\check_backends.bat` reports bundled Python, NeuroSeg3, CaImAn, and DeepCAD-RT backend checks OK.

### Packaged DeepCAD-RT cuDNN Runtime Fix

- Reproduced the packaged DeepCAD-RT/CUDA failure with `_internal\NewLight_Worker.exe -c "import torch; print(torch.backends.cudnn.version())"`; the frozen worker failed with `Invalid handle. Cannot load symbol cudnnGetVersion`.
- Confirmed the source `caiman_latest` environment returned cuDNN version `92101`, so the problem was packaging rather than the two-photon folder converter or DeepCAD model.
- Found that the portable bundle contained only `cudnn64_9.dll`, while conda's cuDNN 9 runtime also needs split DLLs such as `cudnn_ops64_9.dll`, `cudnn_graph64_9.dll`, `cudnn_adv64_9.dll`, and the engine DLLs.
- Updated `NewLight_Analysis.spec` to explicitly collect CUDA/cuDNN runtime DLLs from the build environment's `Library\bin`.
- Updated `check_backends.bat` so the bundled Python check now imports `torch` and prints both `torch.version.cuda` and `torch.backends.cudnn.version()`.
- Removed the modal DeepCAD-RT preview error popup; preview failures now remain in the bottom status line and Run Log.
- Replaced generated launcher echo lines with a robust `run_NewLight_Analysis.bat` template and copy it both beside the release folder and inside `build_release\NewLight_Analysis`.
- Re-ran `cmd /c build_exe.bat /nopause`; build succeeded.
- Verified the rebuilt bundle includes cuDNN split DLLs, `nvrtc`, `cufftw`, `cusolverMg`, and `caffe2_nvrtc`.
- Verified `_internal\NewLight_Worker.exe` reports PyTorch `2.10.0`, CUDA `13.0`, cuDNN `92101`, and `torch.cuda.is_available() == True`.
- Verified `build_release\NewLight_Analysis\check_backends.bat` passes bundled Python, NeuroSeg3, CaImAn, and DeepCAD-RT checks.
- Verified `run_NewLight_Analysis.bat` launches the packaged app from both `build_release` and `build_release\NewLight_Analysis`.

### Two-Photon Channel Display And Export

- Updated two-photon folder conversion to keep Ch1 and Ch2 as separate temporary channel movies in addition to the analysis movie.
- The converter now writes temporary per-channel AVIs (`converted_ch1.avi`, `converted_ch2.avi` when Ch2 exists) and a pseudocolor preview AVI.
- GUI display now rebuilds RGB pseudocolor frames/projections from the current channel movies, so preprocessing operations such as smoothing, background subtraction, bleach correction, contrast enhancement, and built-in rigid motion preserve red/green display instead of falling back to grayscale.
- Preprocessing operations are applied to each converted channel movie; the analysis movie is recombined from the processed channels afterward.
- Undo restores the converted channel movies alongside the analysis movie.
- `Save Current Movie` now exports dual-channel two-photon sources as separate AVI files named from the selected base path, for example `result_ch1.avi` and `result_ch2.avi`, instead of saving the merged pseudocolor AVI.
- Added `analysis_core.pseudocolor_rgb(...)` for display and kept `pseudocolor_bgr(...)` for OpenCV AVI writing.
- Updated `tests\test_two_photon_converter.py` for RGB/BGR channel mapping and generated per-channel AVI/channel movie outputs.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_two_photon_converter tests.test_baseline`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py analysis_core.py`.
- Rebuilt the portable app with `cmd /c build_exe.bat /nopause`; output is `build_release\NewLight_Analysis\NewLight_Analysis.exe`.
- Verified bundled `check_backends.bat` still passes and bundled `analysis_core` exposes the new pseudocolor display helper.

### Source UI Background Visibility Fix

- Diagnosed why launching with `run_NewLight_Analysis.bat` appeared unchanged after adding `background.png`: the batch launcher was correctly running `launch.py` from source, but Tk/ttk frames, notebooks, label frames, and the Matplotlib preview canvas are opaque and covered the root-level background layer.
- Added `ui_background.BackgroundPane`, a reusable `tk.Frame` subclass that renders `background.png` directly inside large visible panes with centered cover-crop resizing and optional dark tinting for readability.
- Changed the left sidebar and right work area from opaque `ttk.Frame` containers to `BackgroundPane`, preserving the existing margins and control layout.
- Added an empty-preview background renderer so the large video display area also shows the selected background image before a movie is loaded; startup and resize now call `redraw(preserve_view=False)` when there is no movie image.
- Added regression checks in `tests\test_background_image.py` and `tests\test_gui_static.py` so future UI changes keep visible background panes and the empty preview background.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_background_image tests.test_gui_static`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py ui_background.py tests\test_background_image.py tests\test_gui_static.py`.

### Logo Starfield Quieting

- Reduced the animated logo starfield from 34 points to 24 points.
- Changed star radii from integer 1-2 px dots to smaller 0.45-0.65 px dots.
- Raised the bright-pulse threshold and slowed pulse speed so fewer points flash at once.
- Removed the temporary high-brightness radius growth and reduced rare sparkle cross-lines from 10 px spans to 4 px spans.
- Added `tests\test_gui_static.py` coverage to keep the logo starfield using small, quiet points.
- Verified `conda run -n caiman_latest python -B -m unittest tests.test_gui_static`.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py tests\test_gui_static.py`.

## 2026-07-21

### Motion Mode Controls And Built-in Rigid Reference Fix

- Confirmed from the installed CaImAn source that `piecewise` mode runs rigid
  template generation first and then piecewise-rigid local correction.
- Changed the CaImAn `Mode` parameter from an unrestricted text entry to a
  readonly `rigid / piecewise` combobox; the default is now `piecewise`.
- Reproduced the Built-in reference bug with a synthetic movie: when the first
  four reference frames were all offset by 4 px, they received zero shift and
  later stable frames were shifted toward the incorrect opening position.
- Confirmed there was no frame omission or original-frame splice. The root
  cause was that a raw mean of the first N frames defined the output coordinate
  system.
- Replaced the ambiguous `Template frames` control with `Reference mode`,
  zero-based `Reference start frame`, `Reference frame count`, and
  `Max rigid shift px`.
- Automatic mode now selects a low-motion window near the movie's dominant
  median position. Manual mode uses the requested start/count interval.
- Built-in correction now aligns the selected interval to a middle anchor,
  builds a median template, and then estimates a final shift for every frame,
  including the selected reference frames.
- Added Run Log diagnostics for selected interval, anchor, median absolute
  dy/dx, and maximum absolute dy/dx.
- Added `tests\test_rigid_motion.py` for unstable openings, displaced stable
  openings, manual interval behavior, and correction of frames inside the
  reference interval.
- Changed CaImAn output handling so its required worker TIFF files remain
  session-scoped: the input TIFF is deleted immediately, while the corrected
  result is retained as `CaImAn\caiman_preview.tif` until the application closes
  and is also loaded as the current software preview.
- CaImAn no longer reports a temporary path as a saved user result. The Run Log
  now tells the user to use `Save Current Movie` to keep the preview; Undo can
  restore the previous movie state.
- Filtered the harmless Conda OpenCL activation noise (`Access is denied`,
  missing `temp.txt`) from the application log. The environment's OpenCL vendor
  directory is read-only for the current user, but CaImAn completes normally.
- Preserved the display source across CaImAn completion. A frame view reloads
  the same frame from the corrected movie; a projection view recomputes the
  selected projection instead of unconditionally replacing a frame with Mean.
- The Run Log reports the session preview TIFF path so the user can inspect it
  directly. Permanent output still requires `Save Current Movie`.
- Added `tests\test_caiman_motion.py` to verify result loading, immediate input
  cleanup, and retention of the session preview TIFF.
- Exposed CaImAn `Max shift px`, `Patch stride px`, `Patch overlap px`, and
  `Max local deviation px` beside the existing mode selector. Defaults are now
  `piecewise / 12 / 48 / 24 / 5` for the current two-photon data scale.
- Forwarded all four numeric settings through `analysis_core.run_caiman_motion`
  to `workers\run_caiman.py` instead of relying on hidden worker defaults.
- Added worker diagnostics for the actual parameter values, rigid and local
  median/max absolute y/x shifts, and the fraction of estimates touching the
  configured displacement limit.
- Verified the real worker on a 30-frame synthetic shifted movie: it reported
  maximum rigid shift 7.6 px, maximum local shift 7.6 px, and zero limit hits
  with `max_shift=12` and `max_deviation=5`.

## 2026-07-22

### Complete Chinese Localization

- Localized the main window, parameter panel, dialogs, file pickers, status
  messages, Run Log text, validation errors, NeuroAlign help, analysis windows,
  and Matplotlib chart labels into Chinese.
- Preserved model and scientific names while adding functional descriptions:
  `CaImAn 运动矫正/去抖动`, `DeepCAD-RT 深度学习降噪`,
  `NeuroSeg3 自动 ROI 分割`, and `NeuroAlign 脑图谱配准`.
- Added `ui_text_zh.py` as the Chinese display catalog for model names,
  preprocess actions, translated choices, and ROI statistics headings.
- Replaced display-text routing with stable preprocess action IDs. Chinese
  combobox choices map back to the original `piecewise`, `rigid`, `auto`,
  `manual`, `odd`, and `even` backend values.
- Set the left sidebar to a stable 300 px width and the parameter panel to
  290 px. Sidebar action buttons share one centered style and the longest
  model/function name remains fully visible.
- Localized the Matplotlib navigation toolbar tooltips while preserving its
  callback names and localized ROI statistics headings without changing the
  exported dataframe schema.
- Added `tests\test_chinese_localization.py` and updated GUI static tests to
  verify Chinese labels, model-name conventions, internal action routing,
  choice mapping, and stable layout dimensions.
- Verified the complete test suite: 44 tests passed.
- Verified a real Tk window at 1412x862 requested size; the parameter panel
  rendered at 290 px and the preprocess page showed uniform, untruncated
  action buttons.
- The EXE was not rebuilt in this update. Source launch through
  `run_NewLight_Analysis.bat` uses the Chinese interface immediately.

## 2026-07-23

### Combobox Background Integration

- Styled all `ttk.Combobox` controls so their input field, arrow area, and
  dropdown list match the dark parent panel instead of using the Windows
  default white background.
- Kept readable dark-theme hover, selection, disabled-text, border, and arrow
  colors. Tk/ttk does not provide true per-pixel widget transparency, so panel
  color matching is the supported visual-transparency implementation.
- Added a GUI static regression test covering the combobox field and dropdown
  list background configuration.

### Fast Motion Correction

- Renamed the visible `内置刚性运动矫正` action to `快速运动矫正` while
  preserving its stable internal action ID.
- Left the existing two-pass rigid algorithm unchanged. `柔性强度 = 0`
  returns the rigid movie and shifts exactly, without entering local
  estimation.
- Added optional constrained local correction using overlapping patch phase
  correlation, median vector filtering, dense-field interpolation, spatial
  smoothing, and one linear image warp after rigid correction.
- Exposed `柔性强度 (0=关闭)`, `局部块尺寸 (px)`, and
  `最大局部形变 (px)` with defaults `0.0`, `96`, and `3.0`.
- Expanded the parameter description with the recommended `0.2-0.5` strength
  range, speed/stability tradeoffs, deformation-risk warning, and guidance to
  use CaImAn piecewise-rigid correction for stronger complex motion.
- Added local grid, dy/dx displacement, and limit-hit diagnostics to the Run
  Log. Residual template translation is retained because local deformation can
  bias the first-stage whole-frame estimate.
- Added numerical regression tests for rigid compatibility, synthetic local
  deformation improvement, clipping/finite output, and small-image fallback,
  plus GUI localization and routing tests.
- Benchmarked a 20-frame synthetic `195 x 410` movie at about 0.46 seconds in
  the current development environment with a `4 x 8` local grid.

### Responsive Single-Task Queue

- Added `task_queue.py`, which owns one FIFO background worker for the current
  dataset. Tk-only callbacks commit results after each worker exits, then the
  next queued task starts. This keeps window repainting, pan/zoom, parameter
  editing, and logs responsive while preserving movie-operation order.
- Migrated imports, two-photon conversion, stimulus loading, ROI/atlas work,
  preprocessing, motion correction, DeepCAD-RT, NeuroSeg3, NeuroAlign stages,
  dF/F and trace analysis, heatmap AVI, and export/save paths to the shared
  queue. Direct worker-thread creation is now centralized.
- Added a persistent `当前数据任务流` panel below Parameters. Pending items use
  white text, the active item has a green border, completed items use
  light-gray text, and the final completed item is outlined blue when idle.
  `取消当前任务` requests cooperative cancellation while retaining later tasks.
- Primary dataset loads reset visible history only after the new data is
  active; the load task and later queued work remain visible. Results from an
  older movie identity are ignored rather than overwriting a new import.
- Moved `试次平均` into the queue as one task. It derives missing stimulus
  triggers, baseline, dF/F traces, and trial averages off the Tk thread before
  opening its plot. This fixes the old asynchronous race where it could request
  trigger detection and immediately conclude that no triggers existed.
- Added `tests\test_task_queue.py` for FIFO ordering, main-thread completion
  ordering, cancellation, and history reset. Added static coverage that keeps
  trial averaging on the queue.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py task_queue.py`.
- Verified `conda run -n caiman_latest python -m pytest -q`: `52 passed`.
- The Conda/OpenCL `Access is denied` / missing `temp.txt` activation messages
  still appear in the development shell but have exit code 0 and do not affect
  queue tests or application behavior.

## 2026-07-24

### Projection-Aware ROI Interaction

- ROI interaction no longer forces the canvas to a mean image. Selecting
  `圆形 ROI`, `自由绘制 ROI`, or `点击删除 ROI` refreshes the canvas using the
  currently selected `视图` projection: `均值`, `最大值`, `标准差`, or
  `25% 分位`.
- The ROI tools wait for this refresh to finish before accepting a canvas
  click, preventing a newly drawn ROI from being placed on a stale image.
- Added static regression coverage that prevents ROI mode changes from
  assigning the view back to `mean`.
- Important environment detail: start commands with `conda run -n
  caiman_latest ...` (or activate that environment) rather than directly
  executing its `python.exe`. Direct execution omits `Library\\bin` from
  `PATH`, which makes NumPy's MKL backend terminate during import with Windows
  exception `0xC06D007F`.
- Updated the Chinese preprocess-label test for the new `显示调节` action.
- Verified with `conda run -n caiman_latest --no-capture-output python -m
  py_compile NewLight_Analysis.py analysis_core.py ui_text_zh.py task_queue.py`.
- Verified the full suite with the same activated environment: `56 passed`.

### Scrollable Parameter Panel

- Replaced the fixed, clipping `Parameters` content frame with a dedicated
  Canvas-backed vertical scroll area and visible right-side scrollbar.
- Kept `当前数据任务流` outside that scroll area, so it remains fixed below the
  editable parameters while long motion-correction configurations scroll.
- Added mouse-wheel support while the pointer is over the parameter area and
  reset the scroll position to the top whenever a parameter panel is opened or
  cleared.
- Kept numeric values as precise text inputs rather than replacing them with
  coarse numeric sliders; the new scrollbar exposes all fields and the
  `恢复默认` / `运行` / `清空` controls.
- Reduced parameter-label wrapping width to account for the visible scrollbar
  and avoid horizontal clipping.
- Added GUI static regression coverage for the independent parameter scrollbar
  and scroll-reset methods.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py task_queue.py`.
- Verified `conda run -n caiman_latest python -m pytest -q`: `53 passed`.

### Embedded Configuration Panels

- Extended the right-side `参数` panel into a reusable embedded form surface:
  text fields, readonly choices, checkboxes, file/folder path rows with a
  `浏览` button, grouped actions, colour swatches, expandable help text, and
  in-panel validation/progress feedback are now supported.
- System file/folder pickers remain native Windows dialogs only when the user
  explicitly selects `浏览` or a file/folder source action. Other configuration
  interaction no longer creates a separate `Toplevel` window.
- Moved open/add data source selection, channel pseudo-colour selection,
  built-in automatic ROI, NeuroSeg3, Atlas Reference Builder, the three-stage
  NeuroAlign workflow, and heatmap AVI settings into the parameter panel.
- NeuroAlign stage previews and heatmap frame previews now render in the main
  image area. Closing either workflow restores the prior movie frame or
  projection; accepting a final NeuroAlign result restores the movie before
  importing its ROI map.
- Added static regression coverage that prevents the migrated entry points
  from calling their legacy dialog classes and protects embedded path,
  checkbox, and action controls.
- Verified `conda run -n caiman_latest python -m py_compile NewLight_Analysis.py task_queue.py`.
- Verified `conda run -n caiman_latest python -m pytest -q`: `55 passed`.
## 2026-07-27

### Invalid Start Frames and Automatic Movie FPS

- Added `无效起始帧数` to the `实验协议` panel. The accepted range is
  `0 <= N < movie frame count`.
- DeepCAD-RT now sends only `movie[N:]` to the non-causal 3D denoising model,
  then restores `movie[:N]` pixel-for-pixel at the front of the result. This
  prevents later anatomical structure from leaking backward into acquisition
  startup/noise frames while preserving the original frame count and timeline.
- DeepCAD preview/save caches include `N`. Changing `N` invalidates the old
  cache and queues a fresh preview instead of silently reusing incompatible
  output.
- Baseline, mean/max/std/25th-percentile projections, ROI trace extraction,
  event averages, and analysis/export paths exclude the invalid prefix from
  baseline/projection statistics. An explicit baseline window starts at
  `max(baseline_start_frame, N)` and keeps its requested duration where frames
  remain.
- Movie FPS is written back to the protocol field on every primary import.
  AVI/MP4/MOV/MKV use the container FPS; two-photon folders use `Image frame
  rate`; TIFF uses ImageJ `fps`, ImageJ `finterval`, OME `TimeIncrement`, then
  a nearby `protocol*.txt`, in that order. TIFF without rate metadata falls
  back to `10 Hz` and still requires user confirmation.
- Added regression coverage in `tests/test_baseline.py`,
  `tests/test_deepcadrt_short_movie.py`, `tests/test_movie_fps.py`, and
  `tests/test_gui_static.py`.
- Verified `conda run -n caiman_latest --no-capture-output python -m pytest -q`:
  `70 passed`. No EXE was rebuilt and no sample data was removed or moved.

### Dual ROI Engines: CaImAn and Authorized NeuSuite

- Replaced the visible `内置自动 ROI` and generic COCO `NeuroSeg3 自动 ROI 分割`
  actions with `CaImAn 识别分割` and `快速 ROI 分割`. Both use the embedded
  right-side parameter panel and the single FIFO task controller.
- Added `roi_engines.py`, a versioned NPZ contract that validates image shape,
  names, independent boolean instances, JSON metadata, and aligned numeric
  arrays without importing either model backend. Empty instances are rejected
  on load; overlapping irregular instances remain independent.
- Added `workers/run_caiman_roi.py`. It sets
  `MKL_THREADING_LAYER=SEQUENTIAL` and `KERAS_BACKEND=torch` before scientific
  imports, excludes invalid start frames, runs patch CNMF/CNMF-E from a CaImAn
  memory map, evaluates SNR/spatial-correlation/CNN quality, thresholds each
  spatial component with `threshold_spatial_components(maxthr=...)`, restores
  footprints in Fortran order, and exports masks, traces, scores, and summary.
- Added `workers/run_neusuite_roi.py`. It imports the authorized custom runtime
  through `method.ultralytics`, aliases checkpoint paths from `ultralytics` to
  that package, reads `results[0].masks.data` per instance, restores each mask
  with nearest-neighbor interpolation, and filters by restored pixel area.
- Added the project-local CPU CaImAn environment definition and setup script.
  `.conda_envs/newlight_caiman` passed direct NumPy/Torch/Keras/CaImAn imports;
  controlled CNN resources are in `CaImAn_Resources/model`.
- Added `setup_neusuite_runtime.bat` and an offline pure-source fallback for
  `einops`, `efficientnet_pytorch`, and `dill`. The fast worker uses the
  CUDA-enabled `neuroseg3` environment while dependency fallback lives in
  `NeuSuite_RuntimeDeps`; it does not load NeuSuite's incompatible Python 3.10
  `.pyc` files.
- Real retained-sample validation used `eye/data/2/A01/result.avi` read-only.
  Fast ROI returned 38 independent `540x512` masks with areas 53-599 px^2 and
  confidence 0.264-0.716. CaImAn on a 120-frame central crop, excluding five
  startup frames, returned 64 `192x192` masks and aligned `64x115` traces plus
  SNR, spatial-correlation, and CNN arrays.
- Updated `NewLight_Analysis.spec` to package the authorized NeuSuite model and
  custom runtime, `NeuSuite_RuntimeDeps`, and CaImAn CNN resources, and to stop
  packaging the generic NeuroSeg3 COCO assets. No EXE was built in this update.
- Full pytest passes with `102 passed`; Python compilation and a Tk app
  construction smoke test pass. The known Conda/OpenCL `temp.txt` activation
  noise remains harmless. No validation sample was deleted, moved, or changed.

## 2026-07-28

### Unified ROI Colors and Embedded ROI List

- Added a stable index-based ROI palette in `analysis_core.py`. ROI colors no
  longer depend on the total ROI count, so adding a later ROI does not recolor
  the existing ones.
- Applied the same color source to ROI image outlines and labels, exported
  dF/F curves, exported trial-average curves, the interactive dF/F window, and
  the interactive trial-average window. Stimulus-aligned single-ROI figures
  intentionally retain gray trials, a black mean, and a red dashed stimulus
  marker as previously specified.
- Added `显示 ROI 列表` to the ROI drawing toolbar. It opens an embedded table
  in the right-side parameter panel with a color swatch, ROI name, and mask
  area in pixels; no additional popup window is created.
- The visible ROI table refreshes immediately after ROI import/replacement,
  drawing, deletion, or clearing. An empty state is displayed when there are
  no ROI masks.
- Added `tests/test_roi_colors.py` and GUI static coverage for the shared
  palette, trace colors, embedded table, toolbar action, and mutation refresh.
- A Tk smoke test confirmed that a visible two-row ROI list refreshes to one
  row after deleting the last ROI. Full source validation passes with `111
  passed`. No EXE was rebuilt and no sample data was changed.

### Adaptive ROI Guidance Design and Plan

- Confirmed the design for iterative user-guided ROI fitting shared by
  `快速 ROI 分割` and `CaImAn 识别分割`. The feature is calibration over cached
  candidates, not model-weight training.
- Current ROI masks are protected examples. The planned boundary refinement is
  local and free-form; examples cannot disappear, merge, split, or jump to
  another structure. Protected examples that fail the active quality preset
  remain in output with a trailing `*` quality marker.
- The plan combines quality presets, NeuSuite learned confidence, CaImAn SNR /
  spatial correlation / CNN quality, fixed low-compute convolution responses,
  shape, local contrast, and temporal features. Manual examples receive more
  fitting weight than loaded or model-generated examples.
- Fast ROI area autofill is specified as `0.9 x smallest` and `1.1 x largest`
  for two or more examples. With one example, only the maximum changes and the
  existing minimum is retained.
- Candidate banks are session-local and reusable after the user adds missed
  ROIs. Movie/preprocessing/model-generation changes invalidate them; ROI-only
  changes trigger a cheap refit. ROI revisions prevent stale background tasks
  from overwriting newly drawn examples.
- Added the reviewed design at
  `docs/superpowers/specs/2026-07-28-adaptive-roi-guidance-design.md` and a
  seven-task TDD plan at
  `docs/superpowers/plans/2026-07-28-adaptive-roi-guidance.md`.
- This entry records planning only. Production code and tests have not yet been
  changed for adaptive fitting; the source baseline remains `111 passed`.

### Adaptive ROI Guidance Implementation

- Implemented user-guided calibration for both `快速 ROI 分割` and
  `CaImAn 识别分割`. This selects/refines cached candidates and never updates
  NeuSuite, CaImAn, or CNN model weights.
- Added `高召回 / 均衡 / 高精度 / 自定义` presets. Fixed preset values are
  Fast confidence `0.10 / 0.25 / 0.40`; CaImAn SNR `1.5 / 2.0 / 2.5`; spatial
  correlation `0.70 / 0.80 / 0.90`; CNN score `0.70 / 0.90 / 0.99`; and robust
  similarity limits `3.0 / 2.3 / 1.7`.
- Fast area autofill preserves both values with no ROI, changes only maximum
  with one ROI, and uses `round(0.9 * smallest)` / `round(1.1 * largest)` with
  multiple ROIs. CaImAn uses the median equivalent diameter of current masks.
- Existing ROIs are protected and refined locally within `2-12 px`. They are
  never removed, merged, split, or moved to another cell. Weak protected masks
  remain with exactly one trailing `*` and aligned provenance metadata.
- Added weighted median/MAD fitting over shape, contrast, fixed Gaussian/Sobel/
  LoG responses, temporal activity, NeuSuite confidence, and CaImAn quality.
- Added permissive worker modes. Fast generates candidates down to confidence
  `0.05`; CaImAn exports every non-empty component with aligned traces, SNR,
  spatial correlation, CNN score, component index, and preset-accepted flag.
- Fast and CaImAn candidate banks are separate and session-local. Signatures
  include movie generation, shape, invalid frames, relevant projection/window,
  model identity, and generation settings. ROI/preset-only changes reuse banks;
  movie/preprocessing/model-generation changes invalidate them. Movie and ROI
  revision checks prevent stale background output from overwriting user edits.
- Tk smoke ran two Fast adaptive fits around a manual ROI update; the worker
  ran once, the second fit reused its bank, metadata stayed aligned, and no
  duplicate `**` name was produced.
- Protected sample `eye/data/2/A01/result.avi` stayed read-only and unchanged
  (`800 x 540 x 512`, `10 Hz`). The final read-only smoke used an
  `80 x 256 x 256` Fast crop and returned 9 candidates; two adaptive passes
  returned the same result from that bank. A `50 x 128 x 128` CaImAn crop
  returned 35 candidates with aligned traces, SNR, spatial correlation, CNN,
  component-index, and preset-accepted arrays. SHA-256 remained
  `48106b31ba131d1c7dcb80bb1e745349844e7b936150100008df4d423917fad5`.
- Real Fast inference exposed missing `py-cpuinfo`. Added version `9.0.0` to
  runtime requirements, offline copy, and setup verification. CaImAn now maps
  empty optional quality output to aligned NaN values while still rejecting
  non-empty misaligned arrays.
- Review hardening added normalized-centroid candidate matching so shifted
  masks from the same cell cannot be appended twice. Matched model masks now
  aid protected-boundary refinement and active-preset quality marking.
- Low-quality status is recomputed on every adaptive pass, so a successful or
  more permissive rerun can remove an obsolete `*`. Stable `base_name` values
  now survive ordinary add/delete operations.
- Automatic full-frame ROI creation now uses `set_rois()` and increments
  `roi_revision`. Candidate-mode artifacts must include every required aligned
  quality array; missing arrays fail closed instead of receiving ideal scores.
- Candidate cache identities now include NeuSuite weights, runtime source and
  supplemental dependencies, plus the CaImAn environment metadata and CNN
  resources.
- Model-generated protected ROIs that are absent from the current permissive
  bank remain present but are marked as not reproduced. CaImAn runtime identity
  now follows the same local-prefix or named-environment fallback used by its
  worker wrapper.
- Final verification: `169 passed`; focused adaptive verification is
  `100 passed`; compilation, Tk state smoke, retained-sample smoke, and
  `git diff --check` passed. No EXE was built and no validation sample was
  moved, deleted, or overwritten.

### ROI List Selection Highlight

- Connected the embedded ROI list to the main image overlay. Selecting a row
  immediately keeps that ROI boundary in its assigned color at `3 px`
  thickness until another ROI is selected.
- The selected ROI number is also enlarged and bolded. Other ROI outlines keep
  their existing stable colors and `1 px` thickness.
- Closing/replacing the ROI list or changing the ROI collection clears the
  highlight, preventing stale indices.
- Added overlay rendering and GUI binding regressions plus a real Tk selection
  smoke test. Final verification: `171 passed`; focused tests `41 passed`;
  compilation and `git diff --check` passed. No EXE was built.

### Independent Invalid-Edge Crop

- Added `自动裁剪无效边缘` as an independent preprocessing action. It is not
  embedded in either Fast Motion Correction or CaImAn motion correction.
- The estimator samples at most 96 frames and detects only contiguous outer
  bands that are stably duplicated or spatially empty. Low-information movies
  fail conservatively to the full frame, and the result keeps at least a
  `16 x 16` region.
- The fitted rectangle is drawn over the main preview with outside shading,
  four edge handles and four corner handles. Users can drag the rectangle,
  edges, or corners, then refit, confirm, or cancel from the embedded parameter
  panel without opening a dialog.
- Confirmation runs through the global FIFO queue and crops the current
  temporary movie plus every loaded channel with identical exclusive bounds.
  The imported source path/file is never written. Permanent output still
  requires the existing Save Current Movie action.
- Existing ROI masks are cropped with the same bounds; masks that become empty
  are removed while names and metadata stay aligned. This crop operation stores
  ROI snapshots in its undo entry, so Undo restores movie, channels, colors,
  ROI masks, names, and metadata together.
- Added nine pure-core crop/estimation tests plus independent-entry, embedded
  interaction, FIFO/state-alignment, cancellation, undo, and localization
  regressions. A real Tk smoke fitted `(4, 3, 67, 62)`, dragged one edge and the
  full rectangle, cropped a two-channel movie and ROIs, verified the source
  array unchanged, then restored all spatial state with Undo.
- Review hardening requires every automatic trim depth to be supported by at
  least 95% of sampled frames, reads the active movie
  when a queued fit actually starts, preserves confirmation locking across
  panel changes, and reports missing input only in the embedded panel. The real
  Tk drag/crop/undo workflow is now an automated behavioral regression.
- Final verification: `188 passed`; focused crop/GUI/localization tests `63 passed`; key
  source compilation, Tk smoke, and `git diff --check` passed. Tests used
  `.conda_envs/newlight_caiman/python.exe` because the named `caiman_latest`
  environment currently crashes while importing NumPy native libraries. No
  EXE was built and no validation sample was read, moved, deleted, or written.

### dF/F Peak Marker Window

- Extended the existing `峰值检测` analysis from a text-only count message to
  a dedicated `dF/F 峰值检测` graph window.
- The FIFO analysis operation now retains every exact index returned by
  `core.detect_trace_peaks()` together with the processed dF/F traces, ROI
  names, and movie sampling rate. The plotted marker count therefore matches
  the existing `Peak_Count` algorithm exactly; no detection threshold changed.
- The graph shows one ROI at a time through a readonly ROI selector, avoiding
  unreadable vertical offsets when many ROIs have different amplitudes. The
  selector and plot title display that ROI's peak count, while the trace keeps
  the same stable color as its ROI overlay.
- Each detected peak is marked at the exact
  `(peak_time, dF/F[peak])` coordinate with a high-contrast circular point.
  Non-finite or non-positive movie frame rates are rejected before detection
  or plotting instead of producing invalid time coordinates.
- Added the translated Matplotlib toolbar so users can pan, zoom, reset, and
  save the peak graph. The old text-only message box was removed; a compact
  per-ROI count summary remains in the run log.
- Hardened the shared FIFO analysis wrapper while adding this window. Movie,
  ROI, protocol, trigger, and trace-processing snapshots are now captured by a
  main-thread `on_start` hook when the operation actually reaches the front of
  the queue. Completion rejects results if the movie identity, ROI revision,
  or protocol/trace signature changed, preventing old traces from being
  written into newer data. ROI-dependent exports declare that dependency even
  when they do not extract traces.
- A queued trace task that reaches a new movie without ROI now creates the
  formal `Global_ROI` through the normal ROI mutation path before snapshotting;
  it no longer writes a local-only global trace into otherwise empty ROI state.
- Headless analysis exports now construct `Figure` objects with
  `FigureCanvasAgg` directly. Importing the Tk GUI can no longer make background
  PNG/chart exports accidentally create a Tk window through Matplotlib's global
  backend.
- Configured portable Chinese font fallbacks for Matplotlib (`Microsoft YaHei`,
  `SimHei`, `Arial Unicode MS`, then `DejaVu Sans`) so the new graph title and
  axes do not render as missing glyphs.
- Added operation/plot and FIFO snapshot regressions. A real Tk window smoke
  selected ROI-A then ROI-B, preserving their exact `3 / 2` peak indices and
  reporting zero missing-glyph warnings. Final verification: `199 passed, 1
  skipped`; source compilation and `git diff --check` passed. The skipped test
  is the pre-existing full-app auto-crop Tk smoke: this Conda prefix
  intermittently reports a different Tcl/Tk support file as unreadable even
  though each reported file exists and is readable. The dedicated peak-window
  Tk smoke passed in the same environment. No EXE was built and no validation
  sample was used.

## 2026-07-31

### Default Maximized Main Window

- The main window now keeps `1440x920` as its initial fallback geometry and
  schedules `_maximize_main_window()` with `after_idle` so Tk completes its
  first layout before requesting the Windows `zoomed` state.
- Hidden test roots remain withdrawn instead of being forced visible. Platforms
  that reject `state("zoomed")` receive a guarded `attributes("-zoomed", True)`
  fallback.
- Added static and behavioral regression coverage. A real Tk launch reported
  `state=zoomed` with an actual `2194x1163` window. No sample data, models, or
  EXE output were changed.

### Persistent Reusable Processing Workflows

- Added `workflow_core.py`, defining the UTF-8 declarative
  `.nlworkflow.json` format (`NewLight Workflow`, version `1`) and strict
  validation for application marker, non-empty ordered steps, supported
  function IDs, parameter objects, and JSON-compatible values. Chinese labels,
  duplicate actions, and exact ordering survive save/load round trips.
- Extended `AppTask` and `TaskController.enqueue_task()` with copied
  `workflow_step`, `workflow_run_id`, and `workflow_is_last` metadata without
  changing the existing single-worker FIFO behavior.
- Added workflow descriptors to nine movie-processing actions: CaImAn motion,
  fast motion correction, image line-shift correction, Gaussian smoothing,
  median filtering, background subtraction, bleach correction, contrast
  enhancement, and vessel-artifact removal. Manual use and replay share the
  same production methods and parameter normalization paths.
- Added `load_roi` as a reusable workflow action. Manual NPZ, Atlas JSON, and
  atlas-image loading now enters the FIFO with a descriptor containing the
  normalized ROI file path and format; Atlas JSON/images also retain the
  submitted `min_area`. Replay uses the stored values without reopening a file
  or parameter dialog, validates NPZ mask shape against the current movie, and
  stops later same-run steps if the file is missing or incompatible.
- Added `保存当前工作流`. It collects supported completed/running/queued entries
  from the current dataset task history, preserves duplicates and order, skips
  failed/cancelled/unsupported or descriptor-less entries, and reports saved
  and skipped counts. It stores no movie input/output paths, movie data, ROI
  masks, or executable code; `load_roi` stores only its external file reference.
- Added `执行工作流`. It validates the entire file before submission, applies it
  to the currently loaded dataset, and preserves the descriptor on replayed
  tasks so they can be saved again. All steps use one workflow run ID.
- Added stop-on-failure/cancellation behavior. A failed or user-cancelled step
  prevents later same-run workers from touching data, while unrelated manual
  tasks continue through the FIFO. Only the final successful step marks a run
  completed.
- Increased the current-data task canvas from `185` to `250 px` and placed two
  equal-width workflow controls below it. Real Tk checks at `1440x920` and
  `1100x760` confirmed the canvas and both buttons remain visible and the file
  dialog cancel paths are harmless.
- Version 1 intentionally excludes movie imports/channel additions,
  saves/exports, manual ROI tools,
  interactive auto-crop, display-only controls, DeepCAD-RT cache preview, ROI
  segmentation, peak detection, and analysis outputs. Their interaction/path
  or non-chain semantics require separate replay contracts before inclusion.
- Added focused schema, metadata, capture, filtering, replay, invalid-file,
  FIFO failure/cancellation, completion, and UI placement regressions. Future
  user manuals must document the JSON extension, supported/excluded actions,
  current-data execution, preserved order/duplicates, no embedded paths, stop
  behavior, task statuses, and the need to save the processed movie separately.
- Final verification passed in separate clean processes: `235 passed` with
  `tests/test_peak_detection_plot.py` excluded, followed by `11 passed` in the
  peak/Tk module (`246 passed` total). The touched Python files compiled,
  `git diff --check` passed, and real Tk smoke passed at `1440x920` and
  `1100x760`. The portable EXE was not rebuilt for this source feature.

### Continuous ROI Numbering After Deletion

- Added deletion-specific sequence renumbering for system-generated ROI names.
  Deleting an earlier ROI now decrements the numeric suffix of following names
  in the same sequence, for example `AtlasROI1, AtlasROI2, AtlasROI3` becomes
  `AtlasROI1, AtlasROI2` after deleting the former first item.
- Supported generated prefixes are `ROI`, `AtlasROI`, `Fast_ROI`,
  `CaImAn_ROI`, and `NS3_ROI`. Renumbering is deliberately limited to the
  deleted prefix and deletion path; arbitrary loaded/custom region names remain
  unchanged, and ordinary name synchronization still preserves imported names.
- The update changes metadata `base_name` before `sync_roi_names()`, preserving
  low-quality flags and their displayed `*` marker while keeping masks, names,
  metadata, colors, and ROI list rows aligned.
- Added behavioral regression tests for deleting the first generated ROI,
  deleting a middle generated ROI, preserving low-quality metadata, and
  protecting custom names.
- Verification passed: `77` focused ROI/UI tests, the complete suite split into
  `203` non-peak tests plus `11` peak/Tk tests (`214` total), source
  compilation, and `git diff --check`. A real Tk Treeview smoke deleted
  `AtlasROI1` from four entries and read back the visible sequence
  `AtlasROI1, AtlasROI2, AtlasROI3`. No EXE was rebuilt.

## 2026-07-30

### ROI List Clear Action and Parameter Panel Cleanup

- Removed the generic `清空` footer from embedded parameter/property panels.
  It previously called `clear_parameter_panel()` and only replaced the panel
  contents with a placeholder, so its label incorrectly suggested that it
  cleared the feature's data. Panels with an explicit `cancel_command` still
  show `取消` where cancellation has real workflow meaning.
- Added a dedicated `清空全部 ROI` action to `show_roi_list()`. It calls the
  existing `clear_rois()` mutation path, clearing masks, names, quality
  metadata, extracted traces, and incrementing `roi_revision`; the visible ROI
  list then refreshes to its empty state.
- Added regression coverage for both UI responsibilities. A real Tk click
  smoke verified two ROI records were removed together with metadata/traces,
  revision changed once, the empty ROI list stayed visible, and an ordinary
  property panel contained no generic clear button.
- Final verification: the non-peak suite passed `200` tests and the peak/Tk
  module passed `11` tests in its own process (`211` total); source compilation
  and `git diff --check` passed. One combined-process run reached the known
  local Conda Tcl/Tk second-interpreter issue (`tcl_findLibrary` / transient
  `tk.tcl` read failure) before entering the peak test. The affected test passed
  independently, and the complete application UI click smoke passed. No EXE
  was rebuilt for this source-only UI change.

## 2026-07-29

### Portable EXE Rebuild After Peak ROI Navigation

- Reviewed `build_exe.bat` and `NewLight_Analysis.spec` after adding synchronized
  peak-ROI navigation. No new PyInstaller hidden import was needed because the
  existing TkAgg backend collection covers the toolbar and mouse-wheel event
  changes, while `roi_engines.py` and `task_queue.py` are reached through the
  normal import graph.
- Hardened `build_exe.bat` before it deletes the previous release: it now checks
  for the NeuSuite model, bundled NeuSuite runtime dependencies, CaImAn
  resources, and the complete CaImAn/ROI packaging dependency set. Updated the
  completion text to describe NeuSuite instead of the removed NeuroSeg3 bundle.
- Ran `build_exe.bat /nopause` with the `caiman_latest` Python 3.11.15 and
  PyInstaller 6.20.0. PyInstaller, COLLECT, and the frozen OpenCV loader patch
  completed successfully. The portable release is
  `dist/NewLight_Analysis/NewLight_Analysis.exe`.
- Release verification found 13,596 files totaling 4,360,781,440 bytes. It
  includes `NewLight_Worker.exe`, the DeepCAD-RT `.pth`, NeuSuite `.pt`,
  NeuSuite runtime dependencies, CaImAn resources, NeuroAlign, DeepCAD-RT
  source, and patched OpenCV configs. The frozen worker imported all core
  dependencies, the frozen peak Tk navigation smoke passed, and the packaged
  GUI remained alive for a 20-second startup smoke before controlled shutdown.
- PyInstaller reported optional warnings for TensorBoard, Intel/MS MPI, CuPy,
  and unused compatibility imports. None are used by the verified NewLight
  paths; the frozen core import and startup checks passed. No installer was
  generated in this run. Validation samples were untouched.

### Configurable Peak Percentile and ROI Peak Navigation

- Changed the `峰值检测` action to open the embedded right-side parameter
  panel before queueing analysis. The panel exposes `最低峰值分位数 (%)`,
  defaults to `25`, validates the inclusive range `0-100`, and remembers the
  last successfully submitted value in `NewLight_user_settings.json`.
- `analysis_core.detect_trace_peaks()` now computes a per-ROI minimum height
  `Q_p = percentile(dF/F, p)`. A detected point must satisfy both
  `dF/F_peak >= Q_p` and the existing standard-deviation-based prominence and
  0.5-second minimum-distance rules. Raising `p` removes more low peaks;
  lowering it keeps more small peaks.
- The selected percentile is carried with the queued result, shown in the peak
  window title, and included in the run log. Each ROI still uses the exact peak
  indices returned by the core detector.
- The same saved percentile is used by the interactive ROI statistics table,
  ROI statistics export, and complete analysis export, so `Peak_Count` matches
  the markers shown by the peak window. The core API keeps `None` as its
  compatibility default, preserving the former prominence/distance-only
  behavior for callers that do not opt into a percentile.
- ROI-statistics and complete-export tasks declare
  `depends_on_peak_settings=True`. The FIFO `on_start` hook captures the latest
  saved percentile when each task actually begins, carries it through the
  operation context, and includes it in the completion signature. A later
  setting change rejects the stale result instead of applying an old count.
- Added `PeakPlotToolbar` for the peak graph. Back and Forward now select the
  previous and next ROI instead of acting as unused Matplotlib view-history
  controls. Scrolling up/down over the peak canvas performs the same previous/
  next selection; toolbar buttons, mouse wheel, and the ROI combobox stay in
  sync and wrap between the first and last ROI. The main viewer toolbar and
  its scroll behavior are unchanged.
- Removed the peak selector's temporary local `StringVar`. Its Tcl variable
  was deleted when the window factory returned, which could clear the initial
  selection even though `current(0)` had been called. The readonly combobox now
  owns its displayed value and reliably opens on the first ROI.
- Regression coverage verifies the embedded pre-run panel, percentile
  filtering and validation, persistence, legacy core behavior, ROI-statistics
  consistency, exact result propagation, toolbar callbacks, wheel direction,
  and first/last ROI wrapping. A real Tk workflow changed the value from `25`
  to `75`, ran the FIFO task, and opened
  `dF/F 峰值检测 - 最低分位 75%`.
- Final verification after ROI navigation: `209 passed`; focused peak tests
  passed five consecutive runs, Python compilation passed, and
  `git diff --check` reported no whitespace errors. No EXE was built and no
  validation sample was used.
## 2026-08-03 - Animated first-run initialization window

- Optimized `neural_starlight.gif` from 3072 x 2048, 50 frames, about 95.8 MB into `neural_starlight_startup.gif` at 720 x 480, 25 frames, five seconds, about 3.67 MB. Kept the original development asset unchanged.
- Produced and user-approved `docs/previews/initialization-splash.html`; final design uses centered product identity and a bottom three-column row with version, live status, and a 44 x 44 sequential eight-dot bubble loader.
- Added `initialization_splash.py` with Pillow GIF decoding, Tk frame animation, bubble animation, thread-safe progress updates, screen centering, resource fallback, and idempotent cleanup.
- Added progress and dialog-visibility callbacks to `machine_setup.py` for backend verification, boot-state read, display-adapter detection, CUDA verification, driver installation, and completion.
- Integrated the splash into frozen first-run startup in `launch.py`. Source launches and completed machine setup states bypass it. A dedicated `SplashUnavailableError` permits a no-splash fallback without rerunning failed setup work.
- Added optimized GIF collection to `NewLight_Analysis.spec`; packaging tests explicitly reject collection of the original large GIF.
- Verification at this checkpoint: focused setup/splash/packaging suite `30 passed`; real Tk delayed-operation smoke completed in about 1.14 seconds; no real GPU detection, driver installation, ProgramData state mutation, or reboot was performed.
- Final regression: non-peak suite `265 passed, 1 skipped`; isolated peak/Tk suite `11 passed`; Python compilation and `git diff --check` passed. The optimized GIF was verified as 720 x 480, 25 frames, 5000 ms, infinite loop.
- Rebuilt the portable release successfully. `dist/NewLight_Analysis/NewLight_Analysis.exe` was produced at 2026-08-03 15:42:34 with size 80,992,523 bytes. Independent frozen backend verification returned exit code 0; the release contains the 3,850,873-byte optimized GIF, does not contain the original GIF, and contains zero legacy setup/source-launch BAT files.
## 2026-08-03 - Preserve DeepCAD-RT through channel coloring

- Reproduced the reported behavior from source inspection: channel pseudocolor preview returned raw channel RGB before the DeepCAD cache branch, and pseudocolor save returned before all DeepCAD save branches.
- Confirmed that ordinary preprocessing already updates each `converted_channel_movie`; the structural bypass was specific to cache-based DeepCAD rendering/saving rather than a general pseudocolor failure.
- Added `analysis_core.blend_channel_movies()` with strict channel-count and shape validation.
- Added `deepcad_denoised_channels` and changed DeepCAD preview generation to process each available grayscale channel independently. The combined denoised analysis movie is derived from those outputs.
- Changed pseudocolor frame and projection rendering to blend raw and corresponding denoised channel data before RGB composition. Cache keys now include denoised channel identities and weight.
- Extended pseudocolor AVI/TIFF writers with optional per-frame DeepCAD overlays, avoiding a full resident blended movie.
- Updated pseudocolor save and separate grayscale channel save routing so DeepCAD is applied before output mapping. Saving before preview cache completion now runs the same per-channel model path and fills the cache afterward.
- Focused verification reached `78 passed` before full-suite validation. A direct real-model smoke attempt was terminated by the terminal host timeout and produced no result; it is not counted as successful evidence.
- Final source regression after the routing fix: non-peak suite `272 passed, 1 skipped`; isolated peak/Tk suite `11 passed`; Python compilation and `git diff --check` passed. `example/twophone.avi` remained unchanged at SHA-256 `3FDA062903E7F1AD8FF79F26857CC6F3C73C23D3F76094FDAB6622710AAD27BA`.
- Rebuilt the portable release after the fix. `dist/NewLight_Analysis/NewLight_Analysis.exe` was produced at 2026-08-03 16:43:05 with size 80,997,193 bytes. Independent frozen backend verification returned exit code 0; NeuSuite, CaImAn, and DeepCAD-RT loaded, the optimized startup GIF remained bundled, and the release root contained zero legacy BAT files.

## 2026-08-03 - CaImAn multi-scale cell-size ROI segmentation

- Replaced the previous single-diameter default with `范围自适应（推荐）`: minimum, geometric-middle, and maximum representative cell diameters are processed as independent CaImAn candidates. `快速单尺度` preserves the former single-diameter run for compatibility and rapid tests.
- Added `从当前 ROI 填入直径范围`. It estimates equivalent diameters from hand-drawn ROI masks, applies small margins when both small and large examples exist, and changes only the maximum when a user supplies one example.
- Added `roi_adaptation.caiman_multiscale_diameters()` to skip scales with identical effective `gSig`. Added a pure multiscale fusion routine that only merges genuine spatial duplicates, retains the higher CaImAn quality candidate, and keeps all mask-aligned arrays plus scale provenance.
- Added `analysis_core.merge_caiman_multiscale_roi_results()`, which writes a combined NPZ/JSON artifact with effective scales, per-ROI `scale_diameter`/`scale_gsig`, source artifact paths, and cross-scale duplicate count.
- Integrated multiscale execution into both ordinary and adaptive CaImAn paths. Runs remain sequential within the existing single FIFO task worker; cancellation is checked between scales. The GUI reports effective scale count at queue time and reports scales plus removed duplicates at completion.
- Added focused regression cases for range inference, `gSig` deduplication, quality-aware duplicate replacement, preservation of adjacent correlated cells, merged artifact provenance, and GUI exposure. Verification: `55 passed` for ROI adaptation/backend wrapper tests and `44 passed` for GUI static tests. Python compilation and `git diff --check` also passed. The persistent OpenCL `temp.txt` message originates from the local CaImAn Conda environment cleanup after successful execution; it is not a test failure.

### Follow-up: strange default result on twophone sample

- Inspected the user's still-live session artifacts instead of tuning from the screenshot alone. The three default scales returned `24/7/8` candidates at `8/12/18 px`; the merged output contained 36 ROIs after only three duplicate removals.
- Confirmed the apparent corner-like shapes were real, contiguous CaImAn masks rather than a contour-rendering defect. The 24 masks from the `8 px` scale had areas `24-75 px^2`, SNR `0.52-1.13`, and mostly near-zero spatial correlation, while CNN scores were almost all `0.9-1.0`.
- Traced this to CaImAn's metric-union selection and the application's multiscale union: CNN-only small-scale passes were considered accepted and ranked highly, even though they had no temporal or spatial support.
- Changed the derived default range from `0.67x-1.5x` to `1.0x-2.0x` the legacy diameter (`12-24 px` for the normal `12 px` default), including one-time recognition and migration of the previously generated `8-18 px` pair.
- Added multiscale non-CNN evidence gating for direct runs. A component now needs configured SNR, configured spatial correlation, or reproduction at another scale. Adaptive candidate mode remains unfiltered until its established adaptive quality-selection stage; fast single-scale compatibility remains unchanged.
- Replayed fusion against the exact existing artifacts: 27 CNN-only candidates were rejected, three duplicates were merged, and the result fell from 36 to 9 ROIs with retained areas `105-469 px^2`; no `8 px` component survived. Focused regression passed `102` tests.

### Follow-up: CaImAn run button did nothing

- Reproduced the click path with a direct GUI handler test. `_run_caiman_roi_from_panel()` raised `NameError: default_min is not defined` before protocol application, settings persistence, or task queue submission.
- Moved legacy/default-range calculation into `_caiman_diameter_defaults(saved)` and reused it during both panel creation and execution. The regression test now proves a valid range-mode submission calls `enqueue_task()` once.
- Added a parameter-action exception boundary so unexpected callback failures are visible in the right-side feedback and run log with traceback instead of being silently swallowed by Tk.
- Focused regression passed `125` tests after updating the refactored static contract.

### Follow-up: adaptive fit failed with `NoneType.masks`

- Traced the reported background exception to `_enqueue_adaptive_roi()`. A misplaced `else` attached the CaImAn generation block to `if not reused`; a normal first run (`reused=False`) therefore left `bank=None` and immediately failed in `adapt_candidate_bank()`.
- Restored the intended nested engine branch and moved `_candidate_bank_from_result()` to the shared cache-miss path after either backend completes.
- Added a functional cache-miss regression that executes the actual queued worker closure and verifies backend invocation, candidate-bank construction, and adaptive selection.
- Focused regression passed `126` tests across workflow GUI behavior, GUI static contracts, ROI adaptation, and backend wrappers.

## 2026-08-03 - NeuroAlign uses the current processed video stream

- Traced the screenshot error to `_collect_neuroalign_panel_values()`, which called `float()` on the valid comma-separated `tps_smooth_candidates` value `12,8,5,3,1`.
- Added typed NeuroAlign configuration parsing. Integer controls remain integers, scalar controls become floats, and TPS smoothness candidates remain a validated normalized comma-separated list.
- Removed the registration-video selector and legacy saved video value from the active right-side NeuroAlign panel. Registration input is now always the current in-memory analysis movie rather than `state.source_path`.
- Added a session-temporary, streaming AVI snapshot writer. It avoids allocating a full second rendered movie, preserves one intensity mapping across frames, prefers lossless FFV1, and falls back to MJPG where required by OpenCV.
- Bound the three-stage wizard to one movie object/generation and added stale-result rejection so stages cannot silently mix preprocessed and original movies.
- Added seven focused tests for parser behavior, panel fields, settings persistence, snapshot location/identity, worker backend routing, generation invalidation, and decoded AVI dimensions/content.
- Verification: NeuroAlign plus GUI static suite `51 passed`; workflow GUI suite `24 passed`; Python compilation and `git diff --check` passed before the documentation update. No EXE was built and no sample data was modified.

## 2026-08-04 - NeuroAlign central contour remained unmatched

- Rechecked the user's latest outer preview and the actual `example` run artifacts. The subject mask had two bilateral connected components, but the worker still called `largest_contour_from_mask()`, so the affine fit received only one hemisphere while the Atlas outer polygon represented both.
- Added `bilateral_outer_contour()` in `neuroalign_step_worker.py`. It joins the selected left/right components only at their natural top and bottom overlap rows, preserving the longitudinal fissure for the midline detector and leaving `subject_mask.npy` untouched.
- Offline replay on the current output improved the initial affine brain IoU from `0.354` to approximately `0.86`, reduced midline error from `15.457 px` to approximately `5 px`, and restored the transformed Atlas width from approximately `208 px` to approximately `418 px`.
- Added `tests/test_neuroalign_bilateral_contour.py` for bilateral coverage and non-mutation of the saved mask. Focused NeuroAlign/current-stream/GUI verification passed `53` tests; Python compilation and `git diff --check` passed. No EXE was built and no validation/sample data was deleted.

## 2026-08-04 - Hide stale Atlas Builder ROIs during NeuroAlign preview

- The latest screenshot showed the new bilateral outer fit was working (`mean contour error = 27.287 px`, `midline error = 5.890 px`), while colored Atlas regions remained at the upper-left.
- Traced those colored regions to the old ROIs already stored by Atlas Reference Builder. They were being drawn by the common main-view redraw layer on top of the NeuroAlign preview; they were not an untransformed Atlas output from the current stage.
- Updated `redraw()` to hide existing ROI overlays only for `neuroalign_preview`. Cancel/close restores the original view, and final acceptance still replaces the ROI list with the warped Atlas result.
- Added a GUI static regression for preview isolation. Focused NeuroAlign/current-stream/GUI verification passed `54` tests; no EXE was built and no sample data was modified.

## 2026-08-04 - Updated the user manual after NeuroAlign revisions

- Used the user's edited `docs/NewLight_Analysis_User_Manual.docx` as the source and applied local content updates rather than replacing the document structure.
- Updated release instructions, first-run administrator/CUDA behavior, current processed-video routing, session-scoped NeuroAlign snapshots, bilateral contour troubleshooting, old Atlas Builder ROI preview isolation, and the NeuroAlign FAQ.
- Final structural check: `301` paragraphs, `38` tables, `8` embedded visuals, and `22` rows in the FAQ table. The final file is `docs/NewLight_Analysis_User_Manual.docx`.
- The bundled DOCX renderer could not run because LibreOffice/`soffice` is absent on this machine. Existing missing image alt-text findings were left unchanged because this task was a content update, not an accessibility redesign. No EXE was built and no sample data was modified.

## 2026-08-04 - Repository cleanup and release preparation

- Protected local experiment data by adding `eye/` to `.gitignore`; existing `2/` and `example/` validation data remain untouched.
- Kept the portable release directory and the installer outside normal Git tracking. The installer is `Output/NewLight_Analysis_setup.exe` (SHA-256: `AED6D7EC02F9DE6414BD3BAD52DC3ACC1BB8EE45656DDD76A166E2EF73E1BA8A`).
- Excluded the uncompressed 100 MB startup GIF from GitHub tracking; the packaged startup asset is `neural_starlight_startup.gif`.
- Python compilation passed and the full `caiman_latest` test run passed: `307 passed, 15 subtests passed`. The CaImAn OpenCL cleanup message remains a non-fatal environment warning.
- Pushed branch `codex/dual-roi-engines` to `https://github.com/AzuRui/NewLight_Analysis.git`.
- GitHub Release upload was rejected because the installer is `2,396,163,952` bytes and GitHub limits a single release asset to less than `2,147,483,648` bytes. The empty temporary release was deleted. Use external artifact storage or split/reassemble assets for distribution.

## 2026-08-04 - Added build environment and EXE README

- Added `BUILD_README.md` with the Windows build prerequisites, Conda setup,
  CUDA/NVIDIA constraints, portable EXE workflow, installer workflow,
  backend verification, troubleshooting, and GitHub large-file limitation.
- Linked the build guide from `README.md` and added a packaging documentation
  contract test.

## 2026-08-04 - Chinese README and Git LFS guidance

- Rewrote the user-facing `README.md` in Chinese while preserving commands,
  paths, model names, algorithm names, and the user's recent build guidance.
- Added Git LFS guidance explaining pointers, storage/bandwidth quotas,
  collaborator requirements, Release separation, and why the current
  `2,396,163,952` byte installer still exceeds the common 2 GiB per-file limit.

## 2026-08-04 - PyInstaller dependency slimming experiment

- Added a conservative `slim_excludes` list to `NewLight_Analysis.spec` for
  unused Jupyter/Panel/Bokeh/PySide6/OpenVINO/PyAV/imagecodecs and optional NWB
  schema stacks.
- Built an isolated comparison package under ignored `dist_slim2_20260804`;
  portable size decreased from approximately `4.08 GB` to `3.75 GB`.
- Frozen verification passed for bundled Python, CUDA/cuDNN, NeuSuite, CaImAn,
  and DeepCAD-RT. No CUDA/PyTorch DLLs were removed.
- Inno Setup is unavailable on this machine, so the compressed installer size
  was not measured in this experiment. Measure it with
  `build_full_release.bat` on a machine with `ISCC.exe`.

## 2026-08-04 - Added slim2 Inno Setup packaging script

- Added `NewLight_Analysis_slim2_setup.iss` targeting the isolated
  `dist_slim2_20260804\NewLight_Analysis` package.
- Added `build_slim2_installer.bat` to validate the slim package, locate Inno
  Setup 6, and produce `Output\NewLight_Analysis_slim2_setup.exe`.
- Configured solid `lzma2/ultra64`, a separate compression process, maximum
  fast bytes, and two LZMA2 block threads. The installer was not built here
  because `ISCC.exe` is unavailable.

## 2026-08-04 - Split DeepCAD-RT into an optional CUDA addon

> Historical intermediate design. This was superseded later the same day by
> the complete GPU worker split below; the active install path is now
> `_internal\GPU_Addon` and the core contains no Torch/CUDA runtime.

- Removed DeepCAD-RT source and `DeepCADRT_Model\*.pth` from the core
  PyInstaller bundle. Shared Torch/CUDA DLLs remain because NeuSuite and other
  GPU backends load the same runtime libraries.
- Added a pinned GitHub Release URL and SHA-256 manifest. After NVIDIA/CUDA
  validation, first-run setup downloads, verifies, and safely extracts the
  addon into `_internal\DeepCADRT_Addon`.
- AMD/Intel and CPU-only systems skip the addon while retaining non-DeepCAD
  features. Download failure is reported without blocking the rest of the app.
- Simplified `build_deepcad_addon.bat` to package only DeepCAD source and model
  files, without requiring Conda or duplicating shared CUDA DLLs.
- Focused packaging and machine-setup verification passed: `36 passed`. No EXE
  or Inno Setup installer was built in this change.

## 2026-08-04 - Split the complete CUDA runtime into a GPU addon

- Changed the core PyInstaller spec to exclude Torch, TorchVision, timm,
  NeuSuite, and CUDA DLLs when `NEWLIGHT_BUILD_MODE=cpu`. The core keeps
  CaImAn/OpenCV CPU workflows and contains no Torch runtime.
- Added `NewLight_GPU_Worker.spec` and `build_gpu_addon.bat`. The GPU addon
  contains CUDA Torch/runtime DLLs, `NewLight_GPU_Worker.exe`, DeepCAD-RT source,
  and the trained model.
- Added multipart GPU addon downloads. The final 2,580,860,592-byte archive is split
  into two GitHub-compatible assets, reassembled and hash-verified during first
  startup before extraction to `_internal\GPU_Addon`.
- GPU worker build verification passed with Torch 2.10.0, CUDA available, and
  NVIDIA GeForce RTX 4080. The two Release assets were uploaded to the private
  `gpu-addon-v1` release. External users require a public asset host or an
  authenticated download mechanism.
- The final rebuilt core portable directory is 1,102,414,238 bytes (about
  1.027 GiB) and contains zero
  Torch/CUDA files. Focused packaging/backend verification passed: `60 passed`.
  No Inno installer was built in this change.
- 2026-08-05: Fixed split GPU addon DeepCAD-RT startup failure caused by the
  missing frozen `skimage.io` module. Replaced the only DeepCAD `skimage.io`
  writer use with `tifffile.imwrite` and added a runtime fallback in
  `workers/run_deepcadrt.py` for old addons. Verified the existing GPU worker
  can import `deepcad.data_process`; rebuilt the CPU portable package and
  verified the updated worker script was bundled. Added a build-script check
  so missing `check_backends.bat` fails the build instead of producing an
  incomplete directory.
- 2026-08-05: Fixed the subsequent split-addon DeepCAD failure
  `cv2 ... recursion is detected`. The addon had retained an absolute
  `D:/anaconda3/envs/caiman_latest` OpenCV loader path. Because NewLight runs
  DeepCAD headlessly, moved the optional movie-display cv2 import behind the
  display functions and installed a headless cv2 placeholder in the worker
  for compatibility with already-downloaded addons. Verified the full frozen
  import chain (`deepcad.test_collection`) in `NewLight_GPU_Worker.exe`, ran
  `tests/test_deepcadrt_short_movie.py` (`5 passed`), and rebuilt the CPU
  portable package and core installer.

- 2026-08-05: 修复拆解版核心包的三个 worker 依赖错误：CaImAn worker 在导入阶段
  安装无 Notebook 的 `IPython.display`/`ipywidgets`/`holoviews` 兼容层，CPU
  PyInstaller 核心恢复 CaImAn 必需依赖；`roi_engines.py` 显式进入 `_internal`。
  同时修复 GPU 独立 worker 对核心共享 ROI 模块的查找，并在 GPU 扩展安装和
  `build_full_exe.bat` 中自动同步该模块，兼容已有 GPU 扩展压缩包。
  最终冻结包导入测试和 CaImAn 刚性运动矫正烟雾测试通过，真实 `twophone.avi`
  CaImAn ROI 输出 14 个组件；全套测试 `303 passed`。重新生成：
  `dist\NewLight_Analysis` 和 `Output\NewLight_Analysis_Core_Setup_v1.0.1.exe`。

- 2026-08-05: 修复编译版无法启动的问题。`launch.py` 现在只在源码模式检查
  Python 包；PyInstaller 模式直接使用 `_internal` 内置依赖，避免将
  `openpyxl` 误报为缺失，也不再提示用户运行 `run_NewLight_Analysis.bat`。
  Inno Setup 同时排除 `run*.bat`、`build*.bat`、`setup*.bat`、`.spec` 和
  `.iss` 开发文件。新增启动回归测试后全套测试为 `304 passed`；冻结版进程
  启动验证通过，核心安装包重新生成于 2026-08-05 14:49。

- 2026-08-05: 修复其他电脑覆盖安装后 `cv2` 报
  `ImportError: DLL load failed ... 找不到指定的程序`。根因是 Inno Setup
  覆盖安装不会删除旧文件：旧包残留的 `cv2/config-3.11.py` 会优先于新包的
  `config-3.py` 被加载，从而把旧 `cv2.pyd` 与新 OpenCV DLL 混用。
  核心版和完整版安装脚本现在会在复制新文件前删除核心 `_internal\cv2`、
  根级 `opencv*.dll` 和 `opencv*.exe`，但保留 `_internal\GPU_Addon`。
  本地测试安装包提升为 `v1.0.2`；冻结 `cv2 5.0.0` 导入、后端检查和
  `304 passed` 均通过。核心安装包 SHA-256：
  `A4681B1A67036885FC1E2A4274960439DD46263EE7694A940D90E486DE8973B1`。

- 2026-08-06: 修复目标电脑 CaImAn 运动矫正与 ROI 分割在
  `CNMFParams` 初始化时找不到 `_internal\caiman\utils` 的问题。本机此前
  因工作目录是 Git 仓库，`get_caiman_version()` 从 `git rev-parse` 提前
  返回，掩盖了冻结目录缺失；目标电脑无 `.git` 后才触发文件扫描。
  新增 `CaImAn_Resources\RELEASE`（`Version:1.13.1`），冻结 worker 强制使用
  内置 `CAIMAN_DATA`。构建自检现在从非 Git 的 `%TEMP%` 目录实际初始化
  `CNMFParams`。运动 worker 的 `CAIMAN_TEMP` 同时改到用户临时目录，避免
  写入只读安装目录。非 Git 实测：分块运动矫正通过、CaImAn ROI 输出 14 个
  组件、资源目录未创建 temp；全套测试 `306 passed`。最终核心安装包提升为
  `NewLight_Analysis_Core_Setup_v1.0.3.exe`，439,312,353 bytes，SHA-256：
  `7781D2F2BEF28B10A94C48B771F5313E2CD746864808ED6E427B8025DBCA45A4`。

- 2026-08-07: 根据软著申请表和当前软件实际功能，新增说明书用标准流程图
  `docs/manual_assets/NewLight_Analysis_standard_workflow.png`（2400 x 1500，
  200 DPI）。图中覆盖数据导入、实验协议、预览、预处理、ROI 获取与质控、
  dF/F、事件/群体分析及结果导出，并明确标识工作流 JSON 和可选 CUDA/DeepCAD-RT
  分支。图像经 PNG 视觉检查，无节点截断或主流程断线；生成脚本为
  `tools/generate_workflow_chart.py`。
- 2026-08-09: 按说明书排版需求将标准流程图重制为白色背景的中心辐射式
  思维导图。六个编号分支分别对应数据导入、协议与预览、预处理、ROI 获取与
  质控、信号与事件分析、导出与复现；子分支连线均从节点边缘连接，避免穿过
  文本。原文件路径保持不变。
- 2026-08-09: 再次优化标准流程图，解决中心辐射版底部子节点和连线遮挡。
  新版采用六张独立信息卡围绕中央工作流核心，子功能收纳在卡片内部，不再
  单独拉线；增加浅色点阵背景、柔和阴影、编号徽标、CUDA 状态标签和底部
  推荐路径。最终图像为 2400 x 1600、200 DPI，经视觉检查无文字、节点或
  连线遮挡。
- 2026-09-16: 在分析页 dF/F 选项中加入 CPU-only 频谱滤波。默认使用 FFT
  自适应带通，先以 ROI dF/F 频谱估计主要信号带，并抑制 50/60 Hz 工频及谐波；
  用户也可切换为手动带通或关闭滤波。新增 FFT 频谱热图按钮、频带状态显示和
  Nyquist 边界校验。滤波统一接入曲线提取、峰值、刺激事件对齐和试次平均链路，
  不改变原始视频，也不调用 GPU。新增 `tests/test_trace_filter.py`，针对性测试
  通过 59 项；完整测试在 caiman_latest 的 conda run 方式下通过 309 passed、
  2 skipped。CPU 安装包已由 `build_cpu_installer.bat /rebuild` 生成，大小
  439,355,530 bytes，SHA-256 为
  `EA9C01BC6C0E243D5CE63842F777A07CB9DDDFCBF90C7BEBC5027F453372057F`，并替换
  GitHub `v1.0.1` Release 中的同名安装包资产。
- 2026-09-18: 修正神经光学成像中的背景扣除逻辑。旧实现对每帧做高斯自减并
  将结果整体平移到黑色背景，容易把真实低频荧光和弱信号一起抹掉。新实现使用
  时间维度低分位估计稳定荧光背景，再用空间高斯平滑得到弥散背景，并通过背景
  分位数、空间 sigma 和扣除强度控制；输出仅截断负值，不再强制全局黑底。兼容
  旧工作流的 `sigma` 参数。同步更新中文参数说明并加入背景抑制测试。
- 2026-09-18: 调整 dF/F 自适应带通范围。FFT 检测到原始信号频带后，实际自适应
  下限改为检测下限除以 4，上限改为检测上限乘以 16，再按采样率 Nyquist 频率
  裁剪；界面显示与实际滤波使用同一个 `adaptive_trace_band` 结果，避免状态栏
  与真实参数不一致。完整测试通过 `316 passed, 15 subtests passed`。
- 2026-10-15: 修复冻结版快速 ROI 的 worker 版本错配。冻结版快速 ROI 固定使用
  GPU 扩展的 `NewLight_GPU_Worker.exe`（携带 GPU_Addon 的 torch 2.10 原生库），
  但此前传给它运行的是主包 `workers/run_neusuite_roi.py`，会加载主包 torch 2.12.1
  的 python 文件；2.12.1 的 `_torch_docs.py` 仍引用 `torch.Stream.is_capturing`，
  而 torch 2.10 已移除该方法，导致 import 阶段 AttributeError、worker_launcher
  崩溃（PYI-95104）。现冻结版改为运行 GPU 扩展自带的
  `GPU_Addon/workers/run_neusuite_roi.py`，使 python 与原生库同源；同步修正
  `check_backends.bat` 的快速 ROI GPU 检查使用同一脚本。完整测试
  `317 passed, 15 subtests passed`。
- 2026-10-15: 重建 CPU 安装包并更新发布。工作区 NeuroAlign 源
  （`2cafe_analysis`）被改名/迁移导致 spec 打包失败，spec 现优先工作区源、缺失时
  回退到上次良好打包副本 `NewLight_AnalysisZZ/_internal/NeuroAlign`（spec 被
  .gitignore 忽略，此回退仅本地）。新安装包 439,349,586 bytes，SHA-256
  `13DB61264C133453976DEE88CA473830A5F3B84468B7C508EB7276589176B72E`，
  后端检查 `CPU core imports OK` / `CaImAn frozen CNMFParams OK 1.13.1`；
  已替换 GitHub `v1.0.1` Release 的同名 CPU 安装包资产并回读确认。
  提交 `0848e61`（修复）与 `c952e58`（check_backends）已推送。
- 2026-10-30: 取消任务现在会真正释放 GPU。原因：取消只是
  `TaskController.cancel_current_task()` 置 `cancel_event`，而 CaImAn / 快速 ROI /
  DeepCAD-RT 都阻塞在 `run_conda_worker()` 的子进程里，该函数原先用阻塞式
  `subprocess.run(..., timeout=7200/1800)`，不监听取消事件，进程会继续跑完并占着
  GPU。现改为：`analysis_core.py` 维护活动 worker 注册表
  （`_ACTIVE_WORKERS` + `_register_worker/_unregister_worker`），`run_conda_worker`
  用 `Popen` + `communicate(timeout=...)` 并在其中登记，超时也走进程树终止；
  新增 `terminate_active_workers()` 用 `taskkill /PID x /T /F`（`conda run` 会派生
  子 python，只 kill 父进程留不下释放）终止整棵树；`NewLight_Analysis.py` 的
  `cancel_current_task()` 在取消请求成功后调用它并在日志中报告终止数量。
  实测（`newlight_cpu` 解释器 + `conda run -n base` 长任务）：取消后调用方
  0.42s/0.56s 返回、子进程 PID 已退出、注册表清空、已捕获的 stdout 保留；
  超时路径 3.55s 抛 `TimeoutExpired` 而非等满 60s。新增回归测试
  `tests/test_worker_cancellation.py`（5 项）。完整测试
  `321 passed, 15 subtests passed`，唯一失败
  `tests/test_caiman_headless.py::test_caiman_version_uses_bundled_release_without_git_or_package_directory`
  是 `newlight_cpu` 环境缺 `torch` 的既有环境问题（`git stash` 掉本次改动后单独运行
  同样失败）。注意：`analysis_core.py` 打包在 `NewLight_Analysis.exe` 内的 PYZ 中，
  不是可热替换的独立 `.py`，安装版需要重新构建才能带上本改动。
- 2026-10-30: 重建 CPU 安装包并更新发布，让取消释放 GPU 的改动进入安装包。
  构建前发现 spec 的 NeuroAlign 资源两个来源都已消失：工作区
  `E:\WorkSpace\2cafe_analysis\NeuroAlign` 目录不存在，上一次回退用的
  `E:\WorkSpace\NewLight_AnalysisZZ` 整个文件夹也被删除，而
  `build_cpu_exe.bat` 第一步就 `rmdir /s /q dist`，会连唯一剩下的打包副本一起清掉。
  处理：先把 `dist\NewLight_Analysis\_internal\NeuroAlign`（29 MB / 52 文件）复制到
  仓库外的稳定缓存 `E:\WorkSpace\NewLight_BuildCache\NeuroAlign`（核对 52 = 52 文件、
  29M），再把 spec 的候选顺序改为 工作区源 → `NewLight_BuildCache` → 旧
  `NewLight_AnalysisZZ` → 现存 `dist` 副本（spec 被 .gitignore 忽略，属本地构建配置）。
  构建 `build_cpu_installer.bat /rebuild` 成功（Inno Setup `Successful compile 153.656 sec`）。
  产物 `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` 439,345,957 bytes，SHA-256
  `17CE062C52696C6767885F7276FFBA78E2CF71E25D5CBCA6AEE9B56B3D281739`。
  改动确认进包：新包 `_internal\NewLight_Worker.exe -c "import analysis_core as c;
  print(hasattr(c,'terminate_active_workers'))"` 输出 `True`，且 spec 中 GUI 与 worker
  共用同一 PYZ，故主程序 exe 内是同一份字节码；新包 `check_backends.bat /verify-only`
  通过 `CPU core imports OK` / `CaImAn frozen CNMFParams OK 1.13.1` /
  `CaImAn motion and ROI backends OK.`，GPU 与 DeepCAD-RT 两项按 CPU 包设计跳过；
  新 `dist\NewLight_Analysis\_internal\NeuroAlign` 回到 52 个文件。
  发布：删除 GitHub `v1.0.1` Release 旧 CPU 资产（id 643855877，HTTP 204），
  上传新包并保持资产名 `NewLight_Analysis_Core_Setup_v1.0.1.exe`（HTTP 201，
  uploaded=439345957），回读新资产 id 690687446、size 439,345,957、state uploaded、
  GitHub 侧 `sha256:17ce062c...281739` 与本地 certutil 完全一致。
  本次直连 GitHub 可用，未使用 7897 代理。
- 2026-10-30: 修复 `check_backends.bat` 加装 GPU 扩展后必然校验失败。根因：提交
  `c952e58` 把快速 ROI GPU 检查传给 worker 的脚本参数从 `workers\run_neusuite_roi.py`
  改成相对的 `GPU_Addon\workers\run_neusuite_roi.py`。`worker_launcher.py` 对相对参数
  先拼 `sys._MEIPASS`，而已发布的统一 GPU 扩展是扁平 onedir，`_MEIPASS` 就是
  `GPU_Addon` 本身，于是变成 `GPU_Addon\GPU_Addon\workers\...`；退回当前目录时当前目录
  是安装根 `{app}`，扩展实际在 `{app}\_internal\GPU_Addon`，两条路都不存在 →
  `Worker script not found` + 退出码 2。旧写法正好经 `_MEIPASS` 命中扩展自带脚本，
  这就是“之前可以执行”。影响面：`machine_setup.py:ensure_first_run_setup()` 把
  `verify_backends()`（即 `check_backends.bat /verify-only`）当作初始化闸门，失败即弹
  “首次初始化失败”并返回，后续 `ensure_gpu_addon()` 下载/安装不会执行；
  `build_full_exe.bat` 同样在该检查非零时 `goto :BUILD_FAILED`。应用运行路径本来就传
  绝对路径（`analysis_core` 的 `GPU_ADDON_DIR / "workers" / "run_neusuite_roi.py"`），
  未受影响，也无需改动。修复：检查改用同一绝对路径
  `%RESOURCE_DIR%\GPU_Addon\workers\run_neusuite_roi.py`，脚本缺失时单独提示
  `GPU addon is out of date ... Reinstall the unified GPU addon`。同时修掉一个假阳性：
  worker 起不来（加载不到 `python311.dll`）返回 `-1`，`if errorlevel 1` 对 `-1` 判假，
  会把坏扩展报成 `NeuSuite fast ROI GPU worker OK.` / `DeepCAD-RT CUDA worker OK.`；
  四处检查（含 CaImAn ROI、bundled python）统一改为 `!ERRORLEVEL!` 与 `0` 精确比较并在
  消息里带上退出码，沿用 CaImAn 段既有写法。验证：复刻安装布局
  `{app}\_internal\GPU_Addon`（扁平）+ 记录 argv 的桩 worker 跑真实 bat，修复后
  `NeuSuite fast ROI GPU worker OK.` 且 argv 为绝对路径、修复前同布局
  `Fast ROI GPU worker check failed.`；脚本删除 → out-of-date 提示；exe 删除 → skip
  提示；用启动失败的 exe → 修复后 `failed with exit code -1`、修复前误报 `OK`。
  另用真实冻结 worker 直跑三种参数形式：绝对路径 `--help` 输出
  `--min-area/--max-area/--device` 且 EXIT=0；`GPU_Addon\workers\...` EXIT=2；
  `c952e58` 之前的 `workers\...` EXIT=0。新增回归测试
  `tests/test_backend_check_script.py`（5 项：绝对路径、禁止相对 addon 脚本参数、
  out-of-date 分支、精确 0 退出码、与 `analysis_core` 路径一致）。完整测试
  `326 passed, 15 subtests passed`，唯一失败仍是 `newlight_cpu` 环境缺 `torch` 的既有
  环境问题（`caiman/utils/utils.py:31 import torch`）。打包副本 `dist\NewLight_Analysis`
  在验证前后保持 377 个 `_internal` 条目、`GPU_Addon` 仅 `roi_engines.py`、
  `NewLight_Worker.exe` 71,996,421 bytes，验证沙箱（含 junction/硬链接镜像）已清理。
  面向其他用户：`check_backends.bat` 是安装目录下的散装文件，不在 exe 的 PYZ 内，
  用仓库这份覆盖 `{安装目录}\check_backends.bat` 即可生效、无需重装；已发布的
  `NewLight_Analysis_Core_Setup_v1.0.1.exe` 内仍是坏的那份，是否重建替换待用户决定。
- 2026-10-30: 用修复后的 `check_backends.bat` 重建 CPU 安装包并替换发布资产。
  `build_cpu_installer.bat /rebuild` 成功（Inno Setup `Successful compile (151.125 sec)`），
  构建日志确认压缩的是 `dist\NewLight_Analysis\check_backends.bat`（5,212 bytes，含
  `GPU_ROI_SCRIPT` 绝对路径分支）。产物 `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe`
  439,353,345 bytes，SHA-256
  `E3987F3E1F87CE7EB2F8EDFA740498F7529E6CC85FCCB2B6EB1682CF5BA650D6`。
  进包校验：在新 `dist\NewLight_Analysis` 直接跑 `check_backends.bat /verify-only`
  退出码 0，输出 `CPU core imports OK` / `CaImAn frozen CNMFParams OK 1.13.1` /
  `CaImAn motion and ROI backends OK.`，GPU ROI 与 DeepCAD-RT 两项按 CPU 包设计跳过；
  包内 `analysis_core` 仍带 `terminate_active_workers`（`_register_worker`、
  `_kill_process_tree` 同在），且 `GPU_ADDON_DIR` 解析为
  `…\dist\NewLight_Analysis\_internal\GPU_Addon`，与修复后 bat 的
  `%RESOURCE_DIR%\GPU_Addon\workers\run_neusuite_roi.py` 同一底路径，即运行期与
  校验期现在用同一个脚本。
  发布（避免公开下载链接出现 404 空窗）：先以临时名
  `NewLight_Analysis_Core_Setup_v1.0.1.exe.pending04bca75` 上传新包（HTTP 201，
  70.04 秒，asset id 691237865，digest `sha256:e3987f3e…ba650d6`），再删除上一份资产
  id 690687446（HTTP 204），最后把新资产 `PATCH` 回正式名（HTTP 200）。回读：Release
  `v1.0.1`（id 364821243）现仅 1 个资产 691237865，name
  `NewLight_Analysis_Core_Setup_v1.0.1.exe`、size 439,353,345、state uploaded，GitHub
  侧 digest 与本地 certutil 完全一致；公开链接带 `Range: bytes=0-0` 探测返回 206 且
  `Content-Range: bytes 0-0/439353345`，确认服务的是新包而非旧包。本次直连
  `api.github.com` / `uploads.github.com` 均可用，未使用 7897 代理。
  结果：新装用户不再触发上一条的首次初始化失败；已经装过旧包并加装 GPU 扩展的用户
  仍按上一条覆盖 `{安装目录}\check_backends.bat`（或重装新包）即可。
- 2026-10-30: 查清“用 `check_backends.bat` 加装 GPU 扩展跑了很久、没输出、最后也没装上”，
  并把加装过程做成可见的（提交 `21c78ee`、`1c2861d`、`32a597d`、`6b6aa66`）。三条根因：
  (1) bat 的 `:SETUP_MACHINE` 调 `ensure_first_run_setup(Path(r'%CD%'))` 时**不传 progress
  回调**，`_emit` 只在有回调时才说话，于是 2.58 GB 下载/3.6 GB 解压复制全程一个字都不打印，
  看起来像卡死；GUI 侧 `launch.py` 在拿不到 splash 时同样不带回调，同样静默。
  (2) `ensure_first_run_setup` 的 `complete_cuda` 分支会调 `ensure_gpu_addon`，但把它的
  返回消息丢掉、失败也返回 True → bat 退出码 0，用户既看不到原因也被告知“成功过”。
  (3) `ensure_gpu_addon` 无视 `%PROGRAMDATA%\NewLight_Analysis\GPU_Addon_CUDA.zip`
  已经校验通过的缓存，每次都重下分段包，弱网下“跑很久”就是这一步。
  改动：`machine_setup.py` 加 `_human_size`/`_describe_setup_error`/`_hash_file`/
  `_stream_to_file`/`_download_to`/`setup_log_path`/`_file_logging_progress`，
  `ensure_gpu_addon` 重写为“目标目录→缓存 SHA-256→（校验通过则跳过下载）→分段下载并逐段
  校验→解压（逐 member 报进度与耗时）→磁盘空间预检→顶层条目复制带 2 秒心跳→总耗时”，
  失败原因走 `_describe_setup_error`（HTTP 状态、errno 28 磁盘不足、36/206 路径过长、
  13/5 权限、坏 ZIP 提示删缓存），`ensure_application_setup` 在冻结且无回调时把阶段写进
  `ProgramData\NewLight_Analysis\setup_progress.log`，`complete_cuda` 分支改为把未装上的原因
  emit 出来。`check_backends.bat` 重写：`:RESOLVE_PY` 统一解释器探测（原两份合一），
  `:SETUP_MACHINE` 与新增 `:UPDATE_GPU` 都传 `progress=lambda` 实时打 `[NewLight]`/`[GPU]`
  并 `reconfigure(errors='replace')` 防中文把控制台打崩，新增 `/update-gpu`、`/help`，
  `/verify-only` 先打印五条路径再逐段带 `!TIME!` 起止与退出码，末尾固定
  `Verification exit code: N`；顺带修掉“敲错参数也算通过”：`/help` 退出码 0、未知选项 64。
  实测判据（本机 RTX 4080 + 真实缓存包，dist 干净 CPU 构建）：`check_backends.bat /update-gpu`
  52 秒退出码 0，逐行可见 `缓存校验通过，跳过下载。`、`正在安装统一 GPU 扩展：5471 个条目，
  解压后约 3.6 GB；临时目录剩余 46.4 GB，安装目录剩余 186.9 GB`、`解压完成，耗时 21.2s`、
  `复制：第 357/388 项（torch），3449 个文件 / 3.1 GB（223.2 MB/s）`、
  `统一 GPU 扩展安装完成。 总耗时 49.8s`；随后 `/verify-only` 退出码 0，
  `NeuSuite fast ROI GPU worker OK.` 与 `DeepCAD-RT CUDA worker OK.`（`NVIDIA GeForce RTX 4080`）
  均在真实扩展上跑通。第一次跑出来的 `校验 缓存安装包：1.0 MB/2.4 GB（976.6 GB/s）` 是假数：
  `_hash_file` 用 `last_emit = started - 2.0` 强制第一块就发一行，速率除以微秒窗口，
  故 `6b6aa66` 改成心跳窗口统一常量 + `_rate_text` 只在 ≥0.05 秒窗口才报速率，
  小文件校验只剩一行诚实输出。选项退出码实测：`/help` → 0、`/verfy-only` 与
  `/verify-onl` → 64。回归：`tests/test_machine_setup.py` 新增 6 项（阶段可见、缓存免网、
  失败原因可达 progress、冻结无回调落盘、速率窗口诚实、小文件单行），
  `tests/test_backend_check_script.py` 新增 6 项（progress 打印、`/update-gpu`、路径与耗时、
  `:RESOLVE_PY` 去重、未知选项 64、控制台与日志两种说法不再混用），
  全量 `337 passed, 15 subtests passed`，唯一失败是 `newlight_cpu` 缺 `torch` 的既有环境问题；
  `test_peak_detection_plot.py` 在整轮并行跑时出现过一次真 Tk 环境 `TclError`，单跑 3/3 通过。
  热替换边界（再次实测确认）：`check_backends.bat` 是安装目录散装文件，覆盖即生效，能拿到
  “显示进度/显示原因/显示路径与耗时”；缓存复用与耗时统计在 exe 的 PYZ 里，必须装新包。
- 2026-10-30: 用上面四条提交重建 CPU 安装包并替换发布资产。
  构建分两步跑，中间补一个只有手工步骤才能补上的文件：`build_cpu_exe.bat /nopause`
  （PyInstaller + `patch_frozen_cv2.py` + 复制 bat + 内建闸门
  `dist\NewLight_Analysis\check_backends.bat /verify-only`，该闸门退出码 0）→
  `git checkout -- dist/NewLight_Analysis/NewLight_Analysis_User_Manual.pdf`（887,222 bytes）→
  `ISCC.exe NewLight_Analysis_setup.iss` `Successful compile (197.031 sec)`。
  原因：`build_cpu_exe.bat` 第 47 行 `rmdir /s /q dist` 会把这份只存在于 git 里的打包手册
  一起删掉，而 spec 和两个 build 脚本都不会重新生成它，所以每次 `/rebuild` 出来的包都少这份
  PDF（今天早些时候的两次重建同样如此）；这是构建脚本的已知缺口，本次用恢复 HEAD 版本的方式补齐，
  未改动构建脚本，也未使用工作区里那份未提交的 `NewLight_Analysis用户使用手册.pdf`。
  进包校验：`dist\NewLight_Analysis\check_backends.bat` 7,551 bytes、SHA-256
  `96a62709ee965953611e230fa2607297ae0ca546d84a9ae6cf9c218dc79be7ad`，与仓库那份逐字节相同，
  Inno 日志确认压缩的就是这两个文件；`dist\_internal\machine_setup.py` 与源码同为 37,405 bytes，
  冻结 worker 探测 `has _rate_text True`、`window 2.0 0.05`、`_hash_file` 源码已无
  `started - 2.0`。产物 `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe`
  440,228,896 bytes，SHA-256
  `595e39615e8268d239912255568ffc57984c7882e6ca044d50bae738e6f42f64`。
  新包实机（本机 RTX 4080，`ProgramData` 里已有 2,580,860,592 bytes 的完好缓存）：
  `check_backends.bat /update-gpu` 退出码 0、墙钟 51 秒，阶段依次为
  `清单要求的安装包 SHA-256：2b2aec07…3cb2` → `发现缓存安装包（2.4 GB），先校验 SHA-256…` →
  `校验 缓存安装包：2.4 GB/2.4 GB（1.4 GB/s）`（只有一行，且不再有 976.6 GB/s 这种假速率）→
  `缓存校验通过，跳过下载。` → `解压完成，耗时 19.7s` →
  `复制：第 364/388 项（tzdata），5187 个文件 / 3.6 GB（198.6 MB/s）` →
  `统一 GPU 扩展安装完成。 总耗时 48.3s`；扩展到位后 `/verify-only` 退出码 0，
  `CPU core imports OK`（0.63 s）、`NeuSuite fast ROI GPU worker OK.`（0.40 s）、
  `CaImAn frozen CNMFParams OK 1.13.1`（8.64 s）之后接 `CaImAn motion and ROI backends OK.`
  （ROI `--help` 那一步 bat 没有单独计时，只在同一秒内返回 0）、
  `DeepCAD-RT CUDA worker OK.`（1.40 s，打印 `NVIDIA GeForce RTX 4080`）；再跑一次
  `/update-gpu` 2 秒退出码 0
  （`[GPU] 统一 GPU 扩展已安装：…\_internal\GPU_Addon`），确认幂等、不会重复下载。
  发布（公开链接不留 404 空窗）：临时名
  `NewLight_Analysis_Core_Setup_v1.0.1.exe.pending6b6aa66` 上传返回 201（54.99 秒、
  8.01 MB/s、asset id 691455008、GitHub 侧 digest
  `sha256:595e3961…42f64` 与本地 certutil 一致）→ 删除旧 asset 691237865 返回 204 →
  `PATCH` 回正式名返回 200。回读：Release `v1.0.1`（id 364821243）仅 1 个资产 691455008，
  name `NewLight_Analysis_Core_Setup_v1.0.1.exe`、size 440,228,896、state uploaded；
  公开下载链接 302 到 `release-assets.githubusercontent.com` 的签名地址（`rscd` 里文件名就是
  正式名），带 `Range: bytes=0-0` 探测返回 206 且 `Content-Range: bytes 0-0/440228896`，
  即线上服务的确实是本次新包。
  本次网络形态：`git push`/`git fetch` 直连 `github.com` 失败（`Recv failure: Connection was
  reset`），按既有约定用 `-c http.proxy=http://127.0.0.1:7897` 单命令走代理推送（未改全局配置），
  提交 `32a597d`、`6b6aa66` 均已推到 `origin/codex/unified-gpu-addon`；
  `api.github.com` 与 `uploads.github.com` 直连可用（本次上传未加代理），
  而 `release-assets.githubusercontent.com` 经该代理做 TLS 握手失败（curl 35）、直连正常（206）。
  结果：新装/重装用户拿到“全程可见进度 + 命中缓存免重下 + 失败原因可行动”的加装流程；
  只覆盖了 bat 的旧包用户已经能看到进度、原因、路径与耗时，但缓存复用与总耗时统计仍需装新包。
- 2026-10-30: 按上面那条留下的三个改进点收尾，并第四次重建 CPU 安装包替换发布资产。
  代码三个提交：`3c79489` 把启动期的 GPU 加装接进初始化画面（新增
  `machine_setup.startup_will_install_gpu_addon()`，`launch.py` 在 frozen 且“状态已完成但扩展缺失、
  清单在位”时把 `setup_complete` 置 False，从而走 `run_with_initialization_splash`，之前这条路径
  只往 `setup_progress.log` 写、屏幕上什么都没有）；`5f20be0` 根治打包手册（`git mv`
  `dist/NewLight_Analysis/NewLight_Analysis_User_Manual.pdf` → `Release_Assets/`，新增
  `tests/test_release_assets.py` 三项：手册在位且以 `%PDF-` 开头且 >100 KB、`git ls-files dist`
  必须为空、本地构建脚本必须显式复制且安装器步骤必须检查）；`61fa198` 修掉自己引入的回归
  （`ensure_application_setup` 原本用调用方回调**替换**落盘回调，splash 一上线启动期下载阶段就会从
  `setup_progress.log` 消失；改为 `_chain_progress` 两个 sink 都收，任一 sink 抛错既不影响另一个
  也不中断初始化）。未发布的本地构建脚本同步改：`build_cpu_exe.bat` 在 PyInstaller 之后从
  `Release_Assets` 复制手册、缺源即 `goto :BUILD_FAILED`，`build_cpu_installer.bat` 在 ISCC 之前
  检查 dist 内手册存在（这两条脚本按 .gitignore 约定不进仓库）。
  构建与进包校验：`build_cpu_installer.bat /rebuild` 一次跑通（PyInstaller → `patch_frozen_cv2.py`
  → 复制 bat 与手册 → 内建 `/verify-only` 闸门退出 0 → ISCC `Successful compile (146.890 sec)`），
  本次**没有**再用 `git checkout --` 补手册；包内手册 887,222 bytes、SHA-256
  `33a2730621f38fdd0987414a373641a10eb834d2f79ddea162404c987d7c710f` 与 `Release_Assets` 逐字节相同，
  Inno 日志有 `Compressing: ...\NewLight_Analysis_User_Manual.pdf` 这一行；
  `dist\NewLight_Analysis\check_backends.bat` 7,551 bytes、SHA-256 `96a62709…be7ad` 与仓库一致。
  冻结产物探测（`_internal\NewLight_Worker.exe` 跑探测脚本，读的是 exe 里的 PYZ 而不是散装副本）：
  `has_predicate True`、`has_chain_progress True`、`chain_in_ensure_application_setup True`、
  `windows 2.0 0.05`、`hash_file_has_no_forced_first_emit True`；`launch` 在 PYZ 里是 `__main__`
  不能 import，所以启动接线只能按下面的真机路径验证。
  真机启动路径验证（本机 RTX 4080，`machine_setup_v1.json` 状态 `complete_cuda`，重建后的 dist
  无 `GPU_Addon`，`ProgramData` 里有 2,580,860,592 bytes 完好缓存）：直接 `Popen`
  `dist\NewLight_Analysis\NewLight_Analysis.exe`，22:36:34 启动后该进程立刻有一个
  720×480、矩形 (920,480)-(1640,960) 的 Tk 顶层窗口（Win32 `IsWindowVisible=True`，
  Tk 自身 `winfo_ismapped=1 viewable=1`），到 22:37:03 安装完成才消失；`setup_progress.log`
  新增 19 行完整阶段：清单 SHA-256 `2b2aec07…3cb2` → 发现缓存并校验
  `2.4 GB/2.4 GB（1.5 GB/s）` → `缓存校验通过，跳过下载。` → `解压完成，耗时 12.0s` →
  复制 388 项（`487.8 MB/s` 等诚实速率）→ `统一 GPU 扩展安装完成。 总耗时 27.4s`。
  这条同时证明了启动接线（窗口在加装全程存在）与 `61fa198`（画面与日志不再互斥）。
  截图这次不可用：本机当前会话里 `PIL.ImageGrab` 抓不到任何应用窗口——对照实验是一个
  `title='CONTROL PLAIN'` 的纯红 400×300 普通 Tk 窗口同样不出现在截图里，所以“截图里没有启动画面”
  是采集限制而非产品缺陷；窗口存在性改由 Win32 枚举与 Tk 状态两条独立路径确认。
  新包后端校验：`check_backends.bat /verify-only` 退出码 0、墙钟 10 秒，四项全绿
  （`CPU core imports OK`、`NeuSuite fast ROI GPU worker OK.`、
  `CaImAn frozen CNMFParams OK 1.13.1` + `CaImAn motion and ROI backends OK.`、
  `DeepCAD-RT CUDA worker OK.` 打印 `NVIDIA GeForce RTX 4080`）。
  回归：`tests -q` 为 `347 passed, 15 subtests passed`（新增 3 项启动接线、3 项手册守卫、
  2 项 `_chain_progress`），唯一失败仍是 `newlight_cpu` 缺 `torch` 的既有环境问题。
  发布：产物 `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` 440,185,246 bytes、SHA-256
  `6c3f44d9e898a1cb94f0aed81a4c67581572c0cc4039545f9d155ed021c17507`；临时名
  `NewLight_Analysis_Core_Setup_v1.0.1.exe.pendingd9d4eb4` 上传 201（asset 692408095，
  临时名里的 `d9d4eb4` 是 `61fa198` 提交前的哈希，改名提交后才产生；GitHub digest 与本地
  certutil 完全一致）→ 删除旧 asset 691455008 返回 204 → `PATCH` 回正式名
  返回 200 → 回读 Release `v1.0.1`（id 364821243）只剩 1 个资产、size 440,185,246、state uploaded。
  本次网络形态变了：`github.com` 直连返回 000 且本机 7897 代理根本没监听（探测 8 个常见端口全部
  不通），所以公开下载链接的 `Range` 探测改走 `api.github.com` 的
  `Accept: application/octet-stream`：302 → 206 且 `Content-Range: bytes 0-0/440185246`，
  证明线上服务的是本次新包；上传通道同样被拖慢，679 秒（14:43:33Z→14:54:52Z）才传完
  440 MB ≈ 0.62 MB/s，而网络正常时同一资产 55 秒（8.01 MB/s）。
  `git push` 因同一形态一度未成功；稍后 `github.com` 恢复为 200（本机 7897 代理仍只在
  部分时段监听），直连 `git push origin HEAD:codex/unified-gpu-addon` 一次成功，
  `b03f6fa..906b605`（`3c79489`、`5f20be0`、`61fa198` 与本条发布记录 906b605 全部上线；
  推送前 `git fetch` 确认远程未被网页端提交领先，无需变基）。公开链接的 `Range: bytes=0-0`
  也在直连恢复后重跑了一次：302 → 206 且 `Content-Range: bytes 0-0/440185246`。
  仍未覆盖的路径照旧：真正提升到 Program Files 的安装
  （本机没有已安装副本），验证是在 Inno 逐字节复制的那棵 onedir 树上做的。

- 2026-11-04: 修掉两个用户能直接碰到的缺陷，并第五次重建 CPU 安装包替换发布资产。
  **导出 ROI 统计报 `No module named 'openpyxl'`**。根因不是代码改动：`pandas.to_excel`
  写 `.xlsx` 需要 openpyxl 引擎，而构建环境清单 `environment-newlight-caiman.yml` 从来没列它，
  所以冻结包里没有，失败点在 `analysis_core.save_roi_statistics_table`
  （traceback 指向 `analysis_core.py:3118`）。修法分三层：清单补 `openpyxl>=3.1`；
  `build_cpu_exe.bat` 在 PyInstaller 之前逐个 import 探测 `launch.REQUIRED` 里全部依赖名，
  命中就打印 `build dependencies OK: cv2, matplotlib, numpy, openpyxl, pandas, PIL, scipy,
  skimage, tifffile, PyInstaller, caiman, igraph, leidenalg, pkg_resources`，缺就
  `MISSING build dependencies: …` 直接失败，不再让依赖静默消失在包里；
  `check_backends.bat` 除了把 openpyxl 加进 CPU 核心导入检查，还新增第五项检查——在
  `%TEMP%` 独立目录里用 12×2 的合成 traces 走 `roi_statistics` + `save_roi_statistics_table`
  真写一个 `roi_statistics.xlsx`，再用 `pandas.read_excel(sheet_name=None)` 读回并断言
  sheet 恰为 `['Experiment Info', 'ROI Statistics']`，任何一步非 0 退出码都把 `FAILED` 置 1。
  **关闭主窗口后进程残留不退出**：判据来自实测而非猜测。修复前的冻结版对照跑
  （`_internal\NewLight_Worker.exe` 加载真实 GUI，菜单已 post 时由外部 `PostMessageW` 发
  `WM_CLOSE`）记录到 `RESULT process still alive 30s after WM_CLOSE`，`MARK mainloop_returned`
  始终没打印，主线程栈停在 `tkinter/__init__.py:3369 tk_popup`，窗口枚举只剩
  `MenuWindowClass` / `EmbeddedMenuClassWindow` / `TkChild` / `TclNotifier` / `#32768` /
  `SysShadow`——即 Tk 在菜单自己的事件循环里处理 WM_DELETE，窗口毁了但 `Tk_MainLoop`
  永不返回，解释器不终结，进程变成无窗口空转，还会占住 exe 挡住重建。
  修法：`NewLight_Analysis.py` 补 `import sys`；`NewLightApp.__init__` 新增
  `exits_process_on_close = False`（默认关，宿主内嵌与既有 GUI 测试的 `on_close()` 行为不变），
  只有 `main()` 把它置 True；`on_close` 把 `root.destroy()` 包进 `try/except tk.TclError`
  并在 `finally` 里按归属调用新函数 `finish_application(self)`；`finish_application` 依次
  `cleanup_session_temp()` → `core.terminate_active_workers()` → flush stdout/stderr →
  `os._exit(0)`，`main()` 在 `root.mainloop()` 正常返回后也调用它。确定性地结束进程，
  不再指望任何库的收尾代码。
  进包实测（本次新 dist，四种关法 + 一份同包内的负对照）：菜单 post 时关窗
  `RESULT exited 0.2s after WM_CLOSE exit=0`；**同一个包**把归属标志关掉（`--no-ownership`，
  即修复前那条关窗路径）`RESULT LINGERED: still alive 25s after WM_CLOSE`；右键菜单
  `RESULT exited 0.2s after WM_CLOSE exit=0`；ttk.Combobox 展开态关窗 `RESULT exited 0.2s
  after WM_CLOSE exit=0`；从窗口内部调用 `on_close()`（菜单同样 post 着）
  `frozen from-inside close exit=0`；`tasklist /FI "IMAGENAME eq NewLight*"` 收尾为 `none`。
  守卫：新增 `tests/test_application_exit.py` 8 项（归属两种模式各断言一次清理与销毁、
  destroy 抛 `TclError` 仍要退出、AST 保证 `main()` 在 mainloop 之后调用收尾、
  子进程真实注册后不超存父进程、win32 专用的“菜单 post 时 WM_CLOSE 必须退出”集成用例，
  另有一条负对照证明去掉修复这项会失败）。
  回归：`python -m pytest tests -q` = `1 failed, 360 passed, 15 subtests passed in 57.94s`，
  唯一失败仍是 `newlight_cpu` 环境缺 `torch` 的既有问题（`test_caiman_headless`）。
  构建：`build_cpu_exe.bat && build_cpu_installer.bat` 退出 0，内建 `/verify-only` 闸门五项全绿
  （`CPU core imports OK`、`ROI statistics Excel export OK: ['Experiment Info', 'ROI Statistics']`、
  GPU ROI 与 DeepCAD-RT 因未装扩展跳过、`CaImAn frozen CNMFParams OK 1.13.1`、
  `Verification exit code: 0`），ISCC `Successful compile (200.235 sec)`。
  构建之后只动过 `finish_application` 的 docstring 措辞，用 AST 去掉 docstring 后逐节点比对
  证明 `docstring_only_edit = True`，包内行为与源码一致，`tests/test_application_exit.py`
  + `tests/test_roi_statistics_export.py` 重跑 `10 passed in 29.79s`。
  发布：产物 `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` 441,257,706 bytes、SHA-256
  `e4221ae2e8368a4edcaeeb420bb9404a7fd84528b8e5fdc4cbb0e941833f4637`；临时名
  `NewLight_Analysis_Core_Setup_v1.0.1.uploading.tmp` 上传 201（新 asset **708086752**，
  GitHub digest `sha256:e4221ae2…33f4637` 与本地 certutil 逐字符一致，272.66 秒 ≈1.62 MB/s）→
  删除旧 asset 692408095 返回 204 → `PATCH` 回正式名返回 200 → 回读 Release `v1.0.1`
  （id 364821243）只剩 1 个资产、size 441,257,706、state uploaded → 公开链接
  `Range: bytes=0-0` 走 302 后拿到 **206** 且 `Content-Range: bytes 0-0/441257706`。
  仍未覆盖的路径照旧：真正提升到 Program Files 的安装（本机没有已安装副本），验证是在
  Inno 逐字节复制的那棵 onedir 树上做的；GUI 里手点“导出 ROI 统计”另存 .xlsx 也留给用户验收。
  推送这次走的代理：`git fetch` 直连成功（`local_ahead=3 remote_ahead=0`，远程没被网页端
  提交领先），紧接着 `git push origin HEAD:codex/unified-gpu-addon` 直连两次都是
  `Failed to connect to github.com port 443`，而同一时刻 `curl https://github.com` 返回 200、
  `api.github.com` 与资产服务照常可用；`git-receive-pack` 与 `git-upload-pack` 两个 info/refs
  探测都返回 000。本机 `netstat` 显示 7897 正在监听（PID 50820），
  `curl -x http://127.0.0.1:7897 .../info/refs?service=git-receive-pack` 返回 **401**
  （= 通道通了、只是未认证），于是按交接文档那条代理形式
  `git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push`
  一次成功：`8e25140..6fa5c25`（`0cef83f` openpyxl、`8cad588` 关窗退出、`6fa5c25` 本条文档），
  `ls-remote` 回读远程 `refs/heads/codex/unified-gpu-addon` = `6fa5c255b463cfe2762dffbfabb65d2818041e82`。

- 2026-11-06: 快速 ROI 去掉“必须 CUDA”，核心包内置 CPU 推理；检测和 GUI 补一键加装 GPU 扩展。
  **动因**：用户实测发现两件事——后端检测里没有“下载并安装 GPU 包”的入口，而快速 ROI 在没有
  CUDA 包时直接不可用，与原本“CPU 能跑、GPU 加速”的设计不符。方案取“内置 + 加速”：CPU 推理
  所需的权重与 vendored 运行时随核心包分发，装了统一 GPU 扩展且检测到可用 CUDA 设备时自动改走
  CUDA，装不上或没有 GPU 时仍用内置模型跑 CPU。
  **选路实现**（`analysis_core.py`）：新增 `fast_roi_backend(device)`，返回
  `mode/worker_exe/label/reason`——源码运行保持既有 conda 路径并原样转发 device；冻结包
  `auto` 在“GPU worker 存在 + CUDA 探测为真”时走 GPU worker + 扩展内权重，否则走内置权重 +
  `NewLight_Worker.exe` + 核心 torch；显式 `cpu` 永不进 GPU worker；显式设备号在无 CUDA 时抛
  RuntimeError 说明原因，不再静默降级。`fast_roi_cuda_available()` 不用核心 torch 的
  `cuda.is_available()`（那测的是另一个构建），而是让**真正要跑的那个 worker** 执行
  `import torch; print(torch.cuda.is_available())`，按行匹配答案（worker 可能先打印 loader
  噪声，第一行未必是 True——这条是本轮实测后补的），结果按进程缓存。
  **构建输入**：`NewLight_Analysis.spec`（被 git 忽略，只在构建机上存在）的 `slim_excludes`
  不再排除 `timm`/`torchvision`，hiddenimports 补 `timm/torchvision/torchvision.ops/requests/tqdm`；
  权重来源不能依赖 dist（`/rebuild` 会 `rmdir dist`，而 `NeuSuite2p` 原本只随 2.4 GB 扩展分发，
  本机 `E:\WorkSpace\NeuSuite2p` 根本不存在），改为新增
  `tools\stage_neusuite_cpu_source.ps1` 从仓库或 `%ProgramData%\NewLight_Analysis\GPU_Addon_CUDA.zip`
  用 `tar --strip-components 1` 只抽 `GPU_Addon/NeuSuite2p/*` 到不受清理影响的
  `E:\WorkSpace\NewLight_BuildCache\NeuSuite2p`（实测权重 24.6 MB + 运行时 1.8 MB），
  `build_cpu_exe.bat` 每次构建前自动跑它；spec 的 `_resolve_neusuite_cpu_source()` /
  `_resolve_neusuite_runtime_deps()` 找不到就 `SystemExit` 并写出恢复命令。构建环境清单补
  `torchvision=*=cpu*` 与 `timm==1.0.31`（`--no-deps`，否则 pip 会把 conda 的 CPU torch 换成
  CUDA 构建），`setup_newlight_caiman.bat` 末尾断言 `not torch.version.cuda`。
  **本轮抓到的打包级缺陷**：第一次重建 PyInstaller 本身 exit 0，但 CPU 门禁报
  `ModuleNotFoundError: No module named 'timm.models.layers'`。根因不是 timm 没装——`timm` 有
  235 个子模块进了包，而是**经 `datas` 分发的代码不会被静态分析读取**：`block.py` 里那句
  `from timm.models.layers import ...` 发生在运行时，而 `timm/__init__.py` 只导入新位置
  `timm.layers`，弃用别名包永远进不了图。修法是在 spec 里新增
  `_vendored_runtime_hiddenimports()`，AST 扫 `_internal/NeuSuite2p/method/ultralytics` 的全部
  import，落在白名单且构建环境里确实装着的名字一律补进 hiddenimports。实测该函数本轮补 35 个名字，
  其中对照上一版 `Analysis-00.toc` **真正新增的只有 3 个**（`timm.models.layers`/`helpers`/`registry`），
  其余 32 个上一版已在图里，即体积几乎不变的兜底。
  **空场缺陷**（冻结包首次 CPU 端到端跑时暴露）：模型对一张 256×320 空白合成图给出 0 个实例时，
  `workers/run_neusuite_roi.py` 的 `filter_masks_by_area` 走到 `array.reshape(0, -1)` 抛
  `ValueError: cannot reshape array of size 0 into shape (0,newaxis)`，整轮报“后台处理失败”——
  即一片空场会被当成故障而不是 0 个 ROI。补空实例分支返回 `(0,H,W)/[]/[]`，并加 3 条离线用例
  （空输入、过滤后清空、空掩码缩放）。
  **安装包陷阱**：`.iss` 的 Files 段是 `dist\*` + `recursesubdirs`，只排除
  `run*/build*/setup*.bat`、`*.spec`、`*.iss`。实测 `/update-gpu` 会往 dist 里放
  `_internal\GPU_Addon`，dist 从 1,573,845,104 bytes 涨到 5,440,547,123 bytes（扩展本体
  3,866,702,019 bytes），照此打包会把 CPU 核心安装包撑成多 GB。`build_cpu_installer.bat` 现在
  检测到 `dist\NewLight_Analysis\_internal\GPU_Addon` 就 `goto :FAILED`，守卫写进
  `tests/test_release_assets.py`。
  **冻结包实测**（同一棵 dist，构建日志 `rebuild_9.log` 末行 `rebuild_exit=0`，产物 mtime
  14:49:02 晚于 `analysis_core.py` 14:36:25 的改动）：
  未装扩展时 `check_backends.bat /verify-only` 全部门禁 exit 0，新增的 CPU 快速 ROI 门禁
  `CPU fast ROI OK: 2 masks from 96 x 112`（9.7 s）；`_internal/NeuSuite2p` 27,721,283 bytes
  （权重 `segment_model.pt` 25,796,532 bytes）、`_internal/NeuSuite_RuntimeDeps` 2,592,987 bytes、
  `timm`/`torchvision` 目录在盘。冻结 worker 内探测：`cpu_ready=True`、GPU worker `exists=False`、
  `cuda_available=False`、`backend[auto]=cpu`、`backend[cpu]=cpu`、`backend[0]` 抛 RuntimeError；
  `import NewLight_Analysis` 后 `NewLightApp.install_gpu_addon` 与
  `fast_roi_backend_summary` 均为 True（新 GUI 代码确实进了这次的 PYZ）。
  真实数据一张 1200×1000 mean 投影、`image_size=960`：CPU 路径 **208 个 ROI、11.9 s**，
  与构建环境同参数的参考产物**逐像素相同**（208/208、ROI 总像素都是 50,547、差异像素 0、names 一致）。
  装扩展（复用 `%ProgramData%` 缓存、校验 SHA-256 后不下载，解压 21.8 s + 复制 3.6 GB，
  总 50.7 s，exit 0）后再跑：`cuda_available=True`、`backend[auto]=gpu`（worker 指向
  `_internal/GPU_Addon/NewLight_GPU_Worker.exe`）、`backend[cpu]` 仍是 cpu、`backend[0]=gpu device 0`；
  同一张图 auto 跑出 **208 个 ROI、10.2 s**（含 worker 启动，故与 CPU 的 11.9 s 只差 1.7 s，
  不能当作推理加速倍数引用）。GPU 与 CPU 产物对照：ROI 总像素 50,557 vs 50,547（+0.02%），
  203/208 个掩码逐像素相同，5 个低置信度（0.27–0.40）掩码差几像素，16 个索引次序不同
  （并列分数的排序差异，每个 CPU 掩码都能在 GPU 结果里找到 IoU=1.000 的对应项）。
  装好后 `/verify-only` 依旧全绿（DeepCAD-RT 也回到 `NVIDIA GeForce RTX 4080` OK）。
  **回归**：`python -m pytest tests -q` = `1 failed, 400 passed, 15 subtests passed in 22.34s`，
  唯一失败仍是 `newlight_cpu` 测试解释器缺 `torch` 的既有环境问题（`test_caiman_headless`）。
  本轮新增守卫共 10 条（`git diff 3fa52dd..HEAD -- tests/` 逐条数过）：spec 扫描 4 条
  （含“扫描必须真的接进 hiddenimports”）、快速 ROI 空实例 3 条、CUDA 探测 2 条
  （容忍 loader 噪声、只起一次子进程并缓存）、安装包不含 GPU 扩展 1 条。
  `machine_setup` 的两处文案是直接改文字（不再声称快速 ROI 需要 CUDA），没有配测试。
  **体积**：安装包 441,257,706 → 473,093,798 bytes（+31,836,092，+7.2%），即“内置 CPU 推理”
  这一能力的真实代价。仍未覆盖的路径照旧：提升到 Program Files 的安装（本机没有已安装副本），
  验证都在 Inno 逐字节复制的那棵 onedir 树上做；GUI 里手点“安装 GPU 扩展”按钮与“快速 ROI”面板
  的实际点击留给用户验收。
  推送：`curl https://github.com` 返回 000，但
  `.../NewLight_Analysis.git/info/refs?service=git-receive-pack` 返回 401（通道通、只是未认证），
  同时 `api.github.com` 200、`uploads.github.com` 302；`git fetch` 直接成功
  （`local_ahead=4 remote_ahead=0`，远程没被网页端提交领先），
  `git push origin HEAD:codex/unified-gpu-addon` 第一次仍
  `Failed to connect to github.com port 443 after 21097 ms`，**第二次重试即成功**：
  `aae63a2..3f8044b`（`3fa52dd` 后端选路与内置 CPU 路径、`c0ea7e7` 探测容噪与三项守卫、
  `7c5b111` 空场修复、`3f8044b` 本条文档），`ls-remote` 回读
  `refs/heads/codex/unified-gpu-addon` = `3f8044b1e7725abcd2b3ba62c3432b6c8ed2c60f`。
  发布：产物 `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` 473,093,798 bytes、SHA-256
  `462090f12160c7d483b925675a70d94b01a8d07a032016ca5fd4d19ea8848328`（ISCC
  `Successful compile (207.562 sec)`；打包前 dist 已清掉 `_internal\GPU_Addon`，
  所以安装包守卫走的是“目录不存在→放行”这一支，拦截那一支靠
  `tests/test_release_assets.py` 断言顺序与 `goto :FAILED`）。临时名
  `NewLight_Analysis_Core_Setup_v1.0.1.exe.pending3f8044b` 的上传踩了一次坑：**后台**跑 curl 把
  473,093,798 bytes 全传了（`_spike/upload_1.log`：`upload_http=404 seconds=133.688565
  uploaded=473093798`）但最终响应 404，资产 716257479 停在 `state=starter`
  （07:08:00Z 建好记录，size 已写成 473093798 但内容不可下载）；对该 starter 资产 PUT 补传
  返回 **404**（0.71 秒、`uploaded_bytes=0`），于是 DELETE 它拿到 204，改**前台**重跑同一条 POST
  → **201**（07:10:05Z→07:12:11Z，125.47 秒传完 473,093,798 bytes ≈3.77 MB/s，新资产
  **716263532**，GitHub digest `sha256:462090f1…8848328` 与本地 `sha256sum` 逐字符一致）→
  删除旧资产 708086752 返回 204 → `PATCH` 回正式名返回 200 → 回读 Release `v1.0.1`
  （id 364821243）只剩 1 个资产 716263532、size 473,093,798、state uploaded、
  `updated_at 2026-11-06T07:12:30Z` → 公开链接 `Range: bytes=0-0` 走 302 后拿到 **206** 且
  `Content-Range: bytes 0-0/473093798`，证明线上服务的是本次新包。

- 2026-11-06: GPU 扩展的 cv2 写死了构建机路径，别的机器上快速 ROI 报"recursion detected"；扩展 zip 改成相对定位重发，核心包在起 worker 前自愈。
  **动因**：用户贴出已安装副本的失败日志——任务流里"快速 ROI 分割（自适应拟合）"后台处理失败，异常前面把一长串
  `sys.path` 打印了出来，末行是 `ImportError: ERROR: recursion is detected during loading of "cv2" binary
  extensions. Check OpenCV installation.`，并问这个报错是为什么、运行日志目前输出在哪里。
  **根因**：统一 GPU 扩展 2026-08-04 从 `D:/anaconda3/envs/caiman_latest` 冻结，`GPU_Addon/cv2/config.py` 的
  `BINARIES_PATHS` 和 `GPU_Addon/cv2/config-3.11.py` 的 `PYTHON_EXTENSIONS_PATHS` 里留着这台构建机的绝对路径。
  OpenCV 的 `bootstrap()` 会把 `PYTHON_EXTENSIONS_PATHS` 插进 `sys.path`、`sys.modules.pop("cv2")` 后重新导入包
  自身，于是第二次进 `cv2/__init__.py` 撞上它自己的递归守卫——那串 `sys.path` 正是 bootstrap 打印的。用户机器上
  没有 `D:\anaconda3`，所以这条只在别的机器上复现。可重定位的写法是
  `LOADER_DIR = os.path.dirname(os.path.abspath(os.path.realpath(__file__)))`（173 B / 187 B；泄漏版是 126/163
  或 116/156 B）。
  **验证盲区**：扩展在本机"能用"是假象，读 `cv2._native.__file__` 而不是 `cv2.__file__` 才看得出来。出厂 loader
  探测 0.8 秒 exit 0、`bundled:true`、binary 在 `..._internal\GPU_Addon\cv2\python-3.11\...`；把 loader 换回
  2026-08-04 发布那份，探测同样 0.3 秒 exit 0，却 `bundled:false`、binary =
  `D:\anaconda3/envs/caiman_latest/Lib/site-packages/cv2\python-3.11\cv2.cp311-win_amd64.pyd`，即加载的是 anaconda
  那份 pyd；再把构建目录改名（模拟干净机器），同一探测 0.3 秒 exit 1 并打印用户那条 ImportError。
  `check_backends.bat /verify-only` 的 GPU ROI 闸门只跑 `run_neusuite_roi.py --help`，而 cv2 是
  `resize_instance_masks` 里懒导入的，绿灯证明不了 cv2 能加载——这就是上一版带着泄漏发出去的原因。
  **修复（提交 `9a6ecd0`，两层，按用户选的方案）**：① 重发扩展 zip——`rewrite_zip.py` 只重写 `cv2/config.py` 与
  `cv2/config-3.11.py` 两个条目，其余条目原样搬运，产出 part01 1,500,000,000 B `e8e361ff…`（未变，没重传）+
  part02 1,080,860,596 B `7f733c90…`，合并整包 2,580,860,596 B `a5252a41…`；`gpu_addon_manifest.json` 升 2.0.1 并写明
  "the cv2 loader configs are LOADER_DIR-relative"。② 核心包自愈——新增 `tools/patch_frozen_cv2.py`（7,170 B），
  `machine_setup.py` 经 `GPU_CV2_PATCH_TOOL` + `runpy` 在 `inspect_gpu_addon` 与 `ensure_gpu_addon` 的"下载后"和
  "已存在"两处调 `ensure_gpu_addon_cv2_portable()`，`analysis_core.py` 又在 `cuda_status`、`run_conda_worker`、
  `fast_roi_backend` 之前各补一道，所以旧扩展装在机器上无需重装就能被修好。修复动作写进
  `%ProgramData%\NewLight_Analysis\setup_progress.log`，实测留下 `2026-11-06 16:59:24` 与 `16:59:32` 两行
  `已修复 GPU 扩展的 OpenCV 加载配置：2 个文件改为相对路径。`
  **实测（7 臂，`measure_final.log`；从第 7 次重建的干净 dist 解包新扩展，13.3 秒）**：前三臂用扩展 worker 直跑探测——
  出厂 loader（exit 0 / `bundled:true`）、"loader 指向不存在的构建目录"（exit 1 / 复现用户 ImportError）、
  2026-08-04 那份 loader（exit 0 / `bundled:false` / 加载 anaconda pyd），证明报错与修复只由 loader 决定。后三臂走
  冻结核心的快速 ROI：出厂态无需修复，26 masks、18,188 ROI 像素、7.16 秒；"loader 缺失"臂 126 B→173 B、
  163 B→187 B 自愈后同 26 masks / 18,188 像素、6.84 秒；2026-08-04 泄漏臂 116 B→173 B、156 B→187 B 自愈后同
  26 masks / 18,188 像素、6.73 秒——数值逐位一致，说明自愈只动路径不动推理。第七臂用出厂 loader 直跑扩展 ROI 任务
  5.3 秒，`SUMMARY {"roi_count": 26, "raw_instance_count": 28}`，参数与核心 argv 对齐（`--image-size 960
  --confidence 0.25 --candidate-confidence 0.05 --iou 0.70 --min-area 20 --max-area 4000 --device 0`）。设备令牌必须
  是 `0`：`fast_roi_backend()` 原样转发用户令牌，`gpu` 不是 ultralytics/torch 的有效令牌，我第一版脚本写
  `--device gpu` 是脚本的错、不是包的错。
  **重建（第 7 次）**：`build_cpu_installer.bat /rebuild` → `rebuild7.log`：
  `[NewLight] vendored fast ROI runtime -> 35 extra hidden imports`，包内闸门 CPU 导入 / Excel 导出
  （`['Experiment Info', 'ROI Statistics']`）/ CPU 快速 ROI（`2 masks from 96 x 112`）/ CaImAn 1.13.1 全绿，GPU 两项
  按"未装扩展→打印提示并跳过"；Inno `Successful compile (155.828 sec)`，产物
  `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` 473,099,850 bytes、SHA-256 `8d15b156e0977e99699e45ea397b4304d95ec9232f264568b6186d50293be8bb`。
  进包校验：`_internal\tools\patch_frozen_cv2.py` 7,170 B `ae0132ed3c0922183bb9270a0d4282407ca4af6b1c7826a3f3628940da8995b0`、
  `_internal\gpu_addon_manifest.json` 793 B `0e5b13dd52b79369c5827d4ab142646b05ae21202a19b1edd41165f6ed141ede`，
  与仓库同名文件逐字节一致。坑：在 Git Bash 里跑 `cmd /c build_cpu_installer.bat /rebuild`，MSYS 会把 `/rebuild`
  转换成 `D:/Git/rebuild`，构建照样"成功"但产物按字节与上一版相同，等于白跑一次；改成批处理 `run_rebuild.bat`
  前台调用才真的重建。收尾 dist 1,573,863,221 B 且无 `_internal\GPU_Addon`。
  **装扩展后的实机校验**：`run_verify.bat`（先 `cd /d` 进 dist 再 `call check_backends.bat /verify-only`，同样是为了
  躲开 Git Bash 把 `/verify-only` 改写成 `D:/Git/verify-only`）17:00:17.50→17:00:37.19 全绿，
  `Verification exit code: 0`、`WRAPPER_EXIT=0`，GPU 两臂不再是跳过：`NeuSuite fast ROI GPU worker OK.`、
  `NVIDIA GeForce RTX 4080` + `DeepCAD-RT CUDA worker OK.`。
  **发布（入口和顺序都有讲究）**：api.github.com 的 `POST /releases/{id}/assets?name=` 现在立刻返回 404——不是权限
  问题（token 正常，`X-OAuth-Scopes: gist, repo, workflow`，该 release `permissions.push/admin` 为真，对现有资产
  PATCH 200、DELETE 204），404 只花 0.5 秒且 `size_upload=5`，说明这个上传入口本身已经死了；可用入口是 release
  载荷里的 `upload_url`（`uploads.github.com`），实测还快 2–10 倍。先用一个 5 字节探针资产验证它返回 201、随即
  DELETE 拿到 204（无残留），再上真包：安装包资产 **716564552** 201，67.16 秒传 473,099,850 B ≈7.04 MB/s，GitHub
  digest 与本地 `sha256sum` 逐字符一致 → DELETE 旧资产 716263532（204）→ `PATCH` 回正式名
  `NewLight_Analysis_Core_Setup_v1.0.1.exe`（200）→ 公开链接 `Range: bytes=0-0` 经 302 拿到 **206** 且
  `Content-Range: bytes 0-0/473099850`。然后 part02 资产 **716569287** 201，173.55 秒传 1,080,860,596 B
  ≈6.23 MB/s，digest 一致 → DELETE 旧 501133721（204）→ `PATCH` 回 `GPU_Addon_CUDA.zip.part02`（200）→
  `Range: bytes=0-0` 经 302 **206**、`Content-Range: bytes 0-0/1080860596`；part01（501132214，`e8e361ff…`）没变所以
  没碰。顺序必须"先安装包、后 part02"：新核心 2.0.1 清单期望 part02 = `7f733c90…`，而 `%ProgramData%` 里缓存的旧整包
  是 `2b2aec07…`（2,580,860,592 B），不一致时新核心打印 `缓存与清单不一致，将重新下载并覆盖。` 并重下两段；反过来先换
  part02、用户还拿着老核心，就会被老核心 `GPU 扩展分段 2 SHA-256 校验失败，已拒绝安装。` 挡在门外。回读：Release
  `gpu-addon-v1`（id 364711161）2 个资产、Release `v1.0.1`（id 364821243）1 个资产，包内清单的两个分段 digest 与线上
  资产 digest MATCH，所以全新安装拿到的是"字节可验证的可重定位扩展"。
  **回归**：离线全套 `1 failed, 420 passed, 2 skipped, 15 subtests passed in 16.42s`。新增
  `tests/test_gpu_addon_cv2_selfheal.py` 26 项，含 `test_manifest_points_at_a_republishable_portable_archive()`
  断言清单不再指向泄漏整包 `2b2aec07e6066295f29cb0672de98199331eeed654cc7b019f8bbb30d5823cb2`；
  `tests/test_fast_roi_build_scripts.py` 里对 `build_full_exe.bat` 的断言改成
  `pytest.skip("build_full_exe.bat is ignored by git and only exists on build machines")`。唯一失败仍是既有环境问题：
  `tests/test_caiman_headless.py::test_caiman_version_uses_bundled_release_without_git_or_package_directory` 在
  `newlight_cpu` 里 `ModuleNotFoundError: No module named 'torch'`（该环境没装 torch，与本轮改动无关）。
  **推送**：代码提交 `9a6ecd0`；本条文档先作为 `fcac2c3` 提交并推送，推送结果补在紧随其后的
  docs 提交里（那个提交号不再自引用，避免循环）。直连前四次都失败——`ls-remote` 两次
  `Recv failure: Connection was reset`、`push` 两次 `Failed to connect to github.com port 443 after 21090 /
  21104 ms`，而同一时刻 `https://api.github.com` 返回 200（20.205.243.168）、`https://uploads.github.com` 返回
  302，发布链路照常可用，即本机 `github.com` 与 `api.github.com` 分裂。代理这条路当时也不通：注册表
  `ProxyEnable=0x0`、`ProxyServer=127.0.0.1:7897`，而 7897 没有在监听；探测的 13 个常见代理端口
  （7890/7897/7898/1080/10808/10809/8118/8888 等）`curl -x` 全部返回 000。写完文档提交后**第五次直连重试即成功**：
  `954b590..fcac2c3 HEAD -> codex/unified-gpu-addon`（`9a6ecd0` cv2 泄漏修复 + `fcac2c3` 本条文档），
  `ls-remote` 回读远程 `refs/heads/codex/unified-gpu-addon` = `fcac2c34aaa800b23bfd84c67b61c9b6e41cd004`，与本地
  `git rev-parse HEAD` 一致，`git push` 前没有 `fetch`/`rebase`，说明远程没被网页端提交领先。
  结论照旧：`github.com` 抖动时先重试，别急着改远程 URL 或找代理端口。
- 2026-12-15: 新增两种"只动时间轴"的视频均值处理——`时间 Bin 均值` 与 `时间滑动平均`。
  **动因**：用户要求"增加对视频数据求 bin 的功能，这个 bin 不调节空间大小只做时间求 bin，同时增加对图像的
  滑动平均功能。即增加视频数据的图像均值，和滑动均值两种视频均值处理方式"。此前预处理面板里的平滑项
  （高斯、中值）都只在帧内做空间滤波，时间轴上没有任何降噪声手段，而时间维求 bin 恰好是双光子提信噪比的常用做法。
  **口径（先定判据再写代码）**：① Bin 均值只压缩帧数，`H/W` 与像素网格一个字节都不动，输出帧数
  `⌈T/bin⌉`，末尾残帧按实际帧数求均值；② 滑动平均保形（帧数、尺寸、帧率都不变），窗口
  `[t-⌊(w-1)/2⌋, t-⌊(w-1)/2⌋+w-1]`，奇数严格居中、偶数在当前帧之后多取一帧，**边界用最近帧复制而不是补零**
  （补零会把首尾若干帧做暗，那是画法的便利、不是数据的物理）；③ Bin 之后凡是"帧"为单位的协议项都必须换算，
  否则界面里留着旧帧号，下一次手动分析就读到越界或错位的窗口——换算规则取保守侧：**只保留完全落在原区间内的
  bin**（左端向上取整、右端向下取整），帧率除以 bin，浏览帧号与刺激触发帧映射到所在的 bin。
  **实测（`E:/WorkSpace/NewLight_BuildCache/time_mean_check/verify_time_mean.py` → `verify.log`，
  输入 `example/2CAFE.avi`，800×500×500 float32 @10 Hz）**：bin=4 输出 `(200, 500, 500)`、
  `spatial_unchanged=True`、与独立参考实现 `max|out-reference|=0`，全局均值 24.878334→24.878334
  （相对误差 0.000e+00），每组帧均值的最大偏差 3.815e-06。降噪幅度不用 MAD 二阶差分估计器：这段 8-bit MJPG
  的量化与压缩噪声是时间相关的，同一条估计器在 bin4 上给 1.00×、在 slide5 上给 5.00×，两个都对不上理论的
  2.00×/2.24×，所以改成**已知噪声注入法**——注入 σ=2.0 灰度白噪声后与"无噪数据的同法处理"对比，
  bin4 残留误差 1.0002（理论 2/√4=1.0000，实测降噪 2.00×），slide5 残留 0.8963（理论 2/√5=0.8944，
  实测 2.23×）。滑动平均：形状保持、`max|out-reference|=0`、窗口=1 恒等；边界复制的实际效果是 frame0 亮度
  24.9692→24.3874（比 0.9767，差异来自数据本身开头在爬升），而同一点用零填充卷积会得到 8.40 对原值 14.00
  （约 40% 暗化），证实不会产生暗边缘帧。代价量化在案：ROI(150:250,150:250) 在共享基线下的 dF/F，
  std raw 0.15687 / bin4 0.11046 / slide5 0.09887，peak-to-peak 0.71910 → 0.50824（bin4）→ 0.45419（slide5），
  即两种时间平滑都会压平快钙瞬变，这条写进了面板说明而不是藏在实现里。协议换算实跑
  （T=800, fs=10, 无效 30+15, 基线 100+250, 浏览帧 437, 触发 [98,99,100,555,799], bin=4）→
  (200, 2.5 Hz, 8+4, 基线 25+62, 109, [24,25,138,199])；有效时长 75.500→75.200 s、基线窗 25.000→24.800 s，
  误差都小于一个 bin 的 0.40 s。下游 `baseline_from_frames`/`compute_projection`/`extract_traces` 在 bin 后
  的短片上照常工作（traces=(200,1)，行数=bin 数；均值投影仍 (500,500)）。耗时（CPU，newlight_cpu）：
  bin4 0.44 s（453 Mvox/s）、slide5 1.33 s（150 Mvox/s），800×500×500。交付件读回：
  `2CAFE_bin4_fs2.5Hz.avi` 帧数 200/fps 2.5000/codec MJPG/500×500，`2CAFE_slide5_fs10Hz.avi`
  帧数 800/fps 10.0000，TIFF 页数 800 与 200、页形状 (500,500) float32。
  **实现**：`analysis_core.py` 新增 `temporal_bin_mean_movie`、`frame_moving_average_movie`（两个都是逐组/滑窗
  float64 累加，额外内存一帧，不写 GPU 分支——瓶颈是内存带宽）、`time_bin_frame_bounds`、
  `remap_protocol_for_time_bin`（返回换算后的协议与逐条中文说明）；`ui_text_zh.PREPROCESS_PANEL_SPECS` 在
  "中值滤波"之后插入 `temporal_bin_mean`（默认 Bin 帧数 4）和 `frame_moving_average`（默认窗口 5），侧栏按钮由既有
  注册表循环自动生成；`NewLight_Analysis.py` 的 `apply_movie_operation` 增加关键字 `protocol_adapter=None`
  （不传时行为逐字节不变），在 worker 里先用适配器换算窗口再算基线与投影，`finish` 里调新方法
  `apply_protocol_values` 把帧率/无效帧/基线/浏览帧/触发帧写回面板与 state 并打日志；
  `workflow_core.SUPPORTED_FUNCTIONS` 加入两个 id，所以这两步能进保存的工作流并在别的数据上重放。
  **判据**：新增 `tests/test_time_mean.py` 19 项（数值精确性对照独立参考实现、形状与恒等、边界不暗化、
  bin 边界换算的枚举用例、协议换算、两条面板分派、`apply_movie_operation` 真的用换算后的窗口算基线、
  `apply_protocol_values` 写回面板、工作流往返）；`tests/test_chinese_localization.py` 面板计数 12→14 并断言
  两条新说明里的关键句；`tests/test_workflow_gui.py::ACTION_VALUES` 补两项，使白名单里每个函数都被参数捕获测试覆盖。
  **回归**：同一解释器（`newlight_cpu`）跑了两次，第一次 `1 failed, 442 passed, 2 skipped, 15 subtests
  passed in 21.26s`，第二次 `1 failed, 444 passed, 15 subtests passed in 22.64s`；差的那 2 项全来自
  `tests/test_auto_crop_gui.py`，它的 `setUp` 在 Tk 建不出窗口时 `skipTest`，本机 tcl 库残缺
  （单独跑该文件报 `Tk is unavailable: couldn't read file
  "C:/Users/Azu/.conda/envs/newlight_cpu/Library/lib/tcl8.6/auto.tcl": no such file or directory`，
  同一次跑出 `3 passed, 1 skipped`），所以 skip 条数在 0～2 之间浮动，属既有环境条目、不由本轮引入。
  唯一失败仍是
  `tests/test_caiman_headless.py::test_caiman_version_uses_bundled_release_without_git_or_package_directory`
  在 `newlight_cpu` 里 `ModuleNotFoundError: No module named 'torch'`，与本轮无关。
  **待办**：装机版还看不到这两个按钮——核心要第 8 次 PyInstaller 重建并替换安装包资产；上一轮那个
  "`check_backends.bat` 下载 GPU 扩展时 SSL EOF 直接退出，是否把 `_download_to` 加固成重试+Range 续传+
  api.github.com 资产端点回退"的问题还没定，若要修建议并进同一次重建，免得连着换两次安装包。
  **推送**：`48728a9` 第一次 `git push origin HEAD:codex/unified-gpu-addon` 报
  `Failed to connect to github.com port 443 after 21112 ms`，同一时刻 `curl https://github.com` 返回 000
  而 `api.github.com` 返回 200，`netstat` 里 7890/7897 都没监听、注册表 `ProxyEnable=0x0`；
  第二次直连重试即成功（`5eac85b..48728a9`），`git ls-remote` 回读
  `48728a9ba88bc79c16b6b948098efdc2f36bb80b` 与本地 HEAD 一致——又一次是 github.com 与 api.github.com
  分裂，先重试而不是急着找代理端口。
- 2026-12-15: 把 GPU 扩展下载改成"断了能接着下"——重试 + `Range` 续传 + `api.github.com` 资产端点回退。
  **动因**：用户截图里 `check_backends.bat` 停在 `缓存与清单不一致，将重新下载并覆盖。` 就直接退出，
  没有任何错误。机制是旧的 `machine_setup._download_to` 只 `urlopen` 一次、以 `"wb"` 落盘，
  而 `ensure_gpu_addon` 的 `finally` 无条件删掉所有分段，所以 1.5 GB 的分段遇到一次
  `WinError 10054` / SSL EOF 就全丢，下次从 0 重来，日志里连原因都没有。用户拍板"先修下载再重建"。
  **口径**：只有连接级失败才重试（`ConnectionResetError`、`socket.timeout`/`TimeoutError`、
  `http.client.IncompleteRead`/`RemoteDisconnected`、`URLError` 包装的以上各类，以及
  408/425/429/500/502/503/504），磁盘满 / 无权限 / 路径过长 / 文件不存在归为永久错误直接抛出——
  机器自己的毛病不该烧重试预算；403 这类被明确拒绝的请求不重试。续传的判据是**服务端实际收到的
  `Range` 头**，不是我推算的偏移量。
  **实现**：`_download_to` 默认 6 次、退避 2→4→8→16→30 s 封顶；每次以 `"ab"` 从已有字节续传并带
  `Range: bytes=N-`，用 `Content-Range` 的总长判断是否被静默截断，服务端忽略 Range 返回 200 时
  从 0 重下并说明，416 表示本地比远端长则删缓存重开；带 `expected_hash` 时下完即校验，前缀不符
  丢弃该段并干净重下一次（`续传前缀与清单不符`）；第一次连接级失败后改走
  `api.github.com/repos/…/releases/assets/{id}`（`Accept: application/octet-stream`），
  解析结果缓存在 `_ASSET_ENDPOINT_CACHE`。真下不完时抛 `DownloadExhaustedError`，消息写清保留了多少
  字节、文件路径、下次运行会续传；`_describe_setup_error` 对 SSL EOF 追加"这是 TLS 连接被中途切断，
  程序会重试并从已下载的字节续传"。`ensure_gpu_addon` 失败路径不再删分段，改为打印
  `保留分段缓存 …（大小）用于下次断点续传；不需要时删除 … 即可释放空间`，合并出的临时包才删；
  合并包与单文件路径都补了 SHA-256 复核，不符即删缓存并返回失败。
  **踩过的坑**：`attempts: int = DOWNLOAD_ATTEMPTS` 和 `sleep: Callable = time.sleep` 这类默认参数在
  import 时绑定，monkeypatch 模块常量和 `time.sleep` 全都无效，集成测试因此真跑了 2+4+8+16+30 s 的退避
  （单测 61 s）。改成 `None` 哨兵、调用时才解析，测试套件回到 6.29 s。
  **判据**：新增 `tests/test_download_resume.py` 26 项，全部走真实 socket——本地
  `ThreadingHTTPServer` 故意截断响应体、忽略 `Range`、返回固定错误码，断言的是服务器**收到**的
  `Range` 头（截断后第一次续传是 `bytes=75000-`）、命中次数、落盘字节，以及接缝逐字节等值；
  端到端那条验证失败的 `ensure_gpu_addon` 会留下 `.part01`，第二次从 `bytes={stalled}-` 接上、装成、
  删分段、缓存里只剩 digest 正确的合并包。本轮复跑 `26 passed in 6.29s`。
  **线上链路的实测**（`E:/WorkSpace/NewLight_BuildCache/download_resume_check/`）：浏览器端点带
  `Range: bytes=0-4095` 返回 **206**、`Content-Range: bytes 0-4095/1500000000`、`Accept-Ranges: bytes`；
  `release_asset_api_url` 把清单 URL 解析成资产 id `501132214`（与已发布的 part01 id 一致）且缓存命中即时；
  同一时刻 `github.com` 那条 1 MiB Range 请求连 6 次全失败
  （`WinError 10054` ×3、`WinError 10060` ×2、`RemoteDisconnected` ×1）而 `api.github.com` 正常服务——
  即两条主机确实各自独立地挂，这正是回退存在的理由。
- 2026-12-15: 第 8 次重建 CPU 核心并替换线上安装包，让装机版拿到时间均值与加固下载器。
  **重建**：Git Bash 里 `cmd /c "build_cpu_installer.bat /rebuild"`（整条命令加引号才不会被
  MSYS 把 `/rebuild` 改成 `D:/Git/rebuild`；日志确认 `Running PyInstaller...` 真的跑了）
  → `rebuild8.log`：构建环境 `.conda_envs\newlight_caiman`（Python 3.11.15 + PyInstaller 6.21.0），
  依赖探测 18 项全 OK，`Building COLLECT ... completed successfully` 在 310,605 ms，
  批处理自带的 `/verify-only` 闸门 `Verification exit code: 0`，Inno
  `Successful compile (203.563 sec)`。产物
  `Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` **473,152,520 bytes**、
  SHA-256 `be99afe0f884f41fa4a6cafbd074964baf282ce7d72269c889d17f6670758a61`
  （第 7 次那份 473,099,850 B / `8d15b156…`，+52,670 字节；模型权重一概没变）。
  dist `1,573,907,854 bytes`、无 `_internal\GPU_Addon`、手册 887,222 B 在位、
  包内 `check_backends.bat` 与仓库逐字节一致。既有告警两条不变：
  `Hidden import 'seaborn' not found`（spec 里列了、构建环境没装，除 spec 外无人 import）与
  `torch.utils.tensorboard` 子模块收集失败（无 tensorboard），都不影响五项闸门。
  **静态进包核对**（`rebuild8_check\verify_frozen_payload.py` → `frozen_payload.log`）：
  用 `PyInstaller.archive.readers.CArchiveReader` 打开 exe，`PYZ.pyz` 有 9,121 个模块；
  逐模块抽出 code 对象、递归收集 `co_consts`/`co_names` 后做子串匹配（`extract()` 返回的是
  code 对象而不是 .pyc 字节，f-string 还会被拆成多段字面量，所以只能这么比）——
  `machine_setup` 9/9、`ui_text_zh` 2/2、`analysis_core` 4/4、`NewLight_Analysis` 2/2、
  `workflow_core` 2/2 全命中，对照组 `ensure_gpu_addon_cv2_portable` / `patch_frozen_cv2`
  也在（证明探针能分辨，而不是恒真）；散落文件 `_internal\gpu_addon_manifest.json` 793 B、
  `_internal\tools\patch_frozen_cv2.py` 7,170 B 与仓库同名文件逐字节相同。
  **运行时核对**（走包内 `_internal\NewLight_Worker.exe -c`，`frozen_runtime.log`）：
  `PREPROCESS_PANEL_SPECS` 计数 **14**，`median_filter` 之后依次是
  `temporal_bin_mean`、`frame_moving_average`、`background_subtract`，标签分别是
  "时间 Bin 均值"（默认 `bin_frames=4`）与"时间滑动平均"（默认 `window=5`），
  两个 id 都在 `workflow_core.SUPPORTED_FUNCTIONS`；`_download_to` 的签名带 `None` 哨兵
  （`attempts/base/cap/sleep` 调用时才解析），`attempts=6 base=2.0 cap=30.0 timeout=300
  reserve=536,870,912`，`ConnectionResetError`/SSL-EOF `URLError` 判为可重试、
  `OSError(28)` 判为不可重试，`release_asset_api_url` 在冻结环境里照样解析出资产 id `501132214`。
  **冻结二进制下的续传实测**（`verify_frozen_resume.py` → `frozen_resume.log`，本地
  故意截断的 HTTP 服务器，20,000,000 字节、前 2 次只给 1/5 就断开）：服务器实际收到的
  `Range` 是 `[None, bytes=4000000-, bytes=7200000-]`，命中 3 次，落盘与源逐字节相等、
  SHA-256 校验通过；截断预算耗尽的那次保留 9,760,000 字节，异常文本里写明字节数与文件路径。
  **一个会骗人的坑**：`_internal` 里确实有 `machine_setup.py`（与仓库同 SHA-256
  `5c2c6460…`），`machine_setup.__file__` 就指向它——但给它追加 `QODER_HOTPATCH_SENTINEL`
  后冻结 worker 再 import 仍取不到，**加载的是 PYZ 里的副本**，改散落 .py 对装机版无效，
  必须重建（实验后已按 sha256 还原）。
  **发布**：见下一条。

- 2026-12-15: 第 8 次重建的资产替换上线——卡住的原因是我自己的上传方式，不是网络。
  **卡住的现象**：urllib 流式 POST 连失败两次，都在同一位置——`469,762,048/473,152,520`
  字节、`737.2 s` 与 `749.9 s`、`0.60/0.61 MB/s`，随后 `HTTP 400 Bad Request`。
  两次都是传到 ~99.3%、耗时都卡在 12.5 分钟上下，所以是系统性的而不是抖动；
  旧资产 `716564552` 全程没动，线上仍是第 7 次那份。
  **对照实测（三条，都跑过）**：① 本机上行本身没被限——60 MiB POST 到
  `speed.cloudflare.com/__up` 用 `7.74 s`、`8,126,153 B/s`；② 同一个 GitHub 上传入口换
  curl 就快——`uploads.github.com/.../releases/364821243/assets` 两次 60 MiB `201`，
  `11.20 s / 5,614,979 B/s` 与 `9.54 s / 6,595,387 B/s`（两条 `http_version` 都是 1.1，
  所以不是 HTTP/2 的功劳；测试资产 `883282934`、`883283524` 随后各 `DELETE → 204`）；
  ③ 473 MB 正式上传也走 curl：`201`、`36.71 s`、`12,890,626 B/s`。
  **结论**：慢在 urllib 传文件体的方式。`http.client.send()` 对可 `read()` 的 body 按
  8 KiB 一块 `sock.sendall` 且不关 Nagle，这条链路上一块几乎一个来回（8192 B / 0.6 MB/s
  ≈ 13 ms/块）；curl 在同一个入口、同一个尺寸上快 10~20 倍（上面 ② 是实测），所以改成走 curl。
  至于那个 400 到底是不是 GitHub 上传前端的时长上限——**这是推断，没验证**：473 MB 在
  0.6 MB/s 下必然要 790 s，而两次都在 ~750 s 处收到 400；换成 curl 37 s 完成后不再复现，
  也就没有再花一次上传去证它的必要。修客户端比求网络快有效。
  旁注：为排除"是我数错了字节"写的本地回环对照 `rebuild8_check\verify_upload_body.py`
  自己反倒报 `ConnectionAbortedError [WinError 10053]`（9 MiB POST 到 127.0.0.1 都被中止），
  说明这条机器上 urllib 的大 POST 路径本身就不稳；换 curl 后这条不再是关键路径，没继续追。
  **实现改动**（`rebuild8_check\publish_core_asset.py`）：`upload_file` 改为
  `subprocess.run([curl, "-K", "-", ...])`，**带 token 的 header 走 stdin 的配置脚本而不是
  argv**（argv 会被别的进程读到），`data-binary @` 让 curl 自己算 Content-Length 并流式读盘；
  失败时打印 curl 退出码、`-w` 统计与响应体，并在**删旧资产之前**就 `SystemExit`，
  所以任何一次失败都不会把线上安装包弄成半条命状态。
  **换资产流水（全绿）**：5 字节探针 `POST → 201 id=883287660`、`DELETE → 204`；
  正式上传 `201 id=883287747 name=NewLight_Analysis_Core_Setup_v1.0.3.exe size=473,152,520`；
  GitHub 记的 `digest=sha256:be99afe0f884f41fa4a6cafbd074964baf282ce7d72269c889d17f6670758a61`
  与本地 SHA-256 逐字符相同；`DELETE` 旧 `716564552 → 204`；
  `PATCH` 回发布名 `NewLight_Analysis_Core_Setup_v1.0.1.exe → 200`（label 记了重建日期与
  digest 前 12 位）；该 release 现在只有这一条资产，没有残留 starter；
  公网链接 `Range: bytes=0-0` → **206** `bytes 0-0/473152520`，final host
  `release-assets.githubusercontent.com`，即 `releases/download/v1.0.1/…exe` 这个文档里
  在用的地址现在给的是第 8 次的字节。
  **仍未上线的一条**：`229ad39`（把"下载卡住"从"文件操作失败"改判为"网络超时"）只在仓库里，
  **不在这份安装包内**——它只是报错文案，不影响下载行为，搭下一次重建即可。
  **换完之后的字节级复核**（`rebuild8_check\verify_live_bytes.py`）：对线上地址按
  `Range` 取三段——头 8 KiB、中间 8 KiB（`bytes=236000000-236008191`）、尾 4 KiB
  （`bytes=473148424-473152519`），与本地 `Output\...v1.0.3.exe` 同偏移逐字节比较，
  **三段全等、`Content-Range` 总长都报 473,152,520**。这一段是因为 `github.com` 在发布后
  又超时（`WinError 10060`）才补的：脚本按下载器同款口径两条路都试（浏览器端点 +
  `api.github.com` 资产端点 `Accept: application/octet-stream`），实际由 **api 端点**服务，
  并且只认 `status==206` 才读 body——200 会把 473 MB 拉进内存。
- 2026-12-15: 操作缓存文件夹落地（每步按序存无损 BigTIFF），并把 DeepCAD-RT 从"只叠显示层"改成"所见即所处理"。
  **动因**：用户两条诉求其实是一件事——① "当前的降噪功能和滑动求bin功能不能一起使用，我希望滑动bin的功能，
  也能和之前的程序一样对于降噪之后的视频直接处理"；② "专门做一个缓存用文件夹，输入视频后所有的操作都按序
  对应运行情况的记录，保存为缓存，所有的显示都是按最后一个缓存视频作为当前，并对其进行再操作"。
  我第一轮问的是"降噪什么时候进数据"，这是错的问题；缓存才是 agreed 的口径，降噪进数据只是它的一条推论。
  **根因（结构问题，不是缺 UI 拦截）**：DeepCAD-RT 过去只活在渲染层——`display_image_for_render` 用
  `core.blend_images(img, denoised_movie[frame], weight)`、`converted_color_image` 按通道混合，而
  `apply_movie_operation.worker` 读的是 `self.state.movie` / `self.channel_movies()` 原值，`finish` 还调
  `clear_deepcad_cache()` 且没有任何环节把降噪重排回来——所以一求 bin，降噪整层无声消失。
  **口径（所见即所处理）**：新增 `deepcad_blend_is_active()`（开关 + 缓存新鲜 + 权重>0）与
  `processing_movie()`/`processing_channel_movies()`；混合结果作为本步输入并**烘进这一步的缓存**，
  `deepcad_weight` 记进 manifest，叠层随后清空所以不会二次混合；weight=1.0 即纯降噪。
  Tk 变量只在 UI 线程读一次（`deepcad_blend_snapshot()`），worker 用 `blended_movie_inputs` /
  `blended_channel_inputs` 吃快照——沿用本仓库"worker 不碰 Tk"的既有约定（对照 `projection_mode` 等
  也都在 worker 外取值），我先写的 worker 内直读 Tk 版本已改掉，那是 Tcl 崩溃隐患。
  **容器选型（实测，不是猜）**：MJPG AVI 出局——`save_movie_avi` 写死 8-bit MJPG，且
  `tests/test_neuroalign_current_movie.py:155-180` 本身就把 AVI 读回断言成"近似"（mean|decoded−render| < 3.0），
  缓存必须逐字节还原。定案 **float32 + zlib + `bigtiff=True`，每步每通道一个 .tif**。
  在真实 1500×1024×1024 float32 解码（RAM 6,291,456,000 B）上量过（`step_cache_format/probe_bigtiff.json`）：
  zlib_bigtiff 5,528,819,163 B（0.879×）写 6.66 s 读 4.27 s `exact=True`；level1 5,488,868,840（0.872×）
  5.76/3.94 s；level9 无收益（5,528,814,129 B，6.97 s）；lzma 4,854,299,936（0.772×）但写 **109.41 s**，不可用；
  不压 6,291,870,060（1.000×）5.84/2.73 s。整数值的原始 MJPG 解码划算得多：zlib → 941,075,594 B
  = **0.150×**（`probe.log:16`）。`core.load_movie` 也能逐字节读回这些 .tif，所以缓存文件同时是可用交付件。
  **两个坑已写进代码注释**：① 不带 `bigtiff=True` 的 zlib TIFF 超 4 GB 直接 `struct.error: argument out of range`
  （整数帧能过、小数帧炸，第一轮探针因此漏判）；② `predictor=2` 对 float32 非法
  （`cannot use <PREDICTOR.HORIZONTAL: 2> with dtype('<f4')`），压缩级别走 `compressionargs={"level": 1}` 而不是元组。
  **实现**：`analysis_core.py` 新增缓存段——`STEP_CACHE_FORMAT="newlight_step_cache"`、
  `step_cache_dir_for_source`、`step_artifact_name`/`save_step_channels`/`load_step_channels`、
  `write_step_cache_manifest`（tmp + `os.replace` 原子写）、`read_step_cache`（缺失/坏 JSON/外来格式一律返回 None）、
  `init_step_cache`/`append_step_entry`（重复步号报"重复"、保持有序）、`record_step_cache(..., files=)`
  （数据已流式落盘就不再重写一遍）、`step_cache_total_bytes`、`ensure_step_cache_writable`
  （返回 `(bool, reason)` 而不是抛，只读目录降级为纯内存）、`referenced_step_files`/`prune_orphan_step_files`。
  文件夹默认 `<数据名>_NewLight缓存` 紧贴数据（冻结版 APP_DIR 在 Program Files 不可写），
  用户设置键 `step_cache_dir` 可换根目录；`steps.json` 每步记 step/label/kind/parent/parameters/
  workflow_step/deepcad_weight/fs/shape/frame_count/bytes/files。`NewLight_Analysis.py` 侧
  `setup_step_cache` / `prepare_cache_step(label, channels, source_id=)` / `commit_cache_step` /
  `discard_cache_step` / `queue_cache_step` / `make_step_cache_current`，底部工具栏空着的第 8 列加
  "缓存步骤"按钮，面板复用 `show_parameter_panel` 新增的 `step_table` 字段类型（样式抄 `roi_table`，
  没自创布局）。重开同一文件夹走"沿用已有操作缓存"分支，步号继续追加而不是从 0 重来。
  **接线覆盖（"所有操作按序记录"）**：载入（`_pick_movie_source.finish`、`_finish_two_photon_folder`）＝第 000 步；
  `apply_movie_operation`（时间 Bin、滑动平均、高斯、中值、背景扣…）；`confirm_auto_crop_edges`；
  `run_image_shift_from_values`；`run_remove_vessels_from_values`；`run_caiman_motion_from_values`
  （经 `_finish_caiman_motion(..., cache_meta=)`）；`append_channel_movies`（UI 线程改的数据，
  用 `queue_cache_step` 排成独立任务写盘，绝不在 Tk 线程上做 I/O）。worker 写盘前用 `source_id`
  复核"当前视频没被换掉"，过期的结果不占步号也不写文件；`finish` 里判定作废则 `discard_cache_step`
  删掉已写出的字节；重开文件夹时 `prune_orphan_step_files` 扫掉未入库的残留。**故意仍不缓存的两处**：
  `undo`（只回内存快照，日志里明说缓存文件夹仍保留全部步骤、可选任意一步设为当前）与 3159 行的合并视图重建（不是新数据）。
  **实测（`step_cache_format/verify_all_steps_real.py` → `all_steps_real.log`：真实 Tk app + 真实任务队列 +
  `example/2CAFE.avi` 副本 800×500×500 float32@10 Hz，一份在 RAM 800,000,000 B；第 1、3 步先把降噪叠层打开）**：
  000 载入 67,371,087 B（0.49 s）；
  001 自动裁剪无效边缘 69,899,738 B（写+应用 2.39 s、读回 0.17 s、bit_exact=True、parameters.bounds=[8, 6, 492, 494]、
  **deepcad_weight=0.7**，缓存字节 == `crop(blend(raw, denoised, 0.7))`、!= `crop(raw)`）；
  002 时间 Bin 均值 36,675,391 B parent=1 weight=0.0 frame_count=200；003 图像行偏移校正 34,897,404 B parent=2
  **deepcad_weight=0.7**，缓存字节 == `shift(blend(raw, denoised, 0.7))`、!= `shift(raw)`，写完后叠层已清空（不会二次混合）；
  004 去除血管/伪影 33,048,592 B threshold=88.0；005 CaImAn 运动矫正/去抖动 33,158,760 B，五项参数齐全；
  006 新增1个通道 两文件 65,985,665 B，两通道各自 bit_exact、kind=通道；链条 parents=[None,0,1,2,3,4,5] 步号连续；
  手工塞的 `step_099_被丢弃的写入.tif` 在重开时被清掉（`stray_gone=True`）；7 步 8 文件合计 341,036,637 B，
  与 manifest 统计逐字节一致（混合后是小数像素，比整数原片难压，故比上一轮 324,848,160 B 略大）。
  **另一条 e2e（`verify_step_cache_e2e.py` → `e2e_after_wiring.log`）**：切回第 000 步恢复逐比特一致的原始像素、
  重开文件夹 `resumed_steps=[0,1] current=1` 后追加 `step=2 parent=1`、双通道步骤 `_ch1/_ch2` 可分、
  `steps.json` 为合法 JSON 且按执行顺序；这段数据 3 步 252,285,112 B 对 800,000,000 B 内存。
  **判据**：`tests/test_step_cache.py` 16 项、`tests/test_step_cache_all_steps.py` 11 项（真 Tk + 真任务队列，
  逐条断言步号/parent/parameters 以及"缓存字节 == 当前显示像素"，裁剪与行偏移各有一条断言"叠层已并入且只并入一次"）、
  `tests/test_deepcad_preprocessing_input.py` 6 项
  （含开关关闭、缓存过期、逐通道混合、finish 日志）。全量 `pytest tests -q` →
  **1 failed, 508 passed, 1 skipped, 15 subtests passed in 31.61 s**；唯一失败是既有的
  `test_caiman_headless.py::test_caiman_version_uses_bundled_release_without_git_or_package_directory`
  （`newlight_cpu` 环境没有 torch，不是本轮回归）。
  **同轮另一条（提交 `a2011e3`）**：多通道伪彩保存不再只出一张合成片，额外按颜色各出一路
  （`session_绿色.tif` / `session_红色.tif`，重名时退 `_绿色_ch2`），任务标签与日志都写明"合成 + 各颜色单通道"。
  **本次不做**：按用户"这次先不编译输出，我先测试"——**不重建 exe、不碰线上安装包**。主程序 .py 在 exe 的
  PYZ 里，所以这些改动只在源码运行生效，装机版要等下一次重建。另外两条待定：分析后端
  （CaImAn/NeuroAlign/NeuroSeg3）仍读未混合原片；降噪本身不单独占一步号而是并进紧随其后的那一步
  （为保住实时权重滑杆预览），要不要给它独立编号等用户测完再定。

- 2026-12-15: 补上上一条漏掉的一处——`confirm_auto_crop_edges` 当时仍读未混合原片，"开降噪再裁剪"会把叠层丢掉。
  **改法**：与 `apply_movie_operation`/`run_image_shift_from_values` 同一套——UI 线程 `deepcad_blend_snapshot()`，
  worker 里 `blended_movie_inputs`/`blended_channel_inputs` 后再 `crop_movie_bounds`，`source_id` 仍取原片
  `id(self.state.movie)`（不是混合后数组的 id），结果带 `deepcad_weight` 入清单，finish 里权重非零就多打一行
  "输入为 DeepCAD-RT 混合像素（权重 …），降噪已并入本步结果"。
  **顺带删掉**：`processing_movie`/`processing_channel_movies` 两个 helper 全仓无人调用（各站点直接调
  snapshot + blended_*），留着只会误导，理由挪进 `deepcad_blend_snapshot` 的 docstring。
  **判据**：`tests/test_step_cache_all_steps.py` 新增 `test_a_baked_denoise_survives_the_auto_crop_step`
  （断言 `entry["deepcad_weight"]==0.7` 且缓存字节 == `crop(blend(raw,denoised,0.7))`、!= `crop(raw)`），
  原 `..._is_recorded_on_the_crop_step` 名不副实已改名 `..._on_the_shift_step`，setUp 里显式复位降噪相关字段避免串测污染。
  真数据 `verify_all_steps_real.py` 第 1 步改成先开叠层，全绿（exit 0，`[done] all real-data step assertions passed`），
  字节数已在上一条实测里更新。缓存三项测试 33 passed；全量 `pytest tests -q` → 1 failed, 508 passed, 1 skipped,
  15 subtests passed in 31.61 s（唯一失败仍是环境缺 torch 的既有项）。仍按用户要求**不重建 exe、不碰线上资产**。

- 2026-12-17: 保存不再自己发起降噪——"所见即所存"，并把烘进数据后的降噪复选框复位；顺带修好源码运行用不了降噪的环境问题。
  **动因（用户两条）**：① "打开降噪后，保存会运行一次降噪，但之前本来就有降噪，为什么还要调用降噪"（附截图：
  弹窗"后台处理失败：未找到 DeepCAD-RT PyTorch 文件夹 `E:\WorkSpace\DeepCAD-RT\DeepCAD_RT_pytorch`"，
  日志里先有"已缓存第002步：时间滑动平均"、后有"已加入任务流：DeepCAD-RT 降噪并保存伪彩视频"）；
  ② "现在突然使用不了降噪功能了，我是用 run_NewLight_Analysis 启动的软件"。
  **②是环境不是回归（先按"用户报的原因只是假设"读过码和路径）**：`analysis_core.py:36-62` 的后端路径全在 import 期算，
  非冻结模式的回退是 `WORKSPACE/DeepCAD-RT/DeepCAD_RT_pytorch`；实测 `E:\WorkSpace\DeepCAD-RT` 与
  `E:\WorkSpace\NewLight_Analysis\GPU_Addon` 都不存在（源码运行从来就没有扩展包），而装机版
  `dist\NewLight_Analysis\_internal\GPU_Addon` 有 3.7 GB。于是用 app 自己的安装代码补装（不是手解压缩包）：
  `machine_setup.ensure_gpu_addon(REPO)` 复用 `%PROGRAMDATA%\NewLight_Analysis\GPU_Addon_CUDA.zip`
  （2,580,860,596 B，SHA-256 与 `gpu_addon_manifest.json` 的 `a5252a41…` 核对一致）→ 日志"缓存校验通过，跳过下载"，
  5471 条目 / 3.6 GB，**总耗时 70.6 s**，`result ok=True`，DeepCAD-RT 目录 / DeepCADRT_Model / worker 三项 exists=True
  （脚本 `NewLight_BuildCache/addon_cache/install_addon_for_source_run.py` → `install_addon_source.log`）。
  因为路径是 import 期常量，**必须重启软件**才生效。`GPU_Addon/`（3.7 GB）已加进 `.gitignore`，防止后续误 `git add`。
  **①是真缺陷**：保存三处站点判的是"复选框勾着"（`deepcad_enabled_var.get()`），不是显示层那套
  `deepcad_blend_is_active()`；而一步把叠层烘进数据后只 `clear_deepcad_cache()` 不清复选框——于是"开关开着 +
  叠层为空"被保存理解成"还欠一次降噪"，在 worker 里调 `run_deepcad_sources`：已降噪像素被二次降噪、
  一次纯 I/O 动作硬依赖 GPU 后端（后端不在就弹"后台处理失败"）、`_finish_pseudocolor_save` 还把第二轮结果
  装回叠层并 redraw，导致**存完画面自己变了**。
  **口径（用户在 AskUserQuestion 里选"按屏幕现状存 + 日志说明"）**：保存任务永不发起降噪，只取
  `deepcad_blend_snapshot()` 这一份 UI 线程快照——有叠层就按权重混合后写盘，没叠层就按当前显示像素写盘并
  打一行原因日志。根因也从源头修：新增 `retire_baked_deepcad_overlay(weight)`，在四处烘点
  （`apply_movie_operation`、`confirm_auto_crop_edges`、`run_image_shift_from_values`、`run_remove_vessels_from_values`）
  清叠层**并复位复选框**、日志"本步输入为 DeepCAD-RT 混合像素（权重 …），降噪已烘进这一步的结果；降噪开关已复位"，
  这样 `ensure_deepcad_cache_async` 那条预览自动刷新也不会再重跑一遍降噪。
  CaImAn 站点仍只 `clear_deepcad_cache()`，因为 `run_caiman_motion_from_values` 还在读未混合原片（待定项，未动）。
  **删掉的死路**：单通道 fallthrough 的 `save_with_denoise` / 日志"已加入任务流：保存前运行 DeepCAD-RT 深度学习降噪" /
  `_finish_deepcad_save`（含那个 `messagebox.showerror`）、`_finish_deepcad_channel_save`；伪彩与多通道任务标签去掉
  "降噪并保存"字样（改为"保存伪彩视频（合成 + 各颜色单通道）"/"保存各通道视频"）；三处 finish 不再装回叠层、不再 redraw。
  **判据（实测）**：新增 `tests/test_save_never_runs_deepcad.py` **8 passed**（`run_deepcad_sources` 被换成会抛
  AssertionError 的桩，所以任何一次调用都直接红）：开关开着无叠层 → 标签"保存当前视频"、写出的就是显示像素、
  日志含"按屏幕现状保存"；有叠层 → 写出的 == `blend(movie, denoised, 0.7)` 且后端零调用；叠层过期（`cache_movie_id` 不匹配）
  → 退回不混合；双灰度通道 → `session_ch1/ch2` 各自 == 逐通道 blend、日志"已分别保存各通道视频（含 DeepCAD-RT 混合像素）"；
  伪彩 → 合成片 + `session_绿色.tif`/`session_红色.tif` 仍然出、后端零调用；存完叠层对象与 `state.movie` 未变且无 redraw；
  烘步骤后复选框 False、`deepcad_request_token` 递增、无烘合时复选框不动。
  相关五文件 `pytest tests/test_step_cache.py tests/test_step_cache_all_steps.py
  tests/test_deepcad_preprocessing_input.py tests/test_pseudocolor_deepcad.py tests/test_save_never_runs_deepcad.py -q`
  → **50 passed in 7.30s**（42 = 16+11+6+9，加新 8）。全量 `pytest tests -q -rs` →
  **1 failed, 516 passed, 1 skipped, 15 subtests passed in 42.92 s**（`pytest_full_20261217.log`）；
  唯一失败仍是 `newlight_cpu` 缺 torch 的既有 `test_caiman_version_uses_bundled_release…`。
  **总数会随 Tk 能否起窗浮动，别拿上一轮的 508/517 对表**：本轮日志里量到
  `SKIPPED [1] tests\test_auto_crop_gui.py:49: Tk is unavailable: Can't find a usable tk.tcl…`；同一小时里另一次
  同样命令跑出的是 `1 failed, 517 passed, 2 skipped … 50.94s`，条数对不齐（差 2 passed + 1 skipped），我没有逐条
  核对是谁在变——只确认这个模块的 `setUpClass` 会因 Tk 起不来整类退化、且它是我唯一的嫌疑（未证实）。
  **真数据一条（`NewLight_BuildCache/step_cache_format/verify_save_never_redenoises_real.py` → `save_never_redenoise.log`，
  exit 0）**：真实 Tk + 真实任务队列 + `example/2CAFE.avi` 副本（800×500×500 float32@10 Hz）——先烘一步（step=1、
  weight=0.7、`toggle_after=False`、缓存像素 == `bin(blend(raw,denoised,0.7),4)` 逐比特一致），再做三次保存
  （无叠层 / 有叠层 / 双通道）：**每次 `deepcad_calls=0`**；导出的 float32 TIFF 200,035,694 B 与"直接把当前显示像素
  交给 `core.save_movie`"写出的参考文件**逐字节相同**（`bytes_identical=True`）；开叠层那次 `equals_blend=True`、
  `equals_raw=False`（证明混合进去的是叠层而不是二次降噪）；存完 `state.movie` 与叠层对象引用均未变。
  验证目录 `save_pixels_case/`（含 9 个 ~200 MB 参考/导出 TIFF，合计 1,800,321,246 B）已在量完后删除，只留日志。
  **本轮仍不做**：按"这次先不编译输出，我先测试"——**不重建 exe、不碰线上安装包**；主程序 .py 在 exe 的 PYZ 里，
  所以这些改动只在源码运行生效。

- 2026-12-17: 第 9 次重建 CPU 核心并替换线上安装包——上面两条"只在源码里"的改动（缓存文件夹/所见即所处理、保存所见即所存）从此进装机版。
  **授权**：用户测完回报"这一版可以发布了，没有异常"，解除上一条"先不编译输出"的限制。
  **重建**：Git Bash 里 `cmd /c "build_cpu_installer.bat /rebuild"`（一条命令跑完 exe + 安装包），日志
  `NewLight_BuildCache/rebuild9_check/rebuild9.log`（13,201 行，`BUILD_EXIT=0`）。构建 Python 是
  `.conda_envs\newlight_caiman`（PyInstaller 6.21.0，contrib hooks 2026.6），17 个构建依赖全 OK，NeuSuite2p CPU 模型
  staging 通过。分段计时：Analysis 起于 20,581 ms、PYZ 250,239→254,745 ms、COLLECT 完成于 **275,487 ms**
  （第 8 次 310,605 ms）；Inno `Successful compile (162.719 sec)`（第 8 次 203.563 s）。
  **产物**：`Output\NewLight_Analysis_Core_Setup_v1.0.3.exe` **473,180,283 B**（第 8 次 473,152,520，**+27,763**）、
  SHA-256 `6fe890579958c87f1b65d5f7ea8f5e70d4b007041094e80a963a0def587574c1`；主 exe 76,198,069 B；
  `dist` 1,573,950,962 B / 12,775 文件、**无 `_internal\GPU_Addon`**（构建脚本本来就拦）、包内手册 887,222 B
  与 `Release_Assets\NewLight_Analysis_User_Manual.pdf` 逐字节一致、包内 `check_backends.bat` 与仓库一致；
  包内五项闸门（core imports / ROI Excel / CPU fast ROI / CaImAn / GPU 可选跳过）全 `exit code 0`，
  `Verification exit code: 0`。
  **只重建核心，没重传 GPU 扩展**：`17f2828`（第 8 次的记录提交）到 HEAD 的代码 diff 只有 `NewLight_Analysis.py`
  与 `analysis_core.py` 加测试，`machine_setup.py` / `ui_text_zh.py` / `workflow_core.py` 一行没动，所以线上
  `GPU_Addon_CUDA.zip` 与 `gpu_addon_manifest.json` 2.0.1 照旧。tag `v1.0.1` 上现在只有一个资产（核心安装包），
  扩展资产在 `gpu-addon-v1`，本次没碰。
  **冻结核对（`NewLight_BuildCache/rebuild9_check/`）**：`verify_frozen_payload9.py` → `frozen_payload9.log`
  `PAYLOAD_EXIT=0`——`CArchiveReader` 开 exe，PYZ **9,121** 模块，NEW 标记 `NewLight_Analysis` **9/9**
  （`retire_baked_deepcad_overlay`、按屏幕现状保存、保存 DeepCAD-RT 混合视频、降噪开关已复位、
  `prepare_cache_step`/`commit_cache_step`/`discard_cache_step`、`deepcad_blend_snapshot`、另存各颜色单通道）、
  `analysis_core` **7/7**（`newlight_step_cache` 与五个缓存函数 + `ensure_step_cache_writable`）；
  CONTROL（第 7/8 次的标记）`NewLight_Analysis` 2/2、`analysis_core` 4/4、`machine_setup` 5/5、
  `ui_text_zh` 2/2、`workflow_core` 2/2 全命中，`failures=0`；三个散文件（manifest / `patch_frozen_cv2.py` / 手册）
  `identical_to_repo=True`。`probe_frozen_runtime9.py` 走包内 `_internal\NewLight_Worker.exe -c` → `run_verify9.log`
  `PROBE_EXIT=0` 且同一脚本里 `check_backends.bat /verify-only` 再次 `Verification exit code: 0`：
  `IS_FROZEN=True`、`GPU_ADDON_DIR`/`DEEPCADRT_DIR` `present=False`（核心包本就不含扩展，装完扩展才会有）；
  `NewLightApp` 上 `retire_baked_deepcad_overlay(self, weight)`、`deepcad_blend_snapshot(self)`、
  `prepare_cache_step(self, label, channels, source_id=None)`、`commit_cache_step`、`_finish_channel_save`、
  `_finish_pseudocolor_save` 全在，被删的 `_finish_deepcad_save` / `_finish_deepcad_channel_save` `present=False`；
  **冻结代码跑真缓存往返**：`format=newlight_step_cache`、step 0 两个通道写成 `step_000_…_ch1/ch2.tif` 共 1,427 B、
  `reload byte-exact=[True, True]` 且 dtype 仍是 `float32`、`deepcad_weight=0.7` 记账正确、手工放的孤立文件
  被 `prune_orphan_step_files` 删掉而两个正式文件保留（`round-trip ok=True`）；`blend_movies(w=1.0)` 恒等。
  **发布（`publish_core_asset.py --publish` → `publish_core9.log`，`PUBLISH_EXIT=0`）**：探针 `POST 5 B → 201`
  `id=895809414` / `DELETE → 204`；curl 上传 `201` 新资产 **`id=895809655`**、`53.62 s / 8.42 MB/s`
  （token 由 `git credential fill` 取、经 stdin 配置进 curl，不进 argv、全程没打印）；GitHub 存的
  `digest=sha256:6fe89057…7574c1` 与本地逐字符相同；`DELETE` 旧资产 `883287747 → 204`；
  `PATCH → 200` 把名字改回发布名，所以 `releases/download/v1.0.1/NewLight_Analysis_Core_Setup_v1.0.1.exe`
  这个链接不变（label 记 `rebuilt 2026-12-17` + sha 前 12 位）；公网 `Range: bytes=0-0` → **206**
  `bytes 0-0/473180283`。事后 `verify_live_bytes9.py`（资产 id 改成从 release 现读，不再写死）→ `LIVE_EXIT=0`：
  头/中/尾三段（8 KiB + 8 KiB + 4 KiB）**这次都由 `github.com` browser 路由**服务，三段与本地包逐字节全等、
   advertised 总长一致。
  **装机版用户会看到的**：与源码运行同一套——每步落无损缓存、开降噪后任何处理都读混合像素、烘过的步骤自动复位
  降噪复选框、保存再也不会自己发起一次降噪。手册仍是 `Release_Assets` 那份 887,222 B；根目录那份用户自己改过的
  `NewLight_Analysis用户使用手册.pdf`（2,367,560 B，未提交）我没动，也不进包——若要装机版带新手册，得先替换
  `Release_Assets` 那份再重建。
