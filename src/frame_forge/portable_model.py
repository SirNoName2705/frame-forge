"""Install the optional OpenCV Zoo portrait model into the local data directory."""

import hashlib
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from urllib.request import urlopen

from frame_forge.logger import get_logger

NAME = "human_segmentation_pphumanseg_2023mar.onnx"
REVISION = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
URL = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/{REVISION}/models/human_segmentation_pphumanseg/{NAME}"
SHA256 = "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24"
SIZE = 6163938
DOWNLOAD_PROGRESS = "FRAME_FORGE_DOWNLOAD="
VERIFYING = "FRAME_FORGE_VERIFYING"


def model_path(local_dir: Path) -> Path:
    return local_dir / "models" / NAME


def valid_model(path: Path) -> bool:
    return (path.is_file() and path.stat().st_size == SIZE
            and hashlib.sha256(path.read_bytes()).hexdigest() == SHA256)


def install(local_dir: Path, report: Callable[[str], None] | None = None) -> None:
    path = model_path(local_dir)
    if valid_model(path):
        return
    if report:
        report(f"{DOWNLOAD_PROGRESS}0")
    data = bytearray()
    with urlopen(URL, timeout=30) as response:
        while len(data) <= SIZE:
            chunk = response.read1(min(128 * 1024, SIZE + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if report:
                report(f"{DOWNLOAD_PROGRESS}{min(len(data), SIZE)}")
    if report:
        report(VERIFYING)
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("PP-HumanSeg download failed its integrity check")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        staged = Path(staging) / NAME
        staged.write_bytes(data)
        staged.replace(path)


def _report_progress(message: str) -> None:
    sys.stdout.write(message + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        install(Path(sys.argv[1]), _report_progress)
    except (OSError, ValueError) as exc:
        get_logger("models").error("Could not install PP-HumanSeg: %s", exc)
        sys.exit(1)
