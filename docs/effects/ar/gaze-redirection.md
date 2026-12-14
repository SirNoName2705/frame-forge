# Gaze Redirection / Eye Contact

**SDK-ID** `GazeRedirection` · lokales Paket `nvargazeredirection`. [Feature-Header, Z. 16–18](../../../local/nvidia/arsdk/features/nvargazeredirection/include/nvARGazeRedirection.h#L16-L18)

Schätzt die Blickrichtung und kann den Blick im Bild zur Kamera lenken. SDK 1.2.0.0 nennt `MultiPerson` für bis zu acht Gesichter je Stream. Standardmäßig verarbeitet es weiterhin das größte Gesicht. [Anwendung, Z. 500–591](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#eye-contact) · [Changelog, Z. 19–22](../../../local/nvidia/arsdk/Changelog.txt#L19-L22)

| Richtung | Daten |
|---|---|
| Eingang | 8-Bit-BGR-Bild im CUDA-Puffer, optional Gesichtspunkte |
| Ausgang | Blickwinkel, optional Kopfpose und weitere Gesichtsdaten. Bei aktivierter Korrektur zusätzlich das veränderte Bild |

## SDK-Parameter

Grundlage für Linux ist der NVIDIA AR SDK User Guide 1.2.0, § 3.1.5.1, § 3.3.3 (S. 40–43) und § 3.4.3 (S. 60–63). Die Konfigurationstabelle im PDF bricht nach `LookAwayIntervalMin` ab. Die danach folgenden Intervall- und Winkelgrenzen stehen im lokalen Guide 1.1.0.1. [Lokale Konfiguration, Z. 604–835](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-eye-contact-configuration-properties)

| SDK-Parameter | Typ | Werte, Standard und Bedingungen |
|---|---|---|
| `Config(GazeRedirect)` | Bool, per `NvAR_SetU32` | `0` nur Schätzung, `1` Schätzung und Bildkorrektur (Standard). Bei `1` einen gleich großen Ausgabebildpuffer bereitstellen. [Standard, Z. 658–663](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/features.html#configuration-properties) |
| `Config(MultiPerson)` | Flag, FrameForge verwendet `NvAR_SetU32` | `0` für Einzelperson, `1` für bis zu acht Gesichter je Stream (§ 3.4.3.5 und Changelog). Standard ist Einzelperson mit dem größten Gesicht. Pufferlayout, Gesichtsreihenfolge und Wechselwirkungen mit `Temporal` unbekannt. [Changelog, Z. 19–22](../../../local/nvidia/arsdk/Changelog.txt#L19-L22) · [FrameForge, Z. 145–149](../../../src/frame_forge/effects/eye_contact.py#L145-L149) |
| `Config(Temporal)` | `U32` | `0` aus, `1` zeitliche Landmark-Optimierung. Standard unbekannt. |
| `Config(DetectClosure)` | Flag | Erkennung geschlossener und verdeckter Augen. Standard ein. API-Typ unbekannt. |
| `Config(EyeSizeSensitivity)` | `U32` | `2–5`, von kleinerer zu größerer korrigierter Augenregion. Standard unbekannt. |
| `Config(UseCudaGraph)` | Bool laut Guide | CUDA-Graphen zur Optimierung, Standard aus. |
| `Config(EnableLookAway)` | Bool laut Guide | `0` aus (Standard), `1` zufälliges Abwenden des Blicks während der Korrektur. |
| `Config(LookAwayOffsetMax)` | `U32` | `0–10°`, Standard `5°`. Beim Abwenden zufälliger Zusatzwinkel von `−x°` bis `+x°`. |
| `Config(LookAwayIntervalMin)`, `Config(LookAwayIntervalRange)` | jeweils `U32` | Je `1–600` Frames, Standard `100` bzw. `250`. Intervall zwischen Abwendungen von `Min` bis `Min + Range`. Nur bei aktiviertem `EnableLookAway`. [Changelog, Z. 131–136](../../../local/nvidia/arsdk/Changelog.txt#L131-L136) |
| `Config(BatchSize)` | `U32` | Maximal `1` laut Parametertabelle, Standard unbekannt. Pufferformeln mit `BatchSize` beschreiben den dokumentierten Einzelgesicht-Pfad. |
| `Config(Landmarks_Size)`, `Config(LandmarksConfidence_Size)` | jeweils `U32` | Je `68` oder `126`. Standards unbekannt. |
| `Config(FeatureDescription)`, `Config(ModelDir)` | jeweils `String` | Beschreibung vom SDK, Verzeichnis der TensorRT-Pakete von der Anwendung. SDK-Standard für den Pfad unbekannt. |

Alle folgenden `Config`-Werte sind optionale `F32` in Grad von `10,0` bis `35,0`. Bis `Low` erfolgt die Korrektur zur Kamera. Zwischen `Low` und `High` geht der korrigierte Blick zur geschätzten Blickrichtung über. Ab `High` bleibt die geschätzte Blickrichtung erhalten. Je Paar wird `High > Low` erwartet. [Lokale Grenzwerte, Z. 718–835](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#ar-sdk-architecture-properties-eye-contact-configuration-properties)

| Bewegung | Low und Standard | High und Standard |
|---|---|---|
| Blick vertikal (Pitch) | `GazePitchThresholdLow` · 20° | `GazePitchThresholdHigh` · 30° |
| Blick horizontal (Yaw) | `GazeYawThresholdLow` · 20° | `GazeYawThresholdHigh` · 30° |
| Kopf vertikal (Pitch) | `HeadPitchThresholdLow` · 15° | `HeadPitchThresholdHigh` · 25° |
| Kopf horizontal (Yaw) | `HeadYawThresholdLow` · 25° | `HeadYawThresholdHigh` · 30° |

| SDK-Parameter | Typ und Puffer im Einzelgesicht-Modus |
|---|---|
| `Input(Image)`, `Output(Image)` | `NvCVImage`. Eingabe als interleaved 8-Bit-BGR im CUDA-Puffer. Bei Korrektur auch einen gleich großen Ausgabepuffer binden. |
| `Input(Width)`, `Input(Height)` | Ganzzahlen in Pixeln. Pflicht bei Eingabe externer Landmarks unbekannt. |
| `Input(Landmarks)` | Optionales `NvAR_Point2f[Landmarks_Size]`. Ohne Punkte ist ein Eingabebild erforderlich. |
| `Output(OutputGazeVector)` | `float[2]` für Pitch und Yaw in Radiant. In beiden gezeigten Modi binden. |
| `Output(Landmarks)`, `Output(LandmarksConfidence)` | Optional `NvAR_Point2f[Landmarks_Size]` bzw. `float[LandmarksConfidence_Size]`. Konfidenz-Wertebereich unbekannt. |
| `Output(BoundingBoxes)`, `Output(HeadPose)` | Optional `NvAR_BBoxes` für das intern erkannte Gesicht bzw. ein `NvAR_Quaternion` (OpenGL, x nach Kamerarechts, y nach oben, z zur Kamera). |
| `Output(OutputHeadTranslation)`, `Output(GazeDirection)` | Optional `float[3]` für Kopftranslation (Einheit unbekannt) bzw. zwei `NvAR_Point3f`: Mittelpunkt zwischen den Augen und Blick-Einheitsvektor. |
| `Output(GazeOutputLandmarks)` | Augenpunkte laut älterem Changelog. Typ und Pufferlänge für 1.2.0 unbekannt. [Changelog, Z. 192–194](../../../local/nvidia/arsdk/Changelog.txt#L192-L194) |

[Lokaler Guide zu Ein- und Ausgabe, Z. 841–965](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#eye-contact-property-values) · [Ablauf, Z. 514–589](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#eye-contact)

**Bedienwerte für FrameForge** · Schätzung oder Korrektur, Einzel- oder Mehrperson, Korrekturgrenzen, Augenregion, Erkennung geschlossener Augen und gelegentliches Abwenden. CUDA-Graphen, Modellpfad und Puffer sind Integrationswerte.

## Modelle und Weitergabe

- Lokal liegen Encoder und Decoder `gazeredir_{encoder,decoder}_fp16_multiprofile_89.engine.trtpkg`. Das Paketmanifest deklariert Face Box Detection und Landmark Detection. FrameForge verwendet das gemeinsame SDK-Modellverzeichnis `lib/models/` und konfiguriert 68 Punkte im Einzelgesicht-Modus. Welche Modellpakete beim Einspeisen externer Landmarks zur Ladezeit entfallen, ist offen. [Lokale Modelle](../../../local/nvidia/arsdk/features/nvargazeredirection/models/) · [Modellindex, Z. 13–20](../../../local/nvidia/arsdk/lib/models/models.json#L13-L20) · [Paketmanifest, Z. 1](../../../local/nvidia/arsdk/features/nvargazeredirection/nvARGazeRedirection_dependencies.txt#L1) · [FrameForge, Z. 109–120 und 138–149](../../../src/frame_forge/effects/eye_contact.py#L138-L149)
- `Input(Landmarks)` akzeptiert das CPU-Array `NvAR_Point2f[Landmarks_Size]` aus Landmark Detection. Bei der Bildkorrektur müssen Punktkoordinaten, gewähltes Gesicht und Frame zum GPU-Eingabebild passen. Das SDK schreibt die Korrektur in ein gleich großes `Output(Image)`. Der Guide zeigt keinen Aufruf mit externen Landmarks. Ob externe Punkte bei gleichzeitig gebundenem Bild die interne Gesichtserkennung sicher überspringen, ist offen. Externe Boxen sind in der Eye-Contact-Eingabetabelle nicht vorgesehen (Guide 1.2.0, § 3.3.3 und § 3.4.3.2, S. 42 und 62). [Lokale Eingabetabelle, Z. 841–876](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/properties.html#eye-contact-property-values) · [Punkt-ABI, Z. 93–95](../../../local/nvidia/arsdk/include/nvAR_defs.h#L93-L95)
- Für `MultiPerson=1` sind externe Punktpuffer für mehrere Gesichter, Zuordnung der Gesichtsausgaben und zusätzliche Anforderungen an die lokalen Modelle nicht dokumentiert. Das Changelog benennt separate Varianten für den Triton-Backendpfad. [Changelog, Z. 19–22](../../../local/nvidia/arsdk/Changelog.txt#L19-L22)

## UI-Vorschlag

Die Tabelle nennt die Standardwerte der Presets, die Grenzen der vorhandenen Oberfläche und die von FrameForge gesetzten SDK-Werte. Die Bedienelemente für weitere SDK-Modi und Parameter sind Vorschläge. [Preset-Felder und Validierung](../../../src/frame_forge/presets.py#L231-L269) · [Vorhandene Oberfläche](../../../src/frame_forge/ui/main_window.py#L615-L656) · [Werte der SDK-Sitzung](../../../src/frame_forge/effects/eye_contact.py#L138-L190)

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `eye_contact_enabled` (FrameForge) | `QCheckBox` „Augenkontakt“ | Aktiviert die Effektstufe. Preset-Standard aus. |
| `GazeRedirect` | `QComboBox` „Betriebsart“ | „Nur Blickrichtung messen“ (`0`) oder „Blickrichtung korrigieren“ (`1`, SDK-Standard und aktueller FrameForge-Pfad). Bei Korrektur gleich großen Bildpuffer binden. Korrekturregler nur in diesem Modus aktivieren. |
| `eye_contact_alpha` (FrameForge) | `QSlider` „Stärke der Blickkorrektur“ mit Prozentanzeige | `0–100 %` auf Alpha `0,0–1,0` abbilden. Steuert die Mischung von Original und Korrektur. Preset-Standard `100 %`. |
| `MultiPerson` | `QComboBox` „Gesichter“ | „Größtes Gesicht“ (`0`, SDK-Standard) oder „Bis zu 8 Gesichter“ (`1`). Mehrpersonenmodus erst nach Prüfung der lokalen Modelle, Ausgabepuffer, Tracking-Wechselwirkungen und Live-Bildrate freigeben. |
| `Temporal` | `QCheckBox` „Gesichtspunkte zeitlich stabilisieren“ | Aus (`0`) oder ein (`1`) gemäß Guide. Übernahme des aktuellen FrameForge-Werts `0xFFFFFFFF` bei einem Wechsel der Einstellung vorab prüfen. |
| `DetectClosure` | `QCheckBox` „Geschlossene oder verdeckte Augen erkennen“ | SDK-Standard ein. Bedienelement nach Prüfung des SDK-Aufrufs anbieten. |
| `EyeSizeSensitivity`, `eye_size_sensitivity` (FrameForge) | `QSpinBox` „Größe der korrigierten Augenregion“ | Ganzzahl `2–5`, von kleinerer zu größerer Region. Preset- und Sitzungsstandard `3`. Die Preset-Validierung akzeptiert auch `6`, für das SDK ist `6` undokumentiert. Übernahme des Preset-Werts in die Sitzung ist ein Vorschlag. |
| `EnableLookAway`, `eye_contact_lookaway` (FrameForge) | `QCheckBox` „Natürliches Wegschauen zulassen“ | Aus (`0`, SDK-Standard) oder ein (`1`, Preset-Standard). Vorhandenen Schalter für beide Namen verwenden. Nur bei Blickkorrektur aktiv. |
| `LookAwayOffsetMax` | `QSpinBox` „Maximale Blickabweichung“ | `0–10°`, SDK-Standard `5°`, aktuell in FrameForge `4°`. Abweichung zufällig zwischen `−x°` und `+x°`. Nur bei aktiviertem Wegschauen. |
| `LookAwayIntervalMin`, `LookAwayIntervalRange` | Je eine `QSpinBox` „Kürzester Abstand“ und „Zufallsspanne“ | Je `1–600 Frames`. SDK-Standard `100` und `250`, aktuell `120` und `210` in FrameForge. Abstand zwischen `Min` und `Min + Range`. Nur bei aktiviertem Wegschauen. |
| `GazePitchThresholdLow/High`, `GazeYawThresholdLow/High`, `HeadPitchThresholdLow/High`, `HeadYawThresholdLow/High` | Je zwei `QDoubleSpinBox`-Felder „Übergang beginnt“ und „Korrektur endet“ für „Blick vertikal“, „Blick horizontal“, „Kopf vertikal“ und „Kopf horizontal“ | Je `10,0–35,0°`, oberer Wert immer größer als unterer Wert. SDK-Standardpaare in obiger Reihenfolge `20/30°`, `20/30°`, `15/25°`, `25/30°`. FrameForge verwendet aktuell überall `25/35°`. Nur bei Blickkorrektur. |
| `eye_contact_mic_gate` (FrameForge) | `QCheckBox` „Blickkorrektur beim Sprechen“ | Steuert die Korrekturstärke anhand des Mikrofonpegels. Preset-Standard aus. Quellwahl, Pegelanzeige, Schwelle, Haltezeit und Überblendzeit nur bei aktivem Mikrofon-Gate für die Blickkorrektur zeigen. |
| `eye_contact_mic_source` (FrameForge) | `QComboBox` „Mikrofon“ mit `QPushButton` „Mikrofone aktualisieren“ | „Standardmikrofon des Systems“ (leerer Preset-Wert) oder eine erkannte PipeWire-Quelle wählen. |
| `eye_contact_mic_threshold_db` (FrameForge) | `QDoubleSpinBox` „Mikrofonschwelle“ und `QLabel` „Mikrofonpegel“ | Ab der Schwelle gilt das Signal als Sprache. Den Preset-Bereich `−80` bis `0 dB` mit Standard `−38 dB` abbilden. Vorhandener Regler `−70` bis `−10 dB`. Aktuellen Pegel als Anzeige führen. |
| `eye_contact_mic_hold_ms` (FrameForge) | `QSpinBox` „Haltezeit nach dem Sprechen“ | `0–10.000 ms`, Preset-Standard `2.000 ms`. Dauer, für die das Gate nach dem zuletzt erkannten Sprachpegel aktiv bleibt. |
| `eye_contact_mic_ramp_ms` (FrameForge) | `QSpinBox` „Überblendzeit“ | Linearer Übergang zwischen `0 %` und eingestellter Stärke. Den Preset-Bereich `0–5.000 ms` mit Standard `200 ms` abbilden. Vorhandenes Feld `0–2.000 ms`. `0 ms` schaltet direkt um. |
| Ausgabe `Image`, `OutputGazeVector`, `Landmarks`, `LandmarksConfidence`, `BoundingBoxes`, `HeadPose`, `OutputHeadTranslation`, `GazeDirection`, `GazeOutputLandmarks` | Bildvorschau und Diagnoseanzeigen, etwa `QLabel` „Blick vertikal / horizontal“ | Korrigiertes Bild nur bei Korrektur ausgeben. Blickwinkel vom SDK in Radiant, für die Anzeige in Grad umrechnen. Optionale Gesichtsdaten nur bei gültigem Puffer zeigen. Augenpunkte erst nach Klärung ihrer SDK-Pufferform anzeigen. |
| `UseCudaGraph`, `BatchSize`, `Landmarks_Size`, `LandmarksConfidence_Size`, `FeatureDescription`, `ModelDir`, `CUDAStream`, `GPU`, Eingaben `Image`, `Width`, `Height`, `Landmarks`, Ausgabepuffer | Intern | CUDA-Graphen auf Eignung für den gewählten Verarbeitungspfad prüfen. Einzelgesicht-Puffer für `BatchSize=1` binden. Punktzahl passend zum Eingang wählen und externe Gesichtsdaten demselben Frame zuordnen. |

[Bedienkonzept](../bedienkonzept.md)
