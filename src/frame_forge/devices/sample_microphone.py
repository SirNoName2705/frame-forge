"""Timestamped, unfiltered PCM from the current or explicitly selected PipeWire-Pulse source."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import Self
from uuid import uuid4

import av

SAMPLE_RATE = 48_000
NS_PER_SECOND = 1_000_000_000


@dataclass(frozen=True, slots=True)
class Microphone:
    name: str
    label: str
    index: int


@dataclass(frozen=True, slots=True)
class AudioBlock:
    timestamp_ns: int
    pcm: bytes


def _pulse_list(kind: str) -> list[dict]:
    try:
        result = subprocess.run(
            ["pactl", "--format=json", "list", kind],
            capture_output=True, text=True, timeout=2, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Cannot query PipeWire-Pulse {kind}: {exc}") from exc


def list_sample_microphones() -> list[Microphone]:
    microphones = []
    for source in _pulse_list("sources"):
        properties = source.get("properties", {})
        # Restrict the choices to physical ALSA or Bluetooth inputs.
        if (
            properties.get("media.class") == "Audio/Source"
            and properties.get("device.api") in {"alsa", "bluez5"}
            and properties.get("node.virtual") != "true"
            and not source["name"].endswith(".monitor")
        ):
            microphones.append(Microphone(source["name"], source["description"], source["index"]))
    return microphones


def default_microphone_name() -> str:
    try:
        result = subprocess.run(
            ["pactl", "get-default-source"], capture_output=True, text=True, timeout=2, check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Cannot query the PipeWire-Pulse default source: {exc}") from exc
    return result.stdout.strip()


def resolve_recording_microphone(source_name: str) -> Microphone:
    if source_name:
        for microphone in list_sample_microphones():
            if microphone.name == source_name:
                return microphone
        raise RuntimeError(f"The selected recording microphone is unavailable: {source_name}")

    default_name = default_microphone_name()
    # The system default may be a virtual source, including EasyEffects.
    for source in _pulse_list("sources"):
        if source["name"] == default_name:
            return Microphone(source["name"], source["description"], source["index"])
    raise RuntimeError("The PipeWire-Pulse default microphone is unavailable")


class PulseSampleMicrophone:
    """Expose the Pulse capture timestamps on the host's monotonic clock."""

    def __init__(self, source_name: str) -> None:
        self.source = resolve_recording_microphone(source_name)
        self._explicit_source = bool(source_name)
        self.blocks: queue.Queue[AudioBlock] = queue.Queue(maxsize=128)
        self._stop = threading.Event()
        self._error: Exception | None = None
        self._name = f"frame-forge-sample-{uuid4().hex}"
        self._process: subprocess.Popen | None = None

    def _command(self) -> list[str]:
        return [
            "ffmpeg", "-v", "error", "-nostdin", "-copyts",
            "-f", "pulse", "-wallclock", "1",
            "-sample_rate", str(SAMPLE_RATE), "-channels", "1", "-fragment_size", "1920",
            "-stream_name", self._name, "-i", self.source.name, "-map", "0:a:0",
            "-c:a", "copy", "-flush_packets", "1", "-f", "nut", "pipe:1",
        ]

    def __enter__(self) -> Self:
        # Keep the Pulse wall clock mapping fixed for the duration of the recording.
        before = time.monotonic_ns()
        self._wall_offset_ns = time.time_ns() - (before + time.monotonic_ns()) // 2
        properties = "node.dont-fallback=true node.dont-reconnect=true"
        if self._explicit_source:
            # Prevent session policy from moving a fixed hardware choice to a virtual source.
            properties += " node.dont-move=true"
        self._stderr = tempfile.TemporaryFile()
        try:
            self._process = subprocess.Popen(
                self._command(), stdout=subprocess.PIPE, stderr=self._stderr,
                env={**os.environ, "PULSE_PROP": properties},
            )
        except OSError as exc:
            self._stderr.close()
            raise RuntimeError(f"Cannot start FFmpeg microphone capture: {exc}") from exc
        self._reader = threading.Thread(target=self._read, name="ff-sample-microphone", daemon=True)
        self._reader.start()
        return self

    def _read(self) -> None:
        try:
            with av.open(
                self._process.stdout, format="nut", options={"probesize": "32", "analyzeduration": "1"}
            ) as source:
                codec = source.streams.audio[0].codec_context
                if (codec.name, codec.sample_rate, codec.channels) != ("pcm_s16le", SAMPLE_RATE, 1):
                    raise RuntimeError("Unexpected microphone PCM format")
                for packet in source.demux(audio=0):
                    if self._stop.is_set():
                        return
                    if not packet.size:
                        continue
                    if packet.pts is None or packet.size % 2:
                        raise RuntimeError("Invalid microphone samples or timestamp")
                    timestamp_ns = round(packet.pts * packet.time_base * NS_PER_SECOND) - self._wall_offset_ns
                    self.blocks.put_nowait(AudioBlock(timestamp_ns, bytes(packet)))
            if not self._stop.is_set():
                raise RuntimeError("Microphone stream ended")
        except queue.Full:
            self._error = RuntimeError("Microphone recording queue overflow")
        except Exception as exc:  # noqa: BLE001 - delivered to the recording worker
            self._error = exc

    def check(self, *, check_route: bool = False) -> None:
        if self._error or self._process.poll() is not None:
            self._stderr.seek(0)
            details = self._stderr.read(4096).decode(errors="replace").strip()
            raise RuntimeError(f"Microphone capture failed: {details or self._error or 'FFmpeg exited'}")
        if check_route:
            for stream in _pulse_list("source-outputs"):
                if stream.get("properties", {}).get("media.name") == self._name:
                    if stream["source"] == self.source.index:
                        return
                    break
            raise RuntimeError("The recording microphone was disconnected or changed")

    def __exit__(self, *_exc_info) -> None:
        self._stop.set()
        if self._process.poll() is None:
            self._process.kill()
        self._process.wait()
        self._reader.join()
        self._process.stdout.close()
        self._stderr.close()
