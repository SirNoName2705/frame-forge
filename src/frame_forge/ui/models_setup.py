"""Model availability and asynchronous NVIDIA provisioning in the desktop app."""

from __future__ import annotations

import ctypes
import os
import re
import signal
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from frame_forge.config import RuntimeConfig
from frame_forge.effects.base import EffectCapabilities
from frame_forge.effects.providers import Provider
from frame_forge.portable_model import DOWNLOAD_PROGRESS, SIZE, VERIFYING, model_path
from frame_forge.ui.i18n import tr
from frame_forge.ui.restart_dialog import prompt_restart

# Compute capabilities in the two default NIM images' default/model_manifest.yaml.
_STUDIO_PROFILES = {(7, 5), (8, 6), (8, 9), (12, 0)}


def cuda_device(index: int) -> tuple[str, tuple[int, int] | None]:
    """Resolve the same CUDA ordinal as the installer, including CUDA_VISIBLE_DEVICES."""
    try:
        cuda = ctypes.CDLL("libcuda.so.1")
        device = ctypes.c_int()
        major, minor = ctypes.c_int(), ctypes.c_int()
        name = ctypes.create_string_buffer(256)
        if (cuda.cuInit(0) == 0 and cuda.cuDeviceGet(ctypes.byref(device), index) == 0
                and cuda.cuDeviceGetName(name, len(name), device) == 0
                and cuda.cuDeviceComputeCapability(ctypes.byref(major), ctypes.byref(minor), device) == 0):
            return name.value.decode(errors="replace"), (major.value, minor.value)
    except (OSError, AttributeError):
        pass
    return "", None


def save_ngc_key(path: Path, key: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9._+/=~-]+", key):
        raise ValueError("Enter a key without spaces, quotes or line breaks.")
    path.parent.mkdir(parents=True, exist_ok=True)
    original = path.read_text() if path.exists() else ""
    lines = [line for line in original.splitlines(keepends=True)
             if not re.match(r"^\s*(?:export\s+)?NGC_API_KEY\s*=", line)]
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        try:
            tmp.writelines(lines)
            if lines and not lines[-1].endswith("\n"):
                tmp.write("\n")
            tmp.write(f"NGC_API_KEY={key}\n")
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def _label(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class ModelsSetup(QWidget):
    setup_stopped = Signal()
    cpu_model_verified = Signal()
    restart_requested = Signal()

    def __init__(self, config: RuntimeConfig):
        super().__init__()
        self.config = config
        paths = config.paths
        root = paths.portable_root
        self.env_file = (root or paths.presets_dir.parent) / ".env"
        packaged = Path(__file__).resolve().parents[1] / "scripts/setup_nvidia_local.sh"
        checkout_script = root / "scripts/setup_nvidia_local.sh" if root else None
        self.script = checkout_script if checkout_script and checkout_script.is_file() else packaged
        self._in_docker = Path("/.dockerenv").exists()
        self._host_helper = bool(os.environ.get("FRAME_FORGE_SETUP_SOCKET"))
        self.gpu, self.compute_capability = cuda_device(config.gpu_id)
        self._secret = ""
        self._saved_key = ""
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
        layout.addWidget(_label(tr("Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.")))

        self.cpu_card = QGroupBox(tr("Standard / CPU Pack (No NVIDIA GPU or key needed)"))
        cpu_form = QFormLayout(self.cpu_card)
        self.cpu_status = _label()
        cpu_form.addRow(tr("Status:"), self.cpu_status)
        cpu_form.addRow(tr("Effects:"), _label(tr("Background Blur & Studio Dim on CPU")))
        self.portable = QPushButton()
        self.portable.clicked.connect(self._start_portable)
        cpu_form.addRow(self.portable)
        layout.addWidget(self.cpu_card)

        self.nvidia_card = QGroupBox(tr("NVIDIA RTX Studio Pack"))
        nvidia_form = QFormLayout(self.nvidia_card)
        self.nvidia_status = _label()
        self.key = QLineEdit(self.nvidia_card)
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(tr("Leave blank to use saved key"))
        self.start = QPushButton(tr("Download / Verify NVIDIA Studio Pack"), self.nvidia_card)
        self.start.clicked.connect(self._start)
        self.restart = QPushButton(tr("Restart Frame Forge now"), self.nvidia_card)
        self.restart.clicked.connect(self.restart_requested)
        self.restart.hide()
        if self._supported_gpu:
            self.nvidia_card.setTitle(tr("NVIDIA RTX Studio Pack ({gpu})").format(gpu=self.gpu))
            nvidia_form.addRow(tr("Status:"), self.nvidia_status)
            nvidia_form.addRow(tr("Effects:"), _label(tr("Eye Contact, fast GPU Background & AI Video Relighting")))
            nvidia_form.addRow(tr("Requires:"), _label(tr("Docker + free NGC Catalog key")))
            nvidia_form.addRow(tr("NGC API key:"), self.key)
            nvidia_form.addRow(self.start)
            nvidia_form.addRow(self.restart)
        else:
            self.key.hide()
            self.start.hide()
            self.nvidia_status.setText(tr("Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack above for background effects."))
            nvidia_form.addRow(self.nvidia_status)
            self.nvidia_card.setEnabled(False)
        self.start.setEnabled(self._can_setup_nvidia())
        self.key.setEnabled(self.start.isEnabled())
        layout.addWidget(self.nvidia_card)

        self.cancel = QPushButton(tr("Cancel setup"))
        self.cancel.clicked.connect(self.cancel_setup)
        self.cancel.setVisible(False)
        layout.addWidget(self.cancel)
        self.status = _label()
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self.log_toggle = QPushButton(tr("Show setup log"))
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(self._toggle_log)
        layout.addWidget(self.log_toggle)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        self.log.hide()
        layout.addWidget(self.log)
        layout.addStretch()
        self.set_capabilities(self._caps)

    def _toggle_log(self, show: bool) -> None:
        self.log.setVisible(show)
        self.log_toggle.setText(tr("Hide setup log") if show else tr("Show setup log"))

    @property
    def _supported_gpu(self) -> bool:
        return bool(self.gpu and (self.compute_capability in _STUDIO_PROFILES
                                 or os.environ.get("MAXINE_NIM_IMAGE")))

    def _can_setup_nvidia(self) -> bool:
        return (self._supported_gpu and self.script.is_file()
                and (not self._in_docker or self._host_helper))

    @property
    def _gpu_background(self) -> bool:
        return (self._caps.vfx_blur_available
                or self._caps.background_provider in (Provider.NVIDIA_VFX, Provider.TENSORRT_MODNET))

    @property
    def _nvidia_ready(self) -> bool:
        caps = self._caps
        return caps.eye_contact_available and self._gpu_background and caps.relighting_available

    def set_capabilities(self, caps: EffectCapabilities) -> None:
        self._caps = caps
        installed = model_path(self.config.paths.local_dir).is_file()
        if caps.blur_available and caps.background_provider == Provider.PORTABLE_CPU_ONNX:
            cpu_status = tr("Ready on CPU")
        elif installed:
            cpu_status = tr("Installed (GPU preferred)") if self._gpu_background else tr("Installed · verify model")
        else:
            cpu_status = tr("Not installed · ~6 MB download")
        self.cpu_status.setText(cpu_status)
        self.portable.setText(tr("Verify CPU Background Model") if installed else tr("Download CPU Background Model"))
        if self._supported_gpu:
            if self._nvidia_ready:
                status = tr("Ready · Eye Contact, GPU Background & AI Relighting active")
            elif self._in_docker and not self._host_helper:
                status = tr("Run GPU setup from the host launcher")
            elif not self.script.is_file():
                status = tr("Setup script missing from this installation.")
            elif any((caps.eye_contact_available, self._gpu_background, caps.relighting_available)):
                status = tr("Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}").format(
                    eye=tr("ready") if caps.eye_contact_available else tr("missing"),
                    background=tr("ready") if self._gpu_background else tr("missing"),
                    relighting=tr("ready") if caps.relighting_available else tr("missing"),
                )
            else:
                status = tr("Not installed")
            self.nvidia_status.setText(status)

    def _start_portable(self) -> None:
        if self.running:
            return
        self._portable_setup = True
        self._begin_setup(tr("Checking the CPU background model…"))
        self.process.setProcessEnvironment(QProcessEnvironment.systemEnvironment())
        self.process.start(sys.executable, ["-m", "frame_forge.portable_model",
                                            str(self.config.paths.local_dir)])

    def _start(self) -> None:
        if self.running or not self._can_setup_nvidia():
            return
        env = QProcessEnvironment.systemEnvironment()
        key = self.key.text().strip()
        if key:
            try:
                save_ngc_key(self.env_file, key)
            except (OSError, ValueError) as exc:
                self.status.setText(tr("Could not save NGC key: {error}").format(error=exc))
                return
            env.insert("NGC_API_KEY", key)
            self.key.clear()
            self._saved_key = key
        elif self._saved_key:
            env.insert("NGC_API_KEY", self._saved_key)
        self._secret = env.value("NGC_API_KEY")
        env.insert("FRAME_FORGE_LOCAL_DIR", str(self.config.paths.local_dir))
        env.insert("FRAME_FORGE_GPU_ID", str(self.config.gpu_id))
        self.process.setProcessEnvironment(env)
        args = [str(self.script)]
        if self.env_file.is_file():
            args.extend(["--env-file", str(self.env_file)])
        self._begin_setup(tr("Checking NVIDIA files. Downloads and model builds can take several minutes."))
        self.process.start("bash", args)

    def _begin_setup(self, message: str) -> None:
        self.log_toggle.setChecked(False)
        self.log.clear()
        self.start.setEnabled(False)
        self.portable.setEnabled(False)
        self.cancel.setText(tr("Stop waiting") if self._using_host_helper else tr("Cancel setup"))
        self.cancel.setEnabled(True)
        self.cancel.setVisible(True)
        self.key.setEnabled(False)
        self.status.setText(message)
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)

    @property
    def _using_host_helper(self) -> bool:
        return self._host_helper and not self._portable_setup

    @property
    def running(self) -> bool:
        return self.process.state() != QProcess.ProcessState.NotRunning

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
            if self._secret:
                line = line.replace(self._secret, "[redacted]")
            self.log.appendPlainText(line)
            if (not self._portable_setup and not self._cancel_requested
                    and line.startswith(("[", "Downloading ", "Still downloading "))):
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

    def _finished(self, code: int, exit_status: QProcess.ExitStatus) -> None:
        self._read_log(final=True)
        if self._cancel_requested:
            self._idle(tr("Stopped waiting. Setup may still be running on the host.") if self._using_host_helper
                       else tr("Setup canceled. You can try again."))
        elif code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
            self.log_toggle.setChecked(True)
            self._idle(tr("Setup failed (exit {code}). See the setup log for details.").format(code=code))
        elif self._portable_setup:
            self.cpu_model_verified.emit()
            self.set_capabilities(self._caps)
            if self._gpu_background:
                message = tr("CPU background model verified. Frame Forge is using your GPU for the Background Effect.")
            elif self._caps.blur_available and self._caps.background_provider == Provider.PORTABLE_CPU_ONNX:
                message = tr("CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right away.")
            else:
                message = tr("CPU background model verified but could not be loaded.")
            self._idle(message)
        elif self._nvidia_ready:
            self._idle(tr("Files verified."))
        else:
            self.restart.show()
            self._idle(tr("NVIDIA Studio models verified. Restart Frame Forge to activate the effects."))
            reason = tr("NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background and AI Relighting?")
            if prompt_restart(self, reason):
                self.restart_requested.emit()

    def _idle(self, status: str) -> None:
        self._secret = ""
        self._cancel_requested = False
        self.status.setText(status)
        self._portable_setup = False
        self.start.setEnabled(self._can_setup_nvidia())
        self.portable.setEnabled(True)
        self.cancel.setVisible(False)
        self.progress.setVisible(False)
        self.key.setEnabled(self.start.isEnabled())
        self.setup_stopped.emit()
