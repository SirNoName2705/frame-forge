#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
die() { echo "Error: $*" >&2; exit 1; }
[[ $EUID -ne 0 ]] || die "Run this as your desktop user, without sudo; the script requests sudo only for system packages and the camera module."
have_sudo() { [[ $EUID -eq 0 ]] || command -v sudo >/dev/null 2>&1; }
apt_install() {
    have_sudo || die "Install sudo or run this script as root to install: $*"
    if [[ $EUID -eq 0 ]]; then apt-get install -y "$@"; else sudo apt-get install -y "$@"; fi
}
apt_update() {
    if [[ $EUID -eq 0 ]]; then apt-get update; else sudo apt-get update; fi
}

if ! command -v apt-get >/dev/null 2>&1; then
    die "This quickstart currently supports Debian/Ubuntu based Linux. Install v4l2loopback, curl, and uv with your distribution's package manager."
fi

packages=()
command -v curl >/dev/null 2>&1 || packages+=(curl ca-certificates)
if ! modinfo v4l2loopback >/dev/null 2>&1; then
    packages+=("v4l2loopback-dkms" "linux-headers-$(uname -r)" build-essential)
fi
if ((${#packages[@]})); then
    echo "Installing required system packages: ${packages[*]}"
    apt_update
    apt_install "${packages[@]}"
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv for the current user"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || die "uv installation did not provide the uv command."

uv sync --locked
"$root/scripts/setup_v4l2loopback.sh"
"$root/scripts/install_desktop.sh"

if [[ -t 0 ]]; then
    printf 'Install optional NVIDIA RTX effects now? This needs Docker, NVIDIA Container Toolkit, and a personal NGC key [y/N] '
    read -r answer
    if [[ $answer == [yY] || $answer == [yY][eE][sS] ]]; then
        if ! command -v gcc >/dev/null 2>&1; then apt_update; apt_install build-essential; fi
        [[ -f .env ]] || (umask 077; cp .env.example .env)
        echo "Enter your NGC_API_KEY in $root/.env, then press Enter to continue."
        read -r
        "$root/scripts/setup_nvidia_local.sh"
    fi
fi

echo "Setup complete. Start Frame Forge with: uv run frame-forge"
echo "Select 'Frame Forge Camera' as the camera in your video-call app."
