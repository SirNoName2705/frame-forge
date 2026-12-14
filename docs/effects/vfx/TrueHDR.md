# TrueHDR

VFX 1.3.0.0 · Farbumwandlung · `NVVFX_FX_TRUE_HDR` → `TrueHDR`

- Eingang — SDR-Video
- Ausgang — HDR10-Video (BT.2020, PQ)

Für FrameForge prüfen, ob der weitere Ausgabepfad HDR bewahrt. Kein HDRI-Lichtbild wie bei Relighting.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxtruehdr/include/nvVFXTrueHDR.h) · [Changelog, Z. 11–13](../../../local/nvidia/vfxsdk/Changelog.txt) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ | Werte | SDK-Vorgabe | Verwendung |
|---|---|---|---|---|
| `NVVFXTRUEHDR_CONTRAST` → `Contrast` | SDK-Werttyp unbekannt | 0–200 | 100 | Kontrast |
| `NVVFXTRUEHDR_SATURATION` → `Saturation` | SDK-Werttyp unbekannt | 0–200 | 100 | Sättigung |
| `NVVFXTRUEHDR_MIDDLE_GRAY` → `MiddleGray` | SDK-Werttyp unbekannt | 10–100 | 50 | Mittelgrau-Referenz |
| `NVVFXTRUEHDR_LUMINANCE` → `Luminance` | SDK-Werttyp unbekannt | 400–2000 Nits | 650 Nits | Spitzenleuchtdichte des HDR-Zieldisplays |
| `NVVFXTRUEHDR_DEBANDING_OFF` → `DebandingOff` | Logischer Schalter, SDK-Werttyp unbekannt | 0 = Debander aktiv, 1 = Debander überspringen | 0 | Durchsatzoption für Quellen mit sauberen Farbverläufen |

Kontrast, Sättigung, Mittelgrau und Zieldisplay-Leuchtdichte sind Bedienwerte. `DebandingOff` steuert den technischen Durchsatz. Die typisierten Setter für diese Selektoren, Schrittweiten und der Zeitpunkt für Änderungen bleiben offen. [Feature-Header, Z. 20–25](../../../local/nvidia/vfxsdk/features/nvvfxtruehdr/include/nvVFXTrueHDR.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 10, S. 33 · [Changelog, Z. 11–13](../../../local/nvidia/vfxsdk/Changelog.txt)

## Einbindung unter Linux

- `SrcImage0` erwartet einen verschachtelten SDR-RGBA-U8-GPU-Puffer. `DstImage0` liefert gepacktes `NVCV_RGB10A2` mit `NVCV_P32` bei gleichen Bildmaßen. Die Ausgabe verwendet BT.2020 und PQ (ST 2084). Der HDR-Ausgabepfad muss Farbraum und Transferfunktion erhalten. Der Changelog nennt RGB10A2 pauschal auch als Eingabe, der effektspezifische Guide belegt hier nur RGBA-U8. [SDK-Header, Z. 303–309](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · [NvCVImage-Header, Z. 61–78](../../../local/nvidia/vfxsdk/include/nvCVImage.h) · [Changelog, Z. 5](../../../local/nvidia/vfxsdk/Changelog.txt) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 10, S. 33 und § 11.2.2, S. 38–39
- Beide Bildpuffer und einen CUDA-Stream binden. Der Guide beschreibt den Aufruf pro Einzelbild, ein anwendungsverwalteter zeitlicher Zustand ist offen. Linux benötigt laut Effektkapitel Treiberzweig 570 oder neuer. [SDK-Header, Z. 104–118 und 178–191](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 10, S. 33 und §§ 11.1.3, 11.2.2, S. 36, 38–39
- Lokal vorhanden sind das Feature-Plugin `libnvVFXTrueHDR.so` und die NGX-Bibliothek `libnvidia-ngx-truehdr.so.1.2.3`. Ein separates Modellverzeichnis ist im lokalen Feature-Paket nicht vorhanden. [Lokales Feature](../../../local/nvidia/vfxsdk/features/nvvfxtruehdr) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 11.1.1, S. 35

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Contrast` | `QSlider` + `QSpinBox` „Kontrast“ | 0–200, SDK-Vorgabe 100. |
| `Saturation` | `QSlider` + `QSpinBox` „Sättigung“ | 0–200, SDK-Vorgabe 100. |
| `MiddleGray` | `QSlider` + `QSpinBox` „Mittelgrau“ | 10–100, SDK-Vorgabe 50. |
| `Luminance` | `QSpinBox` „Spitzenleuchtdichte“ | 400–2000 Nits, SDK-Vorgabe 650 Nits. |
| `DebandingOff` | Intern | Debander gemäß SDK-Vorgabe aktiv lassen (0). Das Überspringen (1) ist eine Durchsatzoption für Quellen mit sauberen Farbverläufen. |
| Ein- und Ausgabe | `QLabel` „Ausgabeformat“ | HDR10 (BT.2020, PQ) anzeigen. Effekt nur bei einem Ausgabepfad anbieten, der dieses Format erhält. Bildpuffer und CUDA-Stream intern verwalten. |

Bedienwerte gesammelt übernehmen. Setter, Schrittweiten und Änderungen im laufenden Betrieb vor der Anbindung klären.

[Bedienkonzept](../bedienkonzept.md)
