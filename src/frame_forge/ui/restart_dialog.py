"""Shared confirmation dialog for settings that require restarting."""

from PySide6.QtWidgets import QMessageBox, QWidget

from frame_forge.ui.i18n import tr


def prompt_restart(parent: QWidget, reason_text: str) -> bool:
    dialog = QMessageBox(parent)
    dialog.setWindowTitle(tr("Restart required"))
    dialog.setText(reason_text)
    restart_now = dialog.addButton(tr("Restart now"), QMessageBox.ButtonRole.AcceptRole)
    restart_later = dialog.addButton(tr("Restart later"), QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(restart_now)
    dialog.setEscapeButton(restart_later)
    dialog.exec()
    accepted = dialog.clickedButton() is restart_now
    dialog.deleteLater()
    return accepted
