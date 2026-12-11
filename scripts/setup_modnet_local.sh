#!/usr/bin/env bash
# [MODNET-FALLBACK-GATE: BL-0076] Called only when the VFX SDK is disabled.
set -euo pipefail
dest=$1 stage=$2 gpu=$3
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
onnx=models/modnet_webcam_fp16.onnx
engine="models/modnet_512x288_gpu${gpu}_fp16.engine"
ready() { [[ -s "$dest/$1" ]]; }
publish() { mv -T -- "$1" "$dest/$2"; }
mkdir -p "$dest/models"
echo "[3/5] Checking the GPU background model"
if ! ready "$onnx"; then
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
    echo "Building MODNet FP16 engine on GPU $gpu"
    if [[ -f "$root/pyproject.toml" ]]; then
        build_env=(--project "$root" --extra rtx)
    else
        build_env=(--no-project --with tensorrt-cu12-bindings==10.9.0.34)
    fi
    LD_LIBRARY_PATH="$dest/external/cuda/lib:$dest/external/tensorrt/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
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
