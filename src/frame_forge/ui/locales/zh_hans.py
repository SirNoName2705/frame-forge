"""Simplified Chinese translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "语言（重启后生效）",
    "Settings": "设置",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "将处理前后对比（分屏和按住查看原画面）输出到虚拟摄像头"
    ),
    "Appearance && Language": "外观 && 语言",
    "Language": "语言",
    "Restart required": "需要重启",
    "Restart now": "立即重启",
    "Restart later": "稍后重启",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "语言设置已保存。要立即重启 Frame Forge 以应用新的界面语言吗？"
    ),
    "Color scheme": "配色方案",
    "System default": "跟随系统",
    "Light": "浅色",
    "Dark": "深色",
    "Window && Storage": "窗口 && 存储",
    "Window size is saved automatically when closing Frame Forge.": "关闭 Frame Forge 时会自动保存窗口大小。",
    "Reset window size to default (1360 × 860)": "恢复默认窗口大小（1360 × 860）",
    "Config file: {path}": "配置文件：{path}",
    "Sample recording duration": "示例片段录制时长",
    "freeze_glitch": "画面卡顿",
    "heavy_pixelation": "严重马赛克",
    "artifact_storm": "大量画面失真",
    "Activate": "启用",
    "Set up virtual camera": "设置虚拟摄像头",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge 无法打开 {device} 进行写入。请在 Linux 宿主机的终端中运行以下命令："
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "安装缺少的软件包前，安装程序会请求确认。安装软件包、加载或配置内核模块以及授予设备访问权限时，"
        "会请求 sudo 权限。"
    ),
    "After setup completes, select Activate again.": "设置完成后，再次点击「启用」。",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): "在宿主机上完成设置后，以 Docker 模式重新运行 Frame Forge 安装程序，重建包含虚拟摄像头设备的容器，然后点击「启用」。",
    "Copy command": "复制命令",
    "Close": "关闭",
    "Deactivate": "停用",
    "Starting preview…": "正在启动预览…",
    "Save": "保存",
    "Save As…": "另存为…",
    "Delete": "删除",
    "Input source": "输入源",
    "Live Camera": "实时摄像头",
    "Sample Loop": "示例片段循环播放",
    "Choose clips…": "选择片段…",
    "Record {seconds}s Sample": "录制 {seconds} 秒的示例片段",
    "Preview": "预览",
    "Effect Preview": "效果预览",
    "Split Before / After": "处理前后分屏对比",
    "Raw Source": "原始画面",
    "Mirror local preview": "镜像显示本地预览",
    "Mirror the preview only. Crop editing uses source coordinates.": "镜像仅应用于预览。编辑裁剪区域时使用原始画面的坐标。",
    "Hold: Before": "按住查看原画面",
    "Press and hold to compare raw (Before) vs processed (After)": "按住可对比处理前后的画面",
    "Edit Crop": "编辑裁剪区域",
    "Reset Crop": "重置裁剪区域",
    "Models && Setup": "模型 && 安装",
    "Enable pre-crop": "启用预先裁剪",
    "Lock 16:9 aspect ratio": "锁定 16:9 宽高比",
    "Crop rectangle": "裁剪区域",
    "Eye Contact": "眼神接触",
    "Allow natural lookaway": "允许自然移开视线",
    "Eye Contact strength": "视线校正强度",
    "Only while I am speaking (Mic Gate)": "仅在我说话时生效（麦克风门控）",
    "Refresh PipeWire microphones": "刷新 PipeWire 麦克风列表",
    "Mic Gate device": "门控麦克风",
    "Mic: —": "麦克风：—",
    "Microphone": "麦克风",
    "Mic threshold (dB)": "麦克风阈值（dB）",
    "Speaking hold": "说话结束后的保持时间",
    "Alpha ramp": "效果渐变时间",
    "Background": "背景",
    "Background Effect (Blur / Studio Dim)": "背景效果（虚化 / 影棚暗化）",
    "Background mode": "背景模式",
    "Blur strength": "虚化强度",
    "Studio Dim darkness": "背景暗化强度",
    "Fault simulation (Kaputt)": "故障模拟（Kaputt）",
    "Fault mode": "故障类型",
    "Fault intensity": "故障强度",
    "Effects": "效果",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "NVIDIA AI 视频重新布光（RTX VideoFX）",
    "Enable AI Video Relighting": "启用 AI 视频重新布光",
    "Environment HDRI": "HDRI 环境光",
    "Relight mix": "重新布光混合比例",
    "Light angle (pan)": "光线角度（水平）",
    "Subject brightness": "主体亮度",
    "Image Tune (Backlight, Color && Sharpness)": "画面调整（逆光、色彩 && 锐度）",
    "Enable Image Tune": "启用画面调整",
    "Shadow / Backlight lift": "提亮阴影 / 逆光补偿",
    "Color temp (Cool↔Warm)": "色温（冷↔暖）",
    "Post-crop sharpen": "裁剪后锐化",
    "Restore AI Relighting && Image Tune Defaults": "恢复 AI 重新布光 && 画面调整的默认设置",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "关闭当前预设中的 AI 重新布光和画面调整。\nAI 重新布光：日光（玻璃温室），混合比例 65%，光线角度 0°，主体亮度 100%。\n画面调整：阴影提亮 0%，色温 0，锐化 "
        "0%。\n摄像头控制、其他效果、裁剪和音频设置会保留。"
    ),
    "Lighting && Color": "光线 && 色彩",
    "Refresh physical V4L2 webcams": "刷新 V4L2 实体摄像头列表",
    "Camera device": "摄像头设备",
    "USB Auto-Reconnect Watchdog": "USB 摄像头断开后自动重连",
    "Apply 30 FPS Profile": "应用 30 FPS 配置",
    "Camera (V4L2)": "摄像头（V4L2）",
    "Manual (1)": "手动曝光（1）",
    "Aperture Priority (3)": "光圈优先（3）",
    "Switch EasyEffects presets": "切换 EasyEffects 预设",
    "Output preset": "输出预设",
    "Input preset": "输入预设",
    "Host EasyEffects not reachable inside container.": "容器内无法连接到宿主机上的 EasyEffects。",
    "Switch default audio devices": "切换默认音频设备",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "这会更改系统范围的 PipeWire 输出设备。循环播放的示例片段没有声音。"
    ),
    "System default speaker / headset (PipeWire)": "系统默认扬声器 / 耳机（PipeWire）",
    "Input device": "输入设备",
    "Refresh audio choices": "刷新音频选项",
    "Apply audio hooks now": "立即应用音频设置",
    "Audio && Device Hooks": "音频 && 设备联动",
    "System Default Microphone": "系统默认麦克风",
    " (default)": "（默认）",
    "Auto-detect USB webcam": "自动检测 USB 摄像头",
    "Choose sample clips": "选择示例片段",
    "Play selected clips in the order shown": "按显示顺序播放选中的片段",
    "Select all": "全选",
    "Sample folder is empty. Record a sample first.": "示例片段文件夹为空。请先录制一个片段。",
    "Save Preset As": "另存预设",
    "Preset name": "预设名称",
    "Saved: {path}": "已保存：{path}",
    "Recording failed: {error}": "录制失败：{error}",
    "Recording… {percent}%": "正在录制… {percent}%",
    "NVIDIA AI Video Relighting": "NVIDIA AI 视频重新布光",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX、TensorRT MODNet 或 CPU 背景模型",
    "VideoFX relighting": "VideoFX 重新布光",
    "Requires {requirement}. Open Models & Setup.": "需要 {requirement}。请打开「模型 & 安装」。",
    "{title} · see Models && Setup": "{title} · 参见「模型 && 安装」",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "未检测到实体摄像头。请连接 USB 摄像头，或选择「示例片段循环播放」。"
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "视线 {eye} · 虚化 {blur} · 布光 {relight} · 虚拟摄像头 {vcam}"
    ),
    "ready": "就绪",
    "off": "关闭",
    "ACTIVE": "已启用",
    "inactive": "未启用",
    "SPEAKING": "正在说话",
    "quiet": "未检测到语音",
    "Waiting for video…": "正在等待视频画面…",
    "BEFORE": "处理前",
    "AFTER": "处理后",
    "BEFORE (RAW)": "处理前（原始画面）",
    "Cancel setup": "取消安装",
    "Stop waiting": "停止等待",
    "Setup script missing from this installation.": "当前安装缺少安装脚本。",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "内置功能，无需下载：摄像头预览、预先裁剪、画面调整 & 故障模拟。"
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "标准 / CPU 套件（无需 NVIDIA GPU 或密钥）",
    "NVIDIA RTX Studio Pack": "NVIDIA RTX Studio 套件",
    "NVIDIA RTX Studio Pack ({gpu})": "NVIDIA RTX Studio 套件（{gpu}）",
    "Status:": "状态：",
    "Effects:": "效果：",
    "Requires:": "要求：",
    "Background Blur & Studio Dim on CPU": "在 CPU 上运行背景虚化 & 影棚暗化",
    "Eye Contact, fast GPU Background & AI Video Relighting": "眼神接触、高速 GPU 背景处理 & AI 视频重新布光",
    "Docker + free NGC Catalog key": "Docker + 免费的 NGC Catalog 密钥",
    "NGC API key:": "NGC API 密钥：",
    "Leave blank to use saved key": "留空以使用已保存的密钥",
    "Download CPU Background Model": "下载 CPU 背景模型",
    "Verify CPU Background Model": "验证 CPU 背景模型",
    "Download / Verify NVIDIA Studio Pack": "下载 / 验证 NVIDIA Studio 套件",
    "Restart Frame Forge now": "立即重启 Frame Forge",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): "未检测到受支持的 NVIDIA RTX GPU。可使用上方的标准 / CPU 套件来应用背景效果。",
    "Installed (GPU preferred)": "已安装（优先使用 GPU）",
    "Installed · verify model": "已安装 · 验证模型",
    "Not installed · ~6 MB download": "未安装 · 下载大小约 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": "就绪 · 眼神接触、GPU 背景处理 & AI 重新布光已启用",
    "Run GPU setup from the host launcher": "从宿主机的启动器运行 GPU 安装程序",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "眼神接触：{eye} · GPU 背景处理：{background} · AI 重新布光：{relighting}"
    ),
    "missing": "缺失",
    "Not installed": "未安装",
    "Show setup log": "显示安装日志",
    "Hide setup log": "隐藏安装日志",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): "CPU 背景模型已就绪。现在可在「效果」选项卡中启用背景虚化或影棚暗化。",
    "CPU background model verified but could not be loaded.": "CPU 背景模型已验证，但无法加载。",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "NVIDIA Studio 模型已验证。重启 Frame Forge 后即可启用这些效果。"
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): "NVIDIA Studio 模型已验证。要立即重启 Frame Forge，以启用眼神接触、GPU 背景处理和 AI 重新布光吗？",
    "Ready on CPU": "CPU 模式已就绪",
    "Checking the CPU background model…": "正在检查 CPU 背景模型…",
    "Downloading the CPU background model…": "正在下载 CPU 背景模型…",
    "Verifying and saving the CPU background model…": "正在验证并保存 CPU 背景模型…",
    "Could not save NGC key: {error}": "无法保存 NGC 密钥：{error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "正在检查 NVIDIA 文件。下载和构建模型可能需要几分钟。"
    ),
    "Stopping setup…": "正在停止安装…",
    "Could not start setup: ": "无法启动安装程序：",
    "Files verified.": "文件验证完成。",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "CPU 背景模型已验证。Frame Forge 目前正在使用 GPU 处理背景效果。"
    ),
    "Setup canceled. You can try again.": "安装已取消。你可以重试。",
    "Stopped waiting. Setup may still be running on the host.": "已停止等待。安装程序可能仍在宿主机上运行。",
    "Setup failed (exit {code}). See the setup log for details.": "安装失败（退出代码 {code}）。详情见安装日志。",
    "Bokeh Blur": "散景虚化",
    "Studio Dim (Dark + Blur)": "影棚暗化（压暗 + 虚化）",
    "Warm Studio (Wooden)": "暖光影棚（木质）",
    "Daylight (Glasshouse)": "日光（玻璃温室）",
    "Soft Lounge (Indoor)": "柔光休息室（室内）",
    "Outdoor Golden Sky": "户外金色天空",
    "Warm Night Street": "暖光夜街",
    "Add Poly Haven HDRI": "添加 Poly Haven HDRI",
    "Asset ID or polyhaven.com/a/… link": "资源 ID 或 polyhaven.com/a/… 链接",
    "Fetch HDRI…": "获取 HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "CC0 HDRI 由 <a href=\"https://polyhaven.com\">Poly Haven</a> 提供支持"
    ),
    "Poly Haven HDRI": "Poly Haven HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "请先输入 Poly Haven HDRI ID（例如 studio_small_09）或链接。"
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "此 HDRI 已在本地安装并已选中：{name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "从 Poly Haven (CC0) 下载 HDRI“{name}”({resolution})？\n\n下载大小：{mib} MiB（{bytes} 字节）"
    ),
    "Could not download Poly Haven HDRI:\n{error}": "无法下载 Poly Haven HDRI：\n{error}",
}
