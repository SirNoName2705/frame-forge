# Frame Forge

**Local Linux desktop webcam studio with real-time RTX video effects — "EasyEffects, but for video".**

![Frame Forge — real-time webcam effects studio](docs/images/frame-forge-github-banner.jpg)

Frame Forge sits between your physical webcam and every video-call app. You set up the image once (crop, camera controls, effects) in a native Qt window, click **Activate**, and pick *Frame Forge Camera* in Zoom, Teams, Discord or the browser. Switching presets or toggling effects happens per frame, so the virtual camera never disconnects.

![Frame Forge main window (offscreen render with a synthetic test card)](docs/images/frame-forge-gui.png)

<sub>Screenshot rendered offscreen from a synthetic test card with `scripts/render_readme_screenshot.py`. No camera or personal footage is used.</sub>

## Features

- **Native Qt6 desktop GUI (PySide6):** No web UI, no localhost server, and OBS isn't needed. One **Activate / Deactivate** switch publishes the processed stream to a `v4l2loopback` device (`/dev/video10`).
- **Live Before / After comparison:** Switch between **Effect Preview**, **Split Before / After** (interactive draggable wipe line), **Hold: Before** (instant 1:1 press-and-hold raw comparison), and **Raw Source** without affecting `/dev/video10`.
- **Stage-1 pre-crop:** Drag the crop on the raw frame (move, resize, arrow-key nudge). It is applied *before* any AI effect, so the edges of the room never reach the effects and the GPU does less work.
- **V4L2 hardware controls:** Exposure, focus, white balance, gain, gamma and more are saved per preset. The camera is bound through a stable `/dev/v4l/by-id/...` path. Saving a preset writes only the controls you actually changed.
- **Real-time GPU effects on the RTX card. Everything runs in one process: no Docker at runtime, no MP4 round-trip:**
  - **Eye Contact:** gaze redirection through NVIDIA's native Linux AR SDK (`libnvARPose`, ctypes), with tuned *natural look-away* (`4–11 s` intervals). An optional **Mic Gate** turns it on only while you speak, targeting either the system default microphone or any specific PipeWire input (e.g. webcam mic vs. headset mic).
  - **Background Blur & Studio Dim:** NVIDIA VideoFX AI Green Screen (`AIGS Mode 2`) + GPU `BackgroundBlur` (`libnvVFXBackgroundBlur`) or **Studio Dim** (desaturated, dimmed ambient background on the same GPU matte), with automatic fallback to Apache-2.0 MODNet TensorRT FP16 if VideoFX is absent.
  - **AI Video Relighting:** NVIDIA VideoFX `Relighting` (`libnvVFXRelighting`) with 5 local GPU-cached HDRI studio/ambient environments, rotatable light angle (`-180°..+180°`), subject brightness, and subtle `0–100 %` alpha mix.
  - **Image Tune:** low-latency backlight/shadow lift (`CLAHE`), `Cool ↔ Warm` midtone color temperature, and post-crop unsharp mask.
  - **Fault simulation ("Kaputt"):** a believable broken-webcam look in three modes (`artifact_storm`, `heavy_pixelation`, `freeze_glitch`). The camera hardware is never touched.
- **Sample loop / dry run:** Record a 10-second reference clip from inside the app, then loop one clip, a selection or a whole playlist through the exact same pipeline. This lets you tune crop and effects without sitting in front of the camera.
- **Presets (YAML):** One click switches camera controls, crop, lighting and effects. Optionally it also switches **EasyEffects** presets and the default PipeWire speaker and microphone live.
- **USB watchdog:** If the camera disappears, its file descriptor is released immediately and the same USB device is reattached when it comes back. Meanwhile the virtual camera keeps serving the last good frame, so calls never see a dead device.
- **Per-run session logs:** One log file per launch, the last five are kept, and `logs/latest.log` points to the current run. Log files you rename by hand are never deleted.

### Measured latency (RTX 4090, 1920×1080, single process)

| Stage | p50 | p95 |
| --- | ---: | ---: |
| Eye Contact (active gaze warp, CUDA graph) | 2.67 ms | 2.76 ms |
| VFX AI Green Screen (`Mode 2`) + GPU Background Blur | 1.66 ms | 2.62 ms |
| VFX AI Video Relighting (shared AIGS matte + HDRI) | 6.53 ms | 7.12 ms |
| Full Studio Stack (Eye Contact + AIGS + Blur + Relighting) | 12.9 ms | 14.2 ms |

The prototype this replaces used a containerised NIM, an MP4 stream and OBS. It ran at **233–367 ms** per frame and froze for **7–8 s** whenever a setting changed. Frame Forge switches in 0 ms (atomic per-frame settings snapshots).

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        CAM["USB webcam<br/>/dev/v4l/by-id/..."]
        SMP["Sample loop<br/>local/samples/*.mp4"]
    end
    CAM --> CAP
    SMP --> CAP
    CAP["Capture thread<br/>(USB watchdog)"] --> CROP["Stage 1<br/>pre-crop"]
    CROP --> FX["Effect chain<br/>Kaputt | Eye Contact -> VFX (AIGS/Blur/Relight) -> Image Tune"]
    MIC["Mic monitor<br/>(PipeWire, selectable source)"] -. "speaking gate" .-> FX
    FX --> PREV["Qt preview<br/>(Effect / Split / Hold Before / Raw)"]
    FX --> BUF["Last-good-frame<br/>buffer"]
    BUF --> VW["VCam writer thread<br/>BGR -> YUYV"]
    VW --> LOOP["/dev/video10<br/>Frame Forge Camera"]
    LOOP --> APPS["Zoom / Teams /<br/>Discord / Browser"]
    UI["Qt6 GUI + YAML presets"] -- "atomic settings" --> FX
    UI -- "V4L2 controls" --> CAM
    UI -. "optional" .-> AUD["EasyEffects /<br/>wpctl defaults"]
```

| Module | Responsibility |
| --- | --- |
| [`ui/`](src/frame_forge/ui) | Main window (`Effects`, `Lighting & Color`, `Camera`, `Audio`), preview widget with crop editor & Before/After split |
| [`pipeline/controller.py`](src/frame_forge/pipeline/controller.py) | Owns the pipeline: capture and VCam threads, hot-swapping of source, crop, preset and effects, metrics |
| [`pipeline/sources.py`](src/frame_forge/pipeline/sources.py) | Camera source with USB watchdog, sample loop/playlist, raw-frame sample recorder |
| [`effects/`](src/frame_forge/effects) | `EffectChain`, Eye Contact (AR SDK), VFX Studio (AIGS + BackgroundBlur + Studio Dim + Relighting), MODNet fallback, Image Tune, fault simulation |
| [`devices/`](src/frame_forge/devices) | V4L2 controls and loopback sink, targetable PipeWire mic monitor, EasyEffects/`wpctl` hooks |
| [`runtime_env.py`](src/frame_forge/runtime_env.py) | One-time NVIDIA runtime bootstrap (`LD_LIBRARY_PATH` for `arsdk` + `vfxsdk`, `C.UTF-8` locale, preload shim, re-exec) |
| [`presets.py`](src/frame_forge/presets.py) / [`config.py`](src/frame_forge/config.py) | Preset schema with sanitising, portable-first path resolution |

### Notable engineering details

- **No vendor wrapper code:** Both the AR SDK (`NvCVImage`, `NvAR_*`) and VideoFX (`NvVFX_*`) C ABIs are bound directly with `ctypes`, sharing one GPU person-segmentation matte (`AIGS Mode 2`) across Background Blur / Studio Dim and AI Relighting.
- **Kubuntu 26.04 support:** The AR SDK libraries refuse to load on Ubuntu releases newer than 24.04. A 45-line `LD_PRELOAD` shim ([`scripts/osrelease_shim.c`](scripts/osrelease_shim.c)) answers only the library's `/etc/os-release` lookup, so no root access or system changes are needed.
- **No symbol conflicts:** `libVideoFXLocal` is isolated via `RTLD_LOCAL` prior to Qt6/OpenCV imports, and the fallback MODNet blur uses the 1.1 MiB `tensorrt-cu12-bindings` wheel against the same `libnvinfer` instance.
- **Dual-GPU aware:** Compute runs on GPU 0 (`FRAME_FORGE_GPU_ID`), so the display GPU running KDE Plasma/Wayland stays free.

## Requirements

Built for (and tested on) one specific setup. This is a personal tool, not a multi-platform product:

- Linux with PipeWire (developed on **Kubuntu 26.04, KDE Plasma 6 Wayland**)
- For NVIDIA Studio effects: **NVIDIA RTX GPU** (developed on an RTX 4090 / Ada `sm89`) with a recent proprietary driver
- Python ≥ 3.12 and [`uv`](https://docs.astral.sh/uv/)
- `v4l2loopback-dkms`
- For the one-time NVIDIA setup: a local Docker daemon, `gcc`, `curl`, and a free personal [NGC API key](https://org.ngc.nvidia.com/setup/api-keys) — see **[2-Minute NGC Key Setup Guide](docs/ngc-key-setup.md)**
- Optional: EasyEffects, `wpctl`, `pw-cat`/`parec` (audio hooks and Mic Gate), `ffplay` (VCam viewer in the test helper)

| Works Out of the Box *(No NVIDIA Key, No RTX Required)* | Unlocked with a Free Personal NGC Key *(NVIDIA RTX GPU)* |
| --- | --- |
| Qt6 desktop GUI, Before/After split & `/dev/video10` virtual camera | **Eye Contact** (`libnvARPose`) + natural look-away + **Mic Gate** |
| Stage-1 pre-crop, V4L2 camera controls & sample loop / clip recorder | **GPU Background Blur & Studio Dim** (`libnvVFX` AIGS `Mode 2`) |
| CPU **Image Tune**, **Fault simulation ("Kaputt")**, YAML presets & audio hooks | **AI Video Relighting** (5 HDRIs) + optional **MODNet TensorRT** (`--extra rtx`) |

On a Linux laptop, install the optional CPU model from **Models & Setup → Download / Verify Laptop Background Model**, then restart the app. Both background modes use it when the NVIDIA providers are unavailable. See the [720p laptop trial](docs/laptop-blur.md).

## Setup

From a terminal in your Linux desktop session, download and run the installer:

```bash
curl -fsSLo frame-forge-install.sh https://raw.githubusercontent.com/SirNoName2705/frame-forge/main/install.sh && bash frame-forge-install.sh
```

Choose **Desktop** for a native installation or **Docker** to keep Python and the application libraries in a container. Both use a host virtual camera. The installer checks the kernel module and explains any step requiring sudo. Docker users can choose a Compose project or copy a standalone launch command.

Open **Frame Forge** from your application menu, click **Activate**, then select the virtual camera in your call app. See the [installer flow](docs/installer-flow.md) for the prompts. For development from a checkout:

```bash
# 1. Python environment (runs immediately without an NVIDIA GPU or key)
uv sync

# 2. Virtual camera /dev/video10 ("Frame Forge Camera"), persistent and user-accessible (asks for sudo once)
./scripts/setup_v4l2loopback.sh

# 3. Optional: local NVIDIA runtime for Eye Contact + VideoFX (see docs/ngc-key-setup.md)
test -e .env || install -m 600 .env.example .env  # then enter your NGC_API_KEY
./scripts/setup_nvidia_local.sh

# 4. Optional: install Start Menu / application launcher & icon (~/.local/share/, no sudo)
./scripts/install_desktop.sh  # (--uninstall removes it again)
```

Open **Models & Setup** in the desktop app to see which providers loaded. On an RTX system, enter your NGC key there and choose **Download / Verify NVIDIA Studio Models** (step-by-step click paths in [`docs/ngc-key-setup.md`](docs/ngc-key-setup.md)). The app saves the key in the local `.env` with mode `0600` and shows setup progress. Restart the app to load new native libraries. For the TensorRT MODNet fallback, use `uv sync --extra rtx` and launch with `uv run --extra rtx frame-forge`.

To use a key stored elsewhere, run `./scripts/setup_nvidia_local.sh --env-file /path/to/credentials.env` or export `NGC_API_KEY`. The script signs in to NGC, extracts the Linux runtimes from the Eye Contact and Relighting images, fetches the selected GPU's model profiles, and builds the MODNet engine locally. Reruns fill gaps in the installation. NVIDIA supplies the models as profiles, so repairing an incomplete model profile can fetch that profile again.

Run `./scripts/setup_nvidia_local.sh --verify` to check the file inventory on the target GPU without downloading anything. For Docker, provision on the Linux host and mount the resulting directory read-only into the application container, for example with `--gpus all -e FRAME_FORGE_LOCAL_DIR=/state -v "$PWD/local/nvidia:/state/nvidia:ro"`. GPU access inside Docker requires the NVIDIA Container Toolkit. Keep the same GPU visible at the configured index. On a different machine or GPU, provision a fresh local directory so TensorRT builds the matching engine. The application container needs its own Python environment and writable space for its other local data.

## Usage

The desktop GUI uses the system light or dark scheme by default. Override it with
`frame-forge --theme dark` or `frame-forge --theme light`.

```bash
uv run frame-forge                       # desktop GUI (click "Activate" to publish /dev/video10)
uv run frame-forge --preset "Studio Relight" --source sample_loop
uv run frame-forge --headless --activate --preset "Fancy Eyes"
uv run frame-forge --record-sample 10    # record a reference clip into local/samples/ and exit
uv run frame-forge --install-desktop     # install ~/.local/share/applications/frame-forge.desktop + icon
uv run frame-forge --list-presets
uv run frame-forge --help                # all options
```

GitHub Actions runs Ruff and the offscreen test suite on pushes and pull requests. Pushing a `v*` tag publishes the NVIDIA-free base container to GHCR.

### Distribution choices

The base app is distributed from a source checkout with `uv`, or through the optional Docker desktop path. An AppImage is deferred: it cannot supply the host kernel's `v4l2loopback` device or NVIDIA driver, and bundling Qt/PySide6 adds another native-library packaging and update path. `uv` installs the Python app dependencies, while Docker provides the reproducible GUI environment and optional RTX helper. Revisit AppImage if users need an offline, no-container download.

Then select **Frame Forge Camera** as the camera in your video-call app.

A guided functional test (sample → Kaputt → crop → Eye Contact → virtual camera, each step tied to its own session log) is available via `./scripts/live_test.sh` (`--print-guide` prints the checklist only).

### Configuration

When Frame Forge runs from a checkout, all runtime data stays inside the project folder:

```text
local/
├── presets/   # YAML presets (Normal Meeting, Fancy Eyes, Studio Relight, Kaputt, ...)
├── samples/   # reference clips for the sample loop
└── nvidia/    # user-supplied SDK libraries, models, TensorRT engines
logs/          # per-run session logs
```

An installed (non-checkout) copy falls back to the XDG directories (`~/.config/frame-forge`, `~/.local/share/frame-forge`, `~/.local/state/frame-forge`). Environment overrides (also read from `.env`):

| Variable | Default |
| --- | --- |
| `FRAME_FORGE_LOCAL_DIR` | `./local` (checkout) or XDG |
| `FRAME_FORGE_LOGS_DIR` | `./logs` or XDG state |
| `FRAME_FORGE_CAMERA_DEVICE` | `auto` (discovers `/dev/v4l/by-id/*-video-index0` or `/dev/video*`; also selectable in the GUI) |
| `FRAME_FORGE_VCAM_DEVICE` | `/dev/video10` |
| `FRAME_FORGE_GPU_ID` | `0` |
| `FRAME_FORGE_WIDTH` / `_HEIGHT` / `_FPS` | `1920` / `1080` / `30` |
| `FRAME_FORGE_USB_WATCHDOG` | `0` |

## Development

```bash
uv run ruff check .
QT_QPA_PLATFORM=offscreen uv run pytest -v
```

The test suite runs headless: it covers scenario tests for the pipeline, the GUI (offscreen Qt), the sample library and the session logs, plus unit tests for config and presets. The end-to-end host test is skipped automatically when no local reference clip (`local/samples/sample.mp4`) or no `/dev/video10` is present.

## License & third-party components

This repository contains only original application code, preset templates, and documentation. **No proprietary NVIDIA files** (SDK libraries, TensorRT engines, models, archives, or HDRIs) are included or redistributed — optional GPU runtimes and models are fetched locally into git-ignored `./local/nvidia/` by the user and remain subject to their respective upstream terms. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for full credits and third-party license notices (PySide6/Qt6, OpenCV, NumPy, PyYAML, MODNet, and optional BYOK NVIDIA Maxine/VideoFX runtimes).

Copyright © 2026 Tobias Dudziak. Licensed under the **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)** with an additional Section 7 runtime plugin permission for optional user-provisioned hardware SDKs; see [`LICENSE`](LICENSE).

### Local laptop packages

Run `scripts/build_laptop_release.sh` after committing your changes and completing NVIDIA setup on the build host. It writes the source ZIP and two Docker bundles under `dist/laptop-<commit>/`. The ZIP follows the native setup instructions above. Copy either Docker directory intact and run `./start.sh` on a Linux host with Docker and access to your display and devices. Both bundles start offline. The private RTX bundle includes your local SDKs, bindings and GPU-specific models and needs a compatible NVIDIA GPU, driver and Docker GPU runtime. Keep it private. The base bundle starts without RTX.

The desktop language selector saves English or Deutsch for the next launch. English is the initial default. Use `frame-forge --language de` or `--language en` to override the saved language for one session.
