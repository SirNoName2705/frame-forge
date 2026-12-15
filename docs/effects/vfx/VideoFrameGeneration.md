# Video Frame Generation

VFX 1.3.0.0 · Zeitliche Interpolation · `NVVFX_FX_VIDEO_FRAME_GENERATION` → `VideoFrameGeneration`

- Eingang — Zwei aufeinanderfolgende Quellbilder
- Ausgang — Synthetische Zwischenbilder

Zeitpositionen gleichmäßig oder durch die Anwendung vorgegeben. Für die spätere Planung Bildrate und Pufferung prüfen.

[Feature-Header, Z. 18](../../../local/nvidia/vfxsdk/features/nvvfxvideoframegeneration/include/nvVFXVideoFrameGeneration.h) · [Changelog, Z. 14–16](../../../local/nvidia/vfxsdk/Changelog.txt) · [Inventar](../README.md)

## Parameter

| SDK-Parameter | Typ | Werte | SDK-Vorgabe | Verwendung |
|---|---|---|---|---|
| `NVVFXVIDEOFRAMEGENERATION_MODE` → `Mode` | U32 | 0 = Low, 1 = Medium, 2 = High | 1 | Bedienwert für die Modellkomplexität. Vor `NvVFX_Load()` setzen, Änderung erfordert erneutes Laden |
| `NVVFXVIDEOFRAMEGENERATION_FRAME_MULTIPLIER` → `FrameMultiplier` | U32 | 0 = explizite Zeitposition, 2–8 = Multiplikator `M` | 0 | Bedienwert für den Bildratenfaktor. Jeder Schreibzugriff setzt `FrameIndex` und `Timestep` zurück |
| `NVVFXVIDEOFRAMEGENERATION_FRAME_INDEX` → `FrameIndex` | U32 | 1 bis `M−1` | Ungesetzt | Technisch. Bei `M≥2` vor jedem Lauf setzen. Zeitposition `t=i/M` |
| `NVVFXVIDEOFRAMEGENERATION_TIMESTEP` → `Timestep` | F32 | `0<t<1` | Ungesetzt | Technisch. Bei Multiplikator 0 vor jedem Lauf setzen. Eingabebilder liegen bei `t=0` und `t=1` |
| `NVVFXVIDEOFRAMEGENERATION_SHOT_CHANGE` → `ShotChange` | U32 | 0 oder 1 | 0 | Technisch. 1 kopiert das aktuelle Bild ohne Interpolation und bleibt bis zum Zurücksetzen wirksam |
| `NVVFXVIDEOFRAMEGENERATION_AUTOMATIC_SHOT_CHANGE_DETECTION_ENABLED` → `AutomaticShotChangeDetectionEnabled` | U32 | 0 = aus, 1 = an | 1 | Technischer Schalter. `ShotChange=1` hat Vorrang |

Die Zeitwahlmodi schließen sich gegenseitig aus. Jeder Lauf erzeugt ein einzelnes Bild und überschreibt denselben Ausgabepuffer. [Feature-Header, Z. 20–29](../../../local/nvidia/vfxsdk/features/nvvfxvideoframegeneration/include/nvVFXVideoFrameGeneration.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, §§ 9.1–9.3, S. 29–30 · [Changelog, Z. 14–16](../../../local/nvidia/vfxsdk/Changelog.txt)

## Einbindung unter Linux

- `SrcImage0` bindet das vorherige Quellbild, `SrcImage1` das aktuelle und `DstImage0` das erzeugte Zwischenbild. Alle drei benötigen gleiche Maße und dieselbe Kodierungsfamilie. Unterstützt sind verschachteltes RGBA/BGRA-U8 oder gepacktes RGB10A2-P32 in CUDA-Gerätespeicher oder gemapptem, gepinntem Hostspeicher (`NVCV_CPU_PINNED`). [SDK-Header, Z. 303–309](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 9.4, S. 30–31
- Vor `NvVFX_Load()` CUDA-Stream, Modellmodus, `InputWidth` und `InputHeight` setzen. Batchgröße 1. Der Aufrufer hält das benachbarte Bildpaar bereit und verarbeitet oder kopiert jedes Zwischenbild vor dem nächsten Lauf. Ein zusätzliches anwendungsverwaltetes Zustandsobjekt ist nicht dokumentiert. [SDK-Header, Z. 314–328](../../../local/nvidia/vfxsdk/include/nvVideoEffects.h) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, §§ 9.1–9.4, S. 29–31
- Linux x86-64 unterstützt Ada, Blackwell und Hopper. Der allgemeine Linux-Treiberstand im Guide ist 570.26 oder neuer. Lokal liegt `libnvVFXVideoFrameGeneration.so` vor. Ein getrenntes Modellverzeichnis ist im lokalen Feature-Paket nicht vorhanden. [Lokales Feature](../../../local/nvidia/vfxsdk/features/nvvfxvideoframegeneration) · `nvidia-vfx-sdk-user-guide.pdf` 1.3.0, § 2.2, S. 9 und § 9.5, S. 31

## Live-Bedienung in Frame Forge

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Mode` | `QComboBox` „Modellkomplexität“ | Niedrig (0), Mittel (1, SDK-Vorgabe), Hoch (2). Bei einer Änderung das Modell neu laden. |
| `FrameMultiplier`, `FrameIndex`, `Timestep` | `QComboBox` „Bildratenfaktor“ | 2×, 3× oder 4×. Bei Faktor M iteriert die App über die Indizes 1 bis M−1. Ein Faktorwechsel setzt beide Laufparameter zurück. |
| `ShotChange`, `AutomaticShotChangeDetectionEnabled` | Intern | Die automatische Schnitterkennung bleibt aktiv (1). Die App verwirft das Bildpaar bei Quellen-, Clip- oder Größenwechsel. |
| Bildpaar und Zwischenbilder | Intern | Die App taktet echte und interpolierte Bilder für Vorschau und virtuelle Kamera anhand der Quellbildrate und des gewählten Faktors. |

Frame Generation arbeitet am Ende der SDR-Kette mit einem Eingangsbild Pufferversatz. Kaputt überspringt Frame Generation und die übrigen Effekte nach dem Zuschnitt. Unter **Settings → UI & Debug** steuert **Drop late generated frames**, ob bei Überlastung verspätete Zwischenbilder verworfen werden. In beiden Modi bleibt die Pufferung begrenzt.

[Bedienkonzept](../bedienkonzept.md)
