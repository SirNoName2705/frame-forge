# Datenfluss und lokale Assets

[Inventar](README.md) · Linux · Stand 12.12.2026

## Welche Daten lassen sich gemeinsam nutzen?

| Daten | Erzeuger → Verbraucher | Grenze |
|---|---|---|
| Personenmaske | [Green Screen](vfx/GreenScreen.md) → [Background Blur](vfx/BackgroundBlur.md) und [Relighting](vfx/Relighting.md) | [FrameForge](../../src/frame_forge/effects/vfx_studio.py#L462) startet im gemeinsamen VFX-Pfad die Segmentierung einmal pro verarbeitetem Bild. Die Maske muss zum Bild passen. |
| Hintergrund | [Bokeh](native/bokeh-blur.md) und [Studio Dim](native/studio-dim.md) | In FrameForge sind beide Modi derselben Hintergrundstufe. Die Abdunklung kann mit Unschärfe kombiniert werden. |
| Lichtumgebung | [Lokale HDR-Datei](../../local/environments) → [Relighting](vfx/Relighting.md) | [FrameForge](../../src/frame_forge/effects/vfx_studio.py#L303) dekodiert und skaliert das Asset und hält es auf der GPU vor. [TrueHDR](vfx/TrueHDR.md) verarbeitet SDR-Bilder unabhängig davon. |
| Körperrahmen | [Body Detection](ar/body-detection.md) → [Legacy-Pose](ar/body-pose-estimation.md) | `NvAR_BBoxes` ist direkt verwendbar, sofern Bild und Batchgröße passen. |
| Körper mit stabilen IDs | [Body Detection](ar/body-detection.md) + Tracking → [neue 3D-Pose](ar/body-pose-3d.md) | `NvAR_TrackingBBoxes` benötigt persistente IDs. Der Detektor allein liefert nur Rechtecke. |
| Sprecherregion | [Active Speaker Detection](ar/active-speaker-detection.md) → [LipSync](ar/lip-sync.md) | Gesicht, ID und Sprechstatus umpacken, höchstens eine aktive Region wählen und verzögerte Ergebnisse dem richtigen Bild zuordnen. Der Zielton kommt separat als 16-kHz-Monosignal. |
| Gesichtsrahmen | [Face Box Detection](ar/face-box-detection.md) → [Landmark Detection](ar/landmark-detection.md) | Optionaler Eingang `BoundingBoxes` als `NvAR_BBoxes`. Gleicher Frame, gleicher Ausschnitt und gültiger CPU-Puffer erforderlich. Ohne externe Boxen ist interne Erkennung möglich. |
| Gesichtspunkte | [Landmark Detection](ar/landmark-detection.md) → [Mimik](ar/face-expressions.md) und [Blick](ar/gaze-redirection.md) | Externe 2D-Punkte nur bei gleicher Punktzahl, Reihenfolge, Person und Bildgeometrie verwenden. Für mehrere Gesichter ist das Layout offen. Auch bei externer Übergabe ist nicht garantiert, dass Eye Contact die interne Erkennung überspringt. |

## Welche Dateien muss der Nutzer auswählen?

Bei der Beleuchtung sind drei Aufgaben getrennt. Das Preset speichert eine [HDRI-Kennung](../../src/frame_forge/presets.py#L138). Die [Auswahlliste](../../src/frame_forge/presets.py#L148) kombiniert eingebaute Einträge, Manifest und lokale HDR-Dateien. Der optionale [Poly-Haven-Download](../../src/frame_forge/integrations/polyhaven.py#L29) unterstützt 1K, 2K und 4K. Mehrere Auflösungen derselben Umgebung ergeben daher nicht zwingend mehrere Listeneinträge.

Die SDK-Modelle in der Tabelle sind Installationsdaten. Aus der Anzahl der Dateien lässt sich keine Anzahl von Auswahlfeldern ableiten. Die alternativen Segmentierungsmodelle von FrameForge stehen unter [Bokeh](native/bokeh-blur.md).

## Was liegt in den SDK-Paketen?

Die Links führen in die lokalen Paketordner. Gezählt sind Dateien in `models/` pro Paket, einschließlich mehrfach mitgelieferter Dateien. Die Anzahl ist keine Mindestanforderung. Eine Null sagt lediglich, dass dort keine separaten Modelldateien liegen. Die letzte Spalte folgt direkt den jeweiligen `*_dependencies.txt`. Diese Einträge beschreiben die Installation, keine zwingenden Aufrufe im eigenen Code.

| Paket | Modelldateien | Weitere Bibliothek im Paket | Deklarierte Abhängigkeiten |
|---|---:|---|---|
| [nvARBodyDetection](../../local/nvidia/arsdk/features/nvarbodydetection) | 2 | — | [keine](../../local/nvidia/arsdk/features/nvarbodydetection/nvARBodyDetection_dependencies.txt) |
| [nvARBodyPoseEstimation](../../local/nvidia/arsdk/features/nvarbodyposeestimation) | 10 | — | [nvARBodyDetection](../../local/nvidia/arsdk/features/nvarbodyposeestimation/nvARBodyPoseEstimation_dependencies.txt) |
| [nvARFaceBoxDetection](../../local/nvidia/arsdk/features/nvarfaceboxdetection) | 2 | — | [keine](../../local/nvidia/arsdk/features/nvarfaceboxdetection/nvARFaceBoxDetection_dependencies.txt) |
| [nvARFaceExpressions](../../local/nvidia/arsdk/features/nvarfaceexpressions) | 7 | — | [nvARFaceBoxDetection, nvARLandmarkDetection](../../local/nvidia/arsdk/features/nvarfaceexpressions/nvARFaceExpressions_dependencies.txt) |
| [nvARGazeRedirection](../../local/nvidia/arsdk/features/nvargazeredirection) | 2 | — | [nvARLandmarkDetection, nvARFaceBoxDetection](../../local/nvidia/arsdk/features/nvargazeredirection/nvARGazeRedirection_dependencies.txt) |
| [nvARLandmarkDetection](../../local/nvidia/arsdk/features/nvarlandmarkdetection) | 4 | — | [nvARFaceBoxDetection](../../local/nvidia/arsdk/features/nvarlandmarkdetection/nvARLandmarkDetection_dependencies.txt) |
| [nvVFXAIGSRelighting](../../local/nvidia/vfxsdk/features/nvvfxaigsrelighting) | 10 | — | [nvVFXRelighting, nvVFXGreenScreen, nvVFXBackgroundBlur](../../local/nvidia/vfxsdk/features/nvvfxaigsrelighting/nvVFXAIGSRelighting_dependencies.txt) |
| [nvVFXBackgroundBlur](../../local/nvidia/vfxsdk/features/nvvfxbackgroundblur) | 0 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxbackgroundblur/nvVFXBackgroundBlur_dependencies.txt) |
| [nvVFXDenoising](../../local/nvidia/vfxsdk/features/nvvfxdenoising) | 2 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxdenoising/nvVFXDenoising_dependencies.txt) |
| [nvVFXGreenScreen](../../local/nvidia/vfxsdk/features/nvvfxgreenscreen) | 8 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxgreenscreen/nvVFXGreenScreen_dependencies.txt) |
| [nvVFXRelighting](../../local/nvidia/vfxsdk/features/nvvfxrelighting) | 2 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxrelighting/nvVFXRelighting_dependencies.txt) |
| [nvVFXTransfer](../../local/nvidia/vfxsdk/features/nvvfxtransfer) | 0 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxtransfer/nvVFXTransfer_dependencies.txt) |
| [nvVFXTrueHDR](../../local/nvidia/vfxsdk/features/nvvfxtruehdr) | 0 | libnvidia-ngx-truehdr.so.1.2.3 | [keine](../../local/nvidia/vfxsdk/features/nvvfxtruehdr/nvVFXTrueHDR_dependencies.txt) |
| [nvVFXUpscale](../../local/nvidia/vfxsdk/features/nvvfxupscale) | 0 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxupscale/nvVFXUpscale_dependencies.txt) |
| [nvVFXVideoFrameGeneration](../../local/nvidia/vfxsdk/features/nvvfxvideoframegeneration) | 0 | — | [keine](../../local/nvidia/vfxsdk/features/nvvfxvideoframegeneration/nvVFXVideoFrameGeneration_dependencies.txt) |
| [nvVFXVideoSuperRes](../../local/nvidia/vfxsdk/features/nvvfxvideosuperres) | 0 | libnvidia-ngx-vsr.so.1.8.3 | [keine](../../local/nvidia/vfxsdk/features/nvvfxvideosuperres/nvVFXVideoSuperRes_dependencies.txt) |
