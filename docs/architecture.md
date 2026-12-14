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
    CROP --> FX["Effect chain<br/>Kaputt | Denoise -> early VSR -> Eye Contact -> VFX -> late VSR -> Image Tune"]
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
| [`ui/`](../src/frame_forge/ui) | Main window (`Effects`, `Lighting & Color`, `VSR`, `Camera`, `Audio`), preview widget with crop editor & Before/After split |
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

The following measurements used an RTX 4090 at 1920×1080 with all stages in one process. They measure processing time per frame. Capture and delivery to the call app add their own latency.

| Stage | Median | 95th percentile |
| --- | ---: | ---: |
| Eye Contact (active gaze warp, CUDA graph) | 2.67 ms | 2.76 ms |
| VideoFX AI Green Screen (Mode 2) and GPU Background Blur | 1.66 ms | 2.62 ms |
| VideoFX AI Video Relighting (shared matte and HDRI) | 6.53 ms | 7.12 ms |
| Eye Contact, segmentation, blur and relighting together | 12.9 ms | 14.2 ms |

The earlier prototype sent MP4 through an NVIDIA NIM container and OBS. It took 233–367 ms per frame and paused for 7–8 seconds when settings changed. The current pipeline reads settings once per frame, so switching effects keeps the virtual camera connected. Docker installations run the same pipeline inside the application container.

## Live VSR and the full-chain comparison

In the desktop app, open **VSR**, enable **Video Super Resolution** and choose its position. **Early** scales the crop before Eye Contact, segmentation, blur and relighting. **Late** applies these effects at crop resolution and scales before Image Tune. Switching position updates the running preview and virtual-camera pipeline. The optional denoiser stays immediately after the crop in both positions. Save the preset to recall the settings.

The VSR tab shows the cropped and scaled image sizes separately from the output canvas. A 1120×630 crop scales by 1.71× to fill 1920×1080. A 1368×1080 crop already fills the canvas height and stays at 1.00× with padding on the sides. Denoise and Deblur modes also preserve the input dimensions.

The live VSR denoise pass uses a separate process with a shared BGR frame buffer. On the local RTX 4090, recreating two NVIDIA VideoSuperRes handles in one process retained VRAM on every off/on cycle. A single native handle in each process lets the pipeline release both stages on disable. Position and strength can change while streaming.

For a matched A/B/C comparison on all local sample clips, run:

```bash
uv run python benchmarks/vsr_all_samples.py
```

The run directory under `local/benchmarks/vsr/` contains the joined source (`all-samples.mp4`), clip boundaries (`clips.json`) and a synchronized `comparison.mp4`. Its three panels show the same central 640 pixels at output resolution. From left to right they use late bicubic, early VSR High and late VSR High. Every panel uses Denoise High on the crop, Eye Contact, Bokeh, Glasshouse relighting and Image Tune. The per-candidate `custom.mp4` files show the entire 1080p output. Each `report.json` records settings, effective order and processing times.

## Compare VSR placement on a sample clip

Run the headless comparison from the checkout with the native Eye Contact, Background Blur and Video Super Resolution features installed. Add `--relight` to include relighting with the shared person mask and local HDR environment.

```bash
uv run python benchmarks/vsr.py --relight --video
uv run python benchmarks/vsr.py --chain crop,vsr --quality 3 --crop 1120x630
```

The first command compares VSR before Eye Contact and after background processing on the same 120 frames from the local reference clip (`sample-7.mp4` when available, otherwise `sample.mp4`). Both runs apply Image Tune last. Each starts in a fresh process with ten warmup frames. The output directory contains synchronized 1080p videos (`before.mp4`, `early.mp4`, `late.mp4`), a JSON report and three sets of aligned PNGs. Compare `crop-bicubic.png`, `early.png` and `late.png` at the same display size. Use `--help` for alternative clips, crop coordinates, frame ranges and VSR modes.

The sample runner accepts BGR8 NumPy frames. Each enabled stage takes a frame and returns the next frame, which can have new dimensions. VSR handles its BGRA8 GPU transfers internally. To add a stage, register its name and position in the order definition and bind its callable in the runner. Background and relighting share one stage so they can reuse the mask. [Stage orders](../src/frame_forge/pipeline_spec.py) · [Sample runner](../src/frame_forge/pipeline/sample_chain.py)

## Distribution choices

The installer offers a native desktop installation and a containerized desktop installation. An AppImage was considered and deferred. It would still need the host's virtual-camera kernel module and NVIDIA driver, and bundling Qt/PySide6 would add a separate packaging and update path. An offline, portable release would be a reason to revisit that choice. [Development and local laptop packages](development.md#local-laptop-packages)
