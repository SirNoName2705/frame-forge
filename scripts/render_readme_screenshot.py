"""Render the main window with a test card or a supplied example image.

No camera, no private clips, no real presets: temp local dir + Mock controller.
Run: QT_QPA_PLATFORM=offscreen uv run python scripts/render_readme_screenshot.py [out.png] [image]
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
from frame_forge.effects.base import EffectCapabilities
from frame_forge.effects.image_tune import ImageTuneEffect
from frame_forge.presets import PresetStore
from frame_forge.ui.main_window import MainWindow
from frame_forge.ui.theme import apply_theme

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


def main(out: Path, image: Path | None = None) -> None:
    raw = cv2.imread(str(image)) if image else test_card()
    if raw is None:
        raise ValueError(f"Could not read example image: {image}")
    out.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    apply_theme(app, "dark")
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
        preset = store.load("Normal Meeting")
        preset.effects.image_tune_enabled = True
        preset.effects.shadow_lift = 0.65
        preset.effects.color_temp = 0.45
        controller = Mock()
        controller.is_active = False
        controller.camera_control_specs = None
        controller.get_metrics.return_value = Mock(
            capture_fps=30.0, process_ms=0.0, active=False, camera_missing=False,
            mic_level_db=-60.0, mic_speaking=False,
        )
        controller.capabilities = EffectCapabilities(False, False)
        config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=1920,
                               height=1080, fps=30)
        window = MainWindow(config, store, preset, controller=controller)
        window.resize(1360, 760)
        window.show()
        window.tabs.setCurrentIndex(1)  # Lighting & Color tab
        window._refresh_status()
        for _ in range(5):
            app.processEvents()
        processed = ImageTuneEffect().apply(raw, enabled=True, shadow_lift=preset.effects.shadow_lift,
                                            color_temp=preset.effects.color_temp)
        window._on_raw_preview_frame(raw)
        window._on_processed_preview_frame(processed)
        window.set_preview_mode("split")
        for _ in range(5):
            app.processEvents()
        if not window.grab().save(str(out)):
            raise OSError(f"Could not save screenshot: {out}")
        window.close()
        app.processEvents()
    print(out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT,
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
