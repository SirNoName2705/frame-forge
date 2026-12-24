"""Native Linux NVIDIA VideoFX SDK (`libVideoFXLocal.so`) AI Green Screen, GPU Blur, Studio Dim & Relighting."""

from __future__ import annotations

import ctypes
import math
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from frame_forge.effects.cuda_memory import VFX_MIN_FREE_VRAM, require_free_vram
from frame_forge.effects.eye_contact import NvCVImage
from frame_forge.environments import ENVIRONMENTS_SUBDIR, find_hdr_file, hdr_library_dirs
from frame_forge.logger import get_logger
from frame_forge.presets import (
    DEFAULT_BLUR_STRENGTH,
    DEFAULT_CHROMA_COLOR,
    DEFAULT_RELIGHT_HDR,
    MEDIA_BACKGROUND_MODES,
    resolve_relight_hdr_path,
)
from frame_forge.runtime_env import sdk_cudart_path

if TYPE_CHECKING:
    import numpy as np

    from frame_forge.effects.background_media import BackgroundMedia

log = get_logger("effects.vfx_studio")

NVCV_A = 2
NVCV_BGR = 5
NVCV_U8 = 1
NVCV_F32 = 7
NVCV_CHUNKY = 0
NVCV_CPU = 0
NVCV_GPU = 1
HDR_GPU_WIDTH = 1024
HDR_GPU_HEIGHT = 512


class _RelightPass:
    """Own one native handle, its temporal state and the currently bound HDRI."""

    def __init__(self, sess: _NvVFXStudioSession, *, projection: bool = False) -> None:
        self._sess = sess
        self.effect = ctypes.c_void_p()
        self._state = ctypes.c_void_p()
        self._state_arr = (ctypes.c_void_p * 1)()
        self._hdr = NvCVImage()
        self._hdr_key: tuple[Path, int, int] | None = None
        self._failed_hdr: tuple[Path, int, int] | None = None
        self._parameters: dict[bytes, float] = {}
        self.foreground = sess.gpu_final_orig if projection else sess.gpu_relit_fg
        self.projected = NvCVImage() if projection else None
        self._size = (0, 0)
        self._frame_generation = -1
        try:
            sess._check(sess.vfx.NvVFX_CreateEffect(b"Relighting", ctypes.byref(self.effect)), "Create Relight")
            sess._check(
                sess.vfx.NvVFX_SetString(self.effect, b"ModelDir", sess._models_bytes), "Relight ModelDir"
            )
            sess._check(sess.vfx.NvVFX_SetCudaStream(self.effect, b"CudaStream", sess.stream), "Relight Stream")
            sess._check(sess.vfx.NvVFX_SetU32(self.effect, b"Mode", 1), "Relight Mode")
            self.bind_frames()
            sess._load_effect(self.effect, "Relighting projection" if projection else "Relighting")
            # The SDK requires State to be bound before SrcImage2.
            sess._check(sess.vfx.NvVFX_AllocateState(self.effect, ctypes.byref(self._state)), "Relight AllocState")
            self._state_arr[0] = self._state.value
            sess._check(
                sess.vfx.NvVFX_SetStateObjectHandleArray(self.effect, b"State", self._state_arr),
                "Relight SetState",
            )
        except BaseException:
            self.close()
            raise

    def bind_frames(self) -> None:
        sess = self._sess
        if self._frame_generation == sess.frame_generation:
            return
        self._bind_image(b"SrcImage0", sess.gpu_in)
        self._bind_image(b"SrcImage1", sess.gpu_matte)
        self._bind_image(b"DstImage0", self.foreground)
        if self.projected is not None:
            size = (sess.width, sess.height)
            if self._size != size:
                sess.nvcv.NvCVImage_Dealloc(ctypes.byref(self.projected))
                sess._check(
                    sess.nvcv.NvCVImage_Alloc(
                        ctypes.byref(self.projected), *size, NVCV_BGR, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
                    ),
                    "Alloc projected HDRI",
                )
                self._size = size
            self._bind_image(b"DstImage1", self.projected)
        self._frame_generation = sess.frame_generation

    def _bind_image(self, name: bytes, image: NvCVImage) -> None:
        sess = self._sess
        sess._check(sess.vfx.NvVFX_SetImage(self.effect, name, ctypes.byref(image)), f"Relight {name.decode()}")

    def bind_hdr(self, path: Path) -> bool:
        import cv2
        import numpy as np

        try:
            info = path.stat()
        except OSError:
            return False
        key = path, info.st_mtime_ns, info.st_size
        if key == self._hdr_key:
            return True
        if key == self._failed_hdr:
            return False
        raw = cv2.imread(str(path), cv2.IMREAD_ANYDEPTH | cv2.IMREAD_COLOR)
        if raw is None:
            self._failed_hdr = key
            log.warning("Failed to decode HDRI environment %s", path)
            return False
        # A perspective view samples only part of the panorama. Keep the
        # source resolution for DstImage1 so narrow views still retain detail.
        height, width = raw.shape[:2]
        if self.projected is None or width != 2 * height:
            width, height = HDR_GPU_WIDTH, HDR_GPU_HEIGHT
            if raw.shape[:2] != (height, width):
                raw = cv2.resize(raw, (width, height), interpolation=cv2.INTER_AREA)
        data = np.ascontiguousarray(raw, dtype=np.float32)
        sess = self._sess
        gpu = NvCVImage()
        cpu = NvCVImage(
            width=width,
            height=height,
            pitch=int(data.strides[0]),
            pixelFormat=NVCV_BGR,
            componentType=NVCV_F32,
            pixelBytes=12,
            componentBytes=4,
            numComponents=3,
            planar=NVCV_CHUNKY,
            gpuMem=NVCV_CPU,
            pixels=ctypes.c_void_p(data.ctypes.data),
            bufferBytes=data.nbytes,
        )
        try:
            sess._check(
                sess.nvcv.NvCVImage_Alloc(
                    ctypes.byref(gpu), width, height, NVCV_BGR, NVCV_F32, NVCV_CHUNKY, NVCV_GPU, 1
                ),
                "Alloc GPU HDRI",
            )
            sess.transfer_image(ctypes.byref(cpu), ctypes.byref(gpu), "Upload HDRI H2D")
            sess.cudart.cudaStreamSynchronize(sess.stream)
            self._bind_image(b"SrcImage2", gpu)
        except BaseException:
            sess.nvcv.NvCVImage_Dealloc(ctypes.byref(gpu))
            raise
        sess.nvcv.NvCVImage_Dealloc(ctypes.byref(self._hdr))
        self._hdr, self._hdr_key = gpu, key
        return True

    def run(self, pan_deg: int, fg_gain: float, *, fov_deg: int = 60, bg_gain: float = 1.0) -> None:
        sess = self._sess
        parameters = {b"AnglePan": math.radians(pan_deg), b"FgGain": fg_gain}
        if self.projected is not None:
            parameters.update({b"AngleVFOV": math.radians(fov_deg), b"BgGain": bg_gain})
        for name, value in parameters.items():
            if self._parameters.get(name) != value:
                sess._check(sess.vfx.NvVFX_SetF32(self.effect, name, value), f"Set {name.decode()}")
                self._parameters[name] = value
        sess._check(sess.vfx.NvVFX_Run(self.effect, 1), "Run Relighting")

    def close(self) -> None:
        sess = self._sess
        if self._state.value:
            sess.vfx.NvVFX_DeallocateState(self.effect, self._state)
        if self.effect.value:
            sess.vfx.NvVFX_DestroyEffect(self.effect)
        sess.nvcv.NvCVImage_Dealloc(ctypes.byref(self._hdr))
        if self.projected is not None:
            sess.nvcv.NvCVImage_Dealloc(ctypes.byref(self.projected))


class _NvVFXStudioSession:
    """Process-lifetime singleton wrapping modular NvVFX GreenScreen + BackgroundBlur + Relighting on GPU."""

    def __init__(
        self, arsdk_dir: Path, vfxsdk_dir: Path, environments_dir: Path, gpu_id: int = 0
    ) -> None:
        self.arsdk_dir = arsdk_dir
        self.vfxsdk_dir = vfxsdk_dir
        self.gpu_id = gpu_id
        self.lock = threading.Lock()
        self.width = 0
        self.height = 0
        self._bound_dimensions: tuple[int, int] | None = None
        self.frame_generation = 0
        self.aigs_blur_ready = False
        self.relight: _RelightPass | None = None
        self._has_gpu_composite = False

        self.stream = ctypes.c_void_p()
        self.fx_aigs = ctypes.c_void_p()
        self.fx_blur = ctypes.c_void_p()
        self._aigs_state = ctypes.c_void_p()
        self._aigs_state_arr = (ctypes.c_void_p * 1)()
        self._mask_mode: int | None = None
        self._mask_mode_failure: tuple[int, str] | None = None
        self._chroma_color: str | None = None

        self.gpu_in = NvCVImage()
        self.gpu_matte = NvCVImage()
        self.gpu_blurred_bg = NvCVImage()
        self.gpu_bg_work = NvCVImage()
        self.gpu_relit_fg = NvCVImage()
        self.gpu_final = NvCVImage()
        self.gpu_final_orig = NvCVImage()
        self.tmp_img = NvCVImage()

        self._last_blur_strength: float = -1.0

        cudart_path = sdk_cudart_path(vfxsdk_dir)
        lib_dir = vfxsdk_dir / "lib"
        # AR 1.2 exports the C++ ABI required when both SDKs share this SONAME.
        nvcv_path = arsdk_dir / "lib" / "libNVCVImage.so.1.2.0"
        if not nvcv_path.is_file():
            nvcv_path = arsdk_dir / "lib" / "libNVCVImage.so.1"
        if not nvcv_path.is_file():
            nvcv_path = lib_dir / "libNVCVImage.so.1"
        vfx_path = lib_dir / "libVideoFXLocal.so.1"
        models_dir = lib_dir / "models"

        for required in (cudart_path, nvcv_path, vfx_path):
            if not required.is_file():
                raise FileNotFoundError(f"Missing NVIDIA VideoFX runtime library: {required}")
        if not (models_dir / "AIGS_288x512_89_m2.engine.trtpkg").is_file() and not any(
            models_dir.glob("AIGS_*.trtpkg")
        ):
            raise FileNotFoundError(f"Missing AIGS .trtpkg model in {models_dir}")

        self.cudart = ctypes.CDLL(str(cudart_path), mode=ctypes.RTLD_GLOBAL)
        self.cudart.cudaSetDevice.argtypes = [ctypes.c_int]
        self.cudart.cudaSetDevice.restype = ctypes.c_int
        self.cudart.cudaStreamSynchronize.argtypes = [ctypes.c_void_p]
        self.cudart.cudaStreamSynchronize.restype = ctypes.c_int
        self._select_device()

        self.nvcv = ctypes.CDLL(str(nvcv_path), mode=ctypes.RTLD_GLOBAL)
        # RTLD_LOCAL isolates VideoFX internal C++ symbols from Qt6 / OpenCV destructors at process exit.
        self.vfx = ctypes.CDLL(str(vfx_path), mode=ctypes.RTLD_LOCAL)
        self._bind_signatures()

        self._models_bytes = str(models_dir.resolve()).encode("utf-8")
        try:
            self._check(self.vfx.NvVFX_CudaStreamCreate(ctypes.byref(self.stream)), "NvVFX_CudaStreamCreate")
            self._alloc_frame_buffers(1920, 1080)
            self._load_background()
        except BaseException:
            if self._aigs_state.value:
                self.vfx.NvVFX_DeallocateState(self.fx_aigs, self._aigs_state)
            for effect in (self.fx_blur, self.fx_aigs):
                if effect.value:
                    self.vfx.NvVFX_DestroyEffect(effect)
            for image, _ in self._frame_buffers():
                self.nvcv.NvCVImage_Dealloc(ctypes.byref(image))
            if self.stream.value:
                self.vfx.NvVFX_CudaStreamDestroy(self.stream)
            raise
        self._bound_dimensions = (self.width, self.height)
        self.aigs_blur_ready = True

        # Load the optional runtime even when no HDRI has been installed yet.
        self.hdr_dirs = hdr_library_dirs(environments_dir, vfxsdk_dir.parent)
        if any(models_dir.glob("relight_*.trtpkg")):
            try:
                self.relight = _RelightPass(self)
            except RuntimeError as exc:
                log.warning("VFX Relighting plugin unavailable (%s); AIGS + Blur remain active", exc)

    @property
    def relighting_ready(self) -> bool:
        return self.relight is not None

    def _select_device(self) -> None:
        status = self.cudart.cudaSetDevice(self.gpu_id)
        if status != 0:
            raise RuntimeError(f"cudaSetDevice({self.gpu_id}) failed with CUDA error {status}")

    def _load_background(self) -> None:
        self._replace_mask_effect(2)

        # GPU BackgroundBlur (NPP CUDA kernels consuming AIGS matte)
        self._check(self.vfx.NvVFX_CreateEffect(b"BackgroundBlur", ctypes.byref(self.fx_blur)), "Create Blur")
        self._check(self.vfx.NvVFX_SetCudaStream(self.fx_blur, b"CudaStream", self.stream), "Blur CudaStream")
        self._check(self.vfx.NvVFX_SetF32(self.fx_blur, b"Strength", 0.65), "Blur Strength")
        self._last_blur_strength = 0.65
        self._check(self.vfx.NvVFX_SetImage(self.fx_blur, b"SrcImage0", ctypes.byref(self.gpu_in)), "Blur Src0")
        self._check(self.vfx.NvVFX_SetImage(self.fx_blur, b"SrcImage1", ctypes.byref(self.gpu_matte)), "Blur Src1")
        self._check(
            self.vfx.NvVFX_SetImage(self.fx_blur, b"DstImage0", ctypes.byref(self.gpu_blurred_bg)),
            "Blur Dst0",
        )
        self._load_effect(self.fx_blur, "BackgroundBlur")

    def _replace_mask_effect(self, mode: int) -> None:
        effect = ctypes.c_void_p()
        state = ctypes.c_void_p()
        state_array = (ctypes.c_void_p * 1)()
        try:
            self._check(self.vfx.NvVFX_CreateEffect(b"GreenScreen", ctypes.byref(effect)), "Create GreenScreen")
            self._check(self.vfx.NvVFX_SetString(effect, b"ModelDir", self._models_bytes), "AIGS ModelDir")
            self._check(self.vfx.NvVFX_SetU32(effect, b"Mode", mode), f"AIGS Mode={mode}")
            self._check(self.vfx.NvVFX_SetU32(effect, b"CudaGraph", 1), "AIGS CudaGraph")
            self._check(self.vfx.NvVFX_SetCudaStream(effect, b"CudaStream", self.stream), "AIGS CudaStream")
            self._check(self.vfx.NvVFX_SetImage(effect, b"SrcImage0", ctypes.byref(self.gpu_in)), "AIGS Src0")
            self._check(self.vfx.NvVFX_SetImage(effect, b"DstImage0", ctypes.byref(self.gpu_matte)), "AIGS Dst0")
            self._load_effect(effect, f"GreenScreen mode {mode}")
            self._check(self.vfx.NvVFX_AllocateState(effect, ctypes.byref(state)), "AIGS AllocState")
            state_array[0] = state.value
            self._check(self.vfx.NvVFX_SetStateObjectHandleArray(effect, b"State", state_array), "AIGS SetState")
        except BaseException:
            if state.value:
                self.vfx.NvVFX_DeallocateState(effect, state)
            if effect.value:
                self.vfx.NvVFX_DestroyEffect(effect)
            raise

        if self._aigs_state.value:
            self.vfx.NvVFX_DeallocateState(self.fx_aigs, self._aigs_state)
        if self.fx_aigs.value:
            self.vfx.NvVFX_DestroyEffect(self.fx_aigs)
        self.fx_aigs, self._aigs_state, self._aigs_state_arr = effect, state, state_array
        self._mask_mode = mode

    def ensure_mask_mode(self, mode: int, *, strict: bool) -> None:
        # A missing model or failed VRAM check should not trigger a load attempt on every frame.
        if self._mask_mode_failure and self._mask_mode_failure[0] == mode:
            if strict:
                raise RuntimeError(self._mask_mode_failure[1])
            return
        self._mask_mode_failure = None
        if mode == self._mask_mode:
            return
        try:
            self._replace_mask_effect(mode)
        except RuntimeError as exc:
            if strict:
                raise
            self._mask_mode_failure = (mode, str(exc))
            log.warning("Could not switch AIGS to mode %d (%s); keeping mode %d", mode, exc, self._mask_mode)

    def _load_effect(self, effect: ctypes.c_void_p, label: str) -> None:
        require_free_vram(self.cudart, self.gpu_id, VFX_MIN_FREE_VRAM, f"NvVFX_Load {label}")
        self._check(self.vfx.NvVFX_Load(effect), f"Load {label}")

    def _bind_signatures(self) -> None:
        self.nvcv.NvCV_GetErrorStringFromCode.argtypes = [ctypes.c_int]
        self.nvcv.NvCV_GetErrorStringFromCode.restype = ctypes.c_char_p
        self.nvcv.NvCVImage_Alloc.argtypes = [
            ctypes.POINTER(NvCVImage),
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_uint32,
        ]
        self.nvcv.NvCVImage_Alloc.restype = ctypes.c_int
        self.nvcv.NvCVImage_Dealloc.argtypes = [ctypes.POINTER(NvCVImage)]
        self.nvcv.NvCVImage_Dealloc.restype = None
        self.nvcv.NvCVImage_Transfer.argtypes = [
            ctypes.POINTER(NvCVImage),
            ctypes.POINTER(NvCVImage),
            ctypes.c_float,
            ctypes.c_void_p,
            ctypes.POINTER(NvCVImage),
        ]
        self.nvcv.NvCVImage_Transfer.restype = ctypes.c_int
        self._has_gpu_composite = hasattr(self.nvcv, "NvCVImage_Composite")
        if self._has_gpu_composite:
            self.nvcv.NvCVImage_Composite.argtypes = [
                ctypes.POINTER(NvCVImage),
                ctypes.POINTER(NvCVImage),
                ctypes.POINTER(NvCVImage),
                ctypes.POINTER(NvCVImage),
                ctypes.c_void_p,
            ]
            self.nvcv.NvCVImage_Composite.restype = ctypes.c_int

        self.vfx.NvVFX_CudaStreamCreate.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        self.vfx.NvVFX_CudaStreamCreate.restype = ctypes.c_int
        self.vfx.NvVFX_CudaStreamDestroy.argtypes = [ctypes.c_void_p]
        self.vfx.NvVFX_CudaStreamDestroy.restype = ctypes.c_int
        self.vfx.NvVFX_CreateEffect.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
        self.vfx.NvVFX_CreateEffect.restype = ctypes.c_int
        self.vfx.NvVFX_DestroyEffect.argtypes = [ctypes.c_void_p]
        self.vfx.NvVFX_DestroyEffect.restype = None
        self.vfx.NvVFX_Load.argtypes = [ctypes.c_void_p]
        self.vfx.NvVFX_Load.restype = ctypes.c_int
        self.vfx.NvVFX_Run.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.vfx.NvVFX_Run.restype = ctypes.c_int
        self.vfx.NvVFX_SetString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
        self.vfx.NvVFX_SetString.restype = ctypes.c_int
        self.vfx.NvVFX_SetU32.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        self.vfx.NvVFX_SetU32.restype = ctypes.c_int
        self.vfx.NvVFX_SetF32.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_float]
        self.vfx.NvVFX_SetF32.restype = ctypes.c_int
        self.vfx.NvVFX_SetImage.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(NvCVImage)]
        self.vfx.NvVFX_SetImage.restype = ctypes.c_int
        self.vfx.NvVFX_SetCudaStream.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
        self.vfx.NvVFX_SetCudaStream.restype = ctypes.c_int
        self.vfx.NvVFX_AllocateState.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        self.vfx.NvVFX_AllocateState.restype = ctypes.c_int
        self.vfx.NvVFX_DeallocateState.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.vfx.NvVFX_DeallocateState.restype = ctypes.c_int
        self.vfx.NvVFX_SetStateObjectHandleArray.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self.vfx.NvVFX_SetStateObjectHandleArray.restype = ctypes.c_int

    def _check(self, status: int, label: str) -> None:
        if status != 0:
            raw = self.nvcv.NvCV_GetErrorStringFromCode(status)
            msg = raw.decode("utf-8", errors="replace") if raw else "unknown error"
            raise RuntimeError(f"{label} failed ({status}): {msg}")

    def _frame_buffers(self) -> tuple[tuple[NvCVImage, int], ...]:
        return (
            (self.gpu_in, NVCV_BGR),
            (self.gpu_blurred_bg, NVCV_BGR),
            (self.gpu_bg_work, NVCV_BGR),
            (self.gpu_relit_fg, NVCV_BGR),
            (self.gpu_final, NVCV_BGR),
            (self.gpu_final_orig, NVCV_BGR),
            (self.gpu_matte, NVCV_A),
        )

    def _alloc_frame_buffers(self, width: int, height: int) -> None:
        if (width, height) == (self.width, self.height):
            return
        self._chroma_color = None
        all_imgs = self._frame_buffers()
        if self.width > 0:
            for im, _ in all_imgs:
                self.nvcv.NvCVImage_Dealloc(ctypes.byref(im))
        for im, fmt in all_imgs:
            self._check(
                self.nvcv.NvCVImage_Alloc(
                    ctypes.byref(im), width, height, fmt, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
                ),
                f"Alloc {width}x{height}",
            )
        self.width = width
        self.height = height
        self.frame_generation += 1

    def ensure_dimensions(self, width: int, height: int) -> None:
        if (width, height) == self._bound_dimensions:
            return
        self._bound_dimensions = None
        self._alloc_frame_buffers(width, height)
        self._check(self.vfx.NvVFX_SetImage(self.fx_aigs, b"SrcImage0", ctypes.byref(self.gpu_in)), "AIGS Src0")
        self._check(self.vfx.NvVFX_SetImage(self.fx_aigs, b"DstImage0", ctypes.byref(self.gpu_matte)), "AIGS Dst0")

        self._check(self.vfx.NvVFX_SetImage(self.fx_blur, b"SrcImage0", ctypes.byref(self.gpu_in)), "Blur Src0")
        self._check(self.vfx.NvVFX_SetImage(self.fx_blur, b"SrcImage1", ctypes.byref(self.gpu_matte)), "Blur Src1")
        self._check(
            self.vfx.NvVFX_SetImage(self.fx_blur, b"DstImage0", ctypes.byref(self.gpu_blurred_bg)),
            "Blur Dst0",
        )
        # BackgroundBlur requires fast (<0.1ms) NvVFX_Load to reallocate NPP scratch for cropped dimensions
        self._load_effect(self.fx_blur, "BackgroundBlur resize")

        if self.relight is not None:
            self.relight.bind_frames()
        self._bound_dimensions = (width, height)

    def transfer_image(self, src, dst, label: str) -> None:
        self._check(
            self.nvcv.NvCVImage_Transfer(src, dst, 1.0, self.stream, ctypes.byref(self.tmp_img)), label
        )

    def upload_background(self, frame: np.ndarray) -> None:
        self._chroma_color = None
        image = self._wrap_cpu_image(frame)
        self.transfer_image(ctypes.byref(image), ctypes.byref(self.gpu_bg_work), "Background H2D")

    def upload_chroma_background(self, color: str, buffer: np.ndarray) -> None:
        from frame_forge.effects.blur import chroma_bgr

        if color != self._chroma_color:
            buffer[:] = chroma_bgr(color)
            self.upload_background(buffer)
            self._chroma_color = color

    @staticmethod
    def _wrap_cpu_image(arr: np.ndarray) -> NvCVImage:
        h, w = arr.shape[:2]
        is_matte = arr.ndim == 2
        channels = 1 if is_matte else 3
        return NvCVImage(
            width=w,
            height=h,
            pitch=int(arr.strides[0]),
            pixelFormat=NVCV_A if is_matte else NVCV_BGR,
            componentType=NVCV_U8,
            pixelBytes=channels,
            componentBytes=1,
            numComponents=channels,
            planar=NVCV_CHUNKY,
            gpuMem=NVCV_CPU,
            pixels=ctypes.c_void_p(arr.ctypes.data),
            bufferBytes=arr.nbytes,
        )


_PRELOADED_VFX_SESSION: _NvVFXStudioSession | None = None
_VFX_PRELOAD_LOCK = threading.Lock()


def preload_vfx_studio_session(
    arsdk_dir: Path, vfxsdk_dir: Path, gpu_id: int = 0, *, environments_dir: Path | None = None
) -> bool:
    """Pre-load libVideoFXLocal (AIGS + GPU Blur + Relighting) before cv2/Qt6 imports."""
    global _PRELOADED_VFX_SESSION
    with _VFX_PRELOAD_LOCK:
        if _PRELOADED_VFX_SESSION is not None and _PRELOADED_VFX_SESSION.aigs_blur_ready:
            return True
        if not (vfxsdk_dir / "lib" / "libVideoFXLocal.so.1").is_file():
            log.info("NVIDIA VideoFX SDK directory %s not present; using MODNet blur fallback", vfxsdk_dir)
            return False
        try:
            _PRELOADED_VFX_SESSION = _NvVFXStudioSession(
                arsdk_dir=arsdk_dir,
                vfxsdk_dir=vfxsdk_dir,
                environments_dir=environments_dir or vfxsdk_dir.parents[1] / ENVIRONMENTS_SUBDIR,
                gpu_id=gpu_id,
            )
            log.info(
                "Loaded native NVIDIA VideoFX SDK on GPU %d (aigs_blur=%s, relighting=%s)",
                gpu_id,
                _PRELOADED_VFX_SESSION.aigs_blur_ready,
                _PRELOADED_VFX_SESSION.relighting_ready,
            )
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("NVIDIA VideoFX SDK preload unavailable (%s); falling back to MODNet blur", exc)
            return False


class VFXStudioEngine:
    """Unified GPU stage sharing one AIGS matte across Relighting and Background Studio."""

    def __init__(self, nvidia_dir: Path, gpu_id: int = 0, *, environments_dir: Path | None = None) -> None:
        self.nvidia_dir = nvidia_dir
        self.gpu_id = gpu_id
        self.environments_dir = environments_dir or nvidia_dir.parent / ENVIRONMENTS_SUBDIR
        self._background_hdr_dirs = hdr_library_dirs(self.environments_dir, nvidia_dir)
        self._session: _NvVFXStudioSession | None = None
        self._projection: _RelightPass | None = None
        self._projection_failure: tuple | None = None
        self._media: BackgroundMedia | None = None
        self.background_fallback: str | None = None
        self._out_buf: np.ndarray | None = None
        self._orig_comp_buf: np.ndarray | None = None
        self._bg_buf: np.ndarray | None = None
        self._matte_buf: np.ndarray | None = None
        self._attach_or_init()

    def _attach_or_init(self) -> None:
        with _VFX_PRELOAD_LOCK:
            if _PRELOADED_VFX_SESSION is not None and _PRELOADED_VFX_SESSION.aigs_blur_ready:
                self._session = _PRELOADED_VFX_SESSION
                return
        vfxsdk_dir = self.nvidia_dir / "vfxsdk"
        if not (vfxsdk_dir / "lib" / "libVideoFXLocal.so.1").is_file():
            return
        if preload_vfx_studio_session(
            arsdk_dir=self.nvidia_dir / "arsdk", vfxsdk_dir=vfxsdk_dir, gpu_id=self.gpu_id,
            environments_dir=self.environments_dir,
        ):
            with _VFX_PRELOAD_LOCK:
                self._session = _PRELOADED_VFX_SESSION

    @property
    def blur_available(self) -> bool:
        return self._session is not None and self._session.aigs_blur_ready

    @property
    def relighting_available(self) -> bool:
        return self._session is not None and self._session.relighting_ready

    def custom_background(
        self, filename: str, frame: np.ndarray, strength: float, darkness: float
    ) -> np.ndarray | None:
        from frame_forge.effects.background_media import BackgroundMedia

        if self._media is None:
            self._media = BackgroundMedia(self.environments_dir)
        height, width = frame.shape[:2]
        return self._media.frame(filename, width, height, strength, darkness)

    def release_background(self) -> None:
        self._release_media()
        if self._session is not None and self._projection is not None:
            with self._session.lock:
                self._session._select_device()
                self._release_projection()
        self._projection_failure = None

    def _release_media(self) -> None:
        if self._media is not None:
            self._media.close()
            self._media = None

    def _release_projection(self) -> None:
        if self._projection is not None:
            self._projection.close()
            self._projection = None
        self._projection_failure = None

    def _project_background(
        self, sess: _NvVFXStudioSession, path: Path | None, pan: int, fov: int, gain: float, fg_gain: float
    ) -> _RelightPass | None:
        if not sess.relighting_ready:
            self.background_fallback = "projection_unavailable"
            return None
        if path is None or not path.is_file():
            self.background_fallback = "media_unavailable"
            return None
        key = (path, pan, fov, gain, sess.width, sess.height)
        if self._projection_failure == key:
            self.background_fallback = "projection_unavailable"
            return None
        try:
            if self._projection is None:
                self._projection = _RelightPass(sess, projection=True)
            self._projection.bind_frames()
            if not self._projection.bind_hdr(path):
                self.background_fallback = "media_unavailable"
                return None
            self._projection.run(pan, fg_gain, fov_deg=fov, bg_gain=gain)
            self._projection_failure = None
            return self._projection
        except RuntimeError as exc:
            log.warning("HDRI projection failed (%s); using Bokeh Blur", exc)
            sess.cudart.cudaStreamSynchronize(sess.stream)
            self._release_projection()
            self._projection_failure = key
            self.background_fallback = "projection_unavailable"
            return None

    def apply(
        self,
        bgr_frame: np.ndarray,
        *,
        blur_enabled: bool = False,
        blur_mode: str = "bokeh",
        blur_strength: float = 0.65,
        studio_dim_darkness: float = 0.45,
        chroma_color: str = DEFAULT_CHROMA_COLOR,
        hide_office_chair: bool = True,
        mask_precision: str = "quality",
        background_asset: str = "",
        background_hdri: str = "",
        background_same_hdri: bool = True,
        background_pan_deg: int = 0,
        background_fov_deg: int = 60,
        background_gain: float = 1.0,
        relight_enabled: bool = False,
        relight_alpha: float = 0.65,
        relight_hdr: str = DEFAULT_RELIGHT_HDR,
        relight_pan_deg: int = 0,
        relight_brightness: float = 1.0,
        strict: bool = False,
    ) -> np.ndarray:
        """Composite the selected background and optional Relighting with a shared AIGS matte."""
        self.background_fallback = None
        want_custom = blur_enabled and blur_mode == "custom"
        want_projection = blur_enabled and blur_mode == "hdri"
        if not want_custom:
            self._release_media()
        if not want_projection:
            if self._projection is not None:
                # The media decoder can remain open when switching to Custom Image / Video.
                assert self._session is not None
                with self._session.lock:
                    self._session._select_device()
                    self._release_projection()
            self._projection_failure = None
        sess = self._session
        if sess is None or not sess.aigs_blur_ready:
            if strict and (blur_enabled or relight_enabled):
                raise RuntimeError("NVIDIA Background Blur and Relighting are unavailable")
            return bgr_frame

        want_background = bool(
            blur_enabled
            and (
                blur_mode in MEDIA_BACKGROUND_MODES or blur_mode == "chroma" or blur_strength > 0.01
                or (blur_mode == "studio_dim" and studio_dim_darkness > 0.01)
            )
        )
        want_relight = bool(relight_enabled and relight_alpha > 0.01 and sess.relighting_ready)
        if strict and relight_enabled and relight_alpha > 0.01 and not want_relight:
            raise RuntimeError("NVIDIA Relighting is unavailable")
        if not want_background and not want_relight:
            return bgr_frame

        import cv2
        import numpy as np

        from frame_forge.effects.background_media import style_background

        custom = None
        if want_custom:
            custom = self.custom_background(background_asset, bgr_frame, blur_strength, studio_dim_darkness)
            if custom is None:
                self.background_fallback = "media_unavailable"

        with sess.lock:
            src = np.ascontiguousarray(bgr_frame)
            h, w = src.shape[:2]
            if self._out_buf is None or self._out_buf.shape != src.shape:
                self._out_buf = np.empty_like(src)
                self._orig_comp_buf = np.empty_like(src)
                self._bg_buf = np.empty_like(src)
                self._matte_buf = np.empty((h, w), dtype=np.uint8)

            assert self._orig_comp_buf is not None
            assert self._bg_buf is not None
            assert self._matte_buf is not None

            try:
                sess._select_device()
                mask_mode = (2 if hide_office_chair else 0) + (1 if mask_precision == "performance" else 0)
                sess.ensure_mask_mode(mask_mode, strict=strict)
                sess.ensure_dimensions(w, h)

                cpu_in = sess._wrap_cpu_image(src)
                sess._check(
                    sess.nvcv.NvCVImage_Transfer(
                        ctypes.byref(cpu_in), ctypes.byref(sess.gpu_in), 1.0, sess.stream, ctypes.byref(sess.tmp_img)
                    ),
                    "VFX H2D",
                )

                # 1. Shared AI Green Screen matte (0.79 ms @ 1080p)
                sess._check(sess.vfx.NvVFX_Run(sess.fx_aigs, 1), "Run AIGS")

                # 2. Coupled projection can supply both outputs in one SDK run.
                projection = None
                if want_projection:
                    hdr_dir, *legacy_dirs = sess.hdr_dirs
                    if background_same_hdri:
                        asset = resolve_relight_hdr_path(hdr_dir, relight_hdr, *legacy_dirs, fallback=False)
                        path = asset[1] if asset else None
                        pan = relight_pan_deg
                    else:
                        path = find_hdr_file(self._background_hdr_dirs, background_hdri)
                        pan = background_pan_deg
                    projection = self._project_background(
                        sess, path, pan, background_fov_deg, background_gain, relight_brightness
                    )

                foreground = None
                if want_relight and projection is not None and background_same_hdri:
                    foreground = projection.foreground
                elif want_relight and sess.relight is not None:
                    hdr_dir, *legacy_dirs = sess.hdr_dirs
                    asset = resolve_relight_hdr_path(hdr_dir, relight_hdr, *legacy_dirs)
                    if asset and sess.relight.bind_hdr(asset[1]):
                        sess.relight.run(relight_pan_deg, relight_brightness)
                        foreground = sess.relight.foreground
                    elif strict:
                        raise RuntimeError(f"Unable to load an HDR environment for '{relight_hdr}'")
                ran_relight = foreground is not None

                # 3. Prepare the replacement background.
                bg_gpu_ptr = ctypes.byref(sess.gpu_in)
                styled = None
                if projection is not None:
                    assert projection.projected is not None
                    bg_gpu_ptr = ctypes.byref(projection.projected)
                    if blur_strength > 0.01 or studio_dim_darkness > 0.01:
                        cpu_bg = sess._wrap_cpu_image(self._bg_buf)
                        sess.transfer_image(bg_gpu_ptr, ctypes.byref(cpu_bg), "Projected HDRI D2H")
                        sess.cudart.cudaStreamSynchronize(sess.stream)
                        styled = style_background(self._bg_buf, blur_strength, studio_dim_darkness)
                        sess.upload_background(styled)
                        bg_gpu_ptr = ctypes.byref(sess.gpu_bg_work)
                elif custom is not None:
                    sess.upload_background(custom)
                    bg_gpu_ptr = ctypes.byref(sess.gpu_bg_work)
                elif want_background and blur_mode == "chroma":
                    sess.upload_chroma_background(chroma_color, self._bg_buf)
                    bg_gpu_ptr = ctypes.byref(sess.gpu_bg_work)
                elif want_background:
                    if self.background_fallback:
                        blur_strength = max(blur_strength, DEFAULT_BLUR_STRENGTH)
                    if blur_strength > 0.01:
                        s_val = float(blur_strength)
                        if abs(s_val - sess._last_blur_strength) > 1e-4:
                            sess._check(sess.vfx.NvVFX_SetF32(sess.fx_blur, b"Strength", s_val), "Set Blur Strength")
                            sess._last_blur_strength = s_val
                        sess._check(sess.vfx.NvVFX_Run(sess.fx_blur, 1), "Run BackgroundBlur")
                        bg_gpu_ptr = ctypes.byref(sess.gpu_blurred_bg)

                    if blur_mode == "studio_dim" and studio_dim_darkness > 0.01:
                        cpu_bg = sess._wrap_cpu_image(self._bg_buf)
                        sess._check(
                            sess.nvcv.NvCVImage_Transfer(
                                bg_gpu_ptr, ctypes.byref(cpu_bg), 1.0, sess.stream, ctypes.byref(sess.tmp_img)
                            ),
                            "StudioDim BG D2H",
                        )
                        sess.cudart.cudaStreamSynchronize(sess.stream)
                        gain = max(0.15, 1.0 - float(studio_dim_darkness))
                        gray = cv2.cvtColor(self._bg_buf, cv2.COLOR_BGR2GRAY)
                        desat = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
                        dimmed = cv2.addWeighted(self._bg_buf, 0.65 * gain, desat, 0.35 * gain, 0.0)
                        cpu_dim = sess._wrap_cpu_image(np.ascontiguousarray(dimmed))
                        sess._chroma_color = None
                        sess._check(
                            sess.nvcv.NvCVImage_Transfer(
                                ctypes.byref(cpu_dim),
                                ctypes.byref(sess.gpu_bg_work),
                                1.0,
                                sess.stream,
                                ctypes.byref(sess.tmp_img),
                            ),
                            "StudioDim BG H2D",
                        )
                        bg_gpu_ptr = ctypes.byref(sess.gpu_bg_work)

                # 4. GPU Matte Composite + optional smooth Relighting Alpha mix
                fg_gpu_ptr = ctypes.byref(foreground if foreground is not None else sess.gpu_in)
                cpu_out = sess._wrap_cpu_image(self._out_buf)

                if sess._has_gpu_composite:
                    sess._check(
                        sess.nvcv.NvCVImage_Composite(
                            fg_gpu_ptr,
                            bg_gpu_ptr,
                            ctypes.byref(sess.gpu_matte),
                            ctypes.byref(sess.gpu_final),
                            sess.stream,
                        ),
                        "GPU Composite",
                    )
                    sess._check(
                        sess.nvcv.NvCVImage_Transfer(
                            ctypes.byref(sess.gpu_final),
                            ctypes.byref(cpu_out),
                            1.0,
                            sess.stream,
                            ctypes.byref(sess.tmp_img),
                        ),
                        "VFX Final D2H",
                    )
                    if ran_relight and relight_alpha < 0.999:
                        if want_background:
                            cpu_orig_comp = sess._wrap_cpu_image(self._orig_comp_buf)
                            sess._check(
                                sess.nvcv.NvCVImage_Composite(
                                    ctypes.byref(sess.gpu_in),
                                    bg_gpu_ptr,
                                    ctypes.byref(sess.gpu_matte),
                                    ctypes.byref(sess.gpu_final_orig),
                                    sess.stream,
                                ),
                                "GPU Orig Composite",
                            )
                            sess._check(
                                sess.nvcv.NvCVImage_Transfer(
                                    ctypes.byref(sess.gpu_final_orig),
                                    ctypes.byref(cpu_orig_comp),
                                    1.0,
                                    sess.stream,
                                    ctypes.byref(sess.tmp_img),
                                ),
                                "VFX Orig D2H",
                            )
                            sess.cudart.cudaStreamSynchronize(sess.stream)
                            return cv2.addWeighted(
                                self._out_buf,
                                float(relight_alpha),
                                self._orig_comp_buf,
                                float(1.0 - relight_alpha),
                                0.0,
                            )
                        sess.cudart.cudaStreamSynchronize(sess.stream)
                        return cv2.addWeighted(
                            self._out_buf, float(relight_alpha), src, float(1.0 - relight_alpha), 0.0
                        )

                    sess.cudart.cudaStreamSynchronize(sess.stream)
                    return self._out_buf.copy()

                # Older NvCVImage builds may lack GPU compositing.
                for gpu_ptr, buffer in (
                    (fg_gpu_ptr, self._out_buf),
                    (bg_gpu_ptr, self._bg_buf),
                    (ctypes.byref(sess.gpu_matte), self._matte_buf),
                ):
                    cpu_image = sess._wrap_cpu_image(buffer)
                    sess._check(
                        sess.nvcv.NvCVImage_Transfer(
                            gpu_ptr, ctypes.byref(cpu_image), 1.0, sess.stream, ctypes.byref(sess.tmp_img)
                        ),
                        "Background composite D2H",
                    )
                sess.cudart.cudaStreamSynchronize(sess.stream)
                alpha = self._matte_buf.astype(np.float32) / 255.0
                fg = self._out_buf
                if ran_relight and relight_alpha < 0.999:
                    fg = cv2.addWeighted(fg, relight_alpha, src, 1.0 - relight_alpha, 0.0)
                return cv2.blendLinear(fg, self._bg_buf, alpha, 1.0 - alpha)
            except Exception as exc:
                if strict:
                    raise
                if want_custom or want_projection:
                    self.background_fallback = "full_frame_blur"
                    log.warning("VFXStudioEngine frame failure (%s); using full-frame blur", exc)
                    sess.cudart.cudaStreamSynchronize(sess.stream)
                    return style_background(bgr_frame, max(blur_strength, DEFAULT_BLUR_STRENGTH))
                log.warning("VFXStudioEngine frame failure (%s); returning input frame", exc)
                return bgr_frame

    def close(self) -> None:
        self.release_background()
