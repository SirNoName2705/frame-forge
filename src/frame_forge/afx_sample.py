"""Read the original microphone track of a local sample recording for AFX."""

import os
import stat
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from threading import Event

import av
import numpy as np
from numpy.typing import NDArray


class AfxSampleError(RuntimeError):
    """The selected sample cannot supply microphone PCM for the demo."""


@contextmanager
def open_afx_sample(
    path: str | os.PathLike[str], *, stop_event: Event,
) -> Iterator[Iterator[NDArray[np.float32]]]:
    """Decode the recorded mono FLAC track in order, without writing a WAV file."""
    if Path(path).suffix.lower() != ".mkv":
        raise AfxSampleError("Choose an MKV sample recorded with microphone audio.")

    with ExitStack() as resources:
        try:
            file = resources.enter_context(open(path, "rb", opener=_open_nonblocking))
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise AfxSampleError("Choose a regular local MKV sample")
            clip = resources.enter_context(av.open(file, format="matroska"))
        except (OSError, ValueError, av.FFmpegError) as exc:
            raise AfxSampleError(f"Could not open MKV sample: {exc}") from exc

        audio = clip.streams.audio
        if not audio:
            raise AfxSampleError("This sample has no audio track. Record a sample with microphone audio.")
        codec = audio[0].codec_context
        if len(audio) != 1 or (codec.name, codec.sample_rate, codec.channels) != ("flac", 48_000, 1):
            raise AfxSampleError("Choose an MKV sample with one 48 kHz mono FLAC track")

        yield resources.enter_context(closing(_decode_audio(clip, audio[0], stop_event)))


def _open_nonblocking(path: str, flags: int) -> int:
    return os.open(path, flags | os.O_NONBLOCK)


def _decode_audio(
    clip: av.container.InputContainer, stream: av.audio.stream.AudioStream, stop_event: Event,
) -> Iterator[NDArray[np.float32]]:
    decoded = False
    try:
        for packet in clip.demux(stream):
            if stop_event.is_set():
                return
            for frame in packet.decode():
                if frame.format.name != "s16":
                    raise AfxSampleError("Choose an MKV sample with 16-bit FLAC audio")
                decoded = True
                yield frame.to_ndarray()[0].astype(np.float32) / np.float32(32_768)
    except (OSError, av.FFmpegError) as exc:
        raise AfxSampleError(f"Could not decode MKV sample audio: {exc}") from exc
    if not decoded and not stop_event.is_set():
        raise AfxSampleError("This sample has no audio data. Record a sample with microphone audio.")
