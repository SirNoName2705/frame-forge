"""The Poly Haven downloader in Models & Setup."""

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from frame_forge.config import AppPaths
from frame_forge.integrations.polyhaven import (
    SUPPORTED_HDRI_RESOLUTIONS,
    PolyHavenError,
    download_hdri,
    fetch_hdri_offer,
    is_offer_installed,
)
from frame_forge.ui.environment_assets import installed_hdr_choices, open_folder
from frame_forge.ui.i18n import tr


class PolyHavenHdriCard(QGroupBox):
    installed = Signal(str)

    def __init__(self, paths: AppPaths, parent: QWidget | None = None) -> None:
        super().__init__(tr("Poly Haven CC0 Lighting Environments (HDRIs)"), parent)
        self._paths = paths
        hdri_form = QFormLayout(self)
        hdri_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.hdri_status_label = QLabel(self)
        self.hdri_status_label.setWordWrap(True)
        hdri_form.addRow(tr("Installed:"), self.hdri_status_label)

        ph_row = QWidget(self)
        ph_layout = QHBoxLayout(ph_row)
        ph_layout.setContentsMargins(0, 0, 0, 0)
        ph_layout.setSpacing(6)
        self.polyhaven_id_input = QLineEdit(ph_row)
        self.polyhaven_id_input.setClearButtonEnabled(True)
        self.polyhaven_id_input.setPlaceholderText(tr("Asset ID or polyhaven.com/a/… link"))
        self.polyhaven_id_input.returnPressed.connect(self._on_fetch_polyhaven_hdri)
        hdri_form.addRow(tr("Add HDRI:"), self.polyhaven_id_input)

        self.polyhaven_res_combo = QComboBox(ph_row)
        for res in SUPPORTED_HDRI_RESOLUTIONS:
            self.polyhaven_res_combo.addItem(res.upper(), res)
        ph_layout.addWidget(self.polyhaven_res_combo)

        self.polyhaven_fetch_button = QPushButton(tr("Fetch HDRI…"), ph_row)
        self.polyhaven_fetch_button.clicked.connect(self._on_fetch_polyhaven_hdri)
        ph_layout.addWidget(self.polyhaven_fetch_button)
        ph_layout.addStretch()
        hdri_form.addRow(ph_row)

        attribution = QLabel(tr('CC0 1.0 environments powered by <a href="https://polyhaven.com">Poly Haven</a>'))
        attribution.setTextFormat(Qt.TextFormat.RichText)
        attribution.setOpenExternalLinks(True)
        attribution.setWordWrap(True)
        hdri_form.addRow(attribution)

        links = QHBoxLayout()
        browser = QPushButton(tr("Open Poly Haven"), self)
        browser.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://polyhaven.com/hdris")))
        links.addWidget(browser)
        folder = QPushButton(tr("Open Environments Folder"), self)
        folder.clicked.connect(lambda: open_folder(paths.environments_dir))
        links.addWidget(folder)
        links.addStretch()
        hdri_form.addRow(links)
        self.refresh_hdri_status()

    def refresh_hdri_status(self) -> None:
        choices = installed_hdr_choices(self._paths)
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
        hdr_dir = self._paths.environments_dir
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            offer = fetch_hdri_offer(raw, resolution=resolution)
            already_installed = is_offer_installed(offer, hdr_dir)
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
        self.installed.emit(offer.choice_slug)
