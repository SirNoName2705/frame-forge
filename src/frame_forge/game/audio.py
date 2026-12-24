"""Low-latency, unfiltered capture-card playback owned by Game Forge."""

from dataclasses import dataclass
from pathlib import Path
from subprocess import DEVNULL, Popen, TimeoutExpired
from threading import Condition, Thread
from time import monotonic
from uuid import uuid4

from frame_forge.devices.audio_hooks import pulse_list, run_pactl


@dataclass(frozen=True, slots=True)
class AudioSource:
    name: str
    label: str
    usb_device: Path | None
    index: int = -1


@dataclass(frozen=True, slots=True)
class AudioRequest:
    device: str = ""
    source: str = ""
    enabled: bool = False
    volume: int = 100
    muted: bool = False


def usb_device(path: Path) -> Path | None:
    for parent in (path, *path.parents):
        if (parent / "idVendor").is_file() and (parent / "idProduct").is_file():
            return parent
    return None


def list_sources() -> tuple[AudioSource, ...]:
    sources = []
    for source in pulse_list("sources"):
        properties = source.get("properties", {})
        name = source["name"]
        if properties.get("media.class") != "Audio/Source" or name.endswith(".monitor"):
            continue
        path = properties.get("sysfs.path")
        physical = usb_device((Path("/sys") / path.lstrip("/")).resolve()) if path else None
        sources.append(AudioSource(name, source["description"], physical, source["index"]))
    return tuple(sources)


def select_source(request: AudioRequest, sources: tuple[AudioSource, ...]) -> AudioSource | None:
    if request.source:
        return next((source for source in sources if source.name == request.source), None)
    if not request.device:
        return None
    device = Path(request.device).resolve().name
    physical = usb_device((Path("/sys/class/video4linux") / device / "device").resolve())
    if physical is None:
        return None
    matches = [source for source in sources if source.usb_device == physical]
    return matches[0] if len(matches) == 1 else None


class _Playback:
    def __init__(self, source: str, sink: str) -> None:
        self.route = source, sink
        self._name = "game-forge-" + uuid4().hex
        self._controls = None
        self._waiting_since = monotonic()
        self._process = Popen(
            [
                "pw-loopback", "-n", self._name, "-l", "25", "-C", source, "-P", sink,
                "-i", "node.dont-fallback=true node.dont-move=true node.dont-reconnect=true",
                "-o", f"node.name={self._name} media.name=Game-Forge node.dont-fallback=true",
            ],
            stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
        )

    def apply(self, request: AudioRequest) -> bool:
        if self._process.poll() is not None:
            raise RuntimeError("pw-loopback exited. Check the selected PipeWire source and output.")
        stream = next(
            (stream for stream in pulse_list("sink-inputs")
             if stream.get("properties", {}).get("node.name") == self._name),
            None,
        )
        if stream is None:
            if monotonic() - self._waiting_since > 3:
                raise RuntimeError("The PipeWire playback stream is unavailable.")
            return False
        self._waiting_since = monotonic()
        index = str(stream["index"])
        controls = index, request.volume, request.muted
        if controls != self._controls:
            if request.muted:
                run_pactl("set-sink-input-mute", index, "1")
            run_pactl("set-sink-input-volume", index, f"{request.volume}%")
            if not request.muted:
                run_pactl("set-sink-input-mute", index, "0")
            self._controls = controls
        return True

    def close(self) -> None:
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=1)
            except TimeoutExpired:
                self._process.kill()
                self._process.wait()


class CaptureAudio:
    """Keep device discovery and route changes off the Qt thread."""

    def __init__(self) -> None:
        self._condition = Condition()
        self._request = AudioRequest()
        self._view: tuple[tuple[AudioSource, ...], str] = (), "Audio off"
        self._closed = False
        self._thread = Thread(target=self._run, name="game-capture-audio")
        self._thread.start()

    def configure(self, request: AudioRequest) -> None:
        with self._condition:
            if request != self._request:
                self._request = request
                self._condition.notify_all()

    def snapshot(self) -> tuple[tuple[AudioSource, ...], str]:
        with self._condition:
            return self._view

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        self._thread.join()

    def _run(self) -> None:
        playback = None
        try:
            while True:
                with self._condition:
                    if self._closed:
                        return
                    request = self._request
                sources, interval = (), 1.0
                try:
                    if not request.enabled and playback is not None:
                        playback.close()
                        playback = None
                    sources = list_sources()
                    source = select_source(request, sources) if request.enabled else None
                    status = "Audio off"
                    if request.enabled:
                        status = "No matching capture audio source · Choose a source"
                    if source is not None:
                        sink = run_pactl("get-default-sink")
                        route = source.name, sink
                        if playback is not None and playback.route != route:
                            playback.close()
                            playback = None
                        if playback is None and not request.muted:
                            playback = _Playback(*route)
                        if playback is None or playback.apply(request):
                            status = f"{source.label} · {'Muted' if request.muted else 'Playing'}"
                        else:
                            status, interval = "Connecting capture audio…", 0.05
                    elif playback is not None:
                        playback.close()
                        playback = None
                except (OSError, RuntimeError) as exc:
                    if playback is not None:
                        playback.close()
                        playback = None
                    status = f"Capture audio unavailable · {exc}" if request.enabled else "Audio off"
                with self._condition:
                    self._view = sources, status
                    self._condition.wait_for(
                        lambda request=request: self._closed or self._request != request, timeout=interval,
                    )
        finally:
            if playback is not None:
                playback.close()
