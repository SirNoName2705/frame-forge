"""Render local showcase videos. Run with uv run scripts/render_showcase_clips.py."""

import argparse
import math
from pathlib import Path

from frame_forge.config import load_runtime_config
from frame_forge.runtime_env import ensure_nvidia_runtime_env


def crop_rect(value):
    try:
        x, y, w, h = map(int, value.split(","))
        if min(x, y) < 0 or min(w, h) <= 0:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("expected x,y,width,height in pixels") from None
    return x, y, w, h


def trim_interval(value):
    try:
        start, end = map(float, value.split(":"))
        if not (0 <= start < end and math.isfinite(end)):
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(
            "expected start:end in seconds, with 0 <= start < end"
        ) from None
    return start, end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="MP4 file or directory")
    parser.add_argument("--output-dir", type=Path, default=Path("local/showcase_renders"))
    parser.add_argument(
        "--preset", action="append", default=[], help="saved preset name (repeatable)"
    )
    parser.add_argument(
        "--preset-file",
        type=Path,
        action="append",
        default=[],
        metavar="PATH",
        help="load a Frame Forge YAML preset from PATH (repeatable)",
    )
    parser.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="override an EffectsSettings field for every selected profile (repeatable)",
    )
    parser.add_argument(
        "--profile",
        action="append",
        default=[],
        help=(
            "built-in showcase name (repeatable): eye_contact, gpu_blur, studio_dim, "
            "relight_glasshouse, relight_street_night, full_studio, image_tune"
        ),
    )
    parser.add_argument("--all-showcase", action="store_true", help="render all built-in profiles")
    parser.add_argument("--crop", type=crop_rect, help="override preset crop with x,y,width,height")
    parser.add_argument("--max-seconds", type=float)
    parser.add_argument(
        "--trim", type=trim_interval, help="render timestamps in [start,end), in seconds"
    )
    for kind in ("before", "after", "hstack"):
        parser.add_argument(
            f"--{kind}",
            action=argparse.BooleanOptionalAction,
            default=True,
            help=f"write the {kind} MP4 (default: on)",
        )
    parser.add_argument(
        "--sweep-webp",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="include a looping preview of the first eight seconds (default: on)",
    )
    args = parser.parse_args()
    if not any((args.before, args.after, args.hstack, args.sweep_webp)):
        parser.error("select at least one output format")
    if args.max_seconds is not None and not (
        math.isfinite(args.max_seconds) and args.max_seconds > 0
    ):
        parser.error("--max-seconds must be finite and positive")

    ensure_nvidia_runtime_env()
    cfg = load_runtime_config()
    from frame_forge.effects.eye_contact import preload_eye_contact_session
    from frame_forge.effects.vfx_studio import preload_vfx_studio_session

    preload_eye_contact_session(cfg.paths.arsdk_dir, cfg.gpu_id)
    preload_vfx_studio_session(cfg.paths.arsdk_dir, cfg.paths.vfxsdk_dir, cfg.gpu_id)

    # Import cv2/numpy only after native symbols have been loaded in this process.
    from frame_forge.showcase import render_batch

    try:
        render_batch(args, cfg)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, f"Render failed: {exc}\n")


if __name__ == "__main__":
    main()
