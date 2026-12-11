# Frame Forge installer flow

Start with the [Linux installation steps](../README.md#install-on-linux). The installer sets up the native desktop application for your Linux user, uses the newest stable release by default and adds **Frame Forge** to your application menu.

1. Reuse an existing virtual camera or approve setup of the camera driver and device permissions.
2. Choose the application folder and the data folder for models, presets and recordings. Press Enter to accept a suggested folder and **y** to create it if needed. The installer remembers these choices.
3. The installer sets up the locked Python environment and asks before installing missing Qt libraries.
4. Choose whether to install the optional NVIDIA Studio effects. You can install them later from **Models & Setup**. [NGC key setup](ngc-key-setup.md)
5. Open **Frame Forge** from the application menu.

On distributions without APT, install the `v4l2loopback` module for your running kernel if camera setup stops due to a missing driver. Then rerun the installer. On Ubuntu and Kubuntu, the installer can install the module and matching headers.
