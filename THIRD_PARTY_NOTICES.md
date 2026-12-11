# Third-Party Notices & Credits

Frame Forge's own source code is licensed under the **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)** with a Section 7 runtime plugin exception; see [`LICENSE`](LICENSE).

> **No Third-Party Binaries or Model Weights in This Repository**
>
> This repository contains **only original Frame Forge source code, scripts, preset templates, and project documentation**.
> Zero third-party shared libraries (`*.so`), AI model weights (`*.onnx`, `*.trtpkg`, `*.nvf`), compiled TensorRT engines (`*.engine`), container layers, or studio HDRI files (`*.hdr`) are stored in or redistributed from this repository.
>
> - Python dependencies are installed directly from PyPI into the user's local environment (`uv sync`).
> - Optional open-source and proprietary GPU runtimes/models are fetched on demand onto the user's own machine into the git-ignored `./local/nvidia/` directory (or `$FRAME_FORGE_LOCAL_DIR/nvidia`) and remain subject to their respective upstream licenses.

---

## 1. Python Runtime Dependencies (Installed via PyPI)

| Component | Upstream Project | License | Role in Frame Forge |
| --- | --- | --- | --- |
| **PySide6 / Qt for Python** (`PySide6-Essentials`, `shiboken6`) | [The Qt Company — Qt for Python](https://doc.qt.io/qtforpython-6/) | `LGPL-3.0-only` *(also offered upstream under `GPL-2.0-only` / `GPL-3.0-only` / commercial terms)* | Native Linux/Wayland desktop GUI, preview canvas, and asynchronous setup runner (dynamically imported unmodified from PyPI wheels). |
| **OpenCV** (`opencv-python-headless`) | [OpenCV Team](https://opencv.org/) · [`opencv/opencv-python`](https://github.com/opencv/opencv-python) | `Apache-2.0` | Video frame decoding, color-space conversion, morphological/Feather compositing, and CPU `Image Tune` filters (`CLAHE`, color temperature LUT, unsharp mask). |
| **NumPy** (`numpy`) | [NumPy Developers](https://numpy.org/) · [`numpy/numpy`](https://github.com/numpy/numpy) | `BSD-3-Clause` *(with permissive subcomponents under `0BSD`, `MIT`, `Zlib`, `CC0-1.0`)* | Zero-copy frame buffers, YUYV packing for `v4l2loopback`, audio RMS metering, and real-time pixel math. |
| **PyYAML** (`pyyaml`) | [PyYAML Contributors](https://github.com/yaml/pyyaml) | `MIT` | Reading and writing human-editable YAML presets (`local/presets/*.yaml`). |

### Qt / PySide6 LGPLv3 Notice

Frame Forge uses unmodified **PySide6 (Qt 6)** libraries dynamically imported from standard Python wheels (`LGPL-3.0-only`). Frame Forge does not statically link against or modify Qt/PySide6. Full Qt licensing information and source code access are available at <https://www.qt.io/licensing/> and <https://code.qt.io/>.

---

## 2. Optional Open-Source AI Models & CC0 Studio HDRIs (Downloaded Locally on Demand)

When local GPU setup is executed (`scripts/setup_nvidia_local.sh`), Frame Forge downloads the default 1K CC0 studio HDRI lighting maps directly from **Poly Haven** (and can optionally download the open-source **MODNet** portrait-matting network when `SKIP_VFX_SDK=1` is set as a fallback without NVIDIA VideoFX):

- **Poly Haven Studio & Outdoor HDRI Environments (`glasshouse_interior_1k.hdr`, `cobblestone_street_night_1k.hdr`, plus optional user-selected HDRIs)**
  - **Source:** [Poly Haven](https://polyhaven.com/hdris) (`dl.polyhaven.org` / `api.polyhaven.com`)
  - **Asset License:** `CC0-1.0` (<https://polyhaven.com/license>)
  - **Local Usage:** Downloaded directly from Poly Haven into git-ignored `./local/nvidia/hdr/` with explicit application `User-Agent` identification and SHA-256 / MD5 verification. Not redistributed in this repository.
- **MODNet — Real-Time Trimap-Free Portrait Matting via Objective Decomposition** *(optional `SKIP_VFX_SDK=1` fallback)*
  - **Authors:** Zhanghan Ke, Jiayu Sun, Kaican Li, Qiong Yan, Rynson W.H. Lau (*AAAI 2022*)
  - **Upstream Repository:** <https://github.com/ZHKKKe/MODNet>
  - **License:** `Apache-2.0` (<https://www.apache.org/licenses/LICENSE-2.0>)
- **MODNet FP16 ONNX Export (`onnx-community/modnet-webnn`)** *(optional `SKIP_VFX_SDK=1` fallback)*
  - **Upstream Repository:** <https://huggingface.co/onnx-community/modnet-webnn>
  - **License:** `Apache-2.0`
  - **Local Usage:** Downloaded directly from Hugging Face into git-ignored `./local/nvidia/models/modnet_webcam_fp16.onnx` and compiled locally on the target GPU only when `SKIP_VFX_SDK=1` is enabled. Not redistributed in this repository.

---

## 3. Optional User-Provisioned NVIDIA Runtimes & Models (Bring Your Own Key)

Frame Forge retrieves the native Maxine SDK cores and selected feature packages from NGC using the user's own credentials. The libraries and model weights stay under the git-ignored `local/nvidia/` directory. The installer and the Models & Setup tab ask for consent before requesting NVIDIA downloads.

| Component | Source and applicable terms |
| --- | --- |
| NGC CLI and catalog access | The optional CLI comes from NVIDIA's [NGC CLI resource](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/ngc-apps/resources/ngc_cli). NVIDIA publishes the [NGC Terms of Use](https://ngc.nvidia.com/legal/terms). A catalog resource can also require acceptance in the user's NGC organization. |
| Maxine VFX 1.3 and AR 1.2 SDKs, feature libraries and bundled dependencies | The native `nvidia/maxine/vfx_sdk_core` and `ar_sdk_core` resources supply the libraries and shared dependencies. Their May 5, 2025 license bundle includes the [NVIDIA Software License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/) and [Product-Specific Terms for NVIDIA AI Products](https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-ai-products/). Section 8.5 restricts redistribution, including via public repositories, except where expressly granted. Section 1.2.8 of the packaged AI terms limits enterprise software supplied under the developer program to internal evaluation, development and testing. |
| VFX feature models, including segmentation and relighting | The packaged October 24, 2025 [NVIDIA Open Model License](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/) permits commercial and non-commercial use subject to its conditions. |
| AR feature models for face detection, landmarks and eye contact | Section 1.2(i) of the packaged April 15, 2025 [NVIDIA Community Model License](https://www.nvidia.com/content/dam/en-zz/Solutions/license-agreements/enterprise-software/NVIDIA-Models-Community-License-2025-04-15-FINAL.pdf) provides an exception to the production NIM/subscription requirement for designated RTX models on RTX PCs or workstations, excluding commercial kiosks, servers and similar multi-user systems. SDK terms apply separately. |
| TensorRT Python bindings (optional RTX extra) | The installer retrieves the bindings from the [NVIDIA package on PyPI](https://pypi.org/project/tensorrt-cu12-bindings/10.9.0.34/). Consult the license supplied with that release. |

Read the license files for the exact release under `{arsdk,vfxsdk}/share/` and `features/<feature>/license/` in each SDK. The AFX 3.0 preview package also carries Software License Agreement and AI Product Terms PDFs under `Audio_Effects_SDK/licenses/`. AFX is currently a catalog preview in Frame Forge.

---

## 4. External Linux System Utilities (Host Integration Only)

At runtime, Frame Forge interacts with standard Linux desktop interfaces and optional command-line utilities if they are installed on the host system (none are bundled):

- **GCC** (GPL-3.0-or-later) compiles the local compatibility shim during Studio setup. [GCC licensing](https://gcc.gnu.org/onlinedocs/gcc/Copying.html)
- **`v4l2loopback`** (`GPL-2.0`, kernel module providing the virtual webcam device `/dev/video10`) — <https://github.com/v4l2loopback/v4l2loopback>
- **`v4l-utils` (`v4l2-ctl`)** (`LGPL-2.1+` / `GPL-2.0+`, V4L2 device inspection and loopback diagnostics) — <https://git.linuxtv.org/v4l-utils.git/>
- **PipeWire & WirePlumber (`pw-cat`, `wpctl`) / PulseAudio (`parec`)** (`MIT` / `LGPL-2.1+`, optional default audio device switching and read-only microphone gate metering) — <https://pipewire.org/>
- **EasyEffects** (`GPL-3.0+`, optional external preset switching via `easyeffects -l`) — <https://github.com/wwmm/easyeffects>
- **FFmpeg (`ffplay`)** (`LGPL-2.1+` / `GPL-2.0+`, optional viewer in `scripts/live_test.sh`) — <https://ffmpeg.org/>

---

## 5. Trademarks

NVIDIA, GeForce RTX, CUDA, cuDNN, TensorRT, Maxine, and NGC are trademarks and/or registered trademarks of NVIDIA Corporation in the U.S. and other countries. Qt is a registered trademark of The Qt Company Ltd. Linux is the registered trademark of Linus Torvalds. All other product and company names are trademarks of their respective holders.

Frame Forge is an independent project and is neither affiliated with, sponsored by, nor endorsed by NVIDIA Corporation or The Qt Company.

## Optional PP-HumanSeg model

The laptop background download uses the FP32 ONNX port of PaddleHub PP-HumanSeg from OpenCV Zoo.
The model directory is licensed under Apache-2.0. Frame Forge downloads the original weights
on request and verifies them against the SHA-256 recorded by upstream Git LFS.
[Model and license at the pinned revision](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/human_segmentation_pphumanseg)
