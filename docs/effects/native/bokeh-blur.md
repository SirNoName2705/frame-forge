# Bokeh Blur

Bokeh Blur zeichnet den Hintergrund weich und mischt die unveränderten Vordergrundpixel anhand einer Personenmaske wieder ein. Es teilt sich die Aktivierung und den Stärkeregler mit [Studio Dim](studio-dim.md).

## Ein- und Ausgabe

Die Effektstufe verarbeitet einen BGR-Frame mit 8 Bit pro Kanal und gibt einen Frame desselben Formats und derselben Abmessungen zurück. Die VFX-Variante erzeugt die Personenmaske mit AI Green Screen und nutzt NVIDIA Background Blur. Im TensorRT-Pfad erzeugt MODNet die Maske, im CPU-Pfad PP-HumanSeg. Diese beiden Pfade verwenden denselben FrameForge-Compositor, der eine verkleinerte Hintergrundkopie zweimal weichzeichnet, sie wieder hochskaliert und mit dem Vordergrund mischt.

## Parameter

| YAML-Schlüssel unter `effects` | Typ und gültige Werte | Standard | GUI |
| --- | --- | --- | --- |
| `blur_enabled` | Bool, `true` / `false` | `false` | Hintergrundeffekt ein/aus |
| `blur_mode` | String, `bokeh` / `studio_dim`; unbekannte Werte fallen auf `bokeh` zurück | `bokeh` | Hintergrundmodus „Bokeh Blur“ |
| `blur_strength` | Float, 0,0–1,0 | 0,65 | Stärkeregler 0–100, schreibt den Wert geteilt durch 100 |

Die Tabelle zeigt die Standardwerte für fehlende YAML-Schlüssel. Die GUI lädt die Werte des aktiven Presets. `Normal Meeting` aktiviert Bokeh mit 0,55 und `Fancy Eyes` mit 0,65. [Preset-Felder und Normalisierung](../../../src/frame_forge/presets.py#L240-L273) · [Mitgelieferte Presets](../../../src/frame_forge/presets.py#L426-L452) · [GUI](../../../src/frame_forge/ui/main_window.py#L658-L674) · [Preset-Synchronisierung](../../../src/frame_forge/ui/main_window.py#L1078-L1118)

Bokeh wirkt bei aktiviertem Hintergrundeffekt, Modus `bokeh` und einer Stärke über 0,01 (in der GUI ab 2). VFX gibt den normierten Wert direkt an `Strength` weiter. TensorRT und CPU verwenden ihn für die Kantenlänge des quadratischen Boxfilters (`max(3, round(strength * 28) * 2 + 1)`) auf dem verkleinerten Hintergrund, also 3 bis 57 Pixel. [VFX-Schwelle](../../../src/frame_forge/effects/vfx_studio.py#L459-L470) · [SDK-Parameter](../../../src/frame_forge/effects/vfx_studio.py#L516-L525) · [OpenCV-Filter](../../../src/frame_forge/effects/blur.py#L22-L41) · [TensorRT-Schwelle](../../../src/frame_forge/effects/blur.py#L207-L217) · [CPU-Schwelle](../../../src/frame_forge/effects/portable.py#L41-L44)

## Modelle und Laufzeit

| Provider in Startreihenfolge | Assets und Laufzeit | Interne Bilddaten |
| --- | --- | --- |
| NVIDIA Video Effects (`nvidia_vfx`) | CUDA, `libVideoFXLocal.so.1`, `libNVCVImage` und ein installierbares AIGS-`.trtpkg` unter `vfxsdk/lib/models/`. Das SDK muss Green Screen und Background Blur laden können. | BGR8 und 8-Bit-Alphamaske in Framegröße auf der GPU. VFX teilt die Maske mit AI Relighting. [SDK und Modell](../../../src/frame_forge/effects/vfx_studio.py#L68-L133) · [Pufferformate](../../../src/frame_forge/effects/vfx_studio.py#L241-L261) |
| TensorRT/MODNet (`tensorrt_modnet`) | CUDA 12, Python-Bindings für TensorRT und unter `nvidia/models/` eine FP16-Engine (`modnet_512x288_gpu<N>_fp16.engine` oder `modnet_512x288_sm89_fp16.engine`). Fehlen beide, kann TensorRT die Engine aus `modnet_webcam_fp16.onnx` bauen. | Normalisierter RGB-Tensor mit 512 × 288 Pixeln im NCHW-Layout. OpenCV mischt die zurückkopierte, zeitlich geglättete Gleitkomma-Alphamaske mit dem BGR-Frame. [Engine und Laufzeit](../../../src/frame_forge/effects/blur.py#L65-L127) · [Bildverarbeitung](../../../src/frame_forge/effects/blur.py#L219-L258) |
| OpenCV/PP-HumanSeg (`portable_cpu_onnx`) | OpenCV DNN auf der CPU und `local/models/human_segmentation_pphumanseg_2023mar.onnx`. FrameForge prüft Dateigröße und SHA-256. | Normalisierter RGB-Blob mit 192 × 192 Pixeln. Der Vordergrundkanal des Netzes wird anhand der Helligkeitskanten im Eingangsbild hochskaliert. Das Compositing ist mit TensorRT gemeinsam. [Modellpfad und Prüfung](../../../src/frame_forge/portable_model.py#L12-L27) · [CPU-Segmentierung und Maske](../../../src/frame_forge/effects/portable.py#L18-L92) |

Beim Start prüft FrameForge diese Provider der Reihe nach. Fehlt bei allen ein Modell oder eine Ladevoraussetzung, bleibt der Hintergrundeffekt inaktiv. Die GUI prüft die Fallbacks nach erfolgreicher CPU-Modellprüfung erneut, sofern weder VFX noch TensorRT ausgewählt ist. Bei einem Bildfehler geben VFX und TensorRT ihren Eingangsframe zurück. Ein OpenCV-Inferenzfehler deaktiviert das geladene CPU-Netz. [Startauswahl und Neuladen](../../../src/frame_forge/effects/base.py#L54-L87) · [Fallback-Reihenfolge](../../../src/frame_forge/effects/providers.py#L33-L52) · [GUI-Signal](../../../src/frame_forge/ui/main_window.py#L386-L390) · [Fehlerpfade für VFX](../../../src/frame_forge/effects/vfx_studio.py#L626-L628), [TensorRT](../../../src/frame_forge/effects/blur.py#L250-L258) und [CPU](../../../src/frame_forge/effects/portable.py#L66-L71)

Nur der CPU-Pfad verwendet `FRAME_FORGE_MASK_INTERVAL=2`. Bei gleich großen Frames kann er die vorige Modellmaske für einen Frame wiederverwenden, wenn sie weniger als 100 ms alt ist. Bei der nächsten Inferenz mischt er 15 % der vorigen Maske bei, sofern sie noch frisch ist. Die Maske wird für jeden Frame am aktuellen Bild hochskaliert. Bei schnellen Bewegungen kann die wiederverwendete Maske den Konturen hinterherlaufen. Wie sichtbar das ist, hängt von Bildfolge und Eingabetakt ab. [Maskenintervall](../../../src/frame_forge/effects/portable.py#L18-L25) · [Wiederverwendung und Hochskalieren](../../../src/frame_forge/effects/portable.py#L48-L92)

## Quellen

- [OpenCV-Compositor und MODNet](../../../src/frame_forge/effects/blur.py)
- [CPU-Segmentierung und Maskenintervall](../../../src/frame_forge/effects/portable.py)
- [Installation und Integritätsprüfung des ONNX-Modells](../../../src/frame_forge/portable_model.py)
- [VFX-Hintergrundverarbeitung](../../../src/frame_forge/effects/vfx_studio.py)
- [Auswahl in der Effektkette](../../../src/frame_forge/effects/base.py)
- [Reihenfolge der Fallbacks](../../../src/frame_forge/effects/providers.py)
- [Modus und Werte in Presets](../../../src/frame_forge/presets.py)

[Zurück zum Inventar](../README.md)

## UI-Vorschlag

Eine gemeinsame Hintergrundbox mit [Studio Dim](studio-dim.md). Im Modus Bokeh reicht unter der Moduswahl eine Reglerzeile.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `blur_enabled` | QCheckBox „Hintergrund“ im Kopf | Schaltet beide Modi gemeinsam. Beim Ausschalten die Auswahl und Stärken behalten. |
| `blur_mode` | Zwei exklusive QToolButtons „Bokeh“ und „Studio Dim“ | Schreibt `bokeh` oder `studio_dim`. Beim Wechsel bleibt die gemeinsame Stärke erhalten. |
| `blur_strength` | QSlider + QSpinBox „Unschärfe“ | 0–100 %, Wert ÷ 100. Bei 0 und 1 % ist der Filter inaktiv. Keine zweite Stärke im [VFX-Backend](../vfx/BackgroundBlur.md). |
| Segmentierung und Provider | Statuszeile im Detailbereich | Aktiven Provider anzeigen. [Maskeneinstellungen](../vfx/GreenScreen.md) nur für den passenden Anbieter einblenden. |

[Bedienkonzept](../bedienkonzept.md)
