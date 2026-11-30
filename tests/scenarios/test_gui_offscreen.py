"""One small offscreen construction/apply/close smoke for the native UI."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.presets import Preset, PresetStore
from frame_forge.ui.main_window import MainWindow


def test_main_window_offscreen_construct_apply_close(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, width=640, height=360, fps=30)
    store = PresetStore(paths.presets_dir)
    preset = Preset()
    window = MainWindow(config, store, preset)
    window._load_preset(preset.name)
    window.close()
    app.processEvents()
