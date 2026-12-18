"""Play synchronized sample PCM using the desktop sink's reported latency."""

import ctypes as c
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from threading import Event
from time import monotonic

import numpy as np
from numpy.typing import NDArray

from frame_forge.afx_playback import AfxPlaybackError
from frame_forge.sample_timing import SAMPLE_RATE, SampleClock


class _SampleSpec(c.Structure):
    _fields_ = [("format", c.c_int), ("rate", c.c_uint32), ("channels", c.c_uint8)]


class _BufferAttr(c.Structure):
    _fields_ = [
        ("maxlength", c.c_uint32), ("tlength", c.c_uint32), ("prebuf", c.c_uint32),
        ("minreq", c.c_uint32), ("fragsize", c.c_uint32),
    ]


@dataclass(slots=True)
class _PlaybackSpan:
    """Relate sink samples to media samples across a pause filled with silence."""

    output_end: int
    media_end: int
    advances: bool


def _load_pulse():
    try:
        lib = c.CDLL("libpulse-simple.so.0")
        pulse = c.CDLL("libpulse.so.0")
    except OSError as exc:
        raise AfxPlaybackError(f"Synchronized audio requires the PulseAudio client library: {exc}") from exc
    error_ptr = c.POINTER(c.c_int)
    lib.pa_simple_new.argtypes = [
        c.c_char_p, c.c_char_p, c.c_int, c.c_char_p, c.c_char_p, c.POINTER(_SampleSpec),
        c.c_void_p, c.POINTER(_BufferAttr), error_ptr,
    ]
    lib.pa_simple_new.restype = c.c_void_p
    lib.pa_simple_free.argtypes = [c.c_void_p]
    lib.pa_simple_free.restype = None
    lib.pa_simple_write.argtypes = [c.c_void_p, c.c_void_p, c.c_size_t, error_ptr]
    lib.pa_simple_write.restype = c.c_int
    lib.pa_simple_get_latency.argtypes = [c.c_void_p, error_ptr]
    lib.pa_simple_get_latency.restype = c.c_uint64
    pulse.pa_strerror.argtypes = [c.c_int]
    pulse.pa_strerror.restype = c.c_char_p
    return lib, pulse.pa_strerror


def play_synchronized_blocks(
    blocks: Iterable[NDArray[np.float32]], *, clock: SampleClock, stop_event: Event,
) -> None:
    """Feed the default PipeWire-Pulse sink until stopped, publishing its media position."""
    lib, describe_error = _load_pulse()
    error = c.c_int()
    error_ptr = c.byref(error)

    def playback_error(action: str) -> AfxPlaybackError:
        return AfxPlaybackError(f"Could not {action}: {describe_error(error.value).decode(errors='replace')}")

    # PA_SAMPLE_FLOAT32LE / PA_STREAM_PLAYBACK. Request roughly 40 ms of PCM buffering.
    spec = _SampleSpec(5, SAMPLE_RATE, 1)
    attributes = _BufferAttr(-1, SAMPLE_RATE * 4 * 40 // 1000, -1, -1, -1)
    stream = lib.pa_simple_new(None, b"Frame Forge", 1, None, b"Sample loop", c.byref(spec), None,
                               c.byref(attributes), error_ptr)
    if not stream:
        raise playback_error("open synchronized sample audio")
    try:
        while not stop_event.is_set() and not clock.video_ready.wait(0.02):
            pass
        written = media_written = 0
        spans: deque[_PlaybackSpan] = deque()
        source = iter(blocks)
        silence = np.zeros(SAMPLE_RATE // 100, dtype="<f4")
        while not stop_event.is_set():
            advances = not clock.transport.paused
            samples = next(source, None) if advances else silence
            if samples is None or stop_event.is_set():
                break
            output = np.zeros_like(samples) if clock.transport.muted.is_set() else samples
            pcm = output.astype("<f4", copy=False).tobytes()
            if lib.pa_simple_write(stream, pcm, len(pcm), error_ptr) < 0:
                raise playback_error("write synchronized sample audio")
            written += samples.size
            if advances:
                media_written += samples.size
            if spans and spans[-1].advances == advances:
                spans[-1].output_end = written
                spans[-1].media_end = media_written
            else:
                spans.append(_PlaybackSpan(written, media_written, advances))
            before = monotonic()
            latency = lib.pa_simple_get_latency(stream, error_ptr)
            after = monotonic()
            if latency == c.c_uint64(-1).value:
                raise playback_error("read sample audio latency")
            output_position = written - latency * SAMPLE_RATE / 1_000_000
            # The sink may still be playing the preceding span after a pause or resume click.
            while len(spans) > 1 and output_position >= spans[0].output_end:
                spans.popleft()
            span = spans[0]
            media_position = span.media_end
            if span.advances:
                media_position -= max(0.0, span.output_end - output_position)
            clock.update_audio(
                (before + after) / 2, media_position / SAMPLE_RATE, submitted=span.media_end / SAMPLE_RATE,
            )
    finally:
        # Disconnecting immediately drops queued PCM on stop or a clip selection change.
        lib.pa_simple_free(stream)
