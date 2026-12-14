# Face Expressions

**SDK-ID** `FaceExpressions` · lokales Paket `nvarfaceexpressions`. [Feature-Header, Z. 16–18](../../../local/nvidia/arsdk/features/nvarfaceexpressions/include/nvARFaceExpressions.h#L16-L18)

Schätzt Mimik als Blendshape-Koeffizienten, etwa für die Animation eines Avatars. [Anwendung, Z. 885–990](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#facial-expression-estimation)

| Richtung | Daten |
|---|---|
| Eingang | 8-Bit-BGR-Bild im CUDA-Puffer oder vorhandene Gesichtspunkte, optional Kamera-Intrinsik für 6DoF |
| Ausgang | Mimik-Koeffizienten, optional Kopfpose, bei 6DoF auch Translation. Gesichtsrahmen und Gesichtspunkte lassen sich ebenfalls abrufen |

## SDK-Parameter

Grundlage für Linux ist der NVIDIA AR SDK User Guide 1.2.0, § 3.3.7 (S. 49–52) und § 3.4.6 (S. 70–71).

| SDK-Parameter | Typ | Werte, Standard und Bedingungen |
|---|---|---|
| `Config(Mode)` | `U32` | `0` Performance, `1` Quality (Standard). Wählt das interne Landmark-Modell. [API-Typ, Z. 666–670](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/features.html#configuration-properties) |
| `Config(Temporal)` | `U32`-Bitmaske | `0x001` Gesichtsbox, `0x002` Landmarks, `0x004` Rotationspose, `0x010` Mimik, `0x020` Blick-Mimik, `0x100` Augen- und Mundschluss verstärken. Standard `0x037`. `0` lässt alle Bits aus. |
| `Config(PoseMode)` | Ganzzahl, API-Typ nicht angegeben | `0` 3DoF (Standard), `1` 6DoF. Translation nur bei `1`. |
| `Config(EnableCheekPuff)` | Flag | Experimentell, `1` aktiviert die CheekPuff-Blendshapes. SDK-Standard und API-Typ unbekannt. [Changelog, Z. 150–158](../../../local/nvidia/arsdk/Changelog.txt#L150-L158) |
| `Config(Landmarks_Size)` | `U32` | `68` oder `126`. Der Guide nennt für Ein- und Ausgabe `Landmarks_Size` Elemente, fordert im Konfigurationsabschnitt aber pauschal einen Puffer von 126 Punkten. SDK-Standard und genaue Pufferanforderung für den 68-Punkte-Modus offen. |
| `Config(LandmarksConfidence_Size)`, `Config(BoundingBoxesConfidence_Size)` | Anzahl, API-Typ nicht angegeben | Als Längen der optionalen Konfidenzpuffer referenziert. Werte, Standards und Änderbarkeit unbekannt. |
| `Config(ExpressionCount)` | `U32` | Anzahl der Blendshapes des geladenen Modells. Mit `NvAR_GetU32` abfragen und den Ausgabepuffer danach bemessen. |
| `Config(FeatureDescription)`, `Config(ModelDir)`, `Config(CUDAStream)` | `String`, `String`, optional `CUstream` | Beschreibung schreibgeschützt. Modellverzeichnis für Gesichtsmodell und TensorRT-Pakete, Stream von der Anwendung. SDK-Standards für Verzeichnis und Stream unbekannt. |
| `Input(Image)`, `Input(Landmarks)` | `NvCVImage` oder `NvAR_Point2f[]` | Mindestens eine Eingabe. Bild als interleaved 8-Bit-BGR im CUDA-Puffer, Landmark-Array laut Eingabetabelle mit `Landmarks_Size` Punkten. |
| `Input(CameraIntrinsicParams)` | optional `float[3]` | Brennweite, `cx`, `cy` für eine ideale perspektivische Kamera. Nur bei 6DoF berücksichtigt. Standard unbekannt. |
| `Output(ExpressionCoefficients)`, `Output(Pose)` | `float[ExpressionCount]`, `NvAR_Quaternion` | Koeffizienten mit `NvAR_SetF32Array` binden. Wertebereich unbekannt. Für einen direkten Lauf beide Puffer binden (§ 3.4.6.2), obwohl die Ausgabetabelle sie als optional beschreibt. Rotation in NvAR Camera 3D Space. |
| `Output(PoseTranslation)` | optional `NvAR_Point3f` | Nur bei 6DoF. Translation in Zentimetern im NvAR Camera 3D Space. |
| `Output(Landmarks)`, `Output(BoundingBoxes)` | optional `NvAR_Point2f[]`, optional `NvAR_BBoxes` | Punktpuffer für `Landmarks_Size` Punkte. Boxpuffer für das intern erkannte Gesicht. |
| `Output(LandmarksConfidence)`, `Output(BoundingBoxesConfidence)` | jeweils optional `float[]` | Puffer nach jeweiligem `*_Size`. Wertebereiche unbekannt. |

[Parameter und Blendshape-Reihenfolge, Z. 1324–1527](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#facial-expression-estimation-property-values) · [Direkter Lauf, Z. 925–938](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#alternative-usage-of-the-facial-expression-estimation-feature) · [Filterbits, Z. 142–147](../../../local/nvidia/arsdk/include/nvAR_defs.h#L142-L147) · [Koordinaten, Z. 387–394](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/Appendices/DCoordinateSystems.html#nvar-camera-3d-space)

Die Tabelle auf S. 52 führt 53 Blendshapes in fester Reihenfolge auf. Von Index 0 an stehen Brauen (0–5), Wangen (6–9), Augen (10–23), Kiefer (24–27), Mund (28–50) und Nase (51–52). Bei Links-rechts-Paaren steht `_L` jeweils vor `_R`. Die Pufferlänge kommt aus `ExpressionCount`.

**Bedienwerte für FrameForge** · Performance oder Quality bei interner Landmark-Erkennung, zeitliche Filter und optional der experimentelle CheekPuff-Schalter. Posemodus und Punktanzahl richten sich nach den benötigten Ausgaben. Modellpfad, Puffer und Kamera-Intrinsik gehören zur Integration.

## Modelle und Weitergabe

- Lokal liegen das TensorRT-Paket `face_expressions_fp16_mlp_multiprofile_89.engine.trtpkg` und unter `lib/models/` das NVIDIA-Gesichtsmodell `face_model3.nvf`. Das Changelog empfiehlt dieses Gesichtsmodell für die Visualisierung. Das Paketmanifest deklariert Face Box Detection und Landmark Detection. Bei der Verarbeitung vom Bild aus muss `ModelDir` auch deren TensorRT-Pakete enthalten (Guide 1.2.0, § 3.4.6.2, S. 70). [Lokale Modelle](../../../local/nvidia/arsdk/features/nvarfaceexpressions/models/) · [Gemeinsames Modellverzeichnis](../../../local/nvidia/arsdk/lib/models/) · [Paketmanifest, Z. 1](../../../local/nvidia/arsdk/features/nvarfaceexpressions/nvARFaceExpressions_dependencies.txt#L1) · [Changelog, Z. 150–158](../../../local/nvidia/arsdk/Changelog.txt#L150-L158)
- Mit `Input(Landmarks)` kann der Lauf bereits berechnete `NvAR_Point2f` aus Landmark Detection verwenden. Der Guide zeigt diesen Pfad ohne Eingabebild oder erneute Gesichtserkennung. Eine externe Box allein ist kein dokumentierter Eingang. `Output(BoundingBoxes)` beschreibt die intern ermittelte Box und ist für den Bildpfad vorgesehen (Guide 1.2.0, § 3.3.7 und § 3.4.6.1–3.4.6.2, S. 49–52 und 70–71). [Lokales Übergabebeispiel, Z. 889–918](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#facial-expression-estimation-for-static-frames-images) · [Punkt-ABI, Z. 93–95](../../../local/nvidia/arsdk/include/nvAR_defs.h#L93-L95)
- Für den gemeinsamen Punktpuffer müssen Punktzahl, Layout und Gesicht übereinstimmen. Die Pufferanforderung bei 68 Punkten bleibt offen. Der Guide zeigt Einzelgesicht-Ausgabe und dokumentiert weder Stapel mehrerer Gesichter noch, welche Abhängigkeiten bei einem reinen Landmark-Lauf zur Ladezeit entfallen.

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Mode` | `QComboBox` „Erkennungsmodus“ | „Performance“ (`0`) oder „Qualität“ (`1`, SDK-Standard). Nur bei interner Landmark-Erkennung anbieten. |
| `Temporal` | `QCheckBox` je Option in der Gruppe „Zeitliche Verarbeitung“ | „Gesichtsrahmen glätten“ (`0x001`), „Gesichtspunkte glätten“ (`0x002`), „Kopfrotation glätten“ (`0x004`), „Mimik glätten“ (`0x010`), „Blick-Mimik glätten“ (`0x020`) und „Augen- und Mundschluss verstärken“ (`0x100`). SDK-Standard `0x037` aktiviert die ersten fünf Optionen. Alle aus ergibt `0`. |
| `PoseMode`, `Input(CameraIntrinsicParams)`, `Output(PoseTranslation)` | `QComboBox` „Kopfpose“ | „Nur Drehung (3DoF)“ (`0`, SDK-Standard) oder „Drehung und Position (6DoF)“ (`1`). Kamera-Intrinsik aus der Integration übernehmen. Translation in Zentimetern nur für 6DoF anzeigen. |
| `EnableCheekPuff` | `QCheckBox` „Aufgeblasene Wangen (experimentell)“ | Ein setzt das Flag auf `1`. Option erst nach Prüfung des SDK-Aufrufs anbieten. |
| `Landmarks_Size`, `LandmarksConfidence_Size`, `BoundingBoxesConfidence_Size` | Intern, `QLabel` „Gesichtspunkte“ bei externer Quelle | Punktzahl und Layout vom Eingang übernehmen. 68 Punkte erst nach Klärung der Pufferanforderung zulassen. Optionale Konfidenzpuffer passend zur SDK-Größe binden. |
| `ExpressionCount`, `ExpressionCoefficients`, `Pose`, `Landmarks`, `BoundingBoxes`, `LandmarksConfidence`, `BoundingBoxesConfidence` | Diagnose mit `QTableView` „Mimik-Koeffizienten“ und Vorschau-Overlay „Gesichtspunkte und Rahmen“ | Anzahl aus dem geladenen Modell abfragen und Koeffizienten in SDK-Reihenfolge als Rohwerte zeigen. Optionale Konfidenzen als Rohwerte und Kopfrotation als Quaternion anzeigen. Rahmen nur für den Bildpfad. |
| `FeatureDescription`, `ModelDir`, `CUDAStream`, `Image`, Eingabe `Landmarks`, Ausgabepuffer | Intern | Bild oder externe Punkte aus der Effektkette übernehmen. Modellverzeichnis, Stream und Puffer an die Verarbeitung binden. |

[Bedienkonzept](../bedienkonzept.md)
