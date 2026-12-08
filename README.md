![Frame Forge](docs/images/frame-forge-github-banner.jpg)

**Like [EasyEffects](https://github.com/wwmm/easyeffects), for Linux video calls.**
Frame Forge gives you a native Linux desktop window to pre-crop your webcam, tune hardware V4L2 camera controls, blur or dim your background, and optionally run **NVIDIA RTX Eye Contact & AI Studio Relighting** — 100% locally on your computer, exposed as **Frame Forge Camera** for Zoom, Teams, Discord, and browsers.

## What works on your machine?

| Tier | What you get | Extra requirements |
| --- | --- | --- |
| **1. Base App**<br>*(any Linux PC)* | Live preview & **Split Before / After**, Stage-1 Pre-Crop, V4L2 webcam hardware sliders, Image Tune, Sample Loop, YAML presets & **Frame Forge Camera** (`v4l2loopback`) | **None** — 0 extra downloads, no NVIDIA GPU, no Docker, no API key |
| **2. CPU Background**<br>*(any laptop or desktop)* | **Background Blur (Bokeh)** & **Studio Dim** on CPU (~6 MB 1-click download in **Models & Setup**, loads live without restart) | **None** — no NVIDIA GPU, no Docker, no API key ([details](docs/setup/laptop-blur.md)) |
| **3. NVIDIA RTX Studio Pack**<br>*(optional advanced AI)* | **Eye Contact** (with optional Mic Gate), **GPU Background Blur / Studio Dim** & **AI Video Relighting** (0 ms live switching) | **Requires all 3:**<br>1. **Supported NVIDIA RTX GPU** *(see list below)*<br>2. **[Docker Engine + user access](docs/setup/docker-setup.md)** *(verified via `docker info`)*<br>3. **[Free personal NVIDIA NGC key](docs/setup/ngc-key-setup.md)** *(~2 min, no credit card)* |

<details>
<summary><b>Does my graphics card support the NVIDIA RTX Studio Pack?</b></summary>

<br>

The optional NVIDIA Maxine Studio effects require a Linux desktop with the proprietary NVIDIA driver and one of these **Tensor Core RTX architectures**:

- **GeForce RTX 20xx** *(Turing — Compute Capability `7.5`, incl. Titan RTX / Quadro RTX)*
- **GeForce RTX 30xx** *(Ampere — Compute Capability `8.6`, incl. RTX A2000–A6000)*
- **GeForce RTX 40xx** *(Ada Lovelace — Compute Capability `8.9`, incl. RTX Ada Workstation)*
- **GeForce RTX 50xx** *(Blackwell — Compute Capability `12.0`, incl. RTX PRO Blackwell)*

Quick terminal check (if `nvidia-smi` is installed):

```bash
nvidia-smi --query-gpu=name,compute_cap --format=csv,noheader
```

If the number at the end is `7.5`, `8.6`, `8.9`, or `12.0`, your GPU is supported.
**Using Intel, AMD, or GTX 10xx / 16xx?** Everything in **Base App** and **CPU Background** works without an RTX card.

</details>

> **Optional audio companion:** If [EasyEffects](https://github.com/wwmm/easyeffects) is installed, Frame Forge presets can automatically switch your EasyEffects audio preset and default PipeWire microphone/headphones together with your camera look. Completely optional.

## Install on Linux

> [!TIP]
> **No manual ZIP or source-code download needed.** Run the single command below in a terminal — it downloads the latest release, sets up the virtual camera, and adds **Frame Forge** to your Linux application menu. *(Only clone the repository if you want to [develop or test from source](docs/development.md).)*

You need a Linux desktop (Wayland or X11) with `bash`, `curl`, a webcam, and internet access during setup. On Ubuntu and Kubuntu, the installer can install `v4l2loopback` automatically (asks for `sudo`); on other distributions, install `v4l2loopback` for your running kernel if prompted.

```bash
curl -fsSL https://raw.githubusercontent.com/SirNoName2705/frame-forge/main/install.sh | bash
```

- **Recommended (`1 — Desktop`):** Type **`1`** and press **Enter** to accept the suggested `[Y/n]` defaults and folders. You can skip the optional NVIDIA Studio download with **Enter** and trigger it anytime later inside the app.
- **Container option (`2 — Docker`):** Choose **`2`** if you prefer keeping Python and app libraries inside a container (still opens the native desktop window and adds an app-menu launcher). Requires [Docker Engine with user permissions](docs/setup/docker-setup.md) → [Installer flow & Docker options](docs/setup/installer-flow.md).

## First call in 3 steps

1. **Open Frame Forge** from your Linux application menu. With **Live Camera** selected, your webcam appears immediately.
   - *Wrong webcam?* Pick yours under **Camera (V4L2) → Camera device**.
   - *Prefer German or Light/Dark mode?* Switch language and theme under **Settings**.
2. **Adjust & Activate:** Click **Edit Crop** to frame your face, tweak lighting or enable an effect *(download the 6 MB CPU Background model or paste your NGC key under **Models & Setup**)*, then click **Activate** (top-left) and **keep Frame Forge open** during your call.
3. **Select `Frame Forge Camera`** in the video settings of Zoom, Teams, Discord, or your browser (Jitsi / Google Meet).
   - *Firefox & Jitsi tip:* When Firefox opens its camera-permission popup, choose **`Frame Forge Camera`** directly in that popup before clicking *Allow* — your physical webcam is already opened by Frame Forge. *(If setup reused an existing loopback camera, select that camera's name instead.)*

![Frame Forge showing the Activate button and a before/after preview](docs/images/frame-forge-gui.png)

## Guides & Reference

- **Using the app:** [Crop, compare effects, Sample Loop & presets](docs/camera-and-effects.md) · [CPU Background Blur on laptops](docs/setup/laptop-blur.md)
- **Advanced AI & Docker setup:** [Docker installation & user permissions](docs/setup/docker-setup.md) · [2-minute free NVIDIA NGC key setup](docs/setup/ngc-key-setup.md) · [Installer flow](docs/setup/installer-flow.md) · [Running in Docker](docs/setup/docker-gui.md)
- **Developers & internals:** [Source checkout, CLI options & tests](docs/development.md) · [Architecture & latency benchmarks](docs/architecture.md)

Frame Forge is licensed under GPL-3.0-or-later with a Section 7 permission for optional user-provisioned hardware SDKs. [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
