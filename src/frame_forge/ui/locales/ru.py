"""Russian translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Язык (после перезапуска)",
    "Settings": "Настройки",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "Передавать на виртуальную камеру сравнение «До и после» "
        "(разделённый кадр и показ оригинала при удержании кнопки)"
    ),
    "Appearance && Language": "Оформление && язык",
    "Language": "Язык",
    "Restart required": "Требуется перезапуск",
    "Restart now": "Перезапустить сейчас",
    "Restart later": "Перезапустить позже",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "Язык сохранён. Перезапустить Frame Forge сейчас, чтобы применить новый язык интерфейса?"
    ),
    "Color scheme": "Цветовая схема",
    "System default": "Как в системе",
    "Light": "Светлая",
    "Dark": "Тёмная",
    "Window && Storage": "Окно && хранение данных",
    "Window size is saved automatically when closing Frame Forge.": (
        "Размер окна автоматически сохраняется при закрытии Frame Forge."
    ),
    "Reset window size to default (1360 × 860)": "Восстановить исходный размер окна (1360 × 860)",
    "Config file: {path}": "Файл конфигурации: {path}",
    "Sample recording duration": "Длительность записи клипа",
    "freeze_glitch": "Замирание кадра",
    "heavy_pixelation": "Сильная пикселизация",
    "artifact_storm": "Множество артефактов",
    "Activate": "Включить",
    "Set up virtual camera": "Настройка виртуальной камеры",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge не удалось открыть {device} для записи. Выполните эту команду в терминале Linux на хосте:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "Перед установкой недостающих пакетов программа запросит подтверждение. Для установки пакетов, "
        "загрузки или настройки модуля ядра и предоставления доступа к устройству потребуется sudo."
    ),
    "After setup completes, select Activate again.": "После настройки снова нажмите «Включить».",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "После настройки хоста снова запустите установщик Frame Forge в режиме Docker, чтобы создать "
        "контейнер с устройством виртуальной камеры. Затем нажмите «Включить»."
    ),
    "Copy command": "Скопировать команду",
    "Close": "Закрыть",
    "Deactivate": "Выключить",
    "Starting preview…": "Запуск предпросмотра…",
    "Save": "Сохранить",
    "Save As…": "Сохранить как…",
    "Delete": "Удалить",
    "Input source": "Источник видео",
    "Live Camera": "Камера",
    "Sample Loop": "Зацикленные клипы",
    "Choose clips…": "Выбрать клипы…",
    "Record {seconds}s Sample": "Записать клип ({seconds} с)",
    "Preview": "Предпросмотр",
    "Effect Preview": "Предпросмотр эффектов",
    "Split Before / After": "Разделённый кадр «До и после»",
    "Raw Source": "Исходное изображение",
    "Mirror local preview": "Отразить локальный предпросмотр",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "Зеркальное отражение применяется только к предпросмотру. "
        "При кадрировании используются координаты исходного изображения."
    ),
    "Hold: Before": "Удерживайте для показа оригинала",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "Удерживайте кнопку, чтобы сравнить исходное и обработанное изображение"
    ),
    "Edit Crop": "Изменить область кадрирования",
    "Reset Crop": "Сбросить кадрирование",
    "Models && Setup": "Модели && настройка",
    "Enable pre-crop": "Включить предварительное кадрирование",
    "Lock 16:9 aspect ratio": "Зафиксировать пропорции 16:9",
    "Crop rectangle": "Область кадрирования",
    "Eye Contact": "Зрительный контакт",
    "Allow natural lookaway": "Разрешить естественный отвод взгляда",
    "Eye Contact strength": "Интенсивность коррекции взгляда",
    "Only while I am speaking (Mic Gate)": "Только во время речи",
    "Refresh PipeWire microphones": "Обновить список микрофонов PipeWire",
    "Mic Gate device": "Микрофон для определения речи",
    "Mic: —": "Микрофон: —",
    "Microphone": "Микрофон",
    "Mic threshold (dB)": "Порог микрофона (dB)",
    "Speaking hold": "Задержка после окончания речи",
    "Alpha ramp": "Длительность плавного перехода",
    "Background": "Фон",
    "Background Effect (Blur / Studio Dim)": "Эффект фона (размытие / затемнение)",
    "Background mode": "Режим обработки фона",
    "Blur strength": "Интенсивность размытия",
    "Studio Dim darkness": "Интенсивность затемнения фона",
    "Fault simulation (Kaputt)": "Имитация сбоев (Kaputt)",
    "Fault mode": "Тип сбоя",
    "Fault intensity": "Интенсивность сбоя",
    "Effects": "Эффекты",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "Коррекция освещения с ИИ NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "Включить коррекцию освещения с ИИ",
    "Environment HDRI": "HDRI-карта окружения",
    "Relight mix": "Интенсивность коррекции освещения",
    "Light angle (pan)": "Горизонтальный угол освещения",
    "Subject brightness": "Яркость объекта",
    "Image Tune (Backlight, Color && Sharpness)": "Коррекция изображения (контровой свет, цвет && резкость)",
    "Enable Image Tune": "Включить коррекцию изображения",
    "Shadow / Backlight lift": "Осветление теней при контровом свете",
    "Color temp (Cool↔Warm)": "Цветовая температура (холодная ↔ тёплая)",
    "Post-crop sharpen": "Повышение резкости после кадрирования",
    "Restore AI Relighting && Image Tune Defaults": "Сбросить настройки освещения && изображения",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Отключает коррекцию освещения с ИИ и коррекцию изображения в текущем профиле.\nОсвещение с ИИ: "
        "дневной свет (оранжерея), интенсивность 65%, угол 0°, яркость объекта 100%.\nКоррекция "
        "изображения: осветление теней 0%, цветовая температура 0, повышение резкости 0%.\nНастройки "
        "камеры, остальных эффектов, кадрирования и звука сохраняются."
    ),
    "Lighting && Color": "Освещение && цвет",
    "Refresh physical V4L2 webcams": "Обновить список физических веб-камер V4L2",
    "Camera device": "Камера",
    "USB Auto-Reconnect Watchdog": "Автоматически переподключать USB-камеру",
    "Apply 30 FPS Profile": "Применить профиль 30 FPS",
    "Camera (V4L2)": "Камера (V4L2)",
    "Manual (1)": "Ручной режим (1)",
    "Aperture Priority (3)": "Приоритет диафрагмы (3)",
    "Switch EasyEffects presets": "Переключать профили EasyEffects",
    "Output preset": "Профиль вывода",
    "Input preset": "Профиль ввода",
    "Host EasyEffects not reachable inside container.": "EasyEffects на хосте недоступен из контейнера.",
    "Switch default audio devices": "Переключать аудиоустройства по умолчанию",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "Меняет устройство вывода PipeWire для всей системы. Зацикленные клипы воспроизводятся без звука."
    ),
    "System default speaker / headset (PipeWire)": "Динамики или гарнитура по умолчанию (PipeWire)",
    "Input device": "Устройство ввода",
    "Refresh audio choices": "Обновить список аудиоустройств",
    "Apply audio hooks now": "Применить настройки звука сейчас",
    "Audio && Device Hooks": "Звук && устройства",
    "System Default Microphone": "Микрофон по умолчанию",
    " (default)": " (по умолчанию)",
    "Auto-detect USB webcam": "Автоматически определять USB-камеру",
    "Choose sample clips": "Выбор клипов",
    "Play selected clips in the order shown": "Воспроизводить выбранные клипы в указанном порядке",
    "Select all": "Выбрать все",
    "Sample folder is empty. Record a sample first.": "Папка клипов пуста. Сначала запишите клип.",
    "Save Preset As": "Сохранить профиль как",
    "Preset name": "Имя профиля",
    "Saved: {path}": "Сохранено: {path}",
    "Recording failed: {error}": "Не удалось записать клип: {error}",
    "Recording… {percent}%": "Запись… {percent}%",
    "NVIDIA AI Video Relighting": "Коррекция освещения с ИИ NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet или модель фона на CPU",
    "VideoFX relighting": "коррекция освещения VideoFX",
    "Requires {requirement}. Open Models & Setup.": "Требуется {requirement}. Откройте «Модели & настройка».",
    "{title} · see Models && Setup": "{title} · см. «Модели && настройка»",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "Физическая камера не обнаружена. Подключите USB-камеру или выберите «Зацикленные клипы»."
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "Взгляд {eye} · Размытие {blur} · Свет {relight} · Вирт. камера {vcam}"
    ),
    "ready": "готово",
    "off": "выкл.",
    "ACTIVE": "ВКЛ.",
    "inactive": "неактивно",
    "SPEAKING": "РЕЧЬ",
    "quiet": "тишина",
    "Waiting for video…": "Ожидание видео…",
    "BEFORE": "ДО",
    "AFTER": "ПОСЛЕ",
    "BEFORE (RAW)": "ДО (ОРИГИНАЛ)",
    "Cancel setup": "Отменить настройку",
    "Stop waiting": "Прекратить ожидание",
    "Setup script missing from this installation.": "В этой установке отсутствует скрипт настройки.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Без загрузок доступны предпросмотр камеры, предварительное кадрирование, "
        "коррекция изображения & имитация сбоев."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Стандартный пакет / CPU (GPU NVIDIA и ключ не нужны)",
    "NVIDIA RTX Studio Pack": "Пакет NVIDIA RTX Studio",
    "NVIDIA RTX Studio Pack ({gpu})": "Пакет NVIDIA RTX Studio ({gpu})",
    "Status:": "Состояние:",
    "Effects:": "Эффекты:",
    "Requires:": "Требования:",
    "Background Blur & Studio Dim on CPU": "Размытие & затемнение фона на CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": (
        "Зрительный контакт, быстрая обработка фона на GPU & коррекция освещения с ИИ"
    ),
    "Docker + free NGC Catalog key": "Docker + бесплатный ключ NGC Catalog",
    "NGC API key:": "Ключ API NGC:",
    "Leave blank to use saved key": "Оставьте поле пустым, чтобы использовать сохранённый ключ",
    "Download CPU Background Model": "Загрузить модель фона для CPU",
    "Verify CPU Background Model": "Проверить модель фона для CPU",
    "Download / Verify NVIDIA Studio Pack": "Загрузить / проверить пакет NVIDIA Studio",
    "Restart Frame Forge now": "Перезапустить Frame Forge сейчас",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "Поддерживаемый GPU NVIDIA RTX не обнаружен. Для эффектов фона используйте "
        "стандартный пакет / CPU выше."
    ),
    "Installed (GPU preferred)": "Установлено (приоритет у GPU)",
    "Installed · verify model": "Установлено · проверьте модель",
    "Not installed · ~6 MB download": "Не установлено · загрузка около 6 МБ",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "Готово · коррекция взгляда, обработка фона на GPU & коррекция освещения с ИИ активны"
    ),
    "Run GPU setup from the host launcher": "Запустите настройку GPU через ярлык на хосте",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "Зрительный контакт: {eye} · Фон на GPU: {background} · Освещение с ИИ: {relighting}"
    ),
    "missing": "отсутствует",
    "Not installed": "Не установлено",
    "Show setup log": "Показать журнал настройки",
    "Hide setup log": "Скрыть журнал настройки",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): "Модель фона для CPU готова. Размытие и затемнение фона уже доступны на вкладке «Эффекты».",
    "CPU background model verified but could not be loaded.": "Модель фона для CPU проверена. Загрузить её не удалось.",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "Модели NVIDIA Studio проверены. Перезапустите Frame Forge, чтобы активировать эффекты."
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "Модели NVIDIA Studio проверены. Перезапустить Frame Forge сейчас, чтобы активировать коррекцию "
        "взгляда, обработку фона на GPU и коррекцию освещения с ИИ?"
    ),
    "Ready on CPU": "Готово к работе на CPU",
    "Checking the CPU background model…": "Проверка модели фона для CPU…",
    "Downloading the CPU background model…": "Загрузка модели фона для CPU…",
    "Verifying and saving the CPU background model…": "Проверка и сохранение модели фона для CPU…",
    "Could not save NGC key: {error}": "Не удалось сохранить ключ NGC: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "Проверка файлов NVIDIA. Загрузка и сборка моделей могут занять несколько минут."
    ),
    "Stopping setup…": "Остановка настройки…",
    "Could not start setup: ": "Не удалось запустить настройку: ",
    "Files verified.": "Файлы проверены.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "Модель фона для CPU проверена. Frame Forge применяет эффект фона на GPU."
    ),
    "Setup canceled. You can try again.": "Настройка отменена. Можно повторить попытку.",
    "Stopped waiting. Setup may still be running on the host.": (
        "Ожидание завершено. Настройка на хосте может ещё продолжаться."
    ),
    "Setup failed (exit {code}). See the setup log for details.": (
        "Не удалось завершить настройку (код {code}). Подробности в журнале настройки."
    ),
    "Bokeh Blur": "Размытие боке",
    "Studio Dim (Dark + Blur)": "Студия (затемнение + размытие)",
    "Warm Studio (Wooden)": "Тёплая студия (дерево)",
    "Daylight (Glasshouse)": "Дневной свет (оранжерея)",
    "Soft Lounge (Indoor)": "Мягкий свет (гостиная)",
    "Outdoor Golden Sky": "Золотое небо",
    "Warm Night Street": "Тёплый свет ночной улицы",
    "Add Poly Haven HDRI": "Добавить HDRI из Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "ID ресурса или ссылка polyhaven.com/a/…",
    "Fetch HDRI…": "Загрузить HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "CC0 HDRI предоставлены <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "HDRI Poly Haven",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Сначала введите ID HDRI из Poly Haven (например, studio_small_09) или ссылку."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Эта карта HDRI уже установлена локально и выбрана: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Скачать HDRI «{name}» ({resolution}) с Poly Haven (CC0)?\n\nРазмер загрузки: {mib} МиБ ({bytes} байт)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Не удалось загрузить HDRI с Poly Haven:\n{error}"
    ),
}
