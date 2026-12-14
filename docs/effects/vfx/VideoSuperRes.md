# Video Super Resolution

VFX 1.3.0.0 · Skalierung · `NVVFX_FX_VIDEO_SUPER_RES` → `VideoSuperRes`

- Eingang — Videoframe
- Ausgang — KI-skaliertes Bild mit Detailrekonstruktion

Entrauschen und Reduktion von Bildunschärfe sind Teilfunktionen. Qualitätsstufen hängen von der GPU ab.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxvideosuperres/include/nvVFXVideoSuperRes.h) · [Filterbeschreibung](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/Filters/VideoSuperResolution.html) · [Changelog, Z. 6–10](../../../local/nvidia/vfxsdk/Changelog.txt) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ | Werte | SDK-Vorgabe | Verwendung |
|---|---|---|---|---|
| `NVVFX_QUALITY_LEVEL` → `QualityLevel` | U32, `NvVFX_SetU32()` | Siehe Stufen unten | Unbekannt | Bedienwert für Zielfunktion und Qualitätsstufe |
| `NVVFX_STRENGTH` → `Strength` | F32 | 0,0–1,0 | Unbekannt | Vor dem Laden setzen, im Desktopbetrieb anschließend per `NvVFX_SetF32()` ändern |
| `NVVFX_IMAGE_ENCODING_MODE` → `ImageEncodingMode` | U32, `NvVFX_SetU32()` | `0u` = RGBA/BGRA 8 Bit (`NVCV_U8`), `1u` = RGB10A2 gepackt (`NVCV_P32`) | 0 | Technisch. Vor `NvVFX_Load()` und vor dem Binden der Ein- und Ausgabebilder setzen |

| Stufen | Modus | Bedingung |
|---|---|---|
| 0–4 | 0 = Bicubic, 1 = Low, 2 = Medium, 3 = High, 4 = Ultra | Ab Turing. Nur 1–4 nutzen KI |
| 8–11 | Denoise, von Low bis Ultra | Ab Turing. Ausgabegröße entspricht Eingabegröße |
| 12–15 | Deblur, von Low bis Ultra | Ab Turing. Ausgabegröße entspricht Eingabegröße |
| 16–19 | HighBitrate, von Low bis Ultra | Ab Turing |
| 21, 23 | Streaming Medium, Streaming Ultra | Ab Ampere |
| 5–7, 20, 22 | Reserviert | In der Auswahl auslassen |

Der Guide empfiehlt `VSR_High` (3) als Ausgangspunkt für die KI-Skalierung. Er nennt keine SDK-Vorgabe für die Qualitätsstufe. Der VSR-Header definiert `QualityLevel`. Die generische Guide-Referenz verweist bei VSR auf `NVVFX_MODE` → `Mode` und nennt dafür `NvVFX_SetU32()`. Ob beide Selektoren unterstützt werden, bleibt offen. [Feature-Header, Z. 20–26](../../../local/nvidia/vfxsdk/features/nvvfxvideosuperres/include/nvVFXVideoSuperRes.h) · [SDK-Header, Z. 322–325](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 8, S. 25–28, § 12.3.2, S. 56 und § 12.4.28, S. 76 · [Changelog, Z. 6–10](../../../local/nvidia/vfxsdk/Changelog.txt)

## Einbindung unter Linux

- `SrcImage0` und `DstImage0` sind GPU-Puffer. Beide verwenden verschachteltes RGBA/BGRA-U8 oder beide gepacktes RGB10A2-P32, passend zu `ImageEncodingMode`. Die Zielmaße kommen aus dem Ausgabepuffer. Für Denoise und Deblur müssen sie den Quellmaßen entsprechen. 360p ist die empfohlene minimale Eingabeauflösung. [Feature-Header, Z. 20–26](../../../local/nvidia/vfxsdk/features/nvvfxvideosuperres/include/nvVFXVideoSuperRes.h) · [SDK-Header, Z. 303–309](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 8.1, S. 26 und § 11.2.2, S. 38–39
- CUDA-Stream und beide Bildpuffer binden. Die API beschreibt einen Eingang pro Aufruf. Ein anwendungsverwalteter zeitlicher Zustand ist nicht dokumentiert. Der Guide nennt für Linux die NVIDIA-Treiberversionen 570.190+, 580.82+ oder 590.44+. [SDK-Header, Z. 104–118](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 8.1, S. 26 und §§ 11.1.3, 11.2.2, S. 36, 38–39
- Lokal vorhanden sind `libnvVFXVideoSuperRes.so` und die NGX-Bibliothek `libnvidia-ngx-vsr.so.1.8.3`. Ein separates Modellverzeichnis ist im lokalen Feature-Paket nicht vorhanden. [Lokales Feature](../../../local/nvidia/vfxsdk/features/nvvfxvideosuperres) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 11.1.1, S. 35

## Desktop-Tab VSR

| Bedienelement | Verhalten |
|---|---|
| **Video Super Resolution** | Schaltet VSR für den aktuellen Kamera- oder Samplestream ein. |
| **Position** | Early wirkt vor Eye Contact, Blur und Relighting. Late wirkt nach diesen Effekten und vor Image Tune. |
| **Mode and quality** | Zeigt die unterstützten Qualitätswerte mit Modusnamen und SDK-Nummer. Änderungen wirken im laufenden Stream. |
| **Strength** | 0–100 %, intern F32 von 0 bis 1. |
| **Crop → scaled image** | Zeigt Eingangsgröße, skalierte Bildgröße und Faktor für die gewählte Stufe. Die Ausgabe passt den Inhalt unter Beibehaltung des Seitenverhältnisses auf die konfigurierte Fläche ein. |
| **Webcam denoise (after crop)** | Schaltet die unabhängige Entrauschung direkt nach dem Crop ein. VSR-Denoise kann zusätzlich zu jeder Skalierstufe laufen und hat eigene Qualität und Stärke. |

Für die Kombination der beiden VSR-Stufen läuft die Entrauschung in einem eigenen Prozess. Bei zwei gleichzeitig geladenen `VideoSuperRes`-Handles im selben Prozess blieb auf der RTX 4090 bei wiederholtem Neuladen VRAM belegt.

[Bedienkonzept](../bedienkonzept.md)
