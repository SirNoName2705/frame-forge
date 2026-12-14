# 3D Body Pose Estimation · neues Verfahren

**SDK-Selektor** `NvAR_Feature_3DBodyPoseEstimation` aus `nvAR3DBodyPoseEstimation.h` laut Guide. Dieser Header fehlt im lokalen Bestand. Der Stringwert und der Paketname sind offen. Der lokale Legacy-Header definiert `NvAR_Feature_BodyPoseEstimation` mit Stringwert `BodyPoseEstimation`. [AR 1.2.0, § 3.4.5, S. 67–69](../README.md#quellen-und-nächste-runden) · [Legacy-Header, Z. 16–18](../../../local/nvidia/arsdk/features/nvarbodyposeestimation/include/nvARBodyPoseEstimation.h#L16-L18) · [Changelog, Z. 7–15](../../../local/nvidia/arsdk/Changelog.txt#L7-L15)

Das Verfahren schätzt die Körperpose für pro Frame angelieferte Tracking-Boxen mit stabilen IDs. Die Linux-Beispielanwendung kann die Boxen aus einer frameindizierten Datei lesen oder per Body Detection erzeugen. [AR 1.2.0, § 3.4.5, S. 67–69](../README.md#quellen-und-nächste-runden) · [Changelog, Z. 11–14](../../../local/nvidia/arsdk/Changelog.txt#L11-L14)

## Runde 2 · Parameter

| Möglicher Bedienwert | SDK-Konfiguration | Werte und Standard |
|---|---|---|
| Ausgabemodus | `Config(Mode)`, U32 | `0` (`NVAR_3DBODYPOSE_MODE_2D`) für 2D, `1` (`NVAR_3DBODYPOSE_MODE_3D`) für 2D und 3D (Standard) |
| Kontaktstabilisierung | `Config(EnableContact)`, U32 | `0` aus, `1` an (Standard). Nur im 3D-Modus. Vor `NvAR_Load` setzen. Bei bewegter Kamera kann sie deaktiviert werden |

Technisch setzt der Aufrufer `Config(ModelDir)` (String mit TensorRT-Modellverzeichnis) und `Config(CUDAStream)` (`CUstream`) vor dem Laden. `Config(FeatureDescription)` ist ein String. `Config(MaxBoxesPerFrame)` und `Config(NumKeyPoints)` sind schreibgeschützte U32-Werte. Die Boxengrenze zur Laufzeit abfragen. Die Zahl der öffentlich zugänglichen SOMA-Gelenkpunkte beträgt aktuell 77. [AR 1.2.0, § 3.3.6 und Anhang B § 6.3, S. 48–49 und 136–137](../README.md#quellen-und-nächste-runden)

`Input(Image)` bindet ein gepacktes BGR-U8-Bild (`NvCVImage` im CUDA-Speicher), `Input(TrackingBoundingBoxes)` eine `NvAR_TrackingBBoxes` mit U16-Tracking-ID je Körper. Optional überschreibt `Input(FocalLength)` (F32, Pixel) die aus der Bildgröße berechnete Brennweite. Ungesetzt oder `0` aktiviert die Berechnung. `Input(Flush)` (U32) akzeptiert `0` für normale Verarbeitung und `1` zum Leeren der ausstehenden Ausgaben am Streamende. [AR 1.2.0, § 3.3.6 und § 3.4.5, S. 48–49 und 67–69](../README.md#quellen-und-nächste-runden) · [Header, Z. 63–72](../../../local/nvidia/arsdk/include/nvAR_defs.h#L63-L72)

| Ausgabe | Typ, Größe und Bedingung |
|---|---|
| `Output(Ready)`, `Output(StreamFlushed)` | U32, schreibgeschützt. `1` signalisiert gültige Ausgabe bzw. Ende des Leerens |
| `Output(NumBodies)`, `Output(TrackingBoundingBoxes)` | U32, schreibgeschützt bzw. `NvAR_TrackingBBoxes` mit Puffer für `MaxBoxesPerFrame`. Bei `Ready=1` gehören Zahl und IDs zum selben Ausgabeframe |
| `Output(KeyPoints)`, `Output(KeyPointsConfidence)` | `NvAR_Point2f[]` mit Pixelkoordinaten im Gesamtbild bzw. `float[]` mit Konfidenzen. Je mindestens `MaxBoxesPerFrame × NumKeyPoints` Elemente |
| `Output(KeyPoints3D)`, `Output(RestPose)` | Je `NvAR_Point3f[]` mit mindestens `MaxBoxesPerFrame × NumKeyPoints` Elementen. Nur 3D. Posenpunkte in Kamerakoordinaten, Referenzpunkte root-relativ in SDK-Direct-Rest-Basis. Beide in Metern |
| `Output(RootPose)` | `NvAR_Transform3f[MaxBoxesPerFrame]`. Nur 3D. Rotation bildet aus der Direct-Rest-Basis auf das Kamerasystem ab, Translation in Metern |
| `Output(JointRotations)` | `NvAR_Quaternion[]` mit lokalen XYZW-Rotationen in Direct-Rest-Basis, mindestens `MaxBoxesPerFrame × NumKeyPoints`. Nur 3D. `Output(JointAngles)` ist ein Alias |

Die 3D-Ausgabe ist verzögert. Konkrete Startlatenz und Wertebereich der Konfidenzen sind offen. Punktpuffer sind nach Körper und dann nach Gelenk angeordnet. [AR 1.2.0, § 3.3.6, § 3.4.5 und Anhang B § 6.3.1, S. 48–49, 67–69 und 137](../README.md#quellen-und-nächste-runden)

## Runde 3 · Tracking, Zeitsynchronisation und Rig

- Pro Frame denselben BGR-U8-Bildraum für Detektion, Tracking und Pose verwenden. Eine vorgelagerte Stufe liefert `NvAR_TrackingBBoxes` mit stabilen U16-IDs. Body Detection liefert `NvAR_BBoxes` mit Rechtecken. Eine Zuordnung über Frames ist daher zusätzlich nötig. Die Legacy-Pose liefert bei Mehrpersonen-Tracking einen typgleichen Rahmenpuffer. Der Guide bestätigt keine solche Kombination und macht keine Aussage zur Güte dieser IDs als Input des neuen Verfahrens. [Header, Z. 53–72](../../../local/nvidia/arsdk/include/nvAR_defs.h#L53-L72) · [AR 1.2.0, § 3.4.4.3–3.4.5, S. 66–69](../README.md#quellen-und-nächste-runden)
- Bei 3D-Inferenz über mehrere Frames wirken instabile Boxen oder vertauschte IDs auf den ganzen verarbeiteten Abschnitt. Bei `Ready=1` gehören alle berechneten Punkte und die **ausgegebenen** Boxen zum selben Frame. Ein Overlay muss das zugehörige Bild bis zur verzögerten Ausgabe vorhalten. Am Streamende `Flush=1` setzen und bis `StreamFlushed=1` weiter aufrufen. Der Guide spezifiziert keine numerische Frame-ID in den Ausgaben. [AR 1.2.0, § 3.3.6 und § 3.4.5, S. 48–49 und 67–69](../README.md#quellen-und-nächste-runden)
- Die 2D-Punkte liegen bereits in Pixelkoordinaten für ein Overlay vor. Für Avatar-Retargeting beschreibt der Guide SOMA-77, die Direct-Rest-Basis und die Umrechnung auf die T-Pose-Basis. Für die Visualisierung des SOMA-X-Rigs verweist er auf `SOMA_template_rig.usda` und weitere Rig-Assets. Der lokale Paketname und die TensorRT-Modelldateien des neuen SDK-Features bleiben offen. [AR 1.2.0, Anhang B § 6.3–6.3.3, S. 136–139](../README.md#quellen-und-nächste-runden)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| Verfügbarkeit | `QLabel` „Lokal nicht verfügbar“ | Effekt erst freigeben, wenn SDK-Feature und Modelle lokal verfügbar sind und stabile Tracking-IDs eingespeist werden können. |
| `Mode` | `QComboBox` „Ausgabe“ | „2D“ (`0`) oder „2D und 3D“ (`1`, SDK-Standard). Eignung für die Live-Vorschau nach einer Latenzmessung bewerten. |
| `EnableContact` | `QCheckBox` „Bodenkontakt stabilisieren“ | Nur bei „2D und 3D“ zeigen. SDK-Standard an (`1)). Bei bewegter Kamera abschaltbar. Änderung vor dem Laden übernehmen. |
| `FocalLength` | `QDoubleSpinBox` „Brennweite“ unter „Erweitert“ | Suffix „px“, Sonderwert „Automatisch“ bei `0`. Bei positivem Wert die berechnete Brennweite überschreiben. |
| `ModelDir`, `CUDAStream`, `FeatureDescription`, Pufferkonfiguration, Bild, Tracking-Boxen und `Flush` | Intern | Tracking-IDs und Bild gemeinsam zuführen, Puffer mit `MaxBoxesPerFrame` und `NumKeyPoints` dimensionieren. Ausstehende Ausgaben am Streamende abrufen. |
| `Ready`, `StreamFlushed`, `NumBodies`, Tracking-Boxen, Punkte, Konfidenzen und 3D-Posen | Vorschau-Overlay und schreibgeschützte Diagnose | Bei `Ready=1` Personen und 2D-Skelett im zugehörigen Bild anzeigen. 3D-Positionen in Metern und Rotationen nur im 3D-Modus ausgeben. |

[Bedienkonzept](../bedienkonzept.md)
