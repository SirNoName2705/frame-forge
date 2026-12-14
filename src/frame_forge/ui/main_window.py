"""Compact native Qt desktop control surface for the video pipeline."""

from __future__ import annotations

import os
import re
import sys
import threading
from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np
from PySide6.QtCore import (
    QLibraryInfo,
    QLocale,
    QSignalBlocker,
    QSize,
    Qt,
    QTimer,
    QTranslator,
    Signal,
)
from PySide6.QtGui import QGuiApplication, QIcon, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStyle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frame_forge.app_settings import (
    DEFAULT_WINDOW_SIZE,
    MIN_WINDOW_SIZE,
    AppSettings,
    AppSettingsStore,
)
from frame_forge.config import MAX_SAFE_FOCUS_ABSOLUTE, RuntimeConfig
from frame_forge.devices.audio_hooks import (
    apply_audio_hooks,
    clean_easyeffects_preset_name,
    clean_pipewire_device_label,
    list_easyeffects_presets,
    list_pipewire_devices,
    resolve_easyeffects_cmd,
)
from frame_forge.devices.camera_controls import CameraControl
from frame_forge.devices.v4l2 import VirtualCameraUnavailableError, list_capture_cameras
from frame_forge.effects.base import EffectCapabilities
from frame_forge.integrations.polyhaven import (
    SUPPORTED_HDRI_RESOLUTIONS,
    PolyHavenError,
    download_hdri,
    fetch_hdri_offer,
    is_offer_installed,
)
from frame_forge.logger import get_logger
from frame_forge.ngc_credentials import (
    get_session_ngc_key,
    has_persisted_ngc_key,
    resolve_dotenv_path,
    resolve_ngc_keys,
    save_persisted_ngc_key,
    set_session_ngc_key,
)
from frame_forge.pipeline import PipelineController
from frame_forge.pipeline.controller import compose_comparison
from frame_forge.presets import (
    BLUR_MODE_CHOICES,
    DEFAULT_RELIGHT_HDR,
    RELIGHT_HDR_CHOICES,
    AudioHookSettings,
    CropRect,
    Preset,
    PresetStore,
    V4L2Settings,
    list_available_relight_hdrs,
)
from frame_forge.ui.i18n import SUPPORTED_LANGUAGES, UiText, current_language, set_language, tr
from frame_forge.ui.models_setup import ModelsSetup
from frame_forge.ui.preview_widget import PreviewWidget
from frame_forge.ui.restart_dialog import prompt_restart
from frame_forge.ui.theme import apply_theme
from frame_forge.ui.vsr import VsrTab

log = get_logger("ui.main_window")

INSTALL_COMMAND = "curl -fsSL https://raw.githubusercontent.com/SirNoName2705/frame-forge/main/install.sh | bash"


class MainWindow(QMainWindow):
    frame_ready = Signal()
    record_progress = Signal(int)
    record_finished = Signal(str)
    crop_changed = Signal(object)
    ngc_key_changed = Signal()

    def __init__(
        self,
        config: RuntimeConfig,
        preset_store: PresetStore,
        initial_preset: Preset,
        auto_activate: bool = False,
        controller: PipelineController | None = None,
        initial_source: str = "camera",
        initial_sample_path: Path | None = None,
        theme: str | None = None,
        app_settings: AppSettings | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Frame Forge")
        icon_path = Path(__file__).resolve().parents[1] / "assets" / "frame-forge.png"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.config = config
        self.settings_store = AppSettingsStore(config.paths.config_dir / "app.yaml")
        self._settings = app_settings or self.settings_store.load()
        self._theme = theme or self._settings.theme
        self.restart_requested = False
        self._changed_cli_settings: set[str] = set()
        self._reset_window_geometry: QSize | None = None
        self.store = preset_store
        self.preset = initial_preset.sanitized()
        self.controller = controller or PipelineController(config=config, initial_preset=self.preset)
        self._sample_paths: tuple[Path, ...] = ()
        self._editing_crop = False
        self._holding_before = False
        self._preview_mode = "processed"
        self._frame_lock = threading.Lock()
        self._latest_raw_frame: np.ndarray | None = None
        self._latest_processed_frame: np.ndarray | None = None
        self._frame_dispatch_pending = False

        self._preview = PreviewWidget()
        self._preview.setParent(self)
        self.frame_ready.connect(self._consume_latest_frame, Qt.ConnectionType.QueuedConnection)
        self._preview.crop_changed.connect(self._on_crop_changed)
        self._preview.split_ratio_changed.connect(self._comparison_changed)
        self.controller.register_preview_callback(self._on_raw_preview_frame, raw=True)
        self.controller.register_preview_callback(self._on_processed_preview_frame, raw=False)
        self._last_capabilities = None
        self._build_ui()
        self._sync_ui(refresh_audio=True)
        self._restore_window_size()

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
                self.record_status.setText(tr("Sample folder is empty. Record a sample first."))

        self.controller._source_mode = start_mode
        if start_mode == "sample_loop":
            self.controller.v4l2_controller.inspect()
            self._refresh_camera_fields()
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
        if self._editing_crop:
            return "raw"
        if self._holding_before:
            return "before_hold"
        return self._preview_mode

    def _needs_raw_dispatch(self) -> bool:
        return self._editing_crop or self._holding_before or self._preview_mode in {"raw", "split"}

    def _needs_processed_dispatch(self) -> bool:
        return not self._editing_crop and not self._holding_before and self._preview_mode in {"processed", "split"}

    def _on_raw_preview_frame(self, frame: np.ndarray) -> None:
        emit = False
        snap = frame.copy()
        with self._frame_lock:
            self._latest_raw_frame = snap
            if self._needs_raw_dispatch() and not self._frame_dispatch_pending:
                self._frame_dispatch_pending = True
                emit = True
        if emit:
            self.frame_ready.emit()

    def _on_processed_preview_frame(self, frame: np.ndarray) -> None:
        emit = False
        snap = frame.copy()
        with self._frame_lock:
            self._latest_processed_frame = snap
            if self._needs_processed_dispatch() and not self._frame_dispatch_pending:
                self._frame_dispatch_pending = True
                emit = True
        if emit:
            self.frame_ready.emit()

    def _comparison_changed(self) -> None:
        mode = self.effective_preview_mode if self.send_comparison_to_vcam.isChecked() else "processed"
        self.controller.set_vcam_comparison(mode, self._preview.split_ratio)
        self._consume_latest_frame()

    def _consume_latest_frame(self) -> None:
        with self._frame_lock:
            self._frame_dispatch_pending = False
            raw = self._latest_raw_frame
            proc = self._latest_processed_frame

        def display(frame: np.ndarray) -> np.ndarray:
            if self.mirror_preview.isChecked() and not self._editing_crop:
                return np.ascontiguousarray(frame[:, ::-1])
            return frame

        mode = self.effective_preview_mode
        if mode == "raw":
            self._preview.set_split_mode(False)
            if raw is not None:
                self._preview.set_frame(display(raw))
            return

        if mode in {"before_hold", "split"}:
            badge = tr("BEFORE (RAW)") if mode == "before_hold" else ""
            self._preview.set_split_mode(mode == "split", badge_text=badge)
            if proc is not None:
                before, after = self.controller.frame_buffer.comparison_pair()
                frame = compose_comparison(display(before), display(after), mode, self._preview.split_ratio)
                self._preview.set_frame(frame)
            return

        self._preview.set_split_mode(False)
        if proc is not None:
            self._preview.set_frame(display(proc))

    @staticmethod
    def _wrap_scroll(content: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        return scroll

    def _restore_window_size(self) -> None:
        self.resize(
            min(self._settings.window_width, self.maximumWidth()),
            min(self._settings.window_height, self.maximumHeight()),
        )

    def _fit_window_to_screen(self, size: QSize) -> None:
        screen = self.screen()
        if screen is not None:
            frame_size = self.frameGeometry().size() - self.size()
            available_size = screen.availableGeometry().size() - frame_size
            size = size.boundedTo(available_size)
        self.resize(size)

    def showEvent(self, event: QShowEvent) -> None:
        if not event.spontaneous():
            self._fit_window_to_screen(self.size())
        super().showEvent(event)

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        body.addLayout(self._build_preview_pane(), 1)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("forgeNavigation")
        self.tabs.setIconSize(QSize(16, 16))
        self.tabs.setFixedWidth(430)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.tabBar().setExpanding(True)
        body.addWidget(self.tabs)
        effects = QWidget()
        effect_layout = QVBoxLayout(effects)
        effect_layout.setContentsMargins(0, 0, 0, 0)
        effect_layout.addWidget(self._build_effects_tab())
        effect_layout.addWidget(self._build_lighting_tab())
        self.vsr_tab = VsrTab(self.config.width, self.config.height)
        self.vsr_tab.changed.connect(lambda changes: self._update_effect(**changes))
        effect_layout.addWidget(self.vsr_tab)
        effect_layout.addStretch(1)
        self._add_navigation_tab(
            self._wrap_scroll(effects), tr("Effects"), "applications-graphics",
            QStyle.StandardPixmap.SP_FileDialogDetailedView,
        )
        self._build_camera_tab()
        self._build_audio_tab()
        self.models_setup = ModelsSetup(self.config)
        self.models_setup.cpu_model_verified.connect(self._reload_background_fallback)
        self.models_setup.restart_requested.connect(self.request_restart)
        self.models_setup.open_settings_requested.connect(self.open_ngc_key_settings)
        self.models_setup.hdri_installed.connect(self._on_models_hdri_installed)
        self.ngc_key_changed.connect(self.models_setup.refresh_ngc_key_status)
        self._models_setup_tab = self._wrap_scroll(self.models_setup)
        self._add_navigation_tab(
            self._models_setup_tab, tr("Setup"), "system-software-install", QStyle.StandardPixmap.SP_DialogOpenButton
        )
        self._build_settings_tab()
        layout.addWidget(self._build_master_bar())
        self.setCentralWidget(root)
        self._update_capabilities()

    def _build_preview_pane(self) -> QVBoxLayout:
        preview_pane = QVBoxLayout()
        preview_pane.addWidget(self._preview)
        preview_controls = QFormLayout()
        preview_controls.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        preview_pane.addLayout(preview_controls)
        source_controls = QWidget()
        source_row = QHBoxLayout(source_controls)
        source_row.setContentsMargins(0, 0, 0, 0)
        self.source_combo = QComboBox()
        source_label = QLabel(tr("Input:"))
        source_label.setBuddy(self.source_combo)
        source_row.addWidget(source_label)
        self.source_combo.addItem(tr("Live Camera"), "camera")
        self.source_combo.addItem(tr("Sample Loop"), "sample_loop")
        self.source_combo.currentIndexChanged.connect(self._change_source)
        source_row.addWidget(self.source_combo)
        self.samples_button = QPushButton(tr("Choose clip…"))
        self.samples_button.clicked.connect(self._choose_samples)
        source_row.addWidget(self.samples_button)
        self.record_button = QPushButton(tr("Record sample"))
        self.record_duration_combo = QComboBox()
        self.record_duration_combo.setAccessibleName(tr("Sample recording duration"))
        for seconds in (5, 10, 20, 30, 60):
            self.record_duration_combo.addItem(tr("{seconds}s").format(seconds=seconds), seconds)
        self.record_duration_combo.setCurrentIndex(self.record_duration_combo.findData(10))
        source_row.addWidget(self.record_duration_combo)
        self.record_cancel = threading.Event()
        self.record_thread = None
        self.record_status = QLabel()
        self.record_status.setWordWrap(True)
        self.record_finished.connect(self._record_done)
        self.record_progress.connect(self._record_progress)
        self.record_button.clicked.connect(self._record_sample)
        source_row.addWidget(self.record_button)
        source_row.addStretch(1)

        self.preview_mode_combo = QComboBox(self._preview)
        self.preview_mode_combo.setAccessibleName(tr("Preview mode"))
        self.preview_mode_combo.setObjectName("forgePreviewMode")
        self.preview_mode_combo.addItem(tr("Effect Preview"), "processed")
        self.preview_mode_combo.addItem(tr("Split Compare"), "split")
        self.preview_mode_combo.addItem(tr("Raw Input"), "raw")
        self.preview_mode_combo.currentIndexChanged.connect(self._on_preview_mode_changed)
        self._preview.set_overlay(self.preview_mode_combo)

        tools_row = QHBoxLayout()
        preview_controls.addRow(source_controls, tools_row)
        self.edit_crop_button = QPushButton(tr("Edit crop"))
        self.edit_crop_button.setCheckable(True)
        self.edit_crop_button.toggled.connect(self._set_crop_editing)
        tools_row.addWidget(self.edit_crop_button)
        self.mirror_preview = QPushButton(tr("⇄ Mirror"))
        self.mirror_preview.setCheckable(True)
        self.mirror_preview.setToolTip(tr("Mirror the preview only. Crop editing uses source coordinates."))
        self.mirror_preview.toggled.connect(self._consume_latest_frame)
        tools_row.addWidget(self.mirror_preview)
        self.before_hold_button = QPushButton(tr("Hold: Before"))
        self.before_hold_button.setToolTip(tr("Press and hold to compare raw (Before) vs processed (After)"))
        self.before_hold_button.pressed.connect(lambda: self._set_before_hold(True))
        self.before_hold_button.released.connect(lambda: self._set_before_hold(False))
        tools_row.addWidget(self.before_hold_button)
        self.crop_text = QLabel()
        self.crop_text.setAccessibleName(tr("Crop rectangle"))
        tools_row.addWidget(self.crop_text)
        tools_row.addStretch(1)

        self.crop_tools = QWidget()
        crop_row = QHBoxLayout(self.crop_tools)
        crop_row.setContentsMargins(0, 0, 0, 0)
        self.crop_enabled = QCheckBox(tr("Enable pre-crop"))
        self.crop_enabled.toggled.connect(self._crop_toggle)
        crop_row.addWidget(self.crop_enabled)
        self.crop_lock = QCheckBox(tr("Lock 16:9 aspect ratio"))
        self.crop_lock.toggled.connect(self._set_crop_lock)
        crop_row.addWidget(self.crop_lock)
        self.reset_crop_button = QPushButton(tr("Reset Crop"))
        self.reset_crop_button.clicked.connect(self._reset_crop)
        crop_row.addWidget(self.reset_crop_button)
        crop_row.addStretch(1)
        self.crop_tools.hide()
        preview_pane.addWidget(self.crop_tools)
        preview_pane.addWidget(self.record_status)
        preview_pane.addStretch(1)
        return preview_pane

    def _add_navigation_tab(
        self, page: QWidget, label: UiText, icon_name: str, fallback: QStyle.StandardPixmap
    ) -> None:
        icon = QIcon.fromTheme(icon_name)
        if icon.isNull():
            icon = self.style().standardIcon(fallback)
        index = self.tabs.addTab(page, icon, label)
        self.tabs.setTabToolTip(index, label)

    def _build_master_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("forgeMasterBar")
        row = QHBoxLayout(bar)
        icon = QLabel()
        icon.setPixmap(self.windowIcon().pixmap(24, 24))
        row.addWidget(icon)
        brand = QLabel("FrameForge")
        brand.setObjectName("forgeBrand")
        row.addWidget(brand)
        self.status = QLabel(tr("Starting preview…"))
        row.addWidget(self.status)
        row.addStretch(1)

        self.preset_combo = QComboBox()
        preset_label = QLabel(tr("Preset:"))
        preset_label.setBuddy(self.preset_combo)
        row.addWidget(preset_label)
        self.preset_combo.setMinimumContentsLength(12)
        self.preset_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset_combo.currentTextChanged.connect(self._load_preset)
        row.addWidget(self.preset_combo)
        save = QPushButton(tr("Save"))
        save.clicked.connect(lambda: self._save_preset())
        row.addWidget(save)
        more = QPushButton(tr("More"))
        menu = QMenu(more)
        menu.addAction(tr("Save As…"), lambda: self._save_as())
        menu.addAction(tr("Delete"), lambda: self._delete_preset())
        more.setMenu(menu)
        row.addWidget(more)
        self._reload_presets(self.preset.name)
        row.addStretch(1)

        self.activate_button = QPushButton(tr("Activate Virtual Camera"))
        self.activate_button.setObjectName("forgeActivateCamera")
        self.activate_button.setCheckable(True)
        self.activate_button.setMinimumHeight(44)
        self.activate_button.clicked.connect(lambda: self._toggle_active(not self.controller.is_active))
        row.addWidget(self.activate_button)
        return bar

    def _build_settings_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        appearance = QGroupBox(tr("Appearance && Language"))
        form = QFormLayout(appearance)
        self.language_combo = QComboBox()
        self.language_combo.setToolTip(tr("Language (after restart)"))
        for code, name in SUPPORTED_LANGUAGES.items():
            self.language_combo.addItem(name, code)
        self.language_combo.setCurrentIndex(self.language_combo.findData(current_language()))
        self.language_combo.currentIndexChanged.connect(self._change_language)
        form.addRow(tr("Language"), self.language_combo)
        self.theme_combo = QComboBox()
        for label, mode in (
            (tr("Forge"), "forge"),
            (tr("System default"), "auto"),
            (tr("Light"), "light"),
            (tr("Dark"), "dark"),
        ):
            self.theme_combo.addItem(label, mode)
        self.theme_combo.setCurrentIndex(self.theme_combo.findData(self._theme))
        self.theme_combo.currentIndexChanged.connect(self._change_theme)
        form.addRow(tr("Color scheme"), self.theme_combo)
        layout.addWidget(appearance)

        self._dotenv_path = resolve_dotenv_path(self.config.paths)
        self.ngc_key_group = QGroupBox(tr("NVIDIA NGC API Key"))
        ngc_layout = QVBoxLayout(self.ngc_key_group)
        ngc_hint = QLabel(
            tr(
                "Used to download official NVIDIA Maxine SDK packages in Models & Setup. "
                "A key saved here applies immediately to this session and overrides .env."
            )
        )
        ngc_hint.setTextFormat(Qt.TextFormat.PlainText)
        ngc_hint.setWordWrap(True)
        ngc_layout.addWidget(ngc_hint)

        key_row = QHBoxLayout()
        self.ngc_key_input = QLineEdit()
        self.ngc_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.ngc_key_input.setPlaceholderText(tr("Enter NVIDIA NGC API key"))
        self.ngc_key_input.returnPressed.connect(self._save_ngc_key)
        key_row.addWidget(self.ngc_key_input, 1)
        self.ngc_key_show_button = QPushButton(tr("Show"))
        self.ngc_key_show_button.setCheckable(True)
        self.ngc_key_show_button.toggled.connect(self._toggle_ngc_key_visibility)
        key_row.addWidget(self.ngc_key_show_button)
        ngc_layout.addLayout(key_row)

        self.ngc_key_remember = QCheckBox(tr("Remember key across restarts"))
        self.ngc_key_remember.setChecked(has_persisted_ngc_key(self._dotenv_path))
        ngc_layout.addWidget(self.ngc_key_remember)

        action_row = QHBoxLayout()
        self.ngc_key_save_button = QPushButton(tr("Save Key"))
        self.ngc_key_save_button.clicked.connect(self._save_ngc_key)
        action_row.addWidget(self.ngc_key_save_button)
        self.ngc_key_clear_button = QPushButton(tr("Clear Key"))
        self.ngc_key_clear_button.clicked.connect(self._clear_ngc_key)
        action_row.addWidget(self.ngc_key_clear_button)
        action_row.addStretch(1)
        ngc_layout.addLayout(action_row)

        self.ngc_key_status = QLabel()
        self.ngc_key_status.setTextFormat(Qt.TextFormat.PlainText)
        self.ngc_key_status.setWordWrap(True)
        ngc_layout.addWidget(self.ngc_key_status)
        self._refresh_ngc_key_status()
        layout.addWidget(self.ngc_key_group)

        self.send_comparison_to_vcam = QCheckBox(
            tr("Send Before/After comparison (Split and Hold: Before) to virtual camera")
        )
        self.send_comparison_to_vcam.setChecked(self._settings.send_comparison_to_vcam)
        self.send_comparison_to_vcam.toggled.connect(self._change_comparison_setting)
        layout.addWidget(self.send_comparison_to_vcam)

        storage = QGroupBox(tr("Window && Storage"))
        storage_layout = QVBoxLayout(storage)
        note = QLabel(tr("Window size is saved automatically when closing Frame Forge."))
        note.setWordWrap(True)
        storage_layout.addWidget(note)
        reset_window = QPushButton(tr("Reset window size to default (1360 × 860)"))
        reset_window.clicked.connect(self._reset_window_size)
        storage_layout.addWidget(reset_window)
        config_path = QLabel(tr("Config file: {path}").format(path=self.settings_store.path))
        config_path.setTextFormat(Qt.TextFormat.PlainText)
        config_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        config_path.setWordWrap(True)
        storage_layout.addWidget(config_path)
        layout.addWidget(storage)
        layout.addStretch()
        self._settings_tab = self._wrap_scroll(tab)
        self._add_navigation_tab(
            self._settings_tab, tr("Settings"), "preferences-system", QStyle.StandardPixmap.SP_FileDialogContentsView
        )

    def open_ngc_key_settings(self) -> None:
        self.tabs.setCurrentWidget(self._settings_tab)
        self.ngc_key_input.setFocus()

    def _toggle_ngc_key_visibility(self, show: bool) -> None:
        self.ngc_key_input.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        self.ngc_key_show_button.setText(tr("Hide") if show else tr("Show"))

    def _refresh_ngc_key_status(self) -> None:
        session_active = get_session_ngc_key() is not None
        persisted = has_persisted_ngc_key(self._dotenv_path)
        try:
            resolved = resolve_ngc_keys(self._dotenv_path)
        except (OSError, UnicodeError):
            resolved = ()

        if session_active and persisted:
            status = tr("Active for this session (UI) · saved across restarts (.env)")
        elif session_active:
            status = tr("Active for this session (UI)")
        elif persisted and resolved:
            status = tr("Loaded from saved configuration (.env)")
        elif resolved:
            status = tr("Loaded from environment")
        else:
            status = tr("Not configured")
        self.ngc_key_status.setText(tr("Status: {status}").format(status=status))

    def _save_ngc_key(self) -> None:
        raw_key = self.ngc_key_input.text().strip()
        remember = self.ngc_key_remember.isChecked()
        session_key = get_session_ngc_key()
        persisted_before = has_persisted_ngc_key(self._dotenv_path)

        if raw_key:
            try:
                set_session_ngc_key(raw_key)
                save_persisted_ngc_key(self._dotenv_path, raw_key if remember else None)
            except (OSError, ValueError) as exc:
                self.ngc_key_status.setText(tr("Could not save NGC key: {error}").format(error=exc))
                return
            self.ngc_key_input.clear()
            if self.ngc_key_show_button.isChecked():
                self.ngc_key_show_button.setChecked(False)
            self._refresh_ngc_key_status()
            self.ngc_key_changed.emit()
            return

        if session_key is not None:
            try:
                save_persisted_ngc_key(self._dotenv_path, session_key if remember else None)
            except (OSError, ValueError) as exc:
                self.ngc_key_status.setText(tr("Could not save NGC key: {error}").format(error=exc))
                return
            self._refresh_ngc_key_status()
            self.ngc_key_changed.emit()
            return

        if not remember and persisted_before:
            try:
                save_persisted_ngc_key(self._dotenv_path, None)
            except OSError as exc:
                self.ngc_key_status.setText(tr("Could not save NGC key: {error}").format(error=exc))
                return
            self._refresh_ngc_key_status()
            self.ngc_key_changed.emit()
            return

        self.ngc_key_status.setText(tr("Enter an NGC API key first."))

    def _clear_ngc_key(self) -> None:
        set_session_ngc_key(None)
        try:
            save_persisted_ngc_key(self._dotenv_path, None)
        except OSError as exc:
            self.ngc_key_status.setText(tr("Could not clear NGC key: {error}").format(error=exc))
            return
        self.ngc_key_input.clear()
        if self.ngc_key_show_button.isChecked():
            self.ngc_key_show_button.setChecked(False)
        self.ngc_key_remember.setChecked(False)
        self._refresh_ngc_key_status()
        self.ngc_key_changed.emit()

    def _change_comparison_setting(self, enabled: bool) -> None:
        self._comparison_changed()
        self.settings_store.update(send_comparison_to_vcam=enabled)

    def _change_language(self) -> None:
        language = self.language_combo.currentData()
        self.settings_store.update(language=language)
        self._changed_cli_settings.add("--language")
        if language != current_language() and prompt_restart(
            self, tr("Language saved. Restart Frame Forge now to apply the new interface language?")
        ):
            self.request_restart()

    def _change_theme(self) -> None:
        theme = self.theme_combo.currentData()
        apply_theme(QApplication.instance(), theme)
        self.settings_store.update(theme=theme)
        self._changed_cli_settings.add("--theme")

    def _reset_window_size(self) -> None:
        if self.isMaximized() or self.isFullScreen():
            self.showNormal()
        self._fit_window_to_screen(QSize(*DEFAULT_WINDOW_SIZE))
        self._reset_window_geometry = self.normalGeometry().size()
        self.settings_store.update(window_width=DEFAULT_WINDOW_SIZE[0], window_height=DEFAULT_WINDOW_SIZE[1])

    def _build_effects_tab(self) -> QWidget:
        tab = QWidget()
        form = QFormLayout(tab)
        outer_form = form
        self.eye_group = QGroupBox(tr("Eye Contact"))
        outer_form.addRow(self.eye_group)
        form = QFormLayout(self.eye_group)
        self.eye_enabled = QCheckBox(tr("Eye Contact"))
        self.eye_enabled.toggled.connect(lambda value: self._update_effect(eye_contact_enabled=value))
        form.addRow(self.eye_enabled)
        self.lookaway = QCheckBox(tr("Allow natural lookaway"))
        self.lookaway.toggled.connect(lambda value: self._update_effect(eye_contact_lookaway=value))
        form.addRow(self.lookaway)
        self.eye_alpha = self._slider(0, 100, 100, lambda v: self._update_effect(eye_contact_alpha=v / 100))
        form.addRow(tr("Eye Contact strength"), self.eye_alpha)
        self.mic_gate = QCheckBox(tr("Only while I am speaking (Mic Gate)"))
        self.mic_gate.toggled.connect(lambda value: self._update_effect(eye_contact_mic_gate=value))
        form.addRow(self.mic_gate)

        mic_row = QHBoxLayout()
        self.mic_source_combo = QComboBox()
        self.mic_source_combo.currentIndexChanged.connect(self._on_mic_source_changed)
        mic_row.addWidget(self.mic_source_combo, 1)
        mic_refresh = QPushButton("↻")
        mic_refresh.setFixedWidth(34)
        mic_refresh.setToolTip(tr("Refresh PipeWire microphones"))
        mic_refresh.clicked.connect(self._refresh_audio_choices)
        mic_row.addWidget(mic_refresh)
        form.addRow(tr("Mic Gate device"), mic_row)

        self.mic_level = QLabel(tr("Mic: —"))
        form.addRow(tr("Microphone"), self.mic_level)
        self.mic_threshold = self._slider(
            -70, -10, -38, lambda v: self._update_effect(eye_contact_mic_threshold_db=float(v))
        )
        form.addRow(tr("Mic threshold (dB)"), self.mic_threshold)
        self.mic_hold = QSpinBox()
        self.mic_hold.setRange(0, 10000)
        self.mic_hold.setSuffix(" ms")
        self.mic_hold.valueChanged.connect(lambda value: self._update_effect(eye_contact_mic_hold_ms=value))
        form.addRow(tr("Speaking hold"), self.mic_hold)
        self.mic_ramp = QSpinBox()
        self.mic_ramp.setRange(0, 2000)
        self.mic_ramp.setSuffix(" ms")
        self.mic_ramp.valueChanged.connect(lambda value: self._update_effect(eye_contact_mic_ramp_ms=value))
        form.addRow(tr("Alpha ramp"), self.mic_ramp)

        self.blur_group = QGroupBox(tr("Background"))
        outer_form.addRow(self.blur_group)
        form = QFormLayout(self.blur_group)
        self.blur_enabled = QCheckBox(tr("Background Effect (Blur / Studio Dim)"))
        self.blur_enabled.toggled.connect(lambda value: self._update_effect(blur_enabled=value))
        form.addRow(self.blur_enabled)
        self.blur_mode_combo = QComboBox()
        for slug, label in BLUR_MODE_CHOICES:
            self.blur_mode_combo.addItem(tr(label), slug)
        self.blur_mode_combo.currentIndexChanged.connect(self._on_blur_mode_changed)
        form.addRow(tr("Background mode"), self.blur_mode_combo)
        self.blur_strength = self._slider(0, 100, 65, lambda v: self._update_effect(blur_strength=v / 100))
        form.addRow(tr("Blur strength"), self.blur_strength)
        self.studio_dim_darkness = self._slider(
            0, 85, 45, lambda v: self._update_effect(studio_dim_darkness=v / 100)
        )
        form.addRow(tr("Studio Dim darkness"), self.studio_dim_darkness)

        form = outer_form
        self.fault_enabled = QCheckBox(tr("Fault simulation (Kaputt)"))
        self.fault_enabled.toggled.connect(lambda value: self._update_effect(fault_sim_enabled=value))
        form.addRow(self.fault_enabled)
        self.fault_mode = QComboBox()
        for mode in ("freeze_glitch", "heavy_pixelation", "artifact_storm"):
            self.fault_mode.addItem(tr(mode), mode)
        self.fault_mode.currentIndexChanged.connect(
            lambda: self._update_effect(fault_sim_mode=self.fault_mode.currentData())
        )
        form.addRow(tr("Fault mode"), self.fault_mode)
        self.fault_intensity = self._slider(0, 100, 85, lambda v: self._update_effect(fault_sim_intensity=v / 100))
        form.addRow(tr("Fault intensity"), self.fault_intensity)
        return tab

    def _build_lighting_tab(self) -> QWidget:
        tab = QWidget()
        vbox = QVBoxLayout(tab)

        self.relight_group = QGroupBox(tr("NVIDIA AI Video Relighting (RTX VideoFX)"))
        r_form = QFormLayout(self.relight_group)
        self.relight_enabled = QCheckBox(tr("Enable AI Video Relighting"))
        self.relight_enabled.toggled.connect(lambda value: self._update_effect(relight_enabled=value))
        r_form.addRow(self.relight_enabled)

        self.relight_hdr_combo = QComboBox()
        self._refresh_relight_hdr_choices()
        self.relight_hdr_combo.currentIndexChanged.connect(self._on_relight_hdr_changed)
        r_form.addRow(tr("Environment HDRI"), self.relight_hdr_combo)

        ph_row = QWidget()
        ph_layout = QHBoxLayout(ph_row)
        ph_layout.setContentsMargins(0, 0, 0, 0)
        ph_layout.setSpacing(6)
        self.polyhaven_id_input = QLineEdit()
        self.polyhaven_id_input.setClearButtonEnabled(True)
        self.polyhaven_id_input.setPlaceholderText(tr("Asset ID or polyhaven.com/a/… link"))
        self.polyhaven_id_input.returnPressed.connect(self._on_fetch_polyhaven_hdri)
        ph_layout.addWidget(self.polyhaven_id_input, 1)

        self.polyhaven_res_combo = QComboBox()
        for res in SUPPORTED_HDRI_RESOLUTIONS:
            self.polyhaven_res_combo.addItem(res.upper(), res)
        ph_layout.addWidget(self.polyhaven_res_combo)

        self.polyhaven_fetch_button = QPushButton(tr("Fetch HDRI…"))
        self.polyhaven_fetch_button.clicked.connect(self._on_fetch_polyhaven_hdri)
        ph_layout.addWidget(self.polyhaven_fetch_button)
        r_form.addRow(tr("Add Poly Haven HDRI"), ph_row)

        self.polyhaven_attribution_label = QLabel(
            tr('CC0 HDRIs powered by <a href="https://polyhaven.com">Poly Haven</a>')
        )
        self.polyhaven_attribution_label.setTextFormat(Qt.TextFormat.RichText)
        self.polyhaven_attribution_label.setOpenExternalLinks(True)
        r_form.addRow("", self.polyhaven_attribution_label)

        self.relight_alpha, self.relight_alpha_label = self._slider_with_readout(
            0, 100, 65, "%", lambda v: self._update_effect(relight_alpha=v / 100)
        )
        r_form.addRow(tr("Relight mix"), self._pair_row(self.relight_alpha, self.relight_alpha_label))

        self.relight_pan, self.relight_pan_label = self._slider_with_readout(
            -180, 180, 0, "°", lambda v: self._update_effect(relight_pan_deg=int(v))
        )
        r_form.addRow(tr("Light angle (pan)"), self._pair_row(self.relight_pan, self.relight_pan_label))

        self.relight_brightness, self.relight_brightness_label = self._slider_with_readout(
            50, 200, 100, "%", lambda v: self._update_effect(relight_brightness=v / 100)
        )
        r_form.addRow(tr("Subject brightness"), self._pair_row(self.relight_brightness, self.relight_brightness_label))
        vbox.addWidget(self.relight_group)

        tune_box = QGroupBox(tr("Image Tune (Backlight, Color && Sharpness)"))
        t_form = QFormLayout(tune_box)
        self.image_tune_enabled = QCheckBox(tr("Enable Image Tune"))
        self.image_tune_enabled.toggled.connect(lambda value: self._update_effect(image_tune_enabled=value))
        t_form.addRow(self.image_tune_enabled)

        self.shadow_lift, self.shadow_lift_label = self._slider_with_readout(
            0, 100, 0, "%", lambda v: self._update_effect(shadow_lift=v / 100)
        )
        t_form.addRow(tr("Shadow / Backlight lift"), self._pair_row(self.shadow_lift, self.shadow_lift_label))

        self.color_temp, self.color_temp_label = self._slider_with_readout(
            -100, 100, 0, "", lambda v: self._update_effect(color_temp=v / 100)
        )
        t_form.addRow(tr("Color temp (Cool↔Warm)"), self._pair_row(self.color_temp, self.color_temp_label))

        self.sharpen_amount, self.sharpen_amount_label = self._slider_with_readout(
            0, 100, 0, "%", lambda v: self._update_effect(sharpen_amount=v / 100)
        )
        t_form.addRow(tr("Post-crop sharpen"), self._pair_row(self.sharpen_amount, self.sharpen_amount_label))
        vbox.addWidget(tune_box)

        self.reset_lighting_button = QPushButton(tr("Restore AI Relighting && Image Tune Defaults"))
        self.reset_lighting_button.setToolTip(
            tr(
                "Turns off AI Relighting and Image Tune in the current preset.\n"
                "AI Relighting: Daylight (Glasshouse), 65% mix, 0° angle, 100% subject brightness.\n"
                "Image Tune: 0% shadow lift, 0 color temperature, 0% sharpening.\n"
                "Camera controls, other effects, crop and audio settings are kept."
            )
        )
        self.reset_lighting_button.clicked.connect(self._reset_lighting_and_tune)
        vbox.addWidget(self.reset_lighting_button)
        return tab

    @staticmethod
    def _slider(low: int, high: int, value: int, changed) -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        slider.valueChanged.connect(changed)
        return slider

    @staticmethod
    def _slider_with_readout(low: int, high: int, value: int, suffix: str, changed) -> tuple[QSlider, QLabel]:
        label = QLabel(f"{value}{suffix}")
        label.setMinimumWidth(46)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)

        def _on_val(v: int) -> None:
            label.setText(f"{v}{suffix}")
            changed(v)

        slider.valueChanged.connect(_on_val)
        return slider, label

    @staticmethod
    def _pair_row(slider: QSlider, readout: QLabel) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider, 1)
        row.addWidget(readout)
        return box

    def _build_camera_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        cam_row = QHBoxLayout()
        self.camera_device_combo = QComboBox()
        self.camera_device_combo.currentIndexChanged.connect(self._on_camera_device_changed)
        cam_row.addWidget(self.camera_device_combo, 1)
        cam_refresh = QPushButton("↻")
        cam_refresh.setFixedWidth(34)
        cam_refresh.setToolTip(tr("Refresh physical V4L2 webcams"))
        cam_refresh.clicked.connect(self._refresh_camera_choices)
        cam_row.addWidget(cam_refresh)
        form.addRow(tr("Camera device"), cam_row)

        self.watchdog = QCheckBox(tr("USB Auto-Reconnect Watchdog"))
        self.watchdog.toggled.connect(self._set_watchdog)
        form.addRow(self.watchdog)
        self.v4l2_controls: dict[str, QSpinBox | QComboBox] = {}
        self._v4l2_timer = QTimer(self)
        self._v4l2_timer.setSingleShot(True)
        self._v4l2_timer.timeout.connect(self._apply_v4l2)

        self._control_specs: dict[str, CameraControl] | None = None
        self._camera_fields = QFormLayout()
        form.addRow(self._camera_fields)
        self._build_camera_fields(None)
        self.profile_30fps_button = QPushButton(tr("Apply 30 FPS Profile"))
        self.profile_30fps_button.clicked.connect(self._apply_30fps_profile)
        form.addRow(self.profile_30fps_button)
        self._add_navigation_tab(
            self._wrap_scroll(tab), tr("Camera"), "camera-video", QStyle.StandardPixmap.SP_ComputerIcon
        )

    def _build_camera_fields(self, specs: dict[str, CameraControl] | None) -> None:
        while self._camera_fields.rowCount():
            self._camera_fields.removeRow(0)
        self.v4l2_controls.clear()
        # With no camera attached, existing portable presets can still be edited.
        keys = V4L2Settings().control_values() if specs is None else specs
        for key in keys:
            spec = specs[key] if specs is not None else None
            label = spec.label if spec else key.replace("_", " ").capitalize()
            choices = spec.choices if spec else ()
            if spec is None and key == "auto_exposure":
                choices = ((1, tr("Manual (1)")), (3, tr("Aperture Priority (3)")))
            if choices:
                widget = QComboBox()
                for index, name in choices:
                    widget.addItem(name, index)
                widget.currentIndexChanged.connect(partial(self._on_v4l2_widget_edited, key))
            else:
                widget = QSpinBox()
                if spec:
                    widget.setRange(spec.minimum, spec.maximum)
                    widget.setSingleStep(spec.step)
                elif key == "focus_absolute":
                    widget.setRange(1, MAX_SAFE_FOCUS_ABSOLUTE)
                else:
                    widget.setRange(-2147483648, 2147483647)
                widget.valueChanged.connect(partial(self._on_v4l2_widget_edited, key))
            widget.setEnabled(spec is None or spec.writable)
            self.v4l2_controls[key] = widget
            self._camera_fields.addRow(label, widget)

    def _refresh_camera_fields(self) -> None:
        specs = self.controller.camera_control_specs
        if specs is not self._control_specs:
            self._control_specs = specs
            self._build_camera_fields(specs)
            self._show_v4l2_values()

    def _build_audio_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        self.ee_enabled = QCheckBox(tr("Switch EasyEffects presets"))
        self.ee_enabled.toggled.connect(self._on_audio_hooks_edited)
        form.addRow(self.ee_enabled)
        self.ee_output = QComboBox()
        self.ee_output.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.ee_input = QComboBox()
        self.ee_input.currentTextChanged.connect(self._on_audio_hooks_edited)
        form.addRow(tr("Output preset"), self.ee_output)
        form.addRow(tr("Input preset"), self.ee_input)
        if Path("/.dockerenv").exists() and resolve_easyeffects_cmd() is None:
            for widget in (self.ee_enabled, self.ee_output, self.ee_input):
                widget.setEnabled(False)
            form.addRow(QLabel(tr("Host EasyEffects not reachable inside container.")))

        self.devices_enabled = QCheckBox(tr("Switch default audio devices"))
        self.devices_enabled.toggled.connect(self._on_audio_hooks_edited)
        form.addRow(self.devices_enabled)
        self.audio_sink = QComboBox()
        self.audio_sink.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.audio_source = QComboBox()
        self.audio_source.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.audio_sink.setToolTip(tr("Changes the system-wide PipeWire output. Sample Loop clips are silent video."))
        form.addRow(tr("System default speaker / headset (PipeWire)"), self.audio_sink)
        form.addRow(tr("Input device"), self.audio_source)

        btn_row = QHBoxLayout()
        refresh = QPushButton(tr("Refresh audio choices"))
        refresh.clicked.connect(self._refresh_audio_choices)
        btn_row.addWidget(refresh)
        self.apply_audio_button = QPushButton(tr("Apply audio hooks now"))
        self.apply_audio_button.clicked.connect(self._apply_audio_hooks_now)
        btn_row.addWidget(self.apply_audio_button)
        form.addRow(btn_row)
        self._add_navigation_tab(
            self._wrap_scroll(tab), tr("Audio"), "audio-volume-high", QStyle.StandardPixmap.SP_MediaVolume
        )

    def _refresh_audio_choices(self) -> None:
        raw_out, raw_in = list_easyeffects_presets()
        output = [clean_easyeffects_preset_name(p) for p in raw_out if clean_easyeffects_preset_name(p)]
        input_ = [clean_easyeffects_preset_name(p) for p in raw_in if clean_easyeffects_preset_name(p)]
        sinks, sources = list_pipewire_devices()
        hooks = self.preset.audio_hooks

        sink_names = [n.name for n in sinks]
        source_names = [n.name for n in sources]
        cur_sink = clean_pipewire_device_label(hooks.default_audio_sink) if hooks.default_audio_sink else ""
        cur_source = clean_pipewire_device_label(hooks.default_audio_source) if hooks.default_audio_source else ""

        self._fill_combo(
            self.ee_output,
            output,
            clean_easyeffects_preset_name(hooks.easyeffects_output_preset),
            allow_empty=True,
        )
        self._fill_combo(
            self.ee_input,
            input_,
            clean_easyeffects_preset_name(hooks.easyeffects_input_preset),
            allow_empty=True,
        )
        self._fill_combo(
            self.audio_sink,
            sink_names,
            cur_sink if cur_sink in sink_names else "",
            allow_empty=True,
        )
        self._fill_combo(
            self.audio_source,
            source_names,
            cur_source if cur_source in source_names else "",
            allow_empty=True,
        )
        self._fill_mic_source_combo(sources, self.preset.effects.eye_contact_mic_source)

    def _fill_mic_source_combo(self, sources, selected_source: str) -> None:
        blocker = QSignalBlocker(self.mic_source_combo)
        self.mic_source_combo.clear()
        self.mic_source_combo.addItem(tr("System Default Microphone"), "")
        clean_selected = clean_pipewire_device_label(selected_source)
        matched_idx = 0
        for node in sources:
            suffix = tr(" (default)") if node.is_default else ""
            self.mic_source_combo.addItem(f"{node.name}{suffix}", node.name)
            if clean_selected and node.name.lower() == clean_selected.lower():
                matched_idx = self.mic_source_combo.count() - 1
        if clean_selected and matched_idx == 0:
            self.mic_source_combo.addItem(clean_selected, clean_selected)
            matched_idx = self.mic_source_combo.count() - 1
        self.mic_source_combo.setCurrentIndex(matched_idx)
        del blocker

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

    @staticmethod
    def _select_combo_data(combo: QComboBox, data_value: object) -> None:
        blocker = QSignalBlocker(combo)
        idx = combo.findData(data_value)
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
            idx = widget.findData(value)
            widget.setCurrentIndex(max(idx, 0))
        else:
            widget.setValue(int(value))
        del blocker

    def _show_v4l2_values(self) -> None:
        values = self.preset.v4l2.control_values()
        for key in self.v4l2_controls:
            spec = (self._control_specs or {}).get(key)
            if spec:
                value = spec.normalize(values.get(key, spec.current)) if spec.writable else spec.current
            else:
                value = values[key]
            self._set_v4l2_control_value(key, value)

    def _sync_v4l2_ui(self) -> None:
        self._v4l2_timer.stop()
        self._refresh_camera_fields()
        self._show_v4l2_values()

    def _sync_crop_ui(self) -> None:
        crop = self.preset.crop
        blocker = QSignalBlocker(self.crop_enabled)
        self.crop_enabled.setChecked(crop.enabled)
        del blocker
        with QSignalBlocker(self.crop_lock):
            self.crop_lock.setChecked(crop.lock_aspect)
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
            (self.ee_output, clean_easyeffects_preset_name(hooks.easyeffects_output_preset)),
            (self.ee_input, clean_easyeffects_preset_name(hooks.easyeffects_input_preset)),
            (self.audio_sink, clean_pipewire_device_label(hooks.default_audio_sink)),
            (self.audio_source, clean_pipewire_device_label(hooks.default_audio_source)),
        ):
            existing = [combo.itemText(i) for i in range(combo.count())]
            if combo in (self.audio_sink, self.audio_source) and current not in existing:
                current = ""
            self._fill_combo(combo, existing, current, allow_empty=True)
        # Sync Mic Gate combo selection without re-querying wpctl
        blocker = QSignalBlocker(self.mic_source_combo)
        target_mic = clean_pipewire_device_label(self.preset.effects.eye_contact_mic_source)
        idx = self.mic_source_combo.findData(target_mic)
        if idx < 0 and target_mic:
            self.mic_source_combo.addItem(target_mic, target_mic)
            idx = self.mic_source_combo.count() - 1
        self.mic_source_combo.setCurrentIndex(max(idx, 0))
        del blocker

    def _sync_ui(self, refresh_audio: bool = False) -> None:
        preset = self.preset
        fx = preset.effects
        self.vsr_tab.sync(fx)
        for widget, value in (
            (self.eye_enabled, fx.eye_contact_enabled),
            (self.lookaway, fx.eye_contact_lookaway),
            (self.mic_gate, fx.eye_contact_mic_gate),
            (self.blur_enabled, fx.blur_enabled),
            (self.relight_enabled, fx.relight_enabled),
            (self.image_tune_enabled, fx.image_tune_enabled),
            (self.fault_enabled, fx.fault_sim_enabled),
        ):
            blocker = QSignalBlocker(widget)
            widget.setChecked(value)
            del blocker
        for widget, value in (
            (self.eye_alpha, round(fx.eye_contact_alpha * 100)),
            (self.blur_strength, round(fx.blur_strength * 100)),
            (self.studio_dim_darkness, round(fx.studio_dim_darkness * 100)),
            (self.fault_intensity, round(fx.fault_sim_intensity * 100)),
            (self.mic_threshold, round(fx.eye_contact_mic_threshold_db)),
            (self.mic_hold, fx.eye_contact_mic_hold_ms),
            (self.mic_ramp, fx.eye_contact_mic_ramp_ms),
        ):
            blocker = QSignalBlocker(widget)
            widget.setValue(value)
            del blocker
        for slider, readout, value, suffix in (
            (self.relight_alpha, self.relight_alpha_label, round(fx.relight_alpha * 100), "%"),
            (self.relight_pan, self.relight_pan_label, int(fx.relight_pan_deg), "°"),
            (self.relight_brightness, self.relight_brightness_label, round(fx.relight_brightness * 100), "%"),
            (self.shadow_lift, self.shadow_lift_label, round(fx.shadow_lift * 100), "%"),
            (self.color_temp, self.color_temp_label, round(fx.color_temp * 100), ""),
            (self.sharpen_amount, self.sharpen_amount_label, round(fx.sharpen_amount * 100), "%"),
        ):
            blocker = QSignalBlocker(slider)
            slider.setValue(value)
            del blocker
            readout.setText(f"{value}{suffix}")

        self._select_combo_data(self.blur_mode_combo, fx.blur_mode)
        self._refresh_relight_hdr_choices()
        self._select_combo_data(self.relight_hdr_combo, fx.relight_hdr)
        self._select_combo_data(self.fault_mode, fx.fault_sim_mode)
        blocker = QSignalBlocker(self.watchdog)
        self.watchdog.setChecked(preset.usb_auto_reconnect)
        del blocker
        self._sync_crop_ui()
        if refresh_audio:
            self._refresh_camera_choices(inspect=False)
        self._sync_audio_ui(refresh_choices=refresh_audio)
        self._sync_v4l2_ui()

    def _refresh_relight_hdr_choices(self) -> None:
        paths = self.config.paths
        choices = list_available_relight_hdrs(paths.vfxsdk_dir / "hdr")
        choices.update(list_available_relight_hdrs(paths.hdr_dir))
        blocker = QSignalBlocker(self.relight_hdr_combo)
        current = str(self.relight_hdr_combo.currentData() or self.preset.effects.relight_hdr or DEFAULT_RELIGHT_HDR)
        self.relight_hdr_combo.clear()
        for slug, (label, _filename) in choices.items():
            display = tr(label) if slug in RELIGHT_HDR_CHOICES else label
            self.relight_hdr_combo.addItem(display, slug)
        target = current if current in choices else DEFAULT_RELIGHT_HDR
        self._select_combo_data(self.relight_hdr_combo, target)
        del blocker

    def _refresh_camera_choices(self, *, inspect: bool = True) -> None:
        blocker = QSignalBlocker(self.camera_device_combo)
        self.camera_device_combo.clear()
        self.camera_device_combo.addItem(tr("Auto-detect USB webcam"), "auto")
        current = (self.config.camera_device or "auto").strip() or "auto"
        matched_idx = 0
        for cam in list_capture_cameras(exclude_devices=(self.config.vcam_device,)):
            short_node = Path(cam.real_device).name
            self.camera_device_combo.addItem(f"{cam.name} ({short_node})", cam.path)
            if current in {cam.path, cam.real_device}:
                matched_idx = self.camera_device_combo.count() - 1
        if current.lower() != "auto" and matched_idx == 0:
            self.camera_device_combo.addItem(current, current)
            matched_idx = self.camera_device_combo.count() - 1
        self.camera_device_combo.setCurrentIndex(matched_idx)
        if inspect:
            self.controller.v4l2_controller.inspect()
            self._refresh_camera_fields()
        del blocker

    def _on_camera_device_changed(self, _index: int = 0) -> None:
        chosen = str(self.camera_device_combo.currentData() or "auto")
        if chosen == self.config.camera_device:
            return
        if self._v4l2_timer.isActive():
            self._v4l2_timer.stop()
            self._apply_v4l2()
        self.config = replace(self.config, camera_device=chosen)
        self.controller.set_camera_device(chosen)
        if self.source_combo.currentData() == "sample_loop":
            self.controller.v4l2_controller.inspect()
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
        self.preset.effects = replace(self.preset.effects, **changes).sanitized()
        self.controller.update_effects(self.preset.effects)
        if "eye_contact_mic_gate" in changes or "eye_contact_mic_source" in changes:
            self.controller.apply_preset(self.preset, run_audio_hooks=False)

    def _on_mic_source_changed(self, _index: int = 0) -> None:
        data = self.mic_source_combo.currentData()
        self._update_effect(eye_contact_mic_source=str(data or ""))

    def _on_blur_mode_changed(self, _index: int = 0) -> None:
        mode = str(self.blur_mode_combo.currentData() or "bokeh")
        self._update_effect(blur_mode=mode)

    def _on_relight_hdr_changed(self, _index: int = 0) -> None:
        slug = str(self.relight_hdr_combo.currentData() or DEFAULT_RELIGHT_HDR)
        self._update_effect(relight_hdr=slug)

    def _on_fetch_polyhaven_hdri(self) -> None:
        raw = self.polyhaven_id_input.text().strip()
        if not raw:
            QMessageBox.information(
                self,
                tr("Poly Haven HDRI"),
                tr("Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."),
            )
            return

        resolution = str(self.polyhaven_res_combo.currentData() or "1k")
        hdr_dir = self.config.paths.hdr_dir

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            offer = fetch_hdri_offer(raw, resolution=resolution)
            already_installed = is_offer_installed(offer, hdr_dir) or is_offer_installed(
                offer, self.config.paths.vfxsdk_dir / "hdr"
            )
        except PolyHavenError as exc:
            log.warning("Poly Haven HDRI lookup failed for %r (%s): %s", raw, resolution, exc)
            QMessageBox.warning(
                self,
                tr("Poly Haven HDRI"),
                tr("Could not download Poly Haven HDRI:\n{error}").format(error=str(exc)),
            )
            return
        finally:
            QApplication.restoreOverrideCursor()

        if already_installed:
            self._refresh_relight_hdr_choices()
            self._select_combo_data(self.relight_hdr_combo, offer.choice_slug)
            self._update_effect(relight_hdr=offer.choice_slug)
            self.polyhaven_id_input.clear()
            QMessageBox.information(
                self,
                tr("Poly Haven HDRI"),
                tr("This HDRI is already installed locally and has been selected: {name}").format(
                    name=offer.display_label
                ),
            )
            return

        answer = QMessageBox.question(
            self,
            tr("Poly Haven HDRI"),
            tr(
                'Download HDRI "{name}" ({resolution}) from Poly Haven (CC0)?\n\n'
                "Download size: {mib} MiB ({bytes} bytes)"
            ).format(
                name=offer.name,
                resolution=offer.resolution.upper(),
                mib=f"{offer.size_mib:.2f}",
                bytes=f"{offer.size_bytes:,}",
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            download_hdri(offer, hdr_dir)
        except PolyHavenError as exc:
            log.warning("Poly Haven HDRI download failed for %s: %s", offer.filename, exc)
            QMessageBox.warning(
                self,
                tr("Poly Haven HDRI"),
                tr("Could not download Poly Haven HDRI:\n{error}").format(error=str(exc)),
            )
            return
        finally:
            QApplication.restoreOverrideCursor()

        self._refresh_relight_hdr_choices()
        self.models_setup.refresh_hdri_status()
        self._select_combo_data(self.relight_hdr_combo, offer.choice_slug)
        self._update_effect(relight_hdr=offer.choice_slug)
        self.polyhaven_id_input.clear()

    def _on_models_hdri_installed(self, choice_slug: str) -> None:
        self._refresh_relight_hdr_choices()
        self._select_combo_data(self.relight_hdr_combo, choice_slug)
        self._update_effect(relight_hdr=choice_slug)

    def _reset_lighting_and_tune(self) -> None:
        self._update_effect(
            relight_enabled=False,
            relight_alpha=0.65,
            relight_hdr=DEFAULT_RELIGHT_HDR,
            relight_pan_deg=0,
            relight_brightness=1.0,
            image_tune_enabled=False,
            shadow_lift=0.0,
            color_temp=0.0,
            sharpen_amount=0.0,
        )
        self._sync_ui(refresh_audio=False)

    def _set_crop_lock(self, locked: bool) -> None:
        crop = replace(self.preset.crop, lock_aspect=locked)
        if locked and crop.enabled:
            w, h = self.config.width, self.config.height
            with self._frame_lock:
                if self._latest_raw_frame is not None:
                    h, w = self._latest_raw_frame.shape[:2]
            crop.x, crop.y, crop.width, crop.height = crop.clamp_to_frame(w, h)
        self._on_crop_changed(crop)
        self._consume_latest_frame()

    def _crop_toggle(self, enabled: bool) -> None:
        self.preset.crop.enabled = enabled
        self.controller.update_crop(self.preset.crop)
        self._sync_crop_ui()
        self._consume_latest_frame()

    def set_preview_mode(self, mode: str) -> None:
        if mode not in {"processed", "raw", "split"}:
            raise ValueError(f"Unsupported preview mode: {mode}")
        self._preview_mode = mode
        if not self._editing_crop:
            blocker = QSignalBlocker(self.preview_mode_combo)
            self.preview_mode_combo.setCurrentIndex(max(self.preview_mode_combo.findData(mode), 0))
            del blocker
            self._comparison_changed()

    def _on_preview_mode_changed(self, _index: int = 0) -> None:
        mode = self.preview_mode_combo.currentData()
        if mode in {"processed", "raw", "split"}:
            self._preview_mode = mode
            self._comparison_changed()

    def _set_before_hold(self, holding: bool) -> None:
        if self._holding_before == holding:
            return
        self._holding_before = holding
        self._comparison_changed()

    def _on_crop_changed(self, crop: CropRect) -> None:
        self.preset.crop = crop
        self.controller.update_crop(crop)
        self._sync_crop_ui()
        self.crop_changed.emit(crop)

    def _set_crop_editing(self, enabled: bool) -> None:
        self._editing_crop = enabled
        if enabled:
            self._holding_before = False
        self.crop_tools.setVisible(enabled)
        blocker = QSignalBlocker(self.preview_mode_combo)
        shown_mode = "raw" if enabled else self._preview_mode
        self.preview_mode_combo.setCurrentIndex(max(self.preview_mode_combo.findData(shown_mode), 0))
        del blocker
        self.mirror_preview.setEnabled(not enabled)
        self.preview_mode_combo.setEnabled(not enabled)
        self.before_hold_button.setEnabled(not enabled)
        self._preview.set_crop(self.preset.crop, enabled)
        if enabled:
            self._preview.setFocus()
        self._comparison_changed()

    def _reset_crop(self) -> None:
        w, h = self.config.width, self.config.height
        with self._frame_lock:
            if self._latest_raw_frame is not None:
                h, w = self._latest_raw_frame.shape[:2]
        self.preset.crop = replace(self.preset.crop, enabled=False, x=0, y=0, width=w, height=h)
        self.controller.update_crop(self.preset.crop)
        self._sync_crop_ui()
        self._consume_latest_frame()

    def _on_v4l2_widget_edited(self, key: str, *_args: object) -> None:
        value = self._get_v4l2_control_value(key)
        settings = self.preset.v4l2
        if key in V4L2Settings.__dataclass_fields__ and key != "extra":
            self.preset.v4l2 = replace(settings, **{key: value})
        else:
            self.preset.v4l2 = replace(settings, extra={**settings.extra, key: value})
        self._v4l2_timer.start(80)

    def _apply_v4l2(self) -> None:
        self.controller.update_v4l2(self.preset.v4l2)
        self._refresh_camera_fields()
        self._show_v4l2_values()

    def _apply_30fps_profile(self) -> None:
        self._v4l2_timer.stop()
        self.preset.v4l2 = replace(
            self.preset.v4l2,
            auto_exposure=1,
            exposure_time_absolute=175,
            exposure_dynamic_framerate=0,
        ).sanitized()
        self.controller.update_v4l2(self.preset.v4l2, force=True)
        self._sync_v4l2_ui()

    def _on_audio_hooks_edited(self, *_args: object) -> None:
        self.preset.audio_hooks = self._collect_audio_hooks()
        if self.preset.audio_hooks.switch_easyeffects or self.preset.audio_hooks.switch_default_devices:
            apply_audio_hooks(self.preset.audio_hooks)

    def _apply_audio_hooks_now(self) -> None:
        self.preset.audio_hooks = self._collect_audio_hooks()
        hooks = replace(
            self.preset.audio_hooks,
            switch_easyeffects=bool(
                self.preset.audio_hooks.easyeffects_output_preset or self.preset.audio_hooks.easyeffects_input_preset
            ),
            switch_default_devices=bool(
                self.preset.audio_hooks.default_audio_sink or self.preset.audio_hooks.default_audio_source
            ),
        )
        apply_audio_hooks(hooks)

    def _set_watchdog(self, enabled: bool) -> None:
        self.preset.usb_auto_reconnect = enabled
        if not enabled and self.config.usb_watchdog_enabled:
            self.config = replace(self.config, usb_watchdog_enabled=False)
            self.controller.config = self.config
        self.controller.set_usb_watchdog(enabled, reason="ui_checkbox")

    def _library(self) -> tuple[Path, ...]:
        return tuple(
            sorted(
                path
                for path in self.config.paths.samples_dir.iterdir()
                if path.is_file()
                and path.suffix.lower() in {".mp4", ".avi", ".mkv", ".mov", ".webm"}
                and not path.name.startswith(".")
            )
        )

    def _choose_samples(self) -> None:
        paths = self._library()
        if not paths:
            self.record_status.setText(tr("Sample folder is empty. Record a sample first."))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Choose sample clips"))
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(tr("Play selected clips in the order shown")))
        clips = QListWidget()
        clips.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        clips.addItems([path.name for path in paths])
        for index, path in enumerate(paths):
            clips.item(index).setSelected(path in self._sample_paths)
        layout.addWidget(clips)
        select_all = QPushButton(tr("Select all"))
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
                self.record_status.setText(tr("Sample folder is empty. Record a sample first."))
                self.source_combo.setCurrentIndex(self.source_combo.findData("camera"))
                return
            legacy = self.config.paths.samples_dir / "sample.mp4"
            self._sample_paths = selected or (legacy if legacy in available else available[0],)
            self.controller.set_source(mode, self._sample_paths)
            self.controller.v4l2_controller.inspect()
            self._refresh_camera_fields()
        else:
            self.controller.set_source(mode)

    def _record_sample(self) -> None:
        if not self.record_button.isEnabled():
            return
        self.record_cancel.clear()
        duration_seconds = self.record_duration_combo.currentData()
        self.record_duration_combo.setEnabled(False)
        self.record_button.setEnabled(False)
        self.samples_button.setEnabled(False)
        self.source_combo.setEnabled(False)
        self._record_progress(0)

        def work() -> None:
            try:
                path = self.controller.record_sample(
                    duration_seconds=duration_seconds, progress=self.record_progress.emit, cancel=self.record_cancel
                )
                self.record_finished.emit(tr("Saved: {path}").format(path=path))
            except Exception as exc:  # noqa: BLE001
                self.record_finished.emit(tr("Recording failed: {error}").format(error=exc))

        self.record_thread = threading.Thread(target=work, name="ff-sample-recorder", daemon=True)
        self.record_thread.start()

    def _record_progress(self, percent: int) -> None:
        self.record_status.setText(tr("Recording… {percent}%").format(percent=percent))

    def _record_done(self, message: str) -> None:
        self.record_status.setText(message)
        self.record_duration_combo.setEnabled(True)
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
        except VirtualCameraUnavailableError as exc:
            self._show_virtual_camera_setup(exc.filename)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Frame Forge", str(exc))
        finally:
            self._refresh_status()

    def _show_virtual_camera_setup(self, device: str) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Set up virtual camera"))
        layout = QVBoxLayout(dialog)
        instructions = QLabel(
            tr("Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:")
            .format(device=device)
        )
        instructions.setTextFormat(Qt.TextFormat.PlainText)
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        command = f"{INSTALL_COMMAND} -s -- --camera-only"
        if re.fullmatch(r"/dev/video(?:0|[1-9][0-9]{0,2})", device):
            command = f"{command} {device}"
        command_field = QLineEdit(command)
        command_field.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        command_field.setAlignment(Qt.AlignmentFlag.AlignLeft)
        command_field.setReadOnly(True)
        layout.addWidget(command_field)

        permissions = QLabel(tr(
            "The setup asks before installing missing packages. It requests sudo to install packages, "
            "load or configure the kernel module, or grant access to the device."
        ))
        permissions.setWordWrap(True)
        layout.addWidget(permissions)

        next_step = QLabel(tr("After setup completes, select Activate again."))
        next_step.setWordWrap(True)
        layout.addWidget(next_step)

        buttons = QDialogButtonBox()
        copy = buttons.addButton(tr("Copy command"), QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QApplication.clipboard().setText(command))
        buttons.addButton(tr("Close"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.resize(640, dialog.sizeHint().height())
        dialog.exec()

    def _collect_audio_hooks(self) -> AudioHookSettings:
        return AudioHookSettings(
            switch_easyeffects=self.ee_enabled.isChecked(),
            easyeffects_output_preset=self.ee_output.currentText(),
            easyeffects_input_preset=self.ee_input.currentText(),
            switch_default_devices=self.devices_enabled.isChecked(),
            default_audio_sink=self.audio_sink.currentText(),
            default_audio_source=self.audio_source.currentText(),
        )

    def _save_preset(self) -> Path:
        if self._v4l2_timer.isActive():
            self._v4l2_timer.stop()
            self._apply_v4l2()
        self.preset.audio_hooks = self._collect_audio_hooks()
        self.preset.usb_auto_reconnect = self.watchdog.isChecked()
        self.preset = self.preset.sanitized()
        saved = self.store.save(self.preset)
        self._reload_presets(self.preset.name)
        return saved

    def _save_as(self, new_name: str | None = None) -> bool:
        from PySide6.QtWidgets import QInputDialog

        if new_name is None:
            name, ok = QInputDialog.getText(self, tr("Save Preset As"), tr("Preset name"), text=self.preset.name)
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

    def _reload_background_fallback(self) -> None:
        self._update_capabilities(self.controller.reload_background_fallback())

    def _update_capabilities(self, caps: EffectCapabilities | None = None) -> None:
        if caps is None:
            caps = self.controller.capabilities
        if caps == self._last_capabilities:
            return
        self._last_capabilities = caps
        self.models_setup.set_capabilities(caps)
        self.vsr_tab.set_runtime_status(
            caps.vsr_available is True, caps.vsr_fallback, caps.denoise_bypassed is True
        )
        for group, available, title, requirement in (
            (self.eye_group, caps.eye_contact_available, tr("Eye Contact"), "NVIDIA AR SDK"),
            (self.blur_group, caps.blur_available, tr("Background"), tr("VideoFX, TensorRT MODNet or CPU background model")),
            (self.relight_group, caps.relighting_available, tr("NVIDIA AI Video Relighting"), tr("VideoFX relighting")),
        ):
            enabled = available is True
            group.setEnabled(enabled)
            reason = tr("Requires {requirement}. Open Models & Setup.").format(requirement=requirement)
            group.setTitle(title if enabled else tr("{title} · see Models && Setup").format(title=title))
            group.setToolTip("" if enabled else reason)

    def _refresh_status(self) -> None:
        self._refresh_camera_fields()
        self._update_capabilities()
        raw = self._latest_raw_frame
        if raw is not None and self.vsr_tab.isVisible():
            _, _, width, height = self.preset.crop.clamp_to_frame(raw.shape[1], raw.shape[0])
            self.vsr_tab.show_scale(width, height)
        metrics = self.controller.get_metrics()
        self.status.setText(
            tr("{fps:.1f} FPS · GPU {gpu:.1f} ms").format(fps=metrics.capture_fps, gpu=metrics.process_ms)
        )
        camera_hint = tr("No physical camera detected. Connect a USB camera or select Sample Loop.")
        self.status.setToolTip(camera_hint if metrics.camera_missing else "")
        self._preview.set_source_message(camera_hint if metrics.camera_missing else "")
        with QSignalBlocker(self.activate_button):
            self.activate_button.setChecked(metrics.active)
        self.activate_button.setText(
            tr("● Virtual Camera LIVE") if metrics.active else tr("Activate Virtual Camera")
        )
        self.activate_button.setToolTip(tr("Deactivate Virtual Camera") if metrics.active else "")
        self.mic_level.setText(f"{metrics.mic_level_db:.1f} dB · {tr('SPEAKING') if metrics.mic_speaking else tr('quiet')}")

    def request_restart(self) -> None:
        self.restart_requested = True
        self.close()

    def closeEvent(self, event) -> None:
        if self.models_setup.running:
            self.tabs.setCurrentWidget(self._models_setup_tab)
            self.models_setup.setup_stopped.connect(self.close, Qt.ConnectionType.SingleShotConnection)
            self.models_setup.cancel_setup()
            event.ignore()
            return
        self._timer.stop()
        self._v4l2_timer.stop()
        self.record_cancel.set()
        if self.record_thread:
            self.record_thread.join()
        self.controller.shutdown()
        size = self.normalGeometry().size()
        if size != self._reset_window_geometry:
            self.settings_store.update(
                window_width=max(size.width(), MIN_WINDOW_SIZE[0]),
                window_height=max(size.height(), MIN_WINDOW_SIZE[1]),
            )
        event.accept()


def _restart_arguments(argv: list[str], changed_settings: set[str]) -> list[str]:
    arguments = iter(argv)
    clean_argv = []
    for argument in arguments:
        if argument == "--":
            clean_argv.extend((argument, *arguments))
            break
        option, equals, _ = argument.partition("=")
        # argparse accepts unambiguous abbreviations of long options.
        if len(option) > 2 and option.startswith("--") and any(
            setting.startswith(option) for setting in changed_settings
        ):
            if not equals:
                next(arguments, None)
            continue
        clean_argv.append(argument)
    return clean_argv


def run_gui(
    config: RuntimeConfig,
    preset_store: PresetStore,
    initial_preset: Preset,
    auto_activate: bool = False,
    initial_source: str = "camera",
    initial_sample_path: Path | None = None,
    theme: str | None = None,
    language: str | None = None,
) -> int:
    import signal

    app = QApplication.instance() or QApplication([])
    settings_store = AppSettingsStore(config.paths.config_dir / "app.yaml")
    settings = settings_store.load()
    set_language(language or settings.language)
    translator = QTranslator(app)
    ui_locale = current_language()
    if ui_locale != "en":
        translations = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        qt_locale = {"zh-Hans": "zh_CN"}.get(ui_locale, ui_locale)
        if translator.load(f"qtbase_{qt_locale}", translations):
            app.installTranslator(translator)
    app.setLayoutDirection(QLocale(ui_locale).textDirection())
    apply_theme(app, theme or settings.theme)
    app.setApplicationName("frame-forge")
    app.setApplicationDisplayName("Frame Forge")
    QGuiApplication.setDesktopFileName("frame-forge")
    window = MainWindow(
        config,
        preset_store,
        initial_preset,
        auto_activate=auto_activate,
        initial_source=initial_source,
        initial_sample_path=initial_sample_path,
        theme=theme or settings.theme,
        app_settings=settings,
    )

    def _request_close(_signum: int, _frame: object) -> None:
        window.close()

    signal.signal(signal.SIGINT, _request_close)
    signal.signal(signal.SIGTERM, _request_close)
    window.show()
    exit_code = app.exec()
    if window.restart_requested:
        os.environ.pop("_FRAME_FORGE_ENV_BOOTSTRAPPED", None)
        clean_argv = _restart_arguments(sys.argv[1:], window._changed_cli_settings)
        os.execv(sys.executable, [sys.executable, "-m", "frame_forge", *clean_argv])
    return exit_code
