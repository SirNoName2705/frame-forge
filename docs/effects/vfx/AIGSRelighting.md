# AIGS Relighting

VFX 1.3.0.0 · Kombipaket · `NVVFX_FX_AIGSRELIGHTING` → `AIGSRelighting`

- Eingang — Offen
- Ausgang — Offen

Das Paket deklariert [Relighting](Relighting.md), [Green Screen](GreenScreen.md) und [Background Blur](BackgroundBlur.md). Daraus lassen sich weder Aufrufreihenfolge noch externe Bildanschlüsse ableiten. Im lokalen Guide fehlt ein eigener Filterabschnitt.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxaigsrelighting/include/nvVFXAIGSRelighting.h) · [Paketabhängigkeiten](../../../local/nvidia/vfxsdk/features/nvvfxaigsrelighting/nvVFXAIGSRelighting_dependencies.txt) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ, Werte und Vorgabe |
|---|---|
| `NVVFX_BLUR_STRENGTH` → `BlurStrength` | Der gemeinsame Header ordnet den Selektor dem kombinierten Relighting-Effekt zu. Typ, Wertebereich, Standard und Zeitpunkt zum Setzen sind offen. |

Weitere Parameter des Kombipakets sind im VFX-Guide 1.3.0 (§ 1.2.1, Kap. 7, § 12.3.2) offen. FrameForge führt das Paket im Installationskatalog und nutzt in der Pipeline die drei getrennten Effekte.

[SDK-Selektor, Z. 335](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h#L335) · [VFX-Guide 1.3.0](../README.md#quellen-und-nächste-runden) · [FrameForge-Paketkatalog, Z. 131–141](../../../src/frame_forge/models_catalog.py#L131) · [FrameForge-Pipeline, Z. 105–167](../../../src/frame_forge/effects/vfx_studio.py#L105)

## Anschlüsse und Abhängigkeiten

| Bereich | Befund |
|---|---|
| Externe Ein- und Ausgänge | Selektoren, Pflichtpuffer, Pixelformate und Größenanforderungen bleiben offen. Kap. 7 im Guide 1.3.0 beschreibt das eigenständige Video Relighting. |
| Paketabhängigkeiten | `nvVFXRelighting`, `nvVFXGreenScreen` und `nvVFXBackgroundBlur`. Reihenfolge und interne Weitergabe der Maske bleiben offen. |
| Assets | Im lokalen Modellverzeichnis liegen für `sm89` Green-Screen-Modelle der Modi `0–3` sowie Relighting-Modelle für den ersten und die folgenden Frames. Welche Varianten der Kombifilter für eine bestimmte Konfiguration lädt und wie er ein HDRI erhält, bleibt offen. |
| FrameForge | Der NVIDIA-VFX-Pfad nutzt die drei eigenständigen Effekte. Eine gemeinsam genutzte GPU-Alphamaske verbindet sie. Damit steht die Kombination aus Segmentierung, Relighting und optionalem Blur im modularen Pfad zur Verfügung. |

[Paketabhängigkeiten, Z. 1](../../../local/nvidia/vfxsdk/features/nvvfxaigsrelighting/nvVFXAIGSRelighting_dependencies.txt#L1) · [Lokale Modelle](../../../local/nvidia/vfxsdk/features/nvvfxaigsrelighting/models) · [VFX-Guide 1.3.0, Kap. 7](../README.md#quellen-und-nächste-runden) · [FrameForge-Pipeline, Z. 105–167](../../../src/frame_forge/effects/vfx_studio.py#L105)

## UI-Vorschlag

Kein eigener Effektblock, solange die externe Schnittstelle des Kombipakets ungeklärt ist.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `BlurStrength` | Vorerst intern | Erst nach Prüfung von Typ, Bereich und Wirkung mit dem vorhandenen Regler [Unschärfe](../native/bokeh-blur.md) verbinden. |
| Paket und Bildanschlüsse | Nur Diagnose | Die einzelnen [Licht](Relighting.md)- und [Hintergrundeinstellungen](BackgroundBlur.md) bleiben über ihre belegten Pfade bedienbar. |

[Bedienkonzept](../bedienkonzept.md)
