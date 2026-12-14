"""Concatenate local sample clips and compare early and late VSR in the full effects chain."""

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from frame_forge.config import resolve_paths


def video_stream(path):
    result = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height,pix_fmt,time_base,r_frame_rate,nb_frames",
            "-of",
            "json",
            str(path),
        ]
    )
    return json.loads(result)["streams"][0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    paths = resolve_paths()
    clips = sorted(
        (p for p in paths.samples_dir.glob("*.mp4") if p.name != "all-samples.mp4"),
        key=lambda p: [
            int(part) if part.isdigit() else part for part in re.split(r"(\d+)", p.name)
        ],
    )
    if not clips:
        parser.error("No local MP4 samples found")
    manifest = []
    format_info = None
    count = 0
    for clip in clips:
        stream = video_stream(clip)
        frames = int(stream.pop("nb_frames"))
        if format_info and stream != format_info:
            parser.error(f"{clip.name} has an incompatible format for lossless concatenation")
        format_info = stream
        manifest.append({"clip": clip.name, "first_frame": count, "frames": frames})
        count += frames
    output = args.output_dir or paths.local_dir / "benchmarks/vsr" / datetime.now(UTC).strftime(
        "all-%Y%m%dT%H%M%S.%fZ"
    )
    output.mkdir(parents=True)
    (output / "clips.json").write_text(json.dumps(manifest, indent=2) + "\n")
    playlist = output / "clips.ffconcat"
    playlist.write_text(
        "".join("file '" + str(p.resolve()).replace("'", "'\\''") + "'\n" for p in clips)
    )
    combined = output / "all-samples.mp4"
    ffmpeg = ["ffmpeg", "-v", "error", "-nostdin", "-n"]
    subprocess.run(
        [
            *ffmpeg,
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            playlist,
            "-map",
            "0:v:0",
            "-c",
            "copy",
            combined,
        ],
        check=True,
    )
    if int(video_stream(combined)["nb_frames"]) != count:
        raise RuntimeError("Concatenation changed the frame count")
    candidates = [
        ("bicubic-late", "crop,denoise,eye_contact,background,bicubic,image_tune"),
        ("vsr-early", "crop,denoise,vsr,eye_contact,background,image_tune"),
        ("vsr-late", "crop,denoise,eye_contact,background,vsr,image_tune"),
    ]
    for name, chain in candidates:
        subprocess.run(
            [
                sys.executable,
                Path(__file__).with_name("vsr.py"),
                combined,
                "--chain",
                chain,
                "--warmup",
                "0",
                "--frames",
                str(count),
                "--video",
                "--relight",
                "--output-dir",
                output / name,
            ],
            check=True,
        )

    inputs = [f"{name}/custom.mp4" for name, _ in candidates]
    labels = ["Bicubic late", "VSR High early", "VSR High late"]
    filters = [
        f"[{i}:v]crop=640:1080:(iw-640)/2:0,drawtext=text='{label}':x=16:y=16:"
        f"fontsize=26:fontcolor=white:box=1:boxcolor=black@0.7[v{i}]"
        for i, label in enumerate(labels)
    ]
    filters.append("[v0][v1][v2]hstack=inputs=3")
    subprocess.run(
        [
            *ffmpeg,
            *(arg for file in inputs for arg in ("-i", output / file)),
            "-filter_complex_threads",
            "2",
            "-filter_complex",
            ";".join(filters),
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "veryfast",
            "-crf",
            "12",
            output / "comparison.mp4",
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
