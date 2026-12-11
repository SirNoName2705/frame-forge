"""Dutch translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Taal (na herstart)",
    "Settings": "Instellingen",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "Stuur de voor/na-vergelijking (gedeeld beeld en knop Origineel) naar de virtuele camera"
    ),
    "Appearance && Language": "Weergave && taal",
    "Language": "Taal",
    "Restart required": "Herstart vereist",
    "Restart now": "Nu herstarten",
    "Restart later": "Later herstarten",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "Taal opgeslagen. Wil je Frame Forge nu herstarten om de nieuwe interfacetaal toe te passen?"
    ),
    "Color scheme": "Kleurenschema",
    "System default": "Systeemstandaard",
    "Light": "Licht",
    "Dark": "Donker",
    "Window && Storage": "Venster && opslag",
    "Window size is saved automatically when closing Frame Forge.": (
        "De venstergrootte wordt automatisch opgeslagen bij het sluiten van Frame Forge."
    ),
    "Reset window size to default (1360 × 860)": "Standaardvenstergrootte herstellen (1360 × 860)",
    "Config file: {path}": "Configuratiebestand: {path}",
    "Sample recording duration": "Opnameduur van voorbeeldclips",
    "freeze_glitch": "Beeld bevriezen",
    "heavy_pixelation": "Sterke pixelvorming",
    "artifact_storm": "Veel beeldartefacten",
    "Activate": "Activeren",
    "Set up virtual camera": "Virtuele camera instellen",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge kon {device} niet openen om ernaar te schrijven. Voer deze opdracht uit in een terminal "
        "op de Linux-host:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "De installatie vraagt om bevestiging voordat ontbrekende pakketten worden geïnstalleerd. Ze vraagt "
        "om sudo-rechten om pakketten te installeren, de kernelmodule te laden of te configureren, of "
        "toegang tot het apparaat te verlenen."
    ),
    "After setup completes, select Activate again.": "Klik na de installatie opnieuw op Activeren.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Voer na de installatie op de host het installatieprogramma van Frame Forge opnieuw uit in "
        "Docker-modus om de container met de virtuele camera opnieuw aan te maken. Klik daarna op Activeren."
    ),
    "Copy command": "Opdracht kopiëren",
    "Close": "Sluiten",
    "Deactivate": "Deactiveren",
    "Starting preview…": "Voorbeeld wordt gestart…",
    "Save": "Opslaan",
    "Save As…": "Opslaan als…",
    "Delete": "Verwijderen",
    "Input source": "Videobron",
    "Live Camera": "Livecamera",
    "Sample Loop": "Voorbeeldclip herhalen",
    "Choose clips…": "Clips kiezen…",
    "Record {seconds}s Sample": "Voorbeeldclip van {seconds} s opnemen",
    "Preview": "Voorbeeld",
    "Effect Preview": "Effectvoorbeeld",
    "Split Before / After": "Voor en na naast elkaar",
    "Raw Source": "Origineel beeld",
    "Mirror local preview": "Lokaal voorbeeld spiegelen",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "Spiegelt alleen het voorbeeld. Bijsnijden gebruikt de coördinaten van het bronbeeld."
    ),
    "Hold: Before": "Ingedrukt houden voor origineel",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "Houd ingedrukt om het originele beeld (voor) met het bewerkte beeld (na) te vergelijken"
    ),
    "Edit Crop": "Uitsnede bewerken",
    "Reset Crop": "Uitsnede herstellen",
    "Models && Setup": "Modellen && installatie",
    "Enable pre-crop": "Bijsnijden vóór de effecten",
    "Lock 16:9 aspect ratio": "Beeldverhouding vastzetten op 16:9",
    "Crop rectangle": "Kader voor uitsnede",
    "Eye Contact": "Oogcontact",
    "Allow natural lookaway": "Natuurlijk wegkijken toestaan",
    "Eye Contact strength": "Sterkte van blikcorrectie",
    "Only while I am speaking (Mic Gate)": "Alleen als ik praat (microfoondetectie)",
    "Refresh PipeWire microphones": "PipeWire-microfoons vernieuwen",
    "Mic Gate device": "Microfoon voor spraakdetectie",
    "Mic: —": "Mic.: —",
    "Microphone": "Microfoon",
    "Mic threshold (dB)": "Microfoondrempel (dB)",
    "Speaking hold": "Aanhoudtijd na spraak",
    "Alpha ramp": "Overgangsduur",
    "Background": "Achtergrond",
    "Background Effect (Blur / Studio Dim)": "Achtergrondeffect (vervaging / studioverduistering)",
    "Background mode": "Achtergrondmodus",
    "Blur strength": "Sterkte van vervaging",
    "Studio Dim darkness": "Sterkte van studioverduistering",
    "Fault simulation (Kaputt)": "Storingssimulatie (Kaputt)",
    "Fault mode": "Type storing",
    "Fault intensity": "Sterkte van storing",
    "Effects": "Effecten",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "NVIDIA AI-videobelichting (RTX VideoFX)",
    "Enable AI Video Relighting": "AI-videobelichting inschakelen",
    "Environment HDRI": "HDRI-omgeving",
    "Relight mix": "Sterkte van herbelichting",
    "Light angle (pan)": "Horizontale lichthoek",
    "Subject brightness": "Helderheid van het onderwerp",
    "Image Tune (Backlight, Color && Sharpness)": "Beeldcorrectie (tegenlicht, kleur && scherpte)",
    "Enable Image Tune": "Beeldcorrectie inschakelen",
    "Shadow / Backlight lift": "Schaduwen en tegenlicht corrigeren",
    "Color temp (Cool↔Warm)": "Kleurtemperatuur (koel ↔ warm)",
    "Post-crop sharpen": "Verscherpen na bijsnijden",
    "Restore AI Relighting && Image Tune Defaults": "Standaardwaarden voor AI-belichting && beeldcorrectie herstellen",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Schakelt AI-belichting en beeldcorrectie uit in het huidige profiel.\nAI-belichting: Daglicht "
        "(kas), 65% sterkte, 0° hoek, 100% helderheid van het onderwerp.\nBeeldcorrectie: 0% opheldering "
        "van schaduwen, kleurtemperatuur 0 en 0% verscherping.\nCamerabediening, andere effecten, "
        "uitsnede en audio-instellingen blijven behouden."
    ),
    "Lighting && Color": "Belichting && kleur",
    "Refresh physical V4L2 webcams": "Fysieke V4L2-webcams vernieuwen",
    "Camera device": "Camera",
    "USB Auto-Reconnect Watchdog": "USB-camera automatisch opnieuw verbinden",
    "Apply 30 FPS Profile": "30-FPS-profiel toepassen",
    "Camera (V4L2)": "Camera (V4L2)",
    "Manual (1)": "Handmatig (1)",
    "Aperture Priority (3)": "Diafragmavoorkeuze (3)",
    "Switch EasyEffects presets": "EasyEffects-profielen wisselen",
    "Output preset": "Uitvoerprofiel",
    "Input preset": "Invoerprofiel",
    "Host EasyEffects not reachable inside container.": (
        "EasyEffects op de host is niet bereikbaar vanuit de container."
    ),
    "Switch default audio devices": "Standaard audioapparaten wisselen",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "Wijzigt de PipeWire-uitvoer voor het hele systeem. Voorbeeldclips hebben geen geluid."
    ),
    "System default speaker / headset (PipeWire)": "Standaardluidspreker / hoofdtelefoon (PipeWire)",
    "Input device": "Invoerapparaat",
    "Refresh audio choices": "Audioapparaten vernieuwen",
    "Apply audio hooks now": "Audio-instellingen nu toepassen",
    "Audio && Device Hooks": "Audio && apparaten",
    "System Default Microphone": "Systeemmicrofoon",
    " (default)": " (standaard)",
    "Auto-detect USB webcam": "USB-webcam automatisch detecteren",
    "Choose sample clips": "Voorbeeldclips kiezen",
    "Play selected clips in the order shown": "Geselecteerde clips in de getoonde volgorde afspelen",
    "Select all": "Alles selecteren",
    "Sample folder is empty. Record a sample first.": "De map met voorbeeldclips is leeg. Neem eerst een clip op.",
    "Save Preset As": "Profiel opslaan als",
    "Preset name": "Profielnaam",
    "Saved: {path}": "Opgeslagen: {path}",
    "Recording failed: {error}": "Opname mislukt: {error}",
    "Recording… {percent}%": "Opname bezig… {percent}%",
    "NVIDIA AI Video Relighting": "NVIDIA AI-videobelichting",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet of CPU-achtergrondmodel",
    "VideoFX relighting": "VideoFX-herbelichting",
    "Requires {requirement}. Open Models & Setup.": "Vereist {requirement}. Open ‘Modellen & installatie’.",
    "{title} · see Models && Setup": "{title} · zie Modellen && installatie",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "Geen fysieke camera gevonden. Sluit een USB-camera aan of kies Voorbeeldclip herhalen."
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "Blik {eye} · Vervaging {blur} · Herbelichting {relight} · Virtuele camera {vcam}"
    ),
    "ready": "gereed",
    "off": "uit",
    "ACTIVE": "ACTIEF",
    "inactive": "inactief",
    "SPEAKING": "SPRAAK",
    "quiet": "stil",
    "Waiting for video…": "Wachten op video…",
    "BEFORE": "VOOR",
    "AFTER": "NA",
    "BEFORE (RAW)": "VOOR (ORIGINEEL)",
    "Cancel setup": "Installatie annuleren",
    "Stop waiting": "Stoppen met wachten",
    "Setup script missing from this installation.": "Het installatiescript ontbreekt in deze installatie.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Direct beschikbaar zonder downloads: cameravoorbeeld, vooraf bijsnijden, beeldcorrectie & "
        "storingssimulatie."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Standaardpakket / CPU (geen NVIDIA-GPU of sleutel nodig)",
    "NVIDIA RTX Studio Pack": "NVIDIA RTX Studio-pakket",
    "NVIDIA RTX Studio Pack ({gpu})": "NVIDIA RTX Studio-pakket ({gpu})",
    "Status:": "Status:",
    "Effects:": "Effecten:",
    "Requires:": "Vereisten:",
    "Background Blur & Studio Dim on CPU": "Achtergrondvervaging & studioverduistering op de CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": (
        "Oogcontact, snelle achtergrondeffecten op de GPU & AI-videobelichting"
    ),
    "Docker + free NGC Catalog key": "Docker + gratis sleutel voor NGC Catalog",
    "NGC API key:": "NGC API-sleutel:",
    "Leave blank to use saved key": "Laat leeg om de opgeslagen sleutel te gebruiken",
    "Download CPU Background Model": "CPU-achtergrondmodel downloaden",
    "Verify CPU Background Model": "CPU-achtergrondmodel controleren",
    "Download / Verify NVIDIA Studio Pack": "NVIDIA Studio-pakket downloaden / controleren",
    "Restart Frame Forge now": "Frame Forge nu herstarten",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "Geen ondersteunde NVIDIA RTX-GPU gevonden. Gebruik het standaardpakket / CPU hierboven voor "
        "achtergrondeffecten."
    ),
    "Installed (GPU preferred)": "Geïnstalleerd (GPU heeft voorrang)",
    "Installed · verify model": "Geïnstalleerd · model controleren",
    "Not installed · ~6 MB download": "Niet geïnstalleerd · download van ca. 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "Gereed · oogcontact, GPU-achtergrondeffecten & AI-belichting actief"
    ),
    "Run GPU setup from the host launcher": "Start de GPU-installatie via het startprogramma op de host",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "Oogcontact: {eye} · GPU-achtergrond: {background} · AI-belichting: {relighting}"
    ),
    "missing": "ontbreekt",
    "Not installed": "Niet geïnstalleerd",
    "Show setup log": "Installatielogboek tonen",
    "Hide setup log": "Installatielogboek verbergen",
    "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right away.": (
        "Het CPU-achtergrondmodel is klaar. Je kunt achtergrondvervaging of studioverduistering meteen "
        "inschakelen op het tabblad Effecten."
    ),
    "CPU background model verified but could not be loaded.": (
        "Het CPU-achtergrondmodel is gecontroleerd, maar kon niet worden geladen."
    ),
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "NVIDIA Studio-modellen gecontroleerd. Herstart Frame Forge om de effecten in te schakelen."
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "De NVIDIA Studio-modellen zijn gecontroleerd. Wil je Frame Forge nu herstarten om oogcontact, "
        "GPU-achtergrondeffecten en AI-belichting in te schakelen?"
    ),
    "Ready on CPU": "Gereed op CPU",
    "Checking the CPU background model…": "CPU-achtergrondmodel wordt gecontroleerd…",
    "Downloading the CPU background model…": "CPU-achtergrondmodel wordt gedownload…",
    "Verifying and saving the CPU background model…": "CPU-achtergrondmodel wordt gecontroleerd en opgeslagen…",
    "Could not save NGC key: {error}": "NGC-sleutel kon niet worden opgeslagen: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "NVIDIA-bestanden worden gecontroleerd. Het downloaden en bouwen van modellen kan enkele minuten duren."
    ),
    "Stopping setup…": "Installatie wordt gestopt…",
    "Could not start setup: ": "Installatie kon niet worden gestart: ",
    "Files verified.": "Bestanden gecontroleerd.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "CPU-achtergrondmodel gecontroleerd. Frame Forge gebruikt de GPU voor het achtergrondeffect."
    ),
    "Setup canceled. You can try again.": "Installatie geannuleerd. Je kunt het opnieuw proberen.",
    "Stopped waiting. Setup may still be running on the host.": (
        "Wachten gestopt. De installatie kan nog actief zijn op de host."
    ),
    "Setup failed (exit {code}). See the setup log for details.": (
        "Installatie mislukt (afsluitcode {code}). Bekijk het installatielogboek voor details."
    ),
    "Bokeh Blur": "Bokeh-vervaging",
    "Studio Dim (Dark + Blur)": "Donkere studio (verduistering + vervaging)",
    "Warm Studio (Wooden)": "Warme studio (hout)",
    "Daylight (Glasshouse)": "Daglicht (kas)",
    "Soft Lounge (Indoor)": "Zacht licht (lounge)",
    "Outdoor Golden Sky": "Gouden lucht (buiten)",
    "Warm Night Street": "Warm licht (straat bij nacht)",
    "Add Poly Haven HDRI": "Poly Haven-HDRI toevoegen",
    "Asset ID or polyhaven.com/a/… link": "Asset-ID of polyhaven.com/a/…-link",
    "Fetch HDRI…": "HDRI ophalen…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "CC0-HDRI’s aangeboden door <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "Poly Haven-HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Voer eerst een Poly Haven-HDRI-ID (bijvoorbeeld studio_small_09) of een link in."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Deze HDRI is al lokaal geïnstalleerd en geselecteerd: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "HDRI \"{name}\" ({resolution}) downloaden van Poly Haven (CC0)?\n\nDownloadgrootte: {mib} MiB ({bytes} bytes)"
    ),
    "Could not download Poly Haven HDRI:\n{error}": "Kon Poly Haven-HDRI niet downloaden:\n{error}",
}
