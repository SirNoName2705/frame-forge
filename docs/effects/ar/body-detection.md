# Body Detection

**SDK-ID** `BodyDetection` · lokales Paket `nvarbodydetection`. [Feature-Header, Z. 16–18](../../../local/nvidia/arsdk/features/nvarbodydetection/include/nvARBodyDetection.h#L16-L18)

Lokalisiert Personen im Bild. `FullBodyOnly` schaltet zwischen Ganzkörpererkennung und der Erkennung von Ganz- und Oberkörpern um. [Parameter, Z. 968–1059](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#body-detection-property-values)

| Richtung | Daten |
|---|---|
| Eingang | 8-Bit-BGR-Bild im CUDA-Puffer |
| Ausgang | Personenrahmen als `NvAR_BBoxes`, optional ein Konfidenzwert je Rahmen |

[Datenstrukturen, Z. 53–61](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L61)

## Runde 2 · Parameter

| Bedienwert | SDK-Konfiguration | Werte und Standard |
|---|---|---|
| Körperausschnitt | `Config(FullBodyOnly)`, U32 | `1` Ganzkörper (Standard), `0` Ganz- und Oberkörper |
| Zeitliche Optimierung | `Config(Temporal)`, U32 | `0` aus, `1` an. Standard unbekannt |

Technisch setzt der Aufrufer `Config(ModelDir)` (String mit TensorRT-Modellverzeichnis) und `Config(CUDAStream)` (`CUstream`). `Config(FeatureDescription)` ist ein schreibgeschützter String. [AR 1.2.0, § 3.3.4, S. 44–45](../README.md#quellen-und-nächste-runden) · [Lokale Parametertabelle, Z. 971–1011](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#L971-L1011)

`Input(Image)` bindet ein vom Aufrufer bereitgestelltes, gepacktes BGR-U8-Bild als `NvCVImage` im CUDA-Speicher. Für `Output(BoundingBoxes)` stellt der Aufrufer ein `NvAR_Rect[]` bereit und setzt `NvAR_BBoxes.max_boxes` auf dessen Kapazität. Das SDK liefert die Treffermenge in `num_boxes`. Beide Zähler sind `uint8_t`, daher sind bis zu 255 Plätze darstellbar. Ein SDK-Limit ist offen. Die vier `float`-Felder `x, y, width, height` bezeichnen die obere linke Ecke und die Abmessungen in Pixeln. `Output(BoundingBoxesConfidence)` ist ein optionaler F32-Puffer mit einem Wert pro Rahmen. Der Wertebereich der Konfidenz ist offen. [Header, Z. 53–61](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L61) · [Rechteckfelder, Z. 674–689](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Reference/structures.html#L674-L689) · [AR 1.2.0, § 3.3.4 und § 3.4.4.1, S. 44–45 und 63](../README.md#quellen-und-nächste-runden)

## Runde 3 · Weitergabe der Personenrahmen

Das lokale Modellmanifest führt `peoplenet_fullupperbody_fp16` und `peoplenettxv2_fp16`. Das Abhängigkeitsmanifest ist leer. Ein Lauf liefert die Rahmen im Koordinatensystem des BGR-U8-Eingangs. Die Zuordnung der Modellnamen zu den Einstellungen ist offen. [Modellmanifest, Z. 1](../../../local/nvidia/arsdk/features/nvarbodydetection/nvARBodyDetection_models.txt#L1) · [Abhängigkeitsmanifest](../../../local/nvidia/arsdk/features/nvarbodydetection/nvARBodyDetection_dependencies.txt)

- **Legacy-Pose** übernimmt das `NvAR_BBoxes`-Objekt direkt als `Input(BoundingBoxes)`. Die Boxen müssen zum gleichen Bild passen und die Anzahl muss laut Tabelle `BatchSize` entsprechen. Liefert der Detektor mehr Boxen, wählt der Aufrufer die passende Teilmenge. SDK-Auswahl und Sortierung sind offen. [AR 1.2.0, § 3.3.5 und § 3.4.4.1–2, S. 47 und 63–65](../README.md#quellen-und-nächste-runden) · [Legacy-Pose](body-pose-estimation.md)
- **Neue 3D-Pose** benötigt `NvAR_TrackingBBoxes` mit stabiler ID pro Körper. Der Detektor enthält nur Rechtecke. Für mehrere Frames muss der Aufrufer die Rechtecke einem vorgelagerten Tracker zuführen und je Person ID und Box zusammen übergeben. `Config(Temporal)` optimiert die Erkennung über Frames. Eine Tracking-ID ist im Ausgangstyp nicht vorhanden. [Header, Z. 53–72](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L72) · [AR 1.2.0, § 3.4.5, S. 67–69](../README.md#quellen-und-nächste-runden) · [Neue 3D-Pose](body-pose-3d.md)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `FullBodyOnly` | `QComboBox` „Körperausschnitt“ | „Ganzkörper“ (SDK-Standard, `1`) oder „Ganz- und Oberkörper“ (`0`). |
| `Temporal` | `QCheckBox` „Erkennung über mehrere Bilder optimieren“ | Aus (`0`) oder an (`1`). SDK-Standard ist offen. |
| `ModelDir`, `CUDAStream`, `FeatureDescription`, Bild- und Rahmenpuffer | Intern | Modellverzeichnis, CUDA-Ausführung und Pufferkapazität aus der Pipeline übernehmen. |
| Personenrahmen und optionale Konfidenzen | Vorschau-Overlay und `QLabel` „Erkannte Personen“ | Rahmen im passenden Bild anzeigen, Personenzahl aus `num_boxes` lesen. Konfidenzwerte nur bei gebundener Ausgabe anzeigen. |

[Bedienkonzept](../bedienkonzept.md)
