"""GPU 0 Background Blur effect using TensorRT 10.9 MODNet FP16 portrait matting + AVX2 bokeh."""

from __future__ import annotations

import ctypes
import threading
from pathlib import Path

import cv2
import numpy as np

from frame_forge.logger import get_logger
from frame_forge.presets import DEFAULT_CHROMA_COLOR

log = get_logger("effects.blur")

MODNET_WIDTH = 512
MODNET_HEIGHT = 288
CUDA_MEMCPY_H2D = 1
CUDA_MEMCPY_D2H = 2


def chroma_bgr(color: str) -> tuple[int, int, int]:
    rgb = int(color[1:], 16)
    return rgb & 0xFF, (rgb >> 8) & 0xFF, rgb >> 16


def composite_background(
    bgr_frame, matte_small, strength, mode, studio_dim_darkness, chroma_color=DEFAULT_CHROMA_COLOR,
    replacement=None,
):
    h, w = bgr_frame.shape[:2]
    fg_weight = cv2.resize(matte_small, (w, h), interpolation=cv2.INTER_LINEAR)
    bg_weight = 1.0 - fg_weight

    if replacement is not None:
        return cv2.blendLinear(bgr_frame, replacement, fg_weight, bg_weight)

    if mode == "chroma":
        background = np.empty_like(bgr_frame)
        background[:] = chroma_bgr(chroma_color)
        return cv2.blendLinear(bgr_frame, background, fg_weight, bg_weight)

    down_w = max(32, w // 4)
    down_h = max(32, h // 4)
    bg_small = cv2.resize(bgr_frame, (down_w, down_h), interpolation=cv2.INTER_LINEAR)
    if strength > 0.01:
        ksize = max(3, round(float(strength) * 28.0) * 2 + 1)
        bg_small = cv2.blur(bg_small, (ksize, ksize), borderType=cv2.BORDER_REPLICATE)
        bg_small = cv2.blur(bg_small, (ksize, ksize), borderType=cv2.BORDER_REPLICATE)
    if mode == "studio_dim" and studio_dim_darkness > 0.01:
        gain = max(0.15, 1.0 - float(studio_dim_darkness))
        gray = cv2.cvtColor(bg_small, cv2.COLOR_BGR2GRAY)
        desat = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        bg_small = cv2.addWeighted(bg_small, 0.65 * gain, desat, 0.35 * gain, 0.0)
    bg_blur = cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)

    return cv2.blendLinear(bgr_frame, bg_blur, fg_weight, bg_weight)


class BackgroundBlurEffect:
    """Real-time portrait background blur running on GPU 0 via TensorRT 10.9."""

    def __init__(self, nvidia_dir: Path, gpu_id: int = 0) -> None:
        self.nvidia_dir = nvidia_dir
        self.gpu_id = gpu_id
        self._lock = threading.Lock()
        self._ready = False
        self._cudart: ctypes.CDLL | None = None
        self._stream = ctypes.c_void_p()
        self._d_in = ctypes.c_void_p()
        self._d_out = ctypes.c_void_p()
        self._in_host: np.ndarray | None = None
        self._out_host: np.ndarray | None = None
        self._trt_runtime = None
        self._trt_engine = None
        self._trt_ctx = None
        self._prev_matte_small: np.ndarray | None = None

        self._init_tensorrt()

    def _find_or_build_engine(self, trt_mod: object, trt_logger: object) -> Path | None:
        models_dir = self.nvidia_dir / "models"
        candidates = [
            models_dir / f"modnet_512x288_gpu{self.gpu_id}_fp16.engine",
            models_dir / "modnet_512x288_sm89_fp16.engine",
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate

        onnx_path = models_dir / "modnet_webcam_fp16.onnx"
        if not onnx_path.is_file():
            return None

        target_engine = candidates[0]
        log.info("Building TensorRT FP16 MODNet engine %s from %s...", target_engine, onnx_path)
        builder = trt_mod.Builder(trt_logger)  # type: ignore[attr-defined]
        network = builder.create_network(
            1 << int(trt_mod.NetworkDefinitionCreationFlag.EXPLICIT_BATCH)  # type: ignore[attr-defined]
        )
        parser = trt_mod.OnnxParser(network, trt_logger)  # type: ignore[attr-defined]
        if not parser.parse(onnx_path.read_bytes()):
            errors = [parser.get_error(i).desc() for i in range(parser.num_errors)]
            log.warning("MODNet ONNX parse failed: %s", errors)
            return None

        cfg = builder.create_builder_config()
        cfg.set_flag(trt_mod.BuilderFlag.FP16)  # type: ignore[attr-defined]
        inp_t = network.get_input(0)
        prof = builder.create_optimization_profile()
        shape = (1, 3, MODNET_HEIGHT, MODNET_WIDTH)
        prof.set_shape(inp_t.name, shape, shape, shape)
        cfg.add_optimization_profile(prof)
        plan = builder.build_serialized_network(network, cfg)
        if plan is None:
            return None
        target_engine.write_bytes(bytes(plan))
        log.info("Saved TensorRT blur engine to %s", target_engine)
        return target_engine

    def _init_tensorrt(self) -> None:
        cuda_dir = self.nvidia_dir / "external" / "cuda" / "lib"
        cudart_candidates = [cuda_dir / "libcudart.so.12", Path("libcudart.so.12")]
        cudart = None
        for cand in cudart_candidates:
            try:
                cudart = ctypes.CDLL(str(cand), mode=ctypes.RTLD_GLOBAL)
                break
            except OSError:
                continue

        if cudart is None:
            log.info("libcudart.so.12 not found; GPU Background Blur disabled (pass-through)")
            return

        try:
            try:
                import tensorrt_bindings as trt
            except ImportError:
                import tensorrt as trt  # type: ignore[no-redef]
        except (ImportError, OSError) as exc:
            log.info("TensorRT bindings unavailable (%s); GPU Background Blur disabled", exc)
            return

        try:
            cudart.cudaSetDevice.argtypes = [ctypes.c_int]
            cudart.cudaSetDevice.restype = ctypes.c_int
            cudart.cudaStreamCreate.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
            cudart.cudaStreamCreate.restype = ctypes.c_int
            cudart.cudaStreamDestroy.argtypes = [ctypes.c_void_p]
            cudart.cudaStreamDestroy.restype = ctypes.c_int
            cudart.cudaStreamSynchronize.argtypes = [ctypes.c_void_p]
            cudart.cudaStreamSynchronize.restype = ctypes.c_int
            cudart.cudaMalloc.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_size_t]
            cudart.cudaMalloc.restype = ctypes.c_int
            cudart.cudaFree.argtypes = [ctypes.c_void_p]
            cudart.cudaFree.restype = ctypes.c_int
            cudart.cudaMemcpyAsync.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_int,
                ctypes.c_void_p,
            ]
            cudart.cudaMemcpyAsync.restype = ctypes.c_int

            if cudart.cudaSetDevice(self.gpu_id) != 0:
                raise RuntimeError(f"cudaSetDevice({self.gpu_id}) failed")

            trt_logger = trt.Logger(trt.Logger.WARNING)
            engine_path = self._find_or_build_engine(trt, trt_logger)
            if engine_path is None:
                log.info("MODNet engine/ONNX not found under %s; Background Blur disabled", self.nvidia_dir)
                return

            runtime = trt.Runtime(trt_logger)
            engine = runtime.deserialize_cuda_engine(engine_path.read_bytes())
            if engine is None:
                raise RuntimeError(f"Failed to deserialize {engine_path}")

            ctx = engine.create_execution_context()
            inp_name = engine.get_tensor_name(0)
            out_name = engine.get_tensor_name(1)
            inp_dtype = trt.nptype(engine.get_tensor_dtype(inp_name))
            out_dtype = trt.nptype(engine.get_tensor_dtype(out_name))
            ctx.set_input_shape(inp_name, (1, 3, MODNET_HEIGHT, MODNET_WIDTH))

            in_host = np.empty((1, 3, MODNET_HEIGHT, MODNET_WIDTH), dtype=inp_dtype)
            out_host = np.empty((1, 1, MODNET_HEIGHT, MODNET_WIDTH), dtype=out_dtype)

            stream = ctypes.c_void_p()
            d_in = ctypes.c_void_p()
            d_out = ctypes.c_void_p()
            if cudart.cudaStreamCreate(ctypes.byref(stream)) != 0:
                raise RuntimeError("cudaStreamCreate failed")
            if cudart.cudaMalloc(ctypes.byref(d_in), in_host.nbytes) != 0:
                raise RuntimeError("cudaMalloc d_in failed")
            if cudart.cudaMalloc(ctypes.byref(d_out), out_host.nbytes) != 0:
                raise RuntimeError("cudaMalloc d_out failed")

            ctx.set_tensor_address(inp_name, d_in.value)
            ctx.set_tensor_address(out_name, d_out.value)

            self._cudart = cudart
            self._stream = stream
            self._d_in = d_in
            self._d_out = d_out
            self._in_host = in_host
            self._out_host = out_host
            self._trt_runtime = runtime
            self._trt_engine = engine
            self._trt_ctx = ctx
            self._ready = True
            log.info("Loaded GPU %d MODNet TensorRT FP16 Background Blur (%s)", self.gpu_id, engine_path.name)
        except Exception as exc:  # noqa: BLE001
            log.warning("Failed to initialize GPU Background Blur (%s); falling back to pass-through", exc)
            self._ready = False

    @property
    def is_available(self) -> bool:
        return self._ready

    def apply(
        self,
        bgr_frame: np.ndarray,
        enabled: bool = True,
        strength: float = 0.65,
        mode: str = "bokeh",
        studio_dim_darkness: float = 0.45,
        chroma_color: str = DEFAULT_CHROMA_COLOR,
        replacement: np.ndarray | None = None,
    ) -> np.ndarray:
        """Segment the person with MODNet and composite the selected background."""
        if not enabled or (strength <= 0.01 and mode == "bokeh") or not self._ready:
            return bgr_frame

        with self._lock:
            if not self._ready or self._cudart is None or self._in_host is None or self._out_host is None:
                return bgr_frame

            try:
                self._cudart.cudaSetDevice(self.gpu_id)
                small_bgr = cv2.resize(bgr_frame, (MODNET_WIDTH, MODNET_HEIGHT), interpolation=cv2.INTER_LINEAR)
                small_rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
                self._in_host[0] = (
                    (small_rgb.astype(np.float32) * (1.0 / 127.5) - 1.0)
                    .transpose(2, 0, 1)
                    .astype(self._in_host.dtype, copy=False)
                )

                self._cudart.cudaMemcpyAsync(
                    self._d_in,
                    self._in_host.ctypes.data_as(ctypes.c_void_p),
                    self._in_host.nbytes,
                    CUDA_MEMCPY_H2D,
                    self._stream,
                )
                self._trt_ctx.execute_async_v3(self._stream.value)  # type: ignore[union-attr]
                self._cudart.cudaMemcpyAsync(
                    self._out_host.ctypes.data_as(ctypes.c_void_p),
                    self._d_out,
                    self._out_host.nbytes,
                    CUDA_MEMCPY_D2H,
                    self._stream,
                )
                self._cudart.cudaStreamSynchronize(self._stream)

                matte_small = np.clip(self._out_host[0, 0].astype(np.float32), 0.0, 1.0)
                if self._prev_matte_small is not None and self._prev_matte_small.shape == matte_small.shape:
                    matte_small = 0.82 * matte_small + 0.18 * self._prev_matte_small
                self._prev_matte_small = matte_small

                return composite_background(
                    bgr_frame, matte_small, strength, mode, studio_dim_darkness, chroma_color, replacement
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("Background Blur frame failure (%s); returning original frame", exc)
                return bgr_frame

    def close(self) -> None:
        with self._lock:
            if not self._ready or self._cudart is None:
                return
            self._ready = False
            self._trt_ctx = None
            self._trt_engine = None
            self._trt_runtime = None
            if self._d_in.value:
                self._cudart.cudaFree(self._d_in)
                self._d_in = ctypes.c_void_p()
            if self._d_out.value:
                self._cudart.cudaFree(self._d_out)
                self._d_out = ctypes.c_void_p()
            if self._stream.value:
                self._cudart.cudaStreamDestroy(self._stream)
                self._stream = ctypes.c_void_p()
