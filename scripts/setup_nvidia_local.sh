#!/usr/bin/env bash
# Install into a host directory that can also be mounted in the application container.
set +x
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_file="$root/.env"
verify=0
from_gui=0
die() { echo "ERROR: $*" >&2; exit 1; }
usage() {
    cat <<'HELP'
Usage: scripts/setup_nvidia_local.sh [--env-file PATH] [--verify]
Install missing files on the target Linux RTX host. For a container, mount the
resulting nvidia/ directory at the app's local/nvidia/ path on that same GPU.
--verify checks the selected GPU's file inventory without downloads or writes.
Environment overrides .env: FRAME_FORGE_LOCAL_DIR, FRAME_FORGE_GPU_ID (default 0),
SKIP_VFX_SDK=1, NGC_API_KEY. Only NVIDIA acquisition needs the key and Docker.
HELP
}
while (($#)); do
    case "$1" in
        --env-file)
            [[ $# -ge 2 && -f "$2" && -r "$2" ]] || die "--env-file needs a readable file"
            env_file="$2"; shift 2 ;;
        --verify) verify=1; shift ;;
        --from-gui) from_gui=1; shift ;;
        -h|--help) usage; exit ;;
        *) die "Unknown option (see --help)" ;;
    esac
done

# Read configuration as data. Never execute commands in a credentials file.
if [[ -f "$env_file" ]]; then
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ "$line" =~ ^[[:space:]]*(export[[:space:]]+)?(NGC_API_KEY|FRAME_FORGE_LOCAL_DIR|FRAME_FORGE_GPU_ID|MAXINE_NIM_IMAGE|RELIGHT_NIM_IMAGE|SKIP_VFX_SDK)[[:space:]]*=(.*)$ ]] || continue
        name=${BASH_REMATCH[2]}
        value=${BASH_REMATCH[3]%$'\r'}
        value="${value#"${value%%[![:space:]]*}"}"
        value="${value%"${value##*[![:space:]]}"}"
        case "$value" in \"*\") value=${value:1:-1} ;; \'*\') value=${value:1:-1} ;; esac
        [[ -v "$name" ]] || printf -v "$name" '%s' "$value"
    done < "$env_file"
fi

if ((from_gui)); then
    IFS= read -r NGC_API_KEY || die "No setup request received."
    [[ $NGC_API_KEY =~ ^[A-Za-z0-9._+/=~-]*$ ]] || die "Invalid key."
    export NGC_API_KEY
elif [[ -n ${FRAME_FORGE_SETUP_SOCKET:-} && $verify == 0 ]]; then
    # Send the key as data over the private user socket, never as a process argument.
    export NGC_API_KEY
    exec python3 - <<'PY'
import os
import socket
import sys

with socket.socket(socket.AF_UNIX) as client:
    client.connect(os.environ["FRAME_FORGE_SETUP_SOCKET"])
    client.sendall(os.environ.get("NGC_API_KEY", "").encode() + b"\n")
    client.shutdown(socket.SHUT_WR)
    with client.makefile("rb") as stream:
        for line in stream:
            if line.startswith(b"FRAME_FORGE_EXIT="):
                sys.exit(int(line.partition(b"=")[2]))
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
sys.exit("The host setup helper disconnected.")
PY
fi

local_dir="${FRAME_FORGE_LOCAL_DIR:-$root/local}"
[[ "$local_dir" = /* ]] || local_dir="$root/$local_dir"
dest="$local_dir/nvidia"
gpu="${FRAME_FORGE_GPU_ID:-0}"
[[ "$gpu" =~ ^[0-9]+$ ]] || die "FRAME_FORGE_GPU_ID must be a non-negative GPU index"
# CUDA ordinals can differ from nvidia-smi indices, especially with CUDA_VISIBLE_DEVICES.
if ((verify)) && ! command -v python3 >/dev/null; then
    # The helper recorded the capability for the CUDA ordinal. Re-probe in the
    # helper if the visible GPUs changed since that installation.
    read -r cap < "$dest/.compute-capability-gpu$gpu"
    if command -v nvidia-smi >/dev/null; then
        nvidia-smi -L | cmp -s - "$dest/.gpu-list-$gpu" || die "GPU inventory changed"
    fi
    [[ "$cap" =~ ^[0-9]+\.[0-9]+$ ]] || die "Unknown compute capability for GPU $gpu"
else
    cap=$(python3 - "$gpu" <<'PYGPU'
import ctypes
import sys

driver = ctypes.CDLL("libcuda.so.1")
device, major, minor = (ctypes.c_int() for _ in range(3))
if (driver.cuInit(0) or driver.cuDeviceGet(ctypes.byref(device), int(sys.argv[1]))
        or driver.cuDeviceComputeCapability(ctypes.byref(major), ctypes.byref(minor), device)):
    sys.exit(1)
print(f"{major.value}.{minor.value}")
PYGPU
    ) || die "Cannot query CUDA GPU $gpu. Check the NVIDIA driver and FRAME_FORGE_GPU_ID."
fi
sm=${cap/./}
ar_image="${MAXINE_NIM_IMAGE:-nvcr.io/nim/nvidia/maxine-eye-contact@sha256:808d47cd003bfc82fdb0055e591a3e8d238bcf6fe966a7d9e9666892266de612}"
vfx_image="${RELIGHT_NIM_IMAGE:-nvcr.io/nim/nvidia/relighting:1.2.0}"
ar_src=/opt/tritonserver/backends/nv_arsdk_backend/arsdk_lib
vfx_src=/opt/tritonserver/backends/nv_vfxsdk_backend
onnx=models/modnet_webcam_fp16.onnx
engine="models/modnet_512x288_gpu${gpu}_fp16.engine"
shim=arsdk/libosrelease_shim.so

ar_libs=(libNVCVImage.so{,.1,.1.2,.1.2.0} libnvARPoseLocal.so{,.1,.1.2,.1.2.0}
    libnvAR{FaceBoxDetection,LandmarkDetection,GazeRedirection}.so)
ar_deps=(libcudart.so.12 libcublas{,Lt}.so.12 libnpp{c,ial,icc,idei,if,ig,im,isu}.so.12
    libcudnn{,_graph,_ops,_cnn,_adv,_heuristic,_engines_precompiled,_engines_runtime_compiled}.so.9
    libnvinfer{,_dispatch,_plugin}.so.10
    libnvrtc.so.12 libnvrtc-builtins.so.12.8)
# [MODNET-FALLBACK-GATE: BL-0076] Only fetch the 1.83 GiB TensorRT builder resource + ONNX parser
# and build the MODNet fallback engine when NVIDIA VideoFX AIGS is explicitly skipped (SKIP_VFX_SDK=1).
modnet_build_deps=(libnvonnxparser.so.10 libnvinfer_builder_resource.so.10.9.0)
if [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then
    ar_deps+=("${modnet_build_deps[@]}")
fi
ar_models=(face_and_landmark_detector_119_fp32 face_detection_multiprofile
    faceland_fp16_multiprofile_{68,126}_mode{0,1} gazeredir_{encoder,decoder}_fp16_multiprofile)
ar_models=("${ar_models[@]/%/_${sm}.engine.trtpkg}")
vfx_libs=(libNVCVImage.so{,.1,.1.1,.1.1.0} libVideoFXLocal.so{,.1,.1.1,.1.1.0}
    libnvVFX{BackgroundBlur,GreenScreen,Relighting}.so)
vfx_deps=(libnppist.so.12 libnppitc.so.12)
vfx_models=("AIGS_288x512_${sm}_m2.engine.trtpkg" relight_{0th,nth}frame_perf_"${sm}".engine.trtpkg)
polyhaven_user_agent="FrameForge/0.1.0 (+https://github.com/SirNoName2705/frame-forge)"
polyhaven_hdrs=(
    "glasshouse_interior_1k.hdr|glasshouse_interior_4k.hdr|b15f510134f09a63409f063151f9d650f0265b5c6a3f92c1533e4efad5ac8235"
    "cobblestone_street_night_1k.hdr|cobblestone_street_night_4k.hdr|d12d245f4202d9fafe426c2b100f10e9a64981023ed762b24ec568c29289a326"
)

ready() { [[ -f "$dest/$1" && -s "$dest/$1" ]]; }
auth_dir=
stage=
progress_pid=
stop_progress() {
    if [[ -n $progress_pid ]]; then
        kill "$progress_pid" 2>/dev/null || true
        wait "$progress_pid" 2>/dev/null || true
        progress_pid=
    fi
}
cleanup() {
    stop_progress
    if [[ -n "$auth_dir" ]]; then rm -rf -- "$auth_dir"; fi
    if [[ -n "$stage" ]]; then rm -rf -- "$stage"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
prepare() {
    [[ -z "$stage" ]] || return 0
    mkdir -p -- "$dest"
    stage=$(mktemp -d "$dest/.setup.XXXXXXXX")
}
authenticate() {
    [[ -z "$auth_dir" ]] || return 0
    [[ -n "${NGC_API_KEY:-}" && "$NGC_API_KEY" != your_ngc_api_key_here ]] ||
        die "Set NGC_API_KEY in the environment or --env-file (NGC Catalog key from org.ngc.nvidia.com/setup/api-keys)."
    command -v docker >/dev/null || die "Install Docker and start its daemon to acquire NVIDIA files."
    docker info >/dev/null 2>&1 || die "Cannot access Docker. Check the daemon and your permissions."
    auth_dir=$(mktemp -d)
    printf '{"auths":{"nvcr.io":{}}}\n' > "$auth_dir/config.json"
    printf '%s\n' "$NGC_API_KEY" | docker --config "$auth_dir" login nvcr.io -u '$oauthtoken' --password-stdin >/dev/null 2>&1 ||
        die "NGC login failed. Check connectivity and renew the NGC Catalog key in --env-file or NGC_API_KEY."
}

# Install each finished file atomically, never replacing an existing entry.
publish() {
    local src=$1 rel=$2
    [[ -f "$src" && -s "$src" ]] || die "Source did not provide $rel"
    mkdir -p -- "$(dirname "$dest/$rel")"
    ln -LT -- "$src" "$dest/$rel" 2>/dev/null || ready "$rel" || die "Cannot install $rel"
}

# source is either an SDK directory, the image linker cache, or an NGC model profile.
group() {
    local dir=$1 image=$2 source=$3
    shift 3
    local file
    local -a missing=()
    for file in "$@"; do
        ready "$dir/$file" && continue
        if ((verify)); then echo "Missing or empty: $dir/$file" >&2; incomplete=1; continue; fi
        [[ ! -e "$dest/$dir/$file" && ! -L "$dest/$dir/$file" ]] ||
            die "Existing $dir/$file is empty or invalid. Inspect it or install to a fresh directory."
        missing+=("$file")
    done
    ((${#missing[@]})) || return 0
    authenticate
    prepare
    if ! docker image inspect "$image" >/dev/null 2>&1; then
        docker --config "$auth_dir" pull "$image" || die "Cannot pull $image. Check NGC Catalog access."
    fi
    local work
    work=$(mktemp -d "$stage/group.XXXXXXXX")
    local host_work=${FRAME_FORGE_HOST_NVIDIA_DIR:-$dest}/${work#"$dest"/}
    local -a run=(docker run --rm --user "$(id -u):$(id -g)" -v "$host_work:/out")
    echo "Installing ${#missing[@]} files in $dir from $image"
    if [[ "$source" == profile ]]; then
        # Both pinned NIM images ship PyYAML and the version-matched profile tool.
        local profile
        profile=$(docker run --rm --entrypoint python3 "$image" -c '
import sys, yaml
with open("/opt/nim/etc/default/model_manifest.yaml") as manifest:
    for profile in yaml.safe_load(manifest)["profiles"]:
        if str(profile["tags"].get("compute_capability")) == sys.argv[1]:
            print(profile["id"])
            break
' "$cap")
        [[ "$profile" =~ ^[0-9a-f]{64}$ ]] || die "No model profile for GPU $gpu (SM $sm) in $image."
        echo "Downloading the NVIDIA model profile for SM $sm. This can take several minutes."
        # The profile tool can emit credentials in diagnostics. Report elapsed time independently.
        (
            SECONDS=0
            while sleep 15 >/dev/null 2>&1; do
                printf 'Still downloading NVIDIA models (%ds elapsed).\n' "$SECONDS"
            done
        ) &
        progress_pid=$!
        NGC_API_KEY="$NGC_API_KEY" "${run[@]}" -e NGC_API_KEY -e HOME=/out \
            --entrypoint create-model-store "$image" --profile "$profile" --model-store /out/store \
            --model-cache-path /out/cache --direct >/dev/null 2>&1 ||
            die "NGC model download failed for SM $sm. Check model access, network and free space."
        stop_progress
        for file in "${missing[@]}"; do
            local model
            model=$(find -L "$work/store" -type f -name "$file" -print -quit)
            publish "$model" "$dir/$file"
        done
    else
        "${run[@]}" -e BASH_ENV=/dev/null --entrypoint bash "$image" -euc '
            source_dir=$1; shift
            for file; do
                path="$source_dir/$file"
                if [[ "$source_dir" == deps ]]; then
                    path=$(ldconfig -p | awk -v lib="$file" '\''$1 == lib && !found {print $NF; found=1}'\'')
                    if [[ -z "$path" ]]; then
                        path=$(find /usr/lib/x86_64-linux-gnu /usr/local/cuda/targets/x86_64-linux/lib -name "$file" -print -quit)
                    fi
                fi
                cp -L -- "$path" "/out/$file"
            done' -- "$source" "${missing[@]}"
        for file in "${missing[@]}"; do publish "$work/$file" "$dir/$file"; done
    fi
    rm -rf -- "$work"
}

polyhaven_hdr_inventory() {
    local entry hdr_1k hdr_4k sha
    for entry in "${polyhaven_hdrs[@]}"; do
        IFS='|' read -r hdr_1k hdr_4k sha <<< "$entry"
        if ((verify)); then
            if ready "vfxsdk/hdr/$hdr_1k" || ready "vfxsdk/hdr/$hdr_4k"; then
                continue
            fi
            echo "Missing or empty: vfxsdk/hdr/$hdr_1k" >&2
            incomplete=1
            continue
        fi
        ready "vfxsdk/hdr/$hdr_1k" && continue
        [[ ! -e "$dest/vfxsdk/hdr/$hdr_1k" && ! -L "$dest/vfxsdk/hdr/$hdr_1k" ]] ||
            die "Existing vfxsdk/hdr/$hdr_1k is empty or invalid. Inspect it or install to a fresh directory."
        prepare
        echo "Downloading CC0 1K HDRI $hdr_1k from Poly Haven"
        local -a curl_progress=(--silent)
        if [[ -t 2 ]]; then curl_progress=(--progress-bar); fi
        curl -fSL "${curl_progress[@]}" --retry 2 -A "$polyhaven_user_agent" \
            -o "$stage/$hdr_1k" \
            "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/$hdr_1k"
        (cd "$stage" && printf '%s  %s\n' "$sha" "$hdr_1k" | sha256sum -c -)
        publish "$stage/$hdr_1k" "vfxsdk/hdr/$hdr_1k"
    done
}

inventory() {
    local total_steps=4
    if [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then total_steps=5; fi
    if ((!verify)); then echo "[1/$total_steps] Checking Eye Contact files"; fi
    group arsdk "$ar_image" "$ar_src" "${ar_libs[@]}"
    group arsdk/models "$ar_image" "$ar_src/models" face_model3.nvf
    group arsdk/deps "$ar_image" deps "${ar_deps[@]}"
    if ((!verify)) && ready "arsdk/deps/libnvrtc-builtins.so.12.8" &&
        [[ ! -e "$dest/arsdk/deps/libnvrtc-builtins.so.12.8.93" && ! -L "$dest/arsdk/deps/libnvrtc-builtins.so.12.8.93" ]]; then
        ln -s libnvrtc-builtins.so.12.8 "$dest/arsdk/deps/libnvrtc-builtins.so.12.8.93"
    fi
    group arsdk/models "$ar_image" profile "${ar_models[@]}"
    if [[ "${SKIP_VFX_SDK:-0}" != 1 ]]; then
        if ((!verify)); then echo "[2/$total_steps] Checking GPU Background and AI Relighting files"; fi
        group vfxsdk "$vfx_image" "$vfx_src" "${vfx_libs[@]}"
        group vfxsdk/deps "$vfx_image" deps "${vfx_deps[@]}"
        group vfxsdk/models "$vfx_image" profile "${vfx_models[@]}"
        polyhaven_hdr_inventory
    fi
}
incomplete=0
if ((!verify)); then
    inventory
    if [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then
        echo "[2/5] Checking the NVIDIA compatibility library"
    else
        echo "[3/4] Checking the NVIDIA compatibility library"
    fi
    if ! ready "$shim"; then
        prepare
        gcc -shared -fPIC -O2 "$root/scripts/osrelease_shim.c" -o "$stage/shim" -ldl
        publish "$stage/shim" "$shim"
    fi
    # [MODNET-FALLBACK-GATE: BL-0076] Only download and compile the MODNet TensorRT fallback
    # when VideoFX AIGS is explicitly skipped via SKIP_VFX_SDK=1.
    if [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then
        echo "[3/5] Checking the GPU background model"
        if ! ready "$onnx"; then
            prepare
            echo "Downloading MODNet FP16 ONNX"
            curl_progress=(--silent)
            if [[ -t 2 ]]; then curl_progress=(--progress-bar); fi
            curl -fSL "${curl_progress[@]}" --retry 2 -o "$stage/modnet.onnx" \
                https://huggingface.co/onnx-community/modnet-webnn/resolve/6af52070d14deafc5e55ce6cc4d752a322cdff76/onnx/model_fp16.onnx
            (cd "$stage" && echo '25f165da9bfd30830a575f1f0490f1acd995975cb349bc02f3d79332e1fe5cf6  modnet.onnx' | sha256sum -c -)
            publish "$stage/modnet.onnx" "$onnx"
        fi
        echo "[4/5] Checking the GPU background engine"
        if ! ready "$engine"; then
            prepare
            echo "Building MODNet FP16 engine on GPU $gpu"
            if [[ -f "$root/pyproject.toml" ]]; then
                build_env=(--project "$root" --extra rtx)
            else
                build_env=(--no-project --with tensorrt-cu12-bindings==10.9.0.34)
            fi
            LD_LIBRARY_PATH="$dest/arsdk/deps${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
                uv run "${build_env[@]}" python - "$gpu" "$dest/$onnx" "$stage/modnet.engine" <<'PY'
import ctypes, sys
import tensorrt_bindings as trt

gpu_id, onnx_path, engine_path = int(sys.argv[1]), sys.argv[2], sys.argv[3]
cudart = ctypes.CDLL("libcudart.so.12")
assert cudart.cudaSetDevice(gpu_id) == 0
logger = trt.Logger(trt.Logger.WARNING)
builder = trt.Builder(logger)
network = builder.create_network(1 << int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH))
parser = trt.OnnxParser(network, logger)
with open(onnx_path, "rb") as fh:
    if not parser.parse(fh.read()):
        raise RuntimeError([parser.get_error(i).desc() for i in range(parser.num_errors)])
cfg = builder.create_builder_config()
cfg.set_flag(trt.BuilderFlag.FP16)
inp = network.get_input(0)
prof = builder.create_optimization_profile()
prof.set_shape(inp.name, (1, 3, 288, 512), (1, 3, 288, 512), (1, 3, 288, 512))
cfg.add_optimization_profile(prof)
plan = builder.build_serialized_network(network, cfg)
assert plan is not None
with open(engine_path, "wb") as fh:
    fh.write(plan)
PY
            publish "$stage/modnet.engine" "$engine"
        fi
    fi
fi
installed=$((1 - verify))
if ((installed)); then
    if [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then
        echo "[5/5] Verifying the NVIDIA Studio installation"
    else
        echo "[4/4] Verifying the NVIDIA Studio installation"
    fi
fi
verify=1
inventory
required_extra=("$shim")
# [MODNET-FALLBACK-GATE: BL-0076]
if [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then
    required_extra+=("$onnx" "$engine")
fi
for file in "${required_extra[@]}"; do
    if ! ready "$file"; then echo "Missing or empty: $file" >&2; incomplete=1; fi
done
((incomplete == 0)) || die "Incomplete local NVIDIA installation in $dest (GPU $gpu, SM $sm)."
if ((installed)); then
    # [MODNET-FALLBACK-GATE: BL-0076]
    if ((from_gui)) && [[ "${SKIP_VFX_SDK:-0}" == 1 ]]; then
        uv pip install --target "$dest/python312" --python "$(command -v python3)" 'tensorrt-cu12-bindings==10.9.0.34'
    fi
    printf '%s\n' "$cap" > "$dest/.compute-capability-gpu$gpu"
    if command -v nvidia-smi >/dev/null; then
        nvidia-smi -L > "$dest/.gpu-list-$gpu"
    fi
fi
echo "Verified local NVIDIA files in $dest (GPU $gpu, SM $sm)."
