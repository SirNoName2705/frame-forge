# Running and testing a development checkout

The [Linux installer](../README.md#install-on-linux) installs the latest stable tagged release. Use the instructions here to run the code in your checkout, including changes on `dev`.

## Start the checkout

From the repository folder on a Linux desktop, run the following with [uv](https://docs.astral.sh/uv/) and Python 3.12 or later:

```bash
uv sync
uv run frame-forge
```

The preview works before you set up virtual output. To publish it to call apps, run `bash install.sh --camera-only` from your desktop terminal and click **Activate** in the app. The camera step reuses an existing loopback device or asks before configuring one. If it reports a device other than `/dev/video10`, set `FRAME_FORGE_VCAM_DEVICE` to that path when starting the checkout. The older `scripts/setup_v4l2loopback.sh` calls the same camera setup, and `scripts/quickstart.sh` opens the full installer.

To create a menu entry that launches the checkout, run `./scripts/install_desktop.sh`. Its `--uninstall` option removes that entry. The release installer creates its own menu entry during installation. For a containerized development checkout and offline image export, see [Docker for development](setup/docker-gui.md#running-from-a-development-checkout).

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

## Optional NVIDIA setup from source

Use **Models & Setup** in the app to check provider availability and download the GPU files. The [NGC key guide](setup/ngc-key-setup.md) covers supported GPUs, key creation and the download button. For a terminal-only setup on a supported RTX host with its driver, Docker, gcc and curl:

```bash
test -e .env || install -m 600 .env.example .env
# Set NGC_API_KEY in .env before running the next command.
./scripts/setup_nvidia_local.sh
./scripts/setup_nvidia_local.sh --verify
```

You can also export `NGC_API_KEY` or pass `--env-file /path/to/credentials.env`. The setup script extracts the Linux runtimes from the Eye Contact and Relighting images, fetches the GPU's model profiles and builds the MODNet engine locally. Reruns fill gaps. Repairing a partial NVIDIA profile may fetch the entire profile again. Verification checks the target GPU's inventory offline. Restart the app after installation. For the TensorRT MODNet fallback use `uv sync --extra rtx` and `uv run --extra rtx frame-forge`.

For a manually configured GPU container, install the NVIDIA Container Toolkit, provision on the host and mount the SDK directory read-only (for example `--gpus all -e FRAME_FORGE_LOCAL_DIR=/state -v "$PWD/local/nvidia:/state/nvidia:ro"`). Give the app writable space for its other data and its own Python environment. Keep the intended GPU visible at the configured index. Provision a fresh directory when moving to another GPU so TensorRT builds matching engines.

## Tests and session logs

```bash
uv run ruff check .
QT_QPA_PLATFORM=offscreen uv run pytest -v
```

GitHub Actions runs lint and offscreen tests on pushes and pull requests. The suite covers the GUI, pipeline, sample library, logs, configuration and presets. The hardware end-to-end test skips when the local sample or loopback device is unavailable.

For a guided desktop check, run `./scripts/live_test.sh`. It walks through the sample loop, Kaputt, crop, Eye Contact and virtual camera in one session and prints the log path. Use `--print-guide` to read the checklist alone or `--vcam-viewer` to open an ffplay viewer. Frame Forge keeps the five most recent session logs. `latest.log` points to the current one. Renamed logs are kept.

## Local laptop packages

After committing your changes and completing NVIDIA setup on the build host, run `scripts/build_laptop_release.sh`. It writes a source ZIP and two Docker bundles under `dist/laptop-<commit>/`. Run the extracted ZIP as a checkout using the steps above. For either Docker bundle, copy its directory intact and run `./start.sh` on a Linux host with Docker and access to your display and devices. Both bundles start offline. The base bundle works without RTX. Keep the private RTX bundle on compatible private systems since it includes local SDKs, bindings and GPU-specific models and needs a matching driver and Docker GPU runtime.

Public `v*` tags trigger publication of the base image and its matching setup helper on GHCR. Users download optional NVIDIA SDKs, engines, models and lighting environments to their own machines. [Third-party notices](../THIRD_PARTY_NOTICES.md)
