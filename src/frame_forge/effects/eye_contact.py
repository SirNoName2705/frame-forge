"""Native Linux NVIDIA AR SDK (libnvARPose / GazeRedirection) Eye Contact effect."""

from __future__ import annotations

import ctypes
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from frame_forge.effects.cuda_memory import AR_MIN_FREE_VRAM, require_free_vram
from frame_forge.logger import get_logger
from frame_forge.runtime_env import sdk_cudart_path

if TYPE_CHECKING:
    import numpy as np

log = get_logger("effects.eye_contact")

NVCV_BGR = 5
NVCV_U8 = 1
NVCV_CHUNKY = 0
NVCV_CPU = 0
NVCV_GPU = 1
LANDMARK_COUNT = 68
MAX_FACES = 8


class NvCVImage(ctypes.Structure):
    """Exact 64-byte ABI mirror of NVIDIA's struct NvCVImage on x86_64 Linux."""

    _fields_ = [
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("pitch", ctypes.c_int32),
        ("pixelFormat", ctypes.c_uint32),
        ("componentType", ctypes.c_uint32),
        ("pixelBytes", ctypes.c_uint8),
        ("componentBytes", ctypes.c_uint8),
        ("numComponents", ctypes.c_uint8),
        ("planar", ctypes.c_uint8),
        ("gpuMem", ctypes.c_uint8),
        ("colorspace", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8 * 2),
        ("pixels", ctypes.c_void_p),
        ("deletePtr", ctypes.c_void_p),
        ("deleteProc", ctypes.c_void_p),
        ("bufferBytes", ctypes.c_uint64),
    ]


class NvAR_Point2f(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float)]


class NvAR_Point3f(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float), ("z", ctypes.c_float)]


class NvAR_Quaternion(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("z", ctypes.c_float),
        ("w", ctypes.c_float),
    ]


class NvAR_Rect(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("width", ctypes.c_float),
        ("height", ctypes.c_float),
    ]


class NvAR_BBoxes(ctypes.Structure):
    _fields_ = [
        ("boxes", ctypes.POINTER(NvAR_Rect)),
        ("num_boxes", ctypes.c_uint8),
        ("max_boxes", ctypes.c_uint8),
    ]


class _NvARGazeSession:
    """Low-level ctypes session holding a loaded GazeRedirection NvAR_FeatureHandle on GPU."""

    def __init__(
        self, arsdk_dir: Path, gpu_id: int = 0, *, multi_person: bool = False, eye_size_sensitivity: int = 3
    ) -> None:
        self.gpu_id = gpu_id
        self.multi_person = multi_person
        self.stream = ctypes.c_void_p()
        self.handle = ctypes.c_void_p()
        self.gpu_in = NvCVImage()
        self.gpu_out = NvCVImage()
        self.tmp_img = NvCVImage()
        self.width = 0
        self.height = 0
        self._lookaway_enabled = True
        self._eye_sensitivity = eye_size_sensitivity
        self._closed = False

        # Output buffers kept alive for the lifetime of handle
        capacity = MAX_FACES if multi_person else 1
        self._landmarks = (NvAR_Point2f * (LANDMARK_COUNT * capacity))()
        self._gaze_out_landmarks = (NvAR_Point2f * (12 * capacity))()
        self._landmarks_conf = (ctypes.c_float * (LANDMARK_COUNT * capacity))()
        self._gaze_angles = (ctypes.c_float * (2 * capacity))()
        self._head_trans = (ctypes.c_float * (3 * capacity))()
        self._head_pose = (NvAR_Quaternion * capacity)()
        self._gaze_dir = (NvAR_Point3f * (2 * capacity))()
        self._bbox_rects = (NvAR_Rect * capacity)()
        self._bboxes = NvAR_BBoxes(boxes=self._bbox_rects, num_boxes=0, max_boxes=capacity)

        lib_dir = arsdk_dir / "lib"
        models_dir = lib_dir / "models"
        cudart_path = sdk_cudart_path(arsdk_dir)
        nvcv_path = lib_dir / "libNVCVImage.so.1.2.0"
        if not nvcv_path.is_file():
            nvcv_path = lib_dir / "libNVCVImage.so.1"
        nvar_path = lib_dir / "libnvARPoseLocal.so.1"

        for required in (cudart_path, nvcv_path, nvar_path):
            if not required.is_file():
                raise FileNotFoundError(f"Missing NVIDIA AR SDK library: {required}")
        if not models_dir.is_dir() or not any(models_dir.glob("*.trtpkg")):
            raise FileNotFoundError(f"Missing GazeRedirection .trtpkg models in {models_dir}")

        self.cudart = ctypes.CDLL(str(cudart_path), mode=ctypes.RTLD_GLOBAL)
        self.cudart.cudaSetDevice.argtypes = [ctypes.c_int]
        self.cudart.cudaSetDevice.restype = ctypes.c_int
        self.cudart.cudaStreamSynchronize.argtypes = [ctypes.c_void_p]
        self.cudart.cudaStreamSynchronize.restype = ctypes.c_int

        rc = self.cudart.cudaSetDevice(gpu_id)
        if rc != 0:
            raise RuntimeError(f"cudaSetDevice({gpu_id}) failed with error {rc}")

        self.nvcv = ctypes.CDLL(str(nvcv_path), mode=ctypes.RTLD_GLOBAL)
        self.nvar = ctypes.CDLL(str(nvar_path), mode=ctypes.RTLD_GLOBAL)
        self._bind_signatures()

        try:
            self._load(models_dir)
        except BaseException:
            self.close()
            raise

    def _load(self, models_dir: Path) -> None:
        self.nvar.NvAR_ConfigureLogger(1, b"stderr", None, None)
        self._check(self.nvar.NvAR_CudaStreamCreate(ctypes.byref(self.stream)), "NvAR_CudaStreamCreate")
        self._check(self.nvar.NvAR_Create(b"GazeRedirection", ctypes.byref(self.handle)), "NvAR_Create")

        self._check(self.nvar.NvAR_SetS32(self.handle, b"NvAR_Parameter_Config_GPU", self.gpu_id), "Set GPU")
        self._check(
            self.nvar.NvAR_SetString(self.handle, b"NvAR_Parameter_Config_ModelDir", str(models_dir).encode()),
            "Set ModelDir",
        )
        self._check(
            self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_Landmarks_Size", LANDMARK_COUNT),
            "Landmarks_Size",
        )
        self._check(self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_Temporal", 0xFFFFFFFF), "Temporal")
        self._check(self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_GazeRedirect", 1), "GazeRedirect")
        self._check(
            self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_MultiPerson", int(self.multi_person)),
            "MultiPerson",
        )
        self._check(self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_EnableLookAway", 1), "EnableLookAway")
        # LookAwayIntervalMin / LookAwayIntervalRange are measured in frames (1..600), not seconds (BL-0017):
        # 120 + [0..210] frames @ 30 FPS -> natural micro-break every ~4.0..11.0 seconds with subtle <=4 deg offset.
        self._check(self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_LookAwayOffsetMax", 4), "LookAwayMax")
        self._check(
            self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_LookAwayIntervalRange", 210), "LookAwayRange"
        )
        self._check(
            self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_LookAwayIntervalMin", 120), "LookAwayMin"
        )
        self._check(self.nvar.NvAR_SetCudaStream(self.handle, b"NvAR_Parameter_Config_CUDAStream", self.stream), "CUDAStream")
        self._check(self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_UseCudaGraph", 1), "UseCudaGraph")
        self._check(
            self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_EyeSizeSensitivity", self._eye_sensitivity),
            "EyeSizeSensitivity",
        )

        # Maximum SDK transition thresholds (35 deg) to accommodate top-of-monitor webcams
        for low_param in (
            b"NvAR_Parameter_Config_GazePitchThresholdLow",
            b"NvAR_Parameter_Config_GazeYawThresholdLow",
            b"NvAR_Parameter_Config_HeadPitchThresholdLow",
            b"NvAR_Parameter_Config_HeadYawThresholdLow",
        ):
            self._check(self.nvar.NvAR_SetF32(self.handle, low_param, 25.0), low_param.decode())

        for high_param in (
            b"NvAR_Parameter_Config_GazePitchThresholdHigh",
            b"NvAR_Parameter_Config_GazeYawThresholdHigh",
            b"NvAR_Parameter_Config_HeadPitchThresholdHigh",
            b"NvAR_Parameter_Config_HeadYawThresholdHigh",
        ):
            self._check(self.nvar.NvAR_SetF32(self.handle, high_param, 35.0), high_param.decode())

        require_free_vram(self.cudart, self.gpu_id, AR_MIN_FREE_VRAM, "NvAR_Load GazeRedirection")
        self._check(self.nvar.NvAR_Load(self.handle), "NvAR_Load")
        self._bind_static_outputs()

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

        self.nvar.NvAR_ConfigureLogger.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p]
        self.nvar.NvAR_ConfigureLogger.restype = ctypes.c_int
        self.nvar.NvAR_Create.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
        self.nvar.NvAR_Create.restype = ctypes.c_int
        self.nvar.NvAR_Load.argtypes = [ctypes.c_void_p]
        self.nvar.NvAR_Load.restype = ctypes.c_int
        self.nvar.NvAR_Run.argtypes = [ctypes.c_void_p]
        self.nvar.NvAR_Run.restype = ctypes.c_int
        self.nvar.NvAR_Destroy.argtypes = [ctypes.c_void_p]
        self.nvar.NvAR_Destroy.restype = ctypes.c_int
        self.nvar.NvAR_SetString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
        self.nvar.NvAR_SetString.restype = ctypes.c_int
        self.nvar.NvAR_SetU32.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        self.nvar.NvAR_SetU32.restype = ctypes.c_int
        self.nvar.NvAR_SetS32.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32]
        self.nvar.NvAR_SetS32.restype = ctypes.c_int
        self.nvar.NvAR_SetF32.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_float]
        self.nvar.NvAR_SetF32.restype = ctypes.c_int
        self.nvar.NvAR_SetF32Array.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_int,
        ]
        self.nvar.NvAR_SetF32Array.restype = ctypes.c_int
        self.nvar.NvAR_SetObject.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_ulong]
        self.nvar.NvAR_SetObject.restype = ctypes.c_int
        self.nvar.NvAR_SetCudaStream.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
        self.nvar.NvAR_SetCudaStream.restype = ctypes.c_int
        self.nvar.NvAR_CudaStreamCreate.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        self.nvar.NvAR_CudaStreamCreate.restype = ctypes.c_int
        self.nvar.NvAR_CudaStreamDestroy.argtypes = [ctypes.c_void_p]
        self.nvar.NvAR_CudaStreamDestroy.restype = ctypes.c_int

    def _check(self, status: int, label: str) -> None:
        if status != 0:
            raw = self.nvcv.NvCV_GetErrorStringFromCode(status)
            msg = raw.decode("utf-8", errors="replace") if raw else "unknown error"
            raise RuntimeError(f"{label} failed ({status}): {msg}")

    def _bind_static_outputs(self) -> None:
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle, b"NvAR_Parameter_Output_Landmarks", self._landmarks, ctypes.sizeof(NvAR_Point2f)
            ),
            "Output_Landmarks",
        )
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle,
                b"NvAR_Parameter_Output_GazeOutputLandmarks",
                self._gaze_out_landmarks,
                ctypes.sizeof(NvAR_Point2f),
            ),
            "Output_GazeOutputLandmarks",
        )
        self._check(
            self.nvar.NvAR_SetF32Array(
                self.handle, b"NvAR_Parameter_Output_LandmarksConfidence", self._landmarks_conf, len(self._landmarks_conf)
            ),
            "Output_LandmarksConfidence",
        )
        self._check(
            self.nvar.NvAR_SetF32Array(
                self.handle, b"NvAR_Parameter_Output_OutputGazeVector", self._gaze_angles, len(self._gaze_angles)
            ),
            "Output_OutputGazeVector",
        )
        self._check(
            self.nvar.NvAR_SetF32Array(
                self.handle, b"NvAR_Parameter_Output_OutputHeadTranslation", self._head_trans, len(self._head_trans)
            ),
            "Output_OutputHeadTranslation",
        )
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle, b"NvAR_Parameter_Output_HeadPose", self._head_pose, ctypes.sizeof(NvAR_Quaternion)
            ),
            "Output_HeadPose",
        )
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle, b"NvAR_Parameter_Output_GazeDirection", self._gaze_dir, ctypes.sizeof(NvAR_Point3f)
            ),
            "Output_GazeDirection",
        )
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle,
                b"NvAR_Parameter_Output_BoundingBoxes",
                ctypes.byref(self._bboxes),
                ctypes.sizeof(NvAR_BBoxes),
            ),
            "Output_BoundingBoxes",
        )

    def ensure_dimensions(self, width: int, height: int) -> None:
        if (width, height) == (self.width, self.height):
            return
        if self.width > 0:
            self.nvcv.NvCVImage_Dealloc(ctypes.byref(self.gpu_in))
            self.nvcv.NvCVImage_Dealloc(ctypes.byref(self.gpu_out))

        self._check(
            self.nvcv.NvCVImage_Alloc(
                ctypes.byref(self.gpu_in), width, height, NVCV_BGR, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
            ),
            "Alloc gpu_in",
        )
        self._check(
            self.nvcv.NvCVImage_Alloc(
                ctypes.byref(self.gpu_out), width, height, NVCV_BGR, NVCV_U8, NVCV_CHUNKY, NVCV_GPU, 1
            ),
            "Alloc gpu_out",
        )
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle, b"NvAR_Parameter_Input_Image", ctypes.byref(self.gpu_in), ctypes.sizeof(NvCVImage)
            ),
            "Input_Image",
        )
        self._check(
            self.nvar.NvAR_SetObject(
                self.handle, b"NvAR_Parameter_Output_Image", ctypes.byref(self.gpu_out), ctypes.sizeof(NvCVImage)
            ),
            "Output_Image",
        )
        self._check(self.nvar.NvAR_SetS32(self.handle, b"NvAR_Parameter_Input_Width", width), "Input_Width")
        self._check(self.nvar.NvAR_SetS32(self.handle, b"NvAR_Parameter_Input_Height", height), "Input_Height")
        self.width = width
        self.height = height

    def set_lookaway(self, enabled: bool) -> None:
        if enabled == self._lookaway_enabled:
            return
        status = self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_EnableLookAway", 1 if enabled else 0)
        if status == 0:
            self._lookaway_enabled = enabled

    def set_eye_size_sensitivity(self, value: int) -> None:
        if value == self._eye_sensitivity:
            return
        self._check(
            self.nvar.NvAR_SetU32(self.handle, b"NvAR_Parameter_Config_EyeSizeSensitivity", value),
            "EyeSizeSensitivity",
        )
        self._eye_sensitivity = value

    def run_bgr_ptr(self, in_ptr: int, in_pitch: int, out_ptr: int, out_pitch: int, width: int, height: int) -> None:
        self.cudart.cudaSetDevice(self.gpu_id)
        self.ensure_dimensions(width, height)

        cpu_in = NvCVImage(
            width=width,
            height=height,
            pitch=in_pitch,
            pixelFormat=NVCV_BGR,
            componentType=NVCV_U8,
            pixelBytes=3,
            componentBytes=1,
            numComponents=3,
            planar=NVCV_CHUNKY,
            gpuMem=NVCV_CPU,
            pixels=ctypes.c_void_p(in_ptr),
        )
        cpu_out = NvCVImage(
            width=width,
            height=height,
            pitch=out_pitch,
            pixelFormat=NVCV_BGR,
            componentType=NVCV_U8,
            pixelBytes=3,
            componentBytes=1,
            numComponents=3,
            planar=NVCV_CHUNKY,
            gpuMem=NVCV_CPU,
            pixels=ctypes.c_void_p(out_ptr),
        )
        self._check(
            self.nvcv.NvCVImage_Transfer(
                ctypes.byref(cpu_in), ctypes.byref(self.gpu_in), 1.0, self.stream, ctypes.byref(self.tmp_img)
            ),
            "Transfer H2D",
        )
        self._check(self.nvar.NvAR_Run(self.handle), "NvAR_Run")
        self._check(
            self.nvcv.NvCVImage_Transfer(
                ctypes.byref(self.gpu_out), ctypes.byref(cpu_out), 1.0, self.stream, ctypes.byref(self.tmp_img)
            ),
            "Transfer D2H",
        )
        self.cudart.cudaStreamSynchronize(self.stream)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.width > 0:
            self.nvcv.NvCVImage_Dealloc(ctypes.byref(self.gpu_in))
            self.nvcv.NvCVImage_Dealloc(ctypes.byref(self.gpu_out))
            self.nvcv.NvCVImage_Dealloc(ctypes.byref(self.tmp_img))
        if self.handle.value:
            self.nvar.NvAR_Destroy(self.handle)
            self.handle = ctypes.c_void_p()
        if self.stream.value:
            self.nvar.NvAR_CudaStreamDestroy(self.stream)
            self.stream = ctypes.c_void_p()


_PRELOADED_SESSION: _NvARGazeSession | None = None
_SESSION_LOCK = threading.Lock()


def preload_eye_contact_session(arsdk_dir: Path, gpu_id: int = 0) -> bool:
    """Pre-load libnvARPose GazeRedirection BEFORE numpy/cv2 imports (avoids -30 symbol clash)."""
    global _PRELOADED_SESSION
    with _SESSION_LOCK:
        if _PRELOADED_SESSION is not None and not _PRELOADED_SESSION._closed:
            return True
        if not (arsdk_dir / "lib").is_dir():
            log.info("NVIDIA AR SDK directory %s not present; Eye Contact will stay disabled", arsdk_dir)
            return False
        try:
            _PRELOADED_SESSION = _NvARGazeSession(arsdk_dir=arsdk_dir, gpu_id=gpu_id)
            log.info("Loaded native NVIDIA AR SDK GazeRedirection on GPU %d", gpu_id)
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("NVIDIA AR SDK preload unavailable (%s); Eye Contact will pass through cleanly", exc)
            return False


class EyeContactEffect:
    """Real-time Eye Contact effect with lookaway toggle and smooth alpha (0.0..1.0) blending."""

    def __init__(self, arsdk_dir: Path, gpu_id: int = 0) -> None:
        self.arsdk_dir = arsdk_dir
        self.gpu_id = gpu_id
        self._out_buf: np.ndarray | None = None
        preload_eye_contact_session(arsdk_dir=arsdk_dir, gpu_id=gpu_id)

    @property
    def is_available(self) -> bool:
        session = _PRELOADED_SESSION
        return session is not None and not session._closed

    def apply(
        self,
        bgr_frame: np.ndarray,
        enabled: bool = True,
        alpha: float = 1.0,
        lookaway: bool = True,
        *,
        multi_person: bool = False,
        eye_size_sensitivity: int = 3,
        strict: bool = False,
    ) -> np.ndarray:
        """Apply GazeRedirection and blend smoothly by alpha in [0.0, 1.0]."""
        if not enabled or alpha <= 0.001:
            return bgr_frame

        import cv2
        import numpy as np

        global _PRELOADED_SESSION
        with _SESSION_LOCK:
            session = _PRELOADED_SESSION
            if session is None or session._closed:
                if strict:
                    raise RuntimeError("NVIDIA Eye Contact is unavailable")
                return bgr_frame

            src = np.ascontiguousarray(bgr_frame)
            h, w = src.shape[:2]
            if self._out_buf is None or self._out_buf.shape != src.shape:
                self._out_buf = np.empty_like(src)

            try:
                # The SDK chooses the multi-person implementation when the handle is loaded.
                if session.multi_person != multi_person:
                    replacement = _NvARGazeSession(
                        self.arsdk_dir,
                        self.gpu_id,
                        multi_person=multi_person,
                        eye_size_sensitivity=eye_size_sensitivity,
                    )
                    session.close()
                    session = _PRELOADED_SESSION = replacement
                session.set_eye_size_sensitivity(eye_size_sensitivity)
                session.set_lookaway(lookaway)
                session.run_bgr_ptr(
                    in_ptr=src.ctypes.data,
                    in_pitch=int(src.strides[0]),
                    out_ptr=self._out_buf.ctypes.data,
                    out_pitch=int(self._out_buf.strides[0]),
                    width=w,
                    height=h,
                )
            except Exception as exc:
                if strict:
                    raise
                log.warning("Eye Contact frame inference failed (%s); returning original frame", exc)
                return bgr_frame

            if alpha >= 0.999:
                return self._out_buf.copy()

            return cv2.addWeighted(self._out_buf, float(alpha), src, float(1.0 - alpha), 0.0)

    def close(self) -> None:
        # Keep preloaded process singleton alive across pipeline restarts unless process exits
        pass
