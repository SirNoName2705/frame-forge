FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    UV_PROJECT_ENVIRONMENT=/opt/frame-forge-venv \
    UV_CACHE_DIR=/tmp/uv-cache \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1

# Runtime dependencies for PySide6 (Wayland/XCB), OpenCV, NVIDIA's SDKs, and V4L2.
RUN apt-get update && apt-get install -y --no-install-recommends \
      fonts-noto-cjk \
      fonts-noto-core \
      libdbus-1-3 \
      libegl1 \
      libfontconfig1 \
      libgl1 \
      libglib2.0-0 \
      libgomp1 \
      libxkbcommon0 \
      libxkbcommon-x11-0 \
      libwayland-client0 \
      libwayland-cursor0 \
      libwayland-egl1 \
      libxcb-cursor0 \
      libxcb-icccm4 \
      libxcb-image0 \
      libxcb-keysyms1 \
      libxcb-randr0 \
      libxcb-render-util0 \
      libxcb-shape0 \
      libxcb-shm0 \
      libxcb-sync1 \
      libxcb-xfixes0 \
      libxcb-xinerama0 \
      libxcb-xkb1 \
      libxcb1 \
      pipewire-bin \
      wireplumber \
      pulseaudio-utils \
      ffmpeg \
      v4l-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE THIRD_PARTY_NOTICES.md ./
COPY src ./src
COPY data ./data
COPY scripts/native_install.py scripts/osrelease_shim.c scripts/setup_modnet_local.sh scripts/setup_nvidia_local.sh ./scripts/
RUN uv sync --locked --no-dev --no-editable && uv cache clean

ENTRYPOINT ["/opt/frame-forge-venv/bin/frame-forge"]
