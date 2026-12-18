import sys
import wave
from contextlib import ExitStack, contextmanager
from threading import Event, current_thread

import numpy as np
import pytest

from frame_forge import afx_demo, afx_wav
from frame_forge.afx_demo import AfxDemoController, AfxDemoState
from frame_forge.afx_playback import AfxPlaybackError
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.effects import afx_denoiser
from frame_forge.effects.afx_denoiser import AfxDenoiserError, AfxDenoiserSession


@pytest.fixture
def demo(tmp_path, wav_files):
    controller = AfxDemoController(RuntimeConfig(resolve_paths(tmp_path)))
    yield controller
    controller.stop()
    assert controller.wait(5)


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "synthetic.wav"
    pcm = np.arange(973, dtype="<i2") - 486
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, 48_000, 0, "NONE", "not compressed"))
        file.writeframes(pcm.astype("<i2").tobytes())
    return path, pcm


@pytest.fixture
def wav_files(monkeypatch):
    files = []

    with ExitStack() as cleanup:
        def track_open(*args, **kwargs):
            file = cleanup.enter_context(open(*args, **kwargs))
            files.append(file)
            return file

        monkeypatch.setattr(afx_wav, "open", track_open, raising=False)
        yield files


def test_bypass_demo_drains_and_reopens_without_gpu_or_sdk(
    demo, clip, tmp_path, monkeypatch, wav_files,
):
    path, pcm = clip
    output = tmp_path / "played-pcm"
    player = tmp_path / "pw-play"
    player.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "from pathlib import Path\n"
        f"Path({str(output)!r}).write_bytes(sys.stdin.buffer.read())\n",
    )
    player.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))

    def require_bypass(*_args):
        raise AssertionError("Bypass attempted to discover AFX")

    monkeypatch.setattr(afx_denoiser, "detect_afx_denoiser", require_bypass)

    assert demo.status.state is AfxDemoState.IDLE
    for _ in range(2):
        assert demo.start(path, bypass=True)
        assert demo.wait(5)
        assert demo.status.state is AfxDemoState.COMPLETED
        assert demo.status.error is None
        assert output.read_bytes() == (pcm.astype(np.float32) / 32_768).tobytes()
        assert wav_files[-1].closed
    assert len(wav_files) == 2


def test_demo_stop_waits_for_cleanup_before_reopening(demo, clip, monkeypatch, wav_files):
    path, _ = clip
    ready = Event()
    releasing = Event()
    released = Event()
    foreground = current_thread()
    order = []

    @contextmanager
    def session(config, settings):
        bypass = settings.bypass
        assert current_thread() is not foreground
        assert not wav_files[-1].closed
        with AfxDenoiserSession(config, bypass=bypass) as effect:
            yield effect
        order.append("session")

    def play(chunks, *, stop_event):
        if ready.is_set():
            return [len(block) for block in chunks] == [480, 480, 13]
        assert current_thread() is not foreground
        assert len(next(chunks)) == 480
        ready.set()
        assert stop_event.wait(5)
        releasing.set()
        assert released.wait(5)
        order.append("playback")
        return False

    monkeypatch.setattr(afx_demo, "AfxPipelineSession", session)
    monkeypatch.setattr(afx_demo, "play_afx_blocks", play)

    try:
        assert demo.start(path, bypass=True)
        assert ready.wait(5)
        assert demo.status.state is AfxDemoState.RUNNING
        assert not demo.start(path, bypass=True)
        assert demo.stop()
        assert releasing.wait(5)
        assert demo.status.state is AfxDemoState.STOPPING
        assert not demo.wait(0)
        assert not demo.start(path, bypass=True)
    finally:
        released.set()
    assert demo.wait(5)
    assert demo.status.state is AfxDemoState.STOPPED
    assert demo.status.error is None
    assert not demo.stop()
    assert order == ["playback", "session"]
    assert wav_files[0].closed

    assert demo.start(path, bypass=True)
    assert demo.wait(5)
    assert demo.status.state is AfxDemoState.COMPLETED
    assert wav_files[1].closed


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("format", "48 kHz mono 16-bit PCM WAV"),
        ("read", "Incomplete WAV audio data"),
        ("afx_start", "AFX denoiser library or 48 kHz model missing"),
        ("afx_run", "NvAFX_Run: CUDA operation failed"),
        ("playback", "no audio output"),
    ],
)
def test_demo_reports_failure_and_can_run_again(
    demo, clip, tmp_path, monkeypatch, wav_files, failure, message,
):
    path, _ = clip
    failing_path = path
    if failure in ("format", "read"):
        failing_path = tmp_path / "invalid.wav"
        failing_path.write_bytes(b"invalid" if failure == "format" else path.read_bytes()[:-2])

    closed_sessions = []

    class Session(AfxDenoiserSession):
        def __init__(self, config, settings):
            bypass = settings.bypass
            if not bypass and failure == "afx_start":
                raise AfxDenoiserError(message)
            super().__init__(config, bypass=True)
            self.fail_run = not bypass

        def process_blocks(self, chunks):
            for block in super().process_blocks(chunks):
                if self.fail_run:
                    raise AfxDenoiserError(message)
                yield block

        def close(self):
            super().close()
            closed_sessions.append(self)

    def drain(chunks, *, stop_event):
        for _ in chunks:
            if failure == "playback":
                raise AfxPlaybackError(message)
        return True

    monkeypatch.setattr(afx_demo, "AfxPipelineSession", Session)
    monkeypatch.setattr(afx_demo, "play_afx_blocks", drain)
    assert demo.start(failing_path, bypass=failure not in ("afx_start", "afx_run"))
    assert demo.wait(5)
    assert demo.status.state is AfxDemoState.FAILED
    assert message in demo.status.error
    assert len(closed_sessions) == (0 if failure in ("format", "afx_start") else 1)
    assert len(wav_files) == 1 and wav_files[0].closed

    monkeypatch.setattr(afx_demo, "play_afx_blocks", lambda chunks, **kwargs: bool(list(chunks)))
    assert demo.start(path, bypass=True)
    assert demo.wait(5)
    assert demo.status.state is AfxDemoState.COMPLETED
    assert demo.status.error is None
    assert len(wav_files) == 2 and wav_files[1].closed
