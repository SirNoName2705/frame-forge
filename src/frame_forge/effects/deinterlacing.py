"""NVIDIA Video Effects SDK deinterlacing for woven RGB video."""

import ctypes
import os
from pathlib import Path

import cv2
import numpy as np

from frame_forge.effects.cuda_memory import VFX_MIN_FREE_VRAM, require_free_vram
from frame_forge.effects.eye_contact import NVCV_CHUNKY, NVCV_CPU, NVCV_GPU, NVCV_U8, NvCVImage
from frame_forge.runtime_env import sdk_cudart_path

_NVCV_RGB = 4


def deinterlacing_size_error(width: int, height: int) -> str:
    if not (128 <= width <= 1920 and 256 <= height <= 1080) or width % 4 or height % 8:
        return "Use 128–1920 pixels (multiple of 4) by 256–1080 lines (multiple of 8)."
    return ""


class VideoDeinterlacing:
    """Reconstruct progressive BGR frames from a three-frame woven input window."""

    def __init__(self, nvidia_dir: Path, gpu_id: int, width: int, height: int, *, mode: int, field_order: int) -> None:
        sdk = nvidia_dir / "vfxsdk"
        self._gpu_id = gpu_id
        self._stream = ctypes.c_void_p()
        self._effect = ctypes.c_void_p()
        if mode not in (0, 1) or field_order not in (0, 1):
            raise ValueError("Unsupported deinterlacing mode or field order")
        if error := deinterlacing_size_error(width, height):
            raise ValueError(error)
        self._size = (height, width, 3)
        self._inputs = tuple(NvCVImage() for _ in range(3))
        self._outputs = tuple(NvCVImage() for _ in range(mode + 1))
        if not (sdk / "lib" / "libnvVFXVideoDeinterlacing.so").is_file():
            raise FileNotFoundError("Install AI Video Deinterlacing in Model Setup.")
        model_dir = (sdk / "lib" / "models").resolve()
        if not any(path.is_file() for path in model_dir.glob("Deinterlace-*.engine.trtpkg")):
            raise FileNotFoundError("Install the AI Video Deinterlacing model in Model Setup.")
        self._cuda = ctypes.CDLL(str(sdk_cudart_path(sdk)), mode=ctypes.RTLD_GLOBAL)
        self._nvcv = ctypes.CDLL(str(sdk / "lib" / "libNVCVImage.so.1"), mode=ctypes.RTLD_GLOBAL)
        self._vfx = ctypes.CDLL(str(sdk / "lib" / "libVideoFXLocal.so.1"))
        self._bind_signatures()
        self._select_device()
        try:
            self._load(width, height, mode, field_order, model_dir)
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
            (vfx.NvVFX_SetString, status, [ptr, selector, selector]),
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

    def _load(self, width: int, height: int, mode: int, field_order: int, model_dir: Path) -> None:
        vfx = self._vfx
        self._check(vfx.NvVFX_CudaStreamCreate(ctypes.byref(self._stream)), "Create CUDA stream")
        self._check(vfx.NvVFX_CreateEffect(b"VideoDeinterlacing", ctypes.byref(self._effect)), "Create Video Deinterlacing")
        self._check(vfx.NvVFX_SetCudaStream(self._effect, b"CudaStream", self._stream), "Bind CUDA stream")
        self._set(b"InputWidth", width)
        self._set(b"InputHeight", height)
        self._set(b"Mode", mode)
        self._set(b"FieldOrder", field_order)
        effect = self._effect
        self._check(vfx.NvVFX_SetString(effect, b"ModelDir", os.fsencode(model_dir)), "Set model directory")
        require_free_vram(self._cuda, self._gpu_id, VFX_MIN_FREE_VRAM, "NvVFX_Load Video Deinterlacing")
        self._check(vfx.NvVFX_Load(effect), "Load Video Deinterlacing")
        bindings = zip(
            (b"SrcImage0", b"SrcImage1", b"SrcImage2", b"DstImage0", b"DstImage1")[:3 + len(self._outputs)],
            (*self._inputs, *self._outputs), strict=True,
        )
        for selector, image in bindings:
            self._check(
                self._nvcv.NvCVImage_Alloc(
                    ctypes.byref(image), width, height, _NVCV_RGB, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
                ),
                f"Allocate {selector.decode()}",
            )
            self._check(vfx.NvVFX_SetImage(self._effect, selector, ctypes.byref(image)), f"Bind {selector.decode()}")

    def _host_image(self, pixels: np.ndarray) -> NvCVImage:
        image = NvCVImage()
        self._check(
            self._nvcv.NvCVImage_Init(
                ctypes.byref(image), pixels.shape[1], pixels.shape[0], pixels.strides[0],
                pixels.ctypes.data, _NVCV_RGB, NVCV_U8, NVCV_CHUNKY, NVCV_CPU,
            ),
            "Bind RGB host image",
        )
        return image

    def _transfer(self, src: NvCVImage, dst: NvCVImage) -> None:
        self._check(
            self._nvcv.NvCVImage_Transfer(ctypes.byref(src), ctypes.byref(dst), 1.0, self._stream, None),
            "Transfer RGB image",
        )

    def process(
        self, previous: np.ndarray, current: np.ndarray, following: np.ndarray,
    ) -> tuple[np.ndarray, ...]:
        frames = (previous, current, following)
        if any(frame.shape != self._size or frame.dtype != np.uint8 for frame in frames):
            raise ValueError("Video Deinterlacing requires three BGR8 images at the configured size")
        self._select_device()
        inputs = [cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) for frame in frames]
        outputs = [np.empty_like(inputs[0]) for _ in self._outputs]
        try:
            for pixels, image in zip(inputs, self._inputs, strict=True):
                self._transfer(self._host_image(pixels), image)
            self._check(self._vfx.NvVFX_Run(self._effect, 1), "Run Video Deinterlacing")
            for image, pixels in zip(self._outputs, outputs, strict=True):
                self._transfer(image, self._host_image(pixels))
        finally:
            self._check(self._vfx.NvVFX_CudaStreamSynchronize(self._stream), "Synchronize CUDA stream")
        return tuple(cv2.cvtColor(output, cv2.COLOR_RGB2BGR) for output in outputs)

    def close(self) -> None:
        if self._stream:
            self._vfx.NvVFX_CudaStreamSynchronize(self._stream)
        if self._effect:
            self._vfx.NvVFX_DestroyEffect(self._effect)
            self._effect = ctypes.c_void_p()
        for image in (*self._inputs, *self._outputs):
            self._nvcv.NvCVImage_Dealloc(ctypes.byref(image))
        if self._stream:
            self._vfx.NvVFX_CudaStreamDestroy(self._stream)
            self._stream = ctypes.c_void_p()
