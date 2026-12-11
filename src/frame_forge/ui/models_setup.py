"""Modular model & NVIDIA Maxine SDK setup tabs with shared QProcess runner."""

from __future__ import annotations

import ctypes
import os
import re
import signal
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frame_forge.config import NGC_KEY_ENV_VARS, RuntimeConfig
from frame_forge.effects.base import EffectCapabilities
from frame_forge.effects.providers import Provider
from frame_forge.integrations.polyhaven import (
    SUPPORTED_HDRI_RESOLUTIONS,
    PolyHavenError,
    download_hdri,
    fetch_hdri_offer,
    is_offer_installed,
)
from frame_forge.models_catalog import (
    CPU_BACKGROUND_SPEC,
    SDK_CORES,
    STUDIO_COMPUTE_CAPABILITIES,
    FeaturePackageSpec,
    SdkCoreSpec,
    features_for_family,
    is_core_installed,
    is_feature_installed,
)
from frame_forge.ngc_credentials import (
    build_ngc_child_env,
    get_session_ngc_key,
    has_persisted_ngc_key,
    resolve_dotenv_path,
    resolve_ngc_keys,
)
from frame_forge.portable_model import DOWNLOAD_PROGRESS, SIZE, VERIFYING
from frame_forge.presets import list_available_relight_hdrs
from frame_forge.ui.i18n import tr
from frame_forge.ui.restart_dialog import prompt_restart

_AUTH_FAILURE_RE = re.compile(
    r"\b(401|403|unauthorized|forbidden)\b"
    r"|authenticat\w* failed"
    r"|invalid.*key"
    r"|failed to authenticate"
    r"|NGC request failed",
    re.IGNORECASE,
)


def cuda_device(index: int) -> tuple[str, tuple[int, int] | None]:
    """Resolve the same CUDA ordinal as the installer, including CUDA_VISIBLE_DEVICES."""
    try:
        cuda = ctypes.CDLL("libcuda.so.1")
        device = ctypes.c_int()
        major, minor = ctypes.c_int(), ctypes.c_int()
        name = ctypes.create_string_buffer(256)
        if (
            cuda.cuInit(0) == 0
            and cuda.cuDeviceGet(ctypes.byref(device), index) == 0
            and cuda.cuDeviceGetName(name, len(name), device) == 0
            and cuda.cuDeviceComputeCapability(ctypes.byref(major), ctypes.byref(minor), device) == 0
        ):
            return name.value.decode(errors="replace"), (major.value, minor.value)
    except (OSError, AttributeError):
        pass
    return "", None


def _label(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class FeatureCardWidget(QGroupBox):
    """Generic reusable card for any catalog FeaturePackageSpec (CPU, VFX, AR, AFX)."""

    def __init__(
        self,
        spec: FeaturePackageSpec,
        on_action: Callable[[FeaturePackageSpec], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(tr(spec.title), parent)
        self.spec = spec
        form = QFormLayout(self)
        self.status_label = _label()
        form.addRow(tr("Status:"), self.status_label)
        form.addRow(tr("Summary:"), _label(tr(spec.description)))

        notes: list[str] = []
        if spec.auto_dependencies:
            notes.append(
                tr("Auto-installs dependencies: {deps}").format(deps=", ".join(spec.auto_dependencies))
            )
        if not spec.pipeline_integrated:
            if spec.family == "afx":
                notes.append(tr("Preview · audio pipeline integration coming soon."))
            else:
                notes.append(tr("SDK feature downloadable — pipeline control coming soon."))
        if notes:
            self.note_label = _label(" · ".join(notes))
            form.addRow(tr("Integration:"), self.note_label)
        else:
            self.note_label = None

        self.action_button = QPushButton(self)
        self.action_button.clicked.connect(lambda: on_action(self.spec))
        form.addRow(self.action_button)

    def update_state(
        self,
        *,
        installed: bool,
        can_run: bool,
        busy: bool,
        custom_status: str | None = None,
        custom_button: str | None = None,
    ) -> None:
        if self.spec.family == "afx":
            self.status_label.setText(
                tr("Installed") if installed else tr("Preview (coming soon)")
            )
            self.action_button.setText(tr("Coming Soon"))
            self.action_button.setEnabled(False)
            return

        if custom_status is not None:
            self.status_label.setText(custom_status)
        else:
            self.status_label.setText(tr("Installed") if installed else tr("Not installed"))

        if custom_button is not None:
            self.action_button.setText(custom_button)
        else:
            self.action_button.setText(tr("Verify Feature") if installed else tr("Download Feature"))
        self.action_button.setEnabled(can_run and not busy)


class SdkCoreCardWidget(QGroupBox):
    """Generic reusable card for a Maxine SDK core (VFX, AR, AFX)."""

    def __init__(
        self,
        spec: SdkCoreSpec,
        *,
        on_install_recommended: Callable[[SdkCoreSpec], None],
        on_install_core: Callable[[SdkCoreSpec], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.spec = spec
        self._base_title = f"{tr(spec.title)} ({spec.version})"
        self.setTitle(self._base_title)

        form = QFormLayout(self)
        self.status_label = _label()
        form.addRow(tr("Status:"), self.status_label)
        form.addRow(tr("Package:"), _label(tr(spec.approx_size_label)))

        self.recommended_button: QPushButton | None = None
        if spec.pipeline_integrated:
            pack_label = (
                tr("Install / Verify Recommended VFX Pack")
                if spec.family == "vfx"
                else tr("Install / Verify Eye Contact (Recommended AR Pack)")
            )
            self.recommended_button = QPushButton(pack_label, self)
            self.recommended_button.clicked.connect(lambda: on_install_recommended(self.spec))
            form.addRow(self.recommended_button)

            self.core_button = QPushButton(tr("Install SDK Core Only"), self)
            self.core_button.clicked.connect(lambda: on_install_core(self.spec))
            form.addRow(self.core_button)
        else:
            self.core_button = QPushButton(tr("Audio SDK Provisioning Coming Soon"), self)
            self.core_button.setEnabled(False)
            form.addRow(self.core_button)

    def update_state(
        self,
        *,
        gpu_name: str,
        supported_gpu: bool,
        core_installed: bool,
        recommended_ready: bool,
        runtime_summary: str | None,
        can_run: bool,
        busy: bool,
    ) -> None:
        if gpu_name and supported_gpu:
            self.setTitle(f"{self._base_title} · {gpu_name}")
        else:
            self.setTitle(self._base_title)

        if not self.spec.pipeline_integrated:
            self.status_label.setText(
                tr("Installed") if core_installed else tr("Preview · local/nvidia/afxsdk prepared")
            )
            self.core_button.setEnabled(False)
            return

        if runtime_summary:
            self.status_label.setText(runtime_summary)
        else:
            self.status_label.setText(tr("Core installed") if core_installed else tr("Not installed"))

        self.core_button.setText(tr("Verify SDK Core") if core_installed else tr("Install SDK Core Only"))
        enabled = can_run and not busy
        self.core_button.setEnabled(enabled)
        if self.recommended_button is not None:
            if self.spec.family == "vfx":
                self.recommended_button.setText(
                    tr("Verify Recommended VFX Pack")
                    if recommended_ready
                    else tr("Install Recommended VFX Pack")
                )
            else:
                self.recommended_button.setText(
                    tr("Verify Eye Contact Pack")
                    if recommended_ready
                    else tr("Install Eye Contact Pack")
                )
            self.recommended_button.setEnabled(enabled)


class MaxineSdkTabWidget(QWidget):
    """Data-driven sub-tab instantiated for VFX, AR (Eye Contact), and AFX."""

    def __init__(
        self,
        core_spec: SdkCoreSpec,
        features: tuple[FeaturePackageSpec, ...],
        *,
        on_install_recommended: Callable[[SdkCoreSpec], None],
        on_install_core: Callable[[SdkCoreSpec], None],
        on_install_feature: Callable[[FeaturePackageSpec], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.core_spec = core_spec
        self.features = features
        layout = QVBoxLayout(self)

        self.notice_label = _label()
        self.notice_label.hide()
        layout.addWidget(self.notice_label)

        self.core_card = SdkCoreCardWidget(
            core_spec,
            on_install_recommended=on_install_recommended,
            on_install_core=on_install_core,
            parent=self,
        )
        layout.addWidget(self.core_card)

        self.feature_cards: dict[str, FeaturePackageSpec] = {}
        self.cards_by_id: dict[str, FeatureCardWidget] = {}

        recommended = [spec for spec in features if spec.recommended]
        additional = [spec for spec in features if not spec.recommended]

        self.recommended_group: QGroupBox | None = None
        if recommended:
            self.recommended_group = QGroupBox(tr("Recommended for Frame Forge"), self)
            rec_layout = QVBoxLayout(self.recommended_group)
            for spec in recommended:
                card = FeatureCardWidget(spec, on_install_feature, self.recommended_group)
                self.cards_by_id[spec.id] = card
                rec_layout.addWidget(card)
            layout.addWidget(self.recommended_group)

        self.additional_toggle: QPushButton | None = None
        self.additional_group: QGroupBox | None = None
        if additional:
            group_title = (
                tr("Additional SDK Features (Downloadable · Pipeline Controls Coming Soon)")
                if recommended
                else tr("Planned Maxine Audio Effects Catalog")
            )
            self.additional_group = QGroupBox(group_title, self)
            add_layout = QVBoxLayout(self.additional_group)
            for spec in additional:
                card = FeatureCardWidget(spec, on_install_feature, self.additional_group)
                self.cards_by_id[spec.id] = card
                add_layout.addWidget(card)

            if recommended:
                self._additional_count = len(additional)
                self.additional_toggle = QPushButton(self)
                self.additional_toggle.setCheckable(True)
                self.additional_toggle.toggled.connect(self._toggle_additional)
                layout.addWidget(self.additional_toggle)
                self._toggle_additional(False)
            layout.addWidget(self.additional_group)

        layout.addStretch(1)

    def _toggle_additional(self, expanded: bool) -> None:
        if self.additional_group is not None:
            self.additional_group.setVisible(expanded)
        if self.additional_toggle is not None:
            label = (
                tr("Hide Additional SDK Features ({count})")
                if expanded
                else tr("Show Additional SDK Features ({count})")
            )
            self.additional_toggle.setText(label.format(count=self._additional_count))


class ModelsSetup(QWidget):
    setup_stopped = Signal()
    cpu_model_verified = Signal()
    restart_requested = Signal()
    open_settings_requested = Signal()
    hdri_installed = Signal(str)

    def __init__(self, config: RuntimeConfig) -> None:
        super().__init__()
        self.config = config
        paths = config.paths
        root = paths.portable_root
        self.env_file = resolve_dotenv_path(paths)
        packaged = Path(__file__).resolve().parents[1] / "scripts/setup_nvidia_local.sh"
        checkout_script = root / "scripts/setup_nvidia_local.sh" if root else None
        self.script = checkout_script if checkout_script and checkout_script.is_file() else packaged
        self.gpu, self.compute_capability = cuda_device(config.gpu_id)
        self._all_ngc_keys: tuple[str, ...] = ()
        self._pending_ngc_keys: list[str] = []
        self._current_nvidia_args: list[str] = []
        self._attempt_output: list[str] = []
        self._target_cores: str = ""
        self._retry_pending = False
        self._cancel_requested = False
        self._portable_setup = False
        self._caps = EffectCapabilities(False, False)

        self.process = QProcess(self)
        self.process.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_log)
        self.process.started.connect(self._on_started)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)

        layout = QVBoxLayout(self)

        # Compact NGC Key Status Row (managed in Settings tab per BL-0085 / BL-0086)
        self.ngc_key_box = QGroupBox(tr("NVIDIA NGC Access"))
        ngc_row = QHBoxLayout(self.ngc_key_box)
        self.ngc_key_status_label = _label()
        ngc_row.addWidget(self.ngc_key_status_label, 1)
        self.configure_key_button = QPushButton(tr("Configure NGC Key in Settings…"))
        self.configure_key_button.clicked.connect(self.open_settings_requested)
        ngc_row.addWidget(self.configure_key_button)
        layout.addWidget(self.ngc_key_box)

        license_base = "https://www.nvidia.com/en-us/agreements/enterprise-software/"
        community_pdf = (
            "https://www.nvidia.com/content/dam/en-zz/Solutions/license-agreements/"
            "enterprise-software/NVIDIA-Models-Community-License-2025-04-15-FINAL.pdf"
        )
        terms = [
            (tr("NGC Terms of Use"), "https://ngc.nvidia.com/legal/terms"),
            (tr("Software License Agreement"), license_base + "nvidia-software-license-agreement/"),
            (tr("AI Product Terms"), license_base + "product-specific-terms-for-ai-products/"),
            (tr("VFX Model License"), license_base + "nvidia-open-model-license/"),
            (tr("AR Model License"), community_pdf),
        ]
        links = QLabel(" · ".join(f'<a href="{url}">{label}</a>' for label, url in terms))
        links.setOpenExternalLinks(True)
        links.setWordWrap(True)
        layout.addWidget(links)
        self.nvidia_consent = QCheckBox(tr("I accept the applicable NVIDIA terms for this session."))
        layout.addWidget(self.nvidia_consent)

        # 4 Reusable Sub-Tabs
        self.subtabs = QTabWidget(self)
        self.base_tab = self._build_base_hdris_tab()
        self.subtabs.addTab(self.base_tab, tr("Base && HDRIs"))

        self.sdk_tabs: dict[str, MaxineSdkTabWidget] = {}
        for family, tab_label in (
            ("vfx", tr("Video Effects (VFX)")),
            ("ar", tr("Eye Contact && AR")),
            ("afx", tr("Audio Effects (AFX)")),
        ):
            sdk_tab = MaxineSdkTabWidget(
                SDK_CORES[family],
                features_for_family(family),
                on_install_recommended=self._start_recommended_pack,
                on_install_core=self._start_core_only,
                on_install_feature=self._on_feature_action,
                parent=self.subtabs,
            )
            self.sdk_tabs[family] = sdk_tab
            self.subtabs.addTab(sdk_tab, tab_label)
        self.vfx_tab = self.sdk_tabs["vfx"]
        self.ar_tab = self.sdk_tabs["ar"]
        self.afx_tab = self.sdk_tabs["afx"]
        layout.addWidget(self.subtabs)

        # Shared Setup Footer (Restart / Cancel / Status / Progress / Log)
        self.restart = QPushButton(tr("Restart Frame Forge now"), self)
        self.restart.clicked.connect(self.restart_requested)
        self.restart.hide()
        layout.addWidget(self.restart)

        self.cancel = QPushButton(tr("Cancel setup"), self)
        self.cancel.clicked.connect(self.cancel_setup)
        self.cancel.setVisible(False)
        layout.addWidget(self.cancel)

        self.status = _label()
        layout.addWidget(self.status)

        self.progress = QProgressBar(self)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        self.log_toggle = QPushButton(tr("Show setup log"), self)
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(self._toggle_log)
        layout.addWidget(self.log_toggle)

        self.log = QPlainTextEdit(self)
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        self.log.hide()
        layout.addWidget(self.log)
        layout.addStretch()

        self.refresh_ngc_key_status()
        self.set_capabilities(self._caps)

    def _build_base_hdris_tab(self) -> QWidget:
        tab = QWidget()
        vbox = QVBoxLayout(tab)
        vbox.addWidget(
            _label(tr("Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation."))
        )

        self.cpu_feature_card = FeatureCardWidget(CPU_BACKGROUND_SPEC, self._on_feature_action, tab)
        # Keep ergonomic aliases for CPU pack controls
        self.cpu_card = self.cpu_feature_card
        self.cpu_status = self.cpu_feature_card.status_label
        self.portable = self.cpu_feature_card.action_button
        vbox.addWidget(self.cpu_feature_card)

        self.hdri_card = QGroupBox(tr("Poly Haven CC0 Lighting Environments (HDRIs)"), tab)
        hdri_form = QFormLayout(self.hdri_card)
        self.hdri_status_label = _label()
        hdri_form.addRow(tr("Installed:"), self.hdri_status_label)

        ph_row = QWidget(self.hdri_card)
        ph_layout = QHBoxLayout(ph_row)
        ph_layout.setContentsMargins(0, 0, 0, 0)
        ph_layout.setSpacing(6)
        self.polyhaven_id_input = QLineEdit(ph_row)
        self.polyhaven_id_input.setClearButtonEnabled(True)
        self.polyhaven_id_input.setPlaceholderText(tr("Asset ID or polyhaven.com/a/… link"))
        self.polyhaven_id_input.returnPressed.connect(self._on_fetch_polyhaven_hdri)
        ph_layout.addWidget(self.polyhaven_id_input, 1)

        self.polyhaven_res_combo = QComboBox(ph_row)
        for res in SUPPORTED_HDRI_RESOLUTIONS:
            self.polyhaven_res_combo.addItem(res.upper(), res)
        ph_layout.addWidget(self.polyhaven_res_combo)

        self.polyhaven_fetch_button = QPushButton(tr("Fetch HDRI…"), ph_row)
        self.polyhaven_fetch_button.clicked.connect(self._on_fetch_polyhaven_hdri)
        ph_layout.addWidget(self.polyhaven_fetch_button)
        hdri_form.addRow(tr("Add HDRI:"), ph_row)

        attribution = QLabel(tr('CC0 1.0 environments powered by <a href="https://polyhaven.com">Poly Haven</a>'))
        attribution.setTextFormat(Qt.TextFormat.RichText)
        attribution.setOpenExternalLinks(True)
        hdri_form.addRow("", attribution)
        vbox.addWidget(self.hdri_card)
        vbox.addStretch(1)
        self.refresh_hdri_status()
        return tab

    def refresh_hdri_status(self) -> None:
        paths = self.config.paths
        choices = list_available_relight_hdrs(paths.vfxsdk_dir / "hdr")
        choices.update(list_available_relight_hdrs(paths.hdr_dir))
        if choices:
            self.hdri_status_label.setText(
                tr("{count} HDRI environment(s) available locally").format(count=len(choices))
            )
        else:
            self.hdri_status_label.setText(
                tr("No local HDRIs installed yet (1K defaults install with Recommended VFX Pack).")
            )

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
            QMessageBox.warning(
                self,
                tr("Poly Haven HDRI"),
                tr("Could not download Poly Haven HDRI:\n{error}").format(error=str(exc)),
            )
            return
        finally:
            QApplication.restoreOverrideCursor()

        if not already_installed:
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
                QMessageBox.warning(
                    self,
                    tr("Poly Haven HDRI"),
                    tr("Could not download Poly Haven HDRI:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                QApplication.restoreOverrideCursor()

        self.polyhaven_id_input.clear()
        self.refresh_hdri_status()
        self.hdri_installed.emit(offer.choice_slug)

    def _toggle_log(self, show: bool) -> None:
        self.log.setVisible(show)
        self.log_toggle.setText(tr("Hide setup log") if show else tr("Show setup log"))

    def refresh_ngc_key_status(self) -> None:
        """Refresh the compact NGC credential indicator when updated from Settings."""
        session_active = get_session_ngc_key() is not None
        persisted = has_persisted_ngc_key(self.env_file)
        try:
            resolved = resolve_ngc_keys(self.env_file)
        except (OSError, UnicodeError):
            resolved = ()

        if session_active and persisted:
            summary = tr("NGC API key: Active for this session (UI) · saved across restarts (.env)")
        elif session_active:
            summary = tr("NGC API key: Active for this session (UI)")
        elif persisted and resolved:
            summary = tr("NGC API key: Configured (.env)")
        elif resolved:
            summary = tr("NGC API key: Configured (environment)")
        else:
            summary = tr("NGC API key: Not configured — open Settings to enter a free NGC key")
        self.ngc_key_status_label.setText(summary)
        self.refresh_catalog_states()

    @property
    def _supported_gpu(self) -> bool:
        return bool(self.gpu and self.compute_capability in STUDIO_COMPUTE_CAPABILITIES)

    def _can_setup_nvidia(self) -> bool:
        return self._supported_gpu and self.script.is_file()

    @property
    def _gpu_background(self) -> bool:
        return self._caps.vfx_blur_available or self._caps.background_provider in (
            Provider.NVIDIA_VFX,
            Provider.TENSORRT_MODNET,
        )

    def set_capabilities(self, caps: EffectCapabilities) -> None:
        self._caps = caps
        self.refresh_catalog_states()

    def refresh_catalog_states(self) -> None:
        paths = self.config.paths
        caps = self._caps
        busy = self.running
        can_nvidia = self._can_setup_nvidia()

        # 1. CPU / Base Card
        cpu_installed = is_feature_installed(paths, CPU_BACKGROUND_SPEC, self.compute_capability)
        if caps.blur_available and caps.background_provider == Provider.PORTABLE_CPU_ONNX:
            cpu_status = tr("Ready on CPU")
        elif cpu_installed:
            cpu_status = (
                tr("Installed (GPU preferred)")
                if self._gpu_background
                else tr("Installed · verify model")
            )
        else:
            cpu_status = tr("Not installed · ~6 MB download")
        cpu_btn = (
            tr("Verify CPU Background Model")
            if cpu_installed
            else tr("Download CPU Background Model")
        )
        self.cpu_feature_card.update_state(
            installed=cpu_installed,
            can_run=True,
            busy=busy,
            custom_status=cpu_status,
            custom_button=cpu_btn,
        )
        self.refresh_hdri_status()

        # 2. Maxine SDK Sub-Tabs (VFX, AR, AFX)
        for family, sdk_tab in self.sdk_tabs.items():
            core_spec = sdk_tab.core_spec
            core_ok = is_core_installed(paths, core_spec)

            if not core_spec.pipeline_integrated:
                sdk_tab.notice_label.setText(
                    tr(
                        "Preview catalog: local/nvidia/afxsdk is prepared in the native folder layout. "
                        "Audio pipeline integration is planned for a future update."
                    )
                )
                sdk_tab.notice_label.show()
            elif not self._supported_gpu:
                sdk_tab.notice_label.setText(
                    tr(
                        "Not available on this device (no supported NVIDIA RTX GPU detected). "
                        "Use the Base & HDRIs tab for CPU background effects."
                    )
                )
                sdk_tab.notice_label.show()
            elif not self.script.is_file():
                sdk_tab.notice_label.setText(tr("Setup script missing from this installation."))
                sdk_tab.notice_label.show()
            else:
                sdk_tab.notice_label.hide()

            rec_specs = [s for s in sdk_tab.features if s.recommended]
            rec_installed = bool(rec_specs) and all(
                is_feature_installed(paths, s, self.compute_capability) for s in rec_specs
            )

            runtime_summary: str | None = None
            if family == "vfx" and self._supported_gpu:
                if self._gpu_background and caps.relighting_available:
                    runtime_summary = tr("Ready · GPU Background & AI Relighting active")
                elif self._gpu_background or caps.relighting_available:
                    runtime_summary = tr(
                        "GPU Background: {background} · AI Relighting: {relighting}"
                    ).format(
                        background=tr("ready") if self._gpu_background else tr("missing"),
                        relighting=tr("ready") if caps.relighting_available else tr("missing"),
                    )
                elif rec_installed:
                    runtime_summary = tr("Installed on disk · restart required to activate")
            elif family == "ar" and self._supported_gpu:
                if caps.eye_contact_available:
                    runtime_summary = tr("Ready · Eye Contact active")
                elif rec_installed:
                    runtime_summary = tr("Installed on disk · restart required to activate")

            sdk_tab.core_card.update_state(
                gpu_name=self.gpu,
                supported_gpu=self._supported_gpu,
                core_installed=core_ok,
                recommended_ready=rec_installed,
                runtime_summary=runtime_summary,
                can_run=can_nvidia,
                busy=busy,
            )

            for spec in sdk_tab.features:
                card = sdk_tab.cards_by_id[spec.id]
                feat_ok = is_feature_installed(paths, spec, self.compute_capability)
                card.update_state(installed=feat_ok, can_run=can_nvidia, busy=busy)

    def _on_feature_action(self, spec: FeaturePackageSpec) -> None:
        if spec.family == "cpu":
            self._start_portable()
        elif spec.family in ("vfx", "ar") and spec.ngc_feature_id:
            self._run_nvidia_setup(cores=spec.family, features_arg=spec.ngc_feature_id)

    def _start_recommended_pack(self, core_spec: SdkCoreSpec) -> None:
        if core_spec.family in ("vfx", "ar"):
            self._run_nvidia_setup(cores=core_spec.family, features_arg="recommended")

    def _start_core_only(self, core_spec: SdkCoreSpec) -> None:
        if core_spec.family in ("vfx", "ar"):
            self._run_nvidia_setup(cores=core_spec.family, features_arg="none")

    def _start_portable(self) -> None:
        if self.running:
            return
        self._portable_setup = True
        self._target_cores = ""
        self._begin_setup(tr("Checking the CPU background model…"))
        self.process.setProcessEnvironment(QProcessEnvironment.systemEnvironment())
        self.process.start(
            sys.executable,
            ["-m", "frame_forge.portable_model", str(self.config.paths.local_dir)],
        )

    def _run_nvidia_setup(self, *, cores: str, features_arg: str) -> None:
        if self.running or not self._can_setup_nvidia():
            return
        try:
            candidates = resolve_ngc_keys(self.env_file)
        except (OSError, UnicodeError):
            self.status.setText(tr("Could not read NGC credentials from .env."))
            return

        if not self.nvidia_consent.isChecked():
            self.status.setText(tr("Review and accept the NVIDIA terms above to start NVIDIA setup."))
            self.nvidia_consent.setFocus()
            return

        args = [str(self.script)]
        if self.env_file.is_file():
            args.extend(["--env-file", str(self.env_file)])
        args.extend(["--accept-nvidia-eula", "--install-ngc-cli", "--from-gui", "--cores", cores])
        if cores == "vfx":
            args.extend(["--vfx-features", features_arg])
        elif cores == "ar":
            args.extend(["--ar-features", features_arg])

        self._portable_setup = False
        self._target_cores = cores
        self._all_ngc_keys = candidates
        self._pending_ngc_keys = list(candidates)
        self._current_nvidia_args = args
        self._begin_setup(
            tr("Checking NVIDIA files. Downloads and model provisioning can take several minutes.")
        )
        self._launch_nvidia_attempt()

    def _launch_nvidia_attempt(self) -> None:
        self._retry_pending = False
        if self._cancel_requested:
            self._idle(tr("Setup canceled. You can try again."))
            return

        env = QProcessEnvironment.systemEnvironment()
        for name in NGC_KEY_ENV_VARS:
            env.remove(name)
        active_key = self._pending_ngc_keys[0] if self._pending_ngc_keys else ""
        if active_key:
            for name, value in build_ngc_child_env(active_key, {}).items():
                env.insert(name, value)
        env.insert("FRAME_FORGE_LOCAL_DIR", str(self.config.paths.local_dir))
        env.insert("FRAME_FORGE_GPU_ID", str(self.config.gpu_id))
        self._attempt_output.clear()
        self.process.setProcessEnvironment(env)
        self.process.start("bash", self._current_nvidia_args)

    def _begin_setup(self, message: str) -> None:
        self.log_toggle.setChecked(False)
        self.log.clear()
        self.cancel.setEnabled(True)
        self.cancel.setVisible(True)
        self.status.setText(message)
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)
        self.refresh_catalog_states()

    @property
    def running(self) -> bool:
        return self._retry_pending or self.process.state() != QProcess.ProcessState.NotRunning

    def cancel_setup(self) -> None:
        if not self.running or self._cancel_requested:
            return
        self._cancel_requested = True
        self.cancel.setEnabled(False)
        self.status.setText(tr("Stopping setup…"))
        if self.process.state() == QProcess.ProcessState.Running:
            self._terminate()

    def _terminate(self) -> None:
        pid = self.process.processId()
        if pid:
            try:
                os.killpg(pid, signal.SIGTERM)
            except ProcessLookupError:
                return
            QTimer.singleShot(3000, self, lambda: self._kill_if_running(pid))

    def _on_started(self) -> None:
        if self._cancel_requested:
            self._terminate()
            return
        if not self._portable_setup:
            active_key = self._pending_ngc_keys[0] if self._pending_ngc_keys else ""
            self.process.write(f"{active_key}\n".encode())
            self.process.closeWriteChannel()

    def _kill_if_running(self, pid: int) -> None:
        if self.process.processId() == pid:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def _read_log(self, final: bool = False) -> None:
        while self.process.canReadLine() or (final and self.process.bytesAvailable()):
            line = bytes(self.process.readLine()).decode(errors="replace").rstrip()
            if self._portable_setup and self._read_progress(line):
                continue
            for key in sorted(self._all_ngc_keys, key=len, reverse=True):
                if key:
                    line = line.replace(key, "[redacted]")
            self._attempt_output.append(line)
            self.log.appendPlainText(line)
            if (
                not self._portable_setup
                and not self._cancel_requested
                and line.startswith(("[", "Downloading ", "Still downloading "))
            ):
                self.status.setText(line)

    def _read_progress(self, line: str) -> bool:
        if line.startswith(DOWNLOAD_PROGRESS):
            downloaded = line.removeprefix(DOWNLOAD_PROGRESS)
            if not self._cancel_requested and re.fullmatch(r"[0-9]{1,7}", downloaded):
                self.status.setText(tr("Downloading the CPU background model…"))
                self.progress.setRange(0, SIZE)
                self.progress.setValue(int(downloaded))
            return True
        if line == VERIFYING:
            if not self._cancel_requested:
                self.status.setText(tr("Verifying and saving the CPU background model…"))
                self.progress.setRange(0, 0)
            return True
        return False

    def _error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            error_message = self.process.errorString()
            self.log.appendPlainText(error_message)
            self.log_toggle.setChecked(True)
            self._idle(tr("Could not start setup: ") + error_message)

    def _target_already_active(self) -> bool:
        if self._target_cores == "ar":
            return bool(self._caps.eye_contact_available)
        if self._target_cores == "vfx":
            return bool(self._gpu_background and self._caps.relighting_available)
        return bool(
            self._caps.eye_contact_available
            and self._gpu_background
            and self._caps.relighting_available
        )

    def _finished(self, code: int, exit_status: QProcess.ExitStatus) -> None:
        self._read_log(final=True)
        if self._cancel_requested:
            self._idle(tr("Setup canceled. You can try again."))
            return

        failed = code != 0 or exit_status != QProcess.ExitStatus.NormalExit
        if (
            failed
            and not self._portable_setup
            and len(self._pending_ngc_keys) > 1
            and _AUTH_FAILURE_RE.search("\n".join(self._attempt_output))
        ):
            self._pending_ngc_keys.pop(0)
            retry_note = tr("Primary NGC key failed authentication; retrying with alternate key…")
            self.log.appendPlainText(retry_note)
            self.status.setText(retry_note)
            self._retry_pending = True
            QTimer.singleShot(0, self._launch_nvidia_attempt)
            return

        if failed:
            self.log_toggle.setChecked(True)
            self._idle(tr("Setup failed (exit {code}). See the setup log for details.").format(code=code))
            return

        if self._portable_setup:
            self.cpu_model_verified.emit()
            self.set_capabilities(self._caps)
            if self._gpu_background:
                message = tr(
                    "CPU background model verified. Frame Forge is using your GPU for the Background Effect."
                )
            elif self._caps.blur_available and self._caps.background_provider == Provider.PORTABLE_CPU_ONNX:
                message = tr(
                    "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right away."
                )
            else:
                message = tr("CPU background model verified but could not be loaded.")
            self._idle(message)
            return

        if self._target_already_active():
            self._idle(tr("Files verified."))
        else:
            self.restart.show()
            self._idle(tr("NVIDIA models verified. Restart Frame Forge to activate the effects."))
            reason = tr(
                "NVIDIA models are verified. Restart Frame Forge now to activate newly installed effects?"
            )
            if prompt_restart(self, reason):
                self.restart_requested.emit()

    def _idle(self, status: str) -> None:
        self._all_ngc_keys = ()
        self._pending_ngc_keys.clear()
        self._current_nvidia_args.clear()
        self._attempt_output.clear()
        self._retry_pending = False
        self._cancel_requested = False
        self._portable_setup = False
        self.status.setText(status)
        self.cancel.setVisible(False)
        self.progress.setVisible(False)
        self.refresh_catalog_states()
        self.setup_stopped.emit()
