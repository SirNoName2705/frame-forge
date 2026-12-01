#!/usr/bin/env bash
# Reproducible local provisioner for ./local/nvidia/ (strictly gitignored).
# Extracts native Linux NVIDIA AR SDK runtime from the Maxine Eye Contact NIM
# container, downloads GPU-matched GazeRedirection models via NGC_API_KEY (.env),
# compiles the Ubuntu 26.04+ os-release preload shim, and prepares the Apache-2.0
# MODNet TensorRT FP16 portrait-matting engine on GPU 0.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -f "${REPO_ROOT}/.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source "${REPO_ROOT}/.env"
    set +a
fi

LOCAL_DIR="${FRAME_FORGE_LOCAL_DIR:-${REPO_ROOT}/local}"
if [[ "${LOCAL_DIR}" != /* ]]; then
    LOCAL_DIR="${REPO_ROOT}/${LOCAL_DIR}"
fi

ARSDK_DIR="${LOCAL_DIR}/nvidia/arsdk"
DEPS_DIR="${ARSDK_DIR}/deps"
AR_MODELS_DIR="${ARSDK_DIR}/models"
BLUR_MODELS_DIR="${LOCAL_DIR}/nvidia/models"
NIM_IMAGE="${MAXINE_NIM_IMAGE:-nvcr.io/nim/nvidia/maxine-eye-contact:latest}"
GPU_ID="${FRAME_FORGE_GPU_ID:-0}"

mkdir -p "${ARSDK_DIR}" "${DEPS_DIR}" "${AR_MODELS_DIR}" "${BLUR_MODELS_DIR}"

echo "[1/6] Compiling Ubuntu 26.04+ /etc/os-release preload shim..."
gcc -shared -fPIC -O2 "${REPO_ROOT}/scripts/osrelease_shim.c" \
    -o "${ARSDK_DIR}/libosrelease_shim.so" -ldl

if [[ ! -f "${ARSDK_DIR}/libnvARPoseLocal.so.1.2.0" || ! -f "${DEPS_DIR}/libnvinfer.so.10" ]]; then
    echo "[2/6] Extracting native Linux AR SDK & CUDA 12.8 / TensorRT 10.9 runtime from ${NIM_IMAGE}..."
    docker run --rm \
        -u "$(id -u):$(id -g)" \
        -v "${ARSDK_DIR}:/out" \
        --entrypoint bash "${NIM_IMAGE}" -c '
            set -e
            SRC=/opt/tritonserver/backends/nv_arsdk_backend/arsdk_lib
            cp -a "${SRC}"/lib*.so* /out/
            cp -a "${SRC}"/models/face_model*.nvf /out/models/ 2>/dev/null || true
            for lib in \
                libcudart.so.12 libcublas.so.12 libcublasLt.so.12 libcufft.so.11 \
                libnppc.so.12 libnppial.so.12 libnppicc.so.12 libnppidei.so.12 \
                libnppif.so.12 libnppig.so.12 libnppim.so.12 libnppist.so.12 \
                libnppisu.so.12 libnppitc.so.12 \
                libcudnn.so.9 libcudnn_graph.so.9 libcudnn_engines_precompiled.so.9 \
                libcudnn_engines_runtime_compiled.so.9 libcudnn_ops.so.9 \
                libcudnn_cnn.so.9 libcudnn_adv.so.9 libcudnn_heuristic.so.9 \
                libnvinfer.so.10 libnvinfer_plugin.so.10 libnvonnxparser.so.10 \
                libnvinfer_builder_resource.so.10.9.0; do
                found="$(find /usr/local/cuda /usr/lib/x86_64-linux-gnu -name "${lib}*" 2>/dev/null | head -n 1 || true)"
                if [[ -n "${found}" ]]; then
                    cp -L "${found}" "/out/deps/${lib}"
                fi
            done
        '
else
    echo "[2/6] Native AR SDK & runtime deps already present in ${ARSDK_DIR}."
fi

if ! compgen -G "${AR_MODELS_DIR}/*.trtpkg" >/dev/null; then
    if [[ -z "${NGC_API_KEY:-}" ]]; then
        echo "ERROR: NGC_API_KEY is required in .env or environment to download GazeRedirection .trtpkg models." >&2
        exit 1
    fi
    echo "[3/6] Downloading GPU-matched GazeRedirection TensorRT packages to ${AR_MODELS_DIR}..."
    TMP_CACHE="${LOCAL_DIR}/nvidia/.nim_cache_tmp"
    mkdir -p "${TMP_CACHE}"
    docker run --rm --gpus all \
        -u "$(id -u):$(id -g)" \
        -e NGC_API_KEY="${NGC_API_KEY}" \
        -v "${TMP_CACHE}:/opt/nim/.cache" \
        "${NIM_IMAGE}" download-to-cache
    find "${TMP_CACHE}" -type f \( -name "*.trtpkg" -o -name "*.nvf" \) -exec cp -Lf {} "${AR_MODELS_DIR}/" \;
    rm -rf "${TMP_CACHE}"
else
    echo "[3/6] GazeRedirection .trtpkg models already present in ${AR_MODELS_DIR}."
fi

MODNET_ONNX="${BLUR_MODELS_DIR}/modnet_webcam_fp16.onnx"
if [[ ! -f "${MODNET_ONNX}" ]]; then
    echo "[4/6] Downloading Apache-2.0 MODNet webcam portrait-matting ONNX model..."
    curl -fL -o "${MODNET_ONNX}" \
        "https://huggingface.co/onnx-community/modnet-webnn/resolve/main/onnx/model_fp16.onnx"
else
    echo "[4/6] MODNet ONNX model already present at ${MODNET_ONNX}."
fi

MODNET_ENGINE="${BLUR_MODELS_DIR}/modnet_512x288_gpu${GPU_ID}_fp16.engine"
if [[ ! -f "${MODNET_ENGINE}" && -f "${BLUR_MODELS_DIR}/modnet_512x288_sm89_fp16.engine" && "${GPU_ID}" == "0" ]]; then
    cp -f "${BLUR_MODELS_DIR}/modnet_512x288_sm89_fp16.engine" "${MODNET_ENGINE}"
fi

if [[ ! -f "${MODNET_ENGINE}" ]]; then
    echo "[5/6] Building TensorRT FP16 engine ${MODNET_ENGINE} on GPU ${GPU_ID}..."
    LD_LIBRARY_PATH="${DEPS_DIR}" uv run --project "${REPO_ROOT}" python - "${GPU_ID}" "${MODNET_ONNX}" "${MODNET_ENGINE}" <<'PY'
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
else
    echo "[5/6] TensorRT FP16 MODNet fallback blur engine already present at ${MODNET_ENGINE}."
fi

VFXSDK_DIR="${LOCAL_DIR}/nvidia/vfxsdk"
RELIGHT_NIM_IMAGE="${RELIGHT_NIM_IMAGE:-nvcr.io/nim/nvidia/relighting:1.2.0}"
if [[ "${SKIP_VFX_SDK:-0}" == "1" ]]; then
    echo "[6/6] Skipping optional NVIDIA VideoFX / Relighting provisioning (SKIP_VFX_SDK=1)."
else
    mkdir -p "${VFXSDK_DIR}/deps" "${VFXSDK_DIR}/models" "${VFXSDK_DIR}/hdr"
    if [[ ! -f "${VFXSDK_DIR}/libVideoFXLocal.so.1.1.0" ]]; then
        echo "[6/6] Extracting native Linux VideoFX SDK & studio HDRIs from ${RELIGHT_NIM_IMAGE}..."
        docker run --rm \
            -u "$(id -u):$(id -g)" \
            -v "${VFXSDK_DIR}:/out" \
            --entrypoint bash "${RELIGHT_NIM_IMAGE}" -c '
                set -e
                VFX_SRC="$(dirname "$(find /opt -name "libVideoFXLocal.so*" 2>/dev/null | head -n 1)")"
                cp -a "${VFX_SRC}"/lib*.so* /out/
                find /opt /workspace -iname "*.hdr" -exec cp -Lf {} /out/hdr/ \; 2>/dev/null || true
                for lib in libnppitc.so.12 libnppist.so.12; do
                    found="$(find /usr/local/cuda /usr/lib/x86_64-linux-gnu -name "${lib}*" 2>/dev/null | head -n 1 || true)"
                    if [[ -n "${found}" ]]; then
                        cp -L "${found}" "/out/deps/${lib}"
                    fi
                done
            '
    else
        echo "[6/6] Native VideoFX SDK & HDRIs already present in ${VFXSDK_DIR}."
    fi

    if ! compgen -G "${VFXSDK_DIR}/models/*.trtpkg" >/dev/null; then
        if [[ -z "${NGC_API_KEY:-}" ]]; then
            echo "WARN: NGC_API_KEY not set; skipping VideoFX AIGS & Relighting .trtpkg model download." >&2
        else
            echo "      Downloading GPU-matched VideoFX AIGS & Relighting .trtpkg models..."
            TMP_VFX_CACHE="${LOCAL_DIR}/nvidia/.nim_vfx_cache_tmp"
            mkdir -p "${TMP_VFX_CACHE}"
            PROFILE_ID="$(docker run --rm --gpus all -e NGC_API_KEY="${NGC_API_KEY}" "${RELIGHT_NIM_IMAGE}" list-model-profiles 2>/dev/null | grep -Eo '[0-9a-f]{64}' | head -n 1 || true)"
            if [[ -n "${PROFILE_ID}" ]]; then
                docker run --rm --gpus all \
                    -u "$(id -u):$(id -g)" \
                    -e NGC_API_KEY="${NGC_API_KEY}" \
                    -v "${TMP_VFX_CACHE}:/opt/nim/.cache" \
                    "${RELIGHT_NIM_IMAGE}" download-to-cache --profiles "${PROFILE_ID}"
            else
                docker run --rm --gpus all \
                    -u "$(id -u):$(id -g)" \
                    -e NGC_API_KEY="${NGC_API_KEY}" \
                    -v "${TMP_VFX_CACHE}:/opt/nim/.cache" \
                    "${RELIGHT_NIM_IMAGE}" download-to-cache
            fi
            find -L "${TMP_VFX_CACHE}" -type f -name "*.trtpkg" -exec cp -Lf {} "${VFXSDK_DIR}/models/" \;
            rm -rf "${TMP_VFX_CACHE}"
        fi
    fi
fi

echo "Done! Local NVIDIA runtime ready in ${LOCAL_DIR}/nvidia/."
