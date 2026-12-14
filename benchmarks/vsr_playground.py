"""Interactive single-frame VSR comparison for local clips."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from frame_forge.config import resolve_paths


class Playground(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(self.tr("VSR playground"))
        self.resize(960, 760)
        self.samples = resolve_paths().samples_dir
        self.temp = TemporaryDirectory(prefix="frame-forge-vsr-")
        self.output = None
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)

        layout = QVBoxLayout(self)
        self.settings = QWidget()
        form = QFormLayout(self.settings)
        layout.addWidget(self.settings)
        self.clip = QComboBox()
        for path in sorted(self.samples.glob("*.mp4")):
            self.clip.addItem(path.name, str(path))
        browse = QPushButton(self.tr("Choose clip…"))
        browse.clicked.connect(self.browse)
        form.addRow(browse, self.clip)
        self.frame = QSpinBox()
        self.frame.setRange(0, 10_000_000)
        form.addRow(self.tr("Frame (zero-based)"), self.frame)
        self.crop = QLineEdit("1120x630")
        form.addRow(self.tr("Crop (W×H or X,Y,W,H)"), self.crop)
        self.quality = QComboBox()
        self.quality.addItems(
            [self.tr("Low"), self.tr("Medium"), self.tr("High"), self.tr("Ultra")]
        )
        self.quality.setCurrentIndex(2)
        form.addRow(self.tr("VSR upscale to 1920×1080"), self.quality)
        self.strength = self.strength_control()
        form.addRow(self.tr("VSR strength"), self.strength)
        self.denoise = QCheckBox(self.tr("Denoise High before upscale"))
        self.denoise.setChecked(True)
        self.denoise_strength = self.strength_control()
        self.denoise.toggled.connect(self.denoise_strength.setEnabled)
        form.addRow(self.denoise, self.denoise_strength)
        self.render = QPushButton(self.tr("Render frame"))
        self.render.clicked.connect(self.run)
        form.addRow(self.render)
        self.reference = QCheckBox(self.tr("Show bicubic reference"))
        self.reference.setEnabled(False)
        self.reference.toggled.connect(self.show_frame)
        layout.addWidget(self.reference)
        self.image = QLabel()
        scroll = QScrollArea()
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll.setWidget(self.image)
        layout.addWidget(scroll)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def strength_control(self):
        spin = QDoubleSpinBox()
        spin.setRange(0, 1)
        spin.setSingleStep(0.1)
        spin.setValue(1.0)
        return spin

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Choose clip"),
            str(self.samples),
            self.tr("Video clips (*.mp4 *.mkv *.mov *.avi)"),
        )
        if path:
            self.clip.addItem(Path(path).name, path)
            self.clip.setCurrentIndex(self.clip.count() - 1)

    def run(self):
        if not self.clip.currentData():
            self.status.setText(self.tr("Choose a clip first."))
            return
        self.settings.setEnabled(False)
        self.reference.setEnabled(False)
        self.image.clear()
        self.status.setText(self.tr("Rendering…"))
        self.temp.cleanup()
        self.temp = TemporaryDirectory(prefix="frame-forge-vsr-")
        self.output = Path(self.temp.name) / "preview"
        self.process.start(
            sys.executable,
            [
                str(Path(__file__).with_name("vsr.py")),
                self.clip.currentData(),
                "--start-frame",
                str(self.frame.value()),
                "--frames",
                "1",
                "--warmup",
                "0",
                "--crop",
                self.crop.text(),
                "--chain",
                "crop,denoise,vsr" if self.denoise.isChecked() else "crop,vsr",
                "--quality",
                str(self.quality.currentIndex() + 1),
                "--strength",
                str(self.strength.value()),
                "--denoise-strength",
                str(self.denoise_strength.value()),
                "--output-dir",
                str(self.output),
            ],
        )

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.settings.setEnabled(True)
            self.status.setText(self.process.errorString())

    def finished(self, code, _status):
        self.settings.setEnabled(True)
        log = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        if code:
            self.status.setText(log[-1500:] or self.tr("Render failed."))
            return
        self.reference.setEnabled(True)
        self.output = self.output / f"frame-{self.frame.value():06d}"
        self.show_frame()
        self.status.setText(self.tr("100% view · scroll to inspect details"))

    def show_frame(self):
        if self.reference.isEnabled():
            name = "crop-bicubic.png" if self.reference.isChecked() else "custom.png"
            self.image.setPixmap(QPixmap(str(self.output / name)))
            self.image.adjustSize()

    def closeEvent(self, event):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.status.setText(self.tr("The preview is rendering. Close after it finishes."))
            event.ignore()
            return
        self.temp.cleanup()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Playground()
    window.show()
    sys.exit(app.exec())
