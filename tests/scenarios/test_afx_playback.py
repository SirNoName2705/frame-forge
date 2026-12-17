import os
import signal
import sys
from threading import Event, Thread
from time import monotonic, sleep

import numpy as np
import pytest

from frame_forge import afx_playback
from frame_forge.afx_playback import AfxPlaybackError, play_afx_blocks


@pytest.fixture
def desktop_player(tmp_path, monkeypatch):
    tool = tmp_path / "pw-play"
    monkeypatch.setenv("PATH", str(tmp_path))
    launch = afx_playback.subprocess.Popen
    children = []

    def track_player(*args, **kwargs):
        child = launch(*args, **kwargs)
        children.append(child)
        return child

    def install(body):
        tool.write_text(f"#!{sys.executable}\n{body}")
        tool.chmod(0o700)

    monkeypatch.setattr(afx_playback.subprocess, "Popen", track_player)
    yield install, children

    for child in children:
        assert child.stdin.closed
        # A reaped child PID cannot be waited on again.
        with pytest.raises(ChildProcessError):
            os.waitpid(child.pid, os.WNOHANG)


def test_default_playback_preserves_read_only_float_pcm_and_short_end(tmp_path, desktop_player):
    install, children = desktop_player
    output = tmp_path / "pcm"
    install(f"""
import sys
from pathlib import Path
assert sys.argv[1:] == ['--raw', '--rate', '48000', '--channels', '1', '--format', 'f32', '-']
Path({str(output)!r}).write_bytes(sys.stdin.buffer.read())
""")
    pcm = np.linspace(-1, 1, 973, dtype=np.float32)
    pcm.flags.writeable = False
    blocks = [pcm[:480], pcm[480:960], pcm[960:]]

    for _ in range(2):
        assert play_afx_blocks(blocks, stop_event=Event()) is True
        assert output.read_bytes() == pcm.tobytes()
    assert len(children) == 2


def test_unavailable_audio_output_includes_player_diagnostic(desktop_player):
    install, children = desktop_player
    install("import sys\nsys.stderr.write('no audio sink available\\n')\nsys.exit(1)\n")

    with pytest.raises(AfxPlaybackError, match="no audio sink available"):
        play_afx_blocks([np.zeros(480, dtype=np.float32)], stop_event=Event())
    assert len(children) == 1


def test_missing_player_and_preexisting_stop(desktop_player):
    _, children = desktop_player
    stop = Event()
    with pytest.raises(AfxPlaybackError, match="pw-play.*not found"):
        play_afx_blocks([], stop_event=stop)
    stop.set()
    assert play_afx_blocks([], stop_event=stop) is False
    assert not children


def test_source_error_propagates_and_reaps_player(desktop_player):
    install, children = desktop_player
    install("import sys\nsys.stdin.buffer.read()\n")

    def blocks():
        yield np.zeros(480, dtype=np.float32)
        raise RuntimeError("could not read next source block")

    with pytest.raises(RuntimeError, match="could not read next source block"):
        play_afx_blocks(blocks(), stop_event=Event())
    assert len(children) == 1


@pytest.mark.parametrize("draining", [False, True])
def test_stop_reaps_unresponsive_player(tmp_path, monkeypatch, desktop_player, draining):
    install, children = desktop_player
    ready = tmp_path / "ready"
    install(f"""
import signal
import sys
from pathlib import Path
signal.signal(signal.SIGTERM, signal.SIG_IGN)
if {draining!r}:
    sys.stdin.buffer.read()
Path({str(ready)!r}).touch()
signal.pause()
""")
    monkeypatch.setattr(afx_playback, "_TERMINATE_TIMEOUT", 0.05)
    stop = Event()
    stop_requested = []

    def stop_when_ready():
        deadline = monotonic() + 2.0
        while not ready.exists() and monotonic() < deadline:
            sleep(0.01)
        stop_requested.append(monotonic())
        stop.set()

    requester = Thread(target=stop_when_ready)
    requester.start()
    try:
        frames = 480 if draining else 1_000_000
        assert play_afx_blocks([np.zeros(frames, dtype=np.float32)], stop_event=stop) is False
        assert ready.exists()
        assert monotonic() - stop_requested[0] < 1.0
        assert len(children) == 1 and children[0].returncode == -signal.SIGKILL
    finally:
        requester.join()


@pytest.mark.parametrize("draining", [False, True])
def test_no_playback_progress_times_out(monkeypatch, desktop_player, draining):
    install, children = desktop_player
    install("import signal\nsignal.pause()\n")
    monkeypatch.setattr(afx_playback, "_PLAYBACK_TIMEOUT", 0.2)

    frames = 480 if draining else 1_000_000
    with pytest.raises(AfxPlaybackError, match="Timed out .* the default audio output"):
        play_afx_blocks([np.zeros(frames, dtype=np.float32)], stop_event=Event())
    assert len(children) == 1
