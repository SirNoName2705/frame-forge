# Background Blur

VFX 1.3.0.0 · Bildfilter · `NVVFX_FX_BGBLUR` → `BackgroundBlur`

- Eingang — Bild + Segmentierungsmaske
- Ausgang — Bild mit unscharfem Hintergrund

Die Maske kann aus [Green Screen](GreenScreen.md) kommen. Ein eigenes Hintergrundbild ist dafür nicht nötig.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxbackgroundblur/include/nvVFXBackgroundBlur.h) · [Filterbeschreibung](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/Filters/BackgroundBlur.html) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ, Werte und Vorgabe |
|---|---|
| `NVVFX_STRENGTH` → `Strength` | `F32` (`NvVFX_SetF32`), kontinuierlich `0.0–1.0`, SDK-Standard `0.5`. Größere Werte erhöhen die Unschärfe. FrameForge setzt den Wert vor dem Laden und aktualisiert ihn bei Bedarf vor der Verarbeitung. |
| `NVVFX_CUDA_STREAM` → `CudaStream` | `CUstream` (`NvVFX_SetCudaStream`), technischer Parameter. FrameForge setzt vor dem Laden den gemeinsam genutzten CUDA-Stream. SDK-Standard offen. |

FrameForge verwendet intern ganzzahlige Reglerwerte von `0–100` und übergibt den durch 100 geteilten Wert an das SDK. Fehlende Preset-Schlüssel ergeben `65 %` und deaktivierten Blur. Beim [Erststart ohne Preset-Vorgabe](../../../src/frame_forge/app.py#L140) aktiviert [Normal Meeting](../../../src/frame_forge/presets.py#L432) Bokeh mit `55 %`. Der Blur-Schritt läuft nur bei aktivem Blur und einer Stärke über `0.01`.

[SDK-Selektoren, Z. 314–324](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L314) · [VFX-Guide 1.3.0, Kap. 4 und § 11.1.3](../README.md#quellen-und-nächste-runden) · [FrameForge-UI, Z. 669–670](../../../src/frame_forge/ui/main_window.py#L669) · [Preset, Z. 240–243](../../../src/frame_forge/presets.py#L240) · [Initialisierung, Z. 121–132](../../../src/frame_forge/effects/vfx_studio.py#L121) · [Aktivierung, Z. 462–468](../../../src/frame_forge/effects/vfx_studio.py#L462) · [Verarbeitung, Z. 516–525](../../../src/frame_forge/effects/vfx_studio.py#L516)

## Anschlüsse und Abhängigkeiten

| Anschluss | Pflicht | Format |
|---|---|---|
| `NVVFX_INPUT_IMAGE` → `SrcImage0` | Ja | Interleaved BGR U8 im GPU-Speicher. |
| `NVVFX_INPUT_IMAGE_1` → `SrcImage1` | Ja | Einkanalige Alpha-U8-Maske im GPU-Speicher mit Werten `0–255`. FrameForge verwendet dieselben Abmessungen wie für den Eingangsframe. |
| `NVVFX_OUTPUT_IMAGE` → `DstImage0` | Ja | Interleaved BGR U8 im GPU-Speicher. Die Ausgabe enthält das Bild mit unscharfem Hintergrund. FrameForge verwendet die Eingangsauflösung. |

Die Anwendung bindet alle drei `NvCVImage`-Puffer mit `NvVFX_SetImage`. Die Maske kann aus jeder kompatiblen Quelle kommen. FrameForge nutzt dafür [Green Screen](GreenScreen.md), teilt die Maske mit [Relighting](Relighting.md) und lädt Blur nach einem Wechsel der Bildgröße erneut. Für Background Blur listet der FrameForge-Katalog keine eigene Engine-Datei.

Für [Bokeh Blur](../native/bokeh-blur.md) und [Studio Dim](../native/studio-dim.md) hat der NVIDIA-VFX-Pfad Vorrang. Steht er nicht zur Verfügung, prüft FrameForge TensorRT/MODNet und danach CPU/ONNX mit PP-HumanSeg. Diese Alternativen erzeugen ihre eigene Maske und verwenden den FrameForge-Compositor.

[SDK-Selektoren, Z. 303–310](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L303) · [VFX-Guide 1.3.0, Kap. 4 und § 11.2.2](../README.md#quellen-und-nächste-runden) · [FrameForge-Katalog, Z. 106–116](../../../src/frame_forge/models_catalog.py#L106) · [Puffer und Auflösungswechsel, Z. 241–293](../../../src/frame_forge/effects/vfx_studio.py#L241) · [Provider-Auswahl, Z. 54–59](../../../src/frame_forge/effects/base.py#L54) · [Fallbacks, Z. 33–50](../../../src/frame_forge/effects/providers.py#L33)

## UI-Vorschlag

Das NVIDIA-Backend hängt an der gemeinsamen [Hintergrundbox](../native/bokeh-blur.md).

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Strength` | Gemeinsamer QSlider + QSpinBox „Unschärfe“ | 0–100 % über `blur_strength`. Keine separate SDK-Vorgabe laden, wenn der Nutzer den Provider wechselt. |
| `SrcImage0`, `SrcImage1`, `DstImage0`, `CudaStream` | Intern | Passende [Maske](GreenScreen.md) automatisch beziehen. Ein Verweis „Freistellung prüfen“ genügt bei sichtbaren Randfehlern. |

[Bedienkonzept](../bedienkonzept.md)
