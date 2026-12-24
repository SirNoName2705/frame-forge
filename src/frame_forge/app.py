"""Application entry point and CLI controller for frame-forge."""

from __future__ import annotations

import argparse
import os
import signal
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from frame_forge.config import is_docker_container, load_runtime_config
from frame_forge.effects.eye_contact import preload_eye_contact_session
from frame_forge.effects.vfx_studio import preload_vfx_studio_session
from frame_forge.logger import get_log_file_path, get_logger
from frame_forge.runtime_env import ensure_nvidia_runtime_env
from frame_forge.ui.i18n import SUPPORTED_LANGUAGES
from frame_forge.ui.theme import THEME_MODES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="frame-forge",
        description="Local Linux/Wayland webcam control & real-time RTX video effects studio",
    )
    parser.add_argument("--game", action="store_true", help="Launch the Game Forge capture and live windows")
    parser.add_argument("--language", choices=SUPPORTED_LANGUAGES, help="Override the saved desktop UI language (initially en)")
    parser.add_argument("--theme", choices=THEME_MODES,
                        help="Override the saved desktop GUI color scheme (initially forge)")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run pipeline without launching the Qt6 desktop GUI",
    )
    parser.add_argument(
        "--source",
        choices=("camera", "sample_loop"),
        default="camera",
        help="Initial video input source (default: camera)",
    )
    parser.add_argument(
        "--sample-file",
        type=Path,
        default=None,
        help="Override the sample path (default: sample.mkv, with sample.mp4 fallback for playback)",
    )
    parser.add_argument(
        "--preset",
        type=str,
        default=None,
        help="Initial preset name or slug from ./local/presets/",
    )
    parser.add_argument(
        "--list-presets",
        action="store_true",
        help="Log all available presets in ./local/presets/ and exit",
    )
    parser.add_argument(
        "--record-sample",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Record a video-only MKV from the live camera into the sample library and exit",
    )
    parser.add_argument(
        "--activate",
        action="store_true",
        help="Immediately activate virtual camera output (/dev/video10)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Stop headless execution automatically after N seconds",
    )
    parser.add_argument(
        "--camera-device",
        type=str,
        default=None,
        help="Override physical V4L2 camera device path (default: auto-discover /dev/v4l/by-id/*-video-index0)",
    )
    parser.add_argument(
        "--install-desktop",
        action="store_true",
        help="Install Frame Forge desktop entry and icon into ~/.local/share/ and exit",
    )
    parser.add_argument(
        "--uninstall-desktop",
        action="store_true",
        help="Remove Frame Forge desktop entry and icon from ~/.local/share/ and exit",
    )
    parser.add_argument("--eye-contact", action="store_true", help="Enable Eye Contact override")
    parser.add_argument("--eye-alpha", type=float, default=None, help="Eye Contact blend alpha (0.0..1.0)")
    parser.add_argument("--blur", action="store_true", help="Enable Background Blur override")
    parser.add_argument("--blur-strength", type=float, default=None, help="Blur strength (0.0..1.0)")
    parser.add_argument("--studio-dim", action="store_true", help="Enable Studio Dim background mode override")
    parser.add_argument("--relight", action="store_true", help="Enable AI Video Relighting override")
    parser.add_argument("--relight-alpha", type=float, default=None, help="AI Relighting blend strength (0.0..1.0)")
    parser.add_argument("--relight-hdr", type=str, default=None, help="AI Relighting HDRI environment slug")
    parser.add_argument("--kaputt", action="store_true", help="Enable Fault Simulation ('Kaputt') override")
    parser.add_argument("--usb-watchdog", action="store_true", help="Enable USB camera hot-reconnect watchdog")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.game:
        from frame_forge.game.app import run

        return run()

    if args.install_desktop or args.uninstall_desktop:
        cfg = load_runtime_config()
        from frame_forge.desktop_entry import install_desktop_entry, uninstall_desktop_entry

        if args.uninstall_desktop:
            uninstall_desktop_entry()
        else:
            install_desktop_entry(portable_root=cfg.paths.portable_root)
        return 0

    # 1. Bootstrap linker environment & preload native AR/VFX SDKs BEFORE importing cv2/numpy/PySide6
    ensure_nvidia_runtime_env(allow_reexec=True)
    cfg = load_runtime_config()
    if args.camera_device:
        cfg = replace(cfg, camera_device=args.camera_device)
    if args.usb_watchdog:
        cfg = replace(cfg, usb_watchdog_enabled=True)

    preload_eye_contact_session(arsdk_dir=cfg.paths.arsdk_dir, gpu_id=cfg.gpu_id)
    preload_vfx_studio_session(
        arsdk_dir=cfg.paths.arsdk_dir,
        vfxsdk_dir=cfg.paths.vfxsdk_dir,
        environments_dir=cfg.paths.environments_dir,
        gpu_id=cfg.gpu_id,
    )
    log = get_logger("app")

    # 2. Now safe to import modules using numpy / cv2 / yaml
    from frame_forge.pipeline import PipelineController, record_standalone_sample_clip
    from frame_forge.pipeline.sources import DEFAULT_SAMPLE_FILENAME, default_sample_path
    from frame_forge.presets import Preset, PresetStore

    store = PresetStore(cfg.paths.presets_dir)
    presets = store.ensure_defaults()

    selected_preset: Preset
    if args.preset:
        selected_preset = store.load(args.preset)
    else:
        selected_preset = presets[0] if presets else Preset()

    # Apply CLI flag overrides on top of selected preset
    fx = selected_preset.effects
    if args.eye_contact:
        fx.eye_contact_enabled = True
    if args.eye_alpha is not None:
        fx.eye_contact_alpha = args.eye_alpha
    if args.blur:
        fx.blur_enabled = True
    if args.blur_strength is not None:
        fx.blur_strength = args.blur_strength
    if args.studio_dim:
        fx.blur_enabled = True
        fx.blur_mode = "studio_dim"
    if args.relight:
        fx.relight_enabled = True
    if args.relight_alpha is not None:
        fx.relight_alpha = args.relight_alpha
    if args.relight_hdr is not None:
        fx.relight_hdr = args.relight_hdr
    if args.kaputt:
        fx.fault_sim_enabled = True
    if cfg.usb_watchdog_enabled:
        selected_preset.usb_auto_reconnect = True
    selected_preset = selected_preset.sanitized()

    if args.list_presets:
        run_mode = "list_presets"
    elif args.record_sample is not None:
        run_mode = "record_sample"
    elif args.headless:
        run_mode = "headless"
    else:
        run_mode = "gui"

    effective_watchdog = bool(selected_preset.usb_auto_reconnect or cfg.usb_watchdog_enabled)
    initial_source_name = "camera" if args.record_sample is not None else args.source
    started_at = datetime.now().astimezone().isoformat(timespec="milliseconds")
    log.info(
        "Session started: started_at=%s mode=%s source=%s preset='%s' usb_watchdog=%s log=%s",
        started_at,
        run_mode,
        initial_source_name,
        selected_preset.name,
        "on" if effective_watchdog else "off",
        get_log_file_path(),
    )

    if args.list_presets:
        for p in presets:
            log.info("Preset: %s (eye=%s, blur=%s, kaputt=%s)", p.name, p.effects.eye_contact_enabled, p.effects.blur_enabled, p.effects.fault_sim_enabled)
        return 0

    if args.record_sample is not None:
        out_file = args.sample_file or (cfg.paths.samples_dir / DEFAULT_SAMPLE_FILENAME)
        record_standalone_sample_clip(
            output_path=out_file,
            camera_device=cfg.camera_device,
            duration_seconds=max(1.0, float(args.record_sample)),
            width=cfg.width,
            height=cfg.height,
            fps=cfg.fps,
        )
        return 0

    if not args.headless:
        if is_docker_container() and not os.environ.get("DISPLAY"):
            runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
            socket = runtime / (os.environ.get("WAYLAND_DISPLAY") or "wayland-0")
            platforms = os.environ.get("QT_QPA_PLATFORM", "").split(";")
            if (not socket.is_socket() and not os.environ.get("WAYLAND_SOCKET")
                    and all(p.split(":")[0] in {"", "xcb", "wayland", "wayland-egl"} for p in platforms)):
                log.error(
                    "The container has no desktop display. Start Frame Forge natively "
                    "from a terminal in your Linux desktop session."
                )
                return 2
        try:
            from frame_forge.ui.main_window import run_gui  # type: ignore[import-not-found]
        except ImportError:
            log.error(
                "Desktop GUI (frame_forge.ui) is not installed yet (tracked in BL-0003). "
                "Use `frame-forge --headless --activate` to run the video pipeline from CLI."
            )
            return 2
        return int(
            run_gui(
                config=cfg,
                preset_store=store,
                initial_preset=selected_preset,
                auto_activate=args.activate,
                theme=args.theme,
                language=args.language,
                initial_source=args.source,
                initial_sample_path=args.sample_file,
            )
        )

    from frame_forge.app_settings import AppSettingsStore

    controller = PipelineController(config=cfg, initial_preset=selected_preset)
    app_settings = AppSettingsStore(cfg.paths.config_dir / "app.yaml").load()
    controller.set_microphone_source(app_settings.microphone_source)
    stop_event = threading.Event()

    def _on_signal(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    try:
        sample_path = args.sample_file or default_sample_path(cfg.paths.samples_dir)
        controller._source_mode = args.source
        controller.apply_preset(selected_preset, allow_easyeffects=app_settings.internal_live_audio is False)
        if args.activate:
            controller.activate(source_mode=args.source, sample_path=sample_path)
        else:
            controller.start_preview(source_mode=args.source, sample_path=sample_path)

        deadline = (time.monotonic() + float(args.duration)) if args.duration is not None else None
        while not stop_event.is_set():
            if deadline is not None and time.monotonic() >= deadline:
                break
            stop_event.wait(0.25)

        metrics = controller.get_metrics()
        log.info(
            "Headless run finished: captured=%d written=%d fps=%.1f proc=%.2fms (eye_sdk=%s blur_available=%s relight_gpu=%s)",
            metrics.frames_captured,
            metrics.frames_written,
            metrics.capture_fps,
            metrics.process_ms,
            metrics.eye_contact_available,
            metrics.blur_available,
            metrics.relighting_available,
        )
    finally:
        controller.shutdown()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
