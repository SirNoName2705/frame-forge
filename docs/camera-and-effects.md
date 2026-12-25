# Camera and effects

Open **Frame Forge** from your application menu. You can try changes in the preview before clicking **Activate** to send them to your call. These controls also work with a recorded clip.

| What you want to do | Where to go |
| --- | --- |
| Frame your face | Click **Edit Crop**, then drag or resize the rectangle on the original image. Use the arrow keys to nudge it. Cropping happens before any effects. |
| Compare a change | Select **Split Before / After** and drag the dividing line, or press and hold **Hold: Before**. **Raw Source** shows the original input. Comparisons stay local by default. To share Split and Hold in a call, enable **Send Before/After comparison** in **Settings**. Raw Source and **Mirror local preview** stay local. |
| Fix a dark or cool image | In **Lighting & Color**, enable **Image Tune**, then adjust shadow lift, color temperature or sharpening. These work on the CPU. |
| Adjust the physical webcam | In **Camera (V4L2)**, select your camera and change the exposure, focus, white balance or other controls it offers. Presets remember the controls you change. |
| Try a setting while away from the camera | Choose a recording duration (5–60 seconds, initially 10), record a sample, then switch **Input source** to **Sample Loop**. Use **Choose clips…** for a single clip or playlist. |
| Switch your whole setup | Save a preset for each situation and select it from the list at the top. A preset can also select EasyEffects presets and your default PipeWire microphone and speaker. |
| Change the interface language | Select **English** or **Deutsch** at the top and restart. English is the initial default. |

## Optional effects

- For background blur or a dimmed, desaturated background on a laptop, install the small CPU model from **Models & Setup** and restart. [Laptop background model and 720p trial](laptop-blur.md)
- On a supported NVIDIA RTX GPU, **Eye Contact** adjusts gaze and allows natural look-aways (about every 4–11 seconds at 30 FPS). Its **Mic Gate** can limit the effect to when you speak into the selected microphone. **VideoFX** supports blur, Studio Dim and relighting with five lighting environments, a −180° to +180° light angle, brightness and a 0–100% mix. [NVIDIA setup and supported GPUs](ngc-key-setup.md)
- The **Kaputt** preset simulates a failing webcam. The three modes add artifacts, heavy pixelation or a freeze glitch to the output.
- The optional USB watchdog reconnects the same camera when it returns. While the camera is absent, the virtual camera keeps serving its last good frame.

For the processing order and measured effect latency, see [architecture and performance](architecture.md).

## Game Forge capture modes and levels

**Video Input** offers the capture card's advertised pixel formats, resolutions and USB frame rates. **Capture ratio filter** includes anamorphic SD modes under both 4:3 and 16:9. **Interlaced?** matches 480-, 576- and 1080-line candidates and leaves the effect chain as configured. The same raster can carry progressive or interlaced video. The active USB mode and the HDMI / console source properties appear separately. The source properties are unknown when the card provides only USB capture modes.

Game Forge reads BGR frames from OpenCV's V4L2 backend. OpenCV dispatches packed YUYV to `COLOR_YUV2BGR_YUYV` and MJPG to its JPEG decoder. [OpenCV V4L2 conversion code](https://github.com/opencv/opencv/blob/5.x/modules/videoio/src/cap_v4l.cpp#L1353-L1366)

| Format | Controlled neutral patch result | USB3 Video card at 720×480, 60 FPS |
| --- | --- | --- |
| YUYV | Luma 16 → BGR 0, 17 → 1, 234 → 254, 235 → 255. Codes below 16 and above 235 clip to the corresponding endpoint. | V4L2 default quantization mapped to limited range. A black frame had raw Y=16 and decoded BGR=0. Other frames contained raw values outside 16–235, with an observed envelope of 0–253. |
| MJPG | JPEG patches retained full-range endpoints and near-endpoint values, including 8, 16, 235 and 247. | V4L2 default quantization mapped to full range. The raw JPEG decoded as full-range YUV 4:2:2. Observed JPEG luma reached 0–247 and BGR reached 0–255. |

The card reported `Field: None` in both USB modes. The live video had no calibrated HDMI reference patches, so these observations cannot establish the console's range, scan type or native frame rate. The card reported Rec. 709 YCbCr for both modes. The neutral patch test covers quantization, and verifying the actual chroma encoding would require a calibrated color source. Game Forge uses the backend's resulting BGR without an additional range expansion. [V4L2 quantization definitions](https://docs.kernel.org/userspace-api/media/v4l/colorspaces-defs.html#v4l2-quantization-methods)

### Game Forge deinterlacing

Install **AI Video Deinterlacing** in **Model Setup** with NVIDIA VFX SDK 1.3.1 or later. In **Effects**, add and enable **Deinterlacing** before **Super Resolution** and **Frame Generation** so the SDK sees the original field lines. Use it for woven interlaced video and select the source's field order. The **Interlaced?** capture filter only narrows the mode list. Leave the effect off for progressive video.

**Frame (1×)** produces one progressive image per input frame. **Field (2×)** produces two in capture order. A woven 29.97 FPS signal gives up to 59.94 progressive FPS in Field mode, subject to processing throughput and the display refresh rate. Both modes preserve the active raster and look ahead by one input frame. [NVIDIA Video Deinterlacing](https://docs.nvidia.com/maxine/vfx/1.3.1/Filters/VideoDeinterlacing.html)
