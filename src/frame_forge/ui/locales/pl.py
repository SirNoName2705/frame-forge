"""Polish translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Język (po ponownym uruchomieniu)",
    "Settings": "Ustawienia",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "Przesyłaj porównanie przed/po (podzielony obraz i podgląd oryginału) do kamery wirtualnej"
    ),
    "Appearance && Language": "Wygląd && język",
    "Language": "Język",
    "Restart required": "Wymagane ponowne uruchomienie",
    "Restart now": "Uruchom ponownie teraz",
    "Restart later": "Uruchom ponownie później",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "Zapisano język. Uruchomić ponownie Frame Forge, aby zastosować nowy język interfejsu?"
    ),
    "Color scheme": "Schemat kolorów",
    "System default": "Domyślny systemowy",
    "Light": "Jasny",
    "Dark": "Ciemny",
    "Window && Storage": "Okno && przechowywanie danych",
    "Window size is saved automatically when closing Frame Forge.": (
        "Rozmiar okna jest zapisywany automatycznie przy zamykaniu Frame Forge."
    ),
    "Reset window size to default (1360 × 860)": "Przywróć domyślny rozmiar okna (1360 × 860)",
    "Config file: {path}": "Plik konfiguracji: {path}",
    "Sample recording duration": "Czas nagrywania klipu przykładowego",
    "freeze_glitch": "Zatrzymany obraz",
    "heavy_pixelation": "Silna pikselizacja",
    "artifact_storm": "Liczne artefakty obrazu",
    "Activate": "Włącz",
    "Set up virtual camera": "Skonfiguruj kamerę wirtualną",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge nie mógł otworzyć urządzenia {device} do zapisu. Uruchom to polecenie w terminalu na "
        "hoście z Linuksem:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "Instalator poprosi o potwierdzenie przed instalacją brakujących pakietów. Użyje sudo do instalacji "
        "pakietów, załadowania lub skonfigurowania modułu jądra albo przyznania dostępu do urządzenia."
    ),
    "After setup completes, select Activate again.": "Po zakończeniu konfiguracji kliknij ponownie Włącz.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Po skonfigurowaniu hosta uruchom ponownie instalator Frame Forge w trybie Docker, aby odtworzyć "
        "kontener z dostępem do kamery wirtualnej. Następnie kliknij Włącz."
    ),
    "Copy command": "Kopiuj polecenie",
    "Close": "Zamknij",
    "Deactivate": "Wyłącz",
    "Starting preview…": "Uruchamianie podglądu…",
    "Save": "Zapisz",
    "Save As…": "Zapisz jako…",
    "Delete": "Usuń",
    "Input source": "Źródło obrazu",
    "Live Camera": "Obraz z kamery",
    "Sample Loop": "Klip w pętli",
    "Choose clips…": "Wybierz klipy…",
    "Record {seconds}s Sample": "Nagraj klip ({seconds} s)",
    "Preview": "Podgląd",
    "Effect Preview": "Podgląd efektów",
    "Split Before / After": "Przed i po obok siebie",
    "Raw Source": "Obraz oryginalny",
    "Mirror local preview": "Odbij podgląd w poziomie",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "Odbicie dotyczy tylko podglądu. Kadrowanie używa współrzędnych obrazu źródłowego."
    ),
    "Hold: Before": "Przytrzymaj, aby zobaczyć oryginał",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "Przytrzymaj, aby porównać obraz oryginalny (przed) z przetworzonym (po)"
    ),
    "Edit Crop": "Edytuj kadr",
    "Reset Crop": "Przywróć pełny kadr",
    "Models && Setup": "Modele && konfiguracja",
    "Enable pre-crop": "Kadruj przed nałożeniem efektów",
    "Lock 16:9 aspect ratio": "Zablokuj proporcje 16:9",
    "Crop rectangle": "Obszar kadrowania",
    "Eye Contact": "Kontakt wzrokowy",
    "Allow natural lookaway": "Zezwalaj na naturalne odwracanie wzroku",
    "Eye Contact strength": "Siła korekcji spojrzenia",
    "Only while I am speaking (Mic Gate)": "Tylko gdy mówię (wykrywanie przez mikrofon)",
    "Refresh PipeWire microphones": "Odśwież listę mikrofonów PipeWire",
    "Mic Gate device": "Mikrofon do wykrywania mowy",
    "Mic: —": "Mikr.: —",
    "Microphone": "Mikrofon",
    "Mic threshold (dB)": "Próg mikrofonu (dB)",
    "Speaking hold": "Czas podtrzymania po zakończeniu mowy",
    "Alpha ramp": "Czas przejścia",
    "Background": "Tło",
    "Background Effect (Blur / Studio Dim)": "Efekt tła (rozmycie / przyciemnienie studyjne)",
    "Background mode": "Tryb tła",
    "Blur strength": "Siła rozmycia",
    "Studio Dim darkness": "Stopień przyciemnienia studyjnego",
    "Fault simulation (Kaputt)": "Symulacja usterek (Kaputt)",
    "Fault mode": "Rodzaj usterki",
    "Fault intensity": "Natężenie usterki",
    "Effects": "Efekty",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "Zmiana oświetlenia wideo z użyciem AI NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "Włącz zmianę oświetlenia wideo z użyciem AI",
    "Environment HDRI": "Otoczenie HDRI",
    "Relight mix": "Siła efektu oświetlenia",
    "Light angle (pan)": "Kąt światła w poziomie",
    "Subject brightness": "Jasność postaci",
    "Image Tune (Backlight, Color && Sharpness)": "Korekcja obrazu (światło od tyłu, kolor && ostrość)",
    "Enable Image Tune": "Włącz korekcję obrazu",
    "Shadow / Backlight lift": "Rozjaśnij cienie i obszary pod światło",
    "Color temp (Cool↔Warm)": "Temperatura barwowa (chłodna ↔ ciepła)",
    "Post-crop sharpen": "Wyostrz po kadrowaniu",
    "Restore AI Relighting && Image Tune Defaults": "Przywróć domyślne ustawienia oświetlenia AI && korekcji obrazu",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Wyłącza oświetlenie AI i korekcję obrazu w bieżącym profilu.\nOświetlenie AI: Światło dzienne "
        "(szklarnia), siła 65%, kąt 0°, jasność postaci 100%.\nKorekcja obrazu: rozjaśnienie cieni 0%, "
        "temperatura barwowa 0, wyostrzanie 0%.\nZachowuje ustawienia kamery, pozostałych efektów, "
        "kadrowania i dźwięku."
    ),
    "Lighting && Color": "Oświetlenie && kolor",
    "Refresh physical V4L2 webcams": "Odśwież listę fizycznych kamer V4L2",
    "Camera device": "Kamera",
    "USB Auto-Reconnect Watchdog": "Automatycznie podłączaj ponownie kamerę USB",
    "Apply 30 FPS Profile": "Zastosuj profil 30 FPS",
    "Camera (V4L2)": "Kamera (V4L2)",
    "Manual (1)": "Ręczny (1)",
    "Aperture Priority (3)": "Priorytet przysłony (3)",
    "Switch EasyEffects presets": "Przełącz profile EasyEffects",
    "Output preset": "Profil wyjścia",
    "Input preset": "Profil wejścia",
    "Host EasyEffects not reachable inside container.": "EasyEffects na hoście jest niedostępny z kontenera.",
    "Switch default audio devices": "Przełącz domyślne urządzenia audio",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "Zmienia wyjście PipeWire w całym systemie. Zapętlone klipy nie mają dźwięku."
    ),
    "System default speaker / headset (PipeWire)": "Domyślny głośnik / zestaw słuchawkowy (PipeWire)",
    "Input device": "Urządzenie wejściowe",
    "Refresh audio choices": "Odśwież listę urządzeń audio",
    "Apply audio hooks now": "Zastosuj teraz ustawienia dźwięku",
    "Audio && Device Hooks": "Dźwięk && urządzenia",
    "System Default Microphone": "Domyślny mikrofon systemu",
    " (default)": " (domyślny)",
    "Auto-detect USB webcam": "Automatycznie wykryj kamerę USB",
    "Choose sample clips": "Wybierz klipy przykładowe",
    "Play selected clips in the order shown": "Odtwórz wybrane klipy w podanej kolejności",
    "Select all": "Zaznacz wszystko",
    "Sample folder is empty. Record a sample first.": "Folder klipów jest pusty. Najpierw nagraj klip.",
    "Save Preset As": "Zapisz profil jako",
    "Preset name": "Nazwa profilu",
    "Saved: {path}": "Zapisano: {path}",
    "Recording failed: {error}": "Błąd nagrywania: {error}",
    "Recording… {percent}%": "Nagrywanie… {percent}%",
    "NVIDIA AI Video Relighting": "Zmiana oświetlenia wideo z użyciem AI NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet lub model tła dla CPU",
    "VideoFX relighting": "Zmiana oświetlenia VideoFX",
    "Requires {requirement}. Open Models & Setup.": "Wymagane: {requirement}. Otwórz kartę „Modele & konfiguracja”.",
    "{title} · see Models && Setup": "{title} · zobacz Modele && konfiguracja",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "Nie wykryto fizycznej kamery. Podłącz kamerę USB lub wybierz Klip w pętli."
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "Spojrzenie {eye} · Rozmycie {blur} · Oświetlenie {relight} · Kamera wirtualna {vcam}"
    ),
    "ready": "gotowe",
    "off": "wył.",
    "ACTIVE": "AKTYWNA",
    "inactive": "nieaktywna",
    "SPEAKING": "MOWA",
    "quiet": "cisza",
    "Waiting for video…": "Oczekiwanie na obraz…",
    "BEFORE": "PRZED",
    "AFTER": "PO",
    "BEFORE (RAW)": "PRZED (ORYGINAŁ)",
    "Cancel setup": "Anuluj konfigurację",
    "Stop waiting": "Przerwij oczekiwanie",
    "Setup script missing from this installation.": "W tej instalacji brakuje skryptu konfiguracji.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Wbudowane, bez pobierania: podgląd kamery, kadrowanie przed efektami, korekcja obrazu & symulacja usterek."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Pakiet standardowy / CPU (bez karty NVIDIA i klucza)",
    "NVIDIA RTX Studio Pack": "Pakiet Studio NVIDIA RTX",
    "NVIDIA RTX Studio Pack ({gpu})": "Pakiet Studio NVIDIA RTX ({gpu})",
    "Status:": "Stan:",
    "Effects:": "Efekty:",
    "Requires:": "Wymagania:",
    "Background Blur & Studio Dim on CPU": "Rozmycie tła & przyciemnienie studyjne na CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": (
        "Kontakt wzrokowy, szybkie efekty tła na GPU & zmiana oświetlenia wideo z użyciem AI"
    ),
    "Docker + free NGC Catalog key": "Docker + bezpłatny klucz z NGC Catalog",
    "NGC API key:": "Klucz API NGC:",
    "Leave blank to use saved key": "Pozostaw puste, aby użyć zapisanego klucza",
    "Download CPU Background Model": "Pobierz model tła dla CPU",
    "Verify CPU Background Model": "Sprawdź model tła dla CPU",
    "Download / Verify NVIDIA Studio Pack": "Pobierz / sprawdź pakiet Studio NVIDIA",
    "Restart Frame Forge now": "Uruchom ponownie Frame Forge teraz",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "Nie wykryto obsługiwanej karty NVIDIA RTX. Aby korzystać z efektów tła, użyj pakietu standardowego "
        "/ CPU powyżej."
    ),
    "Installed (GPU preferred)": "Zainstalowano (preferowane GPU)",
    "Installed · verify model": "Zainstalowano · sprawdź model",
    "Not installed · ~6 MB download": "Brak instalacji · do pobrania ok. 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "Gotowe · kontakt wzrokowy, efekty tła na GPU & oświetlenie AI aktywne"
    ),
    "Run GPU setup from the host launcher": "Uruchom konfigurację GPU z programu startowego na hoście",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "Kontakt wzrokowy: {eye} · Tło na GPU: {background} · Oświetlenie AI: {relighting}"
    ),
    "missing": "brak",
    "Not installed": "Brak instalacji",
    "Show setup log": "Pokaż dziennik konfiguracji",
    "Hide setup log": "Ukryj dziennik konfiguracji",
    "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right away.": (
        "Model tła dla CPU jest gotowy. Na karcie Efekty możesz już włączyć rozmycie tła lub przyciemnienie "
        "studyjne."
    ),
    "CPU background model verified but could not be loaded.": (
        "Sprawdzono model tła dla CPU, ale nie udało się go załadować."
    ),
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "Sprawdzono modele Studio NVIDIA. Uruchom ponownie Frame Forge, aby włączyć efekty."
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "Sprawdzono modele Studio NVIDIA. Uruchomić ponownie Frame Forge, aby włączyć kontakt wzrokowy, "
        "efekty tła na GPU i oświetlenie AI?"
    ),
    "Ready on CPU": "Gotowe na CPU",
    "Checking the CPU background model…": "Sprawdzanie modelu tła dla CPU…",
    "Downloading the CPU background model…": "Pobieranie modelu tła dla CPU…",
    "Verifying and saving the CPU background model…": "Sprawdzanie i zapisywanie modelu tła dla CPU…",
    "Could not save NGC key: {error}": "Nie można zapisać klucza NGC: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "Sprawdzanie plików NVIDIA. Pobieranie i kompilowanie modeli może potrwać kilka minut."
    ),
    "Stopping setup…": "Zatrzymywanie konfiguracji…",
    "Could not start setup: ": "Nie można rozpocząć konfiguracji: ",
    "Files verified.": "Sprawdzono pliki.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "Sprawdzono model tła dla CPU. Frame Forge używa GPU do efektu tła."
    ),
    "Setup canceled. You can try again.": "Anulowano konfigurację. Możesz spróbować ponownie.",
    "Stopped waiting. Setup may still be running on the host.": (
        "Przerwano oczekiwanie. Konfiguracja może nadal trwać na hoście."
    ),
    "Setup failed (exit {code}). See the setup log for details.": (
        "Błąd konfiguracji (kod zakończenia {code}). Szczegóły znajdziesz w dzienniku konfiguracji."
    ),
    "Bokeh Blur": "Rozmycie bokeh",
    "Studio Dim (Dark + Blur)": "Ciemne studio (przyciemnienie + rozmycie)",
    "Warm Studio (Wooden)": "Ciepłe studio (drewno)",
    "Daylight (Glasshouse)": "Światło dzienne (szklarnia)",
    "Soft Lounge (Indoor)": "Miękkie światło (salon)",
    "Outdoor Golden Sky": "Złote niebo (plener)",
    "Warm Night Street": "Ciepłe światło (nocna ulica)",
    "Add Poly Haven HDRI": "Dodaj HDRI z Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "ID zasobu lub link polyhaven.com/a/…",
    "Fetch HDRI…": "Pobierz HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "Środowiska HDRI CC0 udostępniane przez <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "HDRI z Poly Haven",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Najpierw wpisz identyfikator HDRI z Poly Haven (np. studio_small_09) lub link."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "To środowisko HDRI jest już zainstalowane lokalnie i zostało wybrane: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Pobrać HDRI „{name}” ({resolution}) z Poly Haven (CC0)?\n\nRozmiar pobierania: {mib} MiB ({bytes} bajtów)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Nie udało się pobrać HDRI z Poly Haven:\n{error}"
    ),
}
