"""Game Forge console entry point and application lifecycle."""

import argparse
import os
import signal
import sys

from frame_forge.config import DEFAULT_GPU_ID, DEFAULT_VCAM_DEVICE, RuntimeConfig
from frame_forge.runtime_env import ensure_nvidia_runtime_env


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="game-forge", description="Live UVC capture with configurable video effects and capture audio")
    parser.parse_args(argv)
    return run()


def run() -> int:
    # Bound OpenCV's native V4L2 select timeout so signal loss and shutdown stay responsive.
    os.environ.setdefault("OPENCV_VIDEOIO_V4L_SELECT_TIMEOUT", "1")
    paths = ensure_nvidia_runtime_env(allow_reexec=True, prepare_dirs=False)
    config = RuntimeConfig(
        paths,
        vcam_device=os.environ.get("FRAME_FORGE_VCAM_DEVICE", DEFAULT_VCAM_DEVICE),
        gpu_id=int(os.environ.get("FRAME_FORGE_GPU_ID", str(DEFAULT_GPU_ID))),
    )

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    from frame_forge.ui.game.control import ControlWindow
    from frame_forge.ui.theme import apply_theme

    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Game Forge")
    apply_theme(app, "forge")
    window = ControlWindow(config)

    def close_window(_signum: int, _frame: object) -> None:
        window.close()

    signals = (signal.SIGINT, signal.SIGTERM)
    handlers = [signal.signal(signum, close_window) for signum in signals]
    window.show_windows()
    try:
        exit_code = app.exec()
    finally:
        window.pipeline.close()
        window.audio.close()
        for signum, handler in zip(signals, handlers, strict=True):
            signal.signal(signum, handler)
        # Closing the last window can stop the event loop before Qt deletes the widgets.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    if window.restart_requested:
        os.environ.pop("_FRAME_FORGE_ENV_BOOTSTRAPPED", None)
        os.execv(sys.executable, [sys.executable, "-m", "frame_forge", "--game"])
    return exit_code
