"""Reconstruct known field times using the local NVIDIA VFX SDK and RTX GPU."""

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from frame_forge.config import DEFAULT_GPU_ID
from frame_forge.effects.deinterlacing import VideoDeinterlacing
from frame_forge.game.chain import Stage, validate_chain
from frame_forge.game.pipeline import _EffectChain
from frame_forge.runtime_env import ensure_nvidia_runtime_env


def test_native_deinterlacing() -> None:
    if os.environ.get("FRAME_FORGE_TEST_NATIVE_DEINTERLACE") != "1":
        pytest.skip("Set FRAME_FORGE_TEST_NATIVE_DEINTERLACE=1 with the local VFX SDK and Deinterlacing model")
    subprocess.run([sys.executable, __file__], check=True, timeout=120)


def _moving_edge(height: int, field: int) -> np.ndarray:
    image = np.full((height, 720, 3), 32, dtype=np.uint8)
    image[:, 112 + 8 * field:260 + 8 * field] = (96, 160, 224)
    return image


def _woven_frames(height: int, order: int) -> list[np.ndarray]:
    frames = []
    for field in range(0, 12, 2):
        image = _moving_edge(height, field)
        image[1 - order::2] = _moving_edge(height, field + 1)[1 - order::2]
        frames.append(image)
    return frames


def _assert_fields(root: Path, gpu: int, height: int, order: int, mode: int) -> None:
    frames = _woven_frames(height, order)
    engine = VideoDeinterlacing(root, gpu, 720, height, mode=mode, field_order=order)
    try:
        for index in range(1, len(frames) - 1):
            outputs = engine.process(*frames[index - 1:index + 2])
            assert len(outputs) == mode + 1
            for field, frame in enumerate(outputs):
                assert frame.shape == frames[index].shape and frame.dtype == np.uint8
                expected = _moving_edge(height, 2 * index + field)
                other_field = _moving_edge(height, 2 * index + 1 - field)
                error = np.abs(frame.astype(np.int16) - expected).mean()
                assert error < 1
                assert error < np.abs(frame.astype(np.int16) - other_field).mean()
    finally:
        engine.close()


def _assert_chain(root: Path, gpu: int) -> None:
    sizes = validate_chain((
        Stage("deinterlace"),
        Stage("vfg"),
        Stage("vsr", params={"width": 1440, "height": 1152}),
    ), (720, 576), {}).sizes
    chain = _EffectChain(sizes, root, gpu)
    try:
        frames = _woven_frames(576, 0)
        batches = [chain.process(frame) for frame in frames]
        assert [len(batch) for batch in batches] == [0, 2, 4, 4, 4, 4]
        assert chain.rate_multiplier == 4
        # The first VFG pair begins at the preceding woven frame's second field.
        originals = (frames[-3], frames[-3], frames[-2], frames[-2])
        assert all(actual is expected for actual, expected in zip(chain.comparison_originals, originals, strict=True))
        assert all(image.shape == (1152, 1440, 3) for image in batches[-1])
        chain.start_clip()
        assert not chain.process(frames[0])
    finally:
        chain.close()


if __name__ == "__main__":
    paths = ensure_nvidia_runtime_env()
    gpu = int(os.environ.get("FRAME_FORGE_GPU_ID", str(DEFAULT_GPU_ID)))
    for height in (480, 576):
        for order in (0, 1):
            for mode in (0, 1):
                _assert_fields(paths.nvidia_dir, gpu, height, order, mode)
    _assert_chain(paths.nvidia_dir, gpu)
