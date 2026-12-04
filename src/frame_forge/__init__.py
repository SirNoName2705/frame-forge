"""frame-forge: Local Linux webcam studio and real-time RTX video pipeline."""

import os as _os

__version__ = "0.2.0"

# BL-0008: OpenCV must start with its native std::cerr logger silenced, before any submodule imports cv2.
# Mirrors frame_forge.opencv_logging.default_opencv_log_level_off() without importing the logger here.
_os.environ.setdefault("OPENCV_LOG_LEVEL", "OFF")
