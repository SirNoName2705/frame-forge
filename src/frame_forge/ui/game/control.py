"""Control Window for source selection, live framing, models and effects."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from frame_forge.config import DEFAULT_VCAM_DEVICE, RuntimeConfig
from frame_forge.effects.frame_generation import frame_generation_available
from frame_forge.game.audio import AudioRequest, CaptureAudio
from frame_forge.game.chain import MODEL_NAMES, Stage, validate_chain
from frame_forge.game.pipeline import GamePipeline
from frame_forge.game.samples import sample_aspect
from frame_forge.game.settings import (
    ASPECT_RATIOS,
    ASPECT_VALUES,
    FRAMING_MODES,
    GameSettingsStore,
)
from frame_forge.models_catalog import is_feature_installed
from frame_forge.ngc_credentials import set_session_ngc_key
from frame_forge.ui.game.audio import CaptureAudioCard
from frame_forge.ui.game.effects import GameEffects
from frame_forge.ui.game.input import VideoInput
from frame_forge.ui.game.live import LiveWindow
from frame_forge.ui.models_setup import ModelsSetup
from frame_forge.ui.widgets import ForgeChoiceRow


class ControlWindow(QMainWindow):
    def __init__(self, config: RuntimeConfig) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Game Forge · Control Window")
        self.resize(820, 560)
        self._store = GameSettingsStore(config.paths.config_dir / "game.yaml")
        self.settings = self._store.load()
        self.restart_requested = False
        self._active = True
        self._holding = False
        self._closing = False
        self._screen: QScreen | None = None
        self._samples_root = config.paths.samples_dir / "game"
        self._sample_aspect = None

        self.live = LiveWindow()
        self.live.installEventFilter(self)
        excluded = (DEFAULT_VCAM_DEVICE, config.vcam_device)
        self.pipeline = GamePipeline(config.paths.nvidia_dir, config.gpu_id, excluded)
        self.video_input = VideoInput(self.settings, excluded, self._samples_root)
        self.video_input.selected.connect(self._select_input)
        self.video_input.sample_selected.connect(self._select_sample)
        self._unavailable = {}
        self._input_mode = None
        self._validated_size = None
        self.audio = CaptureAudio()
        self.audio_card = CaptureAudioCard(self.settings)
        self.audio_card.changed.connect(lambda changes: self._update_settings(**changes))
        self.video_input.layout().insertWidget(self.video_input.layout().count() - 1, self.audio_card)
        self.effects = GameEffects(self.settings.stages)
        self.effects.changed.connect(self._apply_draft)
        self.models = ModelsSetup(config, game=True)
        self.models.setup_stopped.connect(self._models_changed)
        self.models.restart_requested.connect(self._restart)

        root = QWidget()
        layout = QVBoxLayout(root)
        body = QHBoxLayout()
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("forgeNavigation")
        self.sidebar.setFixedWidth(128)
        self.pages = QStackedWidget()
        for title, page in (
            ("Effects", self.effects),
            ("Video Input", self.video_input),
            ("Model Setup", self.models),
            ("Settings", self._settings_page()),
        ):
            self.sidebar.addItem(title)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        body.addWidget(self.sidebar)
        body.addWidget(self.pages, 1)
        layout.addLayout(body, 1)
        self.sidebar.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.sidebar.setCurrentRow(0)
        layout.addWidget(self._master_bar())
        self.setCentralWidget(root)

        self.models.open_settings_requested.connect(lambda: self.sidebar.setCurrentRow(3))
        self._app = QGuiApplication.instance()
        self._app.screenAdded.connect(self._screen_added)
        self._app.screenRemoved.connect(self._refresh_monitors)
        self._refresh_monitors()
        self.video_input.refresh()
        self._models_changed()

        self._refresh_timer = QTimer(self, interval=1000)
        self._refresh_timer.timeout.connect(self.video_input.refresh)
        self._refresh_timer.start()
        self._frame_timer = QTimer(self, interval=4)
        self._frame_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._frame_timer.timeout.connect(self._present)
        self._frame_timer.start()

    def _settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.monitor = ForgeChoiceRow("Display monitor")
        self.monitor.value_changed.connect(self._select_monitor)
        start_fullscreen = QCheckBox("Start in fullscreen")
        start_fullscreen.setChecked(self.settings.fullscreen)
        start_fullscreen.toggled.connect(lambda fullscreen: self._update_settings(fullscreen=fullscreen))
        self.fullscreen = QPushButton("Enter fullscreen")
        self.fullscreen.clicked.connect(lambda: self.live.set_fullscreen(not self.live.isFullScreen()))
        self.live.fullscreen_changed.connect(
            lambda active: self.fullscreen.setText("Exit fullscreen" if active else "Enter fullscreen")
        )
        framing = ForgeChoiceRow("Display framing", [(mode, mode) for mode in FRAMING_MODES])
        framing.set_value(self.settings.framing)
        framing.value_changed.connect(lambda mode: self._update_settings(framing=mode))
        aspect = ForgeChoiceRow("Input aspect ratio", [(ratio, ratio) for ratio in ASPECT_RATIOS])
        aspect.set_value(self.settings.aspect)
        aspect.value_changed.connect(lambda ratio: self._update_settings(aspect=ratio))
        split = QCheckBox("Before/After Split")
        split.setChecked(self.settings.split_enabled)
        split.toggled.connect(lambda enabled: self._update_settings(split_enabled=enabled))
        key = QLineEdit()
        key.setEchoMode(QLineEdit.EchoMode.Password)
        key.setPlaceholderText("NVIDIA NGC key for this session")
        key.setAccessibleName("NVIDIA NGC key")
        use_key = QPushButton("Use NGC key for this session")

        def apply_key() -> None:
            set_session_ngc_key(key.text())
            key.clear()
            self.models.refresh_ngc_key_status()

        use_key.clicked.connect(apply_key)
        for widget in (self.monitor, start_fullscreen, self.fullscreen, framing, aspect, split, key, use_key):
            layout.addWidget(widget)
        layout.addStretch()
        return page

    def _master_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("forgeMasterBar")
        layout = QVBoxLayout(bar)
        self.pipeline_status = QLabel()
        self.pipeline_status.setWordWrap(True)
        layout.addWidget(self.pipeline_status)
        self.recording_status = QLabel()
        self.recording_status.setWordWrap(True)
        self.recording_status.hide()
        layout.addWidget(self.recording_status)
        row = QHBoxLayout()
        self.record = QPushButton("Start Recording")
        self.record.clicked.connect(self._toggle_recording)
        self.hold_before = QPushButton("Hold Before")
        self.hold_before.pressed.connect(lambda: self._hold(True))
        self.hold_before.released.connect(lambda: self._hold(False))
        self.activate = QPushButton("Deactivate Pipeline")
        self.activate.clicked.connect(self._toggle_pipeline)
        show_live = QPushButton("Show Live Window")
        show_live.clicked.connect(lambda: self.live.open(self.live.isFullScreen()))
        for button in (self.hold_before, self.activate, self.record, show_live):
            row.addWidget(button)
        layout.addLayout(row)
        return bar

    def show_windows(self) -> None:
        self.show()
        self.live.open(self.settings.fullscreen)

    def _select_input(self, device, mode) -> None:
        self.pipeline.select_input(device, mode)
        self._sample_aspect = None
        self._input_mode = mode
        changes = {"device": device}
        if mode is not None:
            changes.update(mode_fourcc=mode.fourcc, mode_width=mode.width, mode_height=mode.height, mode_fps=mode.fps)
        self._update_settings(**changes)
        self._validate_draft()
        self._configure()

    def _select_sample(self, path: Path) -> None:
        self.pipeline.select_sample(path)
        self._sample_aspect = sample_aspect(path)
        self._input_mode = None
        self._validate_draft()
        self._configure()
        self._present()

    def _screen_added(self) -> None:
        self._refresh_monitors()

    def _refresh_monitors(self, removed: QScreen | None = None) -> None:
        screens = {screen.name(): screen for screen in self._app.screens() if screen is not removed}
        primary = self._app.primaryScreen()
        default = primary if primary in screens.values() else next(iter(screens.values()), None)
        self.monitor.set_choices([("Primary display", ""), *((name, name) for name in screens)])
        chosen = self.settings.monitor if self.settings.monitor in screens else ""
        self.monitor.set_value(chosen)
        screen = screens.get(chosen, default)
        if screen is not None and screen is not self._screen:
            self._screen = screen
            self.live.set_monitor(screen)

    def _select_monitor(self, name: str) -> None:
        self._update_settings(monitor=name)
        self._refresh_monitors()

    def _update_settings(self, **changes) -> None:
        settings = replace(self.settings, **changes)
        if settings != self.settings:
            self.settings = settings
            self._store.save(settings)
            self._configure()
            self._present()

    def _validate_draft(self) -> bool:
        mode = self.pipeline.snapshot().signal or self._input_mode
        self._validated_size = (mode.width, mode.height) if mode else None
        result = validate_chain(self.effects.stages, self._validated_size, self._unavailable)
        self.effects.show_validation(result, self._validated_size)
        return result.state != "Error"

    def _apply_draft(self, stages: tuple[Stage, ...]) -> None:
        if self._validate_draft():
            self._update_settings(effects=stages)

    def _models_changed(self) -> None:
        config = self.models.config
        cards = self.models.vfx_tab.cards_by_id
        unavailable = {}
        for kind, title in MODEL_NAMES.items():
            package = "vfx_frame_generation" if kind == "vfg" else "vfx_video_superres"
            if not is_feature_installed(config.paths, cards[package].spec, self.models.compute_capability):
                unavailable[kind] = f"Install {title} in Model Setup."
        if "vfg" not in unavailable and not frame_generation_available(config.paths.nvidia_dir, config.gpu_id):
            unavailable["vfg"] = "The selected GPU does not support Frame Generation."
        self._unavailable = unavailable
        self.effects.set_availability(unavailable)
        self._validate_draft()
        self._configure()
        self.pipeline.reload_effect()

    def _configure(self) -> None:
        settings = self.settings
        self.pipeline.configure(settings.stages if self._active else (), self._unavailable)
        self.audio.configure(self._audio_request())

    def _audio_request(self) -> AudioRequest:
        settings = self.settings
        return AudioRequest(
            settings.device, settings.audio_source, settings.audio_enabled and self.video_input.sample is None,
            settings.audio_volume, settings.audio_muted,
        )

    def _aspect(self, signal) -> float:
        if self.settings.aspect != "Auto":
            return ASPECT_VALUES[self.settings.aspect]
        if self._sample_aspect is not None:
            return self._sample_aspect
        return signal.width / signal.height if signal is not None else 16 / 9

    def _toggle_recording(self) -> None:
        view = self.pipeline.snapshot()
        if view.recording:
            self.pipeline.stop_recording()
        elif self.video_input.sample is None and view.signal is not None:
            self.pipeline.start_recording(self._samples_root, self._aspect(view.signal), self._audio_request())
        self._present()

    def _toggle_pipeline(self) -> None:
        self._active = not self._active
        self.activate.setText("Deactivate Pipeline" if self._active else "Activate Pipeline")
        self._configure()
        self._present()

    def _hold(self, enabled: bool) -> None:
        self._holding = enabled
        self._present()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.live and event.type() == QEvent.Type.Close and self._holding:
            self._hold(False)
        return super().eventFilter(watched, event)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate and getattr(self, "_holding", False):
            self._hold(False)
        return super().event(event)

    def _present(self) -> None:
        view = self.pipeline.snapshot()
        status = view.input_status
        sources, audio_status = self.audio.snapshot()
        self.audio_card.present(sources, audio_status, self.settings.audio_source)
        mode = view.signal or self._input_mode
        if mode and (mode.width, mode.height) != self._validated_size:
            self._validate_draft()
        if self.video_input.status.text() != status:
            self.video_input.status.setText(status)
        parameters = str(view.signal) if view.signal else ""
        if self.video_input.parameters.text() != parameters:
            self.video_input.parameters.setText(parameters)
        frame = view.original
        if not self._holding and self._active and view.processed is not None:
            frame = view.processed
        before = None
        if self.settings.split_enabled and self._active and not self._holding and view.processed is not None:
            before = view.comparison_original
        self.live.present(frame, self._aspect(view.signal), self.settings.framing, status, before=before)
        if self.recording_status.text() != view.recording_status:
            self.recording_status.setText(view.recording_status)
            self.recording_status.setVisible(bool(view.recording_status))
            if view.recording_status.startswith("Saved Game sample"):
                self.video_input.refresh()
        self.record.setText("Stop Recording" if view.recording else "Start Recording")
        self.record.setEnabled(
            view.recording_status != "Saving recording…" if view.recording
            else self.video_input.sample is None and view.signal is not None
        )
        self.video_input.source.setEnabled(not view.recording)
        self.video_input.device.setEnabled(not view.recording)
        self.video_input.pixel_format.setEnabled(not view.recording)
        self.video_input.resolution.setEnabled(not view.recording)
        self.video_input.rate.setEnabled(not view.recording)
        if self._holding:
            pipeline_status = "Original · Hold Before"
        elif not self._active:
            pipeline_status = "Pipeline inactive · Original"
        elif view.original is None:
            pipeline_status = f"Pipeline active · {status}"
        else:
            pipeline_status = f"Pipeline active · {view.effect_status}"
        if view.processed is not None and not self._holding:
            height, width = view.processed.shape[:2]
            pipeline_status += f" · {width}×{height}"
        if self.pipeline_status.text() != pipeline_status:
            self.pipeline_status.setText(pipeline_status)

    def _restart(self) -> None:
        self.restart_requested = True
        self.close()

    def closeEvent(self, event) -> None:
        if self.models.running:
            if not self._closing:
                self._closing = True
                self.models.setup_stopped.connect(self.close)
                self.models.cancel_setup()
            event.ignore()
            return
        self._frame_timer.stop()
        self._refresh_timer.stop()
        self.pipeline.close()
        self.audio.close()
        self.live.close()
        self.live.deleteLater()
        super().closeEvent(event)
