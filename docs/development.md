# Running and testing a development checkout

The [Linux installer](../README.md#install-on-linux) installs the latest stable tagged release. Use the instructions here to run the code in your checkout, including changes on `dev`.

## Start the checkout

From the repository folder on a Linux desktop, run the following with [uv](https://docs.astral.sh/uv/) and Python 3.12 or later:

```bash
uv sync
uv run frame-forge
```

The preview works before you set up virtual output. To publish it to call apps, run `bash install.sh --camera-only` from your desktop terminal and click **Activate** in the app. The camera step reuses an existing loopback device or asks before configuring one. If it reports a device other than `/dev/video10`, set `FRAME_FORGE_VCAM_DEVICE` to that path when starting the checkout. The older `scripts/setup_v4l2loopback.sh` calls the same camera setup, and `scripts/quickstart.sh` opens the full installer.

To create a menu entry that launches the checkout, run `./scripts/install_desktop.sh`. Its `--uninstall` option removes that entry. The release installer creates its own menu entry during installation.

## Command line

```bash
uv run frame-forge --help
uv run frame-forge --list-presets
uv run frame-forge --preset "Studio Relight" --source sample_loop
uv run frame-forge --headless --activate --preset "Fancy Eyes"
uv run frame-forge --record-sample 10
uv run frame-forge --install-desktop
```

The desktop follows the system theme. Select `--theme dark` or `--theme light` to override it. Use `--language de` or `--language en` for one session. The language selector in the window saves the preference for future launches.

## Data and configuration

The installer asks where to store your data and remembers the folder for later runs. Its default on a fresh install is `~/.local/share/frame-forge/local/` (under `XDG_DATA_HOME` if set). Both install modes keep presets, recordings, models and logs there.

A source checkout uses `local/presets/` for YAML presets, `local/samples/` for recordings, `local/models/` for the CPU model and `local/nvidia/` for user-provisioned SDKs, models and TensorRT engines. Checkout logs go to `logs/`. A standalone installation without a portable directory or overrides falls back to XDG config, data and state directories (`~/.config/frame-forge`, `~/.local/share/frame-forge` and `~/.local/state/frame-forge`).

| Environment variable | Checkout default |
| --- | --- |
| `FRAME_FORGE_LOCAL_DIR` | `./local` |
| `FRAME_FORGE_LOGS_DIR` | `./logs` |
| `FRAME_FORGE_CAMERA_DEVICE` | `auto` (discovers a physical camera by ID or video device) |
| `FRAME_FORGE_VCAM_DEVICE` | `/dev/video10` |
| `FRAME_FORGE_GPU_ID` | `0` |
| `FRAME_FORGE_WIDTH`, `FRAME_FORGE_HEIGHT`, `FRAME_FORGE_FPS` | `1920`, `1080`, `30` |
| `FRAME_FORGE_USB_WATCHDOG` | `0` (off) |

Checkout runs also read overrides from a local `.env`. EasyEffects, `wpctl` and `pw-cat` or `parec` enable the optional audio hooks and microphone gate.

To record a camera sample with sound, install `ffmpeg` with PulseAudio input and `pactl`, and run PipeWire-Pulse on the desktop. In the preview controls, enable **Record with microphone**, select a hardware input, choose a duration and click **Record sample**. Successful recordings appear in the sample folder as MKV files with H.264 video and mono 48 kHz FLAC audio.

The [Audio Effects guide](effects/audio-effects.md) describes the shared microphone and sample settings and the measured processing delays.

## Optional NVIDIA setup from source

Use **Models & Setup** in the app to check provider availability and download the GPU files. The [NGC key guide](ngc-key-setup.md) covers supported GPUs, key creation and the download button. For a terminal-only setup on a supported RTX host with its driver, gcc and curl:

```bash
test -e .env || install -m 600 .env.example .env
# Set NGC_CLI_API_KEY in .env before running the next command.
./scripts/setup_nvidia_local.sh --install-ngc-cli
./scripts/setup_nvidia_local.sh --verify
```

You can also export `NGC_CLI_API_KEY` or pass `--env-file /path/to/credentials.env`. The setup script installs the Maxine SDKs and feature profiles in the local NVIDIA directory. Verification checks the target GPU inventory offline. Restart the app after installation. For the TensorRT MODNet fallback use `uv sync --extra rtx` and `uv run --extra rtx frame-forge`.

## Tests and session logs

```bash
uv run ruff check .
QT_QPA_PLATFORM=offscreen uv run pytest -v
```

GitHub Actions runs lint and offscreen tests on pushes and pull requests. The suite covers the GUI, pipeline, sample library, logs, configuration and presets. The hardware end-to-end test skips when the local sample or loopback device is unavailable.

The optional NVIDIA Frame Generation scenario requires an idle virtual camera, the local Maxine VFX plugins, at least one sample clip, and an HDRI. It runs the local clips as one loop and reports the measured preview and virtual-camera rates during each effect combination.

```bash
FRAME_FORGE_TEST_NATIVE_VFG=1 uv run pytest -q -s tests/scenarios/test_live_frame_generation.py
```

For a guided desktop check, run `./scripts/live_test.sh`. It walks through the sample loop, Kaputt, crop, Eye Contact and virtual camera in one session and prints the log path. Use `--print-guide` to read the checklist alone or `--vcam-viewer` to open an ffplay viewer. Frame Forge keeps the five most recent session logs. `latest.log` points to the current one. Renamed logs are kept.

## Docker status

Docker app installation and local laptop bundles are archived for this release. The base image workflow runs only on manual dispatch.
