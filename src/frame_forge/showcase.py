"""Offline showcase rendering through the live Stage-1 crop and effect chain."""

import json
import math
from contextlib import ExitStack, closing
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import cv2
import numpy as np
import yaml

from frame_forge.config import resolve_paths
from frame_forge.effects.base import EffectChain
from frame_forge.environments import hdr_library_dirs, list_environment_files
from frame_forge.logger import get_logger
from frame_forge.pipeline.controller import apply_pre_crop
from frame_forge.presets import (
    RELIGHT_HDR_CHOICES,
    CropRect,
    EffectsSettings,
    Preset,
    PresetStore,
    list_installed_relight_hdrs,
    slugify_preset_name,
)
from frame_forge.showcase_media import SweepPreview, video_writer

log = get_logger("showcase")
TUNE = EffectsSettings(
    image_tune_enabled=True, shadow_lift=0.25, color_temp=0.25, sharpen_amount=0.3
)
SHOWCASE = {
    "eye_contact": EffectsSettings(eye_contact_enabled=True),
    "gpu_blur": EffectsSettings(blur_enabled=True, blur_strength=0.85),
    "studio_dim": EffectsSettings(
        blur_enabled=True, blur_mode="studio_dim", studio_dim_darkness=0.65
    ),
    "relight_glasshouse": EffectsSettings(
        relight_enabled=True, relight_hdr="glasshouse", relight_pan_deg=0, relight_alpha=0.85
    ),
    "relight_street_night": EffectsSettings(
        relight_enabled=True, relight_hdr="street_night", relight_alpha=0.85
    ),
    "full_studio": replace(
        TUNE,
        eye_contact_enabled=True,
        blur_enabled=True,
        blur_mode="studio_dim",
        relight_enabled=True,
        relight_hdr="glasshouse",
        relight_pan_deg=0,
    ),
    "image_tune": TUNE,
}


def parse_overrides(assignments):
    defaults = EffectsSettings()
    field_defaults = asdict(defaults)
    available_hdrs: set[str] | None = None
    overrides = {}
    for assignment in assignments:
        key, sep, raw = assignment.partition("=")
        if not sep or key not in field_defaults:
            raise ValueError(
                f"Expected --set FIELD=VALUE with a known EffectsSettings field: {assignment!r}"
            )
        convert = type(field_defaults[key])
        try:
            if convert is bool:
                value = {"true": True, "false": False, "1": True, "0": False}[raw.lower()]
            else:
                value = convert(raw)
            clean = replace(defaults, **{key: value}).sanitized()
            if getattr(clean, key) != value:
                raise ValueError
            if key == "relight_hdr":
                if available_hdrs is None:
                    paths = resolve_paths()
                    hdr_dirs = hdr_library_dirs(paths.environments_dir, paths.nvidia_dir)
                    available_hdrs = {
                        *RELIGHT_HDR_CHOICES,
                        *list_installed_relight_hdrs(*hdr_dirs),
                        *(path.name for directory in hdr_dirs for path in list_environment_files(directory, hdr=True)),
                    }
                if value not in available_hdrs:
                    raise ValueError
        except (ValueError, KeyError):
            raise ValueError(f"Invalid value for --set {key}: {raw!r}") from None
        overrides[key] = value
    return overrides


def select_profiles(args, store, overrides):
    names = (
        list(SHOWCASE)
        if args.all_showcase or not (args.preset or args.profile or args.preset_file)
        else []
    )
    profiles = {}
    for name in [*names, *args.profile]:
        if name not in SHOWCASE:
            raise ValueError(f"Unknown profile {name!r}. Choose from {', '.join(SHOWCASE)}")
        profiles[name] = Preset(name=name, effects=SHOWCASE[name])
    if args.preset:
        store.ensure_defaults()
    presets = [store.load(name) for name in args.preset]
    for path in args.preset_file:
        try:
            presets.append(store.load_file(path))
        except (yaml.YAMLError, TypeError, AttributeError, ValueError) as exc:
            raise ValueError(f"Invalid preset file {path}: {exc}") from exc
    for preset in presets:
        slug = slugify_preset_name(preset.name)
        if slug in profiles and profiles[slug] != preset:
            raise ValueError(f"Conflicting preset filename: {slug}")
        profiles[slug] = preset
    return {
        name: replace(preset, effects=replace(preset.effects, **overrides))
        for name, preset in profiles.items()
    }


def active_providers(settings, caps):
    if settings.fault_sim_enabled and settings.fault_sim_intensity > 0.01:
        return {"fault_sim": "cpu"}
    active = {}
    if (
        settings.eye_contact_enabled
        and settings.eye_contact_alpha > 0.001
        and caps.eye_contact_available
    ):
        active["eye_contact"] = caps.eye_contact_provider
    if (
        settings.blur_enabled
        and caps.blur_available
        and (
            settings.blur_strength > 0.01
            or settings.blur_mode == "chroma"
            or (settings.blur_mode == "studio_dim" and settings.studio_dim_darkness > 0.01)
        )
    ):
        active["background"] = caps.background_provider
    if settings.relight_enabled and settings.relight_alpha > 0.01 and caps.relighting_available:
        active["relighting"] = caps.relighting_provider
    if settings.image_tune_enabled:
        active["image_tune"] = "cpu"
    return active


def render_profile(clip, directory, name, preset, crop, cfg, args, fallback_tune, write_reference):
    prefix = f"{clip.stem}__{name}"
    files = {}
    if args.before:
        files["before"] = f"{clip.stem}__before.mp4"
    if args.after:
        files["after"] = f"{prefix}__after.mp4"
    if args.hstack:
        files["hstack"] = f"{prefix}__hstack.mp4"
    if args.sweep_webp:
        files["split_sweep"] = f"{prefix}__split_sweep.webp"
    with ExitStack() as stack:
        cap = cv2.VideoCapture(str(clip))
        stack.callback(cap.release)
        ok, raw = cap.read()
        if not ok:
            raise ValueError(f"Cannot decode first frame of {clip}")
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError(f"Invalid frame rate for {clip}: {fps}")
        limit = math.ceil(args.max_seconds * fps) if args.max_seconds else math.inf
        if args.trim:
            start, end = args.trim
            first = math.ceil(start * fps)
            limit = min(limit, math.ceil(end * fps) - first)
            # Sequential decoding keeps inter-frame codecs aligned with the shared reference.
            for _ in range(first):
                ok, raw = cap.read()
                if not ok:
                    break
            if not ok or limit < 1:
                raise ValueError(f"No frames in the selected interval for {clip}")
        rect = crop.clamp_to_frame(raw.shape[1], raw.shape[0])
        _, _, crop_width, crop_height = rect
        # yuv420p needs even dimensions; replicate an edge pixel only at export.
        w, h = crop_width + crop_width % 2, crop_height + crop_height % 2
        chain = stack.enter_context(closing(EffectChain(cfg.paths.nvidia_dir, cfg.gpu_id)))
        caps = chain.capabilities
        settings = preset.effects
        providers = active_providers(settings, caps)
        fallback = (
            name in SHOWCASE
            and not providers
            and fallback_tune.image_tune_enabled
            and (
                (settings.eye_contact_enabled and not caps.eye_contact_available)
                or (settings.blur_enabled and not caps.blur_available)
                or (settings.relight_enabled and not caps.relighting_available)
            )
        )
        if fallback:
            settings = fallback_tune
            providers = active_providers(settings, caps)
        reference = (
            stack.enter_context(video_writer(directory / files["before"], (w, h), fps))
            if args.before and write_reference
            else None
        )
        after = (
            stack.enter_context(video_writer(directory / files["after"], (w, h), fps))
            if args.after
            else None
        )
        hstack = (
            stack.enter_context(video_writer(directory / files["hstack"], (2 * w, h), fps))
            if args.hstack
            else None
        )
        sweep = SweepPreview(fps) if args.sweep_webp else None
        timings = []
        while ok:
            before = apply_pre_crop(raw, crop)
            if before.shape[:2] != (crop_height, crop_width):
                raise ValueError(f"Frame size changed during {clip}")
            effect_input = before.copy()
            start = perf_counter_ns()
            processed = chain.process_with_settings(effect_input, settings)
            timings.append((perf_counter_ns() - start) / 1e6)
            if (w, h) != (crop_width, crop_height):
                padding = (0, h - crop_height, 0, w - crop_width, cv2.BORDER_REPLICATE)
                before = cv2.copyMakeBorder(before, *padding)
                processed = cv2.copyMakeBorder(processed, *padding)
            if reference:
                reference(before)
            if after:
                after(processed)
            if hstack:
                hstack(np.hstack((before, processed)))
            if sweep:
                sweep.sample(len(timings) - 1, before, processed)
            if len(timings) >= limit:
                break
            ok, raw = cap.read()
        if sweep:
            sweep.save(directory / files["split_sweep"], len(timings))
    return {
        "input": clip.name,
        "profile": name,
        "files": files,
        "crop": rect,
        "width": w,
        "height": h,
        "fps": fps,
        "frame_count": len(timings),
        "mean_ms_per_frame": mean(timings),
        "median_ms_per_frame": median(timings),
        "capabilities": asdict(caps),
        "active_providers": providers,
        "effective_settings": asdict(settings),
        "image_tune_fallback": fallback,
    }


def render_batch(args, cfg):
    source = args.input
    candidates = source.iterdir() if source.is_dir() else [source]
    clips = sorted(p for p in candidates if p.is_file() and p.suffix.lower() == ".mp4")
    if not clips:
        raise ValueError(f"No MP4 inputs at {source}")
    if len({clip.stem for clip in clips}) != len(clips):
        raise ValueError("Input filenames share the same stem")
    output = args.output_dir.resolve()
    if any(clip.resolve().parent == output for clip in clips):
        raise ValueError("Choose an output directory separate from the input clips")
    overrides = parse_overrides(args.overrides)
    profiles = select_profiles(args, PresetStore(cfg.paths.presets_dir), overrides)
    fallback_tune = replace(TUNE, **overrides)
    crop = next(iter(profiles.values())).crop
    if args.crop:
        crop = CropRect(True, *args.crop, lock_aspect=False)
    elif any(p.crop != crop and (p.crop.enabled or crop.enabled) for p in profiles.values()):
        raise ValueError("Presets need a common reference crop. Set --crop or render separately.")

    output.mkdir(parents=True, exist_ok=True)
    records = []
    with TemporaryDirectory(dir=output) as temp:
        directory = Path(temp)
        for clip in clips:
            for index, (name, preset) in enumerate(profiles.items()):
                log.info("Rendering %s / %s", clip.name, name)
                records.append(
                    render_profile(
                        clip,
                        directory,
                        name,
                        preset,
                        crop,
                        cfg,
                        args,
                        fallback_tune,
                        write_reference=index == 0,
                    )
                )
        manifest = directory / "manifest.json"
        manifest.write_text(json.dumps({"renders": records}, indent=2) + "\n", encoding="utf-8")
        for artifact in directory.iterdir():
            if artifact != manifest:
                artifact.replace(output / artifact.name)
        manifest.replace(output / manifest.name)
