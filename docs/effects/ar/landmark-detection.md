# Landmark Detection

**SDK-ID** `LandmarkDetection` · lokales Paket `nvarlandmarkdetection`. [Feature-Header, Z. 16–18](../../../local/nvidia/arsdk/features/nvarlandmarkdetection/include/nvARLandmarkDetection.h#L16-L18)

Schätzt und verfolgt die 2D-Punkte eines Gesichts. Ohne übergebene Gesichtsrahmen erkennt das Feature intern Gesichter und wählt den größten Rahmen. [Anwendung, Z. 401–468](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#landmark-detection-and-tracking)

| Richtung | Daten |
|---|---|
| Eingang | 8-Bit-BGR-Bild im CUDA-Puffer, optional Gesichtsrahmen |
| Ausgang | 68 oder 126 Gesichtspunkte je verarbeitetem Gesicht, optional Punktkonfidenzen, Kopfrotation und intern erkannter Gesichtsrahmen |

## SDK-Parameter

Grundlage für Linux ist der NVIDIA AR SDK User Guide 1.2.0, § 3.3.2 (S. 37–39) und § 3.4.2 (S. 59–60). Die verlinkten Stellen im lokalen Guide 1.1.0.1 geben dieselben Linux-Parameter an.

| SDK-Parameter | Typ | Werte, Standard und Bedingungen |
|---|---|---|
| `Config(Mode)` | `U32` | `0` Performance (Standard), `1` Quality. |
| `Config(Temporal)` | `U32` | `0` aus, `1` ein. Bei `1` gilt `BatchSize=1` und höchstens eine Eingabebox. Standard unbekannt. |
| `Config(BatchSize)` | `U32` | Gleichzeitige Inferenzen. Die Parametertabelle nennt maximal `8`, der Anwendungsabschnitt für statische Bilder maximal `1`. Standard und tatsächlich unterstützte Obergrenze für mehrere Boxen sind offen. [API-Typ, Z. 603–606](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/features.html#configuration-properties) |
| `Config(Landmarks_Size)`, `Config(LandmarksConfidence_Size)` | jeweils `U32` | Jeweils `68` oder `126` Elemente pro Gesicht. SDK-Standards unbekannt. Für Konfidenzen je Punkt dieselbe Anzahl wählen. |
| `Config(FeatureDescription)`, `Config(CUDAStream)`, `Config(ModelDir)` | `String`, `CUstream`, `String` | Beschreibung vom SDK, Stream und TensorRT-Modellverzeichnis von der Anwendung. Standards für Stream und Verzeichnis unbekannt. |
| `Input(Image)`, `Input(BoundingBoxes)` | `NvCVImage`, optional `NvAR_BBoxes` | Interleaved 8-Bit-BGR im CUDA-Puffer. Bei gelieferten Boxen erwartet die Tabelle genau `BatchSize` Boxen. Ohne Boxen wird das größte intern erkannte Gesicht gewählt. |
| `Output(Landmarks)` | `NvAR_Point2f[]` | Pflichtpuffer mit mindestens `BatchSize × Landmarks_Size` Punkten. |
| `Output(LandmarksConfidence)` | optional `float[]` | Mindestens `BatchSize × LandmarksConfidence_Size` Werte. Wertebereich unbekannt. |
| `Output(Pose)` | optional `NvAR_Quaternion[]` | Mindestens `BatchSize` Quaternionen. OpenGL-Konvention mit x nach Kamerarechts, y nach oben und z zur Kamera. |
| `Output(BoundingBoxes)` | optional `NvAR_BBoxes` | Puffer für die intern ausgewählte Box. |

[Konfiguration, Z. 453–519](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-landmark-tracking-configuration) · [Eingabe, Z. 520–548](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-landmark-tracking-input) · [Ausgabe, Z. 549–598](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-landmark-tracking-output) · [Ablauf, Z. 405–464](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#landmark-detection-and-tracking) · [Pose und Punkt-ABI, Z. 89–95](../../../local/nvidia/arsdk/include/nvAR_defs.h#L89-L95)

**Bedienwerte für FrameForge** · Performance oder Quality und zeitliches Tracking. Die Punktanzahl ist bei kompatiblen Folgestufen eine wählbare Ausgabe. Batchgröße, Puffer, Stream und Modellpfad gehören zur Integration.

## Modelle und Weitergabe

- Das Feature-Paket hängt von Face Box Detection ab. Lokal liegen vier `faceland_fp16_multiprofile_<Punkte>_mode<Modus>_89.engine.trtpkg` für 68 oder 126 Punkte und die Modi 0 oder 1. Bei der internen Gesichtserkennung werden zusätzlich die Face-Detection-Modelle benötigt. [Paketmanifest, Z. 1](../../../local/nvidia/arsdk/features/nvarlandmarkdetection/nvARLandmarkDetection_dependencies.txt#L1) · [Modellindex, Z. 13–18](../../../local/nvidia/arsdk/lib/models/models.json#L13-L18) · [Lokale Modelle](../../../local/nvidia/arsdk/features/nvarlandmarkdetection/models/)
- Mit externen Boxen dieselbe `NvAR_BBoxes`-Struktur und denselben BGR-GPU-Frame wie bei Face Box Detection binden. Ohne Boxen wählt die interne Erkennung das größte Gesicht. Diese Box lässt sich zusammen mit den Landmarks ausgeben (Guide 1.2.0, § 3.4.2, S. 59–60). Die Grenzen für mehrere Eingabeboxen stehen in der Parametertabelle oben. [Lokale Ablaufbeispiele, Z. 405–468](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#landmark-detection-and-tracking)
- Die `NvAR_Point2f`-Ausgabe ist ein CPU-Array mit `float x, y` in Bildpixeln. Dasselbe Array kann Face Expressions oder Gaze Redirection als `Input(Landmarks)` lesen, wenn Layout, Punktzahl, gewähltes Gesicht und Frame übereinstimmen. Der Guide 1.2.0 beschreibt diese Eingabe als Punktarray eines Gesichts (§ 3.1.5.1–3.1.5.3, § 3.3.3 und § 3.3.7). Für Eye Contact mit mehreren Gesichtern ist die Übergabe externer Landmark-Puffer unbekannt. [Punkt-ABI, Z. 93–95](../../../local/nvidia/arsdk/include/nvAR_defs.h#L93-L95) · [CPU-Puffer, Z. 788–792 und 832–837](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/features.html#output-properties)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Mode` | `QComboBox` „Erkennungsmodus“ | „Performance“ (`0`, SDK-Standard) oder „Qualität“ (`1`). Wechsel für die nächste Initialisierung vorsehen. |
| `Temporal` | `QCheckBox` „Gesichtspunkte verfolgen“ | Aus (`0`) oder ein (`1`). Bei aktivem Tracking `BatchSize=1` und höchstens eine Eingabebox. Wenn eine vorgelagerte Stufe das Tracking für denselben Pfad vorgibt, Einstellung dort bündeln. |
| `Landmarks_Size`, `LandmarksConfidence_Size` | `QComboBox` „Gesichtspunkte“ | „68 Punkte“ oder „126 Punkte“. Beide Puffergrößen gemeinsam setzen. Bei einer fest vorgegebenen Punktzahl der Folgestufe den Wert anzeigen. |
| `Landmarks`, `LandmarksConfidence`, `Pose`, Ausgabe `BoundingBoxes` | Vorschau-Overlay „Gesichtspunkte“, optional Diagnosewerte | Punkte und optionale interne Box in Bildpixeln zeigen. Punktkonfidenzen als Rohwerte und Kopfrotation als Quaternion anzeigen, wenn der jeweilige Puffer gebunden ist. |
| `BatchSize`, `FeatureDescription`, `CUDAStream`, `ModelDir`, `Image`, Eingabe `BoundingBoxes`, Ausgabepuffer | Intern | Einzelgesicht für die Live-Vorschau vorsehen, solange die Mehrgesicht-Grenze offen ist. Externe Box und Bild aus demselben Frame übernehmen. Ohne externe Box wählt das SDK das größte Gesicht. |

[Bedienkonzept](../bedienkonzept.md)
