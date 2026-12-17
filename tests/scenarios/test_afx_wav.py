import os
import wave
from contextlib import ExitStack

import numpy as np
import pytest

from frame_forge import afx_wav
from frame_forge.afx_wav import AfxWavError, open_afx_wav
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.effects.afx_denoiser import AfxDenoiserSession


def _write_wav(path, data, *, rate=48_000, channels=1, width=2):
    with wave.open(str(path), "wb") as file:
        file.setnchannels(channels)
        file.setsampwidth(width)
        file.setframerate(rate)
        file.writeframes(data)


@pytest.fixture
def opened_files(monkeypatch):
    files = []

    with ExitStack() as cleanup:
        def track_open(*args, **kwargs):
            file = cleanup.enter_context(open(*args, **kwargs))
            files.append(file)
            return file

        monkeypatch.setattr(afx_wav, "open", track_open, raising=False)
        yield files


def test_local_wav_through_bypass_including_short_final_block(tmp_path, opened_files):
    path = tmp_path / "synthetic.wav"
    pcm = np.resize(np.array([-32768, -1, 0, 1, 32767], dtype="<i2"), 973)
    _write_wav(path, pcm.tobytes())
    config = RuntimeConfig(resolve_paths(tmp_path))

    with open_afx_wav(path) as chunks, AfxDenoiserSession(config, bypass=True) as session:
        blocks = list(session.process_blocks(chunks))

    assert [block.shape for block in blocks] == [(480,), (480,), (13,)]
    assert all(block.dtype == np.float32 for block in blocks)
    np.testing.assert_array_equal(np.concatenate(blocks), pcm.astype(np.float32) / 32_768)
    assert len(opened_files) == 1 and opened_files[0].closed


def test_early_exit_closes_wav_and_allows_restart(tmp_path, opened_files):
    path = tmp_path / "synthetic.wav"
    _write_wav(path, bytes(20))

    with open_afx_wav(path, block_frames=4) as chunks:
        assert next(chunks).shape == (4,)

    assert len(opened_files) == 1 and opened_files[0].closed
    with pytest.raises(StopIteration):
        next(chunks)
    with open_afx_wav(path, block_frames=6) as chunks:
        assert [len(block) for block in chunks] == [6, 4]
    assert len(opened_files) == 2 and opened_files[1].closed


@pytest.mark.parametrize(
    "format_options",
    [{"rate": 44_100}, {"channels": 2}, {"width": 3}],
)
def test_unsupported_format_reports_supported_wav_and_closes_file(
    tmp_path, opened_files, format_options,
):
    path = tmp_path / "unsupported.wav"
    _write_wav(path, bytes(12), **format_options)

    with pytest.raises(AfxWavError, match="48 kHz mono 16-bit PCM WAV"), open_afx_wav(path):
        pytest.fail("Unsupported WAV reached the demo")

    assert len(opened_files) == 1 and opened_files[0].closed


def test_malformed_header_reports_supported_wav_and_closes_file(tmp_path, opened_files):
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"not audio")

    with pytest.raises(AfxWavError, match="48 kHz mono 16-bit PCM WAV"), open_afx_wav(path):
        pytest.fail("Malformed WAV reached the demo")

    assert len(opened_files) == 1 and opened_files[0].closed


def test_truncated_audio_reports_error_and_closes_file(tmp_path, opened_files):
    path = tmp_path / "truncated.wav"
    _write_wav(path, bytes(20))
    path.write_bytes(path.read_bytes()[:-2])

    with (
        pytest.raises(AfxWavError, match="Incomplete WAV audio data"),
        open_afx_wav(path, block_frames=4) as chunks,
    ):
        assert next(chunks).shape == (4,)
        list(chunks)

    assert len(opened_files) == 1 and opened_files[0].closed


def test_missing_wav_reports_open_error(tmp_path):
    with pytest.raises(AfxWavError, match="Could not open WAV file"), open_afx_wav(
        tmp_path / "missing.wav",
    ):
        pytest.fail("Missing WAV reached the demo")


def test_fifo_is_rejected_without_waiting_for_a_writer(tmp_path, monkeypatch, opened_files):
    path = tmp_path / "fifo.wav"
    os.mkfifo(path)
    system_open = os.open

    def check_flags(path, flags):
        assert flags & os.O_NONBLOCK
        return system_open(path, flags)

    monkeypatch.setattr(afx_wav.os, "open", check_flags)
    with pytest.raises(AfxWavError, match="regular local WAV file"), open_afx_wav(path):
        pytest.fail("FIFO reached the demo")

    assert len(opened_files) == 1 and opened_files[0].closed
