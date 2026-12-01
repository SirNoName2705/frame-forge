"""Render an offscreen README screenshot of the main window with a synthetic test card.

No camera, no private clips, no real presets: temp local dir + Mock controller.
Run: QT_QPA_PLATFORM=offscreen uv run python scripts/render_readme_screenshot.py [out.png]
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np
from PySide6.QtWidgets import QApplication

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.audio_hooks import AudioNode
from frame_forge.presets import PresetStore
from frame_forge.ui.main_window import MainWindow

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "docs" / "images" / "frame-forge-gui.png"


def test_card(w: int = 1920, h: int = 1080) -> np.ndarray:
    x = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top = np.array([70, 52, 40], np.float32)  # BGR dark slate
    bottom = np.array([120, 95, 60], np.float32)
    img = (top * (1 - y) + bottom * y + 25 * x).astype(np.uint8)
    img = np.ascontiguousarray(np.broadcast_to(img, (h, w, 3)))
    # Soft bokeh dots as "background"
    rng = np.random.default_rng(3)
    overlay = img.copy()
    for _ in range(40):
        c = (int(rng.integers(0, w)), int(rng.integers(0, int(h * 0.7))))
        cv2.circle(overlay, c, int(rng.integers(25, 90)),
                   tuple(int(v) for v in rng.integers(90, 200, 3)), -1, cv2.LINE_AA)
    img = cv2.addWeighted(cv2.GaussianBlur(overlay, (0, 0), 25), 0.55, img, 0.45, 0)
    # Neutral abstract silhouette (head + shoulders)
    sil = (210, 205, 200)
    cv2.ellipse(img, (w // 2, int(h * 1.02)), (int(w * 0.22), int(h * 0.32)), 0, 180, 360, sil, -1,
                cv2.LINE_AA)
    cv2.circle(img, (w // 2, int(h * 0.45)), int(h * 0.17), sil, -1, cv2.LINE_AA)
    cv2.putText(img, "synthetic test card", (40, h - 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1,
                (235, 235, 235), 2, cv2.LINE_AA)
    return img


def main(out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as tmp, \
            patch("frame_forge.ui.main_window.list_easyeffects_presets",
                  lambda: (["Meeting_Out"], ["Clean_Voice"])), \
            patch("frame_forge.ui.main_window.list_pipewire_devices",
                  lambda: ([AudioNode(node_id=1, name="Headset Analog Stereo", is_default=True)],
                           [AudioNode(node_id=2, name="USB Microphone Mono", is_default=True)])):
        paths = resolve_paths(local_dir_override=Path(tmp) / "local")
        paths.ensure_dirs()
        store = PresetStore(paths.presets_dir)
        store.ensure_defaults()
        preset = store.load("Studio Relight")
        controller = Mock()
        controller.is_active = False
        controller.get_metrics.return_value = Mock(
            capture_fps=30.0, process_ms=9.8, active=False, mic_level_db=-60.0, mic_speaking=False,
        )
        controller.capabilities = Mock(
            eye_contact_available=True, blur_available=True, relighting_available=True,
        )
        config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=1920,
                               height=1080, fps=30)
        window = MainWindow(config, store, preset, controller=controller)
        window.resize(1440, 900)
        window.show()
        window.tabs.setCurrentIndex(1)  # Lighting & Color tab
        window._refresh_status()
        for _ in range(5):
            app.processEvents()
        card = test_card()
        raw_card = cv2.addWeighted(card, 0.78, np.zeros_like(card), 0.22, -12)
        window._on_raw_preview_frame(raw_card)
        window._on_processed_preview_frame(card)
        window.set_preview_mode("split")
        for _ in range(5):
            app.processEvents()
        window.grab().save(str(out))
        window.close()
        app.processEvents()
    print(out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT)
