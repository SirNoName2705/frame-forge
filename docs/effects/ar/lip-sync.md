# LipSync

**Niedrige Priorität** · im SDK dokumentiert, kein Feature-Ordner oder Feature-Header im lokalen Bestand. Der Paketname `nvarlipsync` steht im lokalen Installer-Guide und im FrameForge-Katalog. Der exakte Selektor für `NvAR_Create` bleibt offen. [Installer-Guide, Z. 84–92](../../../local/nvidia/arsdk/features/README.md#L84-L92) · [FrameForge-Katalog, Z. 297–307](../../../src/frame_forge/models_catalog.py#L297-L307)

Passt Lippen und unteren Gesichtsbereich eines Videos an synchron eingespeistes Audio an. [Anwendung, Z. 992–999](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#lipsync)

| Richtung | Daten |
|---|---|
| Eingang | Videoframes und synchronisierte Audiosamples, optional Sprecherregionen |
| Ausgang | Angepasste Videoframes, optional Angaben zur Aktivierung |

[Regionen und Aktivierung, Z. 1025–1067](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#region-based-lipsync)

## Runde 2 · Parameter

| Möglicher Bedienwert | SDK-Parameter | Werte und Standard |
|---|---|---|
| Modell je Sprache | `Config(Language)`, U32 | `0` generisch (Standard, `lipsync`), `1` Deutsch (`lipsync_DE`), `2` Französisch (`lipsync_FR`), `3` Spanisch (`lipsync_ES`). Vor `NvAR_Load` setzen. Das passende TensorRT-Paket muss in `ModelDir` liegen |
| Kopfbewegung | `Input(HeadMovementSpeed)` | `0` statisch oder langsam (Standard), `1` schnell. Optional, Setzertyp offen |
| Mischung pro Sprecherregion | `Input(LipSyncRegionData)` → `bypass`, F32 | `0` volle Animation, `1` Original, Zwischenwerte mischen. SDK-Standard offen |

[AR 1.2.0, § 3.3.8, § 3.4.7 und § 4.1.17, S. 52–55, 71–74 und 95–96](../README.md#quellen-und-nächste-runden) · [Changelog, Z. 23–26 und 35–37](../../../local/nvidia/arsdk/Changelog.txt#L23-L37)

Technisch setzt der Aufrufer `Config(ModelDir)` (String), `Config(VideoFPS)` (F32, Bereich und Standard offen) und optional `Config(CUDAStream)` (`CUstream`). `Config(FeatureDescription)`, `Config(SampleRate)` (16 kHz), `Config(NumChannels)` (1) und `Config(NumInitialFrames)` (U32, Standard 14) sind schreibgeschützt. `NumInitialFrames` gibt die feste Startlatenz in Eingabeframes an. `Output(Ready)` wird nach jedem Lauf als U32-Puffer mit einem Element geprüft. Ein Wert ungleich null signalisiert ein erzeugtes Bild. [AR 1.2.0, § 3.3.8 und § 3.4.7.4, S. 52–55 und 73–74](../README.md#quellen-und-nächste-runden)

- `Input(Image)` und `Output(Image)` sind gepackte CUDA-`NvCVImage`-Puffer mit gleichem Komponententyp. Dokumentiert sind BGR-U8, BGR-U16, BGRA-U16 und RGBA-U16. Der Guide nennt 360p bis 4K, Gesichtsregionen bis `512 × 512` und Kopfrotation bis ±30° je Achse. Die Eingabeanforderungen empfehlen ein vollständig sichtbares, gut beleuchtetes Gesicht. Der Changelog für 1.2.0.0 nennt verbesserte Teilverdeckung durch Hände und Mikrofone.
- `Input(AudioFrameBuffer)` ist ein CPU-F32-Array mit Werten in `[-1, 1]`, 16 kHz mono. Jede Portion entspricht zeitlich dem Videoframe. Die Länge kann variieren. Jeweils eine sprechende Person und möglichst sauberes Audio.
- Optionales `Input(LipSyncRegionData)` bindet ein `NvAR_LipSyncRegionData` mit einem Regionsarray und U8-Anzahl. Ohne Region wird das gesamte Bild als eine Region behandelt. Eine Region enthält `NvAR_Rect bbox`, U16-Tracking-ID, reservierte S16-Audio-ID, F32-`bypass`, U8-`region_type` (`0` ROI mit Gesichtsdetektion, `1` fertiger Gesichtsrahmen) und U8-`is_speaking` (ungleich null für aktive Region). Maximal eine Region pro Frame wird animiert. Dies ist der dokumentierte Eingang für 1.2.0, der SDK-Guide führt `SpeakerData` als entfallen.
- Optionales `Output(Activation)` bindet `NvAR_LipSyncActivation` mit F32-Feldern für Stärke (`0–1`), Gesichtsmitte und Größe (Pixel).

[AR 1.2.0, § 3.3.8, § 3.4.7 und § 4.1.17–19, S. 52–55, 71–74 und 95–97](../README.md#quellen-und-nächste-runden) · [Changelog, Z. 23–26](../../../local/nvidia/arsdk/Changelog.txt#L23-L26)

## Runde 3 · Sprecherregion, Zielton und Videoausgabe

- Das Linux-Installationspaket heißt `nvarlipsync`. Das ausgewählte Sprachmodell muss im TensorRT-Modellverzeichnis vorhanden sein. Das Paket fehlt im lokalen Bestand. Dateinamen und Paketabhängigkeiten bleiben offen. [Installer-Guide, Z. 84–92](../../../local/nvidia/arsdk/features/README.md#L84-L92) · [AR 1.2.0, § 3.3.8, S. 52–55](../README.md#quellen-und-nächste-runden)
- Ein vorgelagertes Gesichtstracking oder Active Speaker Detection kann Rechteck, persistente ID und Sprechstatus liefern. Die Anwendung formt daraus `NvAR_LipSyncRegionData` und markiert höchstens eine aktive Region. Mit `region_type=1` verwendet LipSync einen fertigen Gesichtsrahmen ohne erneute Detektion in der Region. Sind noch keine Gesichtsboxen vorhanden, kann eine ROI mit `region_type=0` die interne Detektion räumlich eingrenzen. Die Audio-ID der Region ist reserviert. Der framegenau geschnittene Zielton wird separat in Mono mit 16 kHz als CPU-F32-Array eingespeist. [AR 1.2.0, § 3.4.7.1–2 und § 4.1.17–18, S. 72–73 und 95–96](../README.md#quellen-und-nächste-runden) · [Active Speaker Detection](active-speaker-detection.md)
- Für gemeinsame Bildpuffer mit der Sprechererkennung ist BGR-U8 das dokumentierte Schnittformat. Die verzögerte Ausgabe in einen eigenen GPU-Bildpuffer dem zugehörigen Eingangsframe und Zielton zuordnen. `Ready` zeigt nach jedem Lauf ein erzeugtes Bild an. Am Ende lassen sich die verbleibenden Frames laut Guide ohne weitere Eingangsbilder abrufen. Ein konkretes Flush-Signal nennt der LipSync-Abschnitt nicht. [AR 1.2.0, § 3.3.8–9 und § 3.4.7.4, S. 52–58 und 73–74](../README.md#quellen-und-nächste-runden)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| Verfügbarkeit | `QLabel` „LipSync-Paket fehlt“ | Niedrige Priorität. Zunächst für Clip-Vorschauen vorsehen. Freigabe erst mit `nvarlipsync`, verifiziertem SDK-Selektor und passendem Modell. SDK-Anlauf von 14 Eingabeframes bei der Beurteilung der Live-Eignung berücksichtigen. |
| `Language` | `QComboBox` „Sprachmodell“ | „Generisch“ (SDK-Standard, `0`), „Deutsch“ (`1`), „Französisch“ (`2`) oder „Spanisch“ (`3`). Nur verfügbare Modelle zur Auswahl freigeben. Vor dem Laden übernehmen. |
| `HeadMovementSpeed` | `QComboBox` „Kopfbewegung“ | „Statisch oder langsam“ (SDK-Standard, `0`) oder „Schnell“ (`1`). |
| `LipSyncRegionData.bypass` | `QSlider` „Animationsanteil“ | `0–100 %`, mit `bypass = 1 - Anteil / 100`. `0 %` belässt das Original, `100 %` animiert vollständig. Nur bei gebundener Sprecherregion freigeben. |
| `ModelDir`, `CUDAStream`, `FeatureDescription`, `VideoFPS`, `SampleRate`, `NumChannels`, `NumInitialFrames`, Video- und Audiopuffer, Sprecherregionen | Intern | Zielton aus der Pipeline framegenau als 16-kHz-Mono-F32 zuführen. Pro Frame höchstens eine aktive Region binden und fertige Gesichtsrahmen aus dem Tracking übernehmen, falls vorhanden. |
| `Ready`, `Image` und optionale `Activation` | Videovorschau und schreibgeschützte Diagnose | Bei `Ready ≠ 0` das passende Ausgabebild anzeigen. Aktivierungsstärke (`0–1`) und Gesichtsregion (px) nur bei gebundener Diagnoseausgabe anzeigen. |

[Bedienkonzept](../bedienkonzept.md)
