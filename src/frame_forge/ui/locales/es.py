"""Spanish translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Idioma (tras reiniciar)",
    "Settings": "Ajustes",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": "Enviar la comparación antes/después (vista dividida y botón de original) a la cámara virtual",
    "Appearance && Language": "Apariencia && idioma",
    "Language": "Idioma",
    "Restart required": "Es necesario reiniciar",
    "Restart now": "Reiniciar ahora",
    "Restart later": "Reiniciar más tarde",
    "Language saved. Restart Frame Forge now to apply the new interface language?": "Se ha guardado el idioma. ¿Reiniciar Frame Forge ahora para cambiar el idioma de la interfaz?",
    "Color scheme": "Tema de color",
    "System default": "Predeterminado del sistema",
    "Light": "Claro",
    "Dark": "Oscuro",
    "Window && Storage": "Ventana && almacenamiento",
    "Window size is saved automatically when closing Frame Forge.": "El tamaño de la ventana se guarda automáticamente al cerrar Frame Forge.",
    "Reset window size to default (1360 × 860)": "Restablecer el tamaño de ventana predeterminado (1360 × 860)",
    "Config file: {path}": "Archivo de configuración: {path}",
    "Sample recording duration": "Duración de la grabación del clip",
    "freeze_glitch": "Imagen congelada",
    "heavy_pixelation": "Pixelado intenso",
    "artifact_storm": "Artefactos de imagen",
    "Activate": "Activar",
    "Set up virtual camera": "Configurar la cámara virtual",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge no ha podido abrir {device} para escritura. Ejecuta este comando en una terminal del "
        "anfitrión Linux:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "El asistente pide confirmación antes de instalar los paquetes que falten. Solicita sudo para "
        "instalar paquetes, cargar o configurar el módulo del núcleo o conceder acceso al dispositivo."
    ),
    "After setup completes, select Activate again.": "Cuando termine la configuración, vuelve a pulsar Activar.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Tras configurar el anfitrión, ejecuta de nuevo el instalador de Frame Forge en modo Docker para "
        "volver a crear el contenedor con la cámara virtual. Después, pulsa Activar."
    ),
    "Copy command": "Copiar comando",
    "Close": "Cerrar",
    "Deactivate": "Desactivar",
    "Starting preview…": "Iniciando la vista previa…",
    "Save": "Guardar",
    "Save As…": "Guardar como…",
    "Delete": "Eliminar",
    "Input source": "Fuente de vídeo",
    "Live Camera": "Cámara en directo",
    "Sample Loop": "Clips en bucle",
    "Choose clips…": "Elegir clips…",
    "Record {seconds}s Sample": "Grabar un clip de {seconds} s",
    "Preview": "Vista previa",
    "Effect Preview": "Vista previa de efectos",
    "Split Before / After": "Antes/después en pantalla dividida",
    "Raw Source": "Imagen original",
    "Mirror local preview": "Reflejar la vista previa local",
    "Mirror the preview only. Crop editing uses source coordinates.": "Solo refleja la vista previa. El recorte usa las coordenadas de la imagen original.",
    "Hold: Before": "Mantén pulsado para ver el original",
    "Press and hold to compare raw (Before) vs processed (After)": "Mantén pulsado para comparar la imagen original con la procesada.",
    "Edit Crop": "Editar recorte",
    "Reset Crop": "Restablecer recorte",
    "Models && Setup": "Modelos && configuración",
    "Enable pre-crop": "Recortar antes de aplicar efectos",
    "Lock 16:9 aspect ratio": "Bloquear la relación de aspecto 16:9",
    "Crop rectangle": "Área de recorte",
    "Eye Contact": "Contacto visual",
    "Allow natural lookaway": "Permitir desviar la mirada de forma natural",
    "Eye Contact strength": "Intensidad de la corrección de la mirada",
    "Only while I am speaking (Mic Gate)": "Solo mientras hablo (detección por micrófono)",
    "Refresh PipeWire microphones": "Actualizar micrófonos de PipeWire",
    "Mic Gate device": "Micrófono para detectar la voz",
    "Mic: —": "Micrófono: —",
    "Microphone": "Micrófono",
    "Mic threshold (dB)": "Umbral del micrófono (dB)",
    "Speaking hold": "Tiempo de espera al dejar de hablar",
    "Alpha ramp": "Duración de la transición",
    "Background": "Fondo",
    "Background Effect (Blur / Studio Dim)": "Efecto de fondo (desenfoque / oscurecimiento de estudio)",
    "Background mode": "Modo de fondo",
    "Blur strength": "Intensidad del desenfoque",
    "Studio Dim darkness": "Intensidad del oscurecimiento de estudio",
    "Fault simulation (Kaputt)": "Simulación de fallos (Kaputt)",
    "Fault mode": "Tipo de fallo",
    "Fault intensity": "Intensidad del fallo",
    "Effects": "Efectos",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "Reiluminación de vídeo con IA de NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "Activar reiluminación de vídeo con IA",
    "Environment HDRI": "Entorno HDRI",
    "Relight mix": "Mezcla de reiluminación",
    "Light angle (pan)": "Ángulo horizontal de la luz",
    "Subject brightness": "Brillo del sujeto",
    "Image Tune (Backlight, Color && Sharpness)": "Ajuste de imagen (contraluz, color && nitidez)",
    "Enable Image Tune": "Activar ajustes de imagen",
    "Shadow / Backlight lift": "Aclarar sombras y contraluces",
    "Color temp (Cool↔Warm)": "Temperatura de color (fría ↔ cálida)",
    "Post-crop sharpen": "Aumentar nitidez tras el recorte",
    "Restore AI Relighting && Image Tune Defaults": "Restablecer los ajustes de reiluminación con IA && de imagen",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Desactiva la reiluminación con IA y los ajustes de imagen en el perfil actual.\nReiluminación "
        "con IA: Luz diurna (invernadero), mezcla al 65 %, ángulo de 0°, brillo del sujeto al 100 "
        "%.\nAjustes de imagen: sombras al 0 %, temperatura de color a 0 y nitidez al 0 %.\nSe conservan "
        "los controles de cámara, los demás efectos, el recorte y los ajustes de audio."
    ),
    "Lighting && Color": "Iluminación && color",
    "Refresh physical V4L2 webcams": "Actualizar cámaras web V4L2",
    "Camera device": "Cámara",
    "USB Auto-Reconnect Watchdog": "Reconectar automáticamente la cámara USB",
    "Apply 30 FPS Profile": "Aplicar perfil de 30 FPS",
    "Camera (V4L2)": "Cámara (V4L2)",
    "Manual (1)": "Manual (1)",
    "Aperture Priority (3)": "Prioridad de apertura (3)",
    "Switch EasyEffects presets": "Cambiar perfiles de EasyEffects",
    "Output preset": "Perfil de salida",
    "Input preset": "Perfil de entrada",
    "Host EasyEffects not reachable inside container.": "No se puede acceder a EasyEffects del anfitrión desde el contenedor.",
    "Switch default audio devices": "Cambiar dispositivos de audio predeterminados",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": "Cambia la salida de PipeWire de todo el sistema. Los clips en bucle no tienen audio.",
    "System default speaker / headset (PipeWire)": "Altavoz / auriculares predeterminados (PipeWire)",
    "Input device": "Dispositivo de entrada",
    "Refresh audio choices": "Actualizar dispositivos de audio",
    "Apply audio hooks now": "Aplicar los ajustes de audio ahora",
    "Audio && Device Hooks": "Audio && dispositivos",
    "System Default Microphone": "Micrófono predeterminado del sistema",
    " (default)": " (predeterminado)",
    "Auto-detect USB webcam": "Detectar automáticamente la cámara web USB",
    "Choose sample clips": "Elegir clips de muestra",
    "Play selected clips in the order shown": "Reproducir los clips seleccionados en el orden indicado",
    "Select all": "Seleccionar todo",
    "Sample folder is empty. Record a sample first.": "La carpeta de clips está vacía. Graba primero un clip.",
    "Save Preset As": "Guardar perfil como",
    "Preset name": "Nombre del perfil",
    "Saved: {path}": "Guardado: {path}",
    "Recording failed: {error}": "No se ha podido grabar: {error}",
    "Recording… {percent}%": "Grabando… {percent} %",
    "NVIDIA AI Video Relighting": "Reiluminación de vídeo con IA de NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet o modelo de fondo para CPU",
    "VideoFX relighting": "Reiluminación con VideoFX",
    "Requires {requirement}. Open Models & Setup.": "Requiere {requirement}. Abre «Modelos & configuración».",
    "{title} · see Models && Setup": "{title} · ver Modelos && configuración",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": "No se ha detectado ninguna cámara física. Conecta una cámara USB o selecciona Clips en bucle.",
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": "Mirada {eye} · Desenfoque {blur} · Reiluminación {relight} · Cámara virtual {vcam}",
    "ready": "listo",
    "off": "desactivado",
    "ACTIVE": "ACTIVA",
    "inactive": "inactiva",
    "SPEAKING": "HABLANDO",
    "quiet": "silencio",
    "Waiting for video…": "Esperando vídeo…",
    "BEFORE": "ANTES",
    "AFTER": "DESPUÉS",
    "BEFORE (RAW)": "ANTES (ORIGINAL)",
    "Cancel setup": "Cancelar configuración",
    "Stop waiting": "Dejar de esperar",
    "Setup script missing from this installation.": "Falta el script de configuración en esta instalación.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Incluido sin descargas: vista previa de la cámara, recorte previo, ajustes de imagen & simulación "
        "de fallos."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Paquete estándar / CPU (sin GPU NVIDIA ni clave)",
    "NVIDIA RTX Studio Pack": "Paquete Studio de NVIDIA RTX",
    "NVIDIA RTX Studio Pack ({gpu})": "Paquete Studio de NVIDIA RTX ({gpu})",
    "Status:": "Estado:",
    "Effects:": "Efectos:",
    "Requires:": "Requisitos:",
    "Background Blur & Studio Dim on CPU": "Desenfoque de fondo & oscurecimiento de estudio en la CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": "Contacto visual, efectos de fondo rápidos en GPU & reiluminación de vídeo con IA",
    "Docker + free NGC Catalog key": "Docker + clave gratuita de NGC Catalog",
    "NGC API key:": "Clave API de NGC:",
    "Leave blank to use saved key": "Dejar en blanco para usar la clave guardada",
    "Download CPU Background Model": "Descargar el modelo de fondo para CPU",
    "Verify CPU Background Model": "Verificar el modelo de fondo para CPU",
    "Download / Verify NVIDIA Studio Pack": "Descargar / verificar el paquete Studio de NVIDIA",
    "Restart Frame Forge now": "Reiniciar Frame Forge ahora",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "No se ha detectado ninguna GPU NVIDIA RTX compatible. Usa el paquete estándar / CPU de arriba para "
        "aplicar efectos de fondo."
    ),
    "Installed (GPU preferred)": "Instalado (preferencia por la GPU)",
    "Installed · verify model": "Instalado · verificar modelo",
    "Not installed · ~6 MB download": "Sin instalar · descarga de unos 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": "Listo · contacto visual, efectos de fondo en GPU & reiluminación con IA activos",
    "Run GPU setup from the host launcher": "Configura la GPU desde el lanzador del anfitrión",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": "Contacto visual: {eye} · Fondo en GPU: {background} · Reiluminación con IA: {relighting}",
    "missing": "falta",
    "Not installed": "Sin instalar",
    "Show setup log": "Mostrar registro de configuración",
    "Hide setup log": "Ocultar registro de configuración",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "El modelo de fondo para CPU está listo. Ya puedes activar el desenfoque de fondo o el "
        "oscurecimiento de estudio en la pestaña Efectos."
    ),
    "CPU background model verified but could not be loaded.": "Se ha verificado el modelo de fondo para CPU, pero no se ha podido cargar.",
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": "Se han verificado los modelos Studio de NVIDIA. Reinicia Frame Forge para activar los efectos.",
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "Se han verificado los modelos Studio de NVIDIA. ¿Reiniciar Frame Forge ahora para activar el "
        "contacto visual, los efectos de fondo en GPU y la reiluminación con IA?"
    ),
    "Ready on CPU": "Listo en CPU",
    "Checking the CPU background model…": "Comprobando el modelo de fondo para CPU…",
    "Downloading the CPU background model…": "Descargando el modelo de fondo para CPU…",
    "Verifying and saving the CPU background model…": "Verificando y guardando el modelo de fondo para CPU…",
    "Could not save NGC key: {error}": "No se ha podido guardar la clave de NGC: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "Comprobando los archivos de NVIDIA. Las descargas y la compilación de los modelos pueden tardar "
        "varios minutos."
    ),
    "Stopping setup…": "Deteniendo la configuración…",
    "Could not start setup: ": "No se ha podido iniciar la configuración: ",
    "Files verified.": "Archivos verificados.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": "Se ha verificado el modelo de fondo para CPU. Frame Forge usa tu GPU para el efecto de fondo.",
    "Setup canceled. You can try again.": "Configuración cancelada. Puedes volver a intentarlo.",
    "Stopped waiting. Setup may still be running on the host.": "Se ha dejado de esperar. La configuración puede seguir ejecutándose en el anfitrión.",
    "Setup failed (exit {code}). See the setup log for details.": "Error de configuración (código de salida {code}). Consulta el registro para más detalles.",
    "Bokeh Blur": "Desenfoque bokeh",
    "Studio Dim (Dark + Blur)": "Estudio oscuro (+ desenfoque)",
    "Warm Studio (Wooden)": "Estudio cálido (madera)",
    "Daylight (Glasshouse)": "Luz diurna (invernadero)",
    "Soft Lounge (Indoor)": "Luz suave (salón)",
    "Outdoor Golden Sky": "Cielo dorado al aire libre",
    "Warm Night Street": "Calle nocturna (luz cálida)",
    "Add Poly Haven HDRI": "Añadir HDRI de Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "ID del recurso o enlace polyhaven.com/a/…",
    "Fetch HDRI…": "Obtener HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "HDRI CC0 proporcionados por <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "HDRI de Poly Haven",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Introduce primero un ID de HDRI de Poly Haven (por ejemplo, studio_small_09) o un enlace."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Este HDRI ya está instalado localmente y se ha seleccionado: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "¿Descargar el HDRI «{name}» ({resolution}) desde Poly Haven (CC0)?\n\nTamaño de descarga: {mib} MiB ({bytes} bytes)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "No se pudo descargar el HDRI de Poly Haven:\n{error}"
    ),
}
