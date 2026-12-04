# Frame Forge

Frame Forge lets you crop your webcam, brighten your face and save the result for your next video call. Open the Linux app, adjust the live preview, then select **Frame Forge Camera** in Zoom, Teams, Discord or your browser. Your video is processed on your computer.

## Install on Linux

**Choose Desktop for most laptops.** You need a Linux desktop with Bash and `curl`, a webcam and internet access during setup. On Ubuntu and Kubuntu the installer can install the virtual camera driver and may ask for your administrator password. On other distributions, install `v4l2loopback` for your kernel if the installer asks for it.

1. Open [install.sh](install.sh) on GitHub and click **Download raw file** (the down arrow). Save it as `install.sh`.
2. In your file manager, open the folder where you saved it. Right-click the folder background, choose **Open in Terminal**, then run:

   ```bash
   bash install.sh
   ```

3. Type **1** for **Desktop** and press Enter. Type **y** to approve camera setup if prompted. Press Enter to use the suggested folders and **y** to create them. Press Enter to skip optional NVIDIA downloads.

**Already use Docker?** Choose **2** to keep the app and its libraries in a container. Both Docker options add Frame Forge to your application menu. [Docker options and installer prompts](docs/installer-flow.md)

## See your first picture

1. Open **Frame Forge** from your Linux application menu. With **Live Camera** selected, you should see yourself. If the wrong webcam appears, select yours under **Camera (V4L2) → Camera device**.
2. To try a change, click **Edit Crop** and drag the frame around your face. Click **Edit Crop** again to see the result. Click **Activate** and leave Frame Forge open.
3. In your call app's video settings, select **Frame Forge Camera**. Its preview now shows the picture from Frame Forge. If setup reused an existing virtual camera, select that camera's name instead.

![Frame Forge showing the Activate button and a before/after comparison of shadow lift and warmer colors on a synthetic webcam portrait](docs/images/frame-forge-gui.png)

## More you can do

- [Crop, compare effects and save presets](docs/camera-and-effects.md)
- [Blur the background on a laptop](docs/laptop-blur.md)
- [Set up eye contact and studio lighting on NVIDIA RTX](docs/ngc-key-setup.md)
- [Command-line options, configuration and development tests](docs/development.md) · [Architecture and benchmarks](docs/architecture.md)

Frame Forge is licensed under GPL-3.0-or-later with a Section 7 permission for optional user-provisioned hardware SDKs. [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
