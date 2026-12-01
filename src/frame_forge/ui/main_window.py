"""Compact native Qt desktop control surface for the video pipeline."""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frame_forge.config import RuntimeConfig
from frame_forge.devices.audio_hooks import list_easyeffects_presets, list_pipewire_devices
from frame_forge.logger import get_logger
from frame_forge.pipeline import PipelineController
from frame_forge.presets import CropRect, Preset, PresetStore, V4L2Settings
from frame_forge.ui.preview_widget import PreviewWidget

log = get_logger("ui.main_window")


class MainWindow(QMainWindow):
    frame_ready = Signal()
    record_progress = Signal(int)
    record_finished = Signal(str)
    crop_changed = Signal(object)

    def __init__(
        self,
        config: RuntimeConfig,
        preset_store: PresetStore,
        initial_preset: Preset,
        auto_activate: bool = False,
        controller: PipelineController | None = None,
        initial_source: str = "camera",
        initial_sample_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Frame Forge")
        self.resize(1280, 820)
        self.config = config
        self.store = preset_store
        self.preset = initial_preset.sanitized()
        self.controller = controller or PipelineController(config=config, initial_preset=self.preset)
        self._sample_paths: tuple[Path, ...] = ()
        self._editing_crop = False
        self._preview_mode = "processed"
        self._frame_lock = threading.Lock()
        self._latest_raw_frame: np.ndarray | None = None
        self._latest_processed_frame: np.ndarray | None = None
        self._frame_dispatch_pending = False

        self._preview = PreviewWidget()
        self._preview.setParent(self)
        self.frame_ready.connect(self._consume_latest_frame, Qt.ConnectionType.QueuedConnection)
        self._preview.crop_changed.connect(self._on_crop_changed)
        self.controller.register_preview_callback(self._on_raw_preview_frame, raw=True)
        self.controller.register_preview_callback(self._on_processed_preview_frame, raw=False)
        self._build_ui()
        self._sync_ui(refresh_audio=True)

        start_mode = "camera"
        if initial_source == "sample_loop":
            if initial_sample_path is not None and initial_sample_path.is_file():
                self._sample_paths = (initial_sample_path.resolve(),)
            else:
                available = self._library()
                legacy = self.config.paths.samples_dir / "sample.mp4"
                if available:
                    self._sample_paths = (legacy,) if legacy in available else (available[0],)
            if self._sample_paths:
                start_mode = "sample_loop"
                blocker = QSignalBlocker(self.source_combo)
                self.source_combo.setCurrentIndex(max(self.source_combo.findData("sample_loop"), 0))
                del blocker
            else:
                log.warning(
                    "Sample loop requested at startup, but no clips found in %s; falling back to Live Camera",
                    self.config.paths.samples_dir,
                )
                self.record_status.setText("Sample folder is empty. Record a sample first.")

        self.controller._source_mode = start_mode
        self.controller.apply_preset(self.preset)
        self.controller.start_preview(
            source_mode=start_mode,
            sample_path=self._sample_paths if start_mode == "sample_loop" else None,
        )
        if auto_activate:
            self._toggle_active(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_status)
        self._timer.start(500)

    @property
    def preview_mode(self) -> str:
        return self._preview_mode

    @property
    def effective_preview_mode(self) -> str:
        return "raw" if self._editing_crop else self._preview_mode

    def _effective_preview_raw(self) -> bool:
        return self._editing_crop or self._preview_mode == "raw"

    def _on_raw_preview_frame(self, frame: np.ndarray) -> None:
        emit = False
        snap = frame.copy()
        with self._frame_lock:
            self._latest_raw_frame = snap
            if self._effective_preview_raw() and not self._frame_dispatch_pending:
                self._frame_dispatch_pending = True
                emit = True
        if emit:
            self.frame_ready.emit()

    def _on_processed_preview_frame(self, frame: np.ndarray) -> None:
        emit = False
        snap = frame.copy()
        with self._frame_lock:
            self._latest_processed_frame = snap
            if not self._effective_preview_raw() and not self._frame_dispatch_pending:
                self._frame_dispatch_pending = True
                emit = True
        if emit:
            self.frame_ready.emit()

    def _consume_latest_frame(self) -> None:
        with self._frame_lock:
            self._frame_dispatch_pending = False
            frame = self._latest_raw_frame if self._effective_preview_raw() else self._latest_processed_frame
        if frame is not None:
            self._preview.set_frame(frame)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.activate_button = QPushButton("Activate")
        self.activate_button.setMinimumHeight(44)
        self.activate_button.clicked.connect(lambda: self._toggle_active(not self.controller.is_active))
        top.addWidget(self.activate_button)
        self.status = QLabel("Starting preview…")
        top.addWidget(self.status, 1)
        self.preset_combo = QComboBox()
        self.preset_combo.currentTextChanged.connect(self._load_preset)
        top.addWidget(self.preset_combo)
        for label, callback in (
            ("Save", lambda: self._save_preset()),
            ("Save As…", lambda: self._save_as()),
            ("Delete", lambda: self._delete_preset()),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            top.addWidget(button)
        self._reload_presets(self.preset.name)

        source_row = QHBoxLayout()
        layout.addLayout(source_row)
        source_row.addWidget(QLabel("Input source"))
        self.source_combo = QComboBox()
        self.source_combo.addItem("Live Camera", "camera")
        self.source_combo.addItem("Sample Loop", "sample_loop")
        self.source_combo.currentIndexChanged.connect(self._change_source)
        source_row.addWidget(self.source_combo)
        self.samples_button = QPushButton("Choose clips…")
        self.samples_button.clicked.connect(self._choose_samples)
        source_row.addWidget(self.samples_button)
        self.record_button = QPushButton("Record 10s Sample")
        self.record_cancel = threading.Event()
        self.record_thread = None
        self.record_status = QLabel()
        layout.addWidget(self.record_status)
        self.record_finished.connect(self._record_done)
        self.record_progress.connect(self._record_progress)
        self.record_button.clicked.connect(self._record_sample)
        source_row.addWidget(self.record_button)
        source_row.addWidget(QLabel("Preview"))
        self.preview_mode_combo = QComboBox()
        self.preview_mode_combo.addItem("Effect Preview", "processed")
        self.preview_mode_combo.addItem("Raw Source", "raw")
        self.preview_mode_combo.currentIndexChanged.connect(self._on_preview_mode_changed)
        source_row.addWidget(self.preview_mode_combo)
        self.edit_crop_button = QPushButton("Edit Crop")
        self.edit_crop_button.setCheckable(True)
        self.edit_crop_button.toggled.connect(self._set_crop_editing)
        source_row.addWidget(self.edit_crop_button)
        self.reset_crop_button = QPushButton("Reset Crop")
        self.reset_crop_button.clicked.connect(self._reset_crop)
        source_row.addWidget(self.reset_crop_button)

        body = QHBoxLayout()
        layout.addLayout(body, 1)
        body.addWidget(self._preview, 3)
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(390)
        body.addWidget(self.tabs, 2)
        self._build_effects_tab()
        self._build_camera_tab()
        self._build_audio_tab()

    def _build_effects_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        self.crop_enabled = QCheckBox("Enable pre-crop")
        self.crop_enabled.toggled.connect(self._crop_toggle)
        form.addRow(self.crop_enabled)
        self.crop_text = QLabel()
        form.addRow("Crop rectangle", self.crop_text)
        self.eye_enabled = QCheckBox("Eye Contact")
        self.eye_enabled.toggled.connect(lambda value: self._update_effect(eye_contact_enabled=value))
        form.addRow(self.eye_enabled)
        self.lookaway = QCheckBox("Allow natural lookaway")
        self.lookaway.toggled.connect(lambda value: self._update_effect(eye_contact_lookaway=value))
        form.addRow(self.lookaway)
        self.eye_alpha = self._slider(0, 100, 100, lambda v: self._update_effect(eye_contact_alpha=v / 100))
        form.addRow("Eye Contact strength", self.eye_alpha)
        self.mic_gate = QCheckBox("Only while I am speaking (Mic Gate)")
        self.mic_gate.toggled.connect(lambda value: self._update_effect(eye_contact_mic_gate=value))
        form.addRow(self.mic_gate)
        self.mic_level = QLabel("Mic: —")
        form.addRow("Microphone", self.mic_level)
        self.mic_threshold = self._slider(-70, -10, -38, lambda v: self._update_effect(eye_contact_mic_threshold_db=float(v)))
        form.addRow("Mic threshold (dB)", self.mic_threshold)
        self.mic_hold = QSpinBox()
        self.mic_hold.setRange(0, 10000)
        self.mic_hold.setSuffix(" ms")
        self.mic_hold.valueChanged.connect(lambda value: self._update_effect(eye_contact_mic_hold_ms=value))
        form.addRow("Speaking hold", self.mic_hold)
        self.mic_ramp = QSpinBox()
        self.mic_ramp.setRange(0, 2000)
        self.mic_ramp.setSuffix(" ms")
        self.mic_ramp.valueChanged.connect(lambda value: self._update_effect(eye_contact_mic_ramp_ms=value))
        form.addRow("Alpha ramp", self.mic_ramp)
        self.blur_enabled = QCheckBox("Background Blur")
        self.blur_enabled.toggled.connect(lambda value: self._update_effect(blur_enabled=value))
        form.addRow(self.blur_enabled)
        self.blur_strength = self._slider(0, 100, 65, lambda v: self._update_effect(blur_strength=v / 100))
        form.addRow("Blur strength", self.blur_strength)
        self.fault_enabled = QCheckBox("Fault simulation (Kaputt)")
        self.fault_enabled.toggled.connect(lambda value: self._update_effect(fault_sim_enabled=value))
        form.addRow(self.fault_enabled)
        self.fault_mode = QComboBox()
        self.fault_mode.addItems(["freeze_glitch", "heavy_pixelation", "artifact_storm"])
        self.fault_mode.currentTextChanged.connect(lambda value: self._update_effect(fault_sim_mode=value))
        form.addRow("Fault mode", self.fault_mode)
        self.fault_intensity = self._slider(0, 100, 85, lambda v: self._update_effect(fault_sim_intensity=v / 100))
        form.addRow("Fault intensity", self.fault_intensity)
        self.tabs.addTab(tab, "Effects")

    @staticmethod
    def _slider(low: int, high: int, value: int, changed) -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        slider.valueChanged.connect(changed)
        return slider

    def _build_camera_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        self.watchdog = QCheckBox("USB Auto-Reconnect Watchdog")
        self.watchdog.toggled.connect(self._set_watchdog)
        form.addRow(self.watchdog)
        self.v4l2_controls: dict[str, QSpinBox | QComboBox] = {}
        self._v4l2_timer = QTimer(self)
        self._v4l2_timer.setSingleShot(True)
        self._v4l2_timer.timeout.connect(self._apply_v4l2)

        exposure_mode = QComboBox()
        exposure_mode.addItem("Manual (1)", 1)
        exposure_mode.addItem("Aperture Priority (3)", 3)
        exposure_mode.currentIndexChanged.connect(self._on_v4l2_widget_edited)
        self.v4l2_controls["auto_exposure"] = exposure_mode
        form.addRow("Auto exposure", exposure_mode)

        specs = {
            "exposure_time_absolute": (1, 5000, "Exposure"),
            "exposure_dynamic_framerate": (0, 1, "Dynamic framerate"),
            "focus_automatic_continuous": (0, 1, "Continuous autofocus"),
            "focus_absolute": (1, 850, "Focus"),
            "white_balance_automatic": (0, 1, "Auto white balance"),
            "white_balance_temperature": (2800, 6500, "White balance temperature"),
            "brightness": (-64, 64, "Brightness"),
            "contrast": (0, 64, "Contrast"),
            "saturation": (0, 128, "Saturation"),
            "gain": (0, 1, "Gain"),
            "sharpness": (0, 6, "Sharpness"),
            "hue": (-40, 40, "Hue"),
            "gamma": (72, 500, "Gamma"),
            "backlight_compensation": (0, 2, "Backlight compensation"),
            "power_line_frequency": (0, 2, "Power line frequency"),
        }
        for key, (low, high, label) in specs.items():
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.valueChanged.connect(self._on_v4l2_widget_edited)
            self.v4l2_controls[key] = spin
            form.addRow(label, spin)
        self.profile_30fps_button = QPushButton("Apply 30 FPS Profile")
        self.profile_30fps_button.clicked.connect(self._apply_30fps_profile)
        form.addRow(self.profile_30fps_button)
        self.tabs.addTab(tab, "Camera (V4L2)")

    def _build_audio_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        self.ee_enabled = QCheckBox("Switch EasyEffects presets")
        self.ee_enabled.toggled.connect(self._on_audio_hooks_edited)
        form.addRow(self.ee_enabled)
        self.ee_output = QComboBox()
        self.ee_output.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.ee_input = QComboBox()
        self.ee_input.currentTextChanged.connect(self._on_audio_hooks_edited)
        refresh = QPushButton("Refresh audio choices")
        refresh.clicked.connect(self._refresh_audio_choices)
        form.addRow("Output preset", self.ee_output)
        form.addRow("Input preset", self.ee_input)
        form.addRow(refresh)
        self.devices_enabled = QCheckBox("Switch default audio devices")
        self.devices_enabled.toggled.connect(self._on_audio_hooks_edited)
        form.addRow(self.devices_enabled)
        self.audio_sink = QComboBox()
        self.audio_sink.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.audio_source = QComboBox()
        self.audio_source.currentTextChanged.connect(self._on_audio_hooks_edited)
        form.addRow("Output device", self.audio_sink)
        form.addRow("Input device", self.audio_source)
        self.tabs.addTab(tab, "Audio && Device Hooks")

    def _refresh_audio_choices(self) -> None:
        output, input_ = list_easyeffects_presets()
        sinks, sources = list_pipewire_devices()
        hooks = self.preset.audio_hooks
        self._fill_combo(self.ee_output, output, hooks.easyeffects_output_preset, allow_empty=True)
        self._fill_combo(self.ee_input, input_, hooks.easyeffects_input_preset, allow_empty=True)
        self._fill_combo(self.audio_sink, [f"{n.node_id}: {n.name}" for n in sinks], hooks.default_audio_sink, allow_empty=True)
        self._fill_combo(self.audio_source, [f"{n.node_id}: {n.name}" for n in sources], hooks.default_audio_source, allow_empty=True)

    @staticmethod
    def _fill_combo(combo: QComboBox, values: list[str], current: str = "", allow_empty: bool = False) -> None:
        blocker = QSignalBlocker(combo)
        combo.clear()
        items = ([""] + [v for v in values if v != ""]) if allow_empty else list(values)
        combo.addItems(items)
        if current and combo.findText(current) < 0:
            combo.addItem(current)
        idx = combo.findText(current)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        del blocker

    def _reload_presets(self, selected: str = "") -> None:
        values = [preset.name for preset in self.store.list_presets()]
        self._fill_combo(self.preset_combo, values, selected)

    def _get_v4l2_control_value(self, key: str) -> int:
        widget = self.v4l2_controls[key]
        if isinstance(widget, QComboBox):
            return int(widget.currentData())
        return int(widget.value())

    def _set_v4l2_control_value(self, key: str, value: int) -> None:
        widget = self.v4l2_controls[key]
        blocker = QSignalBlocker(widget)
        if isinstance(widget, QComboBox):
            target = 1 if int(value) == 1 else 3
            idx = widget.findData(target)
            widget.setCurrentIndex(max(idx, 0))
        else:
            widget.setValue(int(value))
        del blocker

    def _collect_v4l2_settings(self) -> V4L2Settings:
        return V4L2Settings(**{key: self._get_v4l2_control_value(key) for key in self.v4l2_controls}).sanitized()

    def _sync_v4l2_ui(self) -> None:
        self._v4l2_timer.stop()
        for key in self.v4l2_controls:
            self._set_v4l2_control_value(key, getattr(self.preset.v4l2, key))

    def _sync_crop_ui(self) -> None:
        crop = self.preset.crop
        blocker = QSignalBlocker(self.crop_enabled)
        self.crop_enabled.setChecked(crop.enabled)
        del blocker
        self.crop_text.setText(f"x={crop.x}, y={crop.y}, {crop.width}×{crop.height}")
        self._preview.set_crop(crop, self._editing_crop)

    def _sync_audio_ui(self, refresh_choices: bool = False) -> None:
        hooks = self.preset.audio_hooks
        for widget, value in (
            (self.ee_enabled, hooks.switch_easyeffects),
            (self.devices_enabled, hooks.switch_default_devices),
        ):
            blocker = QSignalBlocker(widget)
            widget.setChecked(value)
            del blocker
        if refresh_choices:
            self._refresh_audio_choices()
            return
        for combo, current in (
            (self.ee_output, hooks.easyeffects_output_preset),
            (self.ee_input, hooks.easyeffects_input_preset),
            (self.audio_sink, hooks.default_audio_sink),
            (self.audio_source, hooks.default_audio_source),
        ):
            existing = [combo.itemText(i) for i in range(combo.count())]
            self._fill_combo(combo, existing, current, allow_empty=True)

    def _sync_ui(self, refresh_audio: bool = False) -> None:
        preset = self.preset
        for widget, value in (
            (self.eye_enabled, preset.effects.eye_contact_enabled),
            (self.lookaway, preset.effects.eye_contact_lookaway),
            (self.mic_gate, preset.effects.eye_contact_mic_gate),
            (self.blur_enabled, preset.effects.blur_enabled),
            (self.fault_enabled, preset.effects.fault_sim_enabled),
        ):
            blocker = QSignalBlocker(widget)
            widget.setChecked(value)
            del blocker
        for widget, value in (
            (self.eye_alpha, round(preset.effects.eye_contact_alpha * 100)),
            (self.blur_strength, round(preset.effects.blur_strength * 100)),
            (self.fault_intensity, round(preset.effects.fault_sim_intensity * 100)),
            (self.mic_threshold, round(preset.effects.eye_contact_mic_threshold_db)),
            (self.mic_hold, preset.effects.eye_contact_mic_hold_ms),
            (self.mic_ramp, preset.effects.eye_contact_mic_ramp_ms),
        ):
            blocker = QSignalBlocker(widget)
            widget.setValue(value)
            del blocker
        self._fill_combo(self.fault_mode, ["freeze_glitch", "heavy_pixelation", "artifact_storm"], preset.effects.fault_sim_mode)
        blocker = QSignalBlocker(self.watchdog)
        self.watchdog.setChecked(preset.usb_auto_reconnect)
        del blocker
        self._sync_crop_ui()
        self._sync_audio_ui(refresh_choices=refresh_audio)
        self._sync_v4l2_ui()

    def _load_preset(self, name: str) -> None:
        if not name:
            return
        try:
            self.preset = self.store.load(name)
            self._sync_ui(refresh_audio=False)
            self.controller.apply_preset(self.preset)
        except (OSError, ValueError, TypeError) as exc:
            log.warning("Could not load preset %s: %s", name, exc)

    def _update_effect(self, **changes) -> None:
        from dataclasses import replace
        self.preset.effects = replace(self.preset.effects, **changes).sanitized()
        self.controller.update_effects(self.preset.effects)
        if "eye_contact_mic_gate" in changes:
            self.controller.apply_preset(self.preset, run_audio_hooks=False)

    def _crop_toggle(self, enabled: bool) -> None:
        self.preset.crop.enabled = enabled
        self.controller.update_crop(self.preset.crop)
        self._sync_crop_ui()

    def set_preview_mode(self, mode: str) -> None:
        if mode not in {"processed", "raw"}:
            raise ValueError(f"Unsupported preview mode: {mode}")
        self._preview_mode = mode
        if not self._editing_crop:
            blocker = QSignalBlocker(self.preview_mode_combo)
            self.preview_mode_combo.setCurrentIndex(max(self.preview_mode_combo.findData(mode), 0))
            del blocker
            self._consume_latest_frame()

    def _on_preview_mode_changed(self, _index: int = 0) -> None:
        mode = self.preview_mode_combo.currentData()
        if mode in {"processed", "raw"}:
            self._preview_mode = mode
            self._consume_latest_frame()

    def _on_crop_changed(self, crop: CropRect) -> None:
        self.preset.crop = crop
        self.controller.update_crop(crop)
        self._sync_crop_ui()
        self.crop_changed.emit(crop)

    def _set_crop_editing(self, enabled: bool) -> None:
        self._editing_crop = enabled
        blocker = QSignalBlocker(self.preview_mode_combo)
        shown_mode = "raw" if enabled else self._preview_mode
        self.preview_mode_combo.setCurrentIndex(max(self.preview_mode_combo.findData(shown_mode), 0))
        del blocker
        self.preview_mode_combo.setEnabled(not enabled)
        self._preview.set_crop(self.preset.crop, enabled)
        if enabled:
            self._preview.setFocus()
        self._consume_latest_frame()

    def _reset_crop(self) -> None:
        w, h = self.config.width, self.config.height
        with self._frame_lock:
            if self._latest_raw_frame is not None:
                h, w = self._latest_raw_frame.shape[:2]
        self.preset.crop = CropRect(enabled=False, x=0, y=0, width=w, height=h)
        self.controller.update_crop(self.preset.crop)
        self._sync_crop_ui()

    def _on_v4l2_widget_edited(self, *_args: object) -> None:
        self.preset.v4l2 = self._collect_v4l2_settings()
        self._v4l2_timer.start(80)

    def _apply_v4l2(self) -> None:
        self.preset.v4l2 = self._collect_v4l2_settings()
        self.controller.update_v4l2(self.preset.v4l2)

    def _apply_30fps_profile(self) -> None:
        from dataclasses import replace
        self._v4l2_timer.stop()
        self.preset.v4l2 = replace(
            self.preset.v4l2,
            auto_exposure=1,
            exposure_time_absolute=175,
            exposure_dynamic_framerate=0,
        ).sanitized()
        self.controller._v4l2_settings = self.preset.v4l2
        self.controller.v4l2_controller.apply_30fps_profile()
        self._sync_v4l2_ui()

    def _on_audio_hooks_edited(self, *_args: object) -> None:
        self.preset.audio_hooks = self._collect_audio_hooks()

    def _set_watchdog(self, enabled: bool) -> None:
        from dataclasses import replace

        self.preset.usb_auto_reconnect = enabled
        if not enabled and self.config.usb_watchdog_enabled:
            self.config = replace(self.config, usb_watchdog_enabled=False)
            self.controller.config = self.config
        self.controller.set_usb_watchdog(enabled, reason="ui_checkbox")

    def _library(self) -> tuple[Path, ...]:
        return tuple(sorted(path for path in self.config.paths.samples_dir.iterdir()
                            if path.is_file() and path.suffix.lower() in {".mp4", ".avi", ".mkv", ".mov", ".webm"}
                            and not path.name.startswith(".")))

    def _choose_samples(self) -> None:
        paths = self._library()
        if not paths:
            self.record_status.setText("Sample folder is empty. Record a sample first.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Choose sample clips")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Play selected clips in the order shown"))
        clips = QListWidget()
        clips.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        clips.addItems([path.name for path in paths])
        for index, path in enumerate(paths):
            clips.item(index).setSelected(path in self._sample_paths)
        layout.addWidget(clips)
        select_all = QPushButton("Select all")
        select_all.clicked.connect(clips.selectAll)
        layout.addWidget(select_all)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setEnabled(bool(clips.selectedItems()))
        clips.itemSelectionChanged.connect(lambda: ok.setEnabled(bool(clips.selectedItems())))
        layout.addWidget(buttons)
        if dialog.exec():
            self._sample_paths = tuple(path for i, path in enumerate(paths) if clips.item(i).isSelected())
            if self.source_combo.currentData() == "sample_loop":
                self._change_source()
            else:
                self.source_combo.setCurrentIndex(self.source_combo.findData("sample_loop"))

    def _change_source(self, _index: int = 0) -> None:
        mode = self.source_combo.currentData()
        if mode == "sample_loop":
            available = self._library()
            selected = tuple(p for p in self._sample_paths if p in available)
            if not available:
                self.record_status.setText("Sample folder is empty. Record a sample first.")
                self.source_combo.setCurrentIndex(self.source_combo.findData("camera"))
                return
            legacy = self.config.paths.samples_dir / "sample.mp4"
            self._sample_paths = selected or (legacy if legacy in available else available[0],)
            self.controller.set_source(mode, self._sample_paths)
        else:
            self.controller.set_source(mode)

    def _record_sample(self) -> None:
        if not self.record_button.isEnabled():
            return
        self.record_cancel.clear()
        self.record_button.setEnabled(False)
        self.samples_button.setEnabled(False)
        self.source_combo.setEnabled(False)
        self._record_progress(0)

        def work() -> None:
            try:
                path = self.controller.record_sample(10.0, progress=self.record_progress.emit, cancel=self.record_cancel)
                self.record_finished.emit(f"Saved: {path}")
            except Exception as exc:  # noqa: BLE001
                self.record_finished.emit(f"Recording failed: {exc}")
        self.record_thread = threading.Thread(target=work, name="ff-sample-recorder", daemon=True)
        self.record_thread.start()

    def _record_progress(self, percent: int) -> None:
        self.record_status.setText(f"Recording… {percent}%")

    def _record_done(self, message: str) -> None:
        self.record_status.setText(message)
        self.record_button.setEnabled(True)
        self.samples_button.setEnabled(True)
        self.source_combo.setEnabled(True)

    def _toggle_active(self, active: bool) -> None:
        try:
            if active:
                mode = self.source_combo.currentData()
                sample_arg = (
                    self._sample_paths
                    if mode == "sample_loop" and self._sample_paths and not self.controller.is_running
                    else None
                )
                self.controller.activate(source_mode=mode, sample_path=sample_arg)
            else:
                self.controller.deactivate(stop_preview=False)
            self._refresh_status()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Frame Forge", str(exc))

    def _collect_audio_hooks(self):
        from frame_forge.presets import AudioHookSettings
        return AudioHookSettings(
            switch_easyeffects=self.ee_enabled.isChecked(),
            easyeffects_output_preset=self.ee_output.currentText(), easyeffects_input_preset=self.ee_input.currentText(),
            switch_default_devices=self.devices_enabled.isChecked(),
            default_audio_sink=self.audio_sink.currentText(), default_audio_source=self.audio_source.currentText(),
        )

    def _save_preset(self) -> Path:
        if self._v4l2_timer.isActive():
            self._v4l2_timer.stop()
            self._apply_v4l2()
        self.preset.audio_hooks = self._collect_audio_hooks()
        self.preset.usb_auto_reconnect = self.watchdog.isChecked()
        self.preset.v4l2 = self._collect_v4l2_settings()
        self.preset = self.preset.sanitized()
        saved = self.store.save(self.preset)
        self._reload_presets(self.preset.name)
        return saved

    def _save_as(self, new_name: str | None = None) -> bool:
        from dataclasses import replace

        from PySide6.QtWidgets import QInputDialog

        if new_name is None:
            name, ok = QInputDialog.getText(self, "Save Preset As", "Preset name", text=self.preset.name)
            if not ok or not name.strip():
                return False
            chosen = name.strip()
        else:
            chosen = new_name.strip()
            if not chosen:
                return False
        self.preset = replace(self.preset, name=chosen).sanitized()
        self._save_preset()
        return True

    def _delete_preset(self) -> None:
        deleted_name = self.preset.name
        path = self.store.path_for(deleted_name)
        if path.is_file():
            path.unlink()
            log.info("Deleted preset '%s' (%s)", deleted_name, path)
        remaining = self.store.list_presets()
        self.preset = remaining[0] if remaining else Preset()
        if not remaining:
            self.store.save(self.preset)
        self._reload_presets(self.preset.name)
        self._sync_ui(refresh_audio=False)
        self.controller.apply_preset(self.preset)

    def _refresh_status(self) -> None:
        metrics = self.controller.get_metrics()
        caps = self.controller.capabilities
        self.status.setText(
            f"{metrics.capture_fps:.1f} FPS · GPU {metrics.process_ms:.1f} ms · Eye SDK {'ready' if caps.eye_contact_available else 'off'} · "
            f"Blur GPU {'ready' if caps.blur_available else 'off'} · VCam {'ACTIVE' if metrics.active else 'inactive'}"
        )
        self.activate_button.setText("Deactivate" if metrics.active else "Activate")
        self.mic_level.setText(f"{metrics.mic_level_db:.1f} dB · {'SPEAKING' if metrics.mic_speaking else 'quiet'}")

    def closeEvent(self, event) -> None:
        self._timer.stop()
        self._v4l2_timer.stop()
        self.record_cancel.set()
        if self.record_thread:
            self.record_thread.join()
        self.controller.shutdown()
        event.accept()


def run_gui(
    config: RuntimeConfig,
    preset_store: PresetStore,
    initial_preset: Preset,
    auto_activate: bool = False,
    initial_source: str = "camera",
    initial_sample_path: Path | None = None,
) -> int:
    import signal

    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        config,
        preset_store,
        initial_preset,
        auto_activate=auto_activate,
        initial_source=initial_source,
        initial_sample_path=initial_sample_path,
    )

    def _request_close(_signum: int, _frame: object) -> None:
        window.close()
        app.quit()

    signal.signal(signal.SIGINT, _request_close)
    signal.signal(signal.SIGTERM, _request_close)
    window.show()
    return app.exec()
