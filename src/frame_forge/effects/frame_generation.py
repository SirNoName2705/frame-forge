"""SDR frame interpolation with the NVIDIA Video Effects SDK."""

from __future__ import annotations

import ctypes
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from frame_forge.effects.cuda_memory import VFX_MIN_FREE_VRAM, require_free_vram
from frame_forge.effects.eye_contact import NVCV_CHUNKY, NVCV_CPU, NVCV_GPU, NVCV_U8, NvCVImage
from frame_forge.logger import get_logger
from frame_forge.runtime_env import sdk_cudart_path, sdk_nvcv_path

log = get_logger("effects.frame_generation")

_SUPPORTED_COMPUTE = {(8, 9), (9, 0), (10, 0), (10, 3), (12, 0), (12, 1)}
_NVCV_BGRA = 7
_PLUGIN = "libnvVFXVideoFrameGeneration.so"


def frame_generation_available(nvidia_dir: Path, gpu_id: int) -> bool:
    lib = nvidia_dir / "vfxsdk" / "lib"
    if not ((lib / _PLUGIN).is_file() and (lib / "libVideoFXLocal.so.1").is_file()):
        return False
    return _supports_frame_generation(gpu_id)


@lru_cache(maxsize=16)
def _supports_frame_generation(gpu_id: int) -> bool:
    try:
        cuda = ctypes.CDLL("libcuda.so.1")
        device, major, minor = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        return (
            cuda.cuInit(0) == 0
            and cuda.cuDeviceGet(ctypes.byref(device), gpu_id) == 0
            and cuda.cuDeviceComputeCapability(ctypes.byref(major), ctypes.byref(minor), device) == 0
            and (major.value, minor.value) in _SUPPORTED_COMPUTE
        )
    except (AttributeError, OSError):
        return False


class _FrameGenerationSession:
    def __init__(self, nvidia_dir: Path, gpu_id: int, width: int, height: int, mode: int) -> None:
        sdk = nvidia_dir / "vfxsdk"
        self._gpu_id = gpu_id
        self._stream = ctypes.c_void_p()
        self._effect = ctypes.c_void_p()
        self._images = (NvCVImage(), NvCVImage(), NvCVImage())
        self._cuda = ctypes.CDLL(str(sdk_cudart_path(sdk)), mode=ctypes.RTLD_GLOBAL)
        self._nvcv = ctypes.CDLL(str(sdk_nvcv_path(nvidia_dir)), mode=ctypes.RTLD_GLOBAL)
        self._vfx = ctypes.CDLL(str(sdk / "lib" / "libVideoFXLocal.so.1"))
        self._multiplier = 0
        self._bind_signatures()
        self._select_device()
        try:
            self._load(width, height, mode)
        except BaseException:
            self.close()
            raise

    def _bind_signatures(self) -> None:
        status, uint, ptr, selector = ctypes.c_int, ctypes.c_uint, ctypes.c_void_p, ctypes.c_char_p
        output_ptr = ctypes.POINTER(ptr)
        image = ctypes.POINTER(NvCVImage)
        cv, vfx = self._nvcv, self._vfx
        for function, result, args in (
            (self._cuda.cudaSetDevice, status, [status]),
            (cv.NvCV_GetErrorStringFromCode, selector, [status]),
            (cv.NvCVImage_Alloc, status, [image, uint, uint, status, status, uint, uint, uint]),
            (cv.NvCVImage_Init, status, [image, uint, uint, status, ptr, status, status, uint, uint]),
            (cv.NvCVImage_Dealloc, None, [image]),
            (cv.NvCVImage_Transfer, status, [image, image, ctypes.c_float, ptr, image]),
            (vfx.NvVFX_CudaStreamCreate, status, [output_ptr]),
            (vfx.NvVFX_CudaStreamSynchronize, status, [ptr]),
            (vfx.NvVFX_CudaStreamDestroy, status, [ptr]),
            (vfx.NvVFX_CreateEffect, status, [selector, output_ptr]),
            (vfx.NvVFX_DestroyEffect, None, [ptr]),
            (vfx.NvVFX_SetImage, status, [ptr, selector, image]),
            (vfx.NvVFX_SetU32, status, [ptr, selector, uint]),
            (vfx.NvVFX_SetCudaStream, status, [ptr, selector, ptr]),
            (vfx.NvVFX_Load, status, [ptr]),
            (vfx.NvVFX_Run, status, [ptr, status]),
        ):
            function.restype = result
            function.argtypes = args

    def _check(self, status: int, operation: str) -> None:
        if status != 0:
            raw = self._nvcv.NvCV_GetErrorStringFromCode(status)
            detail = raw.decode(errors="replace") if raw else "unknown error"
            raise RuntimeError(f"{operation} failed ({status}): {detail}")

    def _select_device(self) -> None:
        if status := self._cuda.cudaSetDevice(self._gpu_id):
            raise RuntimeError(f"cudaSetDevice({self._gpu_id}) failed ({status})")

    def _set(self, selector: bytes, value: int) -> None:
        self._check(self._vfx.NvVFX_SetU32(self._effect, selector, value), f"Set {selector.decode()}")

    def _load(self, width: int, height: int, mode: int) -> None:
        vfx = self._vfx
        self._check(vfx.NvVFX_CudaStreamCreate(ctypes.byref(self._stream)), "Create CUDA stream")
        self._check(vfx.NvVFX_CreateEffect(b"VideoFrameGeneration", ctypes.byref(self._effect)), "Create VFG")
        self._check(vfx.NvVFX_SetCudaStream(self._effect, b"CudaStream", self._stream), "Bind CUDA stream")
        self._set(b"InputWidth", width)
        self._set(b"InputHeight", height)
        self._set(b"Mode", mode)
        self._set(b"BatchSize", 1)
        self._set(b"AutomaticShotChangeDetectionEnabled", 1)
        for selector, image in zip((b"SrcImage0", b"SrcImage1", b"DstImage0"), self._images, strict=True):
            self._check(
                self._nvcv.NvCVImage_Alloc(
                    ctypes.byref(image), width, height, _NVCV_BGRA, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
                ),
                f"Allocate {selector.decode()}",
            )
            self._check(vfx.NvVFX_SetImage(self._effect, selector, ctypes.byref(image)), f"Bind {selector.decode()}")
        require_free_vram(self._cuda, self._gpu_id, VFX_MIN_FREE_VRAM, "NvVFX_Load Video Frame Generation")
        self._check(vfx.NvVFX_Load(self._effect), "Load Video Frame Generation")

    def _host_image(self, pixels: np.ndarray) -> NvCVImage:
        image = NvCVImage()
        self._check(
            self._nvcv.NvCVImage_Init(
                ctypes.byref(image), pixels.shape[1], pixels.shape[0], pixels.strides[0],
                pixels.ctypes.data, _NVCV_BGRA, NVCV_U8, NVCV_CHUNKY, NVCV_CPU,
            ),
            "Bind BGRA host image",
        )
        return image

    def _transfer(self, src: NvCVImage, dst: NvCVImage) -> None:
        self._check(
            self._nvcv.NvCVImage_Transfer(ctypes.byref(src), ctypes.byref(dst), 1.0, self._stream, None),
            "Transfer BGRA image",
        )

    def interpolate(self, previous: np.ndarray, current: np.ndarray, multiplier: int) -> tuple[np.ndarray, ...]:
        self._select_device()
        if multiplier != self._multiplier:
            self._set(b"FrameMultiplier", multiplier)
            self._multiplier = multiplier

        inputs = [cv2.cvtColor(frame, cv2.COLOR_BGR2BGRA) for frame in (previous, current)]
        outputs = [np.empty_like(inputs[0]) for _ in range(multiplier - 1)]
        try:
            self._transfer(self._host_image(inputs[0]), self._images[0])
            self._transfer(self._host_image(inputs[1]), self._images[1])
            for index, output in enumerate(outputs, start=1):
                self._set(b"FrameIndex", index)
                self._check(self._vfx.NvVFX_Run(self._effect, 1), "Run Video Frame Generation")
                self._transfer(self._images[2], self._host_image(output))
        finally:
            self._check(self._vfx.NvVFX_CudaStreamSynchronize(self._stream), "Synchronize CUDA stream")
        return tuple(cv2.cvtColor(output, cv2.COLOR_BGRA2BGR) for output in outputs)

    def close(self) -> None:
        if not self._stream:
            return
        self._cuda.cudaSetDevice(self._gpu_id)
        self._vfx.NvVFX_CudaStreamSynchronize(self._stream)
        if self._effect:
            self._vfx.NvVFX_DestroyEffect(self._effect)
        for image in self._images:
            self._nvcv.NvCVImage_Dealloc(ctypes.byref(image))
        self._vfx.NvVFX_CudaStreamDestroy(self._stream)
        self._stream = ctypes.c_void_p()


class VideoFrameGeneration:
    """Own the shape- and quality-specific native session on the capture thread."""

    def __init__(self, nvidia_dir: Path, gpu_id: int) -> None:
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._session: _FrameGenerationSession | None = None
        self._request: tuple[int, int, int] | None = None

    @property
    def available(self) -> bool:
        return frame_generation_available(self._nvidia_dir, self._gpu_id)

    @property
    def bypassed(self) -> bool:
        return self._request is not None and self._session is None

    def interpolate(
        self, previous: np.ndarray, current: np.ndarray, *, mode: int, multiplier: int
    ) -> tuple[np.ndarray, ...]:
        height, width = current.shape[:2]
        request = (width, height, mode)
        if self.bypassed and request == self._request:
            return ()
        try:
            if request != self._request:
                self.reset()
                self._request = request
                if not self.available:
                    return ()
                self._session = _FrameGenerationSession(self._nvidia_dir, self._gpu_id, *request)
            assert self._session is not None
            return self._session.interpolate(previous, current, multiplier)
        except (AttributeError, OSError, RuntimeError, ValueError, cv2.error) as exc:
            self.reset()
            self._request = request
            log.warning("NVIDIA Video Frame Generation bypassed at %sx%s: %s", width, height, exc)
            return ()

    def reset(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None
        self._request = None
