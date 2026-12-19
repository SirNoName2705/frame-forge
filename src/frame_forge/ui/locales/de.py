"""German translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Live Output": "Live-Ausgabe",
    "A/V Sync Offset": "A/V-Synchronversatz",
    "Reset Offset": "Versatz zurücksetzen",
    "Video delayed by {ms} ms": "Video um {ms} ms verzögert",
    "Audio delayed by {ms} ms": "Audio um {ms} ms verzögert",
    "Monitor live microphone locally": "Live-Mikrofon lokal abhören",
    "Allow raw microphone audio if Noise Removal fails": "Bei Fehler der Rauschunterdrückung Rohsignal erlauben",
    "Local monitor failed: {error}": "Lokales Abhören fehlgeschlagen: {error}",
    "Live and sample mode": "Modus für Live-Mikrofon und Samples",
    "Frame Forge microphone": "Frame-Forge-Mikrofon",
    "{device} (unavailable)": "{device} (nicht verfügbar)",
    "Record with microphone": "Mit Mikrofon aufnehmen",
    "Recording microphone": "Aufnahmemikrofon",
    "Select a recording microphone…": "Aufnahmemikrofon auswählen …",
    "No recording microphone is available.": "Kein Aufnahmemikrofon verfügbar.",
    "Cancel recording": "Aufnahme abbrechen",
    "Language (after restart)": "Sprache (nach Neustart)",
    "Settings": "Einstellungen",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "Vorher/Nachher-Vergleich (geteiltes Bild und gedrückte Original-Taste) an die virtuelle Kamera "
        "senden"
    ),
    "Appearance && Language": "Darstellung && Sprache",
    "Language": "Sprache",
    "Restart required": "Neustart erforderlich",
    "Restart now": "Jetzt neu starten",
    "Restart later": "Später neu starten",
    "Language saved. Restart Frame Forge now to apply the new interface language?": "Sprache gespeichert. Frame Forge jetzt neu starten, um die neue Oberflächensprache zu übernehmen?",
    "Color scheme": "Farbschema",
    "System default": "Systemstandard",
    "Light": "Hell",
    "Dark": "Dunkel",
    "Window && Storage": "Fenster && Speicherort",
    "Window size is saved automatically when closing Frame Forge.": "Die Fenstergröße wird beim Schließen von Frame Forge automatisch gespeichert.",
    "Reset window size to default (1360 × 860)": "Fenstergröße auf Standard zurücksetzen (1360 × 860)",
    "Config file: {path}": "Konfigurationsdatei: {path}",
    "Sample recording duration": "Aufnahmedauer",
    "freeze_glitch": "Standbildstörung",
    "heavy_pixelation": "Starke Verpixelung",
    "artifact_storm": "Bildartefakte",
    "Activate": "Aktivieren",
    "Set up virtual camera": "Virtuelle Kamera einrichten",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge konnte {device} nicht zum Schreiben öffnen. Führe diesen Befehl in einem Terminal auf "
        "dem Linux-Host aus:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "Das Setup fragt vor der Installation fehlender Pakete nach. Beim Installieren von Paketen, beim "
        "Laden oder Einrichten des Kernelmoduls und beim Freigeben des Geräts kann sudo nötig sein."
    ),
    "After setup completes, select Activate again.": "Wähle nach der Einrichtung erneut Aktivieren.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Starte nach der Einrichtung auf dem Host den Frame Forge Installer erneut im Docker-Modus, um den "
        "Container mit der virtuellen Kamera neu zu erstellen. Wähle dann Aktivieren."
    ),
    "Copy command": "Befehl kopieren",
    "Close": "Schließen",
    "Deactivate": "Deaktivieren",
    "Starting preview…": "Vorschau startet…",
    "Save": "Speichern",
    "Save As…": "Speichern unter…",
    "Delete": "Löschen",
    "Input source": "Bildquelle",
    "Live Camera": "Live-Kamera",
    "Sample Loop": "Clip-Schleife",
    "Pause": "Pause",
    "Resume": "Fortsetzen",
    "Mute sample audio": "Sample-Ton stumm",
    "Sample audio unavailable: {error}": "Sample-Ton nicht verfügbar: {error}",
    "Choose clips…": "Clips auswählen…",
    "Record {seconds}s Sample": "{seconds} s langen Clip aufnehmen",
    "Preview": "Vorschau",
    "Effect Preview": "Effektvorschau",
    "Split Before / After": "Vorher/Nachher vergleichen",
    "Raw Source": "Originalbild",
    "Mirror local preview": "Lokale Vorschau spiegeln",
    "Mirror the preview only. Crop editing uses source coordinates.": "Spiegelt die lokale Vorschau. Beim Zuschneiden wird das Originalbild angezeigt.",
    "Hold: Before": "Für Original gedrückt halten",
    "Press and hold to compare raw (Before) vs processed (After)": "Gedrückt halten, um das Original mit dem bearbeiteten Bild zu vergleichen",
    "Edit Crop": "Zuschnitt bearbeiten",
    "Reset Crop": "Zuschnitt zurücksetzen",
    "Models && Setup": "Modelle && Einrichtung",
    "Enable pre-crop": "Vorab zuschneiden",
    "Lock 16:9 aspect ratio": "Seitenverhältnis 16:9 beibehalten",
    "Crop rectangle": "Bildausschnitt",
    "Eye Contact": "Blickkontakt",
    "Allow natural lookaway": "Natürliches Wegschauen zulassen",
    "Eye Contact strength": "Stärke der Blickkorrektur",
    "Only while I am speaking (Mic Gate)": "Nur während ich spreche",
    "Refresh PipeWire microphones": "PipeWire-Mikrofone aktualisieren",
    "Mic Gate device": "Mikrofon für Spracherkennung",
    "Mic: —": "Mikro: —",
    "Microphone": "Mikrofon",
    "Mic threshold (dB)": "Mikrofonschwelle (dB)",
    "Speaking hold": "Nachlaufzeit",
    "Alpha ramp": "Überblendzeit",
    "Background": "Hintergrund",
    "Background Effect (Blur / Studio Dim)": "Hintergrundeffekt (Weichzeichnen / Abdunkeln)",
    "Background mode": "Hintergrundmodus",
    "Blur strength": "Unschärfe",
    "Studio Dim darkness": "Stärke der Abdunklung",
    "Fault simulation (Kaputt)": "Fehlersimulation (Kaputt)",
    "Fault mode": "Fehlerart",
    "Fault intensity": "Fehlerstärke",
    "Effects": "Effekte",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "NVIDIA-KI-Beleuchtung (RTX VideoFX)",
    "Enable AI Video Relighting": "KI-Beleuchtung aktivieren",
    "Environment HDRI": "HDRI-Umgebung",
    "Relight mix": "Beleuchtungsanteil",
    "Light angle (pan)": "Lichtrichtung",
    "Subject brightness": "Motivhelligkeit",
    "Image Tune (Backlight, Color && Sharpness)": "Bildkorrektur (Gegenlicht, Farbe && Schärfe)",
    "Enable Image Tune": "Bildkorrektur aktivieren",
    "Shadow / Backlight lift": "Schatten bei Gegenlicht aufhellen",
    "Color temp (Cool↔Warm)": "Farbtemperatur (kalt ↔ warm)",
    "Post-crop sharpen": "Nach dem Zuschnitt schärfen",
    "Restore AI Relighting && Image Tune Defaults": "KI-Beleuchtung && Bildkorrektur auf Standard setzen",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Schaltet KI-Beleuchtung und Bildkorrektur im aktuellen Preset aus.\nKI-Beleuchtung: Tageslicht "
        "(Gewächshaus), 65% Beleuchtungsanteil, 0° Lichtrichtung, 100% Motivhelligkeit.\nBildkorrektur: "
        "0% Schattenaufhellung, 0 Farbtemperatur, 0% Schärfung.\nKameraregler, andere Effekte, Zuschnitt "
        "und Audioeinstellungen bleiben erhalten."
    ),
    "Lighting && Color": "Beleuchtung && Farbe",
    "Refresh physical V4L2 webcams": "V4L2-Webcams aktualisieren",
    "Camera device": "Kamera",
    "USB Auto-Reconnect Watchdog": "USB-Kamera automatisch neu verbinden",
    "Apply 30 FPS Profile": "30-FPS-Profil anwenden",
    "Camera (V4L2)": "Kamera (V4L2)",
    "Manual (1)": "Manuell (1)",
    "Aperture Priority (3)": "Zeitautomatik (3)",
    "Switch EasyEffects presets": "EasyEffects-Profile wechseln",
    "Output preset": "Ausgabeprofil",
    "Input preset": "Eingabeprofil",
    "Host EasyEffects not reachable inside container.": "EasyEffects auf dem Host ist vom Container aus nicht erreichbar.",
    "Switch default audio devices": "Standard-Audiogeräte wechseln",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": "Ändert die systemweite PipeWire-Ausgabe. Clips in der Schleife haben keinen Ton.",
    "System default speaker / headset (PipeWire)": "Standardlautsprecher / Headset (PipeWire)",
    "Input device": "Eingabegerät",
    "Refresh audio choices": "Audiogeräte aktualisieren",
    "Apply audio hooks now": "Audioeinstellungen jetzt anwenden",
    "Audio && Device Hooks": "Audio && Geräte",
    "System Default Microphone": "Standardmikrofon",
    " (default)": " (Standard)",
    "Auto-detect USB webcam": "USB-Webcam automatisch erkennen",
    "Choose sample clips": "Beispielclips auswählen",
    "Play selected clips in the order shown": "Ausgewählte Clips in der angezeigten Reihenfolge abspielen",
    "Select all": "Alle auswählen",
    "Sample folder is empty. Record a sample first.": "Der Clip-Ordner ist leer. Nimm zuerst einen Clip auf.",
    "Save Preset As": "Profil speichern unter",
    "Preset name": "Profilname",
    "Saved: {path}": "Gespeichert: {path}",
    "Recording failed: {error}": "Aufnahme fehlgeschlagen: {error}",
    "Recording… {percent}%": "Aufnahme läuft… {percent} %",
    "NVIDIA AI Video Relighting": "NVIDIA-KI-Beleuchtung",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet oder CPU-Hintergrundmodell",
    "VideoFX relighting": "VideoFX-Beleuchtung",
    "Requires {requirement}. Open Models & Setup.": "Erfordert {requirement}. Öffne „Modelle & Einrichtung“.",
    "{title} · see Models && Setup": "{title} · siehe Modelle && Einrichtung",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": "Keine Kamera erkannt. Schließe eine USB-Kamera an oder wähle die Clip-Schleife.",
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": "Blickkontakt {eye} · Unschärfe {blur} · Beleuchtung {relight} · VCam {vcam}",
    "ready": "bereit",
    "off": "aus",
    "ACTIVE": "AKTIV",
    "inactive": "inaktiv",
    "SPEAKING": "SPRACHE",
    "quiet": "still",
    "Waiting for video…": "Warte auf Videobild…",
    "BEFORE": "VORHER",
    "AFTER": "NACHHER",
    "BEFORE (RAW)": "VORHER (ORIGINAL)",
    "Cancel setup": "Einrichtung abbrechen",
    "Stop waiting": "Warten beenden",
    "Setup script missing from this installation.": "In dieser Installation fehlt das Einrichtungsskript.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": "Ohne Downloads verfügbar: Kameravorschau, Vorab-Zuschnitt, Bildkorrektur & Fehlersimulation.",
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Standard / CPU-Paket (ohne NVIDIA-GPU oder Schlüssel)",
    "NVIDIA RTX Studio Pack": "NVIDIA RTX Studio-Paket",
    "NVIDIA RTX Studio Pack ({gpu})": "NVIDIA RTX Studio-Paket ({gpu})",
    "Status:": "Status:",
    "Effects:": "Effekte:",
    "Requires:": "Voraussetzungen:",
    "Background Blur & Studio Dim on CPU": "Hintergrundunschärfe & Studio-Abdunklung auf der CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": "Blickkontakt, schnelle GPU-Hintergrundeffekte & KI-Videobeleuchtung",
    "Docker + free NGC Catalog key": "Docker + kostenloser Schlüssel für den NGC Catalog",
    "NGC API key:": "NGC-API-Schlüssel:",
    "Leave blank to use saved key": "Leer lassen, um den gespeicherten Schlüssel zu verwenden",
    "Download CPU Background Model": "CPU-Hintergrundmodell herunterladen",
    "Verify CPU Background Model": "CPU-Hintergrundmodell prüfen",
    "Download / Verify NVIDIA Studio Pack": "NVIDIA Studio-Paket herunterladen / prüfen",
    "Restart Frame Forge now": "Frame Forge jetzt neu starten",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "Keine unterstützte NVIDIA RTX-GPU erkannt. Für Hintergrundeffekte kannst du oben das Standard / "
        "CPU-Paket verwenden."
    ),
    "Installed (GPU preferred)": "Installiert (GPU wird bevorzugt)",
    "Installed · verify model": "Installiert · Modell prüfen",
    "Not installed · ~6 MB download": "Nicht installiert · ca. 6 MB Download",
    "Ready · Eye Contact, GPU Background & AI Relighting active": "Bereit · Blickkontakt, GPU-Hintergrundeffekte & KI-Beleuchtung aktiv",
    "Run GPU setup from the host launcher": "GPU-Einrichtung über den Host-Starter starten",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": "Blickkontakt: {eye} · GPU-Hintergrund: {background} · KI-Beleuchtung: {relighting}",
    "missing": "fehlt",
    "Not installed": "Nicht installiert",
    "Show setup log": "Einrichtungsprotokoll anzeigen",
    "Hide setup log": "Einrichtungsprotokoll ausblenden",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "CPU-Hintergrundmodell bereit. Du kannst Hintergrundunschärfe oder Studio-Abdunklung sofort im Tab "
        "„Effekte“ einschalten."
    ),
    "CPU background model verified but could not be loaded.": "Das CPU-Hintergrundmodell wurde geprüft und konnte nicht geladen werden.",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": "NVIDIA Studio-Modelle geprüft. Starte Frame Forge neu, um die Effekte zu aktivieren.",
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "Die NVIDIA Studio-Modelle wurden geprüft. Frame Forge jetzt neu starten, um Blickkontakt, "
        "GPU-Hintergrundeffekte und KI-Beleuchtung zu aktivieren?"
    ),
    "Ready on CPU": "Auf CPU bereit",
    "Checking the CPU background model…": "CPU-Hintergrundmodell wird geprüft…",
    "Downloading the CPU background model…": "CPU-Hintergrundmodell wird heruntergeladen…",
    "Verifying and saving the CPU background model…": "CPU-Hintergrundmodell wird geprüft und gespeichert…",
    "Could not save NGC key: {error}": "NGC-Schlüssel konnte nicht gespeichert werden: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": "NVIDIA-Dateien werden geprüft. Downloads und Modellerstellung können mehrere Minuten dauern.",
    "Stopping setup…": "Einrichtung wird beendet…",
    "Could not start setup: ": "Einrichtung konnte nicht gestartet werden: ",
    "Files verified.": "Dateien geprüft.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": "CPU-Hintergrundmodell geprüft. Frame Forge nutzt deine GPU für den Hintergrundeffekt.",
    "Setup canceled. You can try again.": "Einrichtung abgebrochen. Du kannst es erneut versuchen.",
    "Stopped waiting. Setup may still be running on the host.": "Warten beendet. Die Einrichtung auf dem Host kann weiterlaufen.",
    "Setup failed (exit {code}). See the setup log for details.": "Einrichtung fehlgeschlagen (Code {code}). Details stehen im Einrichtungsprotokoll.",
    "Bokeh Blur": "Bokeh-Unschärfe",
    "Studio Dim (Dark + Blur)": "Studio (Abdunklung + Unschärfe)",
    "Warm Studio (Wooden)": "Warmes Studio (Holz)",
    "Daylight (Glasshouse)": "Tageslicht (Gewächshaus)",
    "Soft Lounge (Indoor)": "Sanftes Lounge-Licht (Innenraum)",
    "Outdoor Golden Sky": "Goldener Himmel",
    "Warm Night Street": "Warme Straßenbeleuchtung",
    "Add Poly Haven HDRI": "Poly-Haven-HDRI nachladen",
    "Asset ID or polyhaven.com/a/… link": "Asset-ID oder polyhaven.com/a/…-Link",
    "Fetch HDRI…": "HDRI abrufen…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "CC0-HDRIs bereitgestellt über <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "Poly-Haven-HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Gib zuerst eine Poly-Haven-HDRI-ID (z. B. studio_small_09) oder einen Link ein."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Dieses HDRI ist bereits lokal installiert und wurde ausgewählt: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "HDRI „{name}“ ({resolution}) von Poly Haven (CC0) herunterladen?\n\nDownload-Größe: {mib} MiB ({bytes} Bytes)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Poly-Haven-HDRI konnte nicht geladen werden:\n{error}"
    ),
}
