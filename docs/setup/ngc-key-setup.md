# Get a Free NVIDIA NGC Key (2 Minutes)

> **100% Local — Why is a key needed at all?**
> Your webcam video **never** leaves your computer. Because NVIDIA's Maxine libraries cannot be bundled inside a public GitHub repository, Frame Forge uses your free personal key **once** to download the matching GPU model files straight into your local folder ([license details](../../THIRD_PARTY_NOTICES.md)).

**Before you start:** Make sure you have a supported NVIDIA RTX GPU (`RTX 20xx`–`50xx`) with the proprietary Linux driver and a [running local Docker Engine (`docker info` without `sudo`)](docker-setup.md).

---

## Step 1 — Sign in & open API Keys

1. Open **<https://org.ngc.nvidia.com/setup/api-keys>**.
2. Sign in or create a free NVIDIA account *(email verification only — **no credit card required**)*.
3. Click **Generate Personal Key** in the top-right corner.

<!-- TODO (Tobias): Add screenshot at docs/images/ngc-step-1-api-keys.png and uncomment: -->
<!-- ![Step 1 — Click Generate Personal Key on NVIDIA NGC](../images/ngc-step-1-api-keys.png) -->

## Step 2 — Enable "NGC Catalog" & copy the key

1. **Key Name:** enter any name (e.g. `frame-forge`).
2. **Services Included:** check **`NGC Catalog`** *(required so model downloads succeed)*.
3. Click **Generate Personal Key** and **copy the key immediately** — NVIDIA shows it only once.

<!-- TODO (Tobias): Add screenshot at docs/images/ngc-step-2-ngc-catalog-service.png and uncomment: -->
<!-- ![Step 2 — Check NGC Catalog under Services Included and copy the key](../images/ngc-step-2-ngc-catalog-service.png) -->

## Step 3 — Paste the key in Frame Forge

1. Open **Frame Forge** → tab **Models & Setup**.
2. Paste your key into **NGC API key** and click **Download / Verify**.
   *(The key is saved locally with `0600` owner-only permissions. The first download & TensorRT build takes several minutes.)*
3. Click **Restart now** when prompted so the native RTX libraries load cleanly.

<!-- TODO (Tobias): Add screenshot at docs/images/ngc-step-3-models-setup-tab.png and uncomment: -->
<!-- ![Step 3 — Paste key in Frame Forge Models & Setup](../images/ngc-step-3-models-setup-tab.png) -->

---

## Troubleshooting

- **`NGC login failed`:** Check that **`NGC Catalog`** was selected under *Services Included* in Step 2 and that no spaces or quotes were copied around the key.
- **`Cannot access Docker`:** Verify `docker info` works without `sudo` — see [Docker setup & user permissions](docker-setup.md).
- **Terminal / source-checkout alternative:** Put `NGC_API_KEY=...` in `.env` (`chmod 600 .env`) and run `./scripts/setup_nvidia_local.sh` (see [development guide](../development.md#optional-nvidia-setup-from-source)).
