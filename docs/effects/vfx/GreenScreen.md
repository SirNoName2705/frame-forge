# AI Green Screen

VFX 1.3.0.0 · Segmentierung · `NVVFX_FX_GREEN_SCREEN` → `GreenScreen`

- Eingang — Bild oder Videoframe
- Ausgang — Alphamaske in Eingangsauflösung

Die Maske kann für Blur, Relighting oder eigene Bildkomposition weiterverwendet werden.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxgreenscreen/include/nvVFXGreenScreen.h) · [Filterbeschreibung](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/Filters/AIGreenScreen.html) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ, Werte und Vorgabe |
|---|---|
| `NVVFX_MODE` → `Mode` | `U32`. `0` Qualität, Stühle im Vordergrund. `1` Performance, Stühle im Vordergrund. `2` Qualität, Stühle im Hintergrund. `3` Performance, Stühle im Hintergrund. Alle Modi benötigen mindestens `512 × 288 px`. Der Guide nennt sowohl `0` als auch `2` als Standard. Der tatsächliche SDK-Startwert bleibt offen. FrameForge setzt vor dem Laden explizit `2`. |
| `NVVFX_CUDA_GRAPH` → `CudaGraph` | `U32`, `0` aus (SDK-Standard), `1` an. Vor `NvVFX_Load` setzen. Die erste Ausführung initialisiert den Graphen. FrameForge setzt `1`. |
| `NVVFX_MAX_INPUT_WIDTH` / `NVVFX_MAX_INPUT_HEIGHT` → `MaxInputWidth` / `MaxInputHeight` | `U32`, Obergrenzen in Pixeln zur Vorabreservierung. Vor `NvVFX_Load` setzen. `1920 × 1080` ist ein Guide-Beispiel. SDK-Standard und absolute Obergrenzen offen. |
| `NVVFX_MODEL_BATCH` → `ModelBatch` | `U32`, optimiertes Modell für `1` (Standard) oder `8` Bilder, vor dem Laden. Falls das gewünschte Modell fehlt, meldet das SDK eine Ersetzung. |
| `NVVFX_BATCH_SIZE` → `BatchSize` | `U32`, Anzahl der Bilder pro `NvVFX_Run`, Standard `1`. Bei einem größeren Batch je ein Frame pro Stream, Frames desselben Streams über die Batches hinweg chronologisch. |
| `NVVFX_MAX_NUMBER_STREAMS` → `MaxNumberStreams` | `U32`, maximale Anzahl paralleler Eingabestreams. Beim Batching vor dem Laden setzen. SDK-Standard und absolute Obergrenze offen. |
| `NVVFX_STATE` → `State` / `NVVFX_STATE_COUNT` → `NumStateObjects` | Array von `NvVFX_StateObjectHandle` für die zeitliche Konsistenz. Ein Zustand je Stream, in der Bildreihenfolge des Batches. `NumStateObjects` ist als `U32` abfragbar und zählt aktive Zustände. |
| `NVVFX_MODEL_DIRECTORY` → `ModelDir` / `NVVFX_CUDA_STREAM` → `CudaStream` | Technische Einrichtung vor dem Laden. Modellpfad als nullterminierter String und CUDA-Stream als `CUstream`. FrameForge setzt beide explizit. SDK-Standards offen. |

Modus und CUDA-Graph sind in FrameForge fest eingestellt. Die Maske wird intern weitergereicht.

[SDK-Selektoren, Z. 311–332](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L311) · [VFX-Guide 1.3.0, Kap. 3, §§ 11.1–11.2, 12.3.2, Kap. 21 und §§ 22.1, 23.2](../README.md#quellen-und-nächste-runden) · [FrameForge-Initialisierung, Z. 105–119](../../../src/frame_forge/effects/vfx_studio.py#L105)

## Anschlüsse und Abhängigkeiten

| Anschluss | Pflicht | Format |
|---|---|---|
| `NVVFX_INPUT_IMAGE` → `SrcImage0` | Ja | Interleaved BGR U8 im GPU-Speicher, mindestens `512 × 288 px`. Der Guide empfiehlt 16:9 für beste Ergebnisse. |
| `NVVFX_OUTPUT_IMAGE` → `DstImage0` | Ja | Einkanaliges Alpha U8 im GPU-Speicher, gleiche Abmessungen wie das Eingabebild. `0` steht für Hintergrund, `255` für Vordergrund, Zwischenwerte bilden weiche Übergänge. |

Die Anwendung bindet beide `NvCVImage`-Puffer mit `NvVFX_SetImage`. Für Videos verfolgt ein Zustand je Stream den zeitlichen Verlauf. Vor der Wiederverwendung des Zustands für ein neues Video setzt die Anwendung ihn mit `NvVFX_ResetState` zurück. FrameForge bindet den Zustand nach dem Laden. Lokal liegen `AIGS_288x512_89_m*.engine.trtpkg` für die Modi `0–3`. Der FrameForge-Katalog wählt nach GPU-Architektur aus.

FrameForge berechnet die Maske einmal pro verarbeitetem Frame und nutzt denselben GPU-Puffer für [Background Blur](BackgroundBlur.md), [Relighting](Relighting.md) und das Compositing, auch im Modus [Studio Dim](../native/studio-dim.md). Für Hintergrundeffekte prüfen die Fallbacks zuerst TensorRT/MODNet und danach CPU/ONNX mit PP-HumanSeg. Diese Provider erzeugen ihre jeweils eigene Maske für ihre Kompositionspipeline.

[SDK-Selektoren, Z. 303–310](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L303) · [VFX-Guide 1.3.0, Kap. 3 und §§ 11.2.1.1–11.2.2](../README.md#quellen-und-nächste-runden) · [FrameForge-Modelle, Z. 95–105](../../../src/frame_forge/models_catalog.py#L95) · [FrameForge-Puffer und State, Z. 105–167](../../../src/frame_forge/effects/vfx_studio.py#L105) · [Maskenerzeugung, Z. 499–500](../../../src/frame_forge/effects/vfx_studio.py#L499) · [Compositing, Z. 553–566](../../../src/frame_forge/effects/vfx_studio.py#L553) · [Fallbacks, Z. 33–50](../../../src/frame_forge/effects/providers.py#L33)

## UI-Vorschlag

Gemeinsamer Bereich „Freistellung“ für alle Verbraucher der VFX-Maske. Die beiden Entscheidungen unten schreiben gemeinsam genau einen Modus. Die aktuelle Anwendung setzt ihn fest.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Mode` · Geschwindigkeit | Exklusive QToolButtons „Qualität“ und „Schnell“ | Qualität wählt 0 oder 2, Schnell wählt 1 oder 3. |
| `Mode` · Stühle | QCheckBox „Stühle im Vordergrund behalten“ | An wählt 0 oder 1, aus 2 oder 3. Aktueller FrameForge-Wert 2 entspricht Qualität ohne Stühle. Für alle Verbraucher gemeinsam anwenden. |
| `SrcImage0` / `DstImage0` | QToolButton „Maske prüfen“ | Nur die lokale Vorschau auf Graustufen umschalten. Weiß zeigt den Vordergrund. Unter 512 × 288 Pixeln Mindestgröße nennen. |
| `CudaGraph`, `MaxInputWidth`, `MaxInputHeight` | Intern | Aus Laufzeit und Bildgröße bestimmen. Keine Speicherplanung im Effektbereich. |
| `ModelBatch`, `BatchSize`, `MaxNumberStreams` | Intern | Für die einzelne Webcam einen Stream und Batchgröße 1 vorsehen. |
| `State`, `NumStateObjects`, `ModelDir`, `CudaStream` | Intern | Nur Ladefehler und fehlende Modelle anzeigen. |

[Bedienkonzept](../bedienkonzept.md)
