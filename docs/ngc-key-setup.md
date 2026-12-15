# Works Without a Key vs. 2-Minute NVIDIA NGC Setup

Frame Forge starts out of the box on Linux without an NVIDIA GPU or API key. Adding a free personal **NVIDIA NGC API key** on an RTX machine unlocks the optional NVIDIA Maxine Studio effects locally.

## At a Glance: Out of the Box vs. Free NGC Key (RTX)

| Works Immediately — **No NVIDIA Key, No RTX GPU Needed** | Unlocked with a **Free Personal NGC Key (NVIDIA RTX GPU)** |
| --- | --- |
| Native Qt6 desktop GUI (light/dark system theme) + `/dev/video10` virtual camera | **Eye Contact** (`libnvARPose` gaze redirection + natural look-away) |
| Live **Effect / Split Before-After / Hold: Before / Raw Source** preview | Optional **Mic Gate** (enable Eye Contact only while speaking) |
| Interactive **Stage-1 Pre-Crop** (drag, resize, arrow-key nudge) | **GPU Background Blur & Studio Dim** (`libnvVFX` AI Green Screen `Mode 2` + GPU bokeh) |
| **V4L2 hardware camera controls** (exposure, focus, white balance, 30 FPS profile) | **AI Video Relighting** (`libnvVFXRelighting` + 5 studio/outdoor HDRI lighting environments) |
| **Image Tune** (`CLAHE` shadow lift, `Cool ↔ Warm` color temp, post-crop sharpen) | Optional **MODNet TensorRT FP16** background fallback (`uv sync --extra rtx`) |
| **Sample Loop** & in-app clip recorder, **Fault simulation ("Kaputt")**, YAML presets, **EasyEffects** / PipeWire audio hooks & USB watchdog | **Local GPU processing** after the initial model download |

> **Why is a personal key needed for RTX effects?**
> Frame Forge downloads native Maxine libraries and models into your local, git-ignored `local/nvidia/` directory using your own NGC account. Review the SDK and model terms before accepting in Models & Setup or the command-line installer. The developer program restricts covered enterprise software to internal evaluation, development and testing. For unattended setup after reviewing the terms, pass `--accept-nvidia-eula` to `scripts/setup_nvidia_local.sh`. [Third-party notices](../THIRD_PARTY_NOTICES.md)

---

## Get a Free Personal NGC API Key in 2 Minutes (3 Steps)

The download requires a supported RTX GPU (Turing `sm75`, Ampere `sm86`, Ada `sm89`, or Blackwell `sm120`), the proprietary NVIDIA driver, and the NGC CLI. The native setup can install the CLI for you and uses `gcc` and `curl`.

### Step 1 — Open NVIDIA NGC API Keys & Sign In

1. Go to **<https://org.ngc.nvidia.com/setup/api-keys>**.
2. Sign in with your NVIDIA account, or create a free NVIDIA account (email verification only — **no credit card required**).
3. Click **Generate Personal Key** in the top-right corner *(or navigate via **Account Settings → API Keys → Generate Personal Key**)*.

<!-- Optional screenshot slot 1: drop screenshot at docs/images/ngc-step-1-api-keys.png and uncomment the line below -->
<!-- ![Step 1 — Click Generate Personal Key on NVIDIA NGC](images/ngc-step-1-api-keys.png) -->

### Step 2 — Select "NGC Catalog" & Copy the Key

1. **Key Name:** enter any label, for example `frame-forge-local`.
2. **Expiration:** choose e.g. `12 Months` or `Never Expire`.
3. **Services Included:** check **`NGC Catalog`** *(required to download the SDKs and GPU model profiles)*.
4. Click **Generate Personal Key** to confirm, then **copy the generated key immediately** — NVIDIA displays the secret only once.

<!-- Optional screenshot slot 2: drop screenshot at docs/images/ngc-step-2-ngc-catalog-service.png and uncomment the line below -->
<!-- ![Step 2 — Enable NGC Catalog under Services Included and copy the key](images/ngc-step-2-ngc-catalog-service.png) -->

### Step 3 — Provision Models in Frame Forge (GUI or CLI)

Choose whichever workflow you prefer:

#### Option A — In the Desktop App (Recommended)

1. Open **Frame Forge** from your application menu, then open the **Models & Setup** tab.
2. Set your NGC key in **Settings** and accept the NVIDIA terms for this session in **Models & Setup**.
3. For an audio model, open **Audio Effects (AFX)** and click **Download Feature** on the desired card. This installs the SDK core and the selected feature's models under `local/nvidia/afxsdk/`. **Install SDK Core Only** installs just the shared prerequisites and core.
4. After installing AR or VFX libraries, restart Frame Forge when prompted to activate them.

In Docker, the desktop app hides the setup tab. Provision the models on the host and make the resulting NVIDIA directory available to the container.

<!-- Optional screenshot slot 3: drop screenshot at docs/images/ngc-step-3-models-setup-tab.png and uncomment the line below -->
<!-- ![Step 3 — Paste NGC key in Frame Forge's Models & Setup tab](images/ngc-step-3-models-setup-tab.png) -->

#### Option B — From a development checkout

```bash
test -e .env || install -m 600 .env.example .env
# Edit .env and set: NGC_CLI_API_KEY=your_copied_key
./scripts/setup_nvidia_local.sh --install-ngc-cli
```

*(Optional)* If you also want the Apache-2.0 **MODNet TensorRT** fallback provider available alongside VideoFX, install the optional `rtx` Python extra:

```bash
uv sync --extra rtx
```

---

## Quick Troubleshooting

- **`NGC login failed`:** Verify that **`NGC Catalog`** was checked under *Services Included* when creating the key on `org.ngc.nvidia.com/setup/api-keys`, and make sure there are no stray spaces or quotes around the key.
- **Offline inventory check:** Run `./scripts/setup_nvidia_local.sh --verify` at any time to confirm all libraries, HDRIs, and GPU-matched model engines are in place without making network requests.

To diagnose a failed NVIDIA setup, launch Frame Forge with `FRAME_FORGE_LOG_LEVEL=DEBUG` and repeat the download or verification. In a portable checkout, `logs/latest.log` points to the current session. The last five sessions are retained across restarts. Launch with the default `INFO` level to turn off detailed setup logging.
