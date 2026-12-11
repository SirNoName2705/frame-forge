"""French translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Langue (après redémarrage)",
    "Settings": "Paramètres",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": "Envoyer la comparaison avant/après (vue côte à côte et maintien de l’original) à la caméra virtuelle",
    "Appearance && Language": "Apparence && langue",
    "Language": "Langue",
    "Restart required": "Redémarrage nécessaire",
    "Restart now": "Redémarrer maintenant",
    "Restart later": "Redémarrer plus tard",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "Langue enregistrée. Redémarrer Frame Forge maintenant pour appliquer la nouvelle langue de "
        "l’interface ?"
    ),
    "Color scheme": "Thème de couleurs",
    "System default": "Par défaut du système",
    "Light": "Clair",
    "Dark": "Sombre",
    "Window && Storage": "Fenêtre && stockage",
    "Window size is saved automatically when closing Frame Forge.": "La taille de la fenêtre est enregistrée automatiquement à la fermeture de Frame Forge.",
    "Reset window size to default (1360 × 860)": "Rétablir la taille par défaut de la fenêtre (1360 × 860)",
    "Config file: {path}": "Fichier de configuration : {path}",
    "Sample recording duration": "Durée d’enregistrement du clip",
    "freeze_glitch": "Image figée",
    "heavy_pixelation": "Forte pixellisation",
    "artifact_storm": "Artefacts d’image",
    "Activate": "Activer",
    "Set up virtual camera": "Configurer la caméra virtuelle",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge n’a pas pu ouvrir {device} en écriture. Exécutez cette commande dans un terminal sur "
        "l’hôte Linux :"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "L’installation demande confirmation avant d’installer les paquets manquants. Elle utilise sudo pour "
        "installer les paquets, charger ou configurer le module noyau, ou autoriser l’accès au périphérique."
    ),
    "After setup completes, select Activate again.": "Une fois la configuration terminée, cliquez de nouveau sur Activer.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Après la configuration sur l’hôte, relancez l’installateur de Frame Forge en mode Docker pour "
        "recréer le conteneur avec la caméra virtuelle, puis cliquez sur Activer."
    ),
    "Copy command": "Copier la commande",
    "Close": "Fermer",
    "Deactivate": "Désactiver",
    "Starting preview…": "Démarrage de l’aperçu…",
    "Save": "Enregistrer",
    "Save As…": "Enregistrer sous…",
    "Delete": "Supprimer",
    "Input source": "Source vidéo",
    "Live Camera": "Caméra en direct",
    "Sample Loop": "Clips en boucle",
    "Choose clips…": "Choisir des clips…",
    "Record {seconds}s Sample": "Enregistrer un clip de {seconds} s",
    "Preview": "Aperçu",
    "Effect Preview": "Aperçu des effets",
    "Split Before / After": "Avant/après côte à côte",
    "Raw Source": "Image d’origine",
    "Mirror local preview": "Inverser l’aperçu local",
    "Mirror the preview only. Crop editing uses source coordinates.": "Inverse uniquement l’aperçu. Le recadrage utilise les coordonnées de l’image d’origine.",
    "Hold: Before": "Maintenir pour voir l’original",
    "Press and hold to compare raw (Before) vs processed (After)": "Maintenez le bouton enfoncé pour comparer l’image brute à l’image traitée.",
    "Edit Crop": "Modifier le recadrage",
    "Reset Crop": "Réinitialiser le recadrage",
    "Models && Setup": "Modèles && configuration",
    "Enable pre-crop": "Recadrer avant les effets",
    "Lock 16:9 aspect ratio": "Verrouiller le format 16:9",
    "Crop rectangle": "Zone de recadrage",
    "Eye Contact": "Contact visuel",
    "Allow natural lookaway": "Autoriser les écarts naturels du regard",
    "Eye Contact strength": "Intensité de la correction du regard",
    "Only while I am speaking (Mic Gate)": "Seulement quand je parle (détection par le micro)",
    "Refresh PipeWire microphones": "Actualiser les micros PipeWire",
    "Mic Gate device": "Micro de détection de la voix",
    "Mic: —": "Micro : —",
    "Microphone": "Microphone",
    "Mic threshold (dB)": "Seuil du micro (dB)",
    "Speaking hold": "Maintien après la parole",
    "Alpha ramp": "Durée de transition",
    "Background": "Arrière-plan",
    "Background Effect (Blur / Studio Dim)": "Effet d’arrière-plan (flou / assombrissement studio)",
    "Background mode": "Mode d’arrière-plan",
    "Blur strength": "Intensité du flou",
    "Studio Dim darkness": "Intensité de l’assombrissement studio",
    "Fault simulation (Kaputt)": "Simulation de défauts (Kaputt)",
    "Fault mode": "Type de défaut",
    "Fault intensity": "Intensité du défaut",
    "Effects": "Effets",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "Rééclairage vidéo par IA NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "Activer le rééclairage vidéo par IA",
    "Environment HDRI": "Environnement HDRI",
    "Relight mix": "Dosage du rééclairage",
    "Light angle (pan)": "Orientation de la lumière",
    "Subject brightness": "Luminosité du sujet",
    "Image Tune (Backlight, Color && Sharpness)": "Réglage de l’image (contre-jour, couleur && netteté)",
    "Enable Image Tune": "Activer le réglage de l’image",
    "Shadow / Backlight lift": "Éclaircir les ombres et le contre-jour",
    "Color temp (Cool↔Warm)": "Température de couleur (froid ↔ chaud)",
    "Post-crop sharpen": "Accentuer la netteté après recadrage",
    "Restore AI Relighting && Image Tune Defaults": "Rétablir les réglages par défaut du rééclairage par IA && de l’image",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Désactive le rééclairage par IA et les réglages de l’image dans le profil actuel.\nRééclairage "
        "par IA : Lumière du jour (serre), dosage à 65 %, angle de 0°, luminosité du sujet à 100 "
        "%.\nRéglages de l’image : ombres à 0 %, température de couleur à 0, netteté à 0 %.\nLes réglages "
        "de la caméra, les autres effets, le recadrage et les paramètres audio sont conservés."
    ),
    "Lighting && Color": "Éclairage && couleur",
    "Refresh physical V4L2 webcams": "Actualiser les webcams V4L2",
    "Camera device": "Caméra",
    "USB Auto-Reconnect Watchdog": "Reconnecter automatiquement la caméra USB",
    "Apply 30 FPS Profile": "Appliquer le profil 30 i/s",
    "Camera (V4L2)": "Caméra (V4L2)",
    "Manual (1)": "Manuel (1)",
    "Aperture Priority (3)": "Priorité à l’ouverture (3)",
    "Switch EasyEffects presets": "Changer les profils EasyEffects",
    "Output preset": "Profil de sortie",
    "Input preset": "Profil d’entrée",
    "Host EasyEffects not reachable inside container.": "EasyEffects sur l’hôte est inaccessible depuis le conteneur.",
    "Switch default audio devices": "Changer les périphériques audio par défaut",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": "Modifie la sortie PipeWire de tout le système. Les clips en boucle sont muets.",
    "System default speaker / headset (PipeWire)": "Haut-parleur / casque par défaut (PipeWire)",
    "Input device": "Périphérique d’entrée",
    "Refresh audio choices": "Actualiser les périphériques audio",
    "Apply audio hooks now": "Appliquer les réglages audio maintenant",
    "Audio && Device Hooks": "Audio && périphériques",
    "System Default Microphone": "Microphone par défaut du système",
    " (default)": " (par défaut)",
    "Auto-detect USB webcam": "Détecter automatiquement la webcam USB",
    "Choose sample clips": "Choisir des clips de démonstration",
    "Play selected clips in the order shown": "Lire les clips sélectionnés dans l’ordre affiché",
    "Select all": "Tout sélectionner",
    "Sample folder is empty. Record a sample first.": "Le dossier des clips est vide. Enregistrez d’abord un clip.",
    "Save Preset As": "Enregistrer le profil sous",
    "Preset name": "Nom du profil",
    "Saved: {path}": "Enregistré : {path}",
    "Recording failed: {error}": "Échec de l’enregistrement : {error}",
    "Recording… {percent}%": "Enregistrement… {percent} %",
    "NVIDIA AI Video Relighting": "Rééclairage vidéo par IA NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet ou modèle d’arrière-plan sur CPU",
    "VideoFX relighting": "Rééclairage VideoFX",
    "Requires {requirement}. Open Models & Setup.": "Nécessite {requirement}. Ouvrez « Modèles & configuration ».",
    "{title} · see Models && Setup": "{title} · voir Modèles && configuration",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": "Aucune caméra physique détectée. Branchez une caméra USB ou sélectionnez Clips en boucle.",
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": "Regard {eye} · Flou {blur} · Rééclairage {relight} · Caméra virtuelle {vcam}",
    "ready": "prêt",
    "off": "désactivé",
    "ACTIVE": "ACTIVE",
    "inactive": "inactive",
    "SPEAKING": "PAROLE",
    "quiet": "silence",
    "Waiting for video…": "En attente de la vidéo…",
    "BEFORE": "AVANT",
    "AFTER": "APRÈS",
    "BEFORE (RAW)": "AVANT (IMAGE BRUTE)",
    "Cancel setup": "Annuler la configuration",
    "Stop waiting": "Arrêter d’attendre",
    "Setup script missing from this installation.": "Le script de configuration est absent de cette installation.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Intégrés sans téléchargement : aperçu de la caméra, recadrage préalable, réglage de l’image & "
        "simulation de défauts."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Pack standard / CPU (sans GPU NVIDIA ni clé)",
    "NVIDIA RTX Studio Pack": "Pack Studio NVIDIA RTX",
    "NVIDIA RTX Studio Pack ({gpu})": "Pack Studio NVIDIA RTX ({gpu})",
    "Status:": "État :",
    "Effects:": "Effets :",
    "Requires:": "Prérequis :",
    "Background Blur & Studio Dim on CPU": "Flou d’arrière-plan & assombrissement studio sur CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": "Contact visuel, effets d’arrière-plan rapides sur GPU & rééclairage vidéo par IA",
    "Docker + free NGC Catalog key": "Docker + clé gratuite du NGC Catalog",
    "NGC API key:": "Clé API NGC :",
    "Leave blank to use saved key": "Laisser vide pour utiliser la clé enregistrée",
    "Download CPU Background Model": "Télécharger le modèle d’arrière-plan sur CPU",
    "Verify CPU Background Model": "Vérifier le modèle d’arrière-plan sur CPU",
    "Download / Verify NVIDIA Studio Pack": "Télécharger / vérifier le pack Studio NVIDIA",
    "Restart Frame Forge now": "Redémarrer Frame Forge maintenant",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "Aucun GPU NVIDIA RTX compatible détecté. Utilisez le pack standard / CPU ci-dessus pour les effets "
        "d’arrière-plan."
    ),
    "Installed (GPU preferred)": "Installé (GPU prioritaire)",
    "Installed · verify model": "Installé · vérifier le modèle",
    "Not installed · ~6 MB download": "Non installé · téléchargement d’environ 6 Mo",
    "Ready · Eye Contact, GPU Background & AI Relighting active": "Prêt · contact visuel, effets d’arrière-plan sur GPU & rééclairage par IA actifs",
    "Run GPU setup from the host launcher": "Lancer la configuration GPU depuis le lanceur de l’hôte",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": "Contact visuel : {eye} · Arrière-plan sur GPU : {background} · Rééclairage par IA : {relighting}",
    "missing": "manquant",
    "Not installed": "Non installé",
    "Show setup log": "Afficher le journal de configuration",
    "Hide setup log": "Masquer le journal de configuration",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "Le modèle d’arrière-plan sur CPU est prêt. Vous pouvez activer le flou ou l’assombrissement studio "
        "dans l’onglet Effets."
    ),
    "CPU background model verified but could not be loaded.": "Le modèle d’arrière-plan sur CPU a été vérifié, mais son chargement a échoué.",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": "Les modèles Studio NVIDIA ont été vérifiés. Redémarrez Frame Forge pour activer les effets.",
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "Les modèles Studio NVIDIA ont été vérifiés. Redémarrer Frame Forge maintenant pour activer le "
        "contact visuel, les effets d’arrière-plan sur GPU et le rééclairage par IA ?"
    ),
    "Ready on CPU": "Prêt sur CPU",
    "Checking the CPU background model…": "Vérification du modèle d’arrière-plan sur CPU…",
    "Downloading the CPU background model…": "Téléchargement du modèle d’arrière-plan sur CPU…",
    "Verifying and saving the CPU background model…": "Vérification et enregistrement du modèle d’arrière-plan sur CPU…",
    "Could not save NGC key: {error}": "Impossible d’enregistrer la clé NGC : {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "Vérification des fichiers NVIDIA. Le téléchargement et la construction des modèles peuvent prendre "
        "plusieurs minutes."
    ),
    "Stopping setup…": "Arrêt de la configuration…",
    "Could not start setup: ": "Impossible de lancer la configuration : ",
    "Files verified.": "Fichiers vérifiés.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": "Modèle d’arrière-plan sur CPU vérifié. Frame Forge utilise votre GPU pour l’effet d’arrière-plan.",
    "Setup canceled. You can try again.": "Configuration annulée. Vous pouvez réessayer.",
    "Stopped waiting. Setup may still be running on the host.": "Attente interrompue. La configuration peut se poursuivre sur l’hôte.",
    "Setup failed (exit {code}). See the setup log for details.": "Échec de la configuration (code de sortie {code}). Consultez le journal pour plus de détails.",
    "Bokeh Blur": "Flou bokeh",
    "Studio Dim (Dark + Blur)": "Studio assombri (+ flou)",
    "Warm Studio (Wooden)": "Studio chaleureux (bois)",
    "Daylight (Glasshouse)": "Lumière du jour (serre)",
    "Soft Lounge (Indoor)": "Éclairage doux (salon)",
    "Outdoor Golden Sky": "Ciel doré en extérieur",
    "Warm Night Street": "Rue de nuit (lumière chaude)",
    "Add Poly Haven HDRI": "Ajouter un HDRI Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "ID de l’asset ou lien polyhaven.com/a/…",
    "Fetch HDRI…": "Récupérer le HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "HDRI CC0 fournis par <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "HDRI Poly Haven",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Saisissez d’abord un identifiant HDRI Poly Haven (par exemple studio_small_09) ou un lien."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Ce HDRI est déjà installé localement et a été sélectionné : {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Télécharger le HDRI « {name} » ({resolution}) depuis Poly Haven (CC0) ?\n\nTaille du téléchargement : {mib} MiB ({bytes} octets)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Impossible de télécharger le HDRI Poly Haven :\n{error}"
    ),
}
