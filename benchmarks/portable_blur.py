"""Measure both CPU background modes on a local clip at 720p."""

import argparse
import time
from pathlib import Path

import cv2
import numpy as np

from frame_forge.config import resolve_paths
from frame_forge.effects.portable import PortableBackground


def measure(clip, backend, mode, frames):
    cap = cv2.VideoCapture(str(clip))
    samples = []
    try:
        for i in range(frames + 10):
            ok, frame = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
            if not ok:
                raise SystemExit(f"Cannot decode {clip}")
            frame = cv2.resize(frame, (1280, 720))
            start = time.perf_counter()
            backend.apply(frame, enabled=True, strength=0.65, mode=mode, studio_dim_darkness=0.45)
            elapsed = (time.perf_counter() - start) * 1000
            if not backend.is_available:
                raise SystemExit("CPU inference failed")
            if i >= 10:
                samples.append(elapsed)
    finally:
        cap.release()
    p50, p95 = np.percentile(samples, (50, 95))
    over = np.count_nonzero(np.array(samples) > 1000 / 30)
    print(f"{mode}: p50={p50:.2f} ms  p95={p95:.2f} ms  over 33.3 ms={over}/{frames}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("--frames", type=int, default=300)
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be positive")
    backend = PortableBackground(resolve_paths().nvidia_dir)
    if not backend.is_available:
        parser.error("Install the laptop background model in Models & Setup first.")
    try:
        for mode in ("bokeh", "studio_dim"):
            measure(args.clip, backend, mode, args.frames)
    finally:
        backend.close()


if __name__ == "__main__":
    main()
