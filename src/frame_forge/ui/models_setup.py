"""Model availability and asynchronous NVIDIA provisioning in the desktop app."""

from __future__ import annotations

import ctypes
import os
import re
import signal
import sys
from importlib.util import find_spec
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer, Signal
from PySide6.QtWidgets import (
    QFormLayout,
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


class ModelsSetup(QWidget):
    setup_stopped = Signal()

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
        self._verified = False
        self._portable_setup = False
        self._caps = None
        self.process = QProcess(self)
        self.process.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_log)
        self.process.started.connect(self._on_started)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.rows = {}
        for title in ("Eye Contact", "VideoFX background", "VideoFX relighting", "TensorRT MODNet",
                      "CPU background model", "Image Tune / Fault simulation"):
            label = QLabel()
            label.setWordWrap(True)
            form.addRow(tr(title), label)
            self.rows[title] = label
        cpu_description = QLabel(tr("Background blur and Studio Dim run on the CPU. The model download works without an NVIDIA GPU or an NGC key."))
        cpu_description.setWordWrap(True)
        layout.addWidget(cpu_description)
        self.portable = QPushButton(tr("Download / Verify CPU Background Model"))
        self.portable.clicked.connect(self._start_portable)
        layout.addWidget(self.portable)

        nvidia_description = QLabel(tr("Eye Contact, GPU background effects and AI Relighting require a supported NVIDIA GPU. Model downloads also require Docker and an NGC Catalog key."))
        nvidia_description.setWordWrap(True)
        layout.addWidget(nvidia_description)
        nvidia_form = QFormLayout()
        layout.addLayout(nvidia_form)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(tr("Leave blank to use the configured key"))
        nvidia_form.addRow(tr("NGC API key"), self.key)
        self.start = QPushButton(tr("Download / Verify NVIDIA Studio Models"))
        self.start.clicked.connect(self._start)
        self.start.setEnabled(self._can_setup_nvidia())
        self.key.setEnabled(self.start.isEnabled())
        layout.addWidget(self.start)
        self.cancel = QPushButton(tr("Cancel setup"))
        self.cancel.clicked.connect(self.cancel_setup)
        self.cancel.setVisible(False)
        layout.addWidget(self.cancel)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        if not self.script.is_file():
            self.status.setText(tr("Setup script missing from this installation."))
        elif self._in_docker and self.gpu and not self._host_helper:
            self.status.setText(tr("NVIDIA setup requires the host setup helper. Run the GPU setup from the host launcher."))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        layout.addWidget(self.log)

    def _supports(self, image_override: str) -> bool:
        return self.compute_capability in _STUDIO_PROFILES or bool(os.environ.get(image_override))

    def _can_setup_nvidia(self) -> bool:
        return bool(self.gpu and self.script.is_file() and self._supports("MAXINE_NIM_IMAGE")
                    and (not self._in_docker or self._host_helper))

    def set_capabilities(self, caps: EffectCapabilities) -> None:
        if caps == self._caps:
            return
        self._caps = caps
        ready = tr("Ready on {gpu}").format(gpu=self.gpu or tr("configured GPU"))
        missing = tr("Download / verify with NGC key")
        if self._in_docker and not self._host_helper:
            missing = tr("Run GPU setup on the host")
        if self._verified and self.gpu:
            missing = tr("Restart to recheck availability")
        vfx = caps.vfx_blur_available is True
        unsupported = tr("Unsupported on {gpu}").format(gpu=self.gpu) if self.gpu else tr("Unsupported on this GPU · CUDA device unavailable")
        ar_status = missing if self.gpu and self._supports("MAXINE_NIM_IMAGE") else unsupported
        vfx_status = missing if self.gpu and self._supports("RELIGHT_NIM_IMAGE") else unsupported
        if os.environ.get("SKIP_VFX_SDK") == "1" and self.gpu:
            vfx_status = tr("Skipped by SKIP_VFX_SDK")
        modnet = missing if self.gpu else unsupported
        if caps.background_provider == Provider.TENSORRT_MODNET:
            modnet = ready
        elif vfx:
            modnet = tr("Not loaded · VideoFX selected")
        elif self.gpu and not (find_spec("tensorrt_bindings") or find_spec("tensorrt")):
            modnet = tr("Install with uv sync --extra rtx and verify models")
        portable = tr("Optional download · no key required")
        if caps.background_provider == Provider.PORTABLE_CPU_ONNX:
            portable = tr("Ready on CPU")
        elif model_path(self.config.paths.local_dir).is_file():
            portable = (tr("Installed · GPU preferred") if vfx or caps.background_provider == Provider.TENSORRT_MODNET
                        else tr("Installed · restart to load or verify model"))
        for title, status in (
            ("Eye Contact", ready if caps.eye_contact_available is True else ar_status),
            ("VideoFX background", ready if vfx else vfx_status),
            ("VideoFX relighting", ready if caps.relighting_available is True else vfx_status),
            ("TensorRT MODNet", modnet),
            ("CPU background model", portable),
            ("Image Tune / Fault simulation", tr("Built-in CPU")),
        ):
            self.rows[title].setText(status)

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
            self._idle(tr("Could not start setup: ") + self.process.errorString())

    def _finished(self, code: int, exit_status: QProcess.ExitStatus) -> None:
        self._read_log(final=True)
        success = code == 0 and exit_status == QProcess.ExitStatus.NormalExit
        if not self._portable_setup:
            self._verified = success
        caps, self._caps = self._caps, None
        if caps is not None:
            self.set_capabilities(caps)
        if success:
            self._idle(self._success_message(caps))
        elif self._cancel_requested:
            self._idle(tr("Stopped waiting. Setup may still be running on the host.") if self._using_host_helper
                       else tr("Setup canceled. You can try again."))
        else:
            self._idle(tr("Setup failed (exit {code}). See the setup log for details.").format(code=code))

    def _success_message(self, caps: EffectCapabilities | None) -> str:
        if not self._portable_setup:
            verified = tr("Files verified.")
        elif caps and caps.background_provider == Provider.PORTABLE_CPU_ONNX:
            return tr("CPU background model verified. You can enable the Background Effect now.")
        elif caps and caps.background_provider in (Provider.NVIDIA_VFX, Provider.TENSORRT_MODNET):
            return tr("CPU background model verified. Frame Forge is using your GPU for the Background Effect.")
        else:
            verified = tr("CPU background model verified.")
        restart = (
            tr("Close Frame Forge and open it again using the same Docker launcher or Compose command.")
            if self._in_docker else tr("Close and reopen Frame Forge to load the models.")
        )
        return f"{verified} {restart}"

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
