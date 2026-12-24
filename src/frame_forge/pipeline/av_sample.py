"""Record original camera frames and microphone PCM on one MKV timeline."""

from __future__ import annotations

import math
import queue
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from frame_forge.devices.sample_microphone import (
    NS_PER_SECOND,
    SAMPLE_RATE,
    AudioBlock,
    Microphone,
    PulseSampleMicrophone,
)
from frame_forge.logger import get_logger
from frame_forge.pipeline.sources import publish_sample

log = get_logger("pipeline.av_sample")
VIDEO_TIME_BASE = Fraction(1, 1_000_000)
AUDIO_TIME_BASE = Fraction(1, SAMPLE_RATE)


class AvFrameTap:
    """Copy frames before effects without blocking the preview on the encoder."""

    def __init__(self, duration_seconds: float | None, *, queue_size: int = 12) -> None:
        self.duration_ns = round(duration_seconds * NS_PER_SECOND) if duration_seconds is not None else None
        self._lock = threading.RLock()
        self.frames: queue.Queue[tuple[np.ndarray, int, float]] = queue.Queue(maxsize=queue_size)
        self.start_ns: int | None = None
        self.end_reached = threading.Event()
        self.stopped = threading.Event()
        self.error: RuntimeError | None = None
        self._previous_ns: int | None = None
        self._armed_ns = time.monotonic_ns()

    def fail(self, reason: str) -> None:
        with self._lock:
            if not self.end_reached.is_set() and not self.stopped.is_set():
                self.error = RuntimeError(reason)
                self.stopped.set()

    def finish(self) -> None:
        with self._lock:
            if self.start_ns is None:
                raise RuntimeError("No video frames recorded")
            self.duration_ns = max(1, time.monotonic_ns() - self.start_ns)
            self.end_reached.set()

    def push(self, frame: np.ndarray, timestamp_ns: int, fps: float) -> bool:
        with self._lock:
            return self._push(frame, timestamp_ns, fps)

    def _push(self, frame: np.ndarray, timestamp_ns: int, fps: float) -> bool:
        if self.stopped.is_set() or self.end_reached.is_set():
            return False
        if timestamp_ns < self._armed_ns:
            return True  # A frame already buffered by the camera when recording was armed.
        if self._previous_ns is not None and not 0 < timestamp_ns - self._previous_ns <= max(
            250_000_000, round(4 * NS_PER_SECOND / fps)
        ):
            self.fail("Camera timestamps stopped advancing or a capture gap occurred")
            return False
        self._previous_ns = timestamp_ns
        if self.start_ns is None:
            self.start_ns = timestamp_ns
        if self.duration_ns is not None and timestamp_ns >= self.start_ns + self.duration_ns:
            self.end_reached.set()
            return False
        try:
            self.frames.put_nowait((frame.copy(), timestamp_ns, fps))
        except queue.Full:
            self.fail("Camera recording queue overflow")
            return False
        return True

    def check(self, cancel: threading.Event) -> None:
        if cancel.is_set():
            raise RuntimeError("Recording cancelled")
        if self.error is not None:
            raise self.error


def record_av_sample(
    target: Path,
    source_name: str | Microphone | None,
    duration_seconds: float | None,
    capture: Callable[[AvFrameTap], AbstractContextManager],
    progress: Callable[[int], None] | None = None,
    cancel: threading.Event | None = None,
    *,
    stop: threading.Event | None = None,
    queue_size: int = 12,
) -> Path:
    if duration_seconds is None and stop is None:
        raise ValueError("Manual recording requires a stop event")
    if duration_seconds is not None and (not math.isfinite(duration_seconds) or duration_seconds <= 0):
        raise ValueError("Recording duration must be positive and finite")
    cancel = cancel if cancel is not None else threading.Event()
    if cancel.is_set():
        raise RuntimeError("Recording cancelled")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".recording-", dir=target.parent) as temp_dir:
        temporary = Path(temp_dir) / "sample.mkv"
        temporary.touch(mode=0o600, exist_ok=False)
        audio = nullcontext() if source_name is None else PulseSampleMicrophone(source_name)
        with audio as microphone:
            if microphone is not None:
                _wait_for_microphone(microphone, cancel)
            tap = AvFrameTap(duration_seconds, queue_size=queue_size)
            with capture(tap), av.open(str(temporary), mode="w", format="matroska") as output:
                writer = _AvWriter(output, tap, microphone is not None)
                _capture_media(tap, microphone, writer, cancel, progress, stop)
                writer.finish()
        _verify(temporary, writer.video_count, writer.audio_count, cancel)
        tap.check(cancel)
        saved = publish_sample(temporary, target)
        log.info("Saved %d frames and %d microphone samples to %s", writer.video_count, writer.audio_count, saved)
        return saved


def _wait_for_microphone(microphone: PulseSampleMicrophone, cancel: threading.Event) -> None:
    deadline = time.monotonic() + 5
    while microphone.blocks.empty():
        microphone.check()
        if cancel.wait(0.01):
            raise RuntimeError("Recording cancelled")
        if time.monotonic() >= deadline:
            raise RuntimeError("The recording microphone did not deliver audio")
    microphone.check(check_route=True)


def _capture_media(tap, microphone, writer, cancel, progress, stop) -> None:
    deadline = time.monotonic_ns() + (tap.duration_ns or 0) + 5 * NS_PER_SECOND
    manual = tap.duration_ns is None
    next_route_check = time.monotonic()
    percentage = -1
    pre_roll: deque[AudioBlock] = deque(maxlen=32)
    while True:
        tap.check(cancel)
        now = time.monotonic()
        if stop is not None and stop.is_set() and not tap.end_reached.is_set():
            tap.finish()
            deadline = time.monotonic_ns() + 5 * NS_PER_SECOND
        if microphone is not None:
            microphone.check(check_route=now >= next_route_check)
            if now >= next_route_check:
                next_route_check = now + 0.5
        if time.monotonic_ns() >= deadline and (not manual or tap.start_ns is None or tap.end_reached.is_set()):
            raise RuntimeError("Camera or microphone did not deliver the complete recording")
        try:
            frame, timestamp_ns, fps = tap.frames.get_nowait()
        except queue.Empty:
            video_written = False
        else:
            writer.write_video(frame, timestamp_ns, fps)
            while pre_roll:
                writer.write_audio(pre_roll.popleft())
            video_written = True
            if progress is not None and tap.duration_ns:
                current = min(99, 100 * (timestamp_ns - tap.start_ns) // tap.duration_ns)
                if current != percentage:
                    progress(current)
                    percentage = current

        if tap.end_reached.is_set() and tap.frames.empty() and writer.audio_complete:
            if microphone is not None:
                microphone.check(check_route=True)
            return
        if microphone is None:
            if not video_written:
                cancel.wait(0.005)
            continue
        try:
            block = microphone.blocks.get(timeout=0 if video_written else 0.01)
        except queue.Empty:
            continue
        if writer.video_count:
            writer.write_audio(block)
        else:
            pre_roll.append(block)


class _AvWriter:
    def __init__(self, output, tap: AvFrameTap, with_audio: bool) -> None:
        self.output = output
        self.tap = tap
        self.video = None
        self.audio = None
        self.video_count = 0
        self.audio_count = 0
        self.audio_start_pts: int | None = None
        self.with_audio = with_audio
        self.manual = tap.duration_ns is None

    @property
    def audio_end_pts(self) -> int | None:
        duration = self.tap.duration_ns
        return None if duration is None else round(Fraction(duration * SAMPLE_RATE, NS_PER_SECOND))

    @property
    def audio_complete(self) -> bool:
        if not self.with_audio:
            return True
        end = self.audio_end_pts
        return end is not None and self.audio_start_pts is not None and self.audio_start_pts + self.audio_count >= end

    def write_video(self, image: np.ndarray, timestamp_ns: int, fps: float) -> None:
        height, width = image.shape[:2]
        if self.video is None:
            self._open_streams(width, height, fps)
        codec = self.video.codec_context
        if (width, height) != (codec.width, codec.height):
            raise RuntimeError("Camera resolution changed during sample recording")
        frame = av.VideoFrame.from_ndarray(image, format="bgr24")
        frame.pts = round(Fraction(timestamp_ns - self.tap.start_ns, 1000))
        frame.time_base = VIDEO_TIME_BASE
        self.output.mux(self.video.encode(frame))
        self.video_count += 1

    def _open_streams(self, width: int, height: int, fps: float) -> None:
        if width % 2 or height % 2:
            raise RuntimeError("H.264 sample recording requires an even camera width and height")
        options = {"preset": "veryfast", "crf": "18"}
        if self.manual:
            options.update(preset="ultrafast", tune="zerolatency")
        self.video = self.output.add_stream("libx264", rate=Fraction(fps).limit_denominator(1001), options=options)
        codec = self.video.codec_context
        codec.width = width
        codec.height = height
        codec.pix_fmt = "yuv420p"
        codec.time_base = VIDEO_TIME_BASE
        codec.gop_size = max(1, math.floor(2 * fps))
        codec.max_b_frames = 0
        codec.thread_count = 4
        if self.with_audio:
            self.audio = self.output.add_stream("flac", rate=SAMPLE_RATE)
            self.audio.codec_context.layout = "mono"
            self.audio.codec_context.format = "s16"

        # Matroska's creation_time is written from the capture origin, independent of encoder latency.
        wall_ns = time.time_ns() - (time.monotonic_ns() - self.tap.start_ns)
        started_at = datetime.fromtimestamp(wall_ns / NS_PER_SECOND, UTC)
        self.output.metadata["creation_time"] = started_at.isoformat(timespec="microseconds")

    def write_audio(self, block: AudioBlock) -> None:
        end = self.audio_end_pts
        if self.audio_complete:
            return
        pcm = np.frombuffer(block.pcm, dtype="<i2")
        block_pts = round(Fraction((block.timestamp_ns - self.tap.start_ns) * SAMPLE_RATE, NS_PER_SECOND))
        if self.audio_start_pts is None:
            skip = max(0, -block_pts)
            if skip >= pcm.size:
                return
            pcm = pcm[skip:]
            self.audio_start_pts = block_pts + skip
            if (end is not None and self.audio_start_pts >= end) or self.audio_start_pts > SAMPLE_RATE // 10:
                raise RuntimeError("The microphone did not deliver audio at the start of the sample")
        else:
            expected_pts = self.audio_start_pts + self.audio_count
            if abs(block_pts - expected_pts) > SAMPLE_RATE // 10:
                raise RuntimeError("Microphone timestamps indicate missing audio or a clock discontinuity")

        # Preserve every contiguous captured sample at its native rate. Pulse timestamps
        # validate the timing of the blocks without introducing gaps from packet jitter.
        current_pts = self.audio_start_pts + self.audio_count
        if end is not None:
            pcm = pcm[: end - current_pts]
        frame = av.AudioFrame.from_ndarray(pcm[None, :], format="s16", layout="mono")
        frame.sample_rate = SAMPLE_RATE
        frame.pts = current_pts
        frame.time_base = AUDIO_TIME_BASE
        self.output.mux(self.audio.encode(frame))
        self.audio_count += pcm.size

    def finish(self) -> None:
        if not self.video_count or not self.audio_complete:
            raise RuntimeError("The recording lacks complete video or microphone audio")
        self.output.mux(self.video.encode(None))
        if self.audio is not None:
            self.output.mux(self.audio.encode(None))


def _verify(path: Path, expected_frames: int, expected_samples: int, cancel: threading.Event) -> None:
    with av.open(str(path)) as clip:
        audio_tracks = int(expected_samples > 0)
        if len(clip.streams) != 1 + audio_tracks or len(clip.streams.video) != 1 or len(clip.streams.audio) != audio_tracks:
            raise RuntimeError("The sample does not contain the expected video and audio tracks")
        video = clip.streams.video[0].codec_context
        if (video.name, video.pix_fmt) != ("h264", "yuv420p"):
            raise RuntimeError("The sample does not contain the expected H.264 video")
        if audio_tracks:
            audio = clip.streams.audio[0].codec_context
            if (audio.name, audio.format.name, audio.sample_rate, audio.channels) != ("flac", "s16", SAMPLE_RATE, 1):
                raise RuntimeError("The sample does not contain the expected FLAC audio")
        frames = samples = 0
        last_pts = {}
        for packet in clip.demux():
            if cancel.is_set():
                raise RuntimeError("Recording cancelled")
            for frame in packet.decode():
                stream_index = packet.stream.index
                if frame.pts is None or frame.pts <= last_pts.get(stream_index, -1):
                    raise RuntimeError("Invalid sample timestamps")
                last_pts[stream_index] = frame.pts
                if packet.stream.type == "video":
                    frames += 1
                else:
                    samples += frame.samples
        if (frames, samples) != (expected_frames, expected_samples):
            raise RuntimeError("The sample could not be decoded completely")
