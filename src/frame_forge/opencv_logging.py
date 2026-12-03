"""OpenCV native logging guard (BL-0008).

OpenCV's C++ logger writes V4L2 warnings (e.g. on USB disconnect / `VideoCapture.release()` of a
dead descriptor) to `std::cerr`. With NVIDIA AR SDK libraries loaded RTLD_GLOBAL, those writes can be
routed into a broken leaked `std::ostream::sentry` and crash the process. Silencing the native logger
removes that write path entirely; explicit user overrides of `OPENCV_LOG_LEVEL` stay respected.
"""

from __future__ import annotations

import os
from types import ModuleType

from frame_forge.logger import get_logger

OPENCV_LOG_LEVEL_ENV = "OPENCV_LOG_LEVEL"
_SILENT_VALUES = frozenset({"0", "O", "OFF", "S", "SILENT", "DISABLE", "DISABLED"})

log = get_logger("opencv_logging")


def default_opencv_log_level_off() -> None:
    """Must run before the first `import cv2` so OpenCV's logger starts silent."""
    os.environ.setdefault(OPENCV_LOG_LEVEL_ENV, "OFF")


def silence_opencv_native_logging(cv2_module: ModuleType) -> bool:
    """Defensively force OpenCV's native log level to SILENT unless the user explicitly opted in to logs."""
    default_opencv_log_level_off()
    requested = os.environ.get(OPENCV_LOG_LEVEL_ENV, "OFF").strip().upper()
    if requested not in _SILENT_VALUES:
        log.info("Keeping explicit %s=%s (native OpenCV logging stays enabled)", OPENCV_LOG_LEVEL_ENV, requested)
        return False

    utils_logging = getattr(getattr(cv2_module, "utils", None), "logging", None)
    try:
        if utils_logging is not None and hasattr(utils_logging, "setLogLevel"):
            utils_logging.setLogLevel(getattr(utils_logging, "LOG_LEVEL_SILENT", 0))
            return True
        set_level = getattr(cv2_module, "setLogLevel", None)
        if callable(set_level):
            set_level(0)
            return True
    except Exception as exc:  # noqa: BLE001 - cv2.error / binding differences must never break startup
        log.debug("Could not set OpenCV native log level: %s", exc)
    return False
