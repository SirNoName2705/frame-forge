# Upscale

VFX 1.3.0.0 · Skalierung · `NVVFX_FX_SR_UPSCALE` → `Upscale`

- Eingang — Bild
- Ausgang — Größeres Bild mit optionaler Schärfung

Feste Skalierungsfaktoren. Seitenverhältnis muss erhalten bleiben.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxupscale/include/nvVFXUpscale.h) · [Filterbeschreibung](../../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/Filters/Upscale.html) · [Inventar](../README.md)

## Parameter

| Bedienwert | SDK-Abbildung und Typ | Werte | SDK-Vorgabe |
|---|---|---|---|
| Nachschärfung | `NVVFX_STRENGTH` → `Strength`, F32 | 0,0–1,0. 0 = reine Skalierung, 1 = maximale Nachschärfung | 0,4 |
| Vergrößerung | Verhältnis von Ziel- zu Quellmaßen, Breite und Höhe ganzzahlig | 4/3×, 1,5×, 2×, 3×, 4×. Das Verhältnis muss auf beiden Achsen exakt gleich sein | Unbekannt |

Die Anwendung berechnet aus dem gewählten Faktor die Zielmaße und richtet den Ausgabepuffer entsprechend ein. Der Guide beschreibt `NVVFX_SCALE` als Faktor für Pixelwerte beim Transfer. Für Upscale führt er dafür keinen räumlichen SDK-Selektor auf. Wann `Strength` nach dem Laden erneut gesetzt werden darf, bleibt offen. [SDK-Header, Z. 308–309 und 322–323](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 5, S. 19, § 12.3.2, S. 56 und § 12.4.21, S. 70–71

## Einbindung unter Linux

- `SrcImage0` und `DstImage0` erwarten verschachtelte RGBA-U8-GPU-Puffer. Den Zielpuffer in den berechneten Ausgabemaßen anlegen und beide Bilder sowie einen CUDA-Stream binden. Bei identischen Speicher- und Bildformaten ist die Weitergabe an eine folgende Stufe ohne Formatkonvertierung möglich. [SDK-Header, Z. 104–118 und 303–309](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, Kap. 5, S. 19 und §§ 11.1.3, 11.2.2, S. 36, 38–39
- Lokal liegt `libnvVFXUpscale.so` vor. Das lokale Feature-Paket enthält kein separates Modellverzeichnis. Ein anwendungsverwalteter zeitlicher Zustand oder ein zusätzlicher Effekt-spezifischer Linux-Treiberstand ist nicht dokumentiert. Die allgemeine Linux-Anforderung ist NVIDIA-Treiber 570.26 oder neuer. [Lokales Feature](../../../local/nvidia/vfxsdk/features/nvvfxupscale) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 2.2, S. 9 und Kap. 5, S. 19

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| Vergrößerung | `QComboBox` „Vergrößerung“ | 4/3×, 1,5×, 2×, 3× oder 4×. Faktoren nur freigeben, wenn beide Zielmaße exakt ganzzahlig sind. Bei Faktorwechsel den Zielpuffer in den neuen Maßen anlegen. |
| `Strength` | `QDoubleSpinBox` „Nachschärfung“ | 0,0–1,0, SDK-Vorgabe 0,4. 0 steht für reine Skalierung, 1 für maximale Nachschärfung. Änderungen gesammelt übernehmen, bis das Setzen nach dem Laden geklärt ist. |
| Zielmaße | `QLabel` „Ausgabeauflösung“ | Berechnete Breite × Höhe in Pixeln anzeigen. Bildpuffer und CUDA-Stream intern verwalten. |

[Bedienkonzept](../bedienkonzept.md)
