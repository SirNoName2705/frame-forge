# Webcam Denoising

VFX 1.3.0.0 · Bildfilter · `NVVFX_FX_DENOISING` → `Denoising`

- Eingang — Verrauschtes Kamerabild
- Ausgang — Entrauschtes Bild

Eigenständiger Filter. Auch [VSR](VideoSuperRes.md) bietet Rauschminderung.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxdenoising/include/nvVFXDenoising.h) · [Filterbeschreibung](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/Filters/WebcamDenoiser.html) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ | Werte | SDK-Vorgabe | Verwendung |
|---|---|---|---|---|
| `NVVFX_STRENGTH` → `Strength` | F32 | 0 = schwache Entrauschung mit Schwerpunkt Texturerhalt, 1 = stärkere Entrauschung | 0 | Bedienwert mit zwei Stufen. Der Zeitpunkt für Änderungen nach dem Laden bleibt offen |
| `NVVFX_STRENGTH_LEVELS` → `StrengthLevels` | Ganzzahlige Anzahl, SDK-Accessor unbekannt | 2 | 2 | Technische Metadaten zur Stufenzahl |
| `NVVFX_STATE_SIZE` → `StateSize` | U32, `NvVFX_GetU32()` | Größe des GPU-Zustandspuffers in Bytes | Vom SDK ermittelt | Technisch |
| `NVVFX_STATE` → `State` | `void*`, `NvVFX_SetObject()` | Array mit GPU-Zustandspuffer | Von der Anwendung bereitgestellt | Technischer Zustand für zeitliche Entrauschung. Bei neuem Bild oder Video auf null setzen |

[SDK-Header, Z. 323–324 und 330–331](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 6, S. 21, § 11.2.1, S. 37 und § 12.3.2, S. 56–57

## Einbindung unter Linux

- `SrcImage0` und `DstImage0` sind GPU-Puffer mit gleichem Format. Unterstützt sind verschachteltes BGR-U8 mit interner Normierung oder planares BGR-F32 mit vorab auf `[-1, 1]` normierter Eingabe und Ausgabe im selben Wertebereich. Der Guide nennt 80p bis 1080p. CUDA-Stream und beide Bilder binden. [SDK-Header, Z. 104–118 und 303–314](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 6, S. 21 und §§ 11.1.3, 11.2.2, S. 36, 38–39
- Für zusammenhängende Frames bleibt der Zustandspuffer erhalten. GPU-Puffer anhand von `StateSize` anlegen, auf null setzen und über `State` binden. Beim Wechsel der Quelle auf null zurücksetzen und nach Gebrauch freigeben. Einzelbilder werden ebenfalls unterstützt. `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 6, S. 21 und § 11.2.1, S. 37
- Das lokale Paket enthält `libnvVFXDenoising.so` und die Modellassets `Denoise-con-89.engine.trtpkg` und `Denoise-agg-89.engine.trtpkg` für SM 8.9. `ModelDir` auf das Modellverzeichnis für die Ziel-GPU setzen. Unter Linux gilt der allgemeine Treiberstand 570.26 oder neuer. [Lokales Feature](../../../local/nvidia/vfxsdk/features/nvvfxdenoising) · [SDK-Header, Z. 311–313](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 2.2, S. 9, § 11.1.2, S. 35–36 und § 12.3.2, S. 55–56

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Strength` | `QComboBox` „Entrauschung“ | „Texturen bewahren“ (0, SDK-Vorgabe) oder „Stärker entrauschen“ (1). Änderungen gesammelt übernehmen, bis das Setzen nach dem Laden geklärt ist. |
| `StrengthLevels`, `StateSize`, `State` | Intern | Zwei Stufen berücksichtigen. Zustandspuffer anhand von `StateSize` (Bytes) anlegen, zwischen zusammenhängenden Bildern erhalten und bei Quellenwechsel auf null setzen. |
| `ModelDir`, Bildpuffer und CUDA-Stream | Intern | Modell für die Ziel-GPU wählen und Bildpuffer in übereinstimmendem Format binden. |

[Bedienkonzept](../bedienkonzept.md)
