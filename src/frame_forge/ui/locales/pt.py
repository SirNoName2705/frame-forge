"""Portuguese translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "Idioma (após reiniciar)",
    "Settings": "Definições",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "Enviar a comparação antes/depois (vista dividida e botão de imagem original) para a câmara virtual"
    ),
    "Appearance && Language": "Aspeto && idioma",
    "Language": "Idioma",
    "Restart required": "É necessário reiniciar",
    "Restart now": "Reiniciar agora",
    "Restart later": "Reiniciar mais tarde",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "Idioma guardado. Reiniciar o Frame Forge agora para aplicar o novo idioma da interface?"
    ),
    "Color scheme": "Esquema de cores",
    "System default": "Predefinição do sistema",
    "Light": "Claro",
    "Dark": "Escuro",
    "Window && Storage": "Janela && armazenamento",
    "Window size is saved automatically when closing Frame Forge.": (
        "O tamanho da janela é guardado automaticamente ao fechar o Frame Forge."
    ),
    "Reset window size to default (1360 × 860)": "Repor o tamanho predefinido da janela (1360 × 860)",
    "Config file: {path}": "Ficheiro de configuração: {path}",
    "Sample recording duration": "Duração da gravação do clipe",
    "freeze_glitch": "Imagem congelada",
    "heavy_pixelation": "Pixelização intensa",
    "artifact_storm": "Artefactos de vídeo",
    "Activate": "Ativar",
    "Set up virtual camera": "Configurar a câmara virtual",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "O Frame Forge não conseguiu abrir {device} para escrita. Execute este comando num terminal do "
        "sistema Linux anfitrião:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "A configuração pede confirmação antes de instalar os pacotes em falta. Utiliza sudo para instalar "
        "pacotes, carregar ou configurar o módulo do kernel e conceder acesso ao dispositivo."
    ),
    "After setup completes, select Activate again.": "Quando a configuração terminar, clique novamente em Ativar.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "Depois de configurar o sistema anfitrião, volte a executar o instalador do Frame Forge em modo "
        "Docker para recriar o contentor com a câmara virtual. Em seguida, clique em Ativar."
    ),
    "Copy command": "Copiar comando",
    "Close": "Fechar",
    "Deactivate": "Desativar",
    "Starting preview…": "A iniciar a pré-visualização…",
    "Save": "Guardar",
    "Save As…": "Guardar como…",
    "Delete": "Eliminar",
    "Input source": "Fonte de vídeo",
    "Live Camera": "Câmara em direto",
    "Sample Loop": "Clipe em repetição",
    "Choose clips…": "Escolher clipes…",
    "Record {seconds}s Sample": "Gravar um clipe de {seconds} s",
    "Preview": "Pré-visualização",
    "Effect Preview": "Pré-visualização dos efeitos",
    "Split Before / After": "Antes/depois lado a lado",
    "Raw Source": "Imagem original",
    "Mirror local preview": "Espelhar a pré-visualização local",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "Espelha apenas a pré-visualização. O recorte usa as coordenadas da imagem original."
    ),
    "Hold: Before": "Manter premido para ver o original",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "Mantenha premido para comparar a imagem original (antes) com a processada (depois)"
    ),
    "Edit Crop": "Editar recorte",
    "Reset Crop": "Repor recorte",
    "Models && Setup": "Modelos && configuração",
    "Enable pre-crop": "Recortar antes de aplicar os efeitos",
    "Lock 16:9 aspect ratio": "Fixar proporção em 16:9",
    "Crop rectangle": "Área de recorte",
    "Eye Contact": "Contacto visual",
    "Allow natural lookaway": "Permitir desvios naturais do olhar",
    "Eye Contact strength": "Intensidade da correção do olhar",
    "Only while I am speaking (Mic Gate)": "Só enquanto falo (deteção pelo microfone)",
    "Refresh PipeWire microphones": "Atualizar microfones PipeWire",
    "Mic Gate device": "Microfone para deteção de voz",
    "Mic: —": "Mic.: —",
    "Microphone": "Microfone",
    "Mic threshold (dB)": "Limiar do microfone (dB)",
    "Speaking hold": "Tempo de manutenção após a fala",
    "Alpha ramp": "Duração da transição",
    "Background": "Fundo",
    "Background Effect (Blur / Studio Dim)": "Efeito de fundo (desfocagem / escurecimento de estúdio)",
    "Background mode": "Modo de fundo",
    "Blur strength": "Intensidade da desfocagem",
    "Studio Dim darkness": "Intensidade do escurecimento de estúdio",
    "Fault simulation (Kaputt)": "Simulação de falhas (Kaputt)",
    "Fault mode": "Tipo de falha",
    "Fault intensity": "Intensidade da falha",
    "Effects": "Efeitos",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "Reiluminação de vídeo com IA da NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "Ativar reiluminação de vídeo com IA",
    "Environment HDRI": "Ambiente HDRI",
    "Relight mix": "Intensidade da reiluminação",
    "Light angle (pan)": "Ângulo horizontal da luz",
    "Subject brightness": "Brilho da pessoa",
    "Image Tune (Backlight, Color && Sharpness)": "Ajuste de imagem (contraluz, cor && nitidez)",
    "Enable Image Tune": "Ativar ajuste de imagem",
    "Shadow / Backlight lift": "Clarear sombras e contraluz",
    "Color temp (Cool↔Warm)": "Temperatura de cor (fria ↔ quente)",
    "Post-crop sharpen": "Aumentar nitidez após o recorte",
    "Restore AI Relighting && Image Tune Defaults": "Repor predefinições de reiluminação com IA && ajuste de imagem",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "Desativa a reiluminação com IA e o ajuste de imagem no perfil atual.\nReiluminação com IA: Luz "
        "do dia (estufa), intensidade de 65%, ângulo de 0°, brilho da pessoa de 100%.\nAjuste de imagem: "
        "clareamento de sombras a 0%, temperatura de cor a 0 e nitidez a 0%.\nMantém os controlos da "
        "câmara, os restantes efeitos, o recorte e as definições de áudio."
    ),
    "Lighting && Color": "Iluminação && cor",
    "Refresh physical V4L2 webcams": "Atualizar câmaras físicas V4L2",
    "Camera device": "Dispositivo de câmara",
    "USB Auto-Reconnect Watchdog": "Voltar a ligar automaticamente a câmara USB",
    "Apply 30 FPS Profile": "Aplicar perfil de 30 FPS",
    "Camera (V4L2)": "Câmara (V4L2)",
    "Manual (1)": "Manual (1)",
    "Aperture Priority (3)": "Prioridade à abertura (3)",
    "Switch EasyEffects presets": "Mudar os perfis do EasyEffects",
    "Output preset": "Perfil de saída",
    "Input preset": "Perfil de entrada",
    "Host EasyEffects not reachable inside container.": (
        "O EasyEffects do sistema anfitrião está inacessível a partir do contentor."
    ),
    "Switch default audio devices": "Mudar os dispositivos de áudio predefinidos",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "Altera a saída PipeWire em todo o sistema. Os clipes em repetição não têm som."
    ),
    "System default speaker / headset (PipeWire)": "Altifalante / auscultadores predefinidos (PipeWire)",
    "Input device": "Dispositivo de entrada",
    "Refresh audio choices": "Atualizar dispositivos de áudio",
    "Apply audio hooks now": "Aplicar definições de áudio agora",
    "Audio && Device Hooks": "Áudio && dispositivos",
    "System Default Microphone": "Microfone predefinido do sistema",
    " (default)": " (predefinido)",
    "Auto-detect USB webcam": "Detetar automaticamente a câmara USB",
    "Choose sample clips": "Escolher clipes de exemplo",
    "Play selected clips in the order shown": "Reproduzir os clipes selecionados pela ordem apresentada",
    "Select all": "Selecionar tudo",
    "Sample folder is empty. Record a sample first.": "A pasta de clipes está vazia. Grave primeiro um clipe.",
    "Save Preset As": "Guardar perfil como",
    "Preset name": "Nome do perfil",
    "Saved: {path}": "Guardado: {path}",
    "Recording failed: {error}": "Falha na gravação: {error}",
    "Recording… {percent}%": "A gravar… {percent}%",
    "NVIDIA AI Video Relighting": "Reiluminação de vídeo com IA da NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet ou modelo de fundo para CPU",
    "VideoFX relighting": "Reiluminação VideoFX",
    "Requires {requirement}. Open Models & Setup.": "Requer {requirement}. Abra «Modelos & configuração».",
    "{title} · see Models && Setup": "{title} · consulte Modelos && configuração",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "Não foi detetada nenhuma câmara física. Ligue uma câmara USB ou selecione Clipe em repetição."
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "Olhar {eye} · Desfocagem {blur} · Reiluminação {relight} · Câmara virtual {vcam}"
    ),
    "ready": "pronto",
    "off": "desativado",
    "ACTIVE": "ATIVA",
    "inactive": "inativa",
    "SPEAKING": "A FALAR",
    "quiet": "silêncio",
    "Waiting for video…": "À espera de vídeo…",
    "BEFORE": "ANTES",
    "AFTER": "DEPOIS",
    "BEFORE (RAW)": "ANTES (ORIGINAL)",
    "Cancel setup": "Cancelar configuração",
    "Stop waiting": "Deixar de aguardar",
    "Setup script missing from this installation.": "O script de configuração não está presente nesta instalação.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "Incluído sem transferências: pré-visualização da câmara, recorte prévio, ajuste de imagem & "
        "simulação de falhas."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "Pacote padrão / CPU (sem GPU NVIDIA nem chave)",
    "NVIDIA RTX Studio Pack": "Pacote Studio NVIDIA RTX",
    "NVIDIA RTX Studio Pack ({gpu})": "Pacote Studio NVIDIA RTX ({gpu})",
    "Status:": "Estado:",
    "Effects:": "Efeitos:",
    "Requires:": "Requisitos:",
    "Background Blur & Studio Dim on CPU": "Desfocagem do fundo & escurecimento de estúdio na CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": (
        "Contacto visual, efeitos de fundo rápidos na GPU & reiluminação de vídeo com IA"
    ),
    "Docker + free NGC Catalog key": "Docker + chave gratuita do NGC Catalog",
    "NGC API key:": "Chave da API do NGC:",
    "Leave blank to use saved key": "Deixe em branco para usar a chave guardada",
    "Download CPU Background Model": "Transferir modelo de fundo para CPU",
    "Verify CPU Background Model": "Verificar modelo de fundo para CPU",
    "Download / Verify NVIDIA Studio Pack": "Transferir / verificar pacote Studio NVIDIA",
    "Restart Frame Forge now": "Reiniciar o Frame Forge agora",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): "Não foi detetada uma GPU NVIDIA RTX compatível. Utilize o pacote padrão / CPU acima para os efeitos de fundo.",
    "Installed (GPU preferred)": "Instalado (preferência pela GPU)",
    "Installed · verify model": "Instalado · verificar modelo",
    "Not installed · ~6 MB download": "Por instalar · transferência de cerca de 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "Pronto · contacto visual, efeitos de fundo na GPU & reiluminação com IA ativos"
    ),
    "Run GPU setup from the host launcher": "Iniciar a configuração da GPU a partir do lançador do sistema anfitrião",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "Contacto visual: {eye} · Fundo na GPU: {background} · Reiluminação com IA: {relighting}"
    ),
    "missing": "em falta",
    "Not installed": "Por instalar",
    "Show setup log": "Mostrar registo de configuração",
    "Hide setup log": "Ocultar registo de configuração",
    "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right away.": (
        "O modelo de fundo para CPU está pronto. Já pode ativar a desfocagem do fundo ou o escurecimento de "
        "estúdio no separador Efeitos."
    ),
    "CPU background model verified but could not be loaded.": (
        "O modelo de fundo para CPU foi verificado, mas não foi possível carregá-lo."
    ),
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "Modelos Studio NVIDIA verificados. Reinicie o Frame Forge para ativar os efeitos."
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "Os modelos Studio NVIDIA foram verificados. Reiniciar o Frame Forge agora para ativar o contacto "
        "visual, os efeitos de fundo na GPU e a reiluminação com IA?"
    ),
    "Ready on CPU": "Pronto na CPU",
    "Checking the CPU background model…": "A verificar o modelo de fundo para CPU…",
    "Downloading the CPU background model…": "A transferir o modelo de fundo para CPU…",
    "Verifying and saving the CPU background model…": "A verificar e guardar o modelo de fundo para CPU…",
    "Could not save NGC key: {error}": "Não foi possível guardar a chave do NGC: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "A verificar os ficheiros NVIDIA. A transferência e a compilação dos modelos podem demorar vários minutos."
    ),
    "Stopping setup…": "A interromper a configuração…",
    "Could not start setup: ": "Não foi possível iniciar a configuração: ",
    "Files verified.": "Ficheiros verificados.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "Modelo de fundo para CPU verificado. O Frame Forge está a usar a GPU para o efeito de fundo."
    ),
    "Setup canceled. You can try again.": "Configuração cancelada. Pode voltar a tentar.",
    "Stopped waiting. Setup may still be running on the host.": (
        "Espera interrompida. A configuração pode continuar a decorrer no sistema anfitrião."
    ),
    "Setup failed (exit {code}). See the setup log for details.": (
        "Falha na configuração (código de saída {code}). Consulte o registo para mais detalhes."
    ),
    "Bokeh Blur": "Desfocagem bokeh",
    "Studio Dim (Dark + Blur)": "Estúdio escuro (escurecimento + desfocagem)",
    "Warm Studio (Wooden)": "Estúdio quente (madeira)",
    "Daylight (Glasshouse)": "Luz do dia (estufa)",
    "Soft Lounge (Indoor)": "Luz suave (sala)",
    "Outdoor Golden Sky": "Céu dourado (exterior)",
    "Warm Night Street": "Luz quente (rua à noite)",
    "Add Poly Haven HDRI": "Adicionar HDRI do Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "ID do recurso ou link polyhaven.com/a/…",
    "Fetch HDRI…": "Buscar HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "HDRIs CC0 fornecidos por <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "HDRI do Poly Haven",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "Insira primeiro um ID de HDRI do Poly Haven (por exemplo, studio_small_09) ou um link."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "Este HDRI já está instalado localmente e foi selecionado: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Baixar o HDRI \"{name}\" ({resolution}) do Poly Haven (CC0)?\n\nTamanho do download: {mib} MiB ({bytes} bytes)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Não foi possível baixar o HDRI do Poly Haven:\n{error}"
    ),
}
