# Transfer

VFX 1.3.0.0 · Technischer Baustein · `NVVFX_FX_TRANSFER` → `Transfer`

- Eingang — Quellbild
- Ausgang — Bild im Zielformat

Entspricht NvCVImage_Transfer als Effekt. Dient der Formatanpassung zwischen Stufen.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxtransfer/include/nvVFXTransfer.h) · [API, Z. 392–397](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/API/Reference/TypeDefinitions.html) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ | Werte | SDK-Vorgabe | Verwendung |
|---|---|---|---|---|
| `NVVFX_SCALE` → `Scale` | F32 | Faktor für Komponentenwerte. SDK-Wertebereich unbekannt | Unbekannt | Technisch. Greift beim Transfer zwischen Ganzzahl- und Gleitkommakomponenten. Bei zwei Ganzzahl- oder zwei Gleitkommaformaten wird der Faktor ignoriert |

Der Transfer dient der Formatanpassung im Ausgabepfad. Das Zielformat ergibt sich aus dem Zielbilddeskriptor. Der Faktor verändert Komponentenwerte. [SDK-Header, Z. 308–309 und 322](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · [NvCVImage-Header, Z. 464–479](../../../local/nvidia/vfxsdk/include/nvCVImage.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, §§ 12.3.1–12.3.2, S. 54–56 und § 12.4.21, S. 70–71

## Einbindung unter Linux

- `SrcImage0` und `DstImage0` sind von der Anwendung bereitgestellte `NvCVImage`-Deskriptoren. Sie legen Pixelformat, Komponententyp, Layout und Speicherort fest. `NvCVImage_Transfer()` unterstützt Kopien und dokumentierte Konvertierungen in und zwischen CPU- und GPU-Speicher. Dazu gehören RGB/BGR- und RGBA/BGRA-Konvertierungen sowie ausgewählte YUV-Konvertierungen. Bei YUV ist das Feld `colorspace` zu setzen. Für eine konkrete Paarung gilt die Konvertierungsmatrix des Headers. [SDK-Header, Z. 106–118 und 303–309](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · [NvCVImage-Header, Z. 368–417](../../../local/nvidia/vfxsdk/include/nvCVImage.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, §§ 11.2.2, 12.3.1, S. 38–39, 54
- GPU-Transfers können asynchron laufen. Bei der direkten Funktion nutzt eine Konvertierung zwischen CPU und GPU ggf. ein temporäres GPU-Bild. Die VFX-Effekt-API dokumentiert keinen eigenen Selektor hierfür. Der Transfer verarbeitet Einzelbilder. Ein zeitlicher Modellzustand ist nicht dokumentiert. [NvCVImage-Header, Z. 368–371, 419–426 und 464–479](../../../local/nvidia/vfxsdk/include/nvCVImage.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 12.3.1, S. 54
- Lokal vorhanden ist `libnvVFXTransfer.so`. Das Feature-Paket enthält kein separates Modellverzeichnis. Für den VFX-Effekt gilt die allgemeine Linux-Treiberanforderung 570.26 oder neuer. [Lokales Feature](../../../local/nvidia/vfxsdk/features/nvvfxtransfer) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 2.2, S. 9 und § 11.1.1, S. 35

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Scale` | Intern | Faktor für Komponentenwerte aus der Formatkonvertierung ableiten. Er wirkt beim Wechsel zwischen Ganzzahl- und Gleitkommaformaten. |
| Quell- und Zielbild | `QLabel` „Formatkonvertierung“ in der Diagnose | Quell- und Zielformat anzeigen. Die Pipeline setzt Bilddeskriptoren samt Komponententyp, Layout, Speicherort und gegebenenfalls YUV-Farbraum. |

[Bedienkonzept](../bedienkonzept.md)
