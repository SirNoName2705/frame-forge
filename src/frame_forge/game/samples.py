"""Portable library of original Game capture clips and their source metadata."""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import av

from frame_forge.devices.capture_modes import CaptureMode
from frame_forge.devices.sample_microphone import Microphone
from frame_forge.game.audio import AudioRequest, list_sources, select_source
from frame_forge.pipeline.av_sample import record_av_sample

VIDEO_NAME = "source.mkv"


def list_samples(root: Path) -> tuple[Path, ...]:
    try:
        return tuple(sorted((
            folder / VIDEO_NAME for folder in root.iterdir()
            if not folder.name.startswith(".") and (folder / "metadata.json").is_file()
            and (folder / VIDEO_NAME).is_file()
        ), reverse=True))
    except OSError:
        return ()


def sample_aspect(path: Path) -> float | None:
    try:
        metadata = json.loads(path.with_name("metadata.json").read_text(encoding="utf-8"))
        aspect = float(metadata["input_aspect_ratio"])
        return aspect if math.isfinite(aspect) and aspect > 0 else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def record_game_sample(root: Path, mode: CaptureMode, aspect: float, audio: AudioRequest, capture, stop) -> Path:
    source = None
    if audio.enabled:
        selected = select_source(audio, list_sources())
        if selected is None:
            raise RuntimeError("No matching capture audio source · Choose a source")
        source = Microphone(selected.name, selected.label, selected.index)
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".recording-", dir=root) as directory:
        folder = Path(directory)
        # Leave room for short scheduling stalls while bounding the raw-frame queue to about 64 MiB.
        queue_size = max(1, min(round(mode.fps or 30.0), (64 * 1024**2) // (3 * mode.width * mode.height)))
        record_av_sample(folder / VIDEO_NAME, source, None, capture, stop=stop, queue_size=queue_size)
        # Reuse the capture origin written by the encoder as the library timestamp.
        with av.open(str(folder / VIDEO_NAME)) as clip:
            timestamp = datetime.fromisoformat(clip.metadata["creation_time"]).astimezone(UTC)
        metadata = {
            "width": mode.width,
            "height": mode.height,
            "fps": mode.fps or None,
            "format": mode.fourcc,
            "input_aspect_ratio": aspect,
            "timestamp": timestamp.isoformat(),
        }
        (folder / "metadata.json").write_text(json.dumps(metadata) + "\n", encoding="utf-8")
        saved = root / f"{timestamp:%Y-%m-%d_%H-%M-%S}-{uuid4().hex[:8]}"
        folder.rename(saved)
        return saved / VIDEO_NAME
