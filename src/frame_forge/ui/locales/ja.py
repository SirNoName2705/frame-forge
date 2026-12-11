"""Japanese translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "言語（再起動後に適用）",
    "Settings": "設定",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "処理前後の比較表示（分割表示とボタンを押している間の処理前表示）を仮想カメラに送る"
    ),
    "Appearance && Language": "外観 && 言語",
    "Language": "言語",
    "Restart required": "再起動が必要です",
    "Restart now": "今すぐ再起動",
    "Restart later": "後で再起動",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "言語設定を保存しました。新しい表示言語を適用するため、今すぐ Frame Forge を再起動しますか？"
    ),
    "Color scheme": "配色",
    "System default": "システムの既定値",
    "Light": "ライト",
    "Dark": "ダーク",
    "Window && Storage": "ウィンドウ && 保存先",
    "Window size is saved automatically when closing Frame Forge.": (
        "Frame Forge を終了すると、ウィンドウのサイズが自動的に保存されます。"
    ),
    "Reset window size to default (1360 × 860)": "ウィンドウサイズを既定値（1360 × 860）に戻す",
    "Config file: {path}": "設定ファイル: {path}",
    "Sample recording duration": "サンプルの録画時間",
    "freeze_glitch": "フリーズ",
    "heavy_pixelation": "強いモザイク",
    "artifact_storm": "激しい映像ノイズ",
    "Activate": "有効にする",
    "Set up virtual camera": "仮想カメラをセットアップ",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge は {device} を書き込み用に開けませんでした。Linux ホストの端末で次のコマンドを実行してください:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "不足しているパッケージをインストールする前に確認が表示されます。パッケージのインストール、カーネルモジュールの"
        "読み込みや設定、デバイスへのアクセス権の付与には sudo が求められます。"
    ),
    "After setup completes, select Activate again.": "セットアップが完了したら、もう一度「有効にする」を選択してください。",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "ホスト側のセットアップが完了したら、Frame Forge のインストーラーを Docker モードで再実行し、"
        "仮想カメラを利用できるようにコンテナーを作り直してください。その後、「有効にする」を選択してください。"
    ),
    "Copy command": "コマンドをコピー",
    "Close": "閉じる",
    "Deactivate": "無効にする",
    "Starting preview…": "プレビューを開始しています…",
    "Save": "保存",
    "Save As…": "名前を付けて保存…",
    "Delete": "削除",
    "Input source": "映像ソース",
    "Live Camera": "ライブカメラ",
    "Sample Loop": "サンプルのループ再生",
    "Choose clips…": "クリップを選択…",
    "Record {seconds}s Sample": "{seconds} 秒のサンプルを録画",
    "Preview": "プレビュー",
    "Effect Preview": "エフェクトのプレビュー",
    "Split Before / After": "処理前 / 処理後の分割表示",
    "Raw Source": "元の映像",
    "Mirror local preview": "プレビューを左右反転",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "プレビューだけを左右反転します。切り抜きの編集は元の映像の座標で行います。"
    ),
    "Hold: Before": "押している間は処理前",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "押している間だけ元の映像を表示して、処理後の映像と比較できます"
    ),
    "Edit Crop": "切り抜き範囲を編集",
    "Reset Crop": "切り抜きをリセット",
    "Models && Setup": "モデル && セットアップ",
    "Enable pre-crop": "エフェクトの前に切り抜く",
    "Lock 16:9 aspect ratio": "縦横比を 16:9 に固定",
    "Crop rectangle": "切り抜き範囲",
    "Eye Contact": "視線補正",
    "Allow natural lookaway": "自然に視線を外せるようにする",
    "Eye Contact strength": "視線補正の強さ",
    "Only while I am speaking (Mic Gate)": "発話中のみ適用（マイクゲート）",
    "Refresh PipeWire microphones": "PipeWire のマイク一覧を更新",
    "Mic Gate device": "発話検出に使うマイク",
    "Mic: —": "マイク: —",
    "Microphone": "マイク",
    "Mic threshold (dB)": "マイクのしきい値 (dB)",
    "Speaking hold": "発話後の保持時間",
    "Alpha ramp": "効果の切り替え時間",
    "Background": "背景",
    "Background Effect (Blur / Studio Dim)": "背景エフェクト（ぼかし / スタジオ調）",
    "Background mode": "背景モード",
    "Blur strength": "ぼかしの強さ",
    "Studio Dim darkness": "スタジオ調の暗さ",
    "Fault simulation (Kaputt)": "映像の乱れを再現（Kaputt）",
    "Fault mode": "乱れの種類",
    "Fault intensity": "乱れの強さ",
    "Effects": "エフェクト",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "NVIDIA AI 照明補正（RTX VideoFX）",
    "Enable AI Video Relighting": "AI 照明補正を有効にする",
    "Environment HDRI": "環境光 HDRI",
    "Relight mix": "照明補正の適用量",
    "Light angle (pan)": "光源の角度（水平方向）",
    "Subject brightness": "被写体の明るさ",
    "Image Tune (Backlight, Color && Sharpness)": "画質調整（逆光、色 && シャープネス）",
    "Enable Image Tune": "画質調整を有効にする",
    "Shadow / Backlight lift": "暗部 / 逆光時の明るさ補正",
    "Color temp (Cool↔Warm)": "色温度（寒色 ↔ 暖色）",
    "Post-crop sharpen": "切り抜き後に輪郭を強調",
    "Restore AI Relighting && Image Tune Defaults": "AI 照明補正 && 画質調整を初期値に戻す",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "現在のプリセットの AI 照明補正と画質調整を無効にします。\nAI 照明補正: 昼の自然光（温室）、適用量 65%、角度 0°、被写体の明るさ 100%。\n画質調整: 暗部補正 "
        "0%、色温度 0、輪郭強調 0%。\nカメラ、その他のエフェクト、切り抜き、音声の設定は保持されます。"
    ),
    "Lighting && Color": "照明 && 色",
    "Refresh physical V4L2 webcams": "V4L2 対応の実カメラ一覧を更新",
    "Camera device": "カメラデバイス",
    "USB Auto-Reconnect Watchdog": "USB カメラを自動で再接続",
    "Apply 30 FPS Profile": "30 FPS プロファイルを適用",
    "Camera (V4L2)": "カメラ（V4L2）",
    "Manual (1)": "マニュアル (1)",
    "Aperture Priority (3)": "絞り優先 (3)",
    "Switch EasyEffects presets": "EasyEffects のプリセットを切り替える",
    "Output preset": "出力プリセット",
    "Input preset": "入力プリセット",
    "Host EasyEffects not reachable inside container.": "コンテナーからホストの EasyEffects に接続できません。",
    "Switch default audio devices": "既定のオーディオデバイスを切り替える",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "システム全体の PipeWire 出力を変更します。ループ再生するサンプルに音声はありません。"
    ),
    "System default speaker / headset (PipeWire)": "システム既定のスピーカー / ヘッドセット（PipeWire）",
    "Input device": "入力デバイス",
    "Refresh audio choices": "オーディオの選択肢を更新",
    "Apply audio hooks now": "今すぐオーディオ設定を適用",
    "Audio && Device Hooks": "オーディオ && デバイス連携",
    "System Default Microphone": "システム既定のマイク",
    " (default)": " (既定)",
    "Auto-detect USB webcam": "USB ウェブカメラを自動検出",
    "Choose sample clips": "サンプルクリップを選択",
    "Play selected clips in the order shown": "選択したクリップを表示順に再生します",
    "Select all": "すべて選択",
    "Sample folder is empty. Record a sample first.": "サンプルフォルダーが空です。先にサンプルを録画してください。",
    "Save Preset As": "プリセットに名前を付けて保存",
    "Preset name": "プリセット名",
    "Saved: {path}": "保存先: {path}",
    "Recording failed: {error}": "録画に失敗しました: {error}",
    "Recording… {percent}%": "録画中… {percent}%",
    "NVIDIA AI Video Relighting": "NVIDIA AI 照明補正",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX、TensorRT MODNet、または CPU 用背景モデル",
    "VideoFX relighting": "VideoFX 照明補正",
    "Requires {requirement}. Open Models & Setup.": (
        "{requirement} が必要です。「モデル & セットアップ」を開いてください。"
    ),
    "{title} · see Models && Setup": "{title} · 「モデル && セットアップ」を参照",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "実カメラが見つかりません。USB カメラを接続するか、「サンプルのループ再生」を選択してください。"
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "視線補正 {eye} · ぼかし {blur} · 照明補正 {relight} · 仮想カメラ {vcam}"
    ),
    "ready": "準備完了",
    "off": "オフ",
    "ACTIVE": "有効",
    "inactive": "無効",
    "SPEAKING": "発話中",
    "quiet": "発話なし",
    "Waiting for video…": "映像を待機しています…",
    "BEFORE": "処理前",
    "AFTER": "処理後",
    "BEFORE (RAW)": "処理前（元の映像）",
    "Cancel setup": "セットアップをキャンセル",
    "Stop waiting": "待機を終了",
    "Setup script missing from this installation.": "セットアップスクリプトが見つかりません。",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "ダウンロード不要の機能: カメラのプレビュー、事前切り抜き、画質調整 & 映像の乱れの再現。"
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "標準 / CPU パック（NVIDIA GPU とキーは不要）",
    "NVIDIA RTX Studio Pack": "NVIDIA RTX Studio パック",
    "NVIDIA RTX Studio Pack ({gpu})": "NVIDIA RTX Studio パック ({gpu})",
    "Status:": "状態:",
    "Effects:": "エフェクト:",
    "Requires:": "動作要件:",
    "Background Blur & Studio Dim on CPU": "CPU による背景ぼかし & スタジオ減光",
    "Eye Contact, fast GPU Background & AI Video Relighting": "視線補正、GPU による高速な背景処理 & AI 照明補正",
    "Docker + free NGC Catalog key": "Docker + 無料の NGC Catalog キー",
    "NGC API key:": "NGC API キー:",
    "Leave blank to use saved key": "空欄のままにすると、保存済みのキーを使用します",
    "Download CPU Background Model": "CPU 用背景モデルをダウンロード",
    "Verify CPU Background Model": "CPU 用背景モデルを検証",
    "Download / Verify NVIDIA Studio Pack": "NVIDIA Studio パックをダウンロード / 検証",
    "Restart Frame Forge now": "今すぐ Frame Forge を再起動",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "対応する NVIDIA RTX GPU が見つかりません。背景エフェクトを使うには、上の「標準 / CPU パック」を選択してください。"
    ),
    "Installed (GPU preferred)": "インストール済み（GPU を優先）",
    "Installed · verify model": "インストール済み · モデルを検証",
    "Not installed · ~6 MB download": "未インストール · 約 6 MB のダウンロード",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "準備完了 · 視線補正、GPU 背景処理 & AI 照明補正を使用できます"
    ),
    "Run GPU setup from the host launcher": "ホスト側のランチャーから GPU セットアップを実行",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "視線補正: {eye} · GPU 背景処理: {background} · AI 照明補正: {relighting}"
    ),
    "missing": "なし",
    "Not installed": "未インストール",
    "Show setup log": "セットアップログを表示",
    "Hide setup log": "セットアップログを非表示",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "CPU 用背景モデルを使用できます。「エフェクト」タブですぐに背景ぼかしやスタジオ調の背景を有効にできます。"
    ),
    "CPU background model verified but could not be loaded.": "CPU 用背景モデルを検証しましたが、読み込めませんでした。",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "NVIDIA Studio モデルを検証しました。エフェクトを有効にするには Frame Forge を再起動してください。"
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "NVIDIA Studio モデルを検証しました。視線補正、GPU 背景処理、AI 照明補正を有効にするため、"
        "今すぐ Frame Forge を再起動しますか？"
    ),
    "Ready on CPU": "CPU で使用可能",
    "Checking the CPU background model…": "CPU 用背景モデルを確認しています…",
    "Downloading the CPU background model…": "CPU 用背景モデルをダウンロードしています…",
    "Verifying and saving the CPU background model…": "CPU 用背景モデルを検証して保存しています…",
    "Could not save NGC key: {error}": "NGC キーを保存できませんでした: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "NVIDIA のファイルを確認しています。ダウンロードやモデルの構築には数分かかることがあります。"
    ),
    "Stopping setup…": "セットアップを停止しています…",
    "Could not start setup: ": "セットアップを開始できませんでした: ",
    "Files verified.": "ファイルを検証しました。",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "CPU 用背景モデルを検証しました。Frame Forge は背景エフェクトに GPU を使用しています。"
    ),
    "Setup canceled. You can try again.": "セットアップをキャンセルしました。もう一度実行できます。",
    "Stopped waiting. Setup may still be running on the host.": (
        "待機を終了しました。ホスト側ではセットアップが続いている可能性があります。"
    ),
    "Setup failed (exit {code}). See the setup log for details.": (
        "セットアップに失敗しました（終了コード {code}）。詳しくはセットアップログを確認してください。"
    ),
    "Bokeh Blur": "ボケ風ぼかし",
    "Studio Dim (Dark + Blur)": "スタジオ調（暗くする + ぼかす）",
    "Warm Studio (Wooden)": "暖色のスタジオ（木目）",
    "Daylight (Glasshouse)": "昼の自然光（温室）",
    "Soft Lounge (Indoor)": "ラウンジの柔らかな光（屋内）",
    "Outdoor Golden Sky": "黄金色の空（屋外）",
    "Warm Night Street": "夜の街の暖かな照明",
    "Add Poly Haven HDRI": "Poly Haven HDRI を追加",
    "Asset ID or polyhaven.com/a/… link": "アセット ID または polyhaven.com/a/… のリンク",
    "Fetch HDRI…": "HDRI を取得…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "CC0 HDRI 提供元: <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "Poly Haven HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "先に Poly Haven の HDRI ID（例: studio_small_09）またはリンクを入力してください。"
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "この HDRI は既にローカルにインストールされており、選択されました: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Poly Haven (CC0) から HDRI「{name}」({resolution}) をダウンロードしますか？\n\nダウンロードサイズ: {mib} MiB（{bytes} バイト）"
    ),
    "Could not download Poly Haven HDRI:\n{error}": "Poly Haven HDRI をダウンロードできませんでした:\n{error}",
}
