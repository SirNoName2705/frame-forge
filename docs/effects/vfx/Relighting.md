# Video Relighting

VFX 1.3.0.0 · Bildfilter · `NVVFX_FX_RELIGHTING` → `Relighting`

- Eingang — Bild + Vordergrundmaske + HDRI-Lichtumgebung
- Ausgang — Neu beleuchteter Vordergrund, optional projiziertes HDRI-Hintergrundbild

Hintergrundpixel im Vordergrundresultat sind ungültig. Für ein fertiges Bild ist Compositing nötig. HDRI-Auswahl bei der UI-Planung berücksichtigen.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxrelighting/include/nvVFXRelighting.h) · [Filterbeschreibung](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/Filters/VideoRelighting.html) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ, Werte und Vorgabe |
|---|---|
| `NVVFX_ANGLE_PAN` → `AnglePan` | `F32` im FrameForge-Aufruf, Radiant, SDK-Standard `0`. Dreht die Lichtumgebung und die optionale Hintergrundprojektion. SDK-Wertebereich offen. |
| `NVVFX_ANGLE_VFOV` → `AngleVFOV` | Vertikales Sichtfeld in Radiant, SDK-Standard `π/3` (`60°`). Wirkt auf die optionale HDRI-Projektion. SDK-Datentyp und Wertebereich offen. |
| `NVVFX_INPUT_HDR_RELIGHTING_IMAGE` → `SrcImage2` | `NvCVImage` mit einem HDRI. Die Auswahl der Lichtumgebung bestimmt die Beleuchtung. SDK-Standard offen. |
| `FgGain` | `F32` im FrameForge-Aufruf. Verstärkung der Vordergrundhelligkeit. SDK-Wertebereich und SDK-Standard offen. |
| `NVVFX_MODE` → `Mode` | FrameForge setzt `U32` auf `1` vor dem Laden und prüft den Rückgabewert dieses Aufrufs nicht. Gültige Modi, Bedeutung und SDK-Standard für Relighting sind offen. |
| `NVVFX_STATE` → `State` | FrameForge setzt ein Array mit einem `NvVFX_StateObjectHandle` nach dem Laden und vor dem Binden des HDRI. SDK-Standard offen. |
| `NVVFX_MODEL_DIRECTORY` → `ModelDir` / `NVVFX_CUDA_STREAM` → `CudaStream` | Technische Einrichtung vor dem Laden. Modellpfad als nullterminierter String und CUDA-Stream als `CUstream`. FrameForge setzt beide explizit. SDK-Standards offen. |

| FrameForge-Bedienwert | Werte und Vorgabe |
|---|---|
| HDRI | Auswahl aus verfügbaren Umgebungen. Vorgabe `glasshouse` (Daylight). |
| Lichtwinkel | Ganze Grad `−180°–180°`, Vorgabe `0°`. FrameForge wandelt den Wert für `AnglePan` in Radiant um. |
| Motivhelligkeit | `50–200 %`, Vorgabe `100 %`. FrameForge übergibt den Faktor `0.5–2.0` an `FgGain`. |
| Relight-Mischung | `0–100 %`, Vorgabe `65 %`. FrameForge mischt über den Faktor `0.0–1.0` nach dem Compositing. Relighting ist im Standardpreset aus und läuft nur mit einer Mischung über `1 %` und gebundenem HDRI. |


[SDK-Selektoren, Z. 303–335](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L303) · [Feature-Aliase, Z. 20–21](../../../local/nvidia/vfxsdk/features/nvvfxrelighting/include/nvVFXRelighting.h#L20) · [VFX-Guide 1.3.0, Kap. 7 und §§ 11.1, 12.3.2](../README.md#quellen-und-nächste-runden) · [FrameForge-Initialisierung, Z. 139–168](../../../src/frame_forge/effects/vfx_studio.py#L139) · [FrameForge-UI, Z. 733–746](../../../src/frame_forge/ui/main_window.py#L733) · [HDRI-Vorgabe, Z. 110–119](../../../src/frame_forge/presets.py#L110) · [Preset, Z. 244–248](../../../src/frame_forge/presets.py#L244) · [Aktivierung, Z. 468](../../../src/frame_forge/effects/vfx_studio.py#L468) · [Verarbeitung, Z. 502–514](../../../src/frame_forge/effects/vfx_studio.py#L502) · [Mischung, Z. 578–612](../../../src/frame_forge/effects/vfx_studio.py#L578)

## Anschlüsse und Abhängigkeiten

| Anschluss | Pflicht | Format oder Funktion |
|---|---|---|
| `SrcImage0` | Ja | Interleaved BGR oder RGB U8 im GPU-Speicher. |
| `SrcImage1` | Ja | Vordergrundmaske als A oder Y U8 im GPU-Speicher und in Eingangsauflösung. |
| `NVVFX_INPUT_HDR_RELIGHTING_IMAGE` → `SrcImage2` | Ja | RGB oder BGR F32 im CPU- oder GPU-Speicher, equirektanguläres HDRI mit `360° × 180°` und Seitenverhältnis `2:1`. Bei anderem Seitenverhältnis beschreibt der Guide `NVCV_ERR_WRONGSIZE` und eine Streckung auf `2:1`, die die Hintergrundprojektion verzerrt. |
| `DstImage0` | Ja | Beleuchteter Vordergrund als RGB oder BGR U8 in Eingangsauflösung. Die Hintergrundpixel sind ungültig. |
| Zweiter Ausgabepuffer | Optional | Projiziertes und tonwertkomprimiertes HDRI in Eingangsauflösung. `DstImage1` ist der allgemeine Selektor für einen zweiten Ausgabepuffer. Seine Zuordnung zu dieser Projektion und das genaue Zielformat bleiben offen. |
| `NVVFX_INPUT_BKG_RELIGHTING_IMAGE` → `SrcImage3` | Offen | Der Feature-Header definiert den Alias. Format und Verhalten sind im Guide offen. |

FrameForge erwartet Relighting-Engines für den ersten und die folgenden Frames (`relight_0thframe_perf_{sm}.engine.trtpkg`, `relight_nthframe_perf_{sm}.engine.trtpkg`) sowie ein verfügbares `.hdr`-Asset. Die Anwendung lädt das Modell, bindet den Zustand und dann das auf `1024 × 512` skalierte HDRI als BGR F32 im GPU-Speicher. Sie verwendet denselben Eingangsframe und dieselbe GPU-Maske wie [Green Screen](GreenScreen.md). Für das Compositing verwendet sie den ursprünglichen, weichgezeichneten oder mit Studio Dim bearbeiteten Hintergrund. Die optionale HDRI-Projektion ist im SDK verfügbar, FrameForge bindet nur `DstImage0`.

Relighting läuft in FrameForge ausschließlich über NVIDIA VFX. Die TensorRT- und CPU-Fallbacks sind für Hintergrundeffekte vorgesehen.

[SDK-Selektoren, Z. 303–310](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L303) · [Feature-Aliase, Z. 20–21](../../../local/nvidia/vfxsdk/features/nvvfxrelighting/include/nvVFXRelighting.h#L20) · [VFX-Guide 1.3.0, Kap. 7](../README.md#quellen-und-nächste-runden) · [FrameForge-Modelle, Z. 117–130](../../../src/frame_forge/models_catalog.py#L117) · [Initialisierung, Z. 135–168](../../../src/frame_forge/effects/vfx_studio.py#L135) · [HDRI-Größe und Bindung, Z. 28–29 und Z. 296–361](../../../src/frame_forge/effects/vfx_studio.py#L296) · [Compositing, Z. 516–566](../../../src/frame_forge/effects/vfx_studio.py#L516) · [Provider-Auswahl, Z. 126–148](../../../src/frame_forge/effects/base.py#L126)

## UI-Vorschlag

Eine Box „Beleuchtung“ mit Bildauswahl und drei Reglern. Die Grenzen unten gelten für die [FrameForge-Presetwerte](../../../src/frame_forge/presets.py#L243-L278).

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `relight_enabled` | QCheckBox „Beleuchtung“ | Bei fehlender Umgebung direkt zur lokalen Auswahl führen. Den gespeicherten Schlüssel bei einem fehlenden Asset behalten. |
| `relight_hdr` → `SrcImage2` | QToolButton mit Miniatur, Name und Pfeil | Öffnet ein Raster mit lokal verfügbaren Umgebungen (QListView im IconMode). Kennung speichern. „Weitere laden …“ öffnet den separaten Asset-Browser mit Auflösung, Dateigröße falls bekannt und Downloadstatus. Erst nach erfolgreichem Download auswählbar. |
| `relight_pan_deg` → `AnglePan` | QSlider + QSpinBox „Lichtrichtung“ | −180° bis +180° in ganzen Grad, Markierung bei 0°. Pfeil in der Miniatur mitdrehen. Intern in Radiant umrechnen. |
| `relight_brightness` → `FgGain` | QSlider + QSpinBox „Motivhelligkeit“ | 50–200 %, neutral bei 100 %. Durch 100 teilen. Als Helligkeit des beleuchteten Motivs beschriften. |
| `relight_alpha` | QSlider + QSpinBox „Lichtanteil“ | 0–100 %, Wert ÷ 100. Bis 1 % bleibt das Original sichtbar. Verändert die Mischung mit dem bearbeiteten Bild. |
| `AngleVFOV` | Später QDoubleSpinBox „Sichtfeld“ in Grad | Nur bei projiziertem HDRI-Hintergrund. Bis gültige Grenzen und Unterstützung feststehen ausblenden. 60° entspricht π/3. |
| `SrcImage3`, optionale Projektion | Keine Auswahl | Die Zuordnung ist ungeklärt. Keinen weiteren Asset-Eingang versprechen. |
| `Mode`, `State`, `ModelDir`, `CudaStream`, Bild und Maske | Intern | [Maske](GreenScreen.md) automatisch anfordern. Bei Ladefehler Status in der Box zeigen. |

[Bedienkonzept](../bedienkonzept.md)
