#!/bin/bash
set -eu
runtime="$(mktemp -d)"
export XDG_RUNTIME_DIR="$runtime" PIPEWIRE_RUNTIME_DIR="$runtime"
export PULSE_SERVER="unix:$runtime/pulse/native"
export XDG_STATE_HOME="$runtime/state" XDG_CONFIG_HOME="$runtime/config"
export FRAME_FORGE_TEST_PIPEWIRE_ISOLATED=1
# WirePlumber 0.5 profiles can omit desktop hardware discovery.
mkdir -p "$XDG_CONFIG_HOME/wireplumber/wireplumber.conf.d"
cat > "$XDG_CONFIG_HOME/wireplumber/wireplumber.conf.d/99-test.conf" <<'CONF'
wireplumber.profiles = {
  main = {
    monitor.alsa = disabled
    monitor.alsa-midi = disabled
    monitor.bluez = disabled
    monitor.bluez-midi = disabled
  }
}
CONF
pipewire >"$runtime/pipewire.log" 2>&1 &
pw_pid=$!
wireplumber >"$runtime/wireplumber.log" 2>&1 &
wp_pid=$!
pipewire-pulse >"$runtime/pulse.log" 2>&1 &
pulse_pid=$!
trap 'kill "$pulse_pid" "$wp_pid" "$pw_pid" 2>/dev/null || true; wait || true; rm -rf "$runtime"' EXIT
for n in {1..40}; do
    if pactl info >/dev/null 2>&1; then
        break
    fi
    sleep .05
done
pactl info >/dev/null
"$@"
