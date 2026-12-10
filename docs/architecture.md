# Architecture and performance

```mermaid
flowchart LR
    subgraph Sources
        CAM["USB webcam<br/>/dev/v4l/by-id/..."]
        SMP["Sample loop<br/>local/samples/*.mp4"]
    end
    CAM --> CAP
    SMP --> CAP
    CAP["Capture thread<br/>(USB watchdog)"] --> CROP["Stage 1<br/>pre-crop"]
    CROP --> FX["Effect chain<br/>Kaputt | Eye Contact -> VFX (AIGS/Blur/Relight) -> Image Tune"]
    MIC["Mic monitor<br/>(PipeWire, selectable source)"] -. "speaking gate" .-> FX
    FX --> PREV["Qt preview<br/>(Effect / Split / Hold Before / Raw)"]
    FX --> BUF["Last-good-frame<br/>buffer"]
    BUF --> VW["VCam writer thread<br/>BGR -> YUYV"]
    VW --> LOOP["/dev/video10<br/>Frame Forge Camera"]
    LOOP --> APPS["Zoom / Teams /<br/>Discord / Browser"]
    UI["Qt6 GUI + YAML presets"] -- "atomic settings" --> FX
    UI -- "V4L2 controls" --> CAM
    UI -. "optional" .-> AUD["EasyEffects /<br/>wpctl defaults"]
```

| Module | Responsibility |
| --- | --- |
| [`ui/`](../src/frame_forge/ui) | Main window (`Effects`, `Lighting & Color`, `Camera`, `Audio`), preview widget with crop editor & Before/After split |
| [`pipeline/controller.py`](../src/frame_forge/pipeline/controller.py) | Owns the pipeline: capture and VCam threads, hot-swapping of source, crop, preset and effects, metrics |
| [`pipeline/sources.py`](../src/frame_forge/pipeline/sources.py) | Camera source with USB watchdog, sample loop/playlist, raw-frame sample recorder |
| [`effects/`](../src/frame_forge/effects) | `EffectChain`, Eye Contact (AR SDK), VFX Studio (AIGS + BackgroundBlur + Studio Dim + Relighting), MODNet fallback, Image Tune, fault simulation |
| [`devices/`](../src/frame_forge/devices) | V4L2 controls and loopback sink, targetable PipeWire mic monitor, EasyEffects/`wpctl` hooks |
| [`runtime_env.py`](../src/frame_forge/runtime_env.py) | One-time NVIDIA runtime bootstrap (`LD_LIBRARY_PATH` for `arsdk` + `vfxsdk`, `C.UTF-8` locale, preload shim, re-exec) |
| [`presets.py`](../src/frame_forge/presets.py) / [`config.py`](../src/frame_forge/config.py) | Preset schema with sanitising, portable-first path resolution |

## Native libraries and GPU selection

- The AR SDK (`NvCVImage`, `NvAR_*`) and VideoFX (`NvVFX_*`) are called directly through `ctypes`. VideoFX shares one person-segmentation mask (AIGS Mode 2) across Background Blur, Studio Dim and relighting.
- The development desktop runs Kubuntu 26.04, KDE Plasma 6 on Wayland and PipeWire. For AR SDK libraries that check the Ubuntu release, the process preloads a shim that handles their OS-release lookup. [Shim source](../scripts/osrelease_shim.c)
- Frame Forge loads `libVideoFXLocal` with `RTLD_LOCAL` before Qt and OpenCV. The TensorRT MODNet fallback uses the small `tensorrt-cu12-bindings` wheel with the same `libnvinfer` instance. When neither GPU background provider is available, the optional laptop model supplies CPU segmentation.
- Compute defaults to CUDA device 0. Set `FRAME_FORGE_GPU_ID` to choose another device on a multi-GPU system.

## Latency on the development machine

The following measurements were recorded on an NVIDIA RTX desktop GPU at 1920×1080 with all stages in one process. They measure processing time per frame. Capture and delivery to the call app add their own latency.

| Stage | Median | 95th percentile |
| --- | ---: | ---: |
| Eye Contact (active gaze warp, CUDA graph) | 2.67 ms | 2.76 ms |
| VideoFX AI Green Screen (Mode 2) and GPU Background Blur | 1.66 ms | 2.62 ms |
| VideoFX AI Video Relighting (shared matte and HDRI) | 6.53 ms | 7.12 ms |
| Eye Contact, segmentation, blur and relighting together | 12.9 ms | 14.2 ms |

The earlier prototype sent MP4 through an NVIDIA NIM container and OBS. It took 233–367 ms per frame and paused for 7–8 seconds when settings changed. The current pipeline reads settings once per frame, so switching effects keeps the virtual camera connected. Docker installations run the same pipeline inside the application container.

## Distribution choices

The installer offers a native desktop installation and a containerized desktop installation. An AppImage was considered and deferred. It would still need the host's virtual-camera kernel module and NVIDIA driver, and bundling Qt/PySide6 would add a separate packaging and update path. An offline, portable release would be a reason to revisit that choice. [Development and local laptop packages](development.md#local-laptop-packages)
