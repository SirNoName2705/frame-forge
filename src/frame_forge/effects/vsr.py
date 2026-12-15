"""NVIDIA Video Super Resolution for the pipeline's BGR8 frames."""

from __future__ import annotations

import ctypes
import os
import threading
from operator import index
from pathlib import Path

import cv2
import numpy as np

from frame_forge.config import DEFAULT_GPU_ID, resolve_paths
from frame_forge.effects.cuda_memory import VFX_MIN_FREE_VRAM, require_free_vram
from frame_forge.effects.eye_contact import (
    NVCV_BGR,
    NVCV_CHUNKY,
    NVCV_CPU,
    NVCV_GPU,
    NVCV_U8,
    NvCVImage,
)
from frame_forge.effects.vsr_worker import IsolatedDenoise
from frame_forge.logger import get_logger
from frame_forge.pipeline_spec import VSR_QUALITIES, VSR_SAME_SIZE_QUALITIES
from frame_forge.runtime_env import sdk_cudart_path, sdk_nvcv_path

log = get_logger("effects.vsr")

_NVCV_BGRA = 7
_IMAGE_ENCODING_RGB8 = 0


def vsr_runtime_installed(nvidia_dir: Path) -> bool:
    """Check for the local VSR runtime without opening the SDK or GPU."""
    vfx_dir = nvidia_dir / "vfxsdk"
    libraries = (
        vfx_dir / "lib" / "libnvVFXVideoSuperRes.so",
        vfx_dir / "lib" / "libVideoFXLocal.so.1",
        sdk_nvcv_path(nvidia_dir),
        sdk_cudart_path(vfx_dir),
    )
    return all(path.is_file() for path in libraries)


class VideoSuperResolution:
    """Upscale to the target size or preserve input dimensions in Denoise/Deblur mode."""

    def __init__(
        self,
        width: int,
        height: int,
        *,
        quality: int = 3,
        strength: float = 1.0,
        nvidia_dir: Path | None = None,
        gpu_id: int | None = None,
    ) -> None:
        self._width, self._height = index(width), index(height)
        if self._width <= 0 or self._height <= 0:
            raise ValueError("VSR output dimensions must be positive")
        self._quality = index(quality)
        if self._quality not in VSR_QUALITIES:
            raise ValueError(f"Unsupported VSR quality level: {self._quality}")
        if not 0.0 <= strength <= 1.0:
            raise ValueError("VSR strength must be between 0 and 1")
        self._strength = strength

        nvidia_dir = nvidia_dir if nvidia_dir is not None else resolve_paths().nvidia_dir
        self._gpu_id = (
            int(os.environ.get("FRAME_FORGE_GPU_ID", str(DEFAULT_GPU_ID)))
            if gpu_id is None
            else gpu_id
        )
        self._lock = threading.Lock()
        self._stream = ctypes.c_void_p()
        self._effect = ctypes.c_void_p()
        self._input = NvCVImage()
        self._output = NvCVImage()
        self._upload_scratch = NvCVImage()
        self._download_scratch = NvCVImage()

        vfx_dir = nvidia_dir / "vfxsdk"
        lib_dir = vfx_dir / "lib"
        plugin_path = lib_dir / "libnvVFXVideoSuperRes.so"
        if not plugin_path.is_file():
            raise FileNotFoundError(f"Missing NVIDIA Video Super Resolution feature: {plugin_path}")

        self._cudart = ctypes.CDLL(str(sdk_cudart_path(vfx_dir)), mode=ctypes.RTLD_GLOBAL)
        self._nvcv = ctypes.CDLL(str(sdk_nvcv_path(nvidia_dir)), mode=ctypes.RTLD_GLOBAL)
        self._vfx = ctypes.CDLL(str(lib_dir / "libVideoFXLocal.so.1"), mode=ctypes.RTLD_LOCAL)
        self._bind_signatures()
        self._select_device()
        status = self._vfx.NvVFX_CudaStreamCreate(ctypes.byref(self._stream))
        if status != 0 and self._stream.value:
            self._vfx.NvVFX_CudaStreamDestroy(self._stream)
        self._check(status, "Create CUDA stream")

    def _bind_signatures(self) -> None:
        c_int = ctypes.c_int
        c_uint = ctypes.c_uint
        c_float = ctypes.c_float
        c_string = ctypes.c_char_p
        c_handle = ctypes.c_void_p
        image_ptr = ctypes.POINTER(NvCVImage)
        handle_ptr = ctypes.POINTER(c_handle)
        signatures = (
            (self._cudart.cudaSetDevice, c_int, [c_int]),
            (self._nvcv.NvCV_GetErrorStringFromCode, c_string, [c_int]),
            (
                self._nvcv.NvCVImage_Alloc,
                c_int,
                [image_ptr, c_uint, c_uint, c_int, c_int, c_uint, c_uint, c_uint],
            ),
            (self._nvcv.NvCVImage_Dealloc, None, [image_ptr]),
            (
                self._nvcv.NvCVImage_Transfer,
                c_int,
                [image_ptr, image_ptr, c_float, c_handle, image_ptr],
            ),
            (self._vfx.NvVFX_CudaStreamCreate, c_int, [handle_ptr]),
            (self._vfx.NvVFX_CudaStreamSynchronize, c_int, [c_handle]),
            (self._vfx.NvVFX_CudaStreamDestroy, c_int, [c_handle]),
            (self._vfx.NvVFX_CreateEffect, c_int, [c_string, handle_ptr]),
            (self._vfx.NvVFX_DestroyEffect, None, [c_handle]),
            (self._vfx.NvVFX_SetU32, c_int, [c_handle, c_string, c_uint]),
            (self._vfx.NvVFX_SetF32, c_int, [c_handle, c_string, c_float]),
            (self._vfx.NvVFX_SetImage, c_int, [c_handle, c_string, image_ptr]),
            (self._vfx.NvVFX_SetCudaStream, c_int, [c_handle, c_string, c_handle]),
            (self._vfx.NvVFX_Load, c_int, [c_handle]),
            (self._vfx.NvVFX_Run, c_int, [c_handle, c_int]),
        )
        for function, result_type, argument_types in signatures:
            function.restype = result_type
            function.argtypes = argument_types

    def _check(self, status: int, operation: str) -> None:
        if status != 0:
            raw = self._nvcv.NvCV_GetErrorStringFromCode(status)
            detail = raw.decode("utf-8", errors="replace") if raw else "unknown error"
            raise RuntimeError(f"VSR {operation} failed ({status}): {detail}")

    def _select_device(self) -> None:
        status = self._cudart.cudaSetDevice(self._gpu_id)
        if status != 0:
            raise RuntimeError(f"VSR cudaSetDevice({self._gpu_id}) failed with error {status}")

    def _load(self, width: int, height: int, out_width: int, out_height: int) -> None:
        self._release_effect()
        vfx = self._vfx
        self._check(
            vfx.NvVFX_CreateEffect(b"VideoSuperRes", ctypes.byref(self._effect)), "Create effect"
        )
        effect = self._effect
        self._check(
            vfx.NvVFX_SetU32(effect, b"ImageEncodingMode", _IMAGE_ENCODING_RGB8), "Set encoding"
        )
        self._check(vfx.NvVFX_SetU32(effect, b"QualityLevel", self._quality), "Set quality")
        self._check(vfx.NvVFX_SetF32(effect, b"Strength", self._strength), "Set strength")
        self._check(
            vfx.NvVFX_SetCudaStream(effect, b"CudaStream", self._stream), "Bind CUDA stream"
        )
        for selector, image, w, h in (
            (b"SrcImage0", self._input, width, height),
            (b"DstImage0", self._output, out_width, out_height),
        ):
            self._check(
                self._nvcv.NvCVImage_Alloc(
                    ctypes.byref(image), w, h, _NVCV_BGRA, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 0
                ),
                f"Allocate {selector.decode()}",
            )
            self._check(
                vfx.NvVFX_SetImage(effect, selector, ctypes.byref(image)),
                f"Bind {selector.decode()}",
            )
        require_free_vram(self._cudart, self._gpu_id, VFX_MIN_FREE_VRAM, "NvVFX_Load VideoSuperRes")
        self._check(vfx.NvVFX_Load(effect), "Load effect")

    def _release_effect(self) -> None:
        if self._effect.value:
            self._vfx.NvVFX_DestroyEffect(self._effect)
            self._effect = ctypes.c_void_p()
        for image in (self._input, self._output, self._upload_scratch, self._download_scratch):
            self._nvcv.NvCVImage_Dealloc(ctypes.byref(image))

    @staticmethod
    def _host_bgr(frame: np.ndarray) -> NvCVImage:
        return NvCVImage(
            width=frame.shape[1],
            height=frame.shape[0],
            pitch=frame.strides[0],
            pixelFormat=NVCV_BGR,
            componentType=NVCV_U8,
            pixelBytes=3,
            componentBytes=1,
            numComponents=3,
            planar=NVCV_CHUNKY,
            gpuMem=NVCV_CPU,
            pixels=frame.ctypes.data,
        )

    def process(self, frame: np.ndarray, *, strength: float | None = None) -> np.ndarray:
        """Run VSR and return a BGR8 frame. Propagate SDK failures to the caller."""
        if frame.ndim != 3 or frame.shape[2] != 3 or frame.dtype != np.uint8 or frame.size == 0:
            raise ValueError("VSR requires a non-empty BGR uint8 frame")
        height, width = frame.shape[:2]
        out_width, out_height = self._width, self._height
        if self._quality in VSR_SAME_SIZE_QUALITIES:
            out_width, out_height = width, height
        if width > out_width or height > out_height:
            raise ValueError(f"VSR cannot downscale {width}x{height} to {out_width}x{out_height}")
        if frame.strides[1:] != (3, 1) or frame.strides[0] < width * 3:
            frame = frame.copy(order="C")
        result = np.empty((out_height, out_width, 3), dtype=np.uint8)
        host_in = self._host_bgr(frame)
        host_out = self._host_bgr(result)

        with self._lock:
            if not self._stream.value:
                raise RuntimeError("VSR is closed")
            strength = self._strength if strength is None else strength
            if not 0.0 <= strength <= 1.0:
                raise ValueError("VSR strength must be between 0 and 1")
            self._select_device()
            try:
                if not self._effect.value or (width, height) != (
                    self._input.width,
                    self._input.height,
                ):
                    self._strength = strength
                    self._load(width, height, out_width, out_height)
                elif strength != self._strength:
                    self._check(self._vfx.NvVFX_SetF32(self._effect, b"Strength", strength), "Set strength")
                    self._strength = strength
                transfer = self._nvcv.NvCVImage_Transfer
                self._check(
                    transfer(
                        ctypes.byref(host_in),
                        ctypes.byref(self._input),
                        1.0,
                        self._stream,
                        ctypes.byref(self._upload_scratch),
                    ),
                    "Upload BGR to BGRA",
                )
                self._check(self._vfx.NvVFX_Run(self._effect, 1), "Run effect")
                self._check(
                    transfer(
                        ctypes.byref(self._output),
                        ctypes.byref(host_out),
                        1.0,
                        self._stream,
                        ctypes.byref(self._download_scratch),
                    ),
                    "Download BGRA to BGR",
                )
                self._check(
                    self._vfx.NvVFX_CudaStreamSynchronize(self._stream), "Synchronize CUDA stream"
                )
            except BaseException:
                self._vfx.NvVFX_CudaStreamSynchronize(self._stream)
                self._release_effect()
                raise
        return result

    def close(self) -> None:
        """Release the native effect, buffers and CUDA stream."""
        with self._lock:
            if not self._stream.value:
                return
            self._select_device()
            try:
                self._release_effect()
            finally:
                self._vfx.NvVFX_CudaStreamDestroy(self._stream)
                self._stream = ctypes.c_void_p()


class LiveVideoSuperResolution:
    """Manage a lazily loaded VSR stage and keep live frames flowing after SDK errors."""

    def __init__(self, nvidia_dir: Path, gpu_id: int, *, isolate_same_size: bool = False) -> None:
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._lock = threading.Lock()
        self._engine_type = IsolatedDenoise if isolate_same_size else VideoSuperResolution
        self._engine: VideoSuperResolution | IsolatedDenoise | None = None
        self._configuration: tuple[int, int, int] | None = None
        self._failed_request: tuple[int, int, int, int, int, float] | None = None
        self._closed = False
        self.fallback: str | None = None

    def apply(
        self,
        frame: np.ndarray,
        *,
        enabled: bool,
        quality: int,
        strength: float,
        output_size: tuple[int, int] | None = None,
    ) -> np.ndarray:
        with self._lock:
            if self._closed:
                return frame
            if not enabled:
                self._reset()
                return frame

            height, width = frame.shape[:2]
            out_width, out_height = width, height
            if output_size is not None and quality not in VSR_SAME_SIZE_QUALITIES:
                scale = min(output_size[0] / width, output_size[1] / height)
                out_width, out_height = max(1, round(width * scale)), max(1, round(height * scale))

            configuration = (out_width, out_height, quality)
            request = (width, height, *configuration, strength)
            if width > out_width or height > out_height:
                self._release_engine()
                self._failed_request = None
            elif request != self._failed_request:
                try:
                    if self._engine is None or configuration != self._configuration:
                        self._release_engine()
                        self._engine = self._engine_type(
                            out_width,
                            out_height,
                            quality=quality,
                            strength=strength,
                            nvidia_dir=self._nvidia_dir,
                            gpu_id=self._gpu_id,
                        )
                        self._configuration = configuration
                    result = self._engine.process(frame, strength=strength)
                except (AttributeError, OSError, RuntimeError, ValueError) as exc:
                    self._failed_request = request
                    self._release_engine()
                    log.warning(
                        "NVIDIA VSR quality %s unavailable for %sx%s: %s", quality, width, height, exc
                    )
                else:
                    self._failed_request = None
                    self.fallback = None
                    return result

            if (width, height) == (out_width, out_height):
                self.fallback = "bypass"
                return frame
            self.fallback = "bicubic"
        return cv2.resize(frame, (out_width, out_height), interpolation=cv2.INTER_CUBIC)

    def _release_engine(self) -> None:
        engine, self._engine = self._engine, None
        self._configuration = None
        if engine is not None:
            try:
                engine.close()
            except (OSError, RuntimeError) as exc:
                log.warning("Failed to release NVIDIA VSR: %s", exc)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._reset()

    def reset(self) -> None:
        """Release runtime state while allowing the stage to load again."""
        with self._lock:
            self._reset()

    def _reset(self) -> None:
        self._release_engine()
        self._failed_request = None
        self.fallback = None
