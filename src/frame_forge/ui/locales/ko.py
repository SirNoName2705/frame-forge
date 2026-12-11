"""Korean translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "언어 (다시 시작 후 적용)",
    "Settings": "설정",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "적용 전후 비교 화면(분할 보기 및 길게 눌러 원본 보기)을 가상 카메라로 보내기"
    ),
    "Appearance && Language": "화면 && 언어",
    "Language": "언어",
    "Restart required": "다시 시작 필요",
    "Restart now": "지금 다시 시작",
    "Restart later": "나중에 다시 시작",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "언어 설정을 저장했습니다. 새 화면 언어를 적용하려면 Frame Forge를 지금 다시 시작하시겠습니까?"
    ),
    "Color scheme": "색상 테마",
    "System default": "시스템 기본값",
    "Light": "밝게",
    "Dark": "어둡게",
    "Window && Storage": "창 && 저장 위치",
    "Window size is saved automatically when closing Frame Forge.": "Frame Forge를 닫을 때 창 크기가 자동으로 저장됩니다.",
    "Reset window size to default (1360 × 860)": "창 크기를 기본값으로 재설정 (1360 × 860)",
    "Config file: {path}": "설정 파일: {path}",
    "Sample recording duration": "샘플 녹화 시간",
    "freeze_glitch": "화면 멈춤",
    "heavy_pixelation": "심한 픽셀 깨짐",
    "artifact_storm": "화면 왜곡",
    "Activate": "활성화",
    "Set up virtual camera": "가상 카메라 설정",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge에서 {device} 장치를 쓰기용으로 열 수 없습니다. Linux 호스트의 터미널에서 다음 명령을 실행하세요:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "설정 과정에서 필요한 패키지를 설치하기 전에 확인을 요청합니다. 패키지 설치, 커널 모듈 로드 또는 구성, "
        "장치 접근 권한 부여에는 sudo 권한이 필요합니다."
    ),
    "After setup completes, select Activate again.": "설정이 끝나면 ‘활성화’를 다시 선택하세요.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "호스트 설정을 마친 뒤 Frame Forge 설치 프로그램을 Docker 모드로 다시 실행해 가상 카메라 장치가 포함된 "
        "컨테이너를 새로 만든 다음 ‘활성화’를 선택하세요."
    ),
    "Copy command": "명령 복사",
    "Close": "닫기",
    "Deactivate": "비활성화",
    "Starting preview…": "미리보기 시작 중…",
    "Save": "저장",
    "Save As…": "다른 이름으로 저장…",
    "Delete": "삭제",
    "Input source": "영상 소스",
    "Live Camera": "실시간 카메라",
    "Sample Loop": "샘플 반복 재생",
    "Choose clips…": "클립 선택…",
    "Record {seconds}s Sample": "{seconds}초 샘플 녹화",
    "Preview": "미리보기",
    "Effect Preview": "효과 미리보기",
    "Split Before / After": "적용 전후 분할 보기",
    "Raw Source": "원본 영상",
    "Mirror local preview": "미리보기 좌우 반전",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "미리보기만 좌우로 반전합니다. 자르기 영역은 원본 영상의 좌표를 기준으로 편집합니다."
    ),
    "Hold: Before": "길게 눌러 원본 보기",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "길게 눌러 원본 영상(적용 전)과 처리된 영상(적용 후)을 비교합니다"
    ),
    "Edit Crop": "자르기 영역 편집",
    "Reset Crop": "자르기 초기화",
    "Models && Setup": "모델 && 설정",
    "Enable pre-crop": "효과 적용 전에 자르기",
    "Lock 16:9 aspect ratio": "16:9 화면 비율 고정",
    "Crop rectangle": "자르기 영역",
    "Eye Contact": "시선 보정",
    "Allow natural lookaway": "자연스럽게 시선 돌리기 허용",
    "Eye Contact strength": "시선 보정 강도",
    "Only while I am speaking (Mic Gate)": "말할 때만 시선 보정 (마이크 게이트)",
    "Refresh PipeWire microphones": "PipeWire 마이크 목록 새로 고침",
    "Mic Gate device": "음성 감지용 마이크",
    "Mic: —": "마이크: —",
    "Microphone": "마이크",
    "Mic threshold (dB)": "마이크 감지 임계값 (dB)",
    "Speaking hold": "발화 후 유지 시간",
    "Alpha ramp": "효과 전환 시간",
    "Background": "배경",
    "Background Effect (Blur / Studio Dim)": "배경 효과 (흐림 / 스튜디오 어둡게)",
    "Background mode": "배경 모드",
    "Blur strength": "흐림 강도",
    "Studio Dim darkness": "스튜디오 어둡게 강도",
    "Fault simulation (Kaputt)": "화면 오류 시뮬레이션 (Kaputt)",
    "Fault mode": "오류 유형",
    "Fault intensity": "오류 강도",
    "Effects": "효과",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "NVIDIA AI 영상 조명 보정 (RTX VideoFX)",
    "Enable AI Video Relighting": "AI 영상 조명 보정 켜기",
    "Environment HDRI": "HDRI 조명 환경",
    "Relight mix": "조명 보정 적용 비율",
    "Light angle (pan)": "조명 수평 각도",
    "Subject brightness": "피사체 밝기",
    "Image Tune (Backlight, Color && Sharpness)": "영상 보정 (역광, 색상 && 선명도)",
    "Enable Image Tune": "영상 보정 켜기",
    "Shadow / Backlight lift": "그림자 / 역광 보정",
    "Color temp (Cool↔Warm)": "색온도 (차갑게 ↔ 따뜻하게)",
    "Post-crop sharpen": "자른 뒤 선명하게",
    "Restore AI Relighting && Image Tune Defaults": "AI 조명 보정 && 영상 보정 초기화",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "현재 프리셋의 AI 조명 보정과 영상 보정을 끕니다.\nAI 조명 보정: 자연광 (유리 온실), 적용 비율 65%, 각도 0°, 피사체 밝기 100%.\n영상 보정: 그림자 "
        "밝기 보정 0%, 색온도 0, 선명도 0%.\n카메라 조절값, 기타 효과, 자르기 및 오디오 설정은 유지됩니다."
    ),
    "Lighting && Color": "조명 && 색상",
    "Refresh physical V4L2 webcams": "V4L2 웹캠 목록 새로 고침",
    "Camera device": "카메라 장치",
    "USB Auto-Reconnect Watchdog": "USB 카메라 자동 재연결",
    "Apply 30 FPS Profile": "30 FPS 프로필 적용",
    "Camera (V4L2)": "카메라 (V4L2)",
    "Manual (1)": "수동 (1)",
    "Aperture Priority (3)": "조리개 우선 (3)",
    "Switch EasyEffects presets": "EasyEffects 프리셋 전환",
    "Output preset": "출력 프리셋",
    "Input preset": "입력 프리셋",
    "Host EasyEffects not reachable inside container.": "컨테이너에서 호스트의 EasyEffects에 연결할 수 없습니다.",
    "Switch default audio devices": "기본 오디오 장치 전환",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "시스템 전체의 PipeWire 출력을 변경합니다. 반복 재생하는 샘플 클립에는 소리가 없습니다."
    ),
    "System default speaker / headset (PipeWire)": "시스템 기본 스피커 / 헤드셋 (PipeWire)",
    "Input device": "입력 장치",
    "Refresh audio choices": "오디오 장치 목록 새로 고침",
    "Apply audio hooks now": "오디오 연동 설정 지금 적용",
    "Audio && Device Hooks": "오디오 && 장치 연동",
    "System Default Microphone": "시스템 기본 마이크",
    " (default)": " (기본값)",
    "Auto-detect USB webcam": "USB 웹캠 자동 감지",
    "Choose sample clips": "샘플 클립 선택",
    "Play selected clips in the order shown": "선택한 클립을 표시된 순서대로 재생",
    "Select all": "모두 선택",
    "Sample folder is empty. Record a sample first.": "샘플 폴더가 비어 있습니다. 먼저 샘플을 녹화하세요.",
    "Save Preset As": "프리셋을 다른 이름으로 저장",
    "Preset name": "프리셋 이름",
    "Saved: {path}": "저장됨: {path}",
    "Recording failed: {error}": "녹화 실패: {error}",
    "Recording… {percent}%": "녹화 중… {percent}%",
    "NVIDIA AI Video Relighting": "NVIDIA AI 영상 조명 보정",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet 또는 CPU 배경 모델",
    "VideoFX relighting": "VideoFX 조명 보정",
    "Requires {requirement}. Open Models & Setup.": "필요 항목: {requirement}. ‘모델 & 설정’을 여세요.",
    "{title} · see Models && Setup": "{title} · 모델 && 설정 참조",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "연결된 카메라를 찾을 수 없습니다. USB 카메라를 연결하거나 ‘샘플 반복 재생’을 선택하세요."
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "시선 보정 {eye} · 흐림 {blur} · 조명 보정 {relight} · 가상 카메라 {vcam}"
    ),
    "ready": "준비됨",
    "off": "꺼짐",
    "ACTIVE": "활성",
    "inactive": "비활성",
    "SPEAKING": "말하는 중",
    "quiet": "조용함",
    "Waiting for video…": "영상 대기 중…",
    "BEFORE": "적용 전",
    "AFTER": "적용 후",
    "BEFORE (RAW)": "적용 전 (원본)",
    "Cancel setup": "설정 취소",
    "Stop waiting": "대기 중지",
    "Setup script missing from this installation.": "현재 설치에 설정 스크립트가 없습니다.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "다운로드 없이 사용 가능: 카메라 미리보기, 효과 적용 전 자르기, 영상 보정 & 화면 오류 시뮬레이션."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "표준 / CPU 팩 (NVIDIA GPU 및 키 불필요)",
    "NVIDIA RTX Studio Pack": "NVIDIA RTX Studio 팩",
    "NVIDIA RTX Studio Pack ({gpu})": "NVIDIA RTX Studio 팩 ({gpu})",
    "Status:": "상태:",
    "Effects:": "효과:",
    "Requires:": "필요 항목:",
    "Background Blur & Studio Dim on CPU": "CPU 기반 배경 흐림 & 스튜디오 어둡게",
    "Eye Contact, fast GPU Background & AI Video Relighting": "시선 보정, 고속 GPU 배경 효과 & AI 영상 조명 보정",
    "Docker + free NGC Catalog key": "Docker + 무료 NGC Catalog 키",
    "NGC API key:": "NGC API 키:",
    "Leave blank to use saved key": "비워 두면 저장된 키를 사용합니다",
    "Download CPU Background Model": "CPU 배경 모델 다운로드",
    "Verify CPU Background Model": "CPU 배경 모델 검사",
    "Download / Verify NVIDIA Studio Pack": "NVIDIA Studio 팩 다운로드 / 검사",
    "Restart Frame Forge now": "지금 Frame Forge 다시 시작",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "지원되는 NVIDIA RTX GPU를 찾을 수 없어 이 장치에서는 사용할 수 없습니다. 배경 효과는 위의 표준 / CPU 팩을 사용하세요."
    ),
    "Installed (GPU preferred)": "설치됨 (GPU 우선 사용)",
    "Installed · verify model": "설치됨 · 모델 검사 필요",
    "Not installed · ~6 MB download": "설치되지 않음 · 다운로드 약 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "준비됨 · 시선 보정, GPU 배경 효과 & AI 조명 보정 활성화됨"
    ),
    "Run GPU setup from the host launcher": "호스트 실행 프로그램에서 GPU 설정을 실행하세요",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "시선 보정: {eye} · GPU 배경 효과: {background} · AI 조명 보정: {relighting}"
    ),
    "missing": "없음",
    "Not installed": "설치되지 않음",
    "Show setup log": "설정 로그 보기",
    "Hide setup log": "설정 로그 숨기기",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "CPU 배경 모델이 준비됐습니다. ‘효과’ 탭에서 배경 흐림이나 스튜디오 어둡게를 바로 켤 수 있습니다."
    ),
    "CPU background model verified but could not be loaded.": "CPU 배경 모델을 검사했지만 불러올 수 없습니다.",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "NVIDIA Studio 모델 검사가 끝났습니다. 효과를 활성화하려면 Frame Forge를 다시 시작하세요."
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "NVIDIA Studio 모델 검사가 끝났습니다. 시선 보정, GPU 배경 효과 및 AI 조명 보정을 활성화하려면 "
        "Frame Forge를 지금 다시 시작하시겠습니까?"
    ),
    "Ready on CPU": "CPU에서 사용 가능",
    "Checking the CPU background model…": "CPU 배경 모델 확인 중…",
    "Downloading the CPU background model…": "CPU 배경 모델 다운로드 중…",
    "Verifying and saving the CPU background model…": "CPU 배경 모델 검사 및 저장 중…",
    "Could not save NGC key: {error}": "NGC 키를 저장할 수 없습니다: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "NVIDIA 파일을 확인하는 중입니다. 다운로드와 모델 빌드에는 몇 분 정도 걸릴 수 있습니다."
    ),
    "Stopping setup…": "설정 중지 중…",
    "Could not start setup: ": "설정을 시작할 수 없습니다: ",
    "Files verified.": "파일 검사가 끝났습니다.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "CPU 배경 모델 검사가 끝났습니다. Frame Forge는 배경 효과에 GPU를 사용하고 있습니다."
    ),
    "Setup canceled. You can try again.": "설정이 취소되었습니다. 다시 시도할 수 있습니다.",
    "Stopped waiting. Setup may still be running on the host.": "대기를 중지했습니다. 호스트에서 설정이 계속 진행 중일 수 있습니다.",
    "Setup failed (exit {code}). See the setup log for details.": "설정 실패 (종료 코드 {code}). 자세한 내용은 설정 로그를 확인하세요.",
    "Bokeh Blur": "보케 흐림",
    "Studio Dim (Dark + Blur)": "스튜디오 어둡게 (어둡게 + 흐림)",
    "Warm Studio (Wooden)": "따뜻한 스튜디오 (목재)",
    "Daylight (Glasshouse)": "자연광 (유리 온실)",
    "Soft Lounge (Indoor)": "은은한 라운지 조명 (실내)",
    "Outdoor Golden Sky": "황금빛 야외 하늘",
    "Warm Night Street": "따뜻한 야간 거리 조명",
    "Add Poly Haven HDRI": "Poly Haven HDRI 추가",
    "Asset ID or polyhaven.com/a/… link": "에셋 ID 또는 polyhaven.com/a/… 링크",
    "Fetch HDRI…": "HDRI 가져오기…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "<a href=\"https://polyhaven.com\">Poly Haven</a>에서 제공하는 CC0 HDRI"
    ),
    "Poly Haven HDRI": "Poly Haven HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "먼저 Poly Haven HDRI ID(예: studio_small_09) 또는 링크를 입력하세요."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "이 HDRI는 이미 로컬에 설치되어 있어 선택되었습니다: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Poly Haven(CC0)에서 HDRI \"{name}\"({resolution})을(를) 다운로드하시겠습니까?\n\n다운로드 크기: {mib} MiB ({bytes} 바이트)"
    ),
    "Could not download Poly Haven HDRI:\n{error}": "Poly Haven HDRI를 다운로드할 수 없습니다:\n{error}",
}
