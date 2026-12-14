"""Compare VSR pipeline orders on a local video without a camera or GUI."""

from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import itertools
import json
import multiprocessing
import re
import shutil
import subprocess
import sys
import threading
import time
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean

from frame_forge.config import DEFAULT_GPU_ID, DEFAULT_HEIGHT, DEFAULT_WIDTH, resolve_paths
from frame_forge.pipeline_spec import (
    EARLY_PIPELINE_ORDER,
    GPU_STAGES,
    PIPELINE_ORDER,
    SAMPLE_STAGES,
    VSR_QUALITIES,
)

OUTPUT_SIZE = DEFAULT_WIDTH, DEFAULT_HEIGHT
GPU_PERIOD_SECONDS = 0.1


def parse_order(value):
    order = tuple(stage.strip() for stage in value.split(","))
    if len(set(order)) != len(order) or any(stage not in SAMPLE_STAGES for stage in order):
        raise argparse.ArgumentTypeError(f"use unique stages from {', '.join(SAMPLE_STAGES)}")
    if "crop" in order and order[0] != "crop":
        raise argparse.ArgumentTypeError("crop must be the first stage")
    return order


def parse_crop(value):
    if size := re.fullmatch(r"(\d+)[xX](\d+)", value):
        return tuple(map(int, size.groups()))
    if rectangle := re.fullmatch(r"(\d+),(\d+),(\d+),(\d+)", value):
        return tuple(map(int, rectangle.groups()))
    raise argparse.ArgumentTypeError("use WIDTHxHEIGHT or X,Y,WIDTH,HEIGHT in pixels")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "clip",
        type=Path,
        nargs="?",
        help="Defaults to local sample-7.mp4 when present, otherwise sample.mp4",
    )
    parser.add_argument(
        "--chain",
        type=parse_order,
        metavar="STAGE,STAGE,...",
        help=f"Run one custom chain. Stages: {', '.join(SAMPLE_STAGES)}",
    )
    parser.add_argument(
        "--crop",
        type=parse_crop,
        default=(1120, 630),
        metavar="WIDTHxHEIGHT",
        help="Centered size or X,Y,WIDTH,HEIGHT (default: centered 1120x630)",
    )
    parser.add_argument(
        "--start-frame",
        type=int,
        help="Zero-based first warmup frame (default: 0, or 150 for the fallback sample.mp4)",
    )
    parser.add_argument("--warmup", type=int, default=10, help="Untimed frames per chain (10)")
    parser.add_argument("--frames", type=int, default=120, help="Timed frames per chain (120)")
    parser.add_argument("--video", action="store_true", help="Save synchronized before/after MP4s")
    parser.add_argument("--gpu", type=int, default=DEFAULT_GPU_ID, help="CUDA device ordinal (0)")
    parser.add_argument(
        "--quality",
        type=int,
        choices=VSR_QUALITIES,
        default=3,
        help="Default 3 (High). 8–11 denoise and 12–15 deblur at crop resolution; 21/23 stream.",
    )
    parser.add_argument("--strength", type=float, default=1.0, help="VSR strength between 0 and 1")
    parser.add_argument("--denoise-quality", type=int, choices=range(8, 12), default=10)
    parser.add_argument("--denoise-strength", type=float, default=1.0)
    parser.add_argument("--background", choices=("bokeh", "studio_dim"), default="bokeh")
    parser.add_argument("--relight", action="store_true", help="Also enable AI Relighting")
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="New directory for report.json and PNGs (default: local/benchmarks/vsr/<UTC time>)",
    )
    return parser


def cuda_pci_bus_id(gpu_id):
    """Resolve the CUDA ordinal even when CUDA_VISIBLE_DEVICES changes its ordering."""
    try:
        driver = ctypes.CDLL("libcuda.so.1")
        device = ctypes.c_int()
        bus_id = ctypes.create_string_buffer(32)
        if (
            driver.cuInit(0) == 0
            and driver.cuDeviceGet(ctypes.byref(device), gpu_id) == 0
            and driver.cuDeviceGetPCIBusId(bus_id, len(bus_id), device) == 0
        ):
            return bus_id.value.decode("ascii")
    except (OSError, AttributeError):
        pass
    return None


class GpuMonitor:
    def __init__(self, gpu_id, enabled):
        self.samples = []
        self.command = None
        self.baseline = None
        tool = shutil.which("nvidia-smi") if enabled else None
        bus_id = cuda_pci_bus_id(gpu_id) if tool else None
        if bus_id:
            fields = "name,pci.bus_id,driver_version,utilization.gpu,memory.used,memory.free"
            self.command = [
                tool,
                f"--id={bus_id}",
                f"--query-gpu={fields}",
                "--format=csv,noheader,nounits",
            ]
            self.baseline = self._query()
        if enabled and self.baseline is None:
            print(f"GPU telemetry unavailable for CUDA device {gpu_id}", file=sys.stderr)

    def _query(self):
        try:
            result = subprocess.run(
                self.command,
                capture_output=True,
                text=True,
                timeout=2,
                check=True,
            )
            name, bus_id, driver, utilization, used, free = next(
                csv.reader(result.stdout.splitlines(), skipinitialspace=True)
            )
        except (OSError, subprocess.SubprocessError, StopIteration, ValueError):
            return None
        return {
            "name": name,
            "pci_bus_id": bus_id,
            "driver_version": driver,
            "utilization_percent": int(utilization) if utilization.isdecimal() else None,
            "vram_used_mib": int(used) if used.isdecimal() else None,
            "vram_free_mib": int(free) if free.isdecimal() else None,
        }

    @contextmanager
    def sample(self):
        if self.baseline is None:
            yield
            return
        stop = threading.Event()
        start = time.perf_counter()

        def poll():
            while not stop.is_set():
                queried_at = time.perf_counter()
                sample = self._query()
                if sample is not None:
                    self.samples.append(
                        {
                            "seconds": queried_at - start,
                            "utilization_percent": sample["utilization_percent"],
                            "vram_used_mib": sample["vram_used_mib"],
                        }
                    )
                stop.wait(max(0.0, GPU_PERIOD_SECONDS + queried_at - time.perf_counter()))

        worker = threading.Thread(target=poll, name="gpu-monitor")
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join()

    def report(self):
        utilization = [
            row["utilization_percent"]
            for row in self.samples
            if row["utilization_percent"] is not None
        ]
        used = [row["vram_used_mib"] for row in self.samples if row["vram_used_mib"] is not None]
        return {
            "before_sdk_load": self.baseline,
            "sampling_interval_seconds": GPU_PERIOD_SECONDS,
            "mean_utilization_percent": fmean(utilization) if utilization else None,
            "peak_vram_used_mib": max(used, default=None),
            "samples": self.samples,
        }


def crop_rect(spec, frame_size):
    from frame_forge.presets import CropRect

    frame_width, frame_height = frame_size
    width, height = spec[-2:]
    if len(spec) == 2:
        x, y = (frame_width - width) // 2, (frame_height - height) // 2
    else:
        x, y = spec[:2]
    crop = CropRect(enabled=True, x=x, y=y, width=width, height=height, lock_aspect=False)
    if crop.clamp_to_frame(*frame_size) != (x, y, width, height):
        raise ValueError(
            f"Crop {spec} does not fit {frame_width}x{frame_height} with even dimensions"
        )
    return crop


def decode_frames(capture, start, count):
    # Advance from the beginning so both runs use the same zero-based decoded frame indices.
    for index in range(start):
        if not capture.grab():
            raise RuntimeError(f"Cannot advance to frame {start}. Clip ends at frame {index - 1}.")
    for index in range(start, start + count):
        ok, frame = capture.read()
        if not ok:
            raise RuntimeError(
                f"Cannot decode frame {index}. Check --start-frame, --warmup and --frames."
            )
        yield index, frame


def measure_candidate(args, paths, name, write_reference):
    from frame_forge.opencv_logging import default_opencv_log_level_off

    stages = args.chain or PIPELINE_ORDER
    monitor = GpuMonitor(args.gpu, bool(GPU_STAGES.intersection(stages)))
    if monitor.baseline and monitor.baseline["vram_free_mib"] is not None:
        print(
            f"{name}: {monitor.baseline['vram_free_mib']} MiB VRAM free before SDK load",
            flush=True,
        )
    default_opencv_log_level_off()

    # Match the app's SDK load order before importing OpenCV or NumPy.
    if "eye_contact" in stages:
        from frame_forge.effects.eye_contact import preload_eye_contact_session

        if not preload_eye_contact_session(paths.arsdk_dir, args.gpu):
            raise RuntimeError(
                "NVIDIA Eye Contact is unavailable. Check local SDK and model setup."
            )
    if "background" in stages:
        from frame_forge.effects.vfx_studio import preload_vfx_studio_session

        if not preload_vfx_studio_session(paths.arsdk_dir, paths.vfxsdk_dir, args.gpu):
            raise RuntimeError(
                "NVIDIA Video Effects is unavailable. Check local SDK and model setup."
            )

    import cv2
    import numpy as np

    from frame_forge.pipeline.sample_chain import (
        SampleChain,
        SampleChainConfig,
    )
    from frame_forge.presets import CropRect, EffectsSettings

    order = args.chain or (EARLY_PIPELINE_ORDER if name == "early" else PIPELINE_ORDER)
    capture = cv2.VideoCapture(str(args.clip))
    snapshots = {}
    durations = []
    try:
        if not capture.isOpened():
            raise RuntimeError(f"Cannot open sample clip {args.clip}")
        source_fps = capture.get(cv2.CAP_PROP_FPS)
        source_frames = decode_frames(capture, args.start_frame, args.warmup + args.frames)
        first = next(source_frames)
        frames = itertools.chain((first,), source_frames)
        height, width = first[1].shape[:2]
        frame_size = width, height
        crop = crop_rect(args.crop, frame_size) if "crop" in order else CropRect()
        effects = EffectsSettings(
            eye_contact_enabled="eye_contact" in order,
            blur_enabled="background" in order,
            blur_mode=args.background,
            relight_enabled=args.relight and "background" in order,
            image_tune_enabled="image_tune" in order,
            sharpen_amount=0.1 if "image_tune" in order else 0.0,
        )
        config = SampleChainConfig(
            order=order,
            crop=crop,
            output_size=OUTPUT_SIZE,
            effects=effects,
            vsr_quality=args.quality,
            vsr_strength=args.strength,
            denoise_quality=args.denoise_quality,
            denoise_strength=args.denoise_strength,
        )
        first_timed = args.start_frame + args.warmup
        selection = {first_timed + i for i in (0, args.frames // 2, args.frames - 1)}
        with SampleChain(
            config,
            frame_size=frame_size,
            nvidia_dir=paths.nvidia_dir,
            gpu_id=args.gpu,
        ) as chain:
            for _, frame in itertools.islice(frames, args.warmup):
                chain.apply(frame)
            with ExitStack() as stack:
                if args.video:
                    from frame_forge.showcase_media import video_writer

                    write_after = stack.enter_context(
                        video_writer(
                            args.output_dir / f"{name}.mp4", chain.output_size, source_fps, crf=12
                        )
                    )
                    if write_reference:
                        write_before = stack.enter_context(
                            video_writer(
                                args.output_dir / "before.mp4",
                                chain.output_size,
                                source_fps,
                                crf=12,
                            )
                        )
                stack.enter_context(monitor.sample())
                for index, frame in frames:
                    snapshot = index in selection
                    reference = frame.copy() if snapshot and write_reference else None
                    start = time.perf_counter_ns()
                    result = chain.apply(frame)
                    durations.append((time.perf_counter_ns() - start) / 1e6)
                    if args.video:
                        write_after(result)
                        if write_reference:
                            write_before(
                                cv2.resize(
                                    chain.crop_frame(frame),
                                    chain.output_size,
                                    interpolation=cv2.INTER_CUBIC,
                                )
                            )
                    if snapshot:
                        snapshots[index] = reference, result.copy()
            effective_order = chain.order
    finally:
        capture.release()

    for index, (original, result) in snapshots.items():
        directory = args.output_dir / f"frame-{index:06d}"
        directory.mkdir(exist_ok=True)
        images = {name: result}
        if original is not None:
            cropped = chain.crop_frame(original)
            images.update(original=original, crop=cropped)
            images["crop-bicubic"] = cv2.resize(
                cropped,
                result.shape[1::-1],
                interpolation=cv2.INTER_CUBIC,
            )
        for label, image in images.items():
            if not cv2.imwrite(str(directory / f"{label}.png"), image):
                raise OSError(f"Cannot write {directory / (label + '.png')}")

    mean_ms = fmean(durations)
    p50, p95 = (float(value) for value in np.percentile(durations, (50, 95)))
    return {
        "name": name,
        "requested_order": order,
        "effective_order": effective_order,
        "source_size": frame_size,
        "source_fps": source_fps,
        "crop_xywh": crop.clamp_to_frame(*frame_size),
        "output_size": result.shape[1::-1],
        # The sample runner chooses VSR and denoise from its explicit stage list.
        # Only report EffectSettings values that this runner actually consumes.
        "effects": {
            key: value
            for key, value in asdict(effects).items()
            if not key.startswith(("vsr_", "denoise_"))
        },
        "denoise": {"quality": args.denoise_quality, "strength": args.denoise_strength}
        if "denoise" in order
        else None,
        "first_timed_frame": first_timed,
        "frames": len(durations),
        "mean_ms": mean_ms,
        "p50_ms": p50,
        "p95_ms": p95,
        "processing_fps": 1000 / mean_ms,
        "frame_ms": durations,
        "snapshot_frames": sorted(snapshots),
        "gpu": monitor.report(),
    }


def run_worker(args, paths, name, write_reference, report_path):
    try:
        report = measure_candidate(args, paths, name, write_reference)
        report_path.write_text(json.dumps(report), encoding="utf-8")
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"{name}: {exc}", file=sys.stderr)
        raise SystemExit(1) from None


def main():
    parser = build_parser()
    args = parser.parse_args()
    paths = resolve_paths()
    if args.clip is None:
        preferred = paths.samples_dir / "sample-7.mp4"
        args.clip = preferred if preferred.is_file() else paths.samples_dir / "sample.mp4"
        if args.start_frame is None and not preferred.is_file():
            args.start_frame = 150
    if args.start_frame is None:
        args.start_frame = 0
    if args.frames < 1 or min(args.start_frame, args.warmup, args.gpu) < 0:
        parser.error("--frames must be positive and --start-frame, --warmup and --gpu nonnegative")
    if not 0 <= args.strength <= 1 or not 0 <= args.denoise_strength <= 1:
        parser.error("VSR and denoise strength must be between 0 and 1")

    args.clip = args.clip.expanduser().resolve()
    if not args.clip.is_file():
        parser.error(f"Sample clip does not exist: {args.clip}")
    if args.chain is None or GPU_STAGES.intersection(args.chain):
        from frame_forge.runtime_env import ensure_nvidia_runtime_env

        paths = ensure_nvidia_runtime_env()

    # Each candidate starts with fresh GPU sessions and temporal state. Import the chain
    # only in workers after the SDK preload, since the pipeline package imports OpenCV.
    candidates = ("late", "early") if args.chain is None else ("custom",)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    default_output = paths.local_dir / "benchmarks" / "vsr" / timestamp
    args.output_dir = (args.output_dir or default_output).expanduser().resolve()
    try:
        args.output_dir.mkdir(parents=True)
    except OSError as exc:
        parser.error(f"Cannot create run directory: {exc}")

    with args.clip.open("rb") as clip:
        clip_sha256 = hashlib.file_digest(clip, "sha256").hexdigest()

    print(f"Output directory: {args.output_dir}", flush=True)
    ctx = multiprocessing.get_context("spawn")
    results = []
    for candidate_index, name in enumerate(candidates):
        partial_report = args.output_dir / f"{name}.json"
        worker = ctx.Process(
            target=run_worker,
            args=(args, paths, name, candidate_index == 0, partial_report),
        )
        worker.start()
        worker.join()
        if worker.exitcode != 0:
            parser.exit(1, f"Benchmark candidate {name} failed (exit {worker.exitcode}).\n")
        result = json.loads(partial_report.read_text(encoding="utf-8"))
        results.append(result)
        gpu = result["gpu"]
        utilization = gpu["mean_utilization_percent"]
        vram = gpu["peak_vram_used_mib"]
        utilization_text = f"{utilization:.1f}%" if utilization is not None else "unavailable"
        vram_text = f"{vram} MiB" if vram is not None else "unavailable"
        print(
            f"{name}: {result['mean_ms']:.2f} ms/frame, "
            f"p95 {result['p95_ms']:.2f} ms, {result['processing_fps']:.1f} FPS, "
            f"GPU mean {utilization_text}, peak sampled VRAM {vram_text}",
            flush=True,
        )

    report = {
        "started_utc": timestamp,
        "clip": str(args.clip),
        "clip_sha256": clip_sha256,
        "start_frame": args.start_frame,
        "warmup_frames": args.warmup,
        "cuda_device": args.gpu,
        "videos": ["before.mp4", *(f"{name}.mp4" for name in candidates)] if args.video else [],
        "vsr": {"quality": args.quality, "strength": args.strength, "target_size": OUTPUT_SIZE}
        if any("vsr" in result["effective_order"] for result in results)
        else None,
        "timing_scope": "Synchronous chain processing. Excludes decoding, warmup and PNG writing.",
        "gpu_scope": "Device-wide samples during the timed phase, which includes decoding and any requested video export.",
        "results": results,
    }
    report_path = args.output_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name in candidates:
        (args.output_dir / f"{name}.json").unlink()
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
