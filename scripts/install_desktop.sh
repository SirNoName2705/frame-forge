#!/usr/bin/env bash
# Install (or uninstall) the Frame Forge desktop starter & icon into ~/.local/share/
# without requiring root/sudo. Works on KDE Plasma, GNOME, Hyprland, Xfce, etc.
#
# Usage:
#   ./scripts/install_desktop.sh              # install launcher + icon
#   ./scripts/install_desktop.sh --uninstall  # remove launcher + icon
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

DATA_HOME="${XDG_DATA_HOME:-${HOME}/.local/share}"

if [[ "${1:-}" == "--uninstall" || "${1:-}" == "-u" ]]; then
    uv run frame-forge --uninstall-desktop
    echo "Removed Frame Forge desktop entry and icon from ${DATA_HOME}."
    exit 0
fi

uv run frame-forge --install-desktop
echo "Installed Frame Forge into your application menu:"
echo "  Launcher: ${DATA_HOME}/applications/frame-forge.desktop"
echo "  Icon:     ${DATA_HOME}/icons/hicolor/256x256/apps/frame-forge.png"
