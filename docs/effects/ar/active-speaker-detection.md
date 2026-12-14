# Active Speaker Detection

**Status** · im SDK dokumentiert, kein Feature-Ordner oder Feature-Header im lokalen Bestand. Das Guide-Beispiel nutzt das Makro `NvAR_Feature_ActiveSpeakerDetection`. Der exakte Stringwert bleibt ohne Feature-Header offen. [Anwendung, Z. 1098–1120](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#active-speaker-detection)

Ordnet eine aktuell sprechende Person im Bild einer synchronisierten Audiospur zu. [Changelog, Z. 41–44](../../../local/nvidia/arsdk/Changelog.txt#L41-L44)

| Richtung | Daten |
|---|---|
| Eingang | Videoframes und synchronisierte, getrennte Sprecher-Audiospuren |
| Ausgang | Pro Gesicht Gesichtsrahmen, Tracking-ID, Audio-ID, Konfidenz und Sprechstatus |

[Anforderungen und Ausgabe, Z. 1103–1116](../../../local/nvidia/arsdk/share/docs/ARSDK-user-guide/API/Architecture/using-ar-features.html#input-requirements) · [Changelog, Z. 41–42](../../../local/nvidia/arsdk/Changelog.txt#L41-L42)

## Runde 2 · Parameter

| Möglicher Bedienwert | SDK-Konfiguration | Werte und Standard |
|---|---|---|
| Erkennungsschwelle | `Config(SyncTolerance)` | Audiovisueller Mindestwert im offenen Intervall `(0, 1)`. Höher verlangt stärkere Synchronität. Typ und Standard offen |
| Sprachaktivität und Schnittbehandlung | `Config(Flags)`, U32-Bitmaske | Schnitt gesetzt oder automatisch erkennen. Alternativ Stillefilter oder Denoiser-VAD. Glättung niedrig oder hoch. Bitwerte und Maskenstandard offen |
| Aufwand der Zuordnung | `Config(MaxSyncFaces)` | Maximale Zahl der Gesichter für Synchronitätsprüfung je Verarbeitungsschritt. `0` ohne Limit (Standard). Der Wertebereich und der Setzertyp sind offen |

Die Makros für `Flags` tragen das Präfix `NVARACTIVESPEAKERDETECTION_FLAG_`. Dokumentiert sind `SHOT_CHANGED`, `DETECT_SHOT_CHANGE`, `FILTER_SILENT_TRACKS`, `ENABLE_VAD`, `ENABLE_VA_SMOOTHING_LOW` und `ENABLE_VA_SMOOTHING_HIGH`. VAD und Stillefilter schließen sich aus. Jeweils höchstens eine Glättungsstufe verwenden. `MaxSyncFaces` betrifft die Prüfung. Das Ausgabelimit wird über `MaxNumOutputIdentities` abgefragt. [AR 1.2.0, § 3.3.9 und § 3.4.8.4, S. 55–58 und 77](../README.md#quellen-und-nächste-runden) · [Changelog, Z. 16–18 und 30–34](../../../local/nvidia/arsdk/Changelog.txt#L16-L34)

| Technische SDK-Konfiguration | Typ, Bereich und Standard |
|---|---|
| `Config(VideoFPS)` | F32, `(0, 120]`, Standard `30.0` |
| `Config(NumAudioStreams)` | U32, `1–30`, Standard `1` |
| `Config(SampleRate)` | U32, Eigenschaftsbereich `(0, 96000]` Hz, Standard `44100`. Die Anleitung nennt `16000`, `44100` und `48000` Hz als unterstützte Formate |
| `Config(MaxNumOutputIdentities)` | U32 schreibgeschützt, Standard `30`. Bestimmt die Größe des Ausgabepuffers |
| `Config(ModelDir)`, `Config(CUDAStream)`, `Config(FeatureDescription)` | TensorRT-Modellverzeichnis (String), optionaler `CUstream`, schreibgeschützter Beschreibungsstring |

[AR 1.2.0, § 3.3.9 und § 3.4.8.1–2, S. 55–58 und 74–76](../README.md#quellen-und-nächste-runden)

- `Input(Image)` bindet gepacktes BGR-U8 als `NvCVImage` im GPU-Speicher. Dokumentierte Auflösung von `360 × 360` bis `4096 × 2160`.
- `Input(AudioFrameData)` bindet `NvAR_AudioFrameData` mit Anzahl der Audiospuren (U32) und einem `NvAR_AudioFrame` je Spur. Dieser enthält einen F32-Samplepuffer (`[-1, 1]`), die aktuelle Samplezahl (U32) und die Audio-ID (S32). Spuren sind mono, pro Videoframe synchronisiert und einzelnen Sprechern zugeordnet. Die Samplezahl darf pro Frame variieren.
- `Input(ActiveAudioIDs)` bindet `NvAR_ActiveAudioIds` mit U32-IDs und U32-Anzahl. Ohne Filter ist diese Liste verbindlich. Mit VAD oder Stillefilter ist sie die Kandidatenliste. Die Beispielanwendung kann die Liste aus Diarisierungsdaten füllen.
- `Input(NewShot)` (U32, Alt-API) hat bei gleichzeitiger Angabe Vorrang vor den Schnittbits in `Flags`. Werte `0` kein Schnitt, `1` Schnitt, `255` Automatik (Standard). `Input(Flush)` (U32) nutzt `0` für normale Verarbeitung und `1` am Streamende. Der Guide zeigt sowohl skalare U32-Bindung als auch U32-Array der Länge 1.
- `Output(ActiveSpeakerTrackingData)` bindet einen Aufruferpuffer (`NvAR_ActiveSpeakerTrackingData`, einfache U8-Zähler `max_boxes` und `num_boxes`). Pro gültiger Box kommen Pixelrechteck, Tracking-ID (U16), Audio-ID (S16, `-1` ohne Zuordnung), Konfidenz (F32, Bereich offen) und Sprechflag (U8, `0` oder `1`). `Output(Ready)` (U32) meldet mit `1` gültige Ausgabe. Der Guide zeigt eine skalare Abfrage und eine Bindung als U32-Array der Länge 1. Der Start benötigt laut Anleitung einige Sekunden.

[AR 1.2.0, § 3.3.9, § 3.4.8 und § 4.1.20–24, S. 55–58, 74–81 und 97–100](../README.md#quellen-und-nächste-runden)

Der Changelog nennt zustandsgebundene Ein- und Ausgaben ab 1.2.0.0. Der allgemeine Header deklariert `NvAR_AllocateState`, `NvAR_ResetState` und `NvAR_DeallocateState`. Der feature-spezifische Bindungsaufruf sowie der Paketname und Stringwert des Selektors bleiben offen. [Changelog, Z. 16–18](../../../local/nvidia/arsdk/Changelog.txt#L16-L18) · [Header, Z. 131–145](../../../local/nvidia/arsdk/include/nvAR.h#L131-L145)

## Runde 3 · Weitergabe an LipSync und mehrere Kameras

- Die Sprechererkennung analysiert Originalbild und framegenau synchronisierte Originaltonspuren. `ActiveAudioIDs` kann Aktivität aus externer Diarisierung übernehmen. Die Beispielanwendung kann aus einer gemischten Spur und Diarisierungs-JSON logische Kanäle erzeugen, die sich die Samples teilen. Feste Kanal-IDs erlauben der Anwendung, Ergebnisse mit ihren Audioquellen zu verknüpfen. [AR 1.2.0, § 3.4.8.1 und § 3.4.8.3–5, S. 74 und 77–78](../README.md#quellen-und-nächste-runden)
- Für LipSync das Ergebnis pro ausgewähltem Gesicht in `NvAR_LipSyncRegion` übertragen: `bbox`, `tracking_id`, `is_speaking` und `region_type=1` für einen vorhandenen Gesichtsrahmen. Beide APIs verwenden Rechtecke in Bildkoordinaten, aber unterschiedliche Container. `audio_id` ist in LipSync reserviert. Die Anwendung wählt anhand der Sprecherzuordnung selbst höchstens eine aktive Region und liefert den passenden Zielton separat als 16-kHz-Mono-F32. [AR 1.2.0, § 3.4.7.2, § 4.1.17–18 und § 4.1.23–24, S. 72–73, 95–96 und 99–100](../README.md#quellen-und-nächste-runden) · [LipSync](lip-sync.md)
- Die Ausgabe ist gepuffert. Bei `Ready=1` die Rahmen dem zeitlich passenden Bild und Ton zuordnen. Das SDK meldet im Box-Container keinen Frameindex. Am Ende `Flush=1` setzen und bis `NVCV_ERR_EOF` weiter aufrufen. [AR 1.2.0, § 3.4.8.9–11 und § 4.1.24, S. 79–81 und 100](../README.md#quellen-und-nächste-runden)
- Das Modellverzeichnis muss die TensorRT-Modelle enthalten. Lokale Dateinamen und Paketabhängigkeiten bleiben offen. Für Triton dokumentiert NVIDIA `ActiveSpeakerDetectionMultiView` mit gemeinsamem Gesichtsspeicher und kameraübergreifenden Tracking-IDs. Audio-ID, Sprechstatus und Konfidenz bleiben je Stream getrennt. [AR 1.2.0, § 3.3.9 und § 3.4.8.6–7, S. 55–58 und 78–79](../README.md#quellen-und-nächste-runden) · [Changelog, Z. 30–34](../../../local/nvidia/arsdk/Changelog.txt#L30-L34)

## UI-Vorschlag

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| Verfügbarkeit | `QLabel` „Lokal nicht verfügbar“ | Effekt erst mit verifiziertem SDK-Feature und synchronisierten Sprecher-Audiospuren freigeben. Die gepufferte Ausgabe benötigt einige Sekunden Anlauf. |
| `SyncTolerance` | `QDoubleSpinBox` „Erkennungsschwelle“ | Dimensionslos, ausschließlich Werte zwischen `0` und `1`. Ein höherer Wert verlangt stärkere Synchronität. SDK-Standard ist offen. |
| `Flags` für Sprachaktivität | `QComboBox` „Sprachaktivität prüfen“ | „Vorgegebene Sprecherliste“, „Stille filtern“ oder „Sprachaktivität mit VAD erkennen“. Bei den Filtern dient die Liste als Kandidatenliste. |
| `Flags` für Glättung | `QComboBox` „Glättung“ | „Aus“, „Niedrig“ oder „Hoch“. Jeweils nur ein Glättungsbit setzen. |
| `Flags` für Schnittbehandlung | `QComboBox` „Schnitte erkennen“ | „Automatisch“ oder „Aus Pipeline übernehmen“. Schnittmeldung pro Frame intern setzen. `NewShot` bei Verwendung der Flag-API ungebunden lassen. |
| `MaxSyncFaces` | `QSpinBox` „Maximal geprüfte Gesichter“ unter „Erweitert“ | `0` als „Ohne Limit“ (SDK-Standard) anzeigen. Weitere Werte erst nach Verifizierung des Bereichs und Setzertyps freigeben. |
| `VideoFPS`, `NumAudioStreams`, `SampleRate`, `ModelDir`, `CUDAStream`, `FeatureDescription`, Zustand, `Flush` und Puffer | Intern | Bildrate, Spuranzahl und Abtastrate aus der synchronisierten Pipeline ableiten. Ausgabepuffer anhand von `MaxNumOutputIdentities` dimensionieren. |
| `Ready`, Gesichtsrahmen, Tracking-ID, Audio-ID, Konfidenz und Sprechstatus | Vorschau-Overlay und schreibgeschützte Diagnose | Bei `Ready=1` aktive Gesichter im zugehörigen Bild markieren. Audio-ID `-1` als „Keine Zuordnung“ anzeigen. |

[Bedienkonzept](../bedienkonzept.md)
