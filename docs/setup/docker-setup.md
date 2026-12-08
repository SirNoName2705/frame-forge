# Docker setup & user permissions

> **Do you actually need Docker?**
> - **Base features & CPU Background Blur:** **No.** Choose **1 (Desktop)** in the [Linux installer](../../README.md#install-on-linux) — Docker is not used at all.
> - **NVIDIA RTX Studio Pack (Eye Contact, GPU Blur, AI Relighting):** **Yes.** Even in a native Desktop install, Frame Forge uses Docker once to pull and unpack the GPU-matched NVIDIA Maxine model files into your local directory.
> - **Container install mode (`2 — Docker`):** **Yes.** Docker runs the Frame Forge container whenever you launch the app.

---

## 1. Install Docker Engine (not Docker Desktop)

Frame Forge expects the standard Linux **Docker Engine** daemon (`dockerd`) on your host so it can access `/dev/video*` devices and your local GPU drivers directly.

Follow the official Docker Engine guide for your distribution:

- **Ubuntu / Kubuntu / Linux Mint:** [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- **Debian:** [Install Docker Engine on Debian](https://docs.docker.com/engine/install/debian/)
- **Fedora:** [Install Docker Engine on Fedora](https://docs.docker.com/engine/install/fedora/)
- **Arch / Manjaro / EndeavourOS:** `sudo pacman -S docker docker-compose`

Ensure the service is started and enabled:

```bash
sudo systemctl enable --now docker
```

---

## 2. Allow your Linux user to run Docker without `sudo`

Both the installer and the in-app **Models & Setup** downloader run as your normal desktop user. If `docker info` fails with `permission denied`, add your user to the `docker` group once:

```bash
sudo usermod -aG docker "$USER"
```

**Important:** Group changes apply only to **new login sessions**. Log out of your Linux desktop session and sign back in (or reboot), then verify access in a terminal:

```bash
docker info
```

If `docker info` prints server details without asking for `sudo` and without a socket permission error, Docker is ready for Frame Forge. See Docker's [Linux post-installation steps](https://docs.docker.com/engine/install/linux-postinstall/) for background and security notes.

---

## 3. Extra step only for Container Mode (`2 — Docker`) with NVIDIA RTX

- **Native Desktop Mode (`1 — Desktop`):** No NVIDIA Container Toolkit is required — the host Python process uses your normal NVIDIA Linux driver directly, and Docker only extracts the SDK/model files.
- **Container Mode (`2 — Docker`) with GPU effects:** Install the **[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)** so containers can access `--gpus` on your host, then restart Docker (`sudo systemctl restart docker`).

Next step for RTX effects: [Get a free personal NVIDIA NGC API key (`ngc-key-setup.md`)](ngc-key-setup.md).
