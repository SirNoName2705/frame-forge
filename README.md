# frame-forge

Local Linux desktop webcam controller and real-time GPU video effects pipeline ("EasyEffects for Video").

## Planned Capabilities
- **Native Qt6 Desktop UI:** Activate/deactivate virtual camera output, live preview, and interactive pre-crop region selection.
- **Dry-Run Sample Loop:** Feed a local reference clip through the exact same pipeline to tune crop, lighting, and effects without sitting in front of the camera.
- **Hardware V4L2 Controls:** Persistent per-preset exposure, white balance, focus, and color settings bound via stable `/dev/v4l/by-id/` device paths.
- **Low-Latency RTX Effects:** Real-time background blur and gaze redirection (via local user-supplied NVIDIA AR / VideoFX SDK libraries loaded dynamically at runtime) with zero-reconnect preset switching.
- **Preset Profiles:** Switch camera controls, crop, video effects, and optional PipeWire / EasyEffects audio presets in one click.

## License & Third-Party SDK Note
This repository contains only original application and pipeline source code. Proprietary NVIDIA SDK libraries, models, and weights are **not** included or distributed in this repository and must be installed locally by the user under their respective terms.
