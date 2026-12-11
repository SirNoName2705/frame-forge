# Run Frame Forge in Docker

> Historical instructions for previous releases. Docker app installation and the NVIDIA setup helper are archived for this release.
For a release installation, choose **2 (Docker)** in the [Linux installer](../README.md#install-on-linux). It detects the current desktop session and writes either a Compose project or a direct Docker command. Both allow model downloads and store user data in the selected host folder. For optional Studio downloads the installer can configure a per-user socket that runs the matching setup image on demand. Only the setup helper receives Docker daemon access.

## Running from a development checkout

Frame Forge runs its native Qt desktop window inside a Linux container and uses the host's Wayland or X11 session. The container does not bundle NVIDIA SDKs, models, or TensorRT engines. The optional RTX setup downloads those files with your personal NGC key into `local/nvidia/` on the host; they are mounted read-only into the application container.

## Requirements

- Linux desktop session with Wayland or X11
- Docker Engine with Compose v2
- For the virtual camera, host `v4l2loopback` and Linux headers for the running kernel
- For RTX effects, an NVIDIA RTX GPU, recent driver, NVIDIA Container Toolkit, and a personal NGC API key

The host needs no Python, `uv`, compiler, or NVIDIA SDK tools. The RTX setup uses a temporary helper container and the Docker socket. It downloads files only into `local/nvidia/`; the app container does not receive the NGC key.

## 1. Set up the virtual camera

On Ubuntu/Kubuntu, install and load the loopback module once:

```bash
sudo apt install v4l2loopback-dkms linux-headers-$(uname -r)
sudo modprobe v4l2loopback video_nr=10 card_label="Frame Forge Camera" exclusive_caps=1
```

If `/dev/video10` already exists as the Frame Forge virtual camera, continue to the next step. Otherwise, `scripts/setup_v4l2loopback.sh` can configure it persistently.

## 2. Start the desktop app

Open a terminal in your Linux desktop session. From the Frame Forge checkout on the host, run:

```bash
./docker/run.sh
```

A plain `docker run` does not connect the container to your desktop. If Qt reports `could not connect to display`, use the host starter above. To use an image you already pulled, run, for example:

```bash
FRAME_FORGE_IMAGE=ghcr.io/sirnoname2705/frame-forge:v0.1.0 ./docker/run.sh
```

The starter pulls `ghcr.io/<repository-owner>/frame-forge:latest` based on the GitHub origin URL. The release workflow labels the package with its source repository so GitHub can connect package access to the repository. If the image cannot be pulled, the starter builds the local base image instead. You can select an explicit image with `FRAME_FORGE_IMAGE=...`, or force a local build with `FRAME_FORGE_BUILD_LOCAL=1`.

On first run, the container receives available `/dev/video*` devices, the desktop display socket, and the PipeWire socket. Select the physical camera in Frame Forge, click **Activate**, and choose **Frame Forge Camera** in your video-call app. To try the app without a webcam, put a clip in `local/samples/` and select **Sample Loop**.

## 3. Optional RTX effects

The app starts with Docker networking disabled. To download models from inside the app, launch it with `FRAME_FORGE_DOCKER_NETWORK=bridge ./docker/run.sh`. PipeWire and PulseAudio use the host's local sockets in either mode.

Copy the example credentials file and enter your personal NGC key:

```bash
(umask 077; cp -n .env.example .env)
${EDITOR:-nano} .env
```

Then start the app as usual:

```bash
./docker/run.sh
```

With a working GPU runtime and key, the starter builds a temporary setup helper image, runs NVIDIA acquisition and MODNet engine generation in that GPU-enabled container, and stores the result in `local/nvidia/`. Existing files are retained and only missing artifacts are added. The temporary helper needs access to `/var/run/docker.sock` so its artifact downloads can use the host Docker daemon.

Without an RTX GPU or NGC key, Frame Forge starts in base mode with the Qt interface, CPU effects, camera controls, and sample loop. See the [NGC key guide](ngc-key-setup.md) for key creation and the optional GPU effect inventory.

On subsequent starts, the launcher checks the selected GPU's SDK files locally and reuses the installed TensorRT bindings. A complete installation starts only the app container. Set `FRAME_FORGE_FORCE_NVIDIA_SETUP=1` to run the setup helper again.

## Local image export

For offline handoff, build and export the base image:

```bash
docker compose --env-file /dev/null -f docker/compose.yaml build
docker save -o frame-forge-base.tar frame-forge:local-gui
```

Transfer the tar and repository checkout to a Linux machine with the same CPU architecture, then run:

```bash
docker load -i frame-forge-base.tar
FRAME_FORGE_IMAGE=frame-forge:local-gui ./docker/run.sh
```

The base image includes the application license and third-party notices. Proprietary NVIDIA files, NGC credentials, personal presets, samples, and logs stay outside the image.
