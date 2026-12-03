# Try background blur on a Linux laptop

Start Frame Forge, open **Models & Setup** and click **Download / Verify Laptop Background Model**.
Restart the app and check that **Portable ONNX background** says **Ready on CPU**.
The download is about 6 MB and only the initial installation needs internet access.
Both Bokeh and Studio Dim run locally using the same person mask. On RTX systems VideoFX takes
priority, followed by TensorRT MODNet and then the CPU model.

## Measure 720p on the laptop

From the checkout run the following command with a 16:9 local video of a person turning,
moving their hands and stepping out of frame.

```bash
uv run benchmarks/portable_blur.py /path/to/clip.mp4
```

The report shows median and p95 time for segmentation and compositing and counts frames that
exceed the 33.3 ms budget. It excludes video decoding, capture and virtual camera delivery.
For a slower CPU, repeat with `FRAME_FORGE_MASK_INTERVAL=2` before the command to refresh the mask
every second frame with temporal smoothing. Look for lag at hands and hair.

For the live trial, start the GUI with
`FRAME_FORGE_WIDTH=1280 FRAME_FORGE_HEIGHT=720 FRAME_FORGE_FPS=30 uv run frame-forge`.
Select the same clip or webcam, enable Bokeh, click **Activate** and select Frame Forge Camera
in the call app. Repeat with Studio Dim. Record laptop CPU, power profile, power source,
received frame rate and frame drops over ten minutes per mode. Compare hand outlines, hair,
and foreground brightness using the split preview. The target is 30 delivered FPS in each mode.
A receiver that repeats frames can report 30 FPS even when the effect is slower, so also
check capture FPS and the moving image.

## Platform scope

The CPU stage consumes cropped BGR frames. A Windows port would need camera capture and a
Media Foundation virtual camera. macOS would need AVFoundation capture and a Core Media I/O
Camera Extension with signing and user activation. Both need platform replacements for the
Linux camera controls and virtual output.
