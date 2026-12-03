#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
remote=$(git remote get-url origin 2>/dev/null || true)
owner=${FRAME_FORGE_GHCR_OWNER:-}
if [[ -z "$owner" && "$remote" =~ github\.com[:/]([^/]+)/[^/]+ ]]; then owner=${BASH_REMATCH[1],,}; fi
image=${FRAME_FORGE_IMAGE:-}
if [[ -z "$image" && -n "$owner" ]]; then image="ghcr.io/$owner/frame-forge:latest"; fi
image=${image:-frame-forge:local-gui}
if [[ ${FRAME_FORGE_BUILD_LOCAL:-0} == 1 ]]; then
    docker compose --env-file /dev/null -f docker/compose.yaml build
    image=frame-forge:local-gui
elif ! docker image inspect "$image" >/dev/null 2>&1; then
    if [[ "$image" == frame-forge:local-gui ]]; then
        docker compose --env-file /dev/null -f docker/compose.yaml build
    else
        docker pull "$image" || {
            echo "Could not pull $image; building the local base image instead." >&2
            docker compose --env-file /dev/null -f docker/compose.yaml build
            image=frame-forge:local-gui
        }
    fi
fi

uid=$(id -u)
gid=$(id -g)
local_dir=${FRAME_FORGE_LOCAL_DIR:-$root/local}
mkdir -p "$local_dir"/{container-state/config,container-logs,samples,presets}
local_dir=$(cd "$local_dir" && pwd)
host_runtime=${XDG_RUNTIME_DIR:-/run/user/$uid}
runtime=/run/user/$uid
args=(--rm --init --network "${FRAME_FORGE_DOCKER_NETWORK:-none}" --user "$uid:$gid" --tmpfs "$runtime:mode=0700,uid=$uid,gid=$gid"
      -e "XDG_RUNTIME_DIR=$runtime" -e HOME=/state -e XDG_CONFIG_HOME=/state/config
      -e FRAME_FORGE_LOCAL_DIR=/state -e FRAME_FORGE_LOGS_DIR=/state/logs
      -v "$local_dir/container-state:/state" -v "$local_dir/container-logs:/state/logs"
      -v "$local_dir/samples:/state/samples" -v "$local_dir/presets:/state/presets")

declare -A groups=()
if video=$(getent group video); then
    IFS=: read -r _ _ video_gid _ <<< "$video"
    groups[$video_gid]=1
fi
if [[ ${FRAME_FORGE_VIDEO_DEVICES:-auto} == auto ]]; then
    for device in /dev/video*; do
        [[ -c "$device" ]] || continue
        args+=(--device "$device")
        groups[$(stat -c %g "$device")]=1
    done
    [[ ! -d /dev/v4l/by-id ]] || args+=(-v /dev/v4l/by-id:/dev/v4l/by-id:ro)
fi
for group in "${!groups[@]}"; do args+=(--group-add "$group"); done

wayland=${WAYLAND_DISPLAY:-wayland-0}
wayland_socket=$wayland
[[ $wayland == /* ]] || wayland_socket=$host_runtime/$wayland
if [[ -S "$wayland_socket" ]]; then
    args+=(-v "$wayland_socket:$runtime/wayland-0" -e WAYLAND_DISPLAY=wayland-0)
    platform='wayland;xcb'
else
    platform=xcb
fi
if [[ -n ${DISPLAY:-} && -d /tmp/.X11-unix ]]; then
    args+=(-e DISPLAY -v /tmp/.X11-unix:/tmp/.X11-unix:ro)
    auth=${XAUTHORITY:-$HOME/.Xauthority}
    [[ ! -f "$auth" ]] || args+=(-v "$auth:/tmp/frame-forge.xauth:ro" -e XAUTHORITY=/tmp/frame-forge.xauth --hostname "$(hostname)")
fi
args+=(-e "QT_QPA_PLATFORM=${QT_QPA_PLATFORM:-$platform}")
[[ ! -S "$host_runtime/pipewire-0" ]] || args+=(-v "$host_runtime/pipewire-0:$runtime/pipewire-0")
if [[ -S "$host_runtime/pulse/native" ]]; then
    args+=(-v "$host_runtime/pulse/native:$runtime/pulse/native" -e "PULSE_SERVER=unix:$runtime/pulse/native")
fi
kde=${FRAME_FORGE_KDEGLOBALS:-${XDG_CONFIG_HOME:-$HOME/.config}/kdeglobals}
[[ ! -f "$kde" ]] || args+=(-v "$kde:/state/config/kdeglobals:ro")

case ${FRAME_FORGE_LAPTOP_VARIANT:-} in
    base) exec docker run "${args[@]}" "$image" "$@" ;;
    rtx)
        exec docker run "${args[@]}" --gpus all -e "FRAME_FORGE_GPU_ID=${FRAME_FORGE_GPU_ID:-0}" \
            -e PYTHONPATH=/state/nvidia/python312 -v /state/nvidia "$image" "$@" ;;
esac

# Read only the key field as data. The application container never receives it.
key=${NGC_API_KEY:-}
if [[ ! -v NGC_API_KEY && -r .env ]]; then
    while IFS= read -r line || [[ -n $line ]]; do
        if [[ $line =~ ^[[:space:]]*(export[[:space:]]+)?NGC_API_KEY[[:space:]]*=(.*)$ ]]; then
            key=${BASH_REMATCH[2]}
            key=${key//[[:space:]]/}
            key=${key//\"/}
            key=${key//\'/}
            break
        fi
    done < .env
fi
gpu=${FRAME_FORGE_GPU_ID:-0}
bindings="$local_dir/nvidia/python312"
bindings_ready() {
    [[ -s "$bindings/tensorrt_bindings/__init__.py" && -s "$bindings/tensorrt_bindings/tensorrt.so" ]]
}
sdk_ready() {
    [[ ${FRAME_FORGE_FORCE_NVIDIA_SETUP:-0} != 1 && -d "$local_dir/nvidia" ]] || return 1
    env -u CUDA_VISIBLE_DEVICES -u CUDA_DEVICE_ORDER FRAME_FORGE_GPU_ID="$gpu" FRAME_FORGE_LOCAL_DIR="$local_dir" \
        bash scripts/setup_nvidia_local.sh --verify >/dev/null 2>&1
}
setup_sdk() {
    docker run --rm --network none --gpus all --entrypoint nvidia-smi "$image" -L >/dev/null 2>&1 || return 1
    setup_image=frame-forge:setup-helper
    if ! docker image inspect "$setup_image" >/dev/null 2>&1; then
        docker build -f docker/Dockerfile.setup -t "$setup_image" . || return 1
    fi
    NGC_API_KEY="$key" FRAME_FORGE_GPU_ID="$gpu" \
        FRAME_FORGE_LOCAL_DIR="$local_dir" UV_PROJECT_ENVIRONMENT=/tmp/frame-forge-venv \
        docker run --rm --gpus all --user "$uid:$gid" \
        -e NGC_API_KEY -e FRAME_FORGE_GPU_ID -e FRAME_FORGE_LOCAL_DIR \
        -e UV_PROJECT_ENVIRONMENT \
        --group-add "$(stat -c %g /var/run/docker.sock)" \
        -v /var/run/docker.sock:/var/run/docker.sock \
        -v "$root:/workspace:ro" -v "$local_dir:$local_dir" -w /workspace \
        --entrypoint bash "$setup_image" scripts/setup_nvidia_local.sh
}
if [[ -n "$key" && "$key" != your_ngc_api_key_here ]]; then
    if sdk_ready || setup_sdk; then
        mkdir -p "$bindings"
        if bindings_ready || docker run --rm --user "$uid:$gid" -e HOME=/tmp -v "$bindings:/bindings" \
            --entrypoint uv "$image" pip install --no-cache --target /bindings 'tensorrt-cu12-bindings==10.9.0.34'; then
            # A warm cache does not guarantee Docker still has its GPU runtime.
            if docker run "${args[@]}" --gpus all -e "FRAME_FORGE_GPU_ID=$gpu" \
                -e PYTHONPATH=/state/nvidia/python312 -v "$local_dir/nvidia:/state/nvidia:ro" "$image" "$@"; then
                exit 0
            else
                code=$?
                [[ $code == 125 ]] || exit "$code"
                echo "Docker could not start the GPU container. Starting in base mode." >&2
            fi
        else
            echo "TensorRT bindings unavailable. Starting in base mode." >&2
        fi
    else
        echo "NVIDIA setup incomplete. Starting in base mode." >&2
    fi
fi
exec docker run "${args[@]}" "$image" "$@"
