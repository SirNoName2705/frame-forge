"""Italian translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Lingua (dopo il riavvio)",
    "Settings": "Impostazioni",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": "Invia il confronto prima/dopo (vista affiancata e pulsante Originale) alla videocamera virtuale",
    "Appearance && Language": "Aspetto && lingua",
    "Language": "Lingua",
    "Restart required": "Riavvio necessario",
    "Restart now": "Riavvia ora",
    "Restart later": "Riavvia più tardi",
    "Language saved. Restart Frame Forge now to apply the new interface language?": "Lingua salvata. Riavviare Frame Forge ora per applicare la nuova lingua dell’interfaccia?",
    "Color scheme": "Combinazione di colori",
    "System default": "Predefinita di sistema",
    "Light": "Chiara",
    "Dark": "Scura",
    "Window && Storage": "Finestra && archiviazione",
    "Window size is saved automatically when closing Frame Forge.": "Le dimensioni della finestra vengono salvate automaticamente alla chiusura di Frame Forge.",
    "Reset window size to default (1360 × 860)": "Ripristina le dimensioni predefinite della finestra (1360 × 860)",
    "Config file: {path}": "File di configurazione: {path}",
    "Sample recording duration": "Durata di registrazione del clip",
    "freeze_glitch": "Immagine bloccata",
    "heavy_pixelation": "Forte pixelatura",
    "artifact_storm": "Artefatti video",
    "Activate": "Attiva",
    "Set up virtual camera": "Configura la videocamera virtuale",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge non è riuscito ad aprire {device} in scrittura. Esegui questo comando in un terminale "
        "sull’host Linux:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "La configurazione chiede conferma prima di installare i pacchetti mancanti. Richiede sudo per "
        "installare i pacchetti, caricare o configurare il modulo del kernel oppure consentire l’accesso al "
        "dispositivo."
    ),
    "After setup completes, select Activate again.": "Al termine della configurazione, premi di nuovo Attiva.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Dopo la configurazione sull’host, esegui di nuovo il programma di installazione di Frame Forge in "
        "modalità Docker per ricreare il contenitore con la videocamera virtuale, quindi premi Attiva."
    ),
    "Copy command": "Copia comando",
    "Close": "Chiudi",
    "Deactivate": "Disattiva",
    "Starting preview…": "Avvio dell’anteprima…",
    "Save": "Salva",
    "Save As…": "Salva con nome…",
    "Delete": "Elimina",
    "Input source": "Sorgente video",
    "Live Camera": "Videocamera in diretta",
    "Sample Loop": "Clip in ripetizione",
    "Choose clips…": "Scegli clip…",
    "Record {seconds}s Sample": "Registra un clip di {seconds} s",
    "Preview": "Anteprima",
    "Effect Preview": "Anteprima degli effetti",
    "Split Before / After": "Prima/dopo affiancati",
    "Raw Source": "Immagine originale",
    "Mirror local preview": "Specchia l’anteprima locale",
    "Mirror the preview only. Crop editing uses source coordinates.": "Specchia solo l’anteprima. Il ritaglio usa le coordinate dell’immagine originale.",
    "Hold: Before": "Tieni premuto per vedere l’originale",
    "Press and hold to compare raw (Before) vs processed (After)": "Tieni premuto per confrontare l’immagine originale con quella elaborata.",
    "Edit Crop": "Modifica ritaglio",
    "Reset Crop": "Ripristina ritaglio",
    "Models && Setup": "Modelli && configurazione",
    "Enable pre-crop": "Ritaglia prima di applicare gli effetti",
    "Lock 16:9 aspect ratio": "Mantieni le proporzioni 16:9",
    "Crop rectangle": "Area di ritaglio",
    "Eye Contact": "Contatto visivo",
    "Allow natural lookaway": "Consenti di distogliere lo sguardo in modo naturale",
    "Eye Contact strength": "Intensità della correzione dello sguardo",
    "Only while I am speaking (Mic Gate)": "Solo mentre parlo (rilevamento dal microfono)",
    "Refresh PipeWire microphones": "Aggiorna i microfoni PipeWire",
    "Mic Gate device": "Microfono per il rilevamento della voce",
    "Mic: —": "Mic.: —",
    "Microphone": "Microfono",
    "Mic threshold (dB)": "Soglia del microfono (dB)",
    "Speaking hold": "Tempo di mantenimento dopo il parlato",
    "Alpha ramp": "Durata della transizione",
    "Background": "Sfondo",
    "Background Effect (Blur / Studio Dim)": "Effetto sfondo (sfocatura / oscuramento da studio)",
    "Background mode": "Modalità sfondo",
    "Blur strength": "Intensità della sfocatura",
    "Studio Dim darkness": "Intensità dell’oscuramento da studio",
    "Fault simulation (Kaputt)": "Simulazione di guasti (Kaputt)",
    "Fault mode": "Tipo di guasto",
    "Fault intensity": "Intensità del guasto",
    "Effects": "Effetti",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "Reilluminazione video con IA NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "Attiva la reilluminazione video con IA",
    "Environment HDRI": "Ambiente HDRI",
    "Relight mix": "Percentuale di reilluminazione",
    "Light angle (pan)": "Angolo orizzontale della luce",
    "Subject brightness": "Luminosità del soggetto",
    "Image Tune (Backlight, Color && Sharpness)": "Regolazione immagine (controluce, colore && nitidezza)",
    "Enable Image Tune": "Attiva la regolazione dell’immagine",
    "Shadow / Backlight lift": "Schiarisci le ombre e il controluce",
    "Color temp (Cool↔Warm)": "Temperatura colore (fredda ↔ calda)",
    "Post-crop sharpen": "Aumenta la nitidezza dopo il ritaglio",
    "Restore AI Relighting && Image Tune Defaults": "Ripristina i valori predefiniti di reilluminazione con IA && regolazione immagine",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Disattiva la reilluminazione con IA e la regolazione dell’immagine nel profilo "
        "corrente.\nReilluminazione con IA: Luce diurna (serra), intensità al 65%, angolo di 0°, "
        "luminosità del soggetto al 100%.\nRegolazione immagine: schiarimento ombre allo 0%, temperatura "
        "colore a 0 e nitidezza allo 0%.\nI controlli della videocamera, gli altri effetti, il ritaglio e "
        "le impostazioni audio vengono mantenuti."
    ),
    "Lighting && Color": "Illuminazione && colore",
    "Refresh physical V4L2 webcams": "Aggiorna le webcam V4L2",
    "Camera device": "Videocamera",
    "USB Auto-Reconnect Watchdog": "Riconnetti automaticamente la videocamera USB",
    "Apply 30 FPS Profile": "Applica il profilo a 30 FPS",
    "Camera (V4L2)": "Videocamera (V4L2)",
    "Manual (1)": "Manuale (1)",
    "Aperture Priority (3)": "Priorità di diaframma (3)",
    "Switch EasyEffects presets": "Cambia i profili di EasyEffects",
    "Output preset": "Profilo di uscita",
    "Input preset": "Profilo di ingresso",
    "Host EasyEffects not reachable inside container.": "EasyEffects sull’host non è raggiungibile dal contenitore.",
    "Switch default audio devices": "Cambia i dispositivi audio predefiniti",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": "Modifica l’uscita PipeWire per tutto il sistema. I clip in ripetizione sono senza audio.",
    "System default speaker / headset (PipeWire)": "Altoparlante / cuffie predefiniti (PipeWire)",
    "Input device": "Dispositivo di ingresso",
    "Refresh audio choices": "Aggiorna i dispositivi audio",
    "Apply audio hooks now": "Applica ora le impostazioni audio",
    "Audio && Device Hooks": "Audio && dispositivi",
    "System Default Microphone": "Microfono predefinito di sistema",
    " (default)": " (predefinito)",
    "Auto-detect USB webcam": "Rileva automaticamente la webcam USB",
    "Choose sample clips": "Scegli i clip di esempio",
    "Play selected clips in the order shown": "Riproduci i clip selezionati nell’ordine indicato",
    "Select all": "Seleziona tutto",
    "Sample folder is empty. Record a sample first.": "La cartella dei clip è vuota. Registra prima un clip.",
    "Save Preset As": "Salva profilo con nome",
    "Preset name": "Nome del profilo",
    "Saved: {path}": "Salvato: {path}",
    "Recording failed: {error}": "Registrazione non riuscita: {error}",
    "Recording… {percent}%": "Registrazione in corso… {percent}%",
    "NVIDIA AI Video Relighting": "Reilluminazione video con IA NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet o modello di sfondo per CPU",
    "VideoFX relighting": "Reilluminazione VideoFX",
    "Requires {requirement}. Open Models & Setup.": "Richiede {requirement}. Apri «Modelli & configurazione».",
    "{title} · see Models && Setup": "{title} · vedi Modelli && configurazione",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": "Nessuna videocamera fisica rilevata. Collega una videocamera USB o seleziona Clip in ripetizione.",
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": "Sguardo {eye} · Sfocatura {blur} · Reilluminazione {relight} · Videocamera virtuale {vcam}",
    "ready": "pronto",
    "off": "disattivato",
    "ACTIVE": "ATTIVA",
    "inactive": "inattiva",
    "SPEAKING": "VOCE",
    "quiet": "silenzio",
    "Waiting for video…": "In attesa del video…",
    "BEFORE": "PRIMA",
    "AFTER": "DOPO",
    "BEFORE (RAW)": "PRIMA (ORIGINALE)",
    "Cancel setup": "Annulla configurazione",
    "Stop waiting": "Interrompi attesa",
    "Setup script missing from this installation.": "Lo script di configurazione manca in questa installazione.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Integrati senza download: anteprima della videocamera, ritaglio preliminare, regolazione immagine & "
        "simulazione di guasti."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Pacchetto standard / CPU (senza GPU NVIDIA né chiave)",
    "NVIDIA RTX Studio Pack": "Pacchetto Studio NVIDIA RTX",
    "NVIDIA RTX Studio Pack ({gpu})": "Pacchetto Studio NVIDIA RTX ({gpu})",
    "Status:": "Stato:",
    "Effects:": "Effetti:",
    "Requires:": "Requisiti:",
    "Background Blur & Studio Dim on CPU": "Sfocatura dello sfondo & oscuramento da studio sulla CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": "Contatto visivo, effetti rapidi per lo sfondo su GPU & reilluminazione video con IA",
    "Docker + free NGC Catalog key": "Docker + chiave gratuita del NGC Catalog",
    "NGC API key:": "Chiave API NGC:",
    "Leave blank to use saved key": "Lascia vuoto per usare la chiave salvata",
    "Download CPU Background Model": "Scarica il modello di sfondo per CPU",
    "Verify CPU Background Model": "Verifica il modello di sfondo per CPU",
    "Download / Verify NVIDIA Studio Pack": "Scarica / verifica il pacchetto Studio NVIDIA",
    "Restart Frame Forge now": "Riavvia Frame Forge ora",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "Non è stata rilevata alcuna GPU NVIDIA RTX compatibile. Usa il pacchetto standard / CPU qui sopra "
        "per gli effetti di sfondo."
    ),
    "Installed (GPU preferred)": "Installato (precedenza alla GPU)",
    "Installed · verify model": "Installato · verifica il modello",
    "Not installed · ~6 MB download": "Non installato · download di circa 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": "Pronto · contatto visivo, effetti di sfondo su GPU & reilluminazione con IA attivi",
    "Run GPU setup from the host launcher": "Avvia la configurazione GPU dal launcher dell’host",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": "Contatto visivo: {eye} · Sfondo su GPU: {background} · Reilluminazione con IA: {relighting}",
    "missing": "mancante",
    "Not installed": "Non installato",
    "Show setup log": "Mostra il registro di configurazione",
    "Hide setup log": "Nascondi il registro di configurazione",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "Il modello di sfondo per CPU è pronto. Puoi attivare subito la sfocatura dello sfondo o "
        "l’oscuramento da studio nella scheda Effetti."
    ),
    "CPU background model verified but could not be loaded.": "Il modello di sfondo per CPU è stato verificato, ma non è stato possibile caricarlo.",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": "Modelli Studio NVIDIA verificati. Riavvia Frame Forge per attivare gli effetti.",
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "I modelli Studio NVIDIA sono stati verificati. Riavviare Frame Forge ora per attivare il contatto "
        "visivo, gli effetti di sfondo su GPU e la reilluminazione con IA?"
    ),
    "Ready on CPU": "Pronto su CPU",
    "Checking the CPU background model…": "Controllo del modello di sfondo per CPU…",
    "Downloading the CPU background model…": "Download del modello di sfondo per CPU…",
    "Verifying and saving the CPU background model…": "Verifica e salvataggio del modello di sfondo per CPU…",
    "Could not save NGC key: {error}": "Impossibile salvare la chiave NGC: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "Controllo dei file NVIDIA. Il download e la compilazione dei modelli possono richiedere diversi "
        "minuti."
    ),
    "Stopping setup…": "Interruzione della configurazione…",
    "Could not start setup: ": "Impossibile avviare la configurazione: ",
    "Files verified.": "File verificati.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": "Modello di sfondo per CPU verificato. Frame Forge usa la GPU per l’effetto sfondo.",
    "Setup canceled. You can try again.": "Configurazione annullata. Puoi riprovare.",
    "Stopped waiting. Setup may still be running on the host.": "Attesa interrotta. La configurazione potrebbe essere ancora in corso sull’host.",
    "Setup failed (exit {code}). See the setup log for details.": "Configurazione non riuscita (codice di uscita {code}). Per i dettagli, consulta il registro.",
    "Bokeh Blur": "Sfocatura bokeh",
    "Studio Dim (Dark + Blur)": "Studio scuro (+ sfocatura)",
    "Warm Studio (Wooden)": "Studio caldo (legno)",
    "Daylight (Glasshouse)": "Luce diurna (serra)",
    "Soft Lounge (Indoor)": "Luce soffusa (salotto)",
    "Outdoor Golden Sky": "Cielo dorato all’aperto",
    "Warm Night Street": "Strada notturna (luce calda)",
    "Add Poly Haven HDRI": "Aggiungi HDRI da Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "ID risorsa o link polyhaven.com/a/…",
    "Fetch HDRI…": "Scarica HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "HDRI CC0 forniti da <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "HDRI Poly Haven",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Inserisci prima un ID HDRI di Poly Haven (ad esempio studio_small_09) o un link."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Questo HDRI è già installato localmente ed è stato selezionato: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Scaricare l’HDRI \"{name}\" ({resolution}) da Poly Haven (CC0)?\n\nDimensione download: {mib} MiB ({bytes} byte)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Impossibile scaricare l’HDRI da Poly Haven:\n{error}"
    ),
}
