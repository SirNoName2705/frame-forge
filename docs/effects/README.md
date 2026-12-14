# FrameForge · Effektinventar

[UI-Vorschläge und Platzbedarf](bedienkonzept.md) · Die Einzeldateien enthalten jeweils eine Parametertabelle zur Bedienung.

**Linux · Runden 1–4 · 12.12.2026** — 16 lokale NVIDIA-Pakete, 3 weitere dokumentierte AR-Funktionen ohne passenden lokalen Feature-Header und 4 FrameForge-Einträge. Zusätzlich eine nachrangige [Zukunftsoption](vfx/ArtifactReduction.md). Die Zeilen zählen technische Bausteine und Benutzerfunktionen. Mehrere können zu einem einzigen Bedienelement gehören.

„Lokal“ bedeutet hier, dass Feature-Verzeichnis, Header und ein gleichnamiger Bibliothekseintrag unter `local/nvidia` vorliegen. Die Bibliotheken wurden weder gelesen noch ausgeführt. Ob ein Effekt auf der gewählten GPU läuft oder in der GUI verfügbar ist, folgt daraus nicht. Die SDK-Links benötigen den lokalen Projektbaum.

[Datenfluss und lokale Assets](datenfluss.md) · [Arbeitsteilung und Prüfstand](weiterarbeit.md)

## VFX 1.3.0.0 · 10 lokale Pakete

| Effekt | Eingang → Ergebnis | Einordnung |
|---|---|---|
| [AI Green Screen](vfx/GreenScreen.md) | Bild → Alphamaske | Liefert Daten für andere Effekte |
| [Background Blur](vfx/BackgroundBlur.md) | Bild + Maske → unscharfer Hintergrund | NVIDIA-Pfad für Bokeh |
| [Video Relighting](vfx/Relighting.md) | Bild + Maske + HDRI → beleuchteter Vordergrund, optional Hintergrund | Externes Lichtbild, anschließende Bildkomposition |
| [AIGS Relighting](vfx/AIGSRelighting.md) | Anschlüsse ungeklärt | Kombipaket mit drei Abhängigkeiten |
| [Webcam Denoising](vfx/Denoising.md) | Bild → entrauschtes Bild | Eigenständige Rauschminderung |
| [Upscale](vfx/Upscale.md) | Bild → größeres Bild | Feste Faktoren und Schärfung |
| [Video Super Resolution](vfx/VideoSuperRes.md) | Bild → skaliertes oder gleich großes Bild | Eigene Modi für Entrauschung und Schärfekorrektur |
| [TrueHDR](vfx/TrueHDR.md) | SDR → HDR10 | HDR-Ausgabepfad prüfen. Quellen widersprechen sich bei RGB10A2 als Eingang. |
| [Video Frame Generation](vfx/VideoFrameGeneration.md) | Bildpaar → Zwischenbilder | Verändert Bildfolge |
| [Transfer](vfx/Transfer.md) | Bild → anderes Bildformat | Technische Formatanpassung |

## AR 1.2.0.0 · 6 lokale Pakete

| Funktion | Eingang → Ergebnis | Deklarierte Paketabhängigkeiten |
|---|---|---|
| [Face Box Detection](ar/face-box-detection.md) | Bild → Gesichtsrahmen | — |
| [Landmark Detection](ar/landmark-detection.md) | Bild → Gesichtspunkte | [Face Box](../../local/nvidia/arsdk/features/nvarlandmarkdetection/nvARLandmarkDetection_dependencies.txt) |
| [Face Expressions](ar/face-expressions.md) | Bild → Mimik-Koeffizienten | [Face Box + Landmarks](../../local/nvidia/arsdk/features/nvarfaceexpressions/nvARFaceExpressions_dependencies.txt) |
| [Gaze Redirection / Eye Contact](ar/gaze-redirection.md) | Bild → Blickdaten bzw. blickkorrigiertes Bild | [Landmarks + Face Box](../../local/nvidia/arsdk/features/nvargazeredirection/nvARGazeRedirection_dependencies.txt) |
| [Body Detection](ar/body-detection.md) | Bild → Personenrahmen | — |
| [Body Pose Estimation](ar/body-pose-estimation.md) | Bild → Körpergelenke | [Body Detection](../../local/nvidia/arsdk/features/nvarbodyposeestimation/nvARBodyPoseEstimation_dependencies.txt) |

Die letzte Spalte beschreibt die Installation. Für die Übergabe von Gesichtsrahmen und Gesichtspunkten gelten die [Bedingungen im Datenfluss](datenfluss.md).

### Weitere Funktionen laut AR 1.2.0.0

| Funktion | Eingang → Ergebnis | Lokaler Befund |
|---|---|---|
| [Active Speaker Detection](ar/active-speaker-detection.md) | Video + Audio → Sprecherzuordnung | Kein eigener Feature-Ordner |
| [LipSync · niedrige Priorität](ar/lip-sync.md) | Video + Audio → angepasste Mundbewegung | Kein eigener Feature-Ordner |
| [Neue 3D Body Pose Estimation](ar/body-pose-3d.md) | Bilder + Tracking-Boxen → 2D- oder 3D-Pose | Eigener Header `nvAR3DBodyPoseEstimation.h` fehlt (AR §3.4.5) |

## FrameForge · 4 Funktionen

| Funktion | Verarbeitung | Überschneidung |
|---|---|---|
| [Bokeh Blur](native/bokeh-blur.md) | Hintergrund weichzeichnen | NVIDIA Background Blur oder eigener Compositor |
| [Studio Dim](native/studio-dim.md) | Hintergrund abdunkeln | Teilt Moduswahl und Stärke mit Bokeh |
| [Image Tune](native/image-tune.md) | Schatten, Farbtemperatur, Schärfe | Drei Korrekturen in einer Stufe |
| [Kaputt](native/kaputt.md) | Kamerastörungen simulieren | Ersetzt bei Aktivierung die übrige Effektkette |

## Wo bleiben Fragen für die UI?

- [Green Screen](vfx/GreenScreen.md) — Der Guide nennt zwei Standardmodi. FrameForge setzt Modus 2 ausdrücklich.
- [AIGS Relighting](vfx/AIGSRelighting.md) — Die Paketliste ist belegt. Für die Kombination fehlen belastbare Angaben zu öffentlichen Anschlüssen.
- [Eye Contact](ar/gaze-redirection.md) — Die Übergabe externer Gesichtspunkte für mehrere Personen bleibt offen.
- [Video Super Resolution](vfx/VideoSuperRes.md) — Der Desktop-Tab **VSR** nutzt `QualityLevel` für die Moduswahl.

## Quellen und nächste Runden

Maßgeblich sind die Feature-Header und die mitgelieferten PDF-Anhänge VFX 1.3.0 (`nvidia-vfx-sdk-user-guide.pdf`) und AR 1.2.0 (`nvidia-ar-sdk-user-guide.pdf`). Für gedruckte Seitenzahlen im PDF-Viewer bei VFX 8 und bei AR 10 addieren.

Die [VFX-Anleitung](../../local/nvidia/vfxsdk/share/docs/videoFX-user-guide/VERSION) meldet 1.2.0.0, die [AR-Anleitung](../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/VERSION) 1.1.0.1. Die HTML-Seiten dienen als Ergänzung, wenn die aktuelle Fassung Lücken hat.

- [VFX-Changelog, Z. 1–28](../../local/nvidia/vfxsdk/Changelog.txt) — Artifact Reduction wurde entfernt, Super Resolution durch Video Super Resolution ersetzt.
- [AR-Changelog, Z. 1–54](../../local/nvidia/arsdk/Changelog.txt) — Face3D Reconstruction, Video Live Portrait und Speech Live Portrait sind entfallen.
- [Weiterarbeit und Arbeitsteilung](weiterarbeit.md) — Der Bearbeitungsstand steht in den Einzeldateien.
