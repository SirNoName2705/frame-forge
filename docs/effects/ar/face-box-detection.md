# Face Box Detection

**SDK-ID** `FaceBoxDetection` · lokales Paket `nvarfaceboxdetection`. `NvAR_Feature_FaceDetection` ist ein Alias für dieselbe ID. [Feature-Header, Z. 16–19](../../../local/nvidia/arsdk/features/nvarfaceboxdetection/include/nvARFaceBoxDetection.h#L16-L19)

Findet Gesichter im Bild und kann ein Gesicht über aufeinanderfolgende Frames verfolgen. [Anwendung, Z. 364–398](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#face-detection-and-tracking)

| Richtung | Daten |
|---|---|
| Eingang | 8-Bit-BGR-Bild im CUDA-Puffer |
| Ausgang | Gesichtsrahmen als `NvAR_BBoxes`, optional ein Konfidenzwert je Rahmen |

## SDK-Parameter

Grundlage für Linux ist der NVIDIA AR SDK User Guide 1.2.0, § 3.3.1 (S. 36–37) und § 3.4.1 (S. 58–59). Die verlinkten Stellen im lokalen Guide 1.1.0.1 geben dieselben Linux-Parameter an.

| SDK-Parameter | Typ | Werte, Standard und Bedingungen |
|---|---|---|
| `Config(Temporal)` | `U32` | `0` für unabhängige Frames, `1` für zeitliches Tracking. Bei `1` verfolgt das SDK das anfänglich größte Gesicht und liefert höchstens eine Box. SDK-Standard unbekannt. [Guide, Z. 394–400](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-face-tracking-configuration) · [Ablauf, Z. 388–393](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#face-tracking-for-temporal-frames-videos) |
| `Config(FeatureDescription)`, `Config(CUDAStream)`, `Config(ModelDir)` | `String`, `CUstream`, `String` | Beschreibung vom SDK, Stream und TensorRT-Modellverzeichnis von der Anwendung. Standards für Stream und Verzeichnis unbekannt. [Guide, Z. 368–392](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-face-tracking-configuration) |
| `Input(Image)` | `NvCVImage` | 8-Bit-BGR, interleaved, im CUDA-Puffer. Von der Anwendung belegt. [Guide, Z. 406–419](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-face-tracking-input) |
| `Output(BoundingBoxes)`, `Output(BoundingBoxesConfidence)` | `NvAR_BBoxes`, optional `float[]` | Anwendung stellt die Puffer bereit. Bei angeforderter Konfidenz je zurückgegebener Box ein Wert. Wertebereich und Schwellenwert unbekannt. [Guide, Z. 423–447](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-face-tracking-output) |

`NvAR_BBoxes.boxes` zeigt auf den durch die Anwendung reservierten Puffer. `max_boxes` ist dessen Kapazität, `num_boxes` die Ergebnisanzahl. Beide Felder sind `uint8_t` (darstellbar 0–255). Der Guide zeigt Kapazität 25 als Beispiel. SDK-Obergrenze bei `Temporal=0`, Verhalten bei zu kleinem Puffer sowie Statuscode und Pufferinhalt ohne Treffer sind unbekannt. `NvAR_Rect` enthält `float x, y, width, height` in Bildpixeln, wobei `x, y` die linke obere Ecke der Box bezeichnen. [ABI, Z. 53–61](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L61) · [Box-Puffer, Z. 368–400](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Reference/structures.html#nvar-bboxes) · [Rechteck, Z. 662–696](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Reference/structures.html#nvar-rect) · [Beispiel, Z. 367–385](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#face-detection-for-static-frames-images)

**Bedienwert für FrameForge** · Zeitliches Tracking ein oder aus. CUDA-Stream, Modellpfad und Pufferkapazität sind technische Integrationswerte.

## Modelle und Weitergabe

- Das lokale Feature enthält die TensorRT-Pakete `face_detection_multiprofile_89.engine.trtpkg` und `face_and_landmark_detector_119_fp32_89.engine.trtpkg`. Das Abhängigkeitsmanifest führt keine weiteren Feature-Pakete auf. Die genaue Auswahl des Modellpakets durch das SDK ist unbekannt. [Lokale Modelle](../../../local/nvidia/arsdk/features/nvarfaceboxdetection/models/) · [Paketmanifest](../../../local/nvidia/arsdk/features/nvarfaceboxdetection/nvARFaceBoxDetection_dependencies.txt)
- Landmark Detection kann dasselbe CPU-Objekt `NvAR_BBoxes` als `Input(BoundingBoxes)` übernehmen. Den Box-Puffer bis zum Ende der Verarbeitung gültig halten und in beiden Stufen denselben GPU-Frame mit demselben Bildausschnitt verwenden. Mit aktiviertem `Temporal` steht höchstens das verfolgte Gesicht für die Übergabe bereit (Guide 1.2.0, § 3.4.1.2–3.4.2.1, S. 59). Der Typ enthält Boxen und Zähler, keine Tracking-IDs. [Lokales Übergabebeispiel, Z. 412–420](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#landmark-detection-for-static-frames-images) · [Box-ABI, Z. 53–72](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L72)
- Face Expressions und Gaze Redirection führen keine externe `Input(BoundingBoxes)`-Schnittstelle auf. Übergabe an diese Stufen ist über die von Landmark Detection ermittelten Punkte dokumentiert. Siehe Guide 1.2.0, § 3.3.3 und § 3.3.7. [Lokale Parametertabellen, Z. 841–876 und 1403–1442](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#eye-contact-property-values)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `Temporal` | `QCheckBox` „Gesicht verfolgen“ | Aus (`0`): jeden Frame einzeln auswerten. Ein (`1`): anfänglich größtes Gesicht verfolgen, höchstens eine Box pro Frame. |
| `BoundingBoxes`, `BoundingBoxesConfidence` | Vorschau-Overlay „Gesichtsrahmen“, optional Rohwert je Rahmen in der Diagnose | Rahmen in Bildpixeln ausgeben. Konfidenz nur bei gebundenem Ergebnispuffer anzeigen. |
| `FeatureDescription`, `CUDAStream`, `ModelDir`, `Image`, Box-Puffer | Intern | SDK-Beschreibung für die Diagnose abrufen. Anwendung bindet CUDA-Stream, Modellverzeichnis, Bild und Puffer einschließlich Kapazität. |

[Bedienkonzept](../bedienkonzept.md)
