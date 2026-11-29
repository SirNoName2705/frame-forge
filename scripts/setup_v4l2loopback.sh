#!/usr/bin/env bash
# Idempotent host setup for the frame-forge virtual camera (v4l2loopback + systemd uaccess ACL).
# Creates a persistent /dev/video10 ("Frame Forge Camera") accessible to the active desktop user
# without requiring root privileges at application runtime or manual 'video' group membership.

set -euo pipefail

VIDEO_NR="${FRAME_FORGE_VIDEO_NR:-10}"
CARD_LABEL="${FRAME_FORGE_CARD_LABEL:-Frame Forge Camera}"

if [[ "${EUID}" -ne 0 ]]; then
    echo "Re-running with sudo to configure /etc/{modules-load.d,modprobe.d,udev/rules.d}..."
    exec sudo FRAME_FORGE_VIDEO_NR="${VIDEO_NR}" FRAME_FORGE_CARD_LABEL="${CARD_LABEL}" bash "$0" "$@"
fi

if ! modinfo v4l2loopback >/dev/null 2>&1; then
    echo "Error: v4l2loopback kernel module not found. Install 'v4l2loopback-dkms' first." >&2
    exit 1
fi

install -d -m 0755 /etc/modules-load.d /etc/modprobe.d /etc/udev/rules.d

cat >/etc/modules-load.d/frame-forge-v4l2loopback.conf <<'EOF'
v4l2loopback
EOF

cat >/etc/modprobe.d/frame-forge-v4l2loopback.conf <<EOF
options v4l2loopback devices=1 video_nr=${VIDEO_NR} card_label="${CARD_LABEL}" exclusive_caps=1
EOF

# Must run before /usr/lib/udev/rules.d/73-seat-late.rules so systemd-logind applies the uaccess ACL.
cat >/etc/udev/rules.d/70-frame-forge-v4l2loopback.rules <<EOF
SUBSYSTEM=="video4linux", KERNEL=="video${VIDEO_NR}", TAG+="uaccess"
EOF

udevadm control --reload-rules
modprobe -r v4l2loopback 2>/dev/null || true
modprobe v4l2loopback
udevadm trigger --subsystem-match=video4linux --sysname-match="video${VIDEO_NR}"
udevadm settle

echo "Configured /dev/video${VIDEO_NR} (${CARD_LABEL}) with systemd uaccess ACL."
