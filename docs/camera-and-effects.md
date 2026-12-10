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
