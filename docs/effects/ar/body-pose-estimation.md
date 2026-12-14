# Body Pose Estimation

**SDK-ID** `BodyPoseEstimation` · lokales Paket `nvarbodyposeestimation`. Hier ist der im Guide beschriebene Legacy-Pfad gemeint. [Feature-Header, Z. 16–18](../../../local/nvidia/arsdk/features/nvarbodyposeestimation/include/nvARBodyPoseEstimation.h#L16-L18) · [Changelog, Z. 7–15](../../../local/nvidia/arsdk/Changelog.txt#L7-L15)

Schätzt die Gelenkpositionen von Personen und kann sie über mehrere Frames verfolgen. Die SDK-Stufe kombiniert Personenerkennung und Poseschätzung. [Anwendung, Z. 639–650](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#d-body-pose-tracking)

| Richtung | Daten |
|---|---|
| Eingang | 8-Bit-BGR-Bild im CUDA-Puffer, optional Personenrahmen. Die Brennweite lässt sich angeben |
| Ausgang | 34 Gelenkpunkte in 2D und 3D, Gelenkrotationen, Punktkonfidenzen und Personenrahmen. Bei Mehrpersonen-Tracking zusätzlich Boxen mit Tracking-IDs |

[Parameter, Z. 1062–1321](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#d-body-pose-keypoint-tracking-property-values)

## Runde 2 · Parameter

| Möglicher Bedienwert | SDK-Konfiguration | Werte und Standard |
|---|---|---|
| Qualität | `Config(Mode)`, U32 | `0` High Quality, `1` High Performance (Standard) |
| Körperausschnitt | `Config(FullBodyOnly)`, U32 | `1` Ganzkörper (Standard), beide Qualitätsmodi. `0` Ganz- und Oberkörper, nur bei `Mode=0` |
| Zeitliche Optimierung | `Config(Temporal)`, U32 | `0` aus, `1` an. Standard unbekannt. Mehrpersonen-Tracking erfordert `0` |
| Mehrpersonen-Tracking | `Config(TrackPeople)`, U32 | `0` aus, `1` an. Standard unbekannt |

Technisch setzt der Aufrufer `Config(CUDAStream)` (`CUstream`) sowie `Config(ModelDir)` (String mit TensorRT-Modellverzeichnis). `Config(FeatureDescription)` ist ein String. `Config(UseCudaGraph)` ist laut Guide ein Bool für CUDA Graphs, mit unbekanntem Standard. `Config(NumKeyPoints)` wird als U32 abgefragt und liefert aktuell 34. [AR 1.2.0, § 3.3.5 und § 3.4.4, S. 45–47 und 63–67](../README.md#quellen-und-nächste-runden)

`Config(ReferencePose)` nimmt 34 `NvAR_Point3f` entgegen. `Config(PostprocessJointAngle)` (Bool, Standard `true`) wirkt bei `FullBodyOnly=0` auf Gelenke mit niedriger Konfidenz. Für diese Nachbearbeitung enthalten `Config(TargetSeatedPoseForInterpolation)` und `Config(TargetStandPoseForInterpolation)` je 34 `NvAR_Quaternion`. Das SDK wählt anhand der erkannten Sitz- oder Stehhaltung. Vorgabeposen und Schwellenwerte sind offen. [AR 1.2.0, § 3.3.5, S. 45–47](../README.md#quellen-und-nächste-runden) · [Lokale Parametertabelle, Z. 1119–1179](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#L1119-L1179)

Die U32-Trackerwerte `Config(ShadowTrackingAge)` und `Config(ProbationAge)` zählen Frames. Standard sind 90 Frames ohne erneute Zuordnung bis zum Verwerfen eines Tracks und 10 Frames bis zur Vergabe einer ID. `Config(MaxTargetsTracked)` (U32, mindestens 1, Standard 30) umfasst sichtbare und vorübergehend verdeckte Personen. Der Guide nennt acht Personen je Frame und `Config(BatchSize)=8` (U32) im Mehrpersonenmodus, während die allgemeine Parametertabelle maximal 1 nennt. Die tatsächliche Grenze der lokalen Laufzeit ist offen. [AR 1.2.0, § 3.3.5 und § 3.4.4.3, S. 45–47 und 66–67](../README.md#quellen-und-nächste-runden)

`Input(Image)` bindet ein gepacktes BGR-U8-Bild (`NvCVImage` im CUDA-Speicher). `Input(FocalLength)` (F32, Standard `800.79041`) gibt die Kamerabrennweite an. Die Einheit ist in der Legacy-Parametertabelle offen. `Input(BoundingBoxes)` ist optional und enthält laut Tabelle genau `BatchSize` Einzelrahmen in `NvAR_BBoxes`. Ohne den Eingang läuft die interne Erkennung. [AR 1.2.0, § 3.3.5, S. 47](../README.md#quellen-und-nächste-runden)

| Ausgabe | Aufruferpuffer |
|---|---|
| `Output(KeyPoints)` | CPU-Puffer `NvAR_Point2f[BatchSize × 34]`, Bildkoordinaten in Pixeln |
| `Output(KeyPoints3D)` | CPU-Puffer `NvAR_Point3f[BatchSize × 34]`. Für die Legacy-Ausgabe sind konkretes 3D-Koordinatensystem und Einheit offen |
| `Output(JointAngles)` | `NvAR_Quaternion[BatchSize × 34]`, lokale Rotation relativ zur Referenzpose, Komponenten `x,y,z,w` |
| `Output(KeyPointsConfidence)` | `float[BatchSize × 34]`, je ein Konfidenzwert. Wertebereich offen |
| `Output(BoundingBoxes)`, `Output(TrackingBoundingBoxes)` | `NvAR_BBoxes` für erkannte Rahmen bzw. `NvAR_TrackingBBoxes` für Rahmen mit U16-Tracking-ID bei `TrackPeople=1`. Der Aufrufer setzt die U8-Pufferkapazität `max_boxes` |

Die SDK-Referenz nennt die Schreibweisen `KeyPoints` und `KeyPoints3D` für die Selektoren. Die Legacy-Parametertabelle druckt beide mit kleinem `p`. Die Reihenfolge der 34 Gelenkpunkte steht im Anhang B. [AR 1.2.0, § 3.1.5.3, § 3.4.4 und Anhang B § 6.1–6.2, S. 26, 63–67 und 135–136](../README.md#quellen-und-nächste-runden) · [Header, Z. 53–72 und 89–99](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L99) · [Lokale Strukturreferenz, Z. 559–619](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Reference/structures.html#L559-L619)

## Runde 3 · Personenrahmen, Tracking und Skelett

- Das Legacy-Paket deklariert `nvARBodyDetection` als Abhängigkeit. Das Modellmanifest führt `bodypose_3d_fp16` und `bodypose_fullupperbody_3d_fp16`. Die externe Übergabe von Boxen kann laut Guide die Erkennung pro Lauf ersetzen. Der Paketvertrag verlangt weiterhin Body Detection. [Abhängigkeiten, Z. 1](../../../local/nvidia/arsdk/features/nvarbodyposeestimation/nvARBodyPoseEstimation_dependencies.txt#L1) · [Modelle, Z. 1](../../../local/nvidia/arsdk/features/nvarbodyposeestimation/nvARBodyPoseEstimation_models.txt#L1) · [AR 1.2.0, § 3.3.5, S. 47](../README.md#quellen-und-nächste-runden)
- Ein vorgelagerter Detektor kann den BGR-U8-Bildpuffer und seine `NvAR_BBoxes` für dasselbe Frame weitergeben. Der Aufrufer bindet die Eingabeboxen getrennt von einem eventuellen Ausgabepuffer. `TrackPeople=1` liefert `NvAR_TrackingBBoxes` mit U16-Tags. Der Mehrpersonen-Beispielpfad zeigt Bild plus SDK-Tracking und dokumentiert keine Kombination mit externen Boxen. Ob die App damit auch extern erzeugte IDs einspeisen kann, bleibt offen. [AR 1.2.0, § 3.4.4.1–3, S. 63–67](../README.md#quellen-und-nächste-runden) · [Header, Z. 53–72](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L72)
- Ein Overlay kann die 2D-Punkte auf das zugehörige Eingangsbild zeichnen. Die Kanten folgen der dokumentierten Elternreihenfolge des 34-Punkte-Skeletts. Für Avatare gehören Gelenkrotationen zur verwendeten `ReferencePose`. Die neue Pose nutzt ein eigenes SOMA-77-Skelett. Eine gemeinsame Animation benötigt eine Zuordnung von Gelenken und Ruhebasis. [AR 1.2.0, § 3.3.5 und Anhang B, S. 46–47 und 135–137](../README.md#quellen-und-nächste-runden)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Mode` | `QComboBox` „Qualität“ | „Hohe Leistung“ (SDK-Standard, `1`) oder „Hohe Qualität“ (`0`). |
| `FullBodyOnly` | `QComboBox` „Körperausschnitt“ | „Ganzkörper“ (SDK-Standard, `1`) oder „Ganz- und Oberkörper“ (`0`). Bei hoher Leistung fest auf „Ganzkörper“ setzen. |
| `TrackPeople` | `QCheckBox` „Mehrere Personen verfolgen“ | Aus (`0`) oder an (`1`). Erst freigeben, wenn die lokale Laufzeit den Mehrpersonenmodus bestätigt. |
| `Temporal` | `QCheckBox` „Erkennung über mehrere Bilder optimieren“ | Aus (`0`) oder an (`1`). Bei aktivem Mehrpersonen-Tracking auf aus setzen und sperren. |
| `PostprocessJointAngle` | `QCheckBox` „Unsichere Gelenkrotationen korrigieren“ unter „Erweitert“ | SDK-Standard an. Nur bei „Ganz- und Oberkörper“ zeigen. |
| `ShadowTrackingAge`, `ProbationAge`, `MaxTargetsTracked` | Drei `QSpinBox` unter „Erweitert“ | Nur bei aktivem Mehrpersonen-Tracking. „Verdeckte Personen behalten“ (90 Frames), „Frames bis zur Tracking-ID“ (10 Frames) und „Maximale Tracks“ (mindestens 1, SDK-Standard 30, inklusive verdeckter Personen). Obergrenzen erst nach Laufzeitprüfung festlegen. |
| `FocalLength`, `BatchSize`, `ModelDir`, `CUDAStream`, `UseCudaGraph`, `ReferencePose`, `TargetSeatedPoseForInterpolation`, `TargetStandPoseForInterpolation`, Ein- und Ausgabepuffer | Intern | SDK-Brennweite von `800.79041` beibehalten, bis die Einheit geklärt ist. Batchgröße und optionale externe Rahmen gemeinsam konfigurieren. |
| `FeatureDescription`, `NumKeyPoints`, Rahmen, Gelenkpunkte, Rotationen und Konfidenzen | Vorschau-Overlay und schreibgeschützte Diagnose | Skelett mit 34 Gelenken und Rahmen im passenden Bild anzeigen. Tracking-IDs sind bei aktivem Mehrpersonen-Tracking verfügbar. |

[Bedienkonzept](../bedienkonzept.md)
