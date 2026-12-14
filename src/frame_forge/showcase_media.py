"""Streaming MP4 encoders and a bounded, looping README preview."""

import math
import shutil
import subprocess
from contextlib import contextmanager
from itertools import pairwise

import cv2
import numpy as np


@contextmanager
def video_writer(path, size, fps, *, crf=23):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
        if not writer.isOpened():
            raise OSError(f"Could not open video writer for {path}")
        try:
            yield writer.write
        finally:
            writer.release()
        return

    width, height = size
    command = [
        ffmpeg,
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "bgr24",
        "-video_size",
        f"{width}x{height}",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-filter_threads",
        "1",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(path),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        try:
            yield lambda frame: proc.stdin.write(memoryview(np.ascontiguousarray(frame)))
        finally:
            proc.stdin.close()
        if proc.wait():
            raise OSError(f"ffmpeg could not finish {path}")


class SweepPreview:
    """Keep up to eight seconds of downscaled frames, sampled at at most 12 FPS."""

    def __init__(self, fps):
        self.fps = fps
        self.step = max(1, math.ceil(fps / 12))
        self.frames = []

    def sample(self, index, before, after):
        if index % self.step or index >= 8 * self.fps:
            return
        h, w = before.shape[:2]
        scale = min(1, 480 / max(w, h))
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        self.frames.append(
            tuple(cv2.resize(f, size, interpolation=cv2.INTER_AREA) for f in (before, after))
        )

    def save(self, path, frame_count):
        animation = cv2.Animation()
        images = []
        for i, (before, after) in enumerate(self.frames):
            w = before.shape[1]
            phase = 2 * math.pi * i / len(self.frames)
            split = round((w - 1) * (0.5 - 0.48 * math.cos(phase)))
            after[:, :split] = before[:, :split]
            after[:, split : split + 2] = 255
            images.append(after)
        times = [round(i * self.step * 1000 / self.fps) for i in range(len(images))]
        times.append(round(min(frame_count / self.fps, 8) * 1000))
        animation.frames = images
        animation.durations = [max(1, b - a) for a, b in pairwise(times)]
        animation.loop_count = 0
        if not cv2.imwriteanimation(str(path), animation, [cv2.IMWRITE_WEBP_QUALITY, 78]):
            raise OSError(f"Could not encode WebP {path}")
