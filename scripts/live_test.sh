#!/usr/bin/env bash
# Quick live test helper: starts frame-forge headless virtual camera + opens ffplay preview.
# Closing the ffplay window (q / Esc) or pressing Ctrl+C stops frame-forge cleanly.
#
# Usage:
#   ./scripts/live_test.sh                  # Default preset: "Fancy Eyes" + ffplay window
#   ./scripts/live_test.sh "Normal Meeting" # Custom preset + ffplay window
#   ./scripts/live_test.sh --no-player      # Headless virtual camera only (e.g. for Browser/Zoom)

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PRESET="Fancy Eyes"
OPEN_PLAYER=1
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-player)
            OPEN_PLAYER=0
            shift
            ;;
        --preset)
            PRESET="${2:?Missing preset name after --preset}"
            shift 2
            ;;
        --*)
            EXTRA_ARGS+=("$1")
            shift
            ;;
        *)
            PRESET="$1"
            shift
            ;;
    esac
done

VCAM_DEV="${FRAME_FORGE_VCAM_DEVICE:-/dev/video10}"
FF_PID=""

cleanup() {
    if [[ -n "$FF_PID" ]] && kill -0 "$FF_PID" 2>/dev/null; then
        kill -INT "$FF_PID" 2>/dev/null || true
        wait "$FF_PID" 2>/dev/null || true
    fi
}
trap cleanup INT TERM EXIT

echo "[live_test] Starting frame-forge (preset='${PRESET}', vcam='${VCAM_DEV}', usb-watchdog=on)..."
uv run frame-forge \
    --headless \
    --source camera \
    --preset "$PRESET" \
    --usb-watchdog \
    --activate \
    "${EXTRA_ARGS[@]}" &
FF_PID=$!

# Wait briefly for NVIDIA SDK + v4l2loopback writer to initialize
for _ in {1..30}; do
    if ! kill -0 "$FF_PID" 2>/dev/null; then
        wait "$FF_PID"
        exit $?
    fi
    if fuser "$VCAM_DEV" >/dev/null 2>&1; then
        break
    fi
    sleep 0.1
done

if [[ "$OPEN_PLAYER" -eq 0 ]]; then
    echo "[live_test] Virtual camera active on ${VCAM_DEV}. Press Ctrl+C to stop."
    wait "$FF_PID"
    exit 0
fi

if ! command -v ffplay >/dev/null 2>&1; then
    echo "[live_test] ffplay not found; keeping virtual camera active on ${VCAM_DEV} (Ctrl+C to stop)."
    wait "$FF_PID"
    exit 0
fi

sleep 0.4
echo "[live_test] Opening ffplay on ${VCAM_DEV} (press 'q' or Esc in ffplay to stop everything)..."
ffplay \
    -loglevel warning \
    -window_title "Frame Forge Live Test — ${PRESET} (${VCAM_DEV})" \
    -f v4l2 \
    -framerate 30 \
    -video_size 1920x1080 \
    "$VCAM_DEV"
