"""Temporal webcam denoising with the NVIDIA Video Effects SDK."""

from __future__ import annotations

import ctypes
import threading
from pathlib import Path

import numpy as np

from frame_forge.effects.cuda_memory import VFX_MIN_FREE_VRAM, require_free_vram
from frame_forge.effects.eye_contact import (
    NVCV_BGR,
    NVCV_CHUNKY,
    NVCV_CPU,
    NVCV_GPU,
    NVCV_U8,
    NvCVImage,
)
from frame_forge.logger import get_logger
from frame_forge.runtime_env import sdk_cudart_path, sdk_nvcv_path

log = get_logger("effects.webcam_denoise")

_COMPUTE_CAPABILITY_MAJOR = 75
_COMPUTE_CAPABILITY_MINOR = 76


class _DenoisingSession:
    """Own one native effect, its CUDA stream, images and temporal state."""

    def __init__(
        self, nvidia_dir: Path, gpu_id: int, width: int, height: int, strength: int
    ) -> None:
        lib_dir = nvidia_dir / "vfxsdk" / "lib"
        plugin = lib_dir / "libnvVFXDenoising.so"
        if not plugin.is_file():
            raise FileNotFoundError(f"Missing NVIDIA Webcam Denoising feature: {plugin}")

        self._gpu_id = gpu_id
        self._stream = ctypes.c_void_p()
        self._effect = ctypes.c_void_p()
        self._input = NvCVImage()
        self._output = NvCVImage()
        self._state = (ctypes.c_void_p * 1)()
        self._state_size = ctypes.c_uint()
        self._cuda = ctypes.CDLL(str(sdk_cudart_path(lib_dir.parent)), mode=ctypes.RTLD_GLOBAL)
        self._nvcv = ctypes.CDLL(str(sdk_nvcv_path(nvidia_dir)), mode=ctypes.RTLD_GLOBAL)
        self._vfx = ctypes.CDLL(str(lib_dir / "libVideoFXLocal.so.1"), mode=ctypes.RTLD_LOCAL)
        self._bind_signatures()

        models_dir = lib_dir / "models"
        self._select_device()
        self._check_model(models_dir, strength)
        try:
            self._load(width, height, strength, models_dir)
        except BaseException:
            self.close()
            raise

    def _bind_signatures(self) -> None:
        c_int = ctypes.c_int
        c_uint = ctypes.c_uint
        c_float = ctypes.c_float
        c_string = ctypes.c_char_p
        handle = ctypes.c_void_p
        handle_ptr = ctypes.POINTER(handle)
        size = ctypes.c_size_t
        image = ctypes.POINTER(NvCVImage)
        cuda, cv, vfx = self._cuda, self._nvcv, self._vfx
        for function, result_type, args in (
            (cuda.cudaSetDevice, c_int, [c_int]),
            (cuda.cudaDeviceGetAttribute, c_int, [ctypes.POINTER(c_int), c_int, c_int]),
            (cuda.cudaMalloc, c_int, [handle_ptr, size]),
            (cuda.cudaMemsetAsync, c_int, [handle, c_int, size, handle]),
            (cuda.cudaFree, c_int, [handle]),
            (cv.NvCV_GetErrorStringFromCode, c_string, [c_int]),
            (cv.NvCVImage_Alloc, c_int, [image, c_uint, c_uint, c_int, c_int, c_uint, c_uint, c_uint]),
            (cv.NvCVImage_Init, c_int, [image, c_uint, c_uint, c_int, handle, c_int, c_int, c_uint, c_uint]),
            (cv.NvCVImage_Dealloc, None, [image]),
            (cv.NvCVImage_Transfer, c_int, [image, image, c_float, handle, image]),
            (vfx.NvVFX_CudaStreamCreate, c_int, [handle_ptr]),
            (vfx.NvVFX_CudaStreamSynchronize, c_int, [handle]),
            (vfx.NvVFX_CudaStreamDestroy, c_int, [handle]),
            (vfx.NvVFX_CreateEffect, c_int, [c_string, handle_ptr]),
            (vfx.NvVFX_DestroyEffect, None, [handle]),
            (vfx.NvVFX_SetString, c_int, [handle, c_string, c_string]),
            (vfx.NvVFX_SetF32, c_int, [handle, c_string, c_float]),
            (vfx.NvVFX_SetImage, c_int, [handle, c_string, image]),
            (vfx.NvVFX_SetCudaStream, c_int, [handle, c_string, handle]),
            (vfx.NvVFX_Load, c_int, [handle]),
            (vfx.NvVFX_GetU32, c_int, [handle, c_string, ctypes.POINTER(c_uint)]),
            (vfx.NvVFX_SetObject, c_int, [handle, c_string, handle]),
            (vfx.NvVFX_Run, c_int, [handle, c_int]),
        ):
            function.restype = result_type
            function.argtypes = args

    def _check(self, status: int, operation: str) -> None:
        if status != 0:
            raw = self._nvcv.NvCV_GetErrorStringFromCode(status)
            detail = raw.decode("utf-8", errors="replace") if raw else "unknown error"
            raise RuntimeError(f"{operation} failed ({status}): {detail}")

    @staticmethod
    def _check_cuda(status: int, operation: str) -> None:
        if status != 0:
            raise RuntimeError(f"{operation} failed with CUDA error {status}")

    def _select_device(self) -> None:
        self._check_cuda(self._cuda.cudaSetDevice(self._gpu_id), "Select CUDA device")

    def _check_model(self, models_dir: Path, strength: int) -> None:
        major, minor = ctypes.c_int(), ctypes.c_int()
        for value, attribute in (
            (major, _COMPUTE_CAPABILITY_MAJOR), (minor, _COMPUTE_CAPABILITY_MINOR)
        ):
            self._check_cuda(
                self._cuda.cudaDeviceGetAttribute(ctypes.byref(value), attribute, self._gpu_id),
                "Query GPU compute capability",
            )
        variant = "agg" if strength else "con"
        model = models_dir / f"Denoise-{variant}-{major.value}{minor.value}.engine.trtpkg"
        if not model.is_file():
            raise FileNotFoundError(f"Missing NVIDIA Webcam Denoising model: {model}")

    def _load(self, width: int, height: int, strength: int, models_dir: Path) -> None:
        vfx = self._vfx
        self._check(vfx.NvVFX_CudaStreamCreate(ctypes.byref(self._stream)), "Create CUDA stream")
        self._check(vfx.NvVFX_CreateEffect(b"Denoising", ctypes.byref(self._effect)), "Create effect")
        effect = self._effect
        self._check(
            vfx.NvVFX_SetString(effect, b"ModelDir", str(models_dir.resolve()).encode()),
            "Set model directory",
        )
        self._check(vfx.NvVFX_SetF32(effect, b"Strength", strength), "Set strength")
        self._check(vfx.NvVFX_SetCudaStream(effect, b"CudaStream", self._stream), "Bind CUDA stream")
        for selector, image in ((b"SrcImage0", self._input), (b"DstImage0", self._output)):
            self._check(
                self._nvcv.NvCVImage_Alloc(
                    ctypes.byref(image), width, height, NVCV_BGR, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
                ),
                f"Allocate {selector.decode()}",
            )
            self._check(vfx.NvVFX_SetImage(effect, selector, ctypes.byref(image)), f"Bind {selector.decode()}")
        require_free_vram(self._cuda, self._gpu_id, VFX_MIN_FREE_VRAM, "NvVFX_Load Webcam Denoising")
        self._check(vfx.NvVFX_Load(effect), "Load Webcam Denoising")
        self._check(vfx.NvVFX_GetU32(effect, b"StateSize", ctypes.byref(self._state_size)), "Query state size")
        self._check_cuda(self._cuda.cudaMalloc(self._state, self._state_size.value), "Allocate temporal state")
        self._reset_state()
        self._check(vfx.NvVFX_SetObject(effect, b"State", self._state), "Bind temporal state")

    def _reset_state(self) -> None:
        self._check_cuda(
            self._cuda.cudaMemsetAsync(self._state[0], 0, self._state_size.value, self._stream),
            "Reset temporal state",
        )

    def _host_image(self, frame: np.ndarray) -> NvCVImage:
        image = NvCVImage()
        self._check(
            self._nvcv.NvCVImage_Init(
                ctypes.byref(image), frame.shape[1], frame.shape[0], frame.strides[0],
                frame.ctypes.data, NVCV_BGR, NVCV_U8, NVCV_CHUNKY, NVCV_CPU,
            ),
            "Bind BGR frame",
        )
        return image

    def process(self, frame: np.ndarray, *, reset_temporal: bool) -> np.ndarray:
        self._select_device()
        frame = np.ascontiguousarray(frame)
        result = np.empty_like(frame)
        host_in = self._host_image(frame)
        host_out = self._host_image(result)
        if reset_temporal:
            self._reset_state()
        transfer = self._nvcv.NvCVImage_Transfer
        try:
            self._check(
                transfer(ctypes.byref(host_in), ctypes.byref(self._input), 1.0, self._stream, None),
                "Upload BGR frame",
            )
            self._check(self._vfx.NvVFX_Run(self._effect, 1), "Run Webcam Denoising")
            self._check(
                transfer(ctypes.byref(self._output), ctypes.byref(host_out), 1.0, self._stream, None),
                "Download BGR frame",
            )
            self._check(self._vfx.NvVFX_CudaStreamSynchronize(self._stream), "Synchronize CUDA stream")
        except BaseException:
            self._vfx.NvVFX_CudaStreamSynchronize(self._stream)
            raise
        return result

    def close(self) -> None:
        if not self._stream.value:
            return
        status = self._cuda.cudaSetDevice(self._gpu_id)
        if status != 0:
            log.warning("Could not select CUDA device %s for Webcam Denoising cleanup (%s)", self._gpu_id, status)
        self._vfx.NvVFX_CudaStreamSynchronize(self._stream)
        if self._effect.value:
            self._vfx.NvVFX_DestroyEffect(self._effect)
            self._effect = ctypes.c_void_p()
        if self._state[0]:
            self._cuda.cudaFree(self._state[0])
            self._state[0] = None
        for image in (self._input, self._output):
            self._nvcv.NvCVImage_Dealloc(ctypes.byref(image))
        self._vfx.NvVFX_CudaStreamDestroy(self._stream)
        self._stream = ctypes.c_void_p()


class WebcamDenoiseEffect:
    """Load Denoising only when enabled and keep the live stream running on failure."""

    def __init__(self, nvidia_dir: Path, gpu_id: int) -> None:
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._lock = threading.Lock()
        self._session: _DenoisingSession | None = None
        self._request: tuple[int, int, int] | None = None
        self._closed = False
        self.bypassed = False

    def apply(
        self, frame: np.ndarray, *, enabled: bool, strength: int, reset_temporal: bool = False
    ) -> np.ndarray:
        with self._lock:
            if self._closed:
                return frame
            if not enabled:
                self._release_session()
                self._request = None
                self.bypassed = False
                return frame

            height, width = frame.shape[:2]
            request = (width, height, strength)
            if self.bypassed and request == self._request:
                return frame

            try:
                if request != self._request:
                    self._release_session()
                    self._request = request
                    if frame.shape != (height, width, 3) or frame.dtype != np.uint8 or frame.size == 0:
                        raise ValueError("Webcam Denoising requires a non-empty BGR uint8 frame")
                    if not 80 <= height <= 1080:
                        raise ValueError("Webcam Denoising supports frame heights from 80 to 1080 pixels")
                    self._session = _DenoisingSession(self._nvidia_dir, self._gpu_id, *request)
                assert self._session is not None
                result = self._session.process(frame, reset_temporal=reset_temporal)
            except (AttributeError, OSError, RuntimeError, ValueError) as exc:
                self._release_session()
                self.bypassed = True
                log.warning("NVIDIA Webcam Denoising bypassed at %sx%s: %s", width, height, exc)
                return frame
            self.bypassed = False
            return result

    def _release_session(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._release_session()
