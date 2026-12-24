"""Modular model & NVIDIA Maxine SDK setup tabs with shared QProcess runner."""

from __future__ import annotations

import logging
import os
import re
import signal
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from frame_forge.afx_status import AfxDenoiserState, detect_afx_denoiser
from frame_forge.config import NGC_KEY_ENV_VARS, RuntimeConfig
from frame_forge.devices.cuda import cuda_device
from frame_forge.effects.base import EffectCapabilities
from frame_forge.effects.providers import Provider
from frame_forge.logger import get_logger
from frame_forge.models_catalog import (
    CPU_BACKGROUND_SPEC,
    SDK_CORES,
    FeaturePackageSpec,
    SdkCoreSpec,
    features_for_family,
    format_sm,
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
from frame_forge.ngc_output import safe_ngc_output
from frame_forge.ngc_updates import (
    NgcSdkRelease,
    NgcUpdateCheckError,
    SdkFamilyUpdateReport,
    check_sdk_updates,
)
from frame_forge.portable_model import DOWNLOAD_PROGRESS, SIZE, VERIFYING
from frame_forge.sdk_lifecycle import (
    InstalledSdkVersion,
    active_sdk_version,
    delete_inactive_sdk_version,
    directory_tree_bytes,
    format_byte_size,
    list_installed_sdk_versions,
    migrate_legacy_sdk_layout,
    switch_active_sdk_version,
    version_gte,
    version_sort_key,
)
from frame_forge.ui.i18n import tr
from frame_forge.ui.polyhaven_card import PolyHavenHdriCard
from frame_forge.ui.restart_dialog import prompt_restart

_AUTH_FAILURE_RE = re.compile(
    r"\b(401|403|unauthorized|forbidden)\b"
    r"|authenticat\w* failed"
    r"|invalid.*key"
    r"|failed to authenticate"
    r"|NGC request failed",
    re.IGNORECASE,
)


def _label(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _afx_denoiser_summary(state: AfxDenoiserState) -> str:
    match state:
        case AfxDenoiserState.GPU_UNAVAILABLE | AfxDenoiserState.GPU_UNSUPPORTED:
            return tr("Requires a supported CUDA GPU")
        case AfxDenoiserState.CORE_MISSING:
            return tr("AFX SDK Core required")
        case AfxDenoiserState.DENOISER_MISSING:
            return tr("48 kHz denoiser model or feature files missing")
        case AfxDenoiserState.READY_ON_DISK:
            return tr("Ready on disk")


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
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.status_label = _label()
        form.addRow(tr("Status:"), self.status_label)
        form.addRow(tr("Summary:"), _label(tr(spec.description)))

        notes: list[str] = []
        if spec.auto_dependencies:
            notes.append(
                tr("Auto-installs dependencies: {deps}").format(deps=", ".join(spec.auto_dependencies))
            )
        if not spec.pipeline_integrated:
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
        if custom_status is not None:
            self.status_label.setText(custom_status)
        else:
            self.status_label.setText(tr("Installed") if installed else tr("Not installed"))

        if custom_button is not None:
            self.action_button.setText(custom_button)
        else:
            self.action_button.setText(tr("Verify Feature") if installed else tr("Download Feature"))
        self.action_button.setEnabled(can_run and not busy)


class _UpdateCheckBridge(QObject):
    """Thread-safe signal relay for background NGC update checks."""

    completed = Signal(int, object, str)


class SdkCoreCardWidget(QGroupBox):
    """Generic reusable card for a Maxine SDK core (VFX, AR, AFX) with side-by-side lifecycle controls."""

    def __init__(
        self,
        spec: SdkCoreSpec,
        *,
        on_install_recommended: Callable[[SdkCoreSpec], None] | None,
        on_install_core: Callable[[SdkCoreSpec], None],
        on_install_version: Callable[[SdkCoreSpec, str], None],
        on_switch_version: Callable[[SdkCoreSpec, str], None],
        on_delete_version: Callable[[SdkCoreSpec, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.spec = spec
        self._installed_versions: tuple[InstalledSdkVersion, ...] = ()
        self._update_report: SdkFamilyUpdateReport | None = None
        self.setTitle(f"{tr(spec.title)} ({spec.version})")

        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.status_label = _label()
        form.addRow(tr("Status:"), self.status_label)
        form.addRow(tr("Package:"), _label(tr(spec.approx_size_label)))
        self.versions_label = _label()
        form.addRow(tr("Versions:"), self.versions_label)
        self.ngc_status_label = _label()
        form.addRow(tr("NGC Catalog:"), self.ngc_status_label)
        form.setRowVisible(self.ngc_status_label, False)
        self.gpu_label = _label()
        form.addRow("GPU:", self.gpu_label)
        form.setRowVisible(self.gpu_label, False)

        # NGC Upgrade / Side-by-Side Install Row (populated after Check for SDK Updates)
        self.ngc_row = QWidget(self)
        ngc_hbox = QHBoxLayout(self.ngc_row)
        ngc_hbox.setContentsMargins(0, 0, 0, 0)
        self.ngc_version_combo = QComboBox(self.ngc_row)
        self.ngc_version_combo.currentIndexChanged.connect(self._refresh_ngc_action_button)
        self.upgrade_button = QPushButton(tr("Upgrade Side-by-Side"), self.ngc_row)
        self.upgrade_button.clicked.connect(self._trigger_ngc_version_action)
        ngc_hbox.addWidget(self.ngc_version_combo, 1)
        ngc_hbox.addWidget(self.upgrade_button)
        form.addRow(tr("NGC Release:"), self.ngc_row)
        form.setRowVisible(self.ngc_row, False)

        # Local Offline Versions Row (0s Offline Rollback / Switch & Manual Delete of Inactive)
        self.local_row = QWidget(self)
        local_hbox = QHBoxLayout(self.local_row)
        local_hbox.setContentsMargins(0, 0, 0, 0)
        self.local_version_combo = QComboBox(self.local_row)
        self.local_version_combo.currentIndexChanged.connect(self._refresh_local_action_buttons)
        self.switch_version_button = QPushButton(tr("Switch Offline"), self.local_row)
        self.switch_version_button.setToolTip(
            tr("Switch active SDK symlink to the selected offline version (no internet required).")
        )
        self.switch_version_button.clicked.connect(self._trigger_switch_local)
        self.delete_version_button = QPushButton(tr("Delete Inactive…"), self.local_row)
        self.delete_version_button.clicked.connect(self._trigger_delete_local)
        local_hbox.addWidget(self.local_version_combo, 1)
        local_hbox.addWidget(self.switch_version_button)
        local_hbox.addWidget(self.delete_version_button)
        form.addRow(tr("Offline Copies:"), self.local_row)
        form.setRowVisible(self.local_row, False)

        self._on_install_version = on_install_version
        self._on_switch_version = on_switch_version
        self._on_delete_version = on_delete_version
        self._can_run = False
        self._busy = False

        self.recommended_button: QPushButton | None = None
        if spec.pipeline_integrated and on_install_recommended is not None:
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

    def _selected_ngc_release(self) -> NgcSdkRelease | None:
        idx = self.ngc_version_combo.currentIndex()
        if idx < 0:
            return None
        data = self.ngc_version_combo.itemData(idx)
        return data if isinstance(data, NgcSdkRelease) else None

    def _selected_local_version(self) -> InstalledSdkVersion | None:
        idx = self.local_version_combo.currentIndex()
        if idx < 0:
            return None
        data = self.local_version_combo.itemData(idx)
        return data if isinstance(data, InstalledSdkVersion) else None

    def _trigger_ngc_version_action(self) -> None:
        rel = self._selected_ngc_release()
        if rel is None:
            return
        local_map = {item.version: item for item in self._installed_versions}
        local_match = local_map.get(rel.version)
        if local_match is not None and not local_match.is_active:
            self._on_switch_version(self.spec, rel.version)
        elif local_match is None:
            self._on_install_version(self.spec, rel.version)

    def _trigger_switch_local(self) -> None:
        selected = self._selected_local_version()
        if selected is not None and not selected.is_active:
            self._on_switch_version(self.spec, selected.version)

    def _trigger_delete_local(self) -> None:
        selected = self._selected_local_version()
        if selected is not None and not selected.is_active:
            self._on_delete_version(self.spec, selected.version)

    def _refresh_ngc_action_button(self) -> None:
        rel = self._selected_ngc_release()
        if rel is None:
            self.upgrade_button.setEnabled(False)
            return
        local_map = {item.version: item for item in self._installed_versions}
        active_ver = next((i.version for i in self._installed_versions if i.is_active), None)
        local_match = local_map.get(rel.version)

        if local_match is not None and local_match.is_active:
            self.upgrade_button.setText(tr("Active ({version})").format(version=rel.version))
            self.upgrade_button.setEnabled(False)
        elif local_match is not None:
            self.upgrade_button.setText(
                tr("Switch Offline to {version}").format(version=rel.version)
            )
            self.upgrade_button.setEnabled(not self._busy)
        elif active_ver and version_sort_key(rel.version) > version_sort_key(active_ver):
            self.upgrade_button.setText(
                tr("Upgrade Side-by-Side to {version}").format(version=rel.version)
            )
            self.upgrade_button.setEnabled(self._can_run and not self._busy)
        else:
            self.upgrade_button.setText(
                tr("Install {version} Side-by-Side").format(version=rel.version)
            )
            self.upgrade_button.setEnabled(self._can_run and not self._busy)

    def _refresh_local_action_buttons(self) -> None:
        selected = self._selected_local_version()
        is_inactive = selected is not None and not selected.is_active
        self.switch_version_button.setEnabled(bool(is_inactive and not self._busy))
        self.delete_version_button.setEnabled(bool(is_inactive and not self._busy))
        if selected is not None and selected.is_active:
            tip = tr("Active SDK version cannot be deleted. Switch to another local version first.")
        else:
            tip = tr("Manually delete this inactive local SDK version after confirmation.")
        self.delete_version_button.setToolTip(tip)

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
        active_version: str | None = None,
        installed_versions: tuple[InstalledSdkVersion, ...] = (),
        update_report: SdkFamilyUpdateReport | None = None,
    ) -> None:
        self._can_run = can_run
        self._busy = busy
        self._installed_versions = installed_versions
        self._update_report = update_report

        tested_up_to = self.spec.tested_up_to or self.spec.version
        shown_ver = active_version or tested_up_to
        self.setTitle(f"{tr(self.spec.title)} ({shown_ver})")

        self.gpu_label.setText(gpu_name if supported_gpu else "")
        form: QFormLayout = self.layout()  # type: ignore[assignment]
        form.setRowVisible(self.gpu_label, bool(gpu_name and supported_gpu))

        if runtime_summary:
            self.status_label.setText(runtime_summary)
        else:
            self.status_label.setText(tr("Core installed") if core_installed else tr("Not installed"))

        # Versions overview line
        if installed_versions:
            parts = [
                f"{item.version} ({tr('active')})" if item.is_active else f"{item.version} ({tr('offline')})"
                for item in installed_versions
            ]
            ver_text = (
                tr("Local: {versions} · Frame Forge tested up to {tested}").format(
                    versions=", ".join(parts),
                    tested=tested_up_to,
                )
            )
        else:
            ver_text = tr("No local version installed · Frame Forge tested up to {tested}").format(
                tested=tested_up_to
            )
        self.versions_label.setText(ver_text)

        # NGC Update Check Report + NGC Release Combo
        if update_report is not None and update_report.available_releases:
            rec_up = update_report.recommended_upgrade
            if rec_up is not None:
                curation = (
                    tr("verified with Frame Forge")
                    if rec_up.is_curated
                    else tr("newer NGC release — tested up to {tested}").format(tested=tested_up_to)
                )
                self.ngc_status_label.setText(
                    tr("Update available: {version} ({curation})").format(
                        version=rec_up.version,
                        curation=curation,
                    )
                )
            elif active_version:
                self.ngc_status_label.setText(
                    tr("Up to date with NGC ({version} · tested up to {tested})").format(
                        version=active_version,
                        tested=tested_up_to,
                    )
                )
            else:
                latest = update_report.latest_release
                self.ngc_status_label.setText(
                    tr("Available on NGC: {version} (tested up to {tested})").format(
                        version=latest.version if latest else tested_up_to,
                        tested=tested_up_to,
                    )
                )
            form.setRowVisible(self.ngc_status_label, True)

            prev_ngc_sel = (
                self._selected_ngc_release().version
                if self._selected_ngc_release() is not None
                else None
            )
            local_set = {item.version for item in installed_versions}
            self.ngc_version_combo.blockSignals(True)
            self.ngc_version_combo.clear()
            target_select_ver = prev_ngc_sel or (
                rec_up.version
                if rec_up is not None
                else update_report.available_releases[0].version
            )
            select_idx = 0
            for idx, rel in enumerate(update_report.available_releases):
                tags: list[str] = []
                if rel.version == active_version:
                    tags.append(tr("active"))
                elif rel.version in local_set:
                    tags.append(tr("offline"))
                elif active_version and version_sort_key(rel.version) > version_sort_key(active_version):
                    tags.append(tr("update"))
                tags.append(tr("verified") if rel.is_curated else tr("untested newer release"))
                label = f"{rel.version} ({' · '.join(tags)})"
                self.ngc_version_combo.addItem(label, rel)
                if rel.version == target_select_ver:
                    select_idx = idx
            self.ngc_version_combo.setCurrentIndex(select_idx)
            self.ngc_version_combo.blockSignals(False)
            self.ngc_version_combo.setEnabled(not busy)
            form.setRowVisible(self.ngc_row, True)
            self._refresh_ngc_action_button()
        else:
            form.setRowVisible(self.ngc_status_label, False)
            form.setRowVisible(self.ngc_row, False)

        # Offline Copies selector (Rollback / Switch / Delete Inactive)
        if installed_versions:
            prev_local_sel = (
                self._selected_local_version().version
                if self._selected_local_version() is not None
                else None
            )
            self.local_version_combo.blockSignals(True)
            self.local_version_combo.clear()
            # Default selection: prefer an inactive version when >=2 exist so rollback/delete is 1 click away,
            # while keeping the user's explicit selection across refreshes.
            default_ver = prev_local_sel
            if (
                default_ver is None
                or default_ver == active_version
                or all(v.version != default_ver for v in installed_versions)
            ):
                inactive_first = next((v.version for v in installed_versions if not v.is_active), None)
                default_ver = inactive_first or installed_versions[0].version
            local_idx = 0
            for idx, item in enumerate(installed_versions):
                state_tag = tr("active") if item.is_active else tr("offline backup")
                size_part = f" · {item.size_label}" if item.exclusive_bytes > 0 else ""
                feat_count = len(item.installed_ngc_features)
                feat_part = (
                    f" · {feat_count} {tr('feature' if feat_count == 1 else 'features')}"
                    if feat_count
                    else ""
                )
                self.local_version_combo.addItem(
                    f"{item.version} ({state_tag}{feat_part}{size_part})",
                    item,
                )
                if item.version == default_ver:
                    local_idx = idx
            self.local_version_combo.setCurrentIndex(local_idx)
            self.local_version_combo.blockSignals(False)
            self.local_version_combo.setEnabled(not busy)
            form.setRowVisible(self.local_row, True)
            self._refresh_local_action_buttons()
        else:
            form.setRowVisible(self.local_row, False)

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
        on_install_recommended: Callable[[SdkCoreSpec], None] | None,
        on_install_core: Callable[[SdkCoreSpec], None],
        on_install_feature: Callable[[FeaturePackageSpec], None],
        on_install_version: Callable[[SdkCoreSpec, str], None],
        on_switch_version: Callable[[SdkCoreSpec, str], None],
        on_delete_version: Callable[[SdkCoreSpec, str], None],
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
            on_install_version=on_install_version,
            on_switch_version=on_switch_version,
            on_delete_version=on_delete_version,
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
            group_title = tr("Audio Effects Models") if core_spec.family == "afx" else tr("Additional SDK Features")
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

    def __init__(self, config: RuntimeConfig, *, game: bool = False) -> None:
        super().__init__()
        self.config = config
        self._game = game
        paths = config.paths
        if paths.nvidia_dir.is_dir():
            migrate_legacy_sdk_layout(paths.nvidia_dir)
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
        self._size_cache: dict[tuple[Path, int], int] = {}
        self._update_reports: dict[str, SdkFamilyUpdateReport] = {}
        self._checking_updates = False
        self._update_check_seq = 0
        self._update_bridge = _UpdateCheckBridge(self)
        self._update_bridge.completed.connect(self._on_update_check_completed)
        self._boot_sdk_versions: dict[str, str | None] = {
            fam: active_sdk_version(paths, fam) for fam in ("vfx", "ar", "afx")
        }
        self._pre_setup_active_version: str | None = None

        self.process = QProcess(self)
        self.process.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_log)
        self.process.started.connect(self._on_started)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)

        layout = QVBoxLayout(self)

        # NGC credentials are managed in Settings (BL-0085 / BL-0086).
        self.ngc_key_box = QGroupBox(tr("NVIDIA NGC Access"))
        ngc_layout = QVBoxLayout(self.ngc_key_box)
        self.ngc_key_status_label = _label()
        ngc_layout.addWidget(self.ngc_key_status_label)
        ngc_buttons = QHBoxLayout()
        self.configure_key_button = QPushButton(tr("Configure NGC Key in Settings…"))
        self.configure_key_button.clicked.connect(self.open_settings_requested)
        self.check_updates_button = QPushButton(tr("Check for SDK Updates"))
        self.check_updates_button.setToolTip(
            tr("Manually query NVIDIA NGC for newer Maxine SDK versions (never runs automatically).")
        )
        self.check_updates_button.clicked.connect(self.check_for_sdk_updates)
        ngc_buttons.addWidget(self.configure_key_button)
        ngc_buttons.addWidget(self.check_updates_button)
        ngc_buttons.addStretch(1)
        ngc_layout.addLayout(ngc_buttons)
        self.update_check_status_label = _label()
        self.update_check_status_label.hide()
        ngc_layout.addWidget(self.update_check_status_label)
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
        ]
        if not game:
            terms.append((tr("AR Model License"), community_pdf))
        links = QLabel(" · ".join(f'<a href="{url}">{label}</a>' for label, url in terms))
        links.setOpenExternalLinks(True)
        links.setWordWrap(True)
        layout.addWidget(links)
        self.nvidia_consent = QCheckBox(tr("I accept the applicable NVIDIA terms for this session."))
        layout.addWidget(self.nvidia_consent)

        # 4 Reusable Sub-Tabs
        self.subtabs = QTabWidget(self)
        self.subtabs.tabBar().setObjectName("forgeModelTabs")
        self.subtabs.tabBar().setProperty("forgeCompactTabs", True)
        self.subtabs.setUsesScrollButtons(True)
        self.subtabs.setElideMode(Qt.TextElideMode.ElideNone)
        families = [("vfx", tr("Video Effects (VFX)"))]
        if not game:
            self.base_tab = self._build_base_hdris_tab()
            self.subtabs.addTab(self.base_tab, tr("Base && HDRIs"))
            families.extend([("ar", tr("Eye Contact && AR")), ("afx", tr("Audio Effects (AFX)"))])
        else:
            self.subtabs.tabBar().hide()

        self.sdk_tabs: dict[str, MaxineSdkTabWidget] = {}
        for family, tab_label in families:
            features = features_for_family(family)
            if game:
                features = tuple(
                    spec
                    for spec in features
                    if spec.id
                    in {
                        "vfx_video_superres",
                        "vfx_frame_generation",
                        "vfx_video_deinterlacing",
                    }
                )
            sdk_tab = MaxineSdkTabWidget(
                SDK_CORES[family],
                features,
                on_install_recommended=None if game else self._start_recommended_pack,
                on_install_core=self._start_core_only,
                on_install_feature=self._on_feature_action,
                on_install_version=self._start_sdk_version_upgrade,
                on_switch_version=self._switch_sdk_version_offline,
                on_delete_version=self._confirm_and_delete_sdk_version,
                parent=self.subtabs,
            )
            self.sdk_tabs[family] = sdk_tab
            self.subtabs.addTab(sdk_tab, tab_label)
        self.vfx_tab = self.sdk_tabs["vfx"]
        if not game:
            self.ar_tab = self.sdk_tabs["ar"]
            self.afx_tab = self.sdk_tabs["afx"]
        layout.addWidget(self.subtabs)

        # Shared Setup Footer (Restart / Cancel / Status / Progress / Log)
        restart_label = tr("Restart Game Forge now") if game else tr("Restart Frame Forge now")
        self.restart = QPushButton(restart_label, self)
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

        self.hdri_card = PolyHavenHdriCard(self.config.paths, tab)
        self.hdri_card.installed.connect(self.hdri_installed)
        vbox.addWidget(self.hdri_card)
        vbox.addStretch(1)
        return tab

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

    def _supported_gpu(self, family: str) -> bool:
        if family == "afx":
            return self._afx_status.sm is not None
        return bool(self.gpu and format_sm(self.compute_capability, family))

    @property
    def _gpu_background(self) -> bool:
        return self._caps.vfx_blur_available or self._caps.background_provider in (
            Provider.NVIDIA_VFX,
            Provider.TENSORRT_MODNET,
        )

    @property
    def _app_display_name(self) -> str:
        return "Game Forge" if self._game else "Frame Forge"

    @property
    def pending_sdk_restart(self) -> bool:
        """Return True if an already-loaded SDK family switched versions on disk since app boot."""
        paths = self.config.paths
        for fam in self.sdk_tabs:
            boot_ver = self._boot_sdk_versions.get(fam)
            curr_ver = active_sdk_version(paths, fam)
            if boot_ver is not None and curr_ver is not None and boot_ver != curr_ver:
                return True
        return False

    def _cached_sdk_versions(self, family: str) -> tuple[InstalledSdkVersion, ...]:
        """List installed local versions with mtime-cached SDK directory sizes."""
        raw = list_installed_sdk_versions(
            self.config.paths,
            family,
            self.compute_capability,
            include_sizes=False,
        )
        if not raw:
            return raw
        enriched: list[InstalledSdkVersion] = []
        for item in raw:
            try:
                mtime_ns = item.path.stat().st_mtime_ns
            except OSError:
                mtime_ns = 0
            key = (item.path, mtime_ns)
            sdk_bytes = self._size_cache.get(key)
            if sdk_bytes is None:
                sdk_bytes = directory_tree_bytes(item.path)
                self._size_cache[key] = sdk_bytes
            enriched.append(
                InstalledSdkVersion(
                    family=item.family,
                    version=item.version,
                    path=item.path,
                    is_active=item.is_active,
                    core_valid=item.core_valid,
                    installed_feature_ids=item.installed_feature_ids,
                    installed_ngc_features=item.installed_ngc_features,
                    runtime_pool=item.runtime_pool,
                    sdk_dir_bytes=sdk_bytes,
                    exclusive_bytes=sdk_bytes,
                )
            )
        return tuple(enriched)

    def check_for_sdk_updates(self) -> None:
        """Manually query NVIDIA NGC in a background daemon thread for available SDK versions."""
        if self._checking_updates:
            return
        try:
            candidates = resolve_ngc_keys(self.env_file)
        except (OSError, UnicodeError):
            self.update_check_status_label.setText(tr("Could not read NGC credentials from .env."))
            self.update_check_status_label.show()
            return

        if not candidates:
            self.update_check_status_label.setText(
                tr("No NGC API key configured. Open Settings to configure a free NGC key first.")
            )
            self.update_check_status_label.show()
            return

        self._checking_updates = True
        self._update_check_seq += 1
        seq = self._update_check_seq
        families = tuple(self.sdk_tabs.keys())
        paths = self.config.paths
        compute_cap = self.compute_capability
        self.check_updates_button.setEnabled(False)
        self.update_check_status_label.setText(
            tr("Checking NVIDIA NGC for Maxine SDK releases…")
        )
        self.update_check_status_label.show()

        def _worker() -> None:
            try:
                reports = check_sdk_updates(
                    paths,
                    candidates,
                    families=families,
                    compute_cap=compute_cap,
                )
                self._update_bridge.completed.emit(seq, reports, "")
            except NgcUpdateCheckError as exc:
                self._update_bridge.completed.emit(
                    seq, None, safe_ngc_output(str(exc), candidates)
                )
            except (OSError, RuntimeError, ValueError) as exc:  # pragma: no cover - defensive UI guard
                self._update_bridge.completed.emit(
                    seq, None, safe_ngc_output(f"Update check failed: {exc}", candidates)
                )

        threading.Thread(target=_worker, name="ff-ngc-update-check", daemon=True).start()

    def _on_update_check_completed(
        self,
        seq: int,
        reports_obj: object,
        error_message: str,
    ) -> None:
        if seq != self._update_check_seq:
            return
        self._checking_updates = False
        self.check_updates_button.setEnabled(not self.running)

        if error_message or not isinstance(reports_obj, dict):
            self.update_check_status_label.setText(error_message or tr("NGC update check failed."))
            self.update_check_status_label.show()
            self.refresh_catalog_states()
            return

        self._update_reports = reports_obj
        summaries: list[str] = []
        for fam in self.sdk_tabs:
            rep = self._update_reports.get(fam)
            if rep is None:
                continue
            up = rep.recommended_upgrade
            if up is not None:
                if rep.active_version:
                    summaries.append(
                        f"{fam.upper()}: {rep.active_version} → {up.version} ({tr('update available')})"
                    )
                else:
                    summaries.append(f"{fam.upper()}: {up.version} ({tr('available on NGC')})")
            elif rep.active_version:
                summaries.append(f"{fam.upper()}: {rep.active_version} ({tr('up to date')})")
            elif rep.latest_release:
                summaries.append(f"{fam.upper()}: {rep.latest_release.version}")
        self.update_check_status_label.setText(
            " · ".join(summaries) if summaries else tr("No Linux SDK releases returned by NGC.")
        )
        self.update_check_status_label.show()
        self.refresh_catalog_states()

    def set_capabilities(self, caps: EffectCapabilities) -> None:
        self._caps = caps
        self.refresh_catalog_states()

    def refresh_catalog_states(self) -> None:
        paths = self.config.paths
        caps = self._caps
        busy = self.running
        self.check_updates_button.setEnabled(not busy and not self._checking_updates)
        script_available = self.script.is_file()
        if not self._game:
            self._afx_status = detect_afx_denoiser(self.config)
            self._refresh_base_state(busy)

        # 2. Maxine SDK Sub-Tabs (VFX, AR, AFX)
        for family, sdk_tab in self.sdk_tabs.items():
            installed_versions = self._cached_sdk_versions(family)
            active_ver = next(
                (item.version for item in installed_versions if item.is_active),
                active_sdk_version(paths, family),
            )

            # Keep cached NGC report aligned with current local disk state
            report = self._update_reports.get(family)
            if report is not None:
                report = SdkFamilyUpdateReport(
                    family=report.family,
                    title=report.title,
                    active_version=active_ver,
                    installed_versions=tuple(item.version for item in installed_versions),
                    tested_up_to=report.tested_up_to,
                    available_releases=report.available_releases,
                )
                self._update_reports[family] = report

            if family == "afx":
                afx_state = self._afx_status.state
                core_ok = afx_state in (
                    AfxDenoiserState.DENOISER_MISSING,
                    AfxDenoiserState.READY_ON_DISK,
                )
                gpu_name = self._afx_status.gpu_name
            else:
                core_ok = is_core_installed(paths, sdk_tab.core_spec)
                gpu_name = self.gpu

            supported_gpu = self._supported_gpu(family)
            can_nvidia = supported_gpu and script_available
            if not supported_gpu and family != "afx":
                sdk_tab.notice_label.setText(
                    tr("Not available on this device (no supported NVIDIA RTX GPU detected).")
                    if self._game else tr(
                        "Not available on this device (no supported NVIDIA RTX GPU detected). "
                        "Use the Base & HDRIs tab for CPU background effects."
                    )
                )
                sdk_tab.notice_label.show()
            elif supported_gpu and not script_available:
                sdk_tab.notice_label.setText(tr("Setup script missing from this installation."))
                sdk_tab.notice_label.show()
            else:
                sdk_tab.notice_label.hide()

            rec_specs = [s for s in sdk_tab.features if s.recommended]
            rec_installed = bool(rec_specs) and all(
                is_feature_installed(paths, s, self.compute_capability) for s in rec_specs
            )

            boot_ver = self._boot_sdk_versions.get(family)
            version_switched_since_boot = (
                boot_ver is not None and active_ver is not None and boot_ver != active_ver
            )

            runtime_summary: str | None = None
            if version_switched_since_boot:
                runtime_summary = tr(
                    "Active on disk: {active} (loaded in memory: {loaded}) · restart required"
                ).format(active=active_ver, loaded=boot_ver)
            elif family == "vfx" and supported_gpu:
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
            elif family == "ar" and supported_gpu:
                if caps.eye_contact_available:
                    runtime_summary = tr("Ready · Eye Contact active")
                elif rec_installed:
                    runtime_summary = tr("Installed on disk · restart required to activate")
            elif family == "afx":
                if afx_state is AfxDenoiserState.GPU_UNAVAILABLE:
                    runtime_summary = tr("CUDA GPU unavailable")
                elif afx_state is AfxDenoiserState.GPU_UNSUPPORTED:
                    runtime_summary = tr("GPU unsupported by NVIDIA Audio Effects")

            sdk_tab.core_card.update_state(
                gpu_name=gpu_name,
                supported_gpu=supported_gpu,
                core_installed=core_ok,
                recommended_ready=rec_installed,
                runtime_summary=runtime_summary,
                can_run=can_nvidia,
                busy=busy,
                active_version=active_ver,
                installed_versions=installed_versions,
                update_report=report,
            )

            for spec in sdk_tab.features:
                card = sdk_tab.cards_by_id[spec.id]
                if (
                    spec.min_sdk_version
                    and core_ok
                    and active_ver
                    and not version_gte(active_ver, spec.min_sdk_version)
                ):
                    card.update_state(
                        installed=False,
                        can_run=False,
                        busy=busy,
                        custom_status=tr(
                            "Requires {family} SDK {min_ver}+ (active: {active})"
                        ).format(
                            family=family.upper(),
                            min_ver=spec.min_sdk_version,
                            active=active_ver,
                        ),
                        custom_button=tr("Upgrade {family} SDK to {min_ver}+").format(
                            family=family.upper(),
                            min_ver=spec.min_sdk_version,
                        ),
                    )
                elif spec.id == "afx_denoiser":
                    card.update_state(
                        installed=afx_state is AfxDenoiserState.READY_ON_DISK,
                        can_run=can_nvidia,
                        busy=busy,
                        custom_status=_afx_denoiser_summary(afx_state),
                    )
                else:
                    feat_ok = is_feature_installed(paths, spec, self.compute_capability)
                    card.update_state(installed=feat_ok, can_run=can_nvidia, busy=busy)

    def _refresh_base_state(self, busy: bool) -> None:
        paths, caps = self.config.paths, self._caps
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
        self.hdri_card.refresh_hdri_status()

    def _on_feature_action(self, spec: FeaturePackageSpec) -> None:
        if spec.family == "cpu":
            self._start_portable()
        elif spec.family in SDK_CORES and spec.ngc_feature_id:
            active_ver = active_sdk_version(self.config.paths, spec.family)
            self._run_nvidia_setup(
                cores=spec.family,
                features_arg=spec.ngc_feature_id,
                target_version=active_ver,
            )

    def _start_recommended_pack(self, core_spec: SdkCoreSpec) -> None:
        if core_spec.family in ("vfx", "ar"):
            active_ver = active_sdk_version(self.config.paths, core_spec.family)
            self._run_nvidia_setup(
                cores=core_spec.family,
                features_arg="recommended",
                target_version=active_ver,
            )

    def _start_core_only(self, core_spec: SdkCoreSpec) -> None:
        active_ver = active_sdk_version(self.config.paths, core_spec.family)
        self._run_nvidia_setup(
            cores=core_spec.family,
            features_arg="none",
            target_version=active_ver,
        )

    def _start_sdk_version_upgrade(self, core_spec: SdkCoreSpec, target_version: str) -> None:
        """Stage a new or alternate SDK version side-by-side and carry over installed features."""
        self._run_nvidia_setup(
            cores=core_spec.family,
            features_arg="none",
            target_version=target_version,
            carry_installed_features=True,
        )

    def _switch_sdk_version_offline(self, core_spec: SdkCoreSpec, target_version: str) -> None:
        """0-second offline switch / rollback between locally installed SDK versions."""
        if self.running:
            return
        try:
            switched = switch_active_sdk_version(
                self.config.paths,
                core_spec.family,
                target_version,
                self.compute_capability,
            )
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.setText(str(exc))
            return

        self.restart.show()
        msg = tr(
            "Switched active {family} SDK offline to {version}. Restart {app} to load this version."
        ).format(
            family=core_spec.family.upper(),
            version=switched.version,
            app=self._app_display_name,
        )
        self.status.setText(msg)
        self.refresh_catalog_states()
        self.setup_stopped.emit()
        reason = tr(
            "Active {family} SDK is now {version} (offline switch). Restart {app} now to load it?"
        ).format(
            family=core_spec.family.upper(),
            version=switched.version,
            app=self._app_display_name,
        )
        if prompt_restart(self, reason):
            self.restart_requested.emit()

    def _confirm_and_delete_sdk_version(self, core_spec: SdkCoreSpec, target_version: str) -> None:
        """Explicit opt-in deletion of an INACTIVE local SDK version after user confirmation."""
        if self.running:
            return
        # Recompute accurate exclusive bytes (including any unshared runtime pool) for the dialog
        versions = list_installed_sdk_versions(
            self.config.paths,
            core_spec.family,
            self.compute_capability,
            include_sizes=True,
        )
        target_item = next((v for v in versions if v.version == target_version), None)
        if target_item is None:
            self.refresh_catalog_states()
            return
        if target_item.is_active:
            self.status.setText(
                tr("Cannot delete the currently active SDK version. Switch to another version first.")
            )
            return

        active_ver = next((v.version for v in versions if v.is_active), tr("none"))
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle(tr("Delete inactive SDK version?"))
        dialog.setText(
            tr(
                "Delete inactive {family} SDK {version} ({size}) from disk?\n\n"
                "Your active version ({active}) and cached installation archives in "
                "local/nvidia/archives/ will remain untouched."
            ).format(
                family=core_spec.family.upper(),
                version=target_item.version,
                size=target_item.size_label,
                active=active_ver,
            )
        )
        confirm_btn = dialog.addButton(
            tr("Delete {version}").format(version=target_item.version),
            QMessageBox.ButtonRole.DestructiveRole,
        )
        cancel_btn = dialog.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel_btn)
        dialog.setEscapeButton(cancel_btn)
        dialog.exec()
        confirmed = dialog.clickedButton() is confirm_btn
        dialog.deleteLater()
        if not confirmed:
            return

        try:
            freed = delete_inactive_sdk_version(
                self.config.paths,
                core_spec.family,
                target_item.version,
                delete_unshared_runtime=True,
                delete_cached_archives=False,
            )
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))
            return

        self._size_cache.clear()
        self.status.setText(
            tr("Deleted inactive {family} SDK {version} (freed {size}).").format(
                family=core_spec.family.upper(),
                version=target_item.version,
                size=format_byte_size(freed),
            )
        )
        self.refresh_catalog_states()
        self.setup_stopped.emit()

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

    def _run_nvidia_setup(
        self,
        *,
        cores: str,
        features_arg: str,
        target_version: str | None = None,
        carry_installed_features: bool = False,
    ) -> None:
        if self.running or not self._supported_gpu(cores) or not self.script.is_file():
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

        self._pre_setup_active_version = active_sdk_version(self.config.paths, cores)

        args = [str(self.script)]
        if self.env_file.is_file():
            args.extend(["--env-file", str(self.env_file)])
        args.extend(["--accept-nvidia-eula", "--install-ngc-cli", "--from-gui", "--cores", cores])
        args.extend([f"--{cores}-features", features_arg])
        if target_version:
            args.extend([f"--{cores}-version", target_version])
        if carry_installed_features:
            args.append("--carry-installed-features")

        self._portable_setup = False
        self._target_cores = cores
        self._all_ngc_keys = candidates
        self._pending_ngc_keys = list(candidates)
        self._current_nvidia_args = args
        if carry_installed_features and target_version:
            msg = tr(
                "Staging {family} SDK {version} side-by-side (existing offline versions stay untouched)…"
            ).format(family=cores.upper(), version=target_version)
        else:
            msg = tr(
                "Checking NVIDIA files. Downloads and model provisioning can take several minutes."
            )
        self._begin_setup(msg)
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
        env.insert("FRAME_FORGE_LOG_LEVEL", logging.getLevelName(get_logger().getEffectiveLevel()))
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
            if not self._portable_setup:
                line = safe_ngc_output(line, self._all_ngc_keys)
            self._attempt_output.append(line)
            if not self._portable_setup:
                get_logger("native_install").debug("%s", line)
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
            if not self._portable_setup:
                get_logger("native_install").debug("Could not start setup: %s", error_message)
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
        if not self._portable_setup:
            get_logger("native_install").debug("Setup exited with code %d (%s)", code, exit_status.name)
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

        new_active_ver = (
            active_sdk_version(self.config.paths, self._target_cores)
            if self._target_cores in SDK_CORES
            else None
        )
        version_changed = (
            self._pre_setup_active_version is not None
            and new_active_ver is not None
            and new_active_ver != self._pre_setup_active_version
        )
        self._size_cache.clear()

        if version_changed:
            self.restart.show()
            app_name = self._app_display_name
            self._idle(
                tr(
                    "NVIDIA {family} SDK {version} staged and activated (previous version kept offline). "
                    "Restart {app} to load {version}."
                ).format(
                    family=self._target_cores.upper(),
                    version=new_active_ver,
                    app=app_name,
                )
            )
            reason = tr(
                "NVIDIA {family} SDK {version} is ready on disk (your previous version was kept offline). "
                "Restart {app} now to load {version}?"
            ).format(
                family=self._target_cores.upper(),
                version=new_active_ver,
                app=app_name,
            )
            if prompt_restart(self, reason):
                self.restart_requested.emit()
        elif self._target_cores == "afx" or self._target_already_active():
            self._idle(tr("Files verified."))
        else:
            self.restart.show()
            app_name = self._app_display_name
            self._idle(
                tr("NVIDIA models verified. Restart {app} to activate the effects.").format(
                    app=app_name
                )
            )
            reason = tr(
                "NVIDIA models are verified. Restart {app} now to activate newly installed effects?"
            ).format(app=app_name)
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
