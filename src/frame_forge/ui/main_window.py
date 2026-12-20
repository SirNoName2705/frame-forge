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
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frame_forge.afx_demo import AfxDemoController, AfxDemoState
from frame_forge.afx_settings import AFX_SAMPLE_RATES, MIC_PROFILES
from frame_forge.afx_status import (
    AfxDenoiserState,
    detect_afx_cleanup,
    detect_afx_denoiser,
    detect_studio_voice,
)
from frame_forge.app_settings import (
    AV_SYNC_LIMIT_MS,
    AV_SYNC_STEP_MS,
    DEFAULT_WINDOW_SIZE,
    MIN_WINDOW_SIZE,
    AppSettings,
    AppSettingsStore,
)
from frame_forge.config import MAX_SAFE_FOCUS_ABSOLUTE, RuntimeConfig, is_docker_container
from frame_forge.devices.audio_hooks import (
    apply_audio_hooks,
    clean_easyeffects_preset_name,
    clean_pipewire_device_label,
    list_easyeffects_presets,
    list_pipewire_devices,
    resolve_easyeffects_cmd,
)
from frame_forge.devices.camera_controls import CameraControl
from frame_forge.devices.live_microphone import LiveMicrophone
from frame_forge.devices.sample_microphone import list_sample_microphones
from frame_forge.devices.v4l2 import VirtualCameraUnavailableError, list_capture_cameras
from frame_forge.devices.virtual_microphone import VirtualMicrophone
from frame_forge.effects.base import EffectCapabilities
from frame_forge.logger import get_logger
from frame_forge.models_catalog import FEATURE_PACKAGES, is_feature_installed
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
from frame_forge.pipeline.sources import default_sample_path
from frame_forge.presets import (
    AudioHookSettings,
    CropRect,
    Preset,
    PresetStore,
    V4L2Settings,
)
from frame_forge.sample_timing import SampleAudioLink
from frame_forge.ui.cards import (
    EFFECT_CARD_ORDER,
    BackgroundStudioCard,
    DenoiseCard,
    EyeContactCard,
    FrameGenerationCard,
    ImageTuneCard,
    KaputtCard,
    LensDeblurCard,
    PreCropCard,
    RelightingCard,
    SuperResolutionCard,
)
from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.i18n import SUPPORTED_LANGUAGES, UiText, current_language, set_language, tr
from frame_forge.ui.models_setup import ModelsSetup
from frame_forge.ui.preview_widget import PreviewWidget
from frame_forge.ui.restart_dialog import prompt_restart
from frame_forge.ui.theme import apply_theme
from frame_forge.ui.widgets import ForgeCard, ForgeSliderRow, apply_feature_availability

log = get_logger("ui.main_window")

_WEBCAM_DENOISE = next(feature for feature in FEATURE_PACKAGES if feature.id == "vfx_denoising")

INSTALL_COMMAND = "curl -fsSL https://raw.githubusercontent.com/SirNoName2705/frame-forge/main/install.sh | bash"


class _SidebarTabs(QTabWidget):
    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        hint.setWidth(440)
        return hint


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
        self._close_pending = False
        self._changed_cli_settings: set[str] = set()
        self._reset_window_geometry: QSize | None = None
        self.store = preset_store
        self.preset = initial_preset.sanitized()
        self._virtual_microphone = VirtualMicrophone()
        self._live_microphone = LiveMicrophone(self._virtual_microphone, self._settings.microphone_source, config)
        self.controller = controller or PipelineController(config=config, initial_preset=self.preset)
        self.controller.set_microphone_source(self._settings.microphone_source)
        self.controller.set_drop_late_generated_frames(self._settings.drop_late_generated_frames)
        self._apply_av_sync_offset(self._settings.av_sync_offset_ms)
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
        self._show_unavailable = self._settings.show_unavailable_features
        self._build_ui()
        self._sync_ui(refresh_audio=True)
        self._restore_window_size()

        start_mode = "camera"
        if initial_source == "sample_loop":
            if initial_sample_path is not None and initial_sample_path.is_file():
                self._sample_paths = (initial_sample_path.resolve(),)
            else:
                available = self._library()
                default = default_sample_path(self.config.paths.samples_dir)
                if available:
                    self._sample_paths = (default if default in available else available[0],)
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
        self._apply_current_preset()
        link = self.controller.start_preview(
            source_mode=start_mode,
            sample_path=self._sample_paths if start_mode == "sample_loop" else None,
            sample_audio=start_mode == "sample_loop",
        )
        self._set_preview_audio_link(link if start_mode == "sample_loop" else None)
        if auto_activate:
            self._toggle_active(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_status)
        self._timer.start(500)
        if self.internal_live_audio.isChecked():
            self._virtual_microphone.start()
        self._refresh_live_microphone_status()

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
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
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

        self.tabs = _SidebarTabs()
        self.tabs.setObjectName("forgeNavigation")
        self.tabs.tabBar().setProperty("forgeCompactTabs", True)
        self.tabs.setIconSize(QSize(12, 12))
        self.tabs.setMinimumWidth(430)
        self.tabs.setElideMode(Qt.TextElideMode.ElideNone)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.tabBar().setExpanding(True)
        body.addWidget(self.tabs)
        self._effects_tab = self._wrap_scroll(self._build_effects_tab())
        self._add_navigation_tab(
            self._effects_tab, tr("Effects"), "applications-graphics",
            QStyle.StandardPixmap.SP_FileDialogDetailedView,
        )
        self._build_camera_tab()
        self._in_docker = is_docker_container()
        self._build_audio_tab()
        self._build_audio_effects_tab()
        self.models_setup = ModelsSetup(self.config)
        self.models_setup.cpu_model_verified.connect(self._reload_background_fallback)
        self.models_setup.restart_requested.connect(self.request_restart)
        self.models_setup.open_settings_requested.connect(self.open_ngc_key_settings)
        self.models_setup.hdri_installed.connect(self._on_models_hdri_installed)
        self.models_setup.setup_stopped.connect(self._refresh_audio_effects_status)
        self.ngc_key_changed.connect(self.models_setup.refresh_ngc_key_status)
        self._models_setup_tab = self._wrap_scroll(self.models_setup)
        self._add_navigation_tab(
            self._models_setup_tab, tr("Setup"), "system-software-install", QStyle.StandardPixmap.SP_DialogOpenButton
        )
        self.tabs.setTabVisible(self.tabs.indexOf(self._models_setup_tab), not self._in_docker)
        self._build_settings_tab()
        self.tabs.currentChanged.connect(self._on_navigation_changed)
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
        recording_row = QHBoxLayout()
        self.record_button = QPushButton(tr("Record sample"))
        self.record_duration_combo = QComboBox()
        self.record_duration_combo.setAccessibleName(tr("Sample recording duration"))
        for seconds in (5, 10, 20, 30, 60):
            self.record_duration_combo.addItem(tr("{seconds}s").format(seconds=seconds), seconds)
        self.record_duration_combo.setCurrentIndex(self.record_duration_combo.findData(10))
        recording_row.addWidget(self.record_duration_combo)
        self.record_cancel = threading.Event()
        self.record_thread = None
        self.record_status = QLabel()
        self.record_status.setWordWrap(True)
        self.record_finished.connect(self._record_done)
        self.record_progress.connect(self._record_progress)
        self.record_button.clicked.connect(self._record_sample)
        recording_row.addWidget(self.record_button)
        self.record_with_mic = QCheckBox(tr("Record with microphone"))
        self.record_with_mic.setChecked(True)
        self.record_cancel_button = QPushButton(tr("Cancel recording"))
        self.record_cancel_button.clicked.connect(self.record_cancel.set)
        self.record_cancel_button.hide()
        recording_row.addWidget(self.record_cancel_button)
        recording_row.addStretch(1)

        transport_row = QHBoxLayout()
        self.sample_pause_button = QPushButton(tr("Pause"))
        self.sample_pause_button.setCheckable(True)
        self.sample_pause_button.toggled.connect(self._set_sample_paused)
        transport_row.addWidget(self.sample_pause_button)
        self.sample_mute = QCheckBox(tr("Mute sample audio"))
        self.sample_mute.toggled.connect(self._set_sample_muted)
        transport_row.addWidget(self.sample_mute)
        self._sample_audio_compare = self._make_sample_audio_compare()
        self._sample_audio_compare.currentIndexChanged.connect(self._restart_preview_audio)
        transport_row.addStretch(1)
        self._sample_audio_status = QLabel()
        self._sample_audio_status.setTextFormat(Qt.TextFormat.PlainText)
        self._sample_audio_status.setWordWrap(True)
        self._sample_audio_status.hide()

        self.preview_mode_combo = QComboBox(self._preview)
        self.preview_mode_combo.setAccessibleName(tr("Preview mode"))
        self.preview_mode_combo.setObjectName("forgePreviewMode")
        self.preview_mode_combo.addItem(tr("Effect Preview"), "processed")
        self.preview_mode_combo.addItem(tr("Split Compare"), "split")
        self.preview_mode_combo.addItem(tr("Raw Input"), "raw")
        self.preview_mode_combo.currentIndexChanged.connect(self._on_preview_mode_changed)
        self._preview.set_overlay(self.preview_mode_combo)

        tools_row = QHBoxLayout()
        preview_controls.addRow(source_controls, recording_row)
        preview_controls.addRow(self.record_with_mic)
        preview_controls.addRow(transport_row)
        preview_controls.addRow(self._sample_audio_compare)
        preview_controls.addRow(tools_row)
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
        self.preview_crop_size = QLabel()
        tools_row.addWidget(self.preview_crop_size)
        tools_row.addStretch(1)

        preview_pane.addWidget(self.record_status)
        preview_pane.addWidget(self._sample_audio_status)
        preview_pane.addStretch(1)
        return preview_pane

    def _add_navigation_tab(
        self, page: QWidget, label: UiText, icon_name: str, fallback: QStyle.StandardPixmap
    ) -> None:
        icon = QIcon.fromTheme(icon_name)
        if icon.isNull():
            icon = self.style().standardIcon(fallback)
        # Keep the platform's recognizable symbols with the same monochrome treatment.
        pixmap = icon.pixmap(self.tabs.iconSize(), self.devicePixelRatioF())
        if not pixmap.isNull():
            painter = QPainter(pixmap)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(pixmap.rect(), QColor("#858D9A"))
            painter.end()
            icon = QIcon(pixmap)
        index = self.tabs.addTab(page, icon, label)
        self.tabs.setTabToolTip(index, label)

    def _build_master_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("forgeMasterBar")
        layout = QVBoxLayout(bar)
        row = QHBoxLayout()
        layout.addLayout(row)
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
        outputs = QHBoxLayout()
        layout.addLayout(outputs)
        outputs.addStretch(1)
        self.activate_button = QPushButton(tr("Activate Virtual Camera"))
        self.activate_button.setObjectName("forgeActivateCamera")
        self.activate_button.setCheckable(True)
        self.activate_button.setMinimumHeight(44)
        self.activate_button.clicked.connect(lambda: self._toggle_active(not self.controller.is_active))
        outputs.addWidget(self.activate_button)
        self.activate_microphone_button = QPushButton(tr("Activate Microphone"))
        self.activate_microphone_button.setCheckable(True)
        self.activate_microphone_button.setMinimumHeight(44)
        self.activate_microphone_button.clicked.connect(self._set_live_microphone_permission)
        outputs.addWidget(self.activate_microphone_button)
        self.activate_all_button = QPushButton(tr("Activate All"))
        self.activate_all_button.setMinimumHeight(44)
        self.activate_all_button.clicked.connect(self._toggle_all_outputs)
        outputs.addWidget(self.activate_all_button)
        return bar

    def _build_settings_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        appearance = ForgeCard("appearance", tr("Appearance && Language"), toggleable=False)
        form = self._add_card_form(appearance)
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
        self.ngc_key_group = ForgeCard("ngc_key", tr("NVIDIA NGC API Key"), toggleable=False)
        ngc_hint = QLabel(
            tr(
                "Used to download official NVIDIA Maxine SDK packages in Models & Setup. "
                "A key saved here applies immediately to this session and overrides .env."
            )
        )
        ngc_hint.setTextFormat(Qt.TextFormat.PlainText)
        ngc_hint.setWordWrap(True)
        self.ngc_key_group.add_widget(ngc_hint)

        key_controls = QWidget()
        key_row = QHBoxLayout(key_controls)
        key_row.setContentsMargins(0, 0, 0, 0)
        self.ngc_key_input = QLineEdit()
        self.ngc_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.ngc_key_input.setPlaceholderText(tr("Enter NVIDIA NGC API key"))
        self.ngc_key_input.returnPressed.connect(self._save_ngc_key)
        key_row.addWidget(self.ngc_key_input, 1)
        self.ngc_key_show_button = QPushButton(tr("Show"))
        self.ngc_key_show_button.setCheckable(True)
        self.ngc_key_show_button.toggled.connect(self._toggle_ngc_key_visibility)
        key_row.addWidget(self.ngc_key_show_button)
        self.ngc_key_group.add_widget(key_controls)

        self.ngc_key_remember = QCheckBox(tr("Remember key across restarts"))
        self.ngc_key_remember.setChecked(has_persisted_ngc_key(self._dotenv_path))
        self.ngc_key_group.add_widget(self.ngc_key_remember)

        key_actions = QWidget()
        action_row = QHBoxLayout(key_actions)
        action_row.setContentsMargins(0, 0, 0, 0)
        self.ngc_key_save_button = QPushButton(tr("Save Key"))
        self.ngc_key_save_button.clicked.connect(self._save_ngc_key)
        action_row.addWidget(self.ngc_key_save_button)
        self.ngc_key_clear_button = QPushButton(tr("Clear Key"))
        self.ngc_key_clear_button.clicked.connect(self._clear_ngc_key)
        action_row.addWidget(self.ngc_key_clear_button)
        action_row.addStretch(1)
        self.ngc_key_group.add_widget(key_actions)

        self.ngc_key_status = QLabel()
        self.ngc_key_status.setTextFormat(Qt.TextFormat.PlainText)
        self.ngc_key_status.setWordWrap(True)
        self.ngc_key_group.add_widget(self.ngc_key_status)
        self._refresh_ngc_key_status()
        layout.addWidget(self.ngc_key_group)

        preview = ForgeCard("preview_output", tr("Preview && Output"), toggleable=False)
        self.send_comparison_to_vcam = QCheckBox(
            tr("Send Before/After comparison (Split and Hold: Before) to virtual camera")
            .replace(" (", "\n(", 1)
        )
        self.send_comparison_to_vcam.setChecked(self._settings.send_comparison_to_vcam)
        self.send_comparison_to_vcam.toggled.connect(self._change_comparison_setting)
        preview.add_widget(self.send_comparison_to_vcam)
        layout.addWidget(preview)

        debug = ForgeCard("ui_debug", tr("UI && Debug"), toggleable=False)
        self.show_unavailable_features = QCheckBox(
            tr("Show unavailable features as disabled\n(Debug / Preview UI)")
        )
        self.show_unavailable_features.setChecked(self._show_unavailable)
        self.show_unavailable_features.toggled.connect(self.set_show_unavailable_features)
        debug.add_widget(self.show_unavailable_features)
        drop_late = QCheckBox(tr("Drop late generated frames"))
        drop_late.setObjectName("drop_late_generated_frames")
        drop_late.setChecked(self._settings.drop_late_generated_frames)
        drop_late.toggled.connect(self._set_drop_late_generated_frames)
        debug.add_widget(drop_late)
        for field, label in (
            ("hide_image_tune", tr("Hide Image Tune card")),
            ("hide_kaputt", tr("Hide Kaputt card")),
        ):
            option = QCheckBox(label)
            option.setObjectName(field)
            option.setChecked(getattr(self._settings, field))
            option.toggled.connect(partial(self._set_cpu_card_hidden, field))
            debug.add_widget(option)
        layout.addWidget(debug)

        storage = ForgeCard("window_storage", tr("Window && Storage"), toggleable=False)
        note = QLabel(tr("Window size is saved automatically when closing Frame Forge."))
        note.setWordWrap(True)
        storage.add_widget(note)
        reset_window = QPushButton(tr("Reset window size to default (1360 × 860)"))
        reset_window.clicked.connect(self._reset_window_size)
        storage.add_widget(reset_window)
        config_path = QLabel(tr("Config file: {path}").format(path=self.settings_store.path))
        config_path.setTextFormat(Qt.TextFormat.PlainText)
        config_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        config_path.setWordWrap(True)
        storage.add_widget(config_path)
        layout.addWidget(storage)
        layout.addStretch()
        self._settings_tab = self._wrap_scroll(tab)
        self._add_navigation_tab(
            self._settings_tab, tr("Settings"), "preferences-system", QStyle.StandardPixmap.SP_FileDialogContentsView
        )

    def open_ngc_key_settings(self) -> None:
        self.tabs.setCurrentWidget(self._settings_tab)
        self.ngc_key_group.set_expanded(True)
        self._settings_tab.ensureWidgetVisible(self.ngc_key_input)
        self.ngc_key_input.setFocus()

    @staticmethod
    def _add_card_form(card: ForgeCard) -> QFormLayout:
        content = QWidget()
        form = QFormLayout(content)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        card.add_widget(content)
        return form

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
        layout = QVBoxLayout(tab)

        self.pre_crop_card = PreCropCard()
        self.pre_crop_card.active_changed.connect(self._crop_toggle)
        self.pre_crop_card.lock_changed.connect(self._set_crop_lock)
        self.pre_crop_card.reset_requested.connect(self._reset_crop)
        self.denoise_card = DenoiseCard()
        self.deblur_card = LensDeblurCard()
        self.eye_contact_card = EyeContactCard()
        self.background_card = BackgroundStudioCard(self.config.paths)
        self.relight_card = RelightingCard(self.config.paths)
        self.frame_generation_card = FrameGenerationCard()
        self.super_resolution_card = SuperResolutionCard(self.config.width, self.config.height)
        self.effect_cards = {
            card.card_id: card for card in (
                self.pre_crop_card,
                self.denoise_card,
                self.deblur_card,
                self.eye_contact_card,
                self.background_card,
                self.relight_card,
                self.super_resolution_card,
                ImageTuneCard(),
                self.frame_generation_card,
                KaputtCard(),
            )
        }
        self._effect_sections = []
        for title, card_ids in EFFECT_CARD_ORDER:
            section = QWidget()
            section_row = QHBoxLayout(section)
            section_row.setContentsMargins(0, 0, 0, 0)
            heading = QLabel(tr(title))
            heading.setObjectName("forgeEffectSection")
            section_row.addWidget(heading)
            rule = QFrame()
            rule.setObjectName("forgeEffectSectionRule")
            rule.setFixedHeight(1)
            section_row.addWidget(rule, 1)
            layout.addWidget(section)
            cards = [self.effect_cards[card_id] for card_id in card_ids]
            self._effect_sections.append((section, cards))
            for card in cards:
                layout.addWidget(card)
                if isinstance(card, EffectCard):
                    card.changed.connect(self._on_effect_card_edit)
        layout.addStretch(1)
        return tab

    def _on_effect_card_edit(self, changes: dict) -> None:
        self._update_effect(**changes)
        self._sync_effect_cards()

    def _sync_effect_cards(self) -> None:
        for card in self.effect_cards.values():
            if isinstance(card, EffectCard):
                card.sync(self.preset.effects)

    def _build_camera_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        device_card = ForgeCard("camera_device", tr("Camera Device"), toggleable=False)
        form = self._add_card_form(device_card)
        cam_row = QHBoxLayout()
        self.camera_device_combo = QComboBox()
        self.camera_device_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.camera_device_combo.setMinimumContentsLength(12)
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
        layout.addWidget(device_card)

        controls_card = ForgeCard("camera_controls", tr("V4L2 Hardware Controls"), toggleable=False)
        self.v4l2_controls: dict[str, QSpinBox | QComboBox] = {}
        self._v4l2_timer = QTimer(self)
        self._v4l2_timer.setSingleShot(True)
        self._v4l2_timer.timeout.connect(self._apply_v4l2)

        self._control_specs: dict[str, CameraControl] | None = None
        self._camera_fields = self._add_card_form(controls_card)
        self._build_camera_fields(None)
        self.profile_30fps_button = QPushButton(tr("Apply 30 FPS Profile"))
        self.profile_30fps_button.clicked.connect(self._apply_30fps_profile)
        controls_card.add_widget(self.profile_30fps_button)
        layout.addWidget(controls_card)
        layout.addStretch()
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
        layout = QVBoxLayout(tab)
        microphone = ForgeCard("frame_forge_microphone", tr("Frame Forge microphone"), toggleable=False)
        microphone_form = self._add_card_form(microphone)
        self.microphone_source = QComboBox()
        self.microphone_source.setAccessibleName(tr("Frame Forge microphone"))
        self.microphone_source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.microphone_source.setMinimumContentsLength(12)
        self.microphone_source.currentIndexChanged.connect(self._on_microphone_source_changed)
        microphone_form.addRow(self.microphone_source)
        self.internal_live_audio = QCheckBox(tr("Use Frame Forge for live audio"))
        self.internal_live_audio.setChecked(self._settings.internal_live_audio is not False)
        self.internal_live_audio.toggled.connect(self._on_internal_live_audio_changed)
        microphone_form.addRow(self.internal_live_audio)
        self.live_microphone_button = QCheckBox(tr("Send live microphone"))
        self.live_microphone_button.toggled.connect(self._set_live_microphone_permission)
        microphone_form.addRow(self.live_microphone_button)
        self.live_monitor = QCheckBox(tr("Monitor live microphone locally"))
        self.live_monitor.toggled.connect(self._set_live_monitoring)
        microphone_form.addRow(self.live_monitor)
        self.live_raw_fallback = QCheckBox(tr("Allow raw microphone audio if audio effects fail"))
        self.live_raw_fallback.toggled.connect(self._configure_live_processing)
        microphone_form.addRow(self.live_raw_fallback)
        self.live_microphone_device_status = QLabel()
        self.live_microphone_device_status.setWordWrap(True)
        microphone_form.addRow(self.live_microphone_device_status)
        self.live_microphone_status = QLabel()
        self.live_microphone_status.setTextFormat(Qt.TextFormat.PlainText)
        self.live_microphone_status.setWordWrap(True)
        microphone_form.addRow(self.live_microphone_status)
        layout.addWidget(microphone)
        devices = ForgeCard("default_audio_devices", tr("System Default Audio Devices"), toggleable=False)
        device_form = self._add_card_form(devices)
        self.ee_card = ForgeCard("easyeffects_presets", tr("EasyEffects Presets"), toggleable=False)
        preset_form = self._add_card_form(self.ee_card)
        self.ee_enabled = QCheckBox(tr("Switch EasyEffects presets"))
        self.ee_enabled.toggled.connect(self._on_easyeffects_enabled)
        preset_form.addRow(self.ee_enabled)
        self.ee_output = QComboBox()
        self.ee_output.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.ee_input = QComboBox()
        self.ee_input.currentTextChanged.connect(self._on_audio_hooks_edited)
        preset_form.addRow(tr("Output preset"), self.ee_output)
        preset_form.addRow(tr("Input preset"), self.ee_input)
        self._ee_available = True
        self._ee_unavailable_note = QLabel(tr("Host EasyEffects not reachable inside container."))
        self._ee_unavailable_note.setWordWrap(True)
        self.ee_card.add_widget(self._ee_unavailable_note)

        self.devices_enabled = QCheckBox(tr("Switch default audio devices"))
        self.devices_enabled.toggled.connect(self._on_audio_hooks_edited)
        device_form.addRow(self.devices_enabled)
        self.audio_sink = QComboBox()
        self.audio_sink.currentTextChanged.connect(self._on_audio_hooks_edited)
        self.audio_source = QComboBox()
        self.audio_source.currentTextChanged.connect(self._on_audio_hooks_edited)
        for combo in (self.ee_output, self.ee_input, self.audio_sink, self.audio_source):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        device_form.addRow(tr("System default speaker / headset (PipeWire)"), self.audio_sink)
        device_form.addRow(tr("Input device"), self.audio_source)
        layout.addWidget(devices)
        layout.addWidget(self.ee_card)

        btn_row = QHBoxLayout()
        refresh = QPushButton(tr("Refresh audio choices"))
        refresh.clicked.connect(self._refresh_audio_choices)
        btn_row.addWidget(refresh)
        self.apply_audio_button = QPushButton(tr("Apply audio hooks now"))
        self.apply_audio_button.clicked.connect(self._apply_audio_hooks_now)
        btn_row.addWidget(self.apply_audio_button)
        layout.addLayout(btn_row)
        layout.addStretch()
        self._add_navigation_tab(
            self._wrap_scroll(tab), tr("Audio"), "audio-volume-high", QStyle.StandardPixmap.SP_MediaVolume
        )

    def _on_internal_live_audio_changed(self, enabled: bool) -> None:
        self._settings = replace(self._settings, internal_live_audio=enabled)
        self.settings_store.update(internal_live_audio=enabled)
        if enabled:
            self._virtual_microphone.start()
        else:
            self._set_live_microphone_permission(False)
            self._virtual_microphone.close()
        self._refresh_easyeffects_choices()
        self._refresh_live_microphone_status()

    def _can_send_live_microphone(self) -> bool:
        return (
            self.internal_live_audio.isChecked()
            and self.source_combo.currentData() == "camera"
            and not self._afx_demo.status.active
            and not self._preview_audio.status.active
            and not self._close_pending
        )

    def _set_live_microphone_permission(self, enabled: bool) -> None:
        enabled = enabled and self._can_send_live_microphone()
        with QSignalBlocker(self.live_microphone_button):
            self.live_microphone_button.setChecked(enabled)
        self._live_microphone.set_enabled(enabled)
        self._refresh_live_microphone_status()

    def _set_live_monitoring(self, enabled: bool) -> None:
        self._live_microphone.set_monitoring(enabled and self._can_send_live_microphone())
        self._refresh_live_microphone_status()

    def _configure_live_processing(self) -> None:
        settings = self._settings.afx
        self.live_raw_fallback.setEnabled(not settings.bypass)
        self._live_microphone.configure_processing(
            settings=settings, raw_fallback=self.live_raw_fallback.isChecked(),
        )

    def _toggle_all_outputs(self) -> None:
        if self.controller.is_active and self.live_microphone_button.isChecked():
            self._set_live_microphone_permission(False)
            self._toggle_active(False)
        elif self._can_send_live_microphone():
            if not self.live_microphone_button.isChecked():
                self._set_live_microphone_permission(True)
            if not self.controller.is_active:
                self._toggle_active(True)

    def _refresh_live_microphone_status(self) -> None:
        internal = self.internal_live_audio.isChecked()
        allowed = self._can_send_live_microphone()
        permitted = self.live_microphone_button.isChecked()
        self.live_microphone_button.setEnabled(allowed)
        self.live_monitor.setVisible(internal)
        self.live_monitor.setEnabled(allowed)
        self.live_raw_fallback.setVisible(internal)
        if not allowed and self.live_monitor.isChecked():
            with QSignalBlocker(self.live_monitor):
                self.live_monitor.setChecked(False)
            self._live_microphone.set_monitoring(False)
        status = self._live_microphone.status
        if status.reason:
            label = tr(status.reason)
        elif status.sending:
            label = tr("Frame Forge Mic is live")
        elif permitted:
            label = tr("Waiting for microphone")
        else:
            label = tr("Frame Forge Mic is muted") if internal else ""
        self.live_microphone_status.setText(
            f"{label}\n{tr('Local monitor failed: {error}').format(error=status.monitor_error)}"
            if status.monitor_error else label
        )
        self.live_microphone_device_status.setVisible(internal)
        self.live_microphone_device_status.setText(
            tr("Frame Forge Mic is available") if self._virtual_microphone.running
            else tr("Frame Forge Mic is unavailable")
        )
        self.activate_microphone_button.setVisible(internal)
        self.activate_microphone_button.setEnabled(allowed)
        self.activate_microphone_button.setChecked(permitted)
        if status.sending:
            action = tr("● Microphone LIVE")
        else:
            action = tr("Stop Microphone") if permitted else tr("Activate Microphone")
        self.activate_microphone_button.setText(action)
        self.activate_microphone_button.setToolTip(label)
        all_requested = permitted and self.controller.is_active
        self.activate_all_button.setVisible(internal)
        self.activate_all_button.setEnabled(allowed or all_requested)
        self.activate_all_button.setText(tr("Deactivate All") if all_requested else tr("Activate All"))

    @staticmethod
    def _av_sync_readout(steps: int) -> str:
        milliseconds = steps * AV_SYNC_STEP_MS
        if milliseconds > 0:
            return tr("Video delayed by {ms} ms").format(ms=milliseconds)
        if milliseconds < 0:
            return tr("Audio delayed by {ms} ms").format(ms=-milliseconds)
        return "0 ms"

    def _apply_av_sync_offset(self, milliseconds: int) -> None:
        if milliseconds > 0:
            self._live_microphone.set_send_delay(0)
            self.controller.set_vcam_delay(milliseconds)
        else:
            self.controller.set_vcam_delay(0)
            self._live_microphone.set_send_delay(-milliseconds)

    def _change_av_sync_offset(self, steps: int) -> None:
        milliseconds = steps * AV_SYNC_STEP_MS
        self._apply_av_sync_offset(milliseconds)
        self._settings = replace(self._settings, av_sync_offset_ms=milliseconds)
        self.settings_store.update(av_sync_offset_ms=milliseconds)

    def _build_audio_effects_tab(self) -> None:
        self._afx_demo = AfxDemoController(self.config)
        self._afx_cleanup_ready = False
        self._afx_studio_ready = False
        self._afx_profiles_ready = False
        self._afx_uses_sample = False
        self._afx_show_result = False
        self._preview_audio = AfxDemoController(self.config)
        self._preview_audio_link: SampleAudioLink | None = None
        self._preview_audio_started = False
        self._afx_demo_timer = QTimer(self)
        self._afx_demo_timer.setInterval(100)
        self._afx_demo_timer.timeout.connect(self._poll_afx_demo)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        live_output = ForgeCard("av_sync", tr("Live Output"), toggleable=False)
        offset_steps = AV_SYNC_LIMIT_MS // AV_SYNC_STEP_MS
        self._av_sync_slider = ForgeSliderRow(
            tr("A/V Sync Offset"), -offset_steps, offset_steps, self._settings.av_sync_offset_ms // AV_SYNC_STEP_MS,
            formatter=self._av_sync_readout,
        )
        self._av_sync_slider.value_changed.connect(self._change_av_sync_offset)
        live_output.add_widget(self._av_sync_slider)
        reset_offset = QPushButton(tr("Reset Offset"))
        reset_offset.clicked.connect(lambda: self._av_sync_slider.set_value(0, emit=True))
        live_output.add_widget(reset_offset)
        layout.addWidget(live_output)
        rate_form = QFormLayout()
        self._afx_rate = QComboBox()
        for rate in AFX_SAMPLE_RATES:
            self._afx_rate.addItem(f"{rate // 1000} kHz", rate)
        self._afx_rate.setCurrentIndex(self._afx_rate.findData(self._settings.afx.sample_rate))
        rate_form.addRow(tr("Processing Sample Rate"), self._afx_rate)
        layout.addLayout(rate_form)
        self._afx_rate.currentIndexChanged.connect(self._change_afx_mode)
        card = ForgeCard("afx_denoiser", tr("Audio Cleanup"), toggleable=False)
        self._afx_status_label = QLabel()
        self._afx_status_label.setWordWrap(True)
        card.add_widget(self._afx_status_label)
        if not self._in_docker:
            setup = QPushButton(tr("Open Models && Setup"))
            setup.clicked.connect(self._open_afx_setup)
            card.add_widget(setup)
        self._afx_noise_removal = QCheckBox(tr("Noise Removal"))
        self._afx_noise_removal.setChecked(self._settings.afx.noise_removal)
        self._afx_noise_removal.toggled.connect(self._change_afx_mode)
        self._afx_room_echo_removal = QCheckBox(tr("Room Echo Removal"))
        self._afx_room_echo_removal.setToolTip(tr("Remove room reverberation"))
        self._afx_room_echo_removal.setChecked(self._settings.afx.room_echo_removal)
        self._afx_room_echo_removal.toggled.connect(self._change_afx_mode)
        self._afx_cleanup_form = cleanup_form = self._add_card_form(card)
        cleanup_form.addRow(self._afx_noise_removal)
        cleanup_form.addRow(self._afx_room_echo_removal)
        self._afx_cleanup_model = QLabel()
        cleanup_form.addRow(tr("Model"), self._afx_cleanup_model)
        self._afx_version = QComboBox()
        self._afx_version.addItem(tr("Denoiser v1"), 1)
        self._afx_version.addItem(tr("BNR 2.0 (Experimental)"), 2)
        self._afx_version.setCurrentIndex(self._afx_version.findData(self._settings.afx.denoiser_version))
        self._afx_version.currentIndexChanged.connect(self._change_afx_mode)
        cleanup_form.addRow(tr("Noise Removal Model"), self._afx_version)
        self._afx_strength = QSpinBox()
        self._afx_strength.setRange(0, 100)
        self._afx_strength.setSuffix(" %")
        self._afx_strength.setValue(self._settings.afx.strength)
        self._afx_strength.valueChanged.connect(self._change_afx_strength)
        cleanup_form.addRow(tr("Strength"), self._afx_strength)
        self._configure_live_processing()
        layout.addWidget(card)

        self._afx_studio_card = ForgeCard("afx_studio_voice", tr("Studio Voice"), toggleable=False)
        studio_form = self._add_card_form(self._afx_studio_card)
        self._afx_studio_voice = QCheckBox(tr("Low Latency"))
        self._afx_studio_voice.setChecked(self._settings.afx.studio_voice)
        self._afx_studio_voice.toggled.connect(self._change_afx_mode)
        studio_form.addRow(self._afx_studio_voice)
        hq = QCheckBox(tr("High Quality"))
        hq.setEnabled(False)
        studio_form.addRow(hq, QLabel(tr("Requires a future Recording Mode")))
        self._afx_mic_profile = QComboBox()
        for profile_id, label in enumerate(MIC_PROFILES, start=-1):
            self._afx_mic_profile.addItem(tr(label), profile_id)
        self._afx_mic_profile.setCurrentIndex(self._afx_mic_profile.findData(self._settings.afx.mic_profile))
        self._afx_mic_profile.currentIndexChanged.connect(self._change_afx_mode)
        studio_form.addRow(tr("Mic Profile"), self._afx_mic_profile)
        self._afx_studio_status = QLabel()
        self._afx_studio_status.setWordWrap(True)
        studio_form.addRow(self._afx_studio_status)
        layout.addWidget(self._afx_studio_card)

        demo = ForgeCard("afx_demo", tr("Audio Demo"), toggleable=False)
        form = self._add_card_form(demo)
        self._afx_source_path = QLineEdit()
        self._afx_source_path.setReadOnly(True)
        self._afx_source_path.setPlaceholderText(tr("Sample or 48 kHz mono 16-bit PCM WAV"))
        form.addRow(tr("Audio source"), self._afx_source_path)
        sources = QHBoxLayout()
        self._afx_sample_button = QPushButton(tr("Choose sample…"))
        self._afx_sample_button.clicked.connect(self._choose_afx_sample)
        sources.addWidget(self._afx_sample_button)
        self._afx_choose_button = QPushButton(tr("Choose WAV…"))
        self._afx_choose_button.clicked.connect(self._choose_afx_wav)
        sources.addWidget(self._afx_choose_button)
        sources.addStretch()
        form.addRow(sources)
        self._afx_demo_compare = self._make_sample_audio_compare()
        self._afx_demo_compare.currentIndexChanged.connect(self._refresh_afx_demo)
        form.addRow(tr("Listen to"), self._afx_demo_compare)

        actions = QHBoxLayout()
        self._afx_start_button = QPushButton(tr("Start"))
        self._afx_start_button.clicked.connect(self._start_afx_demo)
        actions.addWidget(self._afx_start_button)
        self._afx_stop_button = QPushButton(tr("Stop"))
        self._afx_stop_button.clicked.connect(self._stop_afx_demo)
        actions.addWidget(self._afx_stop_button)
        actions.addStretch()
        form.addRow(actions)

        self._afx_run_label = QLabel()
        self._afx_run_label.setTextFormat(Qt.TextFormat.PlainText)
        self._afx_run_label.setWordWrap(True)
        form.addRow(self._afx_run_label)
        layout.addWidget(demo)
        self._refresh_afx_demo()

        layout.addStretch()
        self._audio_effects_tab = self._wrap_scroll(tab)
        self._add_navigation_tab(
            self._audio_effects_tab, tr("Audio Effects"), "audio-input-microphone",
            QStyle.StandardPixmap.SP_MediaVolume,
        )

    def _on_navigation_changed(self, index: int) -> None:
        if self.tabs.widget(index) == self._audio_effects_tab:
            self._refresh_audio_effects_status()

    def _refresh_audio_effects_status(self) -> None:
        settings = self._settings.afx
        rate = settings.sample_rate
        effect = settings.cleanup_effect
        if effect == "denoiser":
            state = detect_afx_denoiser(self.config, rate, settings.denoiser_version).state
        else:
            state = detect_afx_cleanup(self.config, rate, effect).state
        self._afx_cleanup_ready = state is AfxDenoiserState.READY_ON_DISK
        match state:
            case AfxDenoiserState.GPU_UNAVAILABLE:
                status = tr("CUDA GPU unavailable")
            case AfxDenoiserState.GPU_UNSUPPORTED:
                status = tr("GPU unsupported by NVIDIA Audio Effects")
            case AfxDenoiserState.CORE_MISSING:
                status = tr("AFX SDK Core required")
            case AfxDenoiserState.DENOISER_MISSING:
                status = tr("{rate} kHz denoiser model or feature files missing").format(rate=rate // 1000)
            case AfxDenoiserState.READY_ON_DISK:
                status = tr("{rate} kHz denoiser package ready on disk for the demo").format(rate=rate // 1000)
        if effect != "denoiser" and state in (
            AfxDenoiserState.DENOISER_MISSING, AfxDenoiserState.READY_ON_DISK,
        ):
            model = tr("Combined") if settings.noise_removal else tr("Dereverb")
            status = (
                tr("{model} at {rate} kHz is ready on disk")
                if state is AfxDenoiserState.READY_ON_DISK
                else tr("{model} at {rate} kHz requires model files from Models & Setup")
            ).format(model=model, rate=rate // 1000)
        self._afx_status_label.setText(status)
        studio = detect_studio_voice(self.config) if rate == 48_000 else None
        self._afx_studio_ready = studio is not None and studio.paths is not None
        self._afx_profiles_ready = self._afx_studio_ready and studio.paths.profile_model is not None
        self._refresh_afx_demo()

    def _afx_selected_models_ready(self) -> bool:
        settings = self._settings.afx
        return (not settings.cleanup_enabled or self._afx_cleanup_ready) and (
            not settings.studio_voice
            or (self._afx_studio_ready and (settings.mic_profile == -1 or self._afx_profiles_ready))
        )

    def _choose_afx_wav(self) -> None:
        current = self._afx_source_path.text()
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Choose a local WAV file"), current, tr("WAV files (*.wav *.WAV)"),
        )
        if path:
            self._set_afx_source(path, library_sample=False)

    def _choose_afx_sample(self) -> None:
        paths = self._library()
        if not paths:
            self._afx_run_label.setText(tr("Sample folder is empty. Record a sample first."))
            return
        names = [path.name for path in paths]
        current = self._afx_source_path.text()
        index = next((i for i, path in enumerate(paths) if str(path) == current), 0)
        name, accepted = QInputDialog.getItem(
            self, tr("Choose sample clips"), tr("Audio source"), names, index, False,
        )
        if accepted:
            self._set_afx_source(str(paths[names.index(name)]), library_sample=True)

    def _set_afx_source(self, path: str, *, library_sample: bool) -> None:
        self._afx_uses_sample = library_sample
        self._afx_show_result = False
        self._afx_source_path.setText(path)
        self._refresh_afx_demo()

    def _start_afx_demo(self) -> None:
        if self._close_pending or self._afx_demo.status.active:
            return
        path = self._afx_source_path.text()
        if not path:
            return
        original = self._afx_demo_compare.currentData()
        if not original and not self._settings.afx.bypass:
            self._refresh_audio_effects_status()
            if not self._afx_selected_models_ready():
                return
        self.live_monitor.setChecked(False)
        self._set_live_microphone_permission(False)
        self._afx_show_result = True
        self._afx_demo.start(
            path, settings=None if original else self._settings.afx, library_sample=self._afx_uses_sample,
        )
        if self._refresh_afx_demo():
            self._afx_demo_timer.start()
        self._refresh_live_microphone_status()

    def _stop_afx_demo(self) -> None:
        self._afx_demo.stop()
        self._refresh_afx_demo()

    def _refresh_afx_demo(self) -> bool:
        status = self._afx_demo.status
        can_configure = not status.active and not self._close_pending
        self._afx_choose_button.setEnabled(can_configure)
        self._afx_sample_button.setEnabled(can_configure)
        self._afx_demo_compare.setEnabled(can_configure and bool(self._afx_source_path.text()))
        settings = self._settings.afx
        self._afx_noise_removal.setEnabled(can_configure)
        self._afx_room_echo_removal.setEnabled(can_configure)
        self._afx_rate.setEnabled(can_configure)
        self._afx_cleanup_form.setRowVisible(self._afx_version, settings.noise_removal and not settings.room_echo_removal)
        self._afx_version.setEnabled(can_configure)
        self._afx_cleanup_form.setRowVisible(self._afx_cleanup_model, settings.room_echo_removal or not settings.cleanup_enabled)
        if settings.room_echo_removal:
            self._afx_cleanup_model.setText(tr("Combined") if settings.noise_removal else tr("Dereverb"))
        elif not settings.cleanup_enabled:
            self._afx_cleanup_model.setText(tr("Bypass"))
        self._afx_cleanup_form.setRowVisible(self._afx_strength, settings.noise_removal)
        self._afx_strength.setEnabled(settings.noise_removal and self._afx_cleanup_ready and not self._close_pending)
        self._afx_studio_card.setVisible(settings.sample_rate == 48_000)
        self._afx_studio_voice.setEnabled(
            can_configure and (settings.studio_voice or self._afx_studio_ready)
        )
        self._afx_mic_profile.setEnabled(can_configure and settings.studio_voice and self._afx_studio_ready)
        for index in range(1, self._afx_mic_profile.count()):
            self._afx_mic_profile.model().item(index).setEnabled(self._afx_profiles_ready)
        studio_messages = []
        if settings.cleanup_enabled and settings.studio_voice:
            studio_messages.append(tr("Audio Cleanup runs before Studio Voice. Both effects add latency."))
        if not self._afx_studio_ready:
            studio_messages.append(tr("Studio Voice Low Latency requires model files from Models & Setup."))
        elif not self._afx_profiles_ready:
            studio_messages.append(tr("Additional microphone profiles require model files from Models & Setup."))
        self._afx_studio_status.setText(" ".join(studio_messages))
        self._afx_start_button.setEnabled(
            can_configure and bool(self._afx_source_path.text())
            and (self._afx_demo_compare.currentData() or self._afx_selected_models_ready())
        )
        self._afx_stop_button.setEnabled(
            status.state is AfxDemoState.RUNNING and not self._close_pending
        )

        match status.state if self._afx_show_result else AfxDemoState.IDLE:
            case AfxDemoState.IDLE:
                message = tr("Demo idle")
            case AfxDemoState.RUNNING:
                message = tr("Demo running…")
            case AfxDemoState.STOPPING:
                message = tr("Stopping demo…")
            case AfxDemoState.COMPLETED:
                message = tr("Demo completed")
            case AfxDemoState.STOPPED:
                message = tr("Demo stopped")
            case AfxDemoState.FAILED:
                message = tr("Demo failed: {error}").format(
                    error=status.error or tr("Unknown error"),
                )
        self._afx_run_label.setText(message)
        return status.active

    def _poll_afx_demo(self) -> None:
        active = self._refresh_afx_demo()
        if self._close_pending:
            if not self.models_setup.running and self._audio_workers_stopped():
                self.close()
        else:
            preview_active = self._poll_preview_audio()
            if not active and not preview_active:
                self._afx_demo_timer.stop()

    def _audio_workers_stopped(self) -> bool:
        return (
            self._live_microphone.stopped and self._afx_demo.wait(timeout=0)
            and self._preview_audio.wait(timeout=0)
        )

    def _set_sample_paused(self, paused: bool) -> None:
        self.controller.set_sample_paused(paused)
        self.sample_pause_button.setText(tr("Resume") if paused else tr("Pause"))

    def _set_sample_muted(self, muted: bool) -> None:
        if muted:
            self.controller.sample_transport.muted.set()
        else:
            self.controller.sample_transport.muted.clear()

    @staticmethod
    def _make_sample_audio_compare() -> QComboBox:
        combo = QComboBox()
        combo.setAccessibleName(tr("Sample audio comparison"))
        combo.addItem(tr("Processed audio"), False)
        combo.addItem(tr("Original audio"), True)
        return combo

    def _change_afx_mode(self) -> None:
        rate = self._afx_rate.currentData()
        if rate != 48_000:
            with QSignalBlocker(self._afx_studio_voice):
                self._afx_studio_voice.setChecked(False)
        settings = replace(
            self._settings.afx, sample_rate=rate,
            noise_removal=self._afx_noise_removal.isChecked(),
            room_echo_removal=self._afx_room_echo_removal.isChecked(),
            denoiser_version=self._afx_version.currentData(),
            studio_voice=self._afx_studio_voice.isChecked(),
            mic_profile=self._afx_mic_profile.currentData(),
        )
        self._settings = replace(self._settings, afx=settings)
        self.settings_store.update(afx=settings)
        self._configure_live_processing()
        self._refresh_audio_effects_status()
        if not self._sample_audio_compare.currentData():
            self._restart_preview_audio()

    def _change_afx_strength(self, strength: int) -> None:
        settings = replace(self._settings.afx, strength=strength)
        self._settings = replace(self._settings, afx=settings)
        self.settings_store.update(afx=settings)
        self._configure_live_processing()
        self._afx_demo.set_strength(strength)
        self._preview_audio.set_strength(strength)

    def _restart_preview_audio(self) -> None:
        if self.source_combo.currentData() == "sample_loop":
            self._set_preview_audio_link(self.controller.link_sample_audio())

    def _set_preview_audio_link(self, link: SampleAudioLink | None) -> None:
        self._preview_audio_link = link
        self._preview_audio_started = False
        self._sample_audio_status.hide()
        sample_selected = self.source_combo.currentData() == "sample_loop"
        self.sample_pause_button.setEnabled(sample_selected)
        self.sample_mute.setEnabled(sample_selected)
        self._sample_audio_compare.setEnabled(sample_selected)
        if not sample_selected:
            with QSignalBlocker(self._sample_audio_compare):
                self._sample_audio_compare.setCurrentIndex(0)
        if self._poll_preview_audio():
            self._afx_demo_timer.start()

    def _poll_preview_audio(self) -> bool:
        status = self._preview_audio.status
        if status.active:
            return True
        link = self._preview_audio_link
        if link is None or link.stop.is_set():
            return False
        if not self._preview_audio_started:
            self._preview_audio_started = True
            settings = None if self._sample_audio_compare.currentData() else self._settings.afx
            if self._preview_audio.start(link.playlist[0], settings=settings, link=link):
                return True
            link.clock.use_video_clock()
            status = self._preview_audio.status
        if status.state is AfxDemoState.FAILED:
            self._sample_audio_status.setText(tr("Sample audio unavailable: {error}").format(error=status.error))
            self._sample_audio_status.show()
        return False

    def _open_afx_setup(self) -> None:
        self.models_setup.refresh_catalog_states()
        self.models_setup.subtabs.setCurrentWidget(self.models_setup.afx_tab)
        self.tabs.setCurrentWidget(self._models_setup_tab)

    def _easyeffects_enabled(self) -> bool:
        return not self.internal_live_audio.isChecked() and self.ee_enabled.isChecked()

    def _refresh_easyeffects_choices(self) -> None:
        enabled = self._easyeffects_enabled()
        self._ee_available = not enabled or not self._in_docker or resolve_easyeffects_cmd() is not None
        self._update_audio_visibility()
        self.ee_output.setEnabled(enabled)
        self.ee_input.setEnabled(enabled)
        raw_out, raw_in = list_easyeffects_presets() if enabled and self._ee_available else ([], [])
        hooks = self.preset.audio_hooks
        self._fill_combo(
            self.ee_output,
            [name for preset in raw_out if (name := clean_easyeffects_preset_name(preset))],
            clean_easyeffects_preset_name(hooks.easyeffects_output_preset),
            allow_empty=True,
        )
        self._fill_combo(
            self.ee_input,
            [name for preset in raw_in if (name := clean_easyeffects_preset_name(preset))],
            clean_easyeffects_preset_name(hooks.easyeffects_input_preset),
            allow_empty=True,
        )

    def _refresh_audio_choices(self) -> None:
        self._refresh_easyeffects_choices()
        sinks, sources = list_pipewire_devices()
        hooks = self.preset.audio_hooks
        sink_names = [n.name for n in sinks]
        source_names = [n.name for n in sources]
        cur_sink = clean_pipewire_device_label(hooks.default_audio_sink) if hooks.default_audio_sink else ""
        cur_source = clean_pipewire_device_label(hooks.default_audio_source) if hooks.default_audio_source else ""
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
        self._refresh_microphone_choices()

    def _refresh_microphone_choices(self) -> None:
        selected = self._settings.microphone_source
        try:
            microphones = list_sample_microphones()
        except RuntimeError as exc:
            log.warning("Could not list Frame Forge microphones: %s", exc)
            microphones = []
        with QSignalBlocker(self.microphone_source):
            self.microphone_source.clear()
            self.microphone_source.addItem(tr("System default"), "")
            for microphone in microphones:
                self.microphone_source.addItem(microphone.label, microphone.name)
            index = self.microphone_source.findData(selected)
            if index < 0:
                self.microphone_source.addItem(tr("{device} (unavailable)").format(device=selected), selected)
                index = self.microphone_source.count() - 1
            self.microphone_source.setCurrentIndex(index)

    def _on_microphone_source_changed(self) -> None:
        source = self.microphone_source.currentData()
        self._settings = replace(self._settings, microphone_source=source)
        self.settings_store.update(microphone_source=source)
        self._live_microphone.set_source(source)
        self.controller.set_microphone_source(source)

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
        self.pre_crop_card.sync(crop)
        self._preview.set_crop(crop, self._editing_crop)
        self._update_scale()

    def _sync_audio_ui(self, refresh_choices: bool = False) -> None:
        hooks = self.preset.audio_hooks
        easyeffects_was_enabled = self._easyeffects_enabled()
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
        if easyeffects_was_enabled != self._easyeffects_enabled():
            self._refresh_easyeffects_choices()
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

    def _sync_ui(self, refresh_audio: bool = False) -> None:
        self._sync_effect_cards()
        for card in self.effect_cards.values():
            card.set_expanded(False)
        with QSignalBlocker(self.watchdog):
            self.watchdog.setChecked(self.preset.usb_auto_reconnect)
        self._sync_crop_ui()
        if refresh_audio:
            self._refresh_camera_choices(inspect=False)
        self._sync_audio_ui(refresh_choices=refresh_audio)
        self._sync_v4l2_ui()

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

    def _apply_current_preset(self) -> None:
        self.controller.apply_preset(
            self.preset,
            run_audio_hooks=not self.internal_live_audio.isChecked(),
            allow_easyeffects=self._easyeffects_enabled(),
        )

    def _load_preset(self, name: str) -> None:
        if not name:
            return
        try:
            self.preset = self.store.load(name)
            self._sync_ui(refresh_audio=False)
            self._apply_current_preset()
        except (OSError, ValueError, TypeError) as exc:
            log.warning("Could not load preset %s: %s", name, exc)

    def _update_effect(self, **changes) -> None:
        self.preset.effects = replace(self.preset.effects, **changes).sanitized()
        self.controller.update_effects(self.preset.effects)

    def _on_models_hdri_installed(self, choice_slug: str) -> None:
        self.relight_card.refresh_assets()
        self.background_card.refresh_hdri_assets()
        self._on_effect_card_edit({"relight_hdr": choice_slug})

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

    def _on_easyeffects_enabled(self) -> None:
        self._refresh_easyeffects_choices()
        self._on_audio_hooks_edited()

    def _on_audio_hooks_edited(self, *_args: object) -> None:
        self.preset.audio_hooks = self._collect_audio_hooks()
        if not self.internal_live_audio.isChecked() and (
            self.preset.audio_hooks.switch_easyeffects or self.preset.audio_hooks.switch_default_devices
        ):
            apply_audio_hooks(self.preset.audio_hooks)

    def _apply_audio_hooks_now(self) -> None:
        self.preset.audio_hooks = self._collect_audio_hooks()
        hooks = replace(
            self.preset.audio_hooks,
            switch_easyeffects=self._easyeffects_enabled(),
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
        self.sample_pause_button.setChecked(False)
        if mode == "sample_loop":
            self._set_live_microphone_permission(False)
            available = self._library()
            selected = tuple(p for p in self._sample_paths if p in available)
            if not available:
                self.record_status.setText(tr("Sample folder is empty. Record a sample first."))
                self.source_combo.setCurrentIndex(self.source_combo.findData("camera"))
                return
            default = default_sample_path(self.config.paths.samples_dir)
            self._sample_paths = selected or (default if default in available else available[0],)
            self._set_preview_audio_link(self.controller.set_source(mode, self._sample_paths, sample_audio=True))
            self.controller.v4l2_controller.inspect()
            self._refresh_camera_fields()
        else:
            self.controller.set_source(mode)
            self._set_preview_audio_link(None)
        self._refresh_live_microphone_status()

    def _record_sample(self) -> None:
        if not self.record_button.isEnabled():
            return
        self.record_cancel.clear()
        duration_seconds = self.record_duration_combo.currentData()
        with_microphone = self.record_with_mic.isChecked()
        microphone = self._settings.microphone_source if with_microphone else None
        self.record_duration_combo.setEnabled(False)
        self.record_with_mic.setEnabled(False)
        self.record_cancel_button.setVisible(with_microphone)
        self.record_button.setEnabled(False)
        self.samples_button.setEnabled(False)
        self.source_combo.setEnabled(False)
        self._record_progress(0)

        def work() -> None:
            try:
                path = self.controller.record_sample(
                    duration_seconds=duration_seconds, progress=self.record_progress.emit, cancel=self.record_cancel,
                    microphone=microphone,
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
        self.record_with_mic.setEnabled(True)
        self.record_cancel_button.hide()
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
        self._apply_current_preset()

    def _reload_background_fallback(self) -> None:
        self._update_capabilities(self.controller.reload_background_fallback())

    def _set_drop_late_generated_frames(self, enabled: bool) -> None:
        self._settings = replace(self._settings, drop_late_generated_frames=enabled)
        self.settings_store.update(drop_late_generated_frames=enabled)
        self.controller.set_drop_late_generated_frames(enabled)

    def set_show_unavailable_features(self, show: bool) -> None:
        if show != self._show_unavailable:
            self._show_unavailable = show
            with QSignalBlocker(self.show_unavailable_features):
                self.show_unavailable_features.setChecked(show)
            self.settings_store.update(show_unavailable_features=show)
            self._update_capabilities(force=True)
            self._update_audio_visibility()

    def _set_cpu_card_hidden(self, field: str, hidden: bool) -> None:
        self._settings = replace(self._settings, **{field: hidden})
        self.settings_store.update(**{field: hidden})
        self._update_effect_visibility()

    def _update_audio_visibility(self) -> None:
        self._ee_unavailable_note.setVisible(not self._ee_available)
        if self.internal_live_audio.isChecked():
            self.ee_card.hide()
            return
        apply_feature_availability(
            self.ee_card, available=self._ee_available, show_unavailable_debug=self._show_unavailable
        )

    def _update_capabilities(
        self, caps: EffectCapabilities | None = None, *, force: bool = False
    ) -> None:
        if caps is None:
            caps = self.controller.capabilities
        if not force and caps == self._last_capabilities:
            return
        self._last_capabilities = caps
        self.models_setup.set_capabilities(caps)
        debug = self._show_unavailable
        compute = self.models_setup.compute_capability
        vsr = caps.vsr_available is True and compute is not None
        webcam = is_feature_installed(self.config.paths, _WEBCAM_DENOISE, compute)
        self.denoise_card.set_runtime(webcam, vsr, debug)
        self.eye_contact_card.set_runtime(caps.eye_contact_available is True, debug)
        self.background_card.set_runtime(
            caps.blur_available is True,
            debug,
            vfx_available=caps.vfx_blur_available is True,
            projection_available=caps.relighting_available is True,
            fallback=caps.background_fallback,
        )
        self.super_resolution_card.set_runtime(vsr, bool(vsr and compute >= (8, 0)), debug)
        for card, available, requirement in (
            (self.deblur_card, vsr, tr("NVIDIA Video Super Resolution")),
            (
                self.frame_generation_card,
                caps.frame_generation_available is True,
                tr("NVIDIA Video Frame Generation on Ada, Hopper or Blackwell"),
            ),
            (self.relight_card, caps.relighting_available is True, tr("VideoFX relighting")),
        ):
            apply_feature_availability(card, available=available, show_unavailable_debug=debug)
            reason = (
                tr("Requires {requirement} from the host installation.")
                if self._in_docker else tr("Requires {requirement}. Open Models & Setup.")
            ).format(requirement=requirement)
            card.setToolTip("" if available else reason)
        self.frame_generation_card.show_runtime_note(
            tr("Frame generation is bypassed. See the session log for details.")
            if caps.frame_generation_bypassed else ""
        )
        self.denoise_card.show_runtime_note(
            tr("Denoise after crop is bypassed.") if caps.denoise_bypassed is True else ""
        )
        self.deblur_card.show_runtime_note(
            tr("Lens Deblur is bypassed. See the session log for details.") if caps.deblur_fallback else ""
        )
        vsr_note = {
            "bicubic": tr("VSR is using bicubic scaling. See the session log for details."),
            "bypass": tr("The selected VSR mode is bypassed. See the session log for details."),
        }
        self.super_resolution_card.show_runtime_note(vsr_note.get(caps.vsr_fallback, ""))
        self._update_effect_visibility()

    def _update_effect_visibility(self) -> None:
        self.effect_cards["image_tune"].setVisible(not self._settings.hide_image_tune)
        self.effect_cards["kaputt"].setVisible(not self._settings.hide_kaputt)
        any_visible = False
        for section, cards in self._effect_sections:
            visible = any(not card.isHidden() for card in cards)
            section.setVisible(visible)
            any_visible |= visible
        self.tabs.setTabVisible(self.tabs.indexOf(self._effects_tab), any_visible)

    def _update_scale(self) -> None:
        raw = self._latest_raw_frame
        source_width, source_height = self.config.width, self.config.height
        if raw is not None:
            source_height, source_width = raw.shape[:2]
        _, _, width, height = self.preset.crop.clamp_to_frame(source_width, source_height)
        self.preview_crop_size.setText(f"{width}×{height}")
        self.super_resolution_card.show_scale(width, height)

    def _refresh_status(self) -> None:
        self._refresh_live_microphone_status()
        self._refresh_camera_fields()
        self._update_capabilities()
        self._update_scale()
        metrics = self.controller.get_metrics()
        status = tr("{fps:.1f} FPS · GPU {gpu:.1f} ms").format(
            fps=metrics.capture_fps, gpu=metrics.gpu_stage_ms
        )
        fallback = self._last_capabilities.background_fallback
        if fallback in ("media_unavailable", "projection_unavailable"):
            status += " · " + tr("Bokeh Blur fallback")
        elif fallback == "full_frame_blur":
            status += " · " + tr("Full-frame blur fallback")
        self.status.setText(status)
        camera_hint = tr("No physical camera detected. Connect a USB camera or select Sample Loop.")
        self.status.setToolTip(camera_hint if metrics.camera_missing else tr("GPU stage time includes transfers."))
        self._preview.set_source_message(camera_hint if metrics.camera_missing else "")
        with QSignalBlocker(self.activate_button):
            self.activate_button.setChecked(metrics.active)
        self.activate_button.setText(
            tr("● Virtual Camera LIVE") if metrics.active else tr("Activate Virtual Camera")
        )
        self.activate_button.setToolTip(tr("Deactivate Virtual Camera") if metrics.active else "")
        self.eye_contact_card.show_mic_level(metrics.mic_level_db, metrics.mic_speaking)

    def request_restart(self) -> None:
        self.restart_requested = True
        self.close()

    def closeEvent(self, event) -> None:
        if not self._close_pending:
            self._close_pending = True
            self._live_microphone.close(wait=False)
            self._virtual_microphone.close()
            self._stop_afx_demo()
            self._preview_audio.stop()
        if self.models_setup.running:
            self.tabs.setCurrentWidget(self._models_setup_tab)
            self.models_setup.cancel_setup()
        if self.models_setup.running or not self._audio_workers_stopped():
            self._afx_demo_timer.start()
            event.ignore()
            return
        self._afx_demo_timer.stop()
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
